"""Offline reference distributions; never automatically enable a grading rule.

Run ``python -m src.evaluation.head_geometry_reference --template labels.json``
to create a manifest, then --manifest labels.json --output report.json once
independent reviewers have supplied verified mask measurements and labels.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from src.inference.mathematical_head_geometry import FEATURES, METHOD


def build_reference_report(manifest):
    rows = manifest.get("examples", [])
    if not rows:
        return {"status": "awaiting_independently_verified_labels", "method": METHOD,
                "calibrated": False, "runtime_activation": False, "metrics": None,
                "reference_distributions": None}
    groups, identities = {}, set()
    for row in rows:
        if (row.get("label") not in {"intact", "headless"}
                or row.get("split") not in {"reference", "calibration", "test"}
                or row.get("verified") is not True or not row.get("reviewer")
                or row.get("mask_ownership_verified") is not True
                or row.get("orientation_verified") is not True
                or row.get("method") != METHOD):
            raise ValueError("Every row needs a verified label, reviewer, owned mask, orientation, method and split")
        for field in ("specimen_id", "image_sha256", "capture_session_id"):
            identity = row.get(field)
            if not isinstance(identity, str) or not identity.strip():
                raise ValueError(f"Missing independence identity: {field}")
            key = field, identity
            if key in groups and groups[key] != row["split"]:
                raise ValueError(f"Leakage across splits: {field}")
            groups[key] = row["split"]
        identity = row["image_sha256"], row["specimen_id"]
        if identity in identities:
            raise ValueError("Duplicate specimen/image measurements")
        identities.add(identity)
        values = [row.get("features", {}).get(key) for key in FEATURES]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise ValueError("All six frozen geometry features must be finite numbers")
    buckets = {(split, label): np.asarray([[r["features"][k] for k in FEATURES]
        for r in rows if r["split"] == split and r["label"] == label], dtype=float)
        for split in ("reference", "calibration", "test") for label in ("intact", "headless")}
    if any(len(v) < 5 for v in buckets.values()):
        raise ValueError("At least five independent examples per label per split are required; this is a workflow minimum, not statistical sufficiency")
    pooled = np.concatenate([buckets["reference", label] for label in ("intact", "headless")])
    scale = np.maximum(np.percentile(pooled, 75, axis=0) - np.percentile(pooled, 25, axis=0), 1e-6)
    centers = {label: np.median(buckets["reference", label], axis=0) for label in ("intact", "headless")}

    def score(values):
        # Positive means closer to the headless reference median. It is not a probability.
        return np.mean(((values - centers["intact"]) / scale) ** 2, axis=1) - np.mean(((values - centers["headless"]) / scale) ** 2, axis=1)

    # The held-out test never chooses the threshold. Strict > excludes every
    # calibration intact specimen, but provides no population safety guarantee.
    threshold = float(max(0., np.max(score(buckets["calibration", "intact"]))))
    tp = int(np.count_nonzero(score(buckets["test", "headless"]) > threshold))
    fp = int(np.count_nonzero(score(buckets["test", "intact"]) > threshold))
    positives, negatives = len(buckets["test", "headless"]), len(buckets["test", "intact"])
    return {"status": "offline_reference_available", "method": METHOD, "calibrated": True,
        "runtime_activation": False, "features": list(FEATURES), "pooled_reference_iqr_scale": scale.tolist(),
        "reference_distributions": {label: {"count": len(buckets["reference", label]), "median": centers[label].tolist(),
            "q25": np.percentile(buckets["reference", label], 25, axis=0).tolist(),
            "q75": np.percentile(buckets["reference", label], 75, axis=0).tolist()} for label in centers},
        "score_definition": "Squared standardized distance to intact median minus distance to headless median; not probability",
        "threshold": threshold, "decision_operator": ">",
        "threshold_basis": "Nonnegative maximum intact calibration score; no held-out threshold selection",
        "metrics_scope": "Geometry score only on verified resolvable masks; not end-to-end grading accuracy",
        "metrics": {"true_positive": tp, "false_positive": fp, "false_negative": positives - tp,
            "true_negative": negatives - fp, "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / positives, "false_rejection_rate": fp / negatives},
        "limitations": "Sample estimates only. Collect representative independent data and assess uncertainty before runtime activation; all existing safety gates remain mandatory."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.template:
        template = {"method": METHOD, "examples": [], "required_row_fields": ["label", "split", "verified",
            "reviewer", "mask_ownership_verified", "orientation_verified", "method", "specimen_id",
            "image_sha256", "capture_session_id", "features"], "feature_names": list(FEATURES),
            "instructions": "Use independently reviewed intact/headless masks. Keep capture sessions, images and specimens disjoint across reference/calibration/test. Do not treat detector predictions as ground truth."}
        with args.template.open("x", encoding="utf-8") as stream:
            json.dump(template, stream, indent=2, allow_nan=False)
    elif args.manifest and args.output:
        report = build_reference_report(json.loads(args.manifest.read_text(encoding="utf-8-sig")))
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    else:
        parser.error("Use --template PATH or --manifest PATH --output PATH")


if __name__ == "__main__":
    main()
