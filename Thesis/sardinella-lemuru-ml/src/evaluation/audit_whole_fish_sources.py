"""Read-only inventory of review lineage. Repeated exports are not new annotations."""
import argparse
from collections import Counter
import csv
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
from zipfile import ZipFile

from src.evaluation.blind_grade_review import DB, ROOT
from src.inference.grading_policy import GRADE_NAMES
from src.inference.reference_scope import part_only_reference


def read_db(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True))


def annotations(path, history):
    results = {}
    with read_db(path) as db:
        for table in ("images", history):
            status, labels = Counter(), Counter()
            for doc, in db.execute("SELECT document FROM "+table):
                image = json.loads(doc)
                status[image.get("status", "unspecified")] += 1
                for fish in image.get("fish", []):
                    grade = fish.get("whole_fish_grade") or fish.get("effective_whole_fish_grade")
                    labels[f"{fish.get('status')} / {grade}"] += 1
                for row in image.get("annotations", []):
                    if row.get("class_name") == "Whole fish":
                        labels[f"{row.get('status')} / {row.get('quality_grade')}"] += 1
            results[table] = dict(documents=dict(status), whole_fish=dict(labels))
    return results


def bank_audit(records):
    with read_db(DB) as db:
        db.row_factory = sqlite3.Row
        reviews = {}
        unique = set()
        reviewed = db.execute("""SELECT c.case_id,c.review_json,o.original_json,s.content_sha256,s.split
            FROM learning_cases c JOIN learning_observations o USING(observation_id)
            JOIN learning_sources s USING(source_id) WHERE c.excluded=0 AND c.deleted=0""")
        for row in reviewed:
            r = json.loads(row["review_json"])
            if (r.get("verification_status") != "verified" or r.get("grade") not in GRADE_NAMES
                    or not (r.get("matches_external_annotation") is True or r.get("reviewer_confirmed_grade") is True)):
                continue
            reviews[row["case_id"]] = {**r, "sha":row["content_sha256"], "split":row["split"]}
            unique.add((row["content_sha256"], tuple(round(x, 2) for x in json.loads(row["original_json"])["bbox"])))
        integrity = Counter()
        for r in records:
            label = reviews[r["specimen_id"].removeprefix("hitl:")]
            if (label["sha"], label["grade"], label["split"]) != (r["image_sha256"], r["grade"], r["source_split"]):
                raise ValueError("Learning-source provenance mismatch")
            if label.get("head_condition_verified") is True:
                predicted = (r["pipeline_analysis"].get("head_integrity") or {}).get("classification")
                integrity[f"{label['head_condition']} / {predicted}"] += 1
        result = dict(sources=dict(db.execute("SELECT split,count(*) FROM learning_sources GROUP BY split")),
            inspections=db.execute("SELECT count(*) FROM fish_inspections").fetchone()[0],
            observations=db.execute("SELECT count(*) FROM learning_observations").fetchone()[0],
            manual_grades=[dict(r) for r in db.execute(
                "SELECT manual_grade,source,reviewer IS NOT NULL AS reviewer_present FROM inspection_review_audit")],
            learning_audit=dict(db.execute("SELECT action,count(*) FROM learning_case_audit GROUP BY action")),
            verified=len(reviews), unique_source_boxes=len(unique), matched=len(records),
            reviewed_head_vs_measured=dict(integrity))
    return result, reviews


def exports(downloads, reviews):
    audit = {}
    for path in sorted(downloads.glob("fish-research-dataset_*.zip")):
        counts = Counter()
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith("/reference_records.json"):
                    for r in json.loads(archive.read(name)):
                        if part_only_reference(r):
                            counts["part_derived"] += 1
                        elif r.get("specimen_id", "").removeprefix("hitl:") in reviews:
                            counts["repeated_learning_references"] += 1
                        else:
                            counts["other_reference"] += 1
                if name.endswith("/learning_case_index.json"):
                    for r in json.loads(archive.read(name)):
                        previous = reviews.get(r["case_id"])
                        if previous and previous["grade"] == r["review"].get("grade"):
                            counts["repeated_learning_reviews"] += 1
                        else:
                            counts["other_learning_reviews"] += 1
            counts["review_audit"] = len(json.loads(archive.read("learning/review_audit.json")))
            for r in csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig"))):
                counts["fish"] += 1
                counts["verified_grades"] += int(r.get("verified_grade") in GRADE_NAMES)
        audit[path.name] = dict(counts)
    return audit


def calibration_inventory(reviews):
    result = {}
    for name in ("supporting_feature_calibration", "body_feature_calibration_reference",
                 "visible_geometry_references", "scoped_size_references"):
        config = json.loads((ROOT/"configs"/(name+".json")).read_bytes())
        records = list(config.get("records", []))
        for feature in config.get("features", {}).values():
            for role in ("reference_records", "validation_records"):
                records.extend(feature.get(role, []))
        result[name] = dict(entries=len(records),
            coco_ids=sum(str(r.get("instance_reference_id") or r.get("specimen_id")).startswith("coco:") for r in records),
            learning_entries=sum(r.get("specimen_id", "").removeprefix("hitl:") in reviews for r in records),
            body_labels=sum(str(r.get("grade_label")).endswith("_Body") for r in records))
    return result


def inventory(records, downloads):
    learning, reviews = bank_audit(records)
    with read_db(ROOT/"results/inspection_history.sqlite3") as db:
        legacy = {t: db.execute("SELECT count(*) FROM "+t).fetchone()[0]
                  for t in ("fish_inspections", "inspection_review_audit")}
    return dict(learning=learning, legacy=legacy, archives=exports(downloads, reviews),
                calibration=calibration_inventory(reviews),
                annotation_workspace=annotations(ROOT/"data/annotation_workspace/annotations.sqlite3", "history"),
                segmentation_workspace=annotations(ROOT/"dataset/annotation_workspace/annotations.sqlite3", "revisions"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("learning_records", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--downloads", type=Path, default=Path.home()/"Downloads")
    args = parser.parse_args()
    report = inventory(json.loads(args.learning_records.read_bytes()), args.downloads)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
