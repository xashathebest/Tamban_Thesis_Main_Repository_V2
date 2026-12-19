"""Capture a small V3 benchmark. Expert annotations are used only after prediction."""
import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from pycocotools import mask as coco
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
ML = HERE.parents[1] / "Thesis/sardinella-lemuru-ml"
sys.path.insert(0, str(ML))
from src.features.body_evidence import measure_body_evidence
from src.inference.body_feature_scoring import FAMILY_KEYS
from src.inference import supporting_feature_fusion as fusion
from src.inference.anatomical_resolution import apply_physical_rejection

DEFAULT = Path.home() / "Downloads/Tamban_Training/tamban_mask_comparison_400_v3/tamban_prepared_6luue6o9/prepared"
KEYS = sorted({k for family in FAMILY_KEYS.values() for k in family} | {"body_axial_extent_px"})
LIMITS = (15, 20, 30, 35, 40, 50, 60, 75)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cohort(root):
    path = root / "reports/splits_and_conversion/splits/split_manifest.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    manifest = {int(r["image_id"]): r for r in rows}
    assert len(manifest) == len(rows)
    groups, pixels = {}, set()
    for r in rows:
        assert groups.setdefault(r["group_id"], r["split"]) == r["split"]
    for split in ("train", "val", "test"):
        data = json.loads((HERE.parent / "11_head_anatomy" / f"{split}.anatomy.coco.json").read_bytes())
        refs = defaultdict(list)
        for a in data["annotations"]:
            refs[a["image_id"]].append(a)
        seen = set()
        for im in sorted(data["images"], key=lambda i: i.get("source_image_id", i["id"])):
            sid = im.get("source_image_id", im["id"])
            row = manifest[sid]
            assert row["split"] == split
            if split == "train" and not im["file_name"].endswith("_view0.png"):
                continue
            group = row["group_id"]
            if group in seen:
                continue
            seen.add(group)
            content = (root / "datasets" / im["file_name"]).read_bytes()
            image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
            assert image.shape[:2] == (im["height"], im["width"])
            digest = sha(image.tobytes())
            assert digest not in pixels
            pixels.add(digest)
            info = dict(split=split, group=group, image=sid, file=im["file_name"],
                        sha256=sha(content), pixels=digest)
            yield info, image, content, refs[im["id"]]
        assert seen == {g for g, value in groups.items() if value == split}


def grade(a):
    label = a["source_class_name"].rsplit("_", 1)[0].replace("Grade_", "Class ").replace("Class_", "Class ")
    assert label in fusion.GRADE_NAMES
    return label


def measure(image, mask, disputed):
    x, y, w, h = cv2.boundingRect(mask)
    own = mask[y:y+h, x:x+w].astype(bool) & ~disputed[y:y+h, x:x+w]
    if own.sum() < 128:
        return {}
    _, _, stats, _ = cv2.connectedComponentsWithStats(own.astype(np.uint8))
    if stats[1:, cv2.CC_STAT_AREA].max() / own.sum() < .98:
        return {}
    result = measure_body_evidence(image[y:y+h, x:x+w, ::-1].copy(), own, np.ones_like(own))
    values = result.get("values", {})
    return {k: float(values[k]) for k in KEYS if values.get(k) is not None and np.isfinite(values[k])}


def match(ious):
    # Maximize valid one-to-one matches first and mask IoU second, without grades.
    r, c = linear_sum_assignment((ious >= .50) * (1 + min(ious.shape) + ious), maximize=True)
    return {int(i): int(j) for i, j in zip(r, c) if ious[i, j] >= .50}


def detect(model, image, refs):
    start = perf_counter()
    candidates = [p for p in model.infer_crop(image) if p.region == "Body"]
    seconds = perf_counter() - start
    masks = []
    for p in candidates:
        mask = np.zeros(image.shape[:2], np.uint8)
        if p.mask and len(p.mask) >= 3:
            cv2.fillPoly(mask, [np.rint(p.mask).astype(np.int32)], 1)
        masks.append(mask)
    disputed = np.sum(masks, axis=0) > 1 if masks else None
    features = [measure(image, m, disputed) for m in masks]
    bodies = [a for a in refs if a["category_id"] == 2]
    encoded = [coco.encode(np.asfortranarray(m)) for m in masks]
    ious = np.zeros((len(bodies), len(masks)))
    if bodies and masks:
        ious[:] = coco.iou([a["segmentation"] for a in bodies], encoded, [0]*len(masks))
    matched = match(ious)
    rows = []
    for i, a in enumerate(bodies):
        r = dict(annotation=a["id"], truth=grade(a))
        if i in matched:
            j = matched[i]
            p = candidates[j]
            r.update(prediction=p.grade, confidence=float(p.confidence), iou=float(ious[i, j]),
                     features=features[j], candidate=j)
        rows.append(r)
    return dict(bodies=rows, model2_seconds=seconds, detections=len(candidates))


def verdict(obs):
    a = obs.analysis
    report = a["supporting_feature_fusion"]
    components = report["components"]
    h = components["crack"].get("crack_hypothesis") or {}
    return dict(grade=obs.quality or "Ungraded", reason=a["verdict_reason_code"],
                support=obs.quality_confidence, span=h.get("span_width_fraction"),
                applied={k: v["applied_weight"] for k, v in components.items()},
                eligible=[k for k, v in components.items() if v["eligible"]])


def replay(client, content, refs, configs):
    # Same unmodified image, part association, anatomy and measurements for every arm.
    original = fusion.apply_supporting_fusion
    decisions = {}

    def compare(observation, damage, metadata, config, policy, **kwargs):
        assert kwargs.get("feature_window") is None and config.weight_profile == "60_40"
        variants = {}
        for key, arm in configs.items():
            if key.startswith("soft_"):
                # Preserve the crack contribution. Disable just the automatic A-to-B cap.
                with patch("src.inference.experimental_support_policy.apply_large_crack_limit",
                           return_value=None):
                    trial = original(observation, damage, metadata, arm, policy, **kwargs)
            else:
                trial = original(observation, damage, metadata, arm, policy, **kwargs)
            final = apply_physical_rejection(trial, policy, source=kwargs["source_context"])
            variants[key] = verdict(final)
        decisions[observation.track_id] = variants
        return original(observation, damage, metadata, config, policy, **kwargs)

    start = perf_counter()
    with patch.object(fusion, "apply_supporting_fusion", compare):
        response = client.post("/api/analyze-image", content=content,
                               headers={"X-Analysis-Profile": "quick", "X-Filename": "pilot.jpg"})
        response.raise_for_status()
        fish = response.json()["fish"]
    elapsed = perf_counter() - start
    from src.api.domain import MODEL1_DIRECT_REJECTION
    for f in fish:
        a = f["analysis"]
        if a.get("verdict_source") == MODEL1_DIRECT_REJECTION:
            # These detections bypass Model 2 and fusion in the actual API.
            assert f["quality"] == "Rejected" and f["id"] not in decisions
            fixed = dict(grade=f["quality"], reason=a["verdict_reason_code"],
                         support=f["quality_confidence"], span=None,
                         applied=dict.fromkeys(configs["60_40"].weights, 0.), eligible=[])
            decisions[f["id"]] = dict.fromkeys(configs, fixed)
    assert set(decisions) == {f["id"] for f in fish}
    # Keep only unambiguous majority containment for each anatomical part.
    matched = defaultdict(lambda: defaultdict(list))
    for a in refs:
        ys, xs = np.nonzero(coco.decode(a["segmentation"]))
        owners = []
        for f in fish:
            l, t, r, b = f["bbox"]
            if np.mean((xs >= l) & (xs < r) & (ys >= t) & (ys < b)) > .50:
                owners.append(f["id"])
        if len(owners) == 1:
            matched[owners[0]][a["category_id"]].append(a)
    rows = []
    for f in fish:
        a = f["analysis"]
        variants = decisions[f["id"]]
        current = variants["60_40"]
        assert (current["grade"], current["reason"]) == (f["quality"], a["verdict_reason_code"])
        labels = {k: [grade(t) for t in matched[f["id"]][n]]
                  for n, k in enumerate(("Head", "Body", "Tail"), start=1)}
        rows.append(dict(parent=f["id"], bbox=f["bbox"], head=(a.get("head_integrity") or {}).get("state", "not_assessed"),
                         labels=labels, decisions=variants))
    return dict(parents=rows, instrumented_seconds=elapsed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT)
    parser.add_argument("--output", type=Path, default=HERE / "observations.jsonl")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    import torch
    from fastapi.testclient import TestClient
    os.environ.pop("FISH_REVIEWED_FEATURES_PATH", None)
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    with tempfile.TemporaryDirectory() as folder:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(folder) / "temp.db")
        from src.api import app as api
        from src.api.learning_store import LearningStore
        store = LearningStore(Path(folder)/"record.db", Path(folder)/"media")
        api.get_learning_store = lambda: store
        api.inspection_database = SimpleNamespace(path=store.path)
        assert api.model.load() and api.quality_model.load()
        model = api.quality_model
        configs = {n: fusion.load_supporting_fusion_config(weight_profile=n) for n in fusion.PROFILES}
        current = configs["60_40"]
        assert current.enabled and current.mode == "assisted" and current.crack_class_b_width_fraction == .25
        configs.update({f"cut_{n}": replace(current, crack_class_b_width_fraction=n/100) for n in LIMITS})
        configs.update(soft_60=configs["60_40"], soft_50=configs["50_50"])
        model._grading_engine.supporting_fusion_config = current
        client = TestClient(api.app)
        print("Model 2", model.checkpoint_sha256_full, model.confidence_threshold, flush=True)
        done = {}
        if args.resume and args.output.exists():
            for line in args.output.read_text().splitlines():
                r = json.loads(line)
                done[r["group"]] = r
        with args.output.open("a" if args.resume else "x", encoding="utf-8") as fp:
            for info, image, content, refs in cohort(args.root):
                if args.probe and info["split"] != "test":
                    continue
                info.update(model2=model.checkpoint_sha256_full, threshold=model.confidence_threshold,
                            calibration=current.calibration_sha256)
                info["smoke_only"] = info["split"] == "test" and info["image"] == 6
                if info["group"] in done:
                    assert all(done[info["group"]].get(k, False) == value for k, value in info.items())
                    continue
                info.update(detect(model, image, refs))
                if info["split"] in ("val", "test"):
                    info.update(replay(client, content, refs, configs))
                print(info["split"], info["image"], len(info["bodies"]), info["detections"],
                      sum("prediction" in b for b in info["bodies"]), len(info.get("parents", [])), flush=True)
                fp.write(json.dumps(info, allow_nan=False, separators=(",", ":")) + "\n")
                fp.flush()
                if args.probe:
                    break


if __name__ == "__main__":
    main()
