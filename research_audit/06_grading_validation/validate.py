"""Score paired whole-fish decisions after external, blinded human review."""
import argparse
import csv
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
CLASSES = ("Class A", "Class B", "Class C", "Rejected")
SPLITS = ("calibration_reference", "validation", "held_out_test")


def ratio(x, n):
    return x/n if n else None


def metrics(rows, column):
    if not rows:
        return None
    confusion = {g: dict.fromkeys((*CLASSES, "Ungraded"), 0) for g in CLASSES}
    for row in rows:
        confusion[row["truth"]][row[column]] += 1
    by_class = {}
    for g in CLASSES:
        tp = confusion[g][g]
        n = sum(confusion[g].values())
        predicted = sum(v[g] for v in confusion.values())
        by_class[g] = dict(support=n, precision=ratio(tp, predicted), recall=ratio(tp, n),
                           f1=ratio(2*tp, n+predicted))
    n = len(rows)
    held = sum(v["Ungraded"] for v in confusion.values())
    rejected = sum(confusion["Rejected"].values())
    return dict(n=n, confusion_truth_by_prediction=confusion, per_class=by_class,
                accuracy=sum(confusion[g][g] for g in CLASSES)/n, ungraded_rate=held/n,
                coverage=(n-held)/n,
                macro_f1=sum(c["f1"] for c in by_class.values())/4
                if all(c["support"] for c in by_class.values()) else None,
                false_acceptance_rate=ratio(sum(confusion["Rejected"][g] for g in CLASSES[:-1]), rejected),
                false_rejection_rate=ratio(sum(confusion[g]["Rejected"] for g in CLASSES[:-1]), n-rejected))


def evaluate(rows):
    seen, groups = set(), {}
    cohorts = {name: [] for name in SPLITS}
    for i, row in enumerate(rows, 2):
        if (row["split"] not in cohorts or row["human_verified"] != "true"
                or row["label_scope"] != "annotator_verified_whole_fish_grade"
                or not row["reviewer"].strip() or row["truth"] not in CLASSES
                or not re.fullmatch("[0-9a-f]{64}", row["source_sha256"])):
            raise ValueError(f"Missing or inadmissible whole-specimen verification on row {i}")
        for key in ("source_group", "source_sha256", "physical_specimen_id"):
            value = row[key].strip().casefold()
            if not value or groups.setdefault((key, value), row["split"]) != row["split"]:
                raise ValueError(f"Missing or cross-split {key} on row {i}")
        specimen = row["physical_specimen_id"].strip().casefold()
        if specimen in seen:
            raise ValueError("One paired decision per physical specimen is required")
        seen.add(specimen)
        if row["split"] != "calibration_reference":
            if any(row[k] not in (*CLASSES, "Ungraded") for k in ("before", "after")):
                raise ValueError(f"Missing paired predictions on row {i}")
            cohorts[row["split"]].append(row)
    return {"verified_specimens":len(seen),
            "null_reason":"No eligible paired grades or insufficient class denominators",
            **{split: {key: metrics(cohorts[split], key) for key in ("before","after")} for split in SPLITS[1:]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=HERE/"verified.csv")
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        print(json.dumps(evaluate(csv.DictReader(f)), indent=2))
