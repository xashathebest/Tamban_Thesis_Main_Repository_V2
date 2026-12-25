"""Explicit CPU upload check with installed models and exact mask arithmetic.

Run manually; no camera or server is started and ordinary history is isolated.
Real-photo checks establish plumbing, not independently labelled crack accuracy.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def decode_mask(encoded):
    import numpy as np
    mask = np.zeros(encoded["shape"], bool)
    for row, start, length in encoded["runs"]:
        mask[row, start:start+length] = True
    return mask


def check_surface(fish):
    import numpy as np
    from openpyxl import load_workbook
    from src.api.export import DEFAULT_EXPORT_FIELDS, make_csv, make_surface_csv, make_xlsx
    damage = fish["analysis"]["surface_damage"]
    brightness = fish["analysis"].get("surface_brightness") or fish["analysis"]["brightness"]
    owned, regions = decode_mask(brightness["owned_mask"]), decode_mask(damage["binary_mask"])
    modern = damage.get("schema_version") == "masked_luminance_damage_v1"
    cracks = decode_mask(damage["linear_crack_mask"]) if modern else regions
    assert regions.shape == cracks.shape == owned.shape
    assert not (regions & ~owned).any() and not (cracks & ~regions).any()
    count, area = int(owned.sum()), int(cracks.sum())
    assert count == brightness["brightness_pixel_count"] == damage["foreground_pixel_count"]
    assert area == damage["crack_area_px"]
    assert np.isclose(damage["crack_density"], area / count)
    if modern:
        for key in ("frame_id", "parent_track_id", "crop_bounds", "coordinate_space"):
            assert brightness[key] == damage[key]
        assert damage["parent_track_id"] == fish["id"]
        assert int(regions.sum()) == damage["damage_area_px"]
        assert np.isclose(damage["crack_coverage_percent"], 100.*area/count)
        expected = np.zeros_like(owned)
        for c in damage["locations"]:
            if c["candidate_type"] == "suspected_linear_crack":
                assert c["crack_structure"]["finding"] in ("split_like", "line_only")
                assert c["crack_structure"]["damage_cause_verified"] is False
                expected |= decode_mask({"shape": owned.shape, "runs": c["pixel_runs"]})
        assert np.array_equal(cracks, expected)
        openings = damage["body_openings"]
        spots = decode_mask(openings["binary_mask"])
        assert not (spots & ~owned).any()
        assert int(spots.sum()) == sum(c["area_px"] for c in openings["candidates"])
        assert openings["damage_cause_verified"] is openings["used_for_grading"] is False
        rows = csv.DictReader(StringIO(make_surface_csv([fish]).decode("utf-8-sig")))
        assert [json.loads(row["crack_candidate_evidence"]) for row in rows] == (damage["candidates"] or [{}])
        return {"fish_id": fish["id"], "owned_pixels": count, "crack_pixels": area,
                "dark_region_pixels": int(regions.sum()), "structure_counts": damage["structure_counts"],
                "large_body_patches": openings["candidates"], "opening_status": openings["status"]}
    review = damage["crack_review"]
    assert np.isclose(review["area_percent"], 100. * area / count)
    assert np.isclose(review["longest_span_percent"], 100. * review["longest_span_px"] / review["fish_axis_length_px"])
    exceeded = (review["area_percent"] >= review["thresholds"]["area_percent"] or
                review["longest_span_percent"] >= review["thresholds"]["span_percent"])
    expected = True if exceeded else None if review["status"] == "limited_evidence" else False
    assert review["threshold_exceeded"] is expected
    assert damage["used_for_grading"] is review["used_for_grading"] is False
    for content in (make_csv([fish], DEFAULT_EXPORT_FIELDS), make_surface_csv([fish])):
        rows = list(csv.DictReader(StringIO(content.decode("utf-8-sig"))))
        assert rows
        for row in rows:
            assert float(row["crack_area_percent"]) == review["area_percent"]
            assert json.loads(row["crack_review_assessment"]) == review
    workbook = load_workbook(BytesIO(make_xlsx([fish], DEFAULT_EXPORT_FIELDS, {})))
    rows = iter(workbook["Surface Candidates"].values)
    headers = next(rows)
    for values in rows:
        row = dict(zip(headers, values))
        assert json.loads(row["crack_review_assessment"]) == review
    return {"fish_id": fish["id"], "owned_pixels": count, "crack_pixels": area,
            "review_status": review["status"], "threshold_exceeded": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, default=ROOT / "Dried Fish Quality Grading.v7i.coco-segmentation/test/WIN_20260823_21_45_11_Pro_jpg.rf.01a0867ea638f10c1ffa3acd30d37830.jpg")
    parser.add_argument("--output", type=Path, default=ROOT / "results/qa/crack_thresholds")
    args = parser.parse_args()
    # Native candidate pixel runs can exceed the csv module's 128 KiB default.
    csv.field_size_limit(16 * 1024 * 1024)
    args.output.mkdir(parents=True, exist_ok=True)
    isolated = args.output / ("runtime_" + uuid.uuid4().hex)
    isolated.mkdir()
    os.environ.update(FISH_INSPECTION_DB_PATH=str(isolated / "history.sqlite3"),
        FISH_ANNOTATION_ROOT=str(isolated / "annotations"), FISH_DETECTOR_DEVICE="cpu",
        FISH_QUALITY_DEVICE="cpu", MOBILESAM_DEVICE="cpu", SEGMENTATION_BACKEND="mobilesam_experimental",
        FISH_STRICT_MODEL_INTEGRITY="1", CUDA_VISIBLE_DEVICES="", YOLO_CONFIG_DIR=str(isolated),
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    import cv2
    import importlib
    import torch
    from fastapi.testclient import TestClient
    from src.inference.mobilesam_backend import get_mobilesam_service
    from src.inference.surface_evidence import measure_owned_surface
    from test_fish_surface import provider
    from test_large_crack_detection import broad_split
    torch.set_num_threads(1)
    cv2.setNumThreads(1)
    app = importlib.import_module("src.api.app")
    assert app.model.load(), app.model.error
    assert app.quality_model.model is not None, app.quality_model.error
    sam = get_mobilesam_service()
    paths = {"model1": app.model.weights_path, "model2": app.quality_model.weights_path,
             "mobilesam": sam.settings.checkpoint}
    def hashes():
        return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
    before = hashes()
    started = perf_counter()
    client = TestClient(app.app)
    try:
        response = client.post("/api/analyze-image", content=args.image.read_bytes(),
                               headers={"x-filename": args.image.name})
    finally:
        client.close()
    assert response.status_code == 200, response.text[:1000]
    payload = response.json()
    assert payload["fish"], "Real detector returned no fish"
    (args.output / "real_upload_response.json").write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    preview = {fish["id"]: fish for fish in payload["segmentation_preview"]["fish"]}
    measured, direct = [], []
    for fish in payload["fish"]:
        analysis = fish["analysis"]
        if "surface_damage" not in analysis:
            assert analysis.get("verdict_reason_code") == "MODEL1_DIRECT_REJECTION"
            direct.append(fish["id"])
            continue
        assert analysis["surface_damage"] == preview[fish["id"]]["analysis"]["surface_damage"]
        if analysis["surface_damage"].get("calculated", analysis.get("brightness", {}).get("status") == "measured"):
            measured.append(check_surface(fish))
        else:
            assert analysis["surface_damage"]["status"] == "unavailable"
            assert not analysis["surface_damage"].get("locations")
    assert measured, "No eligible real-image fish had measured surface evidence"
    synthetic = []
    for width in (11, 19, 29, 39):
        rgb, owned, truth = broad_split(width)
        analysis = measure_owned_surface(provider(rgb, {7: owned}), 7)
        analysis["surface_damage"].pop("overlay_mask")
        record = check_surface({"id": 7, "analysis": analysis})
        assert record["threshold_exceeded"] is True
        synthetic.append({"drawn_width": width, **record})
    assert sam.status()["checkpoint_integrity"] == "verified"
    assert hashes() == before, "Model checkpoint changed"
    assert not torch.cuda.is_initialized()
    report = {"status": "passed", "scope": "Actual CPU Model 1/2 and MobileSAM via in-process upload API; synthetic wide-split surface/export checks. No real crack ground truth.",
        "source_image": str(args.image.resolve()), "detected_fish": len(payload["fish"]),
        "measured_real_fish": measured, "model1_rejections_without_surface": direct,
        "synthetic_wide_splits": synthetic,
        "checkpoint_sha256": before, "checkpoint_unchanged": True,
        "cuda_initialized": False, "elapsed_seconds": round(perf_counter()-started, 3)}
    (args.output / "runtime_verification.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
