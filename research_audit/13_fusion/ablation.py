"""Paired evaluation of frozen decisions. Never import diagnostic predictions as truth."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "06_grading_validation"))
from validate import CLASSES, metrics

PROFILES = ("100_0", "70_30", "60_40", "50_50")
REPLAY_MODES = tuple((p, "quick") for p in PROFILES) + (("60_40", "full"),)
ROLES = ("training", "calibration_reference", "validation", "held_out_test")
KEYS = ("physical_specimen_id", "source_group", "source_sha256")
FIELDS = ("split", *KEYS, "physical_specimen_identity_verified", "human_verified", "reviewer",
          "label_scope", "truth", *PROFILES, *("changed_"+p for p in PROFILES[1:]))


def evaluate(rows):
    """One row per specimen/view. All decisions in a row must come from that view."""
    seen, held, counts = {}, [], Counter()
    test_ids = set()
    for i, row in enumerate(rows, 2):
        role = row.get("split")
        if (role not in ROLES or row.get("physical_specimen_identity_verified") != "true"
                or not re.fullmatch("[a-fA-F0-9]{64}", row.get("source_sha256") or "")):
            raise ValueError(f"Invalid partition or unverified specimen/source at row {i}")
        counts[role] += 1
        for key in KEYS:
            value = (row.get(key) or "").strip().casefold()
            if value in {"", "unknown", "none", "n/a", "unverified"}:
                raise ValueError(f"Unresolved {key} at row {i}")
            if seen.setdefault((key, value), role) != role:
                raise ValueError(f"Cross-split leakage by {key} at row {i}")
        if role != "held_out_test":
            continue
        specimen = row["physical_specimen_id"].strip().casefold()
        if specimen in test_ids:
            raise ValueError(f"Duplicate test specimen at row {i}")
        test_ids.add(specimen)
        if (row.get("human_verified") != "true" or not (row.get("reviewer") or "").strip()
                or row.get("label_scope") != "annotator_verified_whole_fish_grade"
                or row.get("truth") not in CLASSES):
            raise ValueError(f"Unverified whole-fish truth at row {i}")
        for name in PROFILES:
            if row.get(name) not in (*CLASSES, "Ungraded"):
                raise ValueError(f"Missing or invalid paired decision at row {i}")
            if name != "100_0":
                changed = row.get("changed_"+name)
                if changed not in ("true", "false") or (changed == "true") != (row[name] != row["100_0"]):
                    raise ValueError(f"Non-feature difference or inconsistent trace at row {i}")
        held.append(row)
    if held and set(counts) != set(ROLES):
        raise ValueError("Require training, calibration, validation and test inventories")
    scores = {}
    for name in PROFILES:
        result = metrics(held, name)
        if result:
            changes = [r for r in held if r.get("changed_"+name) == "true"]
            correct = sum(r[name] == r["truth"] for r in changes)
            result.update(rejected_recall=result["per_class"]["Rejected"]["recall"],
                          correct_assisted_changes=correct, incorrect_assisted_changes=len(changes)-correct)
        scores[name] = result
    return dict(status="evaluated" if held else "no_verified_held_out_specimens",
                partition_rows={r: counts[r] for r in ROLES}, profiles=scores)


def diagnostics(runs):
    """Operational counts and pairing only. No label inference."""
    pairs, summary = {}, {}
    for run in runs:
        key = (run["profile"], run["mode"])
        if key not in REPLAY_MODES:
            raise ValueError("Unexpected configuration")
        records = pairs.setdefault(key, {})
        for f in run["fish"]:
            if f.get("weight_profile") != run["profile"]:
                raise ValueError("Per-fish policy differs from the assigned profile")
            identity = (run["sha256"], tuple(f["bbox"]))
            if identity in records:
                raise ValueError("Duplicate fish in replay")
            records[identity] = f
    if set(pairs) != set(REPLAY_MODES):
        raise ValueError("Incomplete replay")
    base = pairs["100_0", "quick"]
    for p, mode in REPLAY_MODES:
        records = pairs[p, mode]
        if records.keys() != base.keys() or not base:
            raise ValueError("Unpaired views")
        if any(row["state"] != base[k]["state"] for k, row in records.items()):
            raise ValueError("Anatomical outcome changed with profile")
        if any(row["original"] != base[k]["original"] for k, row in records.items()):
            raise ValueError("Model 2 baseline changed between paired inspections")
        counts = Counter(f["grade"] for f in records.values())
        used = [r for r in records.values() if any(v for n,v in r["applied"].items() if n != "model2")]
        crack_limits = sum(r.get("reason") == "GR_LARGE_CRACK_CLASS_B" for r in records.values())
        mean_weights = {key: sum(r["applied"][key] for r in used)/len(used)
                        for key in used[0]["applied"]} if used else None
        summary[p+"_"+mode] = dict(n=len(records), grades=dict(counts),
            mean_applied_weights_on_assisted_decisions=mean_weights,
            approved_grade_support_adjustments=sum(r["grade"] in CLASSES and r["grade"] == r["original"]
                and r["support"] is not None and r["original_support"] is not None
                and abs(r["support"] - r["original_support"]) > 1e-8 for r in used),
            ungraded_rate=counts["Ungraded"]/len(records), supporting_evidence_applied=len(used)+crack_limits,
            weighted_decisions=len(used), large_crack_class_b_limits=crack_limits,
            changed_from_baseline=sum(row["grade"] != base[k]["grade"] for k,row in records.items()),
            feature_changes=sum(bool(f["changed"]) for f in records.values()),
            states=dict(Counter(f["state"] for f in records.values())),
            applied_counts=dict(Counter(k for r in used for k,v in r["applied"].items() if v)),
            elapsed_seconds=[r["seconds"] for r in runs if (r["profile"],r["mode"]) == (p,mode)])
    return dict(scope="unlabeled_diagnostics_only", profiles=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=HERE / "verified.csv")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--output", type=Path, default=HERE / "metrics.json")
    args = parser.parse_args()
    with args.manifest.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(FIELDS) <= set(reader.fieldnames or ()):
            parser.error("Incomplete inventory header")
        result = evaluate(reader)
    if args.replay:
        result["diagnostics"] = diagnostics(json.loads(args.replay.read_bytes()))
    args.output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(result["status"])
