"""Measure Model 1 Rejected confidence on source-bound reviewed still images."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from src.inference.model_registry import ModelRegistry
from src.inference.yolo_fish_detector import YoloFishDetector, _iou


def reviewed_images(archive, role, project):
    rows = json.loads(archive.read(f"ground_truth/{role}/reference_records.json"))
    by_image = defaultdict(list)
    for row in rows:
        if (row.get("label_scope") == "annotator_verified_whole_fish_grade"
                and row.get("annotation_eligibility", {}).get("verified_whole_fish_grade_eligible") is True
                and row.get("split_guard", {}).get("quarantined") is False
                and row.get("parent_bbox") and row.get("capture_group")):
            by_image[row["image_sha256"]].append(row)
    for digest, annotations in sorted(by_image.items()):
        recorded = Path(annotations[0]["image_path"])
        path = project.joinpath(*recorded.parts[-3:])
        if not path.is_file():
            raise ValueError(f"Reviewed source image is unavailable: {path}")
        pixels = path.read_bytes()
        if sha256(pixels).hexdigest() != digest:
            raise ValueError(f"Reviewed source digest mismatch: {path}")
        image = cv2.imdecode(np.frombuffer(pixels, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Could not decode reviewed source: {path}")
        yield image, annotations


def evaluate(detector, images, thresholds):
    scores = {t: {"correct_rejections": 0, "incorrect_rejections": 0, "unmatched_reject_predictions": 0}
              for t in thresholds}
    reviewed_normal = reviewed_rejected = image_count = 0
    groups = set()
    for image, records in images:
        image_count += 1
        groups.update(row["capture_group"] for row in records)
        reviewed_rejected += sum(row["grade"] == "Rejected" for row in records)
        reviewed_normal += sum(row["grade"] != "Rejected" for row in records)
        unmatched = set(range(len(records)))
        predictions = detector.detect(image)
        for prediction in sorted(predictions, key=lambda p: p.confidence, reverse=True):
            if prediction.source_class_id != 1:
                continue
            eligible_thresholds = [t for t in thresholds if prediction.confidence >= t]
            if not eligible_thresholds:
                break
            matches = sorted(((_iou(prediction.bbox, records[index]["parent_bbox"]), index) for index in unmatched), reverse=True)
            if not matches or matches[0][0] < .5 or (len(matches) > 1 and matches[0][0] - matches[1][0] < .05):
                outcome = "unmatched_reject_predictions"
            else:
                index = matches[0][1]
                unmatched.remove(index)
                outcome = "correct_rejections" if records[index]["grade"] == "Rejected" else "incorrect_rejections"
            for threshold in eligible_thresholds:
                scores[threshold][outcome] += 1
    return {"images": image_count, "capture_groups": len(groups), "reviewed_normal": reviewed_normal,
            "reviewed_rejected": reviewed_rejected, "thresholds": scores}, groups


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--thresholds", type=float, nargs="+", default=[.8, .85, .9, .95])
    args = parser.parse_args(argv)
    if any(not 0 < value <= 1 for value in args.thresholds):
        parser.error("Thresholds must lie in (0, 1].")
    project = Path(__file__).resolve().parents[2]
    registry = ModelRegistry(project)
    entry = registry.get_model(registry.get_default_model1_id())
    detector = YoloFishDetector(registry.resolve_checkpoint_path(entry.id), device=args.device,
                                image_size=entry.input_size, confidence_threshold=min(args.thresholds))
    if not detector.load() or tuple(name.strip().casefold() for name in detector.class_names) != ("fish", "rejected"):
        raise RuntimeError(detector.error or "The configured checkpoint does not have Fish and Rejected classes.")
    report = {"checkpoint": detector.model_path.name, "checkpoint_sha256": detector.checkpoint_sha256_full,
              "scope": "Reviewed still-image threshold audit. Temporal precision and training independence are unestablished."}
    with ZipFile(args.archive) as archive:
        for role in ("validation", "held_out_test"):
            result, groups = evaluate(detector, reviewed_images(archive, role, project), args.thresholds)
            report[role] = result
            if role == "validation":
                validation_groups = groups
            else:
                report["shared_capture_groups"] = len(groups & validation_groups)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
