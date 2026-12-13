"""Isolated, versioned annotation documents; AI output is never ground truth."""
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import sqlite3
from threading import RLock
import uuid
import zipfile

from PIL import Image
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES
from src.api.annotation_geometry import validate_segmentation, mask_bbox

STATES = {"AI Proposed", "Human Corrected", "Human Verified", "Needs Review"}
PARTS = ("Head", "Body", "Tail")
GRADES = ("Class A", "Class B", "Class C", "Rejected")


def now():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return uuid.uuid4().hex


def valid_box(box, width, height):
    return (isinstance(box, (list, tuple)) and len(box) == 4
            and all(type(v) in (float, int) and math.isfinite(v) for v in box)
            and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)


def class_id(part, grade):
    prefix = "Rejected" if grade == "Rejected" else "Grade_" + grade[-1]
    return next(key for key, value in SOURCE_CLASSES.items() if value == f"{prefix}_{part}")


def validate(doc, trusted=False, require_masks=False, *, connectivity_result=None):
    """Validate whole images, never silently export a partially reviewed image."""
    errors = []
    fish = {f["id"]: f for f in doc["fish"]}
    ids = [a["id"] for a in [*doc["fish"], *doc["parts"]]]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate annotation IDs")
    for kind in ("fish", "parts"):
        boxes_seen = set()
        for row in doc[kind]:
            if not isinstance(row.get("id"), str) or not row["id"] or len(row["id"]) > 128:
                errors.append("Invalid annotation ID")
            if type(row.get("rejected", False)) is not bool:
                errors.append(f'{row["id"]}: rejected must be boolean')
            if not valid_box(row.get("bbox"), doc["width"], doc["height"]):
                errors.append(f'{row["id"]}: invalid original-coordinate bounding box')
            elif trusted and not row.get("rejected"):
                box_key = tuple(row["bbox"])
                if box_key in boxes_seen:
                    errors.append(f'{row["id"]}: duplicate/contradictory bounding box')
                boxes_seen.add(box_key)
            if row.get("status") not in STATES:
                errors.append(f'{row["id"]}: unknown status')
            if trusted and not row.get("rejected") and row.get("status") != "Human Verified":
                errors.append(f'{row["id"]}: human verification required')
            if row.get("segmentation"):
                try:
                    validate_segmentation(row["segmentation"], doc["width"], doc["height"])
                except ValueError as exc:
                    errors.append(f'{row["id"]}: {exc}')
            if require_masks and kind == "parts" and not row.get("rejected"):
                seg = row.get("segmentation")
                if not seg:
                    errors.append(f'{row["id"]}: draw and review the anatomical mask; detector box is not a mask')
                elif require_masks != "any" and (len(seg.get("polygons", [])) != 1 or seg.get("holes")):
                    errors.append(f'{row["id"]}: YOLO needs one connected polygon without holes; split or correct this mask')
    seen = set()
    for row in doc["parts"]:
        if row.get("part") not in PARTS or row.get("grade") not in GRADES:
            errors.append(f'{row["id"]}: invalid anatomical/grade class')
        if row.get("rejected"):
            continue
        owner = fish.get(row.get("fish_id"))
        if not owner or owner.get("rejected"):
            if trusted:
                errors.append(f'{row["id"]}: valid fish owner required')
        if trusted and row.get("association_status") not in {"ASSIGNED", "Human Assigned"}:
            errors.append(f'{row["id"]}: unresolved association')
        key = (row.get("fish_id"), row.get("part"))
        if trusted and key in seen:
            errors.append(f'{row["id"]}: duplicate/contradictory region for this fish')
        seen.add(key)
    for f in doc["fish"]:
        if f.get("rejected"):
            continue
        for part in ("Head", "Body"):
            present = [p for p in doc["parts"] if not p.get("rejected")
                       and p.get("fish_id") == f["id"] and p.get("part") == part]
            absence = f.get("missing", {}).get(part)
            if trusted and absence and present:
                errors.append(f'{f["id"]}: {part} both present and marked missing')
            if trusted and not present and not (absence and absence.get("status") == "Human Verified"
                                                and absence.get("reason", "").strip()):
                errors.append(f'{f["id"]}: verify {part}, or explicitly confirm genuine absence')
    if trusted:
        if require_masks or any(p.get("segmentation") for p in doc["parts"] if not p.get("rejected")):
            from src.api.annotation_topology import assess_connectivity
            connectivity = connectivity_result if connectivity_result is not None else assess_connectivity(doc)
            errors.extend(error["message"] for error in connectivity["errors"])
        if doc.get("verified_negative") and any(not f.get("rejected") for f in doc["fish"]):
            errors.append("Negative-image declaration contradicts present fish")
        if not any(not f.get("rejected") for f in doc["fish"]) and not doc.get("verified_negative"):
            errors.append("No fish: explicitly verify a negative image or add missed fish")
    return errors


class AnnotationStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "images").mkdir(exist_ok=True)
        self.lock = RLock()
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS images(id TEXT PRIMARY KEY, document TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history(image_id TEXT, revision INTEGER, actor TEXT,
                    created TEXT, document TEXT, PRIMARY KEY(image_id, revision));
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS image_references(image_id TEXT, path TEXT, dataset TEXT,
                    PRIMARY KEY(image_id,path));
                CREATE TABLE IF NOT EXISTS predictions(image_id TEXT, cache_key TEXT, created TEXT,
                    document TEXT, PRIMARY KEY(image_id,cache_key));
            ''')

    @staticmethod
    def blank(identity, filename, width, height, image_file):
        return dict(id=identity,filename=filename,width=width,height=height,image_file=image_file,
                    revision=0,status="Needs Review",fish=[],parts=[],masks=[],segmentation={},
                    verified_negative=False,scenario="unclassified",ai_original=None,
                    provenance={},created=now(),human_edited=False,dataset="imported",queue_state="Not Annotated")

    def insert(self, doc, actor):
        with self.lock, self.connection() as db:
            payload=json.dumps(doc,allow_nan=False)
            cursor=db.execute("INSERT OR IGNORE INTO images VALUES (?,?)",(doc["id"],payload))
            if not cursor.rowcount:
                return False
            db.execute("INSERT INTO history VALUES (?,?,?,?,?)",(doc["id"],0,actor,now(),payload))
            return True

    def add_reference(self, identity, path, dataset):
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO image_references VALUES (?,?,?)",(identity,str(Path(path).resolve()),dataset))

    def setting(self,key,default=None):
        with self.connection() as db:
            row=db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self,key,value):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(key,json.dumps(value,allow_nan=False)))

    def cache_prediction(self,identity,key,document):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO predictions VALUES (?,?,?,?)",(identity,key,now(),json.dumps(document,allow_nan=False)))

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.root / "annotations.sqlite3", timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, image_id):
        with self.connection() as db:
            row = db.execute("SELECT document FROM images WHERE id=?", (image_id,)).fetchone()
        if row is None:
            raise KeyError("Annotation image not found")
        doc = json.loads(row[0])
        doc.pop("flagged", None)
        return doc

    def list(self):
        with self.connection() as db:
            # Extract summary fields without loading thousands of full masks/history.
            rows = db.execute('''SELECT id, json_extract(document,'$.filename'),
                json_extract(document,'$.width'),json_extract(document,'$.height'),
                json_extract(document,'$.status'),
                json_extract(document,'$.revision'),json_array_length(document,'$.fish'),
                json_array_length(document,'$.parts'),COALESCE(json_extract(document,'$.dataset'),'imported'),
                COALESCE(json_extract(document,'$.queue_state'),'Needs Review'),
                json_extract(document,'$.source_relative_path'),json_extract(document,'$.baseline_source') FROM images ORDER BY rowid''').fetchall()
        keys = ("id", "filename", "width", "height", "status", "revision", "fish_count", "part_count", "dataset", "queue_state", "source_relative_path", "baseline_source")
        return [dict(zip(keys, r)) for r in rows]

    def import_image(self, raw, filename):
        if len(raw) > 10 * 1024 * 1024:
            raise ValueError("Image exceeds 10 MiB")
        with Image.open(BytesIO(raw)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP", "BMP"}:
                raise ValueError("Use JPEG, PNG, WEBP or BMP")
            w, h = image.size
            if max(w, h) > 4096 or w * h > 16 * 1024 * 1024:
                raise ValueError("Image exceeds 4096 px / 16 megapixels")
            image.load()
            extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp"}[image.format]
            orientation = image.getexif().get(274, 1)
            if orientation != 1:
                raise ValueError("Normalize EXIF orientation on a separate copy first; original coordinates must be explicit")
        image_id = hashlib.sha256(raw).hexdigest()
        with self.lock:
            try:
                return self.get(image_id), False
            except KeyError:
                pass
            path = self.root / "images" / (image_id + extension)
            if not path.exists():
                path.write_bytes(raw)
            doc = dict(id=image_id, filename=Path(filename).name[:240], width=w, height=h,
                       image_file=path.name, revision=0, status="Needs Review", fish=[], parts=[],
                       masks=[], segmentation={"backend": "none", "reason": "SAM 3 unavailable"},
                       verified_negative=False, scenario="unclassified",
                       ai_original=None, provenance={}, created=now())
            with self.connection() as db:
                payload = json.dumps(doc, allow_nan=False)
                db.execute("INSERT INTO images VALUES (?,?)", (image_id, payload))
                db.execute("INSERT INTO history VALUES (?,?,?,?,?)", (image_id, 0, "import", now(), payload))
            return doc, True

    def image_path(self, image_id):
        doc=self.get(image_id)
        if doc.get("image_reference"):
            path=Path(doc["image_reference"]).resolve()
            if not path.is_relative_to(Path(doc["reference_root"]).resolve()):
                raise ValueError("Image reference escapes the registered source folder")
            if not path.is_file():
                raise KeyError("Original image is no longer present at its registered path")
            return path
        return self.root / "images" / doc["image_file"]

    def thumbnail(self, image_id):
        directory = self.root / "thumbnails"
        directory.mkdir(exist_ok=True)
        target = directory / (self.get(image_id)["id"] + ".jpg")
        if not target.exists():
            with self.lock:
                with Image.open(self.image_path(image_id)) as image:
                    image.thumbnail((160, 100))
                    image.convert("RGB").save(target, "JPEG", quality=75)
        return target

    def commit(self, doc, revision, actor):
        with self.lock, self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT document FROM images WHERE id=?", (doc["id"],)).fetchone()
            if current is None:
                raise KeyError("Annotation image not found")
            if json.loads(current[0])["revision"] != revision:
                raise ValueError("Revision conflict: reload before saving")
            doc = deepcopy(doc)
            doc["revision"] = revision + 1
            doc["updated"] = now()
            payload = json.dumps(doc, allow_nan=False)
            db.execute("UPDATE images SET document=? WHERE id=? AND document=?", (payload, doc["id"], current[0]))
            db.execute("INSERT INTO history VALUES (?,?,?,?,?)", (doc["id"], doc["revision"], actor, now(), payload))
        return doc

    def save_human(self, image_id, payload, actor):
        doc = self.get(image_id)
        if not isinstance(payload, dict) or type(payload.get("revision")) is not int:
            raise ValueError("An object with an integer revision is required")
        if not str(actor).strip():
            raise ValueError("Reviewer name is required")
        old_rows = {r["id"]: r for r in [*doc["fish"], *doc["parts"]]}
        for kind in ("fish", "parts"):
            rows = payload.get(kind, [])
            if not isinstance(rows, list) or len(rows) > 1000:
                raise ValueError("Invalid annotation array")
            if any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in rows):
                raise ValueError("Each annotation requires a string ID")
            if not {r["id"] for r in doc[kind]}.issubset({r.get("id") for r in rows}):
                raise ValueError("Reject annotations explicitly; do not delete their provenance")
            cleaned = []
            for incoming in rows:
                if not isinstance(incoming, dict):
                    raise ValueError("Each annotation must be an object")
                row_id = incoming.get("id") or new_id()
                previous = old_rows.get(row_id)
                row = deepcopy(previous) if previous else dict(id=row_id, source="manual", confidence=None)
                for key in ("bbox", "segmentation", "rejected", "status") + (("missing", "rejection_assessment", "whole_fish_grade") if kind == "fish" else ("part", "grade", "fish_id")):
                    if key in incoming:
                        row[key] = incoming[key]
                row.setdefault("status", "Human Corrected")
                row.setdefault("rejected", False)
                if row.get("segmentation"):
                    try:
                        validate_segmentation(row["segmentation"], doc["width"], doc["height"])
                    except ValueError as exc:
                        raise ValueError(f"{row_id}: {exc}") from exc
                    row["bbox"] = mask_bbox(row["segmentation"])
                if kind == "fish" and row.get("rejection_assessment") not in (None, "Not assessed", "Needs review", "Human: no whole-fish rejection", "Human: reject whole fish"):
                    raise ValueError("Unknown whole-fish rejection assessment")
                if kind == "fish" and row.get("whole_fish_grade") not in (None,"Ungraded",*GRADES):
                    raise ValueError("Unknown human whole-fish grade")
                if kind=="fish":
                    row["effective_whole_fish_grade"]="Rejected" if row.get("rejection_assessment")=="Human: reject whole fish" and row["status"]=="Human Verified" else row.get("whole_fish_grade","Ungraded")
                if incoming.get("assistant_cache_key"):
                    with self.connection() as db:
                        preview=db.execute("SELECT document FROM predictions WHERE image_id=? AND cache_key=?",(image_id,incoming["assistant_cache_key"])).fetchone()
                    if not preview and not (previous and previous.get("assistant_cache_key")==incoming["assistant_cache_key"] and previous.get("assistant_provenance")):
                        raise ValueError("The assistant preview reference is missing; regenerate the preview")
                    if preview:row["assistant_provenance"]=json.loads(preview[0])["provenance"]
                    row["assistant_cache_key"]=incoming["assistant_cache_key"]
                changed = not previous or any(row.get(k) != previous.get(k) for k in
                          ("bbox", "segmentation", "part", "grade", "fish_id", "missing", "rejected", "rejection_assessment"))
                if kind == "parts" and (not previous or row.get("fish_id") != previous.get("fish_id")):
                    row["association_status"] = "Human Assigned" if row.get("fish_id") else "UNASSIGNED"
                if kind == "parts" and row["status"] == "Human Verified" and row.get("fish_id"):
                    row["association_status"] = "Human Assigned"
                if changed and row["status"] != "Human Verified":
                    row["status"] = "Human Corrected"
                if changed or row["status"] == "Human Verified":
                    row["reviewer"], row["reviewed_at"] = actor, now()
                cleaned.append(row)
            doc[kind] = cleaned
        value = payload.get("verified_negative", False)
        if type(value) is not bool:
            raise ValueError("verified_negative must be boolean")
        doc["verified_negative"] = value
        doc["scenario"] = str(payload.get("scenario", doc["scenario"]))[:120]
        if "annotation_timing" in payload:
            timing=payload["annotation_timing"]
            seconds=timing.get("view_seconds") if isinstance(timing,dict) else None
            if type(seconds) not in (float,int) or not math.isfinite(seconds) or seconds<0:
                raise ValueError("Invalid annotation timing")
            doc["annotation_timing"]={"view_seconds":seconds,"assisted":bool(timing.get("assisted")),"scope":"elapsed annotation-view time"}
        # Missing declarations are explicit human assertions, never inference results.
        for fish in doc["fish"]:
            missing = fish.get("missing", {})
            if not isinstance(missing, dict) or set(missing) - set(PARTS):
                raise ValueError("Unknown missing region")
            for region, absence in missing.items():
                if not isinstance(absence, dict):
                    raise ValueError("Genuine absence must contain a written reason")
                absence["reason"] = str(absence.get("reason", "")).strip()
                absence.update(status="Human Verified" if absence["reason"] else "Needs Review", reviewer=actor)
        # Parent edits invalidate cached geometry and child ownership on the server,
        # including clients other than the supplied UI.
        changed_parents = {f["id"] for f in doc["fish"] if f["id"] in old_rows
                           and (f.get("bbox") != old_rows[f["id"]].get("bbox") or
                                f.get("segmentation") != old_rows[f["id"]].get("segmentation"))}
        if changed_parents:
            doc["masks"] = [m for m in doc["masks"] if m["fish_id"] not in changed_parents]
            for part in doc["parts"]:
                if part.get("fish_id") in changed_parents:
                    part.update(status="Needs Review", association_status="UNASSIGNED")
        errors = validate(doc)
        if errors:
            raise ValueError("; ".join(errors))
        mask_mode=("any" if payload.get("verification_format")=="coco" else True) if payload.get("verify_segmentation") else False
        from src.api.annotation_topology import assess_connectivity
        doc["connectivity"] = assess_connectivity(doc)
        trusted_errors = validate(doc, trusted=True, require_masks=mask_mode, connectivity_result=doc["connectivity"])
        doc["status"] = "Human Verified" if not trusted_errors and payload.get("verify_image") else "Needs Review"
        doc["validation"] = trusted_errors
        doc["human_edited"]=True
        doc["queue_state"]="Verified" if doc["status"]=="Human Verified" else "In Progress"
        if payload.get("verify_image") and trusted_errors:
            raise ValueError("; ".join(trusted_errors))
        return self.commit(doc, payload["revision"], actor)

    def history(self, image_id):
        self.get(image_id)
        with self.connection() as db:
            return [dict(revision=r[0], actor=r[1], created=r[2], document=json.loads(r[3])) for r in
                    db.execute("SELECT revision,actor,created,document FROM history WHERE image_id=? ORDER BY revision", (image_id,))]

    def export(self, segmentation=False):
        output = BytesIO()
        included, unresolved = [], []
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in self.list():
                doc = self.get(item["id"])
                errors = validate(doc, trusted=True, require_masks=segmentation)
                if errors or doc["status"] != "Human Verified":
                    unresolved.append({"image_id": doc["id"], "filename": doc["filename"],
                                       "reasons": errors or ["Image not verified"], "document": doc})
                    continue
                labels = []
                for part in doc["parts"]:
                    if part.get("rejected"):
                        continue
                    if segmentation:
                        ring = part["segmentation"]["polygons"][0]
                        values = [v for x, y in ring for v in (x/doc["width"], y/doc["height"])]
                        labels.append(str(class_id(part["part"], part["grade"])) + " " + " ".join(f"{v:.10f}" for v in values))
                        continue
                    x1, y1, x2, y2 = part["bbox"]
                    values = ((x1+x2)/2/doc["width"], (y1+y2)/2/doc["height"],
                              (x2-x1)/doc["width"], (y2-y1)/doc["height"])
                    labels.append(str(class_id(part["part"], part["grade"])) + " " + " ".join(f"{v:.10f}" for v in values))
                export_name=doc["id"]+Path(doc["image_file"]).suffix.lower()
                archive.write(self.image_path(doc["id"]), "images/" + export_name)
                archive.writestr("labels/" + doc["id"] + ".txt", "\n".join(labels) + ("\n" if labels else ""))
                archive.writestr("metadata/" + doc["id"] + ".json", json.dumps(doc, indent=2))
                included.append(doc["id"])
            archive.writestr("data.yaml", "path: .\ntrain: images\n# Assign independent train/val/test groups before training.\nnames:\n" +
                             "".join(f"  {i}: {name}\n" for i, name in SOURCE_CLASSES.items()))
            archive.writestr("unresolved.json", json.dumps(unresolved, indent=2))
            archive.writestr("manifest.json", json.dumps({"schema_version": 2, "format": "YOLO segmentation polygons normalized" if segmentation else "YOLO detection XYWH normalized",
                              "verified_images": included, "unresolved_images": len(unresolved),
                              "classes": SOURCE_CLASSES,"source_classes":(self.setting("baseline") or {}).get("categories",[]), "generated": now()}, indent=2))
        return output.getvalue()
