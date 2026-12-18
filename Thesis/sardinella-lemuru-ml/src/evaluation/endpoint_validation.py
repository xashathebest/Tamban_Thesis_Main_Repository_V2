"""Validate expert endpoint records and score predictions without inferring absence from missing parts."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

LABELS = {"severed_head", "intact_head", "damaged_head", "occluded_head", "tail_endpoint"}
SPLITS = ("train", "val", "test")
IDENTITY = ("image_sha256", "specimen_id", "capture_session_id")
FIELDS = (*IDENTITY, "split", "instance_id", "endpoint", "label", "reviewer", "review_id", "verified")


def validated_splits(rows):
    groups = {name: [] for name in SPLITS}
    assigned = {}
    seen = set()
    for raw in rows:
        row = {k: str(raw.get(k) or "").strip() for k in FIELDS}
        if (not all(row.values()) or row["split"] not in groups or row["label"] not in LABELS
                or row["endpoint"] not in {"Head", "Tail"}
                or (row["endpoint"] == "Tail") != (row["label"] == "tail_endpoint")
                or row["verified"].lower() != "true"
                or not re.fullmatch("[0-9a-f]{64}", row["image_sha256"])):
            raise ValueError("Expected a verified endpoint with specimen, capture, source and reviewer identity")
        for field in IDENTITY:
            key = (field, row[field].casefold())
            if assigned.setdefault(key, row["split"]) != row["split"]:
                raise ValueError(f"{field} crosses splits")
        for key in ("instance_id", "specimen_id"):
            identity = (row["image_sha256"], key, row[key], row["endpoint"])
            if identity in seen:
                raise ValueError("Duplicate or conflicting endpoint")
            seen.add(identity)
        groups[row["split"]].append(row)
    return groups


def evaluate(rows, predictions):
    """Predictions must be matched by reviewed source image and instance, never order."""
    by_id = {}
    for item in predictions:
        key = (item["image_sha256"], str(item["instance_id"]))
        if key in by_id:
            raise ValueError("Duplicate prediction")
        by_id[key] = item
    counts = Counter()
    for row in rows:
        if row["endpoint"] != "Head":
            continue
        pred = by_id.get((row["image_sha256"], row["instance_id"]))
        if not pred or not pred.get("grade") or not pred.get("reason"):
            raise ValueError("Every reviewed Head needs a matched decision, including holds")
        rejected = pred["reason"] == "RJ_CONFIRMED_HEAD_ABSENCE"
        if rejected and pred["grade"] != "Rejected":
            raise ValueError("Inconsistent head absence verdict")
        counts["observations"] += 1
        counts["ungraded"] += pred["grade"] == "Ungraded"
        if row["label"] == "occluded_head":
            counts["occluded"] += 1
            counts["occluded_rejections"] += rejected
        elif row["label"] == "severed_head":
            counts["tp" if rejected else "fn"] += 1
        else:
            counts["fp" if rejected else "tn"] += 1

    def rate(n, d):
        return counts[n] / d if d else None

    return dict(counts=dict(counts), precision=rate("tp", counts["tp"]+counts["fp"]),
                recall=rate("tp", counts["tp"]+counts["fn"]),
                false_rejection_rate=rate("fp", counts["fp"]+counts["tn"]),
                occlusion_rejection_rate=rate("occluded_rejections", counts["occluded"]),
                ungraded_rate=rate("ungraded", counts["observations"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviews", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.reviews.open(encoding="utf-8-sig", newline="") as f:
        groups = validated_splits(csv.DictReader(f))
    predictions = json.loads(args.predictions.read_text(encoding="utf-8-sig"))
    reports = {name: evaluate(groups[name], predictions) for name in ("val", "test")}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, group in groups.items():
        (args.output/f"{name}.json").write_text(json.dumps(group, indent=2))
    (args.output/"endpoint_metrics.json").write_text(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()

