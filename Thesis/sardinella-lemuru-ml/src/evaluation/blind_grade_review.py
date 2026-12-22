"""Prepare a prediction-blind review packet, then join signed-off grades by identity."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sqlite3

import cv2
import numpy as np

from src.api.learning_store import fingerprints
from src.evaluation.cohort_identity import check_partition, ROLES
from src.evaluation.collect_whole_fish_references import deployment_observation, write_json
from src.inference.grading_policy import GRADE_NAMES
from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data/consolidated/inspection_history.sqlite3"
SCHEMA = "blind_whole_fish_v1"
FISH_FIELDS = {"id", "physical_specimen_id", "grade", "mask", "integrity", "crack", "notes"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def required(row, name):
    value = row.get(name)
    if not isinstance(value, str) or value.strip().casefold() in {"", "none", "n/a", "unknown", "unassigned"}:
        raise ValueError(f"Missing {name}")
    return value.strip()


def bank_sources(database):
    with sqlite3.connect(database.resolve().as_uri()+"?mode=ro", uri=True) as db:
        for group, split, sha, pixels, hashes in db.execute(
                "SELECT group_id,split,content_sha256,pixel_sha256,fingerprints_json FROM learning_sources"):
            if split not in ROLES:
                raise ValueError("Unresolved learning-bank split")
            yield dict(capture_group=group, source_split=split, image_sha256=sha,
                       pixel_sha256=pixels, fingerprints=json.loads(hashes))


def decode(data):
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("An original still image is required")
    return frame


def existing_part_images():
    """Block reuse of the local segmentation corpus as new independent capture data."""
    dataset = ROOT / "Dried Fish Quality Grading.v7i.coco-segmentation"
    for split in ("train", "valid", "test"):
        entries = json.loads((dataset / split / "_annotations.coco.json").read_bytes())["images"]
        for entry in entries:
            data = (dataset / split / entry["file_name"]).read_bytes()
            frame = decode(data)
            yield dict(source_split="train", capture_group="previous_segmentation_corpus",
                       image_sha256=digest(data), pixel_sha256=digest(frame.tobytes()),
                       fingerprints=fingerprints(frame))


def sources(manifest, database):
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        entries = list(csv.DictReader(handle))
    if not entries:
        raise ValueError("No captures supplied")
    bank = list(bank_sources(database))
    result = []
    for entry in entries:
        path = (manifest.parent / required(entry, "image")).resolve()
        data = path.read_bytes()
        frame = decode(data)
        row = {k: required(entry, k) for k in ("capture_group", "derivative_family", "source_split",
                                               "training_exposure", "acquisition_reference")}
        role = row["source_split"]
        if role not in {"calibration_reference", "learning_train", "validation", "held_out_test"}:
            raise ValueError("Assign the source split before collecting grades")
        if row["training_exposure"] not in {"unseen", "development"} or (
                ROLES[role] != "reference" and row["training_exposure"] != "unseen"):
            raise ValueError("Holdouts require documented unseen specimens")
        row.update(image_sha256=digest(data), pixel_sha256=digest(frame.tobytes()),
                   fingerprints=fingerprints(frame), image_path=str(path))
        for known in bank:
            if known["image_sha256"] == row["image_sha256"] and (
                    role != known["source_split"] or row["capture_group"] != known["capture_group"]):
                raise ValueError("Existing learning source role and group are immutable")
        result.append(row)
    if len({r["pixel_sha256"] for r in result}) != len(result):
        raise ValueError("Duplicate decoded image")
    check_partition(bank + result, require_grouping=True)
    holdouts = [row for row in result if ROLES[row["source_split"]] != "reference"]
    if holdouts:
        check_partition([*existing_part_images(), *holdouts])
    return result


def prepare(manifest, directory, analyzer, database=DB, prior_registries=()):
    """Keep the private packet outside the folder given to the grader."""
    captures = sources(manifest, database)
    previous = [r for registry in prior_registries for r in json.loads(registry.read_bytes())]
    check_partition(previous + captures, require_grouping=True)
    if {r["pixel_sha256"] for r in previous} & {r["pixel_sha256"] for r in captures}:
        raise ValueError("Capture was already reviewed in an earlier batch")
    directory.mkdir(parents=True, exist_ok=False)
    public = directory / "review"
    public.mkdir()
    cards, observations = [], []
    for i, capture in enumerate(captures):
        data = Path(capture["image_path"]).read_bytes()
        if digest(data) != capture["image_sha256"]:
            raise ValueError("Source changed during collection")
        frame = decode(data)
        filename = f"capture-{i+1}.png"
        if not cv2.imwrite(str(public / filename), frame):
            raise OSError("Cannot write anonymized source pixels")
        prediction = analyzer.analyze(frame, segmentation_backend="mobilesam_experimental", analysis_profile="full")
        capture["detections"] = len(prediction["fish"])
        for j, fish in enumerate(prediction["fish"]):
            observation = deployment_observation(fish, frame)
            identity = digest(f"{capture['image_sha256']}:{j}:{observation['parent_bbox']}".encode())
            overlay = fish["analysis"].get("whole_fish_mask_overlay") or {}
            runs = overlay.get("support_runs") if observation["features"] else []
            observations.append(dict(**capture, **observation, specimen_id=identity, mask_available=bool(runs)))
            cards.append(dict(id=identity, image=filename, bbox=observation["parent_bbox"], runs=runs or []))
    if not cards:
        raise ValueError("No fish detected. Review the acquisition and detection coverage.")
    packet = dict(schema=SCHEMA, captures=captures, observations=observations, prior_identities=previous,
                  cards_sha256=digest(json.dumps(cards, sort_keys=True).encode()))
    private = directory / "packet.json"
    write_json(private, packet)
    key = digest(private.read_bytes())
    template = Path(__file__).with_name("blind_grade_review.html").read_text(encoding="utf-8")
    (public/"index.html").write_text(template.replace("__PACKET__", key).replace(
        "__CARDS__", json.dumps(cards, allow_nan=False)), encoding="utf-8")
    return key


def assemble(private, reviews, output, database=DB):
    data = private.read_bytes()
    packet = json.loads(data)
    review_data = reviews.read_bytes()
    review = json.loads(review_data)
    if (packet["schema"] != SCHEMA or digest(data) != review.get("packet_sha256")
            or set(review) != {"packet_sha256", "reviewer", "annotation_reference", "independent", "fish"}
            or review["independent"] is not True):
        raise ValueError("Unbound packet or missing independent human attestation")
    reviewer = required(review, "reviewer")
    annotation = required(review, "annotation_reference")
    for source in packet["captures"]:
        if digest(Path(source["image_path"]).read_bytes()) != source["image_sha256"]:
            raise ValueError("Source pixels changed since review")
    answers = {a["id"]: a for a in review["fish"]}
    if len(answers) != len(review["fish"]) or set(answers) != {r["specimen_id"] for r in packet["observations"]}:
        raise ValueError("Every detection must be accounted for exactly once")
    records, withheld, identities = [], [], []
    for row in packet["observations"]:
        answer = answers[row["specimen_id"]]
        if set(answer) != FISH_FIELDS or row["measurement_implementation_sha256"] != NORMALIZED_IMPLEMENTATION_SHA256:
            raise ValueError("Unexpected answer fields or stale measurement protocol")
        grade = answer["grade"]
        if grade in {"Unsure", "Not a fish", "Ambiguous instance"}:
            withheld.append(answer)
            if answer.get("physical_specimen_id"):
                identities.append(dict(row, physical_specimen_id=answer["physical_specimen_id"]))
            continue
        specimen = required(answer, "physical_specimen_id")
        if grade not in GRADE_NAMES or answer["mask"] not in {"verified", "unusable", "unchecked"}:
            raise ValueError("Invalid grade or mask review")
        if answer["mask"] == "verified" and not row["mask_available"]:
            raise ValueError("Cannot verify an unavailable mask")
        if (answer["integrity"] not in {"unsure", "intact", "missing head", "severe damage", "other defect"}
                or answer["crack"] not in {"unsure", "present", "absent"}):
            raise ValueError("Invalid independent damage assessment")
        record = dict(row, physical_specimen_id=specimen, grade=grade, source_kind="blind_whole_fish_review",
                      annotation_verified=True, verification_status="verified", reviewer=reviewer,
                      label_scope="annotator_verified_whole_fish_grade", label_source="human",
                      annotation_reference=annotation+"#"+row["specimen_id"], packet_sha256=digest(data),
                      mask_manually_verified=answer["mask"] == "verified", human_observations=answer)
        identities.append(record)
        records.append(record)
    previous = packet.get("prior_identities", [])
    keys = ("source_split", "capture_group", "derivative_family", "image_sha256", "pixel_sha256",
            "fingerprints", "physical_specimen_id", "specimen_id")
    registry = previous + [{k: row[k] for k in keys if k in row} for row in packet["captures"] + identities]
    check_partition([*bank_sources(database), *registry], require_grouping=True)
    earlier = {r["physical_specimen_id"].casefold() for r in previous if r.get("physical_specimen_id")}
    if earlier & {r["physical_specimen_id"].casefold() for r in records}:
        raise ValueError("Physical specimen was already reviewed in an earlier batch")
    if len({r["physical_specimen_id"].casefold() for r in records}) != len(records):
        raise ValueError("Duplicate physical specimen. Use one preselected observation per fish.")
    output.mkdir(parents=True, exist_ok=False)
    # Keep held-out grades out of the normal fitter and configuration study.
    for role in ("reference", "validation", "test"):
        write_json(output/(role+".json"), [r for r in records if ROLES[r["source_split"]] == role])
    write_json(output/"withheld.json", withheld)
    write_json(output/"registry.json", registry)
    write_json(output/"audit.json", dict(review_sha256=digest(review_data), packet_sha256=digest(data),
                                        admitted=len(records), withheld=len(withheld), captures=packet["captures"]))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="command", required=True)
    create = tasks.add_parser("prepare")
    create.add_argument("manifest", type=Path)
    create.add_argument("--prior-registry", type=Path, action="append", default=[])
    join = tasks.add_parser("assemble")
    join.add_argument("packet", type=Path)
    join.add_argument("answers", type=Path)
    for task in (create, join):
        task.add_argument("output", type=Path)
        task.add_argument("--database", type=Path, default=DB)
    args = parser.parse_args()
    if args.command == "prepare":
        import torch
        from src.api import app
        torch.set_num_threads(3)
        cv2.setNumThreads(1)
        for model in (app.model, app.quality_model):
            if model.model is None and not model.load():
                raise RuntimeError(model.error)
        print(prepare(args.manifest, args.output, app.image_analyzer, args.database, args.prior_registry))
    else:
        print(len(assemble(args.packet, args.answers, args.output, args.database)), "verified grades")


if __name__ == "__main__":
    main()
