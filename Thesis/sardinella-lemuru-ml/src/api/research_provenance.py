"""Read-only research snapshot and conservative source-level leakage audit."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3

from src.inference.reference_scope import part_only_reference


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def inside_root(root, relative):
    target = (Path(root)/relative).resolve()
    if not target.is_relative_to(Path(root).resolve()):
        raise ValueError("Research evidence path escapes the repository")
    return target


def learning_snapshot(database, observation_ids=()):
    """No schema initialization, migrations, transactions, or grade writes."""
    result = {"sources": {}, "observations": {}, "cases": {}, "assessments": {}, "bank": None, "audit": []}
    if not Path(database).is_file():
        return result
    with closing(sqlite3.connect(Path(database).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "learning_sources" not in names:
            return result
        for row in db.execute("SELECT * FROM learning_sources"):
            source = dict(row)
            source["metadata"] = json.loads(source.pop("metadata_json"))
            source["fingerprints"] = json.loads(source.pop("fingerprints_json"))
            result["sources"][source["source_id"]] = source
        # Cases are small; read all to detect conflicting annotation revisions
        # and preserve neighbor metadata without exporting unrelated AI frames.
        if "learning_cases" in names:
            for row in db.execute("""SELECT c.*,o.source_id,o.original_ai_grade,o.descriptors_json,o.pipeline_json,
                    json_extract(o.original_json,'$.bbox') AS original_bbox_json
                    FROM learning_cases c JOIN learning_observations o USING(observation_id)"""):
                case = dict(row)
                case["review"] = json.loads(case.pop("review_json"))
                case["original_bbox"] = json.loads(case.pop("original_bbox_json") or "null")
                case["descriptors"] = json.loads(case.pop("descriptors_json"))
                case["pipeline"] = json.loads(case.pop("pipeline_json"))
                result["cases"][case["observation_id"]] = case
        if "learning_bank" in names:
            bank = db.execute("SELECT * FROM learning_bank WHERE id=1").fetchone()
            result["bank"] = dict(bank) if bank else None
        ids = list(dict.fromkeys(observation_ids))
        for start in range(0, len(ids), 400):
            block = ids[start:start+400]
            placeholders = ",".join("?" for _ in block)
            for row in db.execute(f"SELECT * FROM learning_observations WHERE observation_id IN ({placeholders})", block):
                observation = dict(row)
                for key in ("original", "descriptors", "pipeline"):
                    observation[key] = json.loads(observation.pop(key+"_json"))
                result["observations"][observation["observation_id"]] = observation
            if "learning_assessments" in names:
                for row in db.execute(f"SELECT * FROM learning_assessments WHERE observation_id IN ({placeholders})", block):
                    item = dict(row)
                    item["result"] = json.loads(item.pop("result_json"))
                    result["assessments"].setdefault(item["observation_id"], []).append(item)
            if "learning_case_audit" in names:
                for row in db.execute(f"SELECT a.* FROM learning_case_audit a JOIN learning_cases c USING(case_id) WHERE c.observation_id IN ({placeholders})", block):
                    result["audit"].append(dict(row))
    return result


def matched_annotation_case(snapshot, observation_id, source_id, bbox):
    """An immutable same-source spatial match, never a similarity-derived label."""
    direct = snapshot['cases'].get(observation_id)
    if direct and not direct.get('deleted'):
        return direct, {"method": "exact_observation_id"}
    if not source_id or not isinstance(bbox, list) or len(bbox) != 4:
        return None, {"method": "unavailable", "reason": "source_or_bbox_missing"}
    matches = []
    for case in snapshot['cases'].values():
        other = case.get('original_bbox')
        if case.get('source_id') != source_id or not isinstance(other, list) or len(other) != 4 or case.get('deleted') or case.get('excluded'):
            continue
        intersection = max(0, min(bbox[2], other[2])-max(bbox[0], other[0]))*max(0, min(bbox[3], other[3])-max(bbox[1], other[1]))
        area = (bbox[2]-bbox[0])*(bbox[3]-bbox[1])+(other[2]-other[0])*(other[3]-other[1])-intersection
        if area > 0 and intersection/area >= .98:
            matches.append(case)
    if len(matches) == 1:
        return matches[0], {"method": "same_source_bbox_iou_ge_0.98", "source_observation_id": matches[0]['observation_id']}
    return None, {"method": "withheld", "reason": "ambiguous_multiple_reviews" if matches else "no_same_instance_review"}


def reference_role(row):
    split = row.get("source_split", row.get("split"))
    if split in {"test", "held_out_test"}:
        return "held_out_test"
    if split in {"valid", "validation"} or row.get("acquisition_family") == "phone_gallery":
        return "validation"
    if split in {"train", "learning_train", "calibration_reference"}:
        return "calibration_reference"
    return "unassigned"


def annotation_eligibility(row):
    """Verification of one fish grade never verifies its feature annotations."""
    reasons = []
    if row.get('grade') not in {'Class A', 'Class B', 'Class C', 'Rejected'}:
        reasons.append('supported_annotator_grade_missing')
    if not row.get('annotation_reference'):
        reasons.append('annotation_reference_missing')
    if part_only_reference(row):
        reasons.append('independent_part_annotations_only')
    if row.get('label_scope') != 'annotator_verified_whole_fish_grade':
        reasons.append('verified_whole_fish_label_scope_missing')
    if row.get('record_kind') == 'external_annotation_sidecar':
        if row.get('verification_status') != 'verified' or not row.get('annotation_source'):
            reasons.append('external_annotation_confirmation_missing')
    elif not (row.get('label_authority') or row.get('source_kind') == 'verified_learning_review'):
        reasons.append('reference_annotation_authority_missing')
    return {'verified_whole_fish_grade_eligible': not reasons, 'failure_reasons': reasons,
        'mask_manually_verified': row.get('mask_manually_verified') is True,
        'head_condition_verified': row.get('head_condition_verified') is True,
        'crack_severity_verified': row.get('crack_severity_verified') is True,
        'abnormal_proportions_verified': row.get('abnormal_proportions_verified') is True}


def matched_external_annotations(references, source, bbox):
    """Link labels only by exact source hash and an unambiguous fish location."""
    if not source or not isinstance(bbox, list) or len(bbox) != 4:
        return []
    matches = []
    for row in references:
        if not ((row.get('image_sha256') and row['image_sha256'] == source.get('content_sha256'))
                or (row.get('pixel_sha256') and row['pixel_sha256'] == source.get('pixel_sha256'))):
            continue
        other = row.get('parent_bbox')
        if not isinstance(other, list) or len(other) != 4:
            continue
        intersection = max(0, min(bbox[2], other[2])-max(bbox[0], other[0]))*max(0, min(bbox[3], other[3])-max(bbox[1], other[1]))
        total = (bbox[2]-bbox[0])*(bbox[3]-bbox[1])+(other[2]-other[0])*(other[3]-other[1])-intersection
        if total > 0 and intersection/total >= .98:
            matches.append(row)
    return matches


def load_references(root, config):
    records, missing = [], []
    for relative in config.get("reference_record_files", []):
        path = inside_root(root, relative)
        if not path.is_file():
            missing.append({"artifact": relative, "reason": "reference_records_not_retained"})
            continue
        for index, row in enumerate(read_json(path)):
            records.append({**row, "research_record_id": f"reference:{relative}:{index}",
                "research_role": reference_role(row), "record_origin": relative,
                "record_kind": "frozen_calibration_reference",
                # Legacy specimen_id values are annotation/case identifiers.
                "physical_specimen_id": row.get("physical_specimen_id"),
                "instance_reference_id": row.get("specimen_id"),
                "physical_specimen_identity_verified": row.get("physical_specimen_identity_verified") is True})
    directory = inside_root(root, config.get("external_ground_truth_directory", "results/external_ground_truth"))
    if directory.is_dir():
        for path in sorted(directory.glob("*.json")):
            try:
                contents = read_json(path)
            except (ValueError, OSError) as exc:
                missing.append({"artifact": path.name, "reason": "external_annotation_file_unreadable: "+type(exc).__name__})
                continue
            if not isinstance(contents, dict) or contents.get("schema_version") != "external_fish_ground_truth_v1":
                missing.append({"artifact": path.name, "reason": "unsupported_external_ground_truth_schema"})
                continue
            if not isinstance(contents.get('records'), list):
                missing.append({'artifact': path.name, 'reason': 'external_annotation_records_must_be_a_list'})
                continue
            for index, row in enumerate(contents['records']):
                if not isinstance(row, dict):
                    missing.append({'artifact': path.name+f'#{index}', 'reason': 'external_annotation_record_must_be_an_object'})
                    continue
                # Never infer confirmation from an AI grade or an unverified label.
                records.append({**row, "research_record_id": f"external:{path.name}:{index}",
                    "research_role": reference_role(row), "record_origin": path.relative_to(root).as_posix(),
                    "record_kind": "external_annotation_sidecar",
                    "verification_status": row.get("verification_status", "unverified")})
    for row in records:
        row['annotation_eligibility'] = annotation_eligibility(row)
    identities = {}
    for row in records:
        bbox = row.get('parent_bbox')
        if not isinstance(bbox, list) or len(bbox) != 4:
            continue
        try:
            location = tuple(round(float(v), 2) for v in bbox)
        except (ValueError, TypeError):
            continue
        for field in ('image_sha256', 'pixel_sha256'):
            if row.get(field):
                identities.setdefault((field, row[field], location), []).append(row)
    conflicts = set()
    for rows in identities.values():
        grades = {r.get('grade') for r in rows if r['annotation_eligibility']['verified_whole_fish_grade_eligible']}
        if len(grades) > 1:
            conflicts.update(r['research_record_id'] for r in rows)
    for row in records:
        if row['research_record_id'] in conflicts:
            row['annotation_conflict'] = True
            row['annotation_eligibility']['verified_whole_fish_grade_eligible'] = False
            row['annotation_eligibility']['failure_reasons'].append('conflicting_verified_instance_grades')
    return records, missing


def split_audit(records):
    """Transitive identity unions prevent derivative/group/specimen split escape."""
    parents, first = list(range(len(records))), {}
    def find(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    for index, row in enumerate(records):
        # Capture group and physical specimen are intentionally independent of
        # per-fish instance IDs. Unknown specimen IDs are never synthesized.
        keys = [("bytes", row.get("image_sha256", row.get("content_sha256"))),
                ("pixels", row.get("pixel_sha256")), ("group", row.get("capture_group", row.get("group_id"))),
                ("specimen", row.get("physical_specimen_id"))]
        for key in keys:
            if key[1]:
                if key in first:
                    parents[find(index)] = find(first[key])
                else:
                    first[key] = index
    clusters = {}
    for i, row in enumerate(records):
        clusters.setdefault(find(i), []).append(row)
    conflicts, by_id = [], {}
    for rows in clusters.values():
        roles = sorted({r.get("research_role", "unassigned") for r in rows} - {"unassigned"})
        blocked = len(roles) > 1
        ids = [r["research_record_id"] for r in rows]
        if blocked:
            conflicts.append({"record_ids": ids, "roles": roles, "reason": "linked_source_crosses_research_roles"})
        for row in rows:
            role = row.get("research_role", "unassigned")
            annotation_conflict = row.get('annotation_conflict') is True
            quarantined = blocked or annotation_conflict
            if annotation_conflict:
                conflicts.append({'record_ids': [row['research_record_id']], 'reason': 'conflicting_verified_instance_grades'})
            by_id[row["research_record_id"]] = {"role": role, "quarantined": quarantined,
                "learning_eligible_by_split": role == "learning_train" and not quarantined,
                "calibration_eligible_by_split": role == "calibration_reference" and not quarantined,
                "held_out_evaluation_only": role == "held_out_test" and not quarantined,
                "reason": "linked_source_crosses_research_roles" if blocked else 'conflicting_verified_instance_grades' if annotation_conflict else "unassigned_split" if role == "unassigned" else "declared_role_preserved"}
    return {"schema_version": "research_identity_split_audit_v1", "records": by_id, "conflicts": conflicts,
        "no_split_reassignment_performed": True, "test_labels_used_for_fitting": False,
        "independence_limit": "Byte/pixel hashes, declared capture groups and supplied specimen IDs are checked transitively. Unknown physical specimens or unregistered near-duplicates cannot establish prospective independence.",
        "reuse_rule": "Quarantined records must not enter learning, calibration or evaluation. Validation/test records must never fit calibration. Export is not a training import."}
