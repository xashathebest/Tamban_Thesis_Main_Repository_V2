"""Durable, append-audited case learning beside the existing inspection tables.

AI snapshots are immutable. Only external annotation-confirmed Ungraded
corrections can enter the bank. No model or grading configuration is modified.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import NAMESPACE_URL, uuid4, uuid5

import cv2
import numpy as np

from src.features.pixel_records import FrozenSequence
from src.inference.case_learning import DEFAULT_POLICY, SCHEMA, descriptors, retrieve


GRADES = {"Class A", "Class B", "Class C", "Rejected"}
SPLITS = {"learning_train", "validation", "held_out_test"}
_EXCLUDED_SNAPSHOT_KEYS = {"learning", "grade_sources", "human_verified_grade", "learning_assisted"}


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def clean(value):
    kind = type(value)
    if kind in (str, int, bool, type(None), FrozenSequence):
        return value
    if kind is float:
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in _EXCLUDED_SNAPSHOT_KEYS
                and not (isinstance(v, str) and v.startswith("data:image/"))}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def fingerprints(frame):
    """Rotation/reflection-aware dHashes for conservative near-duplicate grouping.

    This is a heuristic, not proof of independence. Explicit capture/root groups
    are still required for augmented images and multi-frame specimens.
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    hashes = []
    for flip in (False, True):
        image = np.fliplr(gray) if flip else gray
        for k in range(4):
            small = cv2.resize(np.rot90(image, k), (9, 8), interpolation=cv2.INTER_AREA)
            bits = (small[:, 1:] > small[:, :-1]).ravel()
            hashes.append(f"{sum(int(bit) << i for i, bit in enumerate(bits)):016x}")
    return hashes


class LearningStore:
    def __init__(self, database_path, media_root):
        self.path, self.media_root = Path(database_path), Path(media_root)
        self._lock, self._initialized = RLock(), False

    @contextmanager
    def connection(self):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=10000")
            try:
                if not self._initialized:
                    db.executescript('''
                    CREATE TABLE IF NOT EXISTS learning_sources (
                        source_id TEXT PRIMARY KEY, content_sha256 TEXT UNIQUE NOT NULL,
                        pixel_sha256 TEXT NOT NULL, fingerprints_json TEXT NOT NULL,
                        group_id TEXT NOT NULL, split TEXT NOT NULL, metadata_json TEXT NOT NULL,
                        created_at TEXT NOT NULL);
                    CREATE INDEX IF NOT EXISTS learning_source_groups ON learning_sources(group_id,split);
                    CREATE TABLE IF NOT EXISTS learning_observations (
                        observation_id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES learning_sources(source_id),
                        original_ai_grade TEXT NOT NULL, original_json TEXT NOT NULL, descriptors_json TEXT NOT NULL,
                        pipeline_json TEXT NOT NULL, created_at TEXT NOT NULL);
                    CREATE TRIGGER IF NOT EXISTS learning_snapshot_immutable BEFORE UPDATE ON learning_observations
                        BEGIN SELECT RAISE(ABORT,'Original AI snapshots are immutable'); END;
                    CREATE TABLE IF NOT EXISTS learning_cases (
                        case_id TEXT PRIMARY KEY, observation_id TEXT UNIQUE NOT NULL REFERENCES learning_observations(observation_id),
                        revision INTEGER NOT NULL, review_json TEXT NOT NULL, excluded INTEGER NOT NULL,
                        deleted INTEGER NOT NULL, ready INTEGER NOT NULL, updated_at TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS learning_bank (
                        id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, policy_json TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS learning_case_audit (
                        audit_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
                        action TEXT NOT NULL, actor TEXT NOT NULL, timestamp TEXT NOT NULL,
                        before_json TEXT, after_json TEXT, bank_version INTEGER NOT NULL);
                    CREATE TRIGGER IF NOT EXISTS learning_audit_no_update BEFORE UPDATE ON learning_case_audit
                        BEGIN SELECT RAISE(ABORT,'Learning audit is append only'); END;
                    CREATE TRIGGER IF NOT EXISTS learning_audit_no_delete BEFORE DELETE ON learning_case_audit
                        BEGIN SELECT RAISE(ABORT,'Learning audit is append only'); END;
                    CREATE TABLE IF NOT EXISTS learning_assessments (
                        assessment_id TEXT PRIMARY KEY, observation_id TEXT NOT NULL REFERENCES learning_observations(observation_id),
                        bank_version INTEGER NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL);
                    ''')
                    db.execute("INSERT OR IGNORE INTO learning_bank VALUES(1,0,?)", (dump(DEFAULT_POLICY),))
                    db.commit()
                    self._initialized = True
                db.execute("BEGIN IMMEDIATE")
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()

    def register_source(self, frame, *, original_bytes=None, name="camera frame", split="learning_train", group_id=None, provenance=None):
        if split is not None and split not in SPLITS:
            raise ValueError("Unknown dataset split")
        if not isinstance(frame, np.ndarray) or frame.ndim != 3:
            raise ValueError("Original source image is required")
        if original_bytes is None:
            ok, encoded = cv2.imencode(".png", frame)
            if not ok:
                raise ValueError("Cannot retain original source frame")
            original_bytes = encoded.tobytes()
        digest = hashlib.sha256(original_bytes).hexdigest()
        pixel_digest = hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest()
        hashes = fingerprints(frame)
        with self.connection() as db:
            existing = db.execute("SELECT * FROM learning_sources WHERE content_sha256=?", (digest,)).fetchone()
            if existing:
                if split is not None and split != existing["split"]:
                    raise ValueError("Source split is immutable; this image already belongs to " + existing["split"])
                return dict(existing)
            if split is None:
                split = "learning_train"
            related = []
            for row in db.execute("SELECT * FROM learning_sources"):
                near = min((int(a, 16) ^ int(b, 16)).bit_count() for a in hashes for b in json.loads(row["fingerprints_json"])) <= 4
                if row["pixel_sha256"] == pixel_digest or near or group_id and row["group_id"] == group_id:
                    related.append(row)
            if any(row["split"] != split for row in related):
                raise ValueError("Duplicate, near-duplicate or capture-group source crosses dataset splits; original image isolation is required")
            related_groups = {r["group_id"] for r in related}
            if len(related_groups) > 1:
                # Do not merge groups silently after independence has been used.
                raise ValueError("Image links multiple existing source groups; explicit protocol review is required")
            group_id = next(iter(related_groups), None) or group_id or str(uuid4())
            source_id = str(uuid5(NAMESPACE_URL, "tamban-source:" + digest))
            self.media_root.mkdir(parents=True, exist_ok=True)
            target = self.media_root / (digest + ".source")
            if not target.exists():
                with target.open("xb") as stream:
                    stream.write(original_bytes)
            metadata = {"name": Path(name).name, "original_image_uri": str(target), "width": frame.shape[1],
                "height": frame.shape[0], "provenance": provenance or {}, "split_locked_before_retrieval": True,
                "near_duplicate_method": "rotation_reflection_dhash_hamming_le_4_provisional",
                "independence_limit": "Heuristic grouping cannot establish specimen independence. Supply capture/root group for derivatives."}
            db.execute("INSERT INTO learning_sources VALUES(?,?,?,?,?,?,?,?)", (source_id, digest, pixel_digest,
                dump(hashes), group_id, split, dump(metadata), now()))
            return dict(db.execute("SELECT * FROM learning_sources WHERE source_id=?", (source_id,)).fetchone())

    def observe(self, source_id, fish, *, pipeline=None):
        observation_id = self._record_observation(source_id, fish, pipeline)
        return self.observation(observation_id)

    def _record_observation(self, source_id, fish, pipeline):
        final = (fish.get("analysis") or {}).get("final_grade")
        grade = fish.get("quality") or final or "Ungraded"
        if final and final != grade:
            raise ValueError("Inconsistent original AI result")
        box = clean(fish.get("bbox"))
        if not isinstance(box, (list, tuple)) or len(box) != 4 or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in box) or box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("Original-image parent bounding box is required")
        pipeline = clean(pipeline or {})
        identity = dump({"source": source_id, "bbox": list(box), "parent": fish.get("track_id", fish.get("id")), "pipeline": pipeline})
        observation_id = str(uuid5(NAMESPACE_URL, "tamban-observation:" + identity))
        with self.connection() as db:
            if db.execute("SELECT 1 FROM learning_observations WHERE observation_id=?", (observation_id,)).fetchone():
                return observation_id
            original = clean(fish)
            db.execute("INSERT OR IGNORE INTO learning_observations VALUES(?,?,?,?,?,?,?)",
                (observation_id, source_id, grade, dump(original), dump(descriptors(original)), dump(pipeline), now()))
        return observation_id

    def observation(self, observation_id, *, recorded_bbox=None):
        # The attachment path already supplied the bounding box used in the
        # immutable observation ID. Read only the fields needed for retrieval.
        columns = "o.*" if recorded_bbox is None else "o.observation_id,o.source_id,o.original_ai_grade,o.descriptors_json,o.pipeline_json,o.created_at"
        with self.connection() as db:
            row = db.execute(f"""SELECT {columns},s.group_id,s.split,s.metadata_json,s.content_sha256,s.pixel_sha256
                FROM learning_observations o JOIN learning_sources s USING(source_id) WHERE observation_id=?""",
                (observation_id,)).fetchone()
            if row is None:
                raise KeyError("Learning observation not found")
            result = dict(row)
            for key in ("descriptors", "pipeline", "metadata"):
                result[key] = json.loads(result.pop(key + "_json"))
            result["original"] = json.loads(result.pop("original_json")) if recorded_bbox is None else {"bbox": list(recorded_bbox)}
            case = db.execute("SELECT * FROM learning_cases WHERE observation_id=? AND deleted=0", (observation_id,)).fetchone()
            result["case"] = self._case(case) if case else None
            tombstone = db.execute("SELECT revision FROM learning_cases WHERE observation_id=? AND deleted=1", (observation_id,)).fetchone()
            result["case_tombstone_revision"] = tombstone[0] if tombstone else None
            result["eligible_for_review"] = result["original_ai_grade"] == "Ungraded" and result["split"] != "held_out_test"
            return result

    @staticmethod
    def _case(row):
        result = dict(row)
        result["review"] = json.loads(result.pop("review_json"))
        result["state"] = "deleted" if result["deleted"] else "excluded" if result["excluded"] else "learning_ready" if result["ready"] else "review_only"
        return result

    def review(self, observation_id, payload, *, actor=None):
        observation = self.observation(observation_id)
        if not observation["eligible_for_review"]:
            raise ValueError("Only originally Ungraded fish outside the held-out test split can enter Review & Teach")
        payload = dict(payload)
        direct_review = payload.get("review_workflow") == "direct_review"
        if direct_review:
            # Saving is the reviewer's confirmation. An internal reference is
            # provenance, not a claim that an external label was inspected.
            payload["annotation_source"] = "Review & Teach reviewer selection"
            payload["annotation_reference"] = "RT-" + observation_id
        grade, status = payload.get("grade"), payload.get("verification_status", "verified")
        if grade not in GRADES or status not in {"verified", "uncertain", "disputed"}:
            raise ValueError("Choose a supported grade and verification status")
        for key in ("reviewer", "annotation_source", "annotation_reference"):
            if not isinstance(payload.get(key), str) or not payload[key].strip() or len(payload[key]) > 1000:
                raise ValueError(key + " is required and must be at most 1000 characters")
        if not direct_review and payload.get("matches_external_annotation") is not True:
            raise ValueError("Confirm that the grade matches the external annotator label")
        head = payload.get("head_condition", "obscured/uncertain")
        if head not in {"intact", "missing", "obscured/uncertain"}:
            raise ValueError("Unknown Head condition")
        if not direct_review and head != "obscured/uncertain" and payload.get("head_condition_verified") is not True:
            raise ValueError("An intact/missing Head label requires separate annotation confirmation")
        if grade != "Rejected" and head == "missing" and status == "verified":
            raise ValueError("A missing Head conflicts with existing grading policy; mark the annotation disputed instead of teaching an inconsistent label")
        notes = payload.get("notes", "")
        if not isinstance(notes, str) or len(notes) > 4000:
            raise ValueError("Notes must be at most 4000 characters")
        review = {k: payload.get(k) for k in ("reviewer", "annotation_source", "annotation_reference", "notes")}
        review.update(grade=grade, head_condition=head, verification_status=status,
            matches_external_annotation=not direct_review,
            head_condition_verified=(head != "obscured/uncertain") if direct_review else payload.get("head_condition_verified") is True,
            mask_manually_verified=payload.get("mask_manually_verified") is True,
            bbox_manually_verified=payload.get("bbox_manually_verified") is True,
            feature_schema=SCHEMA)
        if direct_review:
            review.update(verification_basis="reviewer_selection", annotation_reference_kind="backend_generated_internal_id",
                reviewer_confirmed_grade=True, reviewer_confirmed_head_condition=head != "obscured/uncertain",
                external_head_annotation_verified=False)
        excluded = payload.get("excluded", False)
        if not isinstance(excluded, bool):
            raise ValueError("excluded must be boolean")
        ready = (status == "verified" and not excluded and observation["split"] == "learning_train"
                 and observation["descriptors"]["reliable"] and bool(observation["pipeline"]))
        with self.connection() as db:
            old = db.execute("SELECT * FROM learning_cases WHERE observation_id=?", (observation_id,)).fetchone()
            if old and payload.get("expected_revision") != old["revision"]:
                # Retrying the identical create/save is safe; edits require revision.
                old_review = json.loads(old["review_json"])
                old_review.pop("verified_at", None)
                if not old["deleted"] and review == old_review and int(excluded) == old["excluded"]:
                    return self._case(old)
                raise ValueError("Case changed; reload its current revision before editing")
            case_id = old["case_id"] if old else str(uuid4())
            revision = old["revision"] + 1 if old else 1
            review["verified_at"] = now() if status == "verified" else None
            # Compare stable review content rather than timestamps for retries.
            if old and not old["deleted"]:
                previous = json.loads(old["review_json"])
                previous.pop("verified_at", None)
                comparable = dict(review)
                comparable.pop("verified_at", None)
                if previous == comparable and int(excluded) == old["excluded"]:
                    return self._case(old)
            db.execute("INSERT INTO learning_cases VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(observation_id) DO UPDATE SET revision=excluded.revision,review_json=excluded.review_json,excluded=excluded.excluded,deleted=0,ready=excluded.ready,updated_at=excluded.updated_at",
                (case_id, observation_id, revision, dump(review), int(excluded), 0, int(ready), now()))
            db.execute("UPDATE learning_bank SET version=version+1 WHERE id=1")
            version = db.execute("SELECT version FROM learning_bank WHERE id=1").fetchone()[0]
            new = db.execute("SELECT * FROM learning_cases WHERE case_id=?", (case_id,)).fetchone()
            db.execute("INSERT INTO learning_case_audit(case_id,action,actor,timestamp,before_json,after_json,bank_version) VALUES(?,?,?,?,?,?,?)",
                (case_id, "correct" if old else "verify", actor or payload["reviewer"], now(), dump(dict(old)) if old else None, dump(dict(new)), version))
            return self._case(new)

    def cases(self, *, include_deleted=False):
        with self.connection() as db:
            return [self._case(row) for row in db.execute("SELECT * FROM learning_cases" + ("" if include_deleted else " WHERE deleted=0") + " ORDER BY updated_at DESC")]

    def delete(self, case_id, *, reviewer, expected_revision):
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Reviewer is required for deletion")
        with self.connection() as db:
            old = db.execute("SELECT * FROM learning_cases WHERE case_id=?", (case_id,)).fetchone()
            if not old:
                raise KeyError("Case not found")
            if old["revision"] != expected_revision:
                raise ValueError("Case changed; reload before deleting")
            db.execute("UPDATE learning_cases SET deleted=1,ready=0,revision=revision+1,updated_at=? WHERE case_id=?", (now(), case_id))
            db.execute("UPDATE learning_bank SET version=version+1 WHERE id=1")
            version = db.execute("SELECT version FROM learning_bank WHERE id=1").fetchone()[0]
            db.execute("INSERT INTO learning_case_audit(case_id,action,actor,timestamp,before_json,after_json,bank_version) VALUES(?,?,?,?,?,?,?)",
                (case_id, "delete", reviewer, now(), dump(dict(old)), None, version))

    def audit(self, case_id):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM learning_case_audit WHERE case_id=? ORDER BY audit_id", (case_id,))]

    def assist(self, observation_id):
        return self._assist_observation(self.observation(observation_id))

    def _assist_observation(self, query):
        if query["original_ai_grade"] != "Ungraded":
            return {"grade": None, "category": "Ineligible", "decision_reasons": ["original_ai_already_graded"]}
        with self.connection() as db:
            bank = db.execute("SELECT * FROM learning_bank WHERE id=1").fetchone()
            if query["split"] == "held_out_test":
                return {"grade": None, "category": "Held-out test isolated", "bank_version": bank["version"], "neighbors": [], "decision_reasons": ["held_out_source_lookup_prohibited"]}
            rows = db.execute("SELECT c.*,o.descriptors_json,o.pipeline_json,s.group_id,s.split FROM learning_cases c JOIN learning_observations o USING(observation_id) JOIN learning_sources s USING(source_id) WHERE c.ready=1 AND c.deleted=0 AND c.excluded=0 AND s.split='learning_train' AND s.group_id<>?", (query["group_id"],)).fetchall()
            candidates = []
            for row in rows:
                if json.loads(row["pipeline_json"]) != query["pipeline"]:
                    continue
                case = self._case(row)
                case.update(descriptors=json.loads(row["descriptors_json"]), source_group=row["group_id"])
                candidates.append(case)
            result = retrieve(query, candidates, version=bank["version"], policy=json.loads(bank["policy_json"]))
            result["assessment_id"] = str(uuid4())
            db.execute("INSERT INTO learning_assessments VALUES(?,?,?,?,?)", (result["assessment_id"], query["observation_id"], bank["version"], dump(result), now()))
            return result

    def _review_for_observation(self, observation):
        """Retain a source-specific human label across immutable AI snapshots.

        This is display provenance only. It does not copy a case, descriptors,
        mask approval or a learning decision into the current pipeline.
        """
        current_id = observation['observation_id']
        if observation['case']:
            return observation['case'], {'status': 'current_observation', 'observation_id': current_id}
        if observation['case_tombstone_revision'] is not None:
            return None, {'status': 'current_review_deleted'}
        if observation['split'] == 'held_out_test':
            return None, {'status': 'held_out_source_lookup_prohibited'}
        box = observation['original']['bbox']
        matches = []
        with self.connection() as db:
            # Include deleted/excluded/disputed cases so an older valid label
            # cannot silently replace a withdrawn or conflicting review.
            rows = db.execute('''SELECT c.*, o.original_json, o.pipeline_json
                FROM learning_cases c JOIN learning_observations o USING(observation_id)
                WHERE o.source_id=?''', (observation['source_id'],)).fetchall()
        for row in rows:
            previous = json.loads(row['original_json']).get('bbox')
            if (not isinstance(previous, (list, tuple)) or len(previous) != 4
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in previous)
                    or previous[2] <= previous[0] or previous[3] <= previous[1]):
                continue
            intersection = max(0., min(box[2], previous[2])-max(box[0], previous[0])) * max(0., min(box[3], previous[3])-max(box[1], previous[1]))
            union = (box[2]-box[0])*(box[3]-box[1])+(previous[2]-previous[0])*(previous[3]-previous[1])-intersection
            overlap = intersection/union if union > 0 else 0.
            if overlap >= .99:
                matches.append((row, overlap))
        agreeing = False
        if len(matches) > 1:
            reviews = [json.loads(row['review_json']) for row, _ in matches]
            agreeing = (all(not row['deleted'] and not row['excluded'] for row, _ in matches)
                and all(review.get('verification_status') == 'verified' for review in reviews)
                and len({review.get('grade') for review in reviews}) == 1)
        if not matches or len(matches) > 1 and not agreeing:
            return None, {'status': 'ambiguous_source_bbox_reviews' if matches else 'no_matching_review', 'matching_cases': len(matches)}
        row, overlap = max(matches, key=lambda pair: (pair[0]['updated_at'], pair[0]['case_id']))
        match = {'status': 'matched_exact_source_and_agreeing_reviews' if agreeing else 'matched_exact_source_and_unique_bbox', 'observation_id': row['observation_id'],
            'bbox_iou': overlap, 'minimum_bbox_iou': .99, 'same_encoded_source': True,
            'pipeline_changed': json.loads(row['pipeline_json']) != observation['pipeline'],
            'scope': 'human_review_display_only_not_current_measurement_or_learning_validation'}
        if agreeing:
            match.update(matching_cases=len(matches), selection='most_recent_agreeing_grade_review',
                case_ids=[row['case_id'] for row, _ in matches])
        if row['deleted']:
            return None, {**match, 'status': 'matched_review_deleted'}
        fields = ('case_id', 'observation_id', 'revision', 'review_json', 'excluded', 'deleted', 'ready', 'updated_at')
        return self._case({key: row[key] for key in fields}), match

    def attach(self, source_id, fish, *, pipeline):
        observation_id = self._record_observation(source_id, fish, pipeline)
        observation = self.observation(observation_id, recorded_bbox=fish["bbox"])
        assistance = self._assist_observation(observation)
        case, review_match = self._review_for_observation(observation)
        fish["learning"] = {"observation_id": observation["observation_id"], "source_id": source_id,
            "original_ai_grade": observation["original_ai_grade"], "eligible_for_review": observation["eligible_for_review"],
            "split": observation["split"], "human_verified_grade": case["review"]["grade"] if case and case["review"]["verification_status"] == "verified" and not case["excluded"] else None,
            "case": case, "review_match": review_match,
            "review_observation_id": case['observation_id'] if case else None,
            "learning_assisted": assistance}
        from src.api.grade_sources import grade_sources
        fish['grade_sources'] = grade_sources(fish)
        fish['learning']['display_grade'] = fish['grade_sources']['original_ai_grade']
        fish['learning']['display_grade_source'] = 'Original AI Grade'
        return fish

    def export(self):
        result = []
        for case in self.cases():
            if case["excluded"] or case["review"]["verification_status"] != "verified":
                continue
            observation = self.observation(case["observation_id"])
            if observation["split"] != "learning_train":
                continue
            original = observation["original"]
            result.append({"case_id": case["case_id"], "case_revision": case["revision"],
                "source_id": observation["source_id"], "source_group": observation["group_id"],
                "source_sha256": observation["content_sha256"], "original_image_uri": observation["metadata"]["original_image_uri"],
                "split": observation["split"], "fish_bbox": original["bbox"], "bbox_validated": case["review"]["bbox_manually_verified"],
                "mask": (original.get("analysis") or {}).get("segmentation", {}).get("mask_overlay"),
                "mask_encoding": "approximated_original_frame_contours_not_pixel_exact", "mask_validated": case["review"]["mask_manually_verified"],
                "original_ai_grade": observation["original_ai_grade"], "human_verified_grade": case["review"]["grade"],
                "review": case["review"], "pipeline": observation["pipeline"], "descriptors": observation["descriptors"]})
        return {"schema": "tamban_future_training_v1", "neural_network_retraining_performed": False,
            "held_out_and_validation_excluded": True, "items": result}


def render_remembered_grades(frame, completed):
    """Publish separate grade-source counts without repainting manual labels as AI."""
    from src.api.grade_sources import grade_source_summary
    if not isinstance(completed.get('fish'), list):
        return
    if 'annotated_image' in completed:
        completed['original_ai_annotated_image'] = completed['annotated_image']
    completed['grade_source_summary'] = grade_source_summary(completed.get('fish', []))
    completed['display_annotation_source'] = 'Original AI Grade'
