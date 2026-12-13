"""Local registration and lossless seed import, independent from inference."""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import zipfile
import argparse

from PIL import Image
from src.api.annotation_classes import compatibility
from src.api.annotation_geometry import mask_bbox, validate_segmentation
from src.api.dataset_annotation_store import now

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def group_for(filename):
    match = re.search(r"WIN_(\d{8})_", filename)
    return "capture_date:" + match.group(1) if match else "filename:" + re.sub(r"(?:_jpg|_png)?[._]rf[._].*$", "", Path(filename).stem)


def discover(project):
    repository = Path(project).parents[1]
    roots = [p for p in repository.iterdir() if p.is_dir() and " ".join(p.name.split()).upper() == "NEW DATASET"]
    return {"raw": roots[0] if len(roots) == 1 else None,
            "baseline": repository / "Fish_Annotations_Cleaned.zip"}


def register_raw(store, folder, progress=None):
    folder = Path(folder).resolve()
    count, duplicates, failed, records = 0, 0, [], []
    for file in sorted(folder.rglob("*")):
        if not file.is_file() or file.suffix.lower() not in EXTENSIONS:
            continue
        count += 1
        try:
            identity = sha256(file)
            with Image.open(file) as image:
                width, height = image.size
                orientation = image.getexif().get(274, 1)
            if max(width, height) > 4096 or width*height > 16*1024*1024 or orientation != 1:
                raise ValueError("Unsupported size or EXIF orientation; original is preserved for review")
            doc = store.blank(identity, file.name, width, height, file.name)
            doc.update(image_reference=str(file), reference_root=str(folder), dataset="raw", queue_state="Not Annotated",
                       capture_group=group_for(file.name), source_relative_path=file.relative_to(folder).as_posix())
            created = store.insert(doc, "raw folder registration")
            duplicates += not created
            records.append({"sha256": identity, "path": str(file)})
            store.add_reference(identity, file, "raw")
        except (OSError, ValueError) as exc:
            failed.append({"path": str(file), "error": str(exc)})
        if progress and count % 50 == 0:
            progress({"scanned": count, "duplicates": duplicates, "failed": len(failed)})
    report = {"folder": str(folder), "files": count, "unique_images": count-duplicates-len(failed),
              "duplicate_references": duplicates, "failures": failed, "registered_at": now(),
              "source_images_copied": 0}
    store.set_setting("raw_registration", report)
    return report


def inspect_zip(path):
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read("clean_segmentation.json"))
        mapping = compatibility(data["categories"])
        kinds = Counter(type(a.get("segmentation")).__name__ for a in data["annotations"])
        return {"zip_path": str(Path(path).resolve()), "zip_sha256": sha256(path),
                "images": len(data["images"]), "annotations": len(data["annotations"]),
                "geometry_types": dict(kinds), "categories": data["categories"],
                "compatibility": list(mapping.values()),
                "class_counts": dict(Counter(mapping[a["category_id"]]["source_name"] for a in data["annotations"])),
                "has_partitions": any(k in data for k in ("train", "val", "test")),
                "cleaning_report": json.loads(archive.read("cleaning_report.json")),
                "readme": archive.read("README.txt").decode("utf-8")}


def import_baseline(store, path):
    """Keep the exact source JSON and polygons; unknown ownership stays unknown."""
    report = inspect_zip(path)
    target = store.root / "baseline" / report["zip_sha256"]
    target.mkdir(parents=True, exist_ok=True)
    errors, imported = [], 0
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read("clean_segmentation.json"))
        mapping = compatibility(data["categories"])
        by_image = {}
        for ann in data["annotations"]:
            by_image.setdefault(ann["image_id"], []).append(ann)
        for name in ("clean_segmentation.json", "provenance.json", "cleaning_report.json", "README.txt", "near_duplicate_candidates.csv"):
            if name in archive.namelist():
                output = target / name
                if not output.exists():
                    output.write_bytes(archive.read(name))
        provenance = {row["image"]: row for row in json.loads(archive.read("provenance.json"))}
        manifest = []
        for image in data["images"]:
            member = image["file_name"]
            safe = PurePosixPath(member)
            if safe.is_absolute() or ".." in safe.parts or not str(safe).startswith("images/"):
                raise ValueError("Unsafe baseline image member")
            raw = archive.read(member)
            identity = hashlib.sha256(raw).hexdigest()
            # Store one content-addressed copy, or reuse a registered original reference.
            try:
                existing = store.get(identity)
                image_path = store.image_path(identity)
            except KeyError:
                image_path = store.root / "images" / (identity+safe.suffix.lower())
                if not image_path.exists():
                    image_path.write_bytes(raw)
                existing = None
            doc = store.blank(identity, safe.name, image["width"], image["height"], image_path.name)
            source = provenance.get(member, {})
            names = source.get("sources", [])
            groups = sorted({group_for(Path(n).name) for n in names})
            doc.update(dataset="baseline", queue_state="Needs Review", baseline_source=report["zip_sha256"],
                       capture_group=groups[0] if len(groups) == 1 else "source:"+identity,
                       source_provenance=source, source_image_id=image["id"],
                       source_annotation_trust="Cleaned source masks; completeness and ownership not yet confirmed")
            doc["unconverted_source_annotations"]=[]
            if existing and existing.get("image_reference"):
                doc.update(image_reference=existing["image_reference"], reference_root=existing["reference_root"])
            for ann in by_image.get(image["id"], []):
                mapped = mapping[ann["category_id"]]
                segmentation = ann.get("segmentation")
                if not isinstance(segmentation, list):
                    errors.append({"annotation_id": ann["id"], "error": "RLE retained in source; excluded from polygon conversion"})
                    continue
                value = {"polygons": [[[float(v) for v in ring[i:i+2]] for i in range(0,len(ring),2)] for ring in segmentation], "holes": []}
                try:
                    validate_segmentation(value, image["width"], image["height"])
                except ValueError as exc:
                    errors.append({"annotation_id": ann["id"], "error": str(exc)})
                    doc["unconverted_source_annotations"].append(deepcopy(ann))
                    continue
                class_name = mapped["class_name"]
                doc["parts"].append(dict(id="seed-"+str(ann["id"]), bbox=mask_bbox(value), segmentation=value,
                    part=class_name.rsplit("_",1)[1], grade="Rejected" if class_name.startswith("Rejected") else "Class "+class_name.split("_")[1],
                    fish_id=None, confidence=None, status="Needs Review", source="Cleaned baseline mask",
                    association_status="UNASSIGNED", rejected=False, source_category=mapped,
                    source_annotation_id=ann["id"], source_mask_verified=False))
            image_errors=[e for e in errors if e.get("annotation_id") in {a["id"] for a in by_image.get(image["id"],[])}]
            if image_errors:
                doc["baseline_conversion_issues"]=image_errors
            if existing:
                if not existing.get("human_edited") and existing.get("ai_original") is None and not existing.get("fish") and not existing.get("parts"):
                    for key in ("parts","baseline_source","source_provenance","source_image_id","source_annotation_trust","baseline_conversion_issues","unconverted_source_annotations"):
                        if key in doc:existing[key]=deepcopy(doc[key])
                    existing["queue_state"]="Needs Review"
                    store.commit(existing,existing["revision"],"cleaned baseline mask import")
                    imported+=1
                elif existing.get("baseline_source") and not existing.get("unconverted_source_annotations") and doc["unconverted_source_annotations"]:
                    existing["unconverted_source_annotations"]=doc["unconverted_source_annotations"]
                    store.commit(existing,existing["revision"],"preserve source geometry requiring review")
            else:
                imported += store.insert(doc, "cleaned baseline import")
            manifest.append({"id": identity, "source_image_id": image["id"], "image_path": str(image_path),
                             "capture_groups": groups, "polygons": len(doc["parts"]), "document": doc})
        (target / "index.json").write_text(json.dumps(manifest, allow_nan=False), encoding="utf-8")
    report.update(imported_images=imported, polygon_conversion_issues=errors, archive=str(target),
                  training_certified=False, fish_ownership_present=False)
    (target / "inspection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    store.set_setting("baseline", report)
    return report


def scan_near_duplicates(store,progress=None):
    buckets={};pairs=[];checked=0
    for row in store.list():
        try:
            with Image.open(store.image_path(row["id"])) as image:
                image.draft("RGB",(256,256))
                pixels=list(image.convert("L").resize((9,8)).getdata())
            bits=0
            for y in range(8):
                for x in range(8):bits=(bits<<1)|int(pixels[y*9+x]>pixels[y*9+x+1])
            keys=[(offset,(bits>>offset)&8191) for offset in (0,13,26,39,52)]
            candidates={entry for key in keys for entry in buckets.get(key,[])}
            for identity,other in candidates:
                distance=(bits^other).bit_count()
                if distance<=4 and len(pairs)<5000:pairs.append({"a":row["id"],"b":identity,"distance":distance})
            for key in keys:buckets.setdefault(key,[]).append((row["id"],bits))
            checked+=1
            if progress and checked%100==0:progress({"checked":checked,"candidates":len(pairs)})
        except (OSError,ValueError):continue
    result={"images_checked":checked,"method":"64-bit difference hash, Hamming distance <=4; candidates require human review","pairs":pairs,"created":now()}
    store.set_setting("near_duplicates",result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args()
    from src.api.dataset_annotation_store import AnnotationStore
    store=AnnotationStore(args.project/"data/annotation_workspace")
    resources=discover(args.project)
    if resources["raw"]:
        print(json.dumps(register_raw(store,resources["raw"],lambda r:print(json.dumps(r),flush=True))),flush=True)
    if resources["baseline"].is_file():
        report=import_baseline(store,resources["baseline"])
        print(json.dumps({k:v for k,v in report.items() if k not in {"readme","polygon_conversion_issues"}}),flush=True)
        print("Baseline conversion issues:",len(report["polygon_conversion_issues"]),flush=True)


if __name__=="__main__":
    main()
