"""Browse the local split COCO archives and index graded images on demand."""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from src.annotation.primary_baseline import (
    CATEGORY_ALIASES, _category_mapping, _group_metadata, _json, _member_name, _members, _read_source, _set_profile,
    _sha_file, primary_profile, source_annotations,
)
from src.annotation.store import AnnotationError, NotFound

GRADED_ID = "tamban-corrected-20261201"
DETECTION_ID = "fish-defect-detection-v5"
SPLITS = ("train", "valid", "test")
ARCHIVES = {
    GRADED_ID: ("Tamban Corrected · Graded Segmentation", "2026-12-01", 1089),
    DETECTION_ID: ("Fish Defect Detection v5", "2026-12-03", 4267),
}


def archive_path(project, dataset_id):
    project = Path(project)
    if dataset_id == GRADED_ID:
        return project / "notebooks" / "tamban_dataset_corrected.coco.zip"
    if dataset_id == DETECTION_ID:
        return project.parent.parent / "Fish Defect Detection.v5i.coco.zip"
    raise NotFound("Unknown local COCO archive.")


def archive_catalog(project):
    return [
        {"id": dataset_id, "name": name, "release_date": date, "source_image_count": count,
         "generation": "latest", "source_type": "split_coco_archive", "status": "ready",
         "annotation_task": "graded_segmentation" if dataset_id == GRADED_ID else "detection",
         "primary": False, "training_certified": False, "reference_eligible": False}
        for dataset_id, (name, date, count) in ARCHIVES.items()
        if archive_path(project, dataset_id).is_file()
    ]


@lru_cache(maxsize=2)
def _archive_index(path, dataset_id, size, mtime):
    images, data = {}, {}
    with ZipFile(path) as archive:
        members = _members(archive)
        for split in SPLITS:
            source_entry = f"{split}/_annotations.coco.json"
            raw, content = _read_source(archive, members[source_entry])
            source_hash = hashlib.sha256(raw).hexdigest()
            annotations = defaultdict(list)
            for annotation in content["annotations"]:
                annotations[annotation["image_id"]].append(annotation)
            data[split] = (raw, source_hash, {c["id"]: c for c in content["categories"]}, annotations)
            for image in content["images"]:
                member = split + "/" + _member_name(image["file_name"])
                if member not in members:
                    raise ValueError(f"COCO image missing from archive: {member}")
                key = f"{dataset_id}:{split}:{source_hash}:{image['id']}"
                identity = "coco-source-" + hashlib.sha256(key.encode()).hexdigest()[:24]
                images[identity] = (split, member, image)
    groups = {}
    if dataset_id == GRADED_ID:
        # The COCO IDs repeat by split. Use member paths and the preserved
        # capture names, keeping correlated captures in the strongest holdout.
        provenance = [{"image": member, "original_splits": [split],
                       "sources": [image.get("extra", {}).get("name") or Path(member).name]}
                      for split, member, image in images.values()]
        groups = _group_metadata([{"file_name": member} for _, member, _ in images.values()],
                                 provenance, [], dataset_id)
    return images, data, groups


def load_archive(project, dataset_id):
    path = archive_path(project, dataset_id)
    if not path.is_file():
        raise NotFound("This local COCO archive is unavailable.")
    stat = path.stat()
    try:
        return path, _archive_index(path, dataset_id, stat.st_size, stat.st_mtime_ns)
    except (BadZipFile, KeyError, TypeError, ValueError) as error:
        raise AnnotationError(f"Could not read this COCO archive: {error}") from error


def image_rows(index):
    images, data, _ = index
    for identity, (split, _, image) in images.items():
        yield {"image_id": identity, "file_name": image["file_name"], "split": split,
               "annotation_count": len(data[split][3].get(image["id"], []))}


def image_entry(index, image_id):
    try:
        return index[0][image_id]
    except KeyError as error:
        raise NotFound("COCO image not found in this archive.") from error


def image_details(index, image_id):
    split, _, image = image_entry(index, image_id)
    _, _, categories, annotations = index[1][split]
    objects = annotations.get(image["id"], [])
    return {"image": image, "split": split, "labels": Counter(categories[a["category_id"]]["name"] for a in objects),
            "objects": [{"class_name": categories[a["category_id"]]["name"], "bbox": a.get("bbox")} for a in objects]}


def image_bytes(path, member):
    try:
        with ZipFile(path) as archive:
            entry = archive.getinfo(member)
            if entry.file_size > 40 * 1024 * 1024:
                raise AnnotationError("COCO image exceeds the 40 MiB image limit.")
            return archive.read(entry)
    except (BadZipFile, KeyError) as error:
        raise AnnotationError("COCO image is missing or its archive member is corrupt.") from error


def index_graded_image(store, path, index, image_id):
    """Import an immutable original and masks without copying the whole archive."""
    split, member, image = image_entry(index, image_id)
    raw, source_hash, categories, annotations = index[1][split]
    mapping, _ = _category_mapping(store, categories.values(), rename_aliases=False)
    originals = annotations.get(image["id"], [])
    with store.connection(write=True) as db:
        try:
            return store._get(db, image_id)
        except NotFound:
            pass
        document = store._image_document(image_bytes(path, member), image["file_name"], image_id)
        if (document["width"], document["height"]) != (image["width"], image["height"]):
            raise AnnotationError("Image dimensions disagree with original COCO metadata.")
        baseline_path = store._artifact("baselines", raw, ".coco.json")
        document.update(dataset_id=GRADED_ID, source_record=image, split=split,
                        baseline={"path": baseline_path, "sha256": source_hash, "source_image_id": image["id"],
                                  "source_path": str(path), "source_entry": f"{split}/_annotations.coco.json",
                                  "source_member": member, "dataset_id": GRADED_ID, "revision": 1, "split": split})
        document["annotations"], errors = source_annotations(store, document, originals, mapping, categories)
        document["status"] = "unreviewed" if errors else "manual_verified"
        document["metadata"] = {"dataset_id": GRADED_ID, **index[2][member],
                                "source_annotation_count": len(originals), "source_validation_errors": errors}
        return store._persist(db, document)


def activate_graded_archive(store, path, index):
    """Promote the current archive and publish only training-source references."""
    current = primary_profile(store)
    digest = _sha_file(path)
    if current and current.get("dataset_id") == GRADED_ID and current.get("source_sha256") == digest:
        return current
    if any(entry["id"] == GRADED_ID and entry.get("source_sha256") not in (None, digest)
           for entry in store.datasets()["datasets"]):
        raise AnnotationError("Restore the registered graded archive before selecting it as the learning baseline.")
    images, data, groups = index
    raw, source_hash, categories, annotations = data["train"]
    source_names = {key: item["name"] for key, item in categories.items()}
    for split in ("valid", "test"):
        # A held-out split can lack class instances, but must reuse the same
        # category IDs and meanings as the training split.
        if {key: item["name"] for key, item in data[split][2].items()} != source_names:
            raise AnnotationError("Archive splits do not use the same graded taxonomy.")
    semantic_names = {key: CATEGORY_ALIASES.get(name, name) for key, name in source_names.items()}
    sources = defaultdict(list)
    for identity, (split, member, image) in images.items():
        if split != "train" or groups[member]["protected_split"] != "train":
            continue
        for annotation in annotations.get(image["id"], []):
            area = annotation.get("area")
            image_area = image["width"] * image["height"]
            if annotation.get("segmentation") and isinstance(area, (float, int)) and 0 < area <= image_area:
                sources[semantic_names[annotation["category_id"]]].append({
                    "annotation_id": annotation["id"], "image_id": identity, "split": "train",
                    "area_fraction": area / image_area,
                })
    if not sources:
        raise AnnotationError("No training-only graded source geometry is available for reference.")
    _, mappings = _category_mapping(store, categories.values(), rename_aliases=False)
    baseline_path = store._artifact("baselines", raw, ".coco.json")
    descriptor = {"schema_version": "manual-anatomy-reference-v1", "dataset_id": GRADED_ID,
                  "annotation_unit": "fish_part", "whole_fish_ground_truth_available": False,
                  "source_splits": ["train"], "sources": [{"path": baseline_path, "sha256": source_hash}],
                  "classes": sources}
    reference_path = store._artifact("baselines", _json(descriptor).encode(), ".reference.json")
    name, date, _ = ARCHIVES[GRADED_ID]
    profile = {"dataset_id": GRADED_ID, "name": name, "release_date": date, "generation": "latest",
               "source_type": "split_coco_archive", "annotation_task": "graded_segmentation", "source_path": str(path),
               "source_sha256": digest, "baseline_sha256": source_hash, "baseline_path": baseline_path,
               "reference_profile_path": reference_path, "category_mapping": mappings, "status": "ready",
               "source_image_count": len(images), "split_counts": dict(Counter(split for split, _, _ in images.values())),
               "reference_eligible": True, "training_certified": False,
               "annotation_scope": "manual_anatomical_parts; whole_fish_ownership_unverified"}
    _set_profile(store, profile)
    return profile
