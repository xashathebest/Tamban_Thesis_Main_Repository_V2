"""Exercise the real camera pipeline under a frozen SAM cooldown. No live accuracy labels."""
from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile
import time
import zipfile

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Thesis/sardinella-lemuru-ml"))


def replay(api, source, tmp):
    from src.api.camera import CameraInspectionService
    from src.api.domain import InspectionState
    from src.api.export import inspection_row
    from src.inference.inspection_evidence import grade_trace

    api.model.reset_tracker()
    api.quality_model.reset_tracks()
    camera = CameraInspectionService(
        InspectionState(), api.model, camera_index=api.CAMERA_INDEX, quality_model=api.quality_model,
        quality_inference_mode=api.FISH_QUALITY_INFERENCE_MODE, quality_interval=api.FISH_QUALITY_INTERVAL,
        quality_roi_padding=api.FISH_QUALITY_ROI_PADDING, segmentation_backend=api.inspection_segmentation_backend(),
        camera_profile_path=Path(tmp) / "camera.yaml")
    scheduler = camera._sam_schedule
    assert scheduler is not None, "Replay requires adaptive realtime MobileSAM"
    # Simulate a short visit on a fast conveyor, regardless of workstation latency.
    scheduler.clock = lambda: 0.
    with zipfile.ZipFile(Path.home() / f"Downloads/fish-research-dataset_{source}.zip") as archive:
        data = archive.read(next(n for n in archive.namelist() if n.startswith("images/original/")))
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    report = dict(source=source, sha256=hashlib.sha256(data).hexdigest(), tracker=api.model.tracker_backend,
                  interval=camera.quality_interval, source_id=f"camera:{camera.camera_index}", frames=[])
    for index in range(1, camera.quality_interval + 2):
        # Keep fish pixels fixed. This tests distinct-frame plumbing only.
        current = frame.copy()
        current[0, 0, 0] = (int(current[0, 0, 0]) + index - 1) % 256
        start = time.perf_counter()
        camera.process_frame(current, cv2, captured_at=100. + .10 * index)
        step = dict(frame=index, seconds=round(time.perf_counter()-start, 3), samples=scheduler.samples,
                    observations=[])
        report["frames"].append(step)
        for track_id, grade in camera._track_grades.items():
            if camera._last_segmented_frame.get(track_id) != index:
                continue
            analysis = grade.analysis
            fusion = analysis.get("supporting_feature_fusion") or {}
            components = fusion.get("components", {})
            trace = grade_trace(analysis)
            weights = {k: c["applied_weight"] for k, c in components.items()}
            if components:
                assert fusion["configuration"]["weight_profile"] == "60_40"
                assert all(c["measurement_source_id"] == report["source_id"] for k, c in components.items() if k != "model2")
                assert abs(sum(weights.values()) - 1) < 1e-8 or not any(weights.values())
                assert fusion["feature_observation_frame_id"] == index
            if trace["head_state"] == "CONFIRMED_ABSENT":
                assert grade.quality == "Rejected" and not any(weights.values())
            if grade.quality:
                exported = inspection_row(dict(id=track_id, quality=grade.quality, analysis=analysis))
                assert exported["grade"] == grade.quality == trace["final_classification"]
                assert exported["verdict_reason_code"] == trace["final_reason"]
            step["observations"].append(dict(
                track_id=track_id, bbox=analysis["inference_debug"]["model1_detection"]["frame_bbox"],
                locked=camera.state.tracking.is_grade_locked(track_id), grade=grade.quality or "Ungraded",
                state=trace["head_state"], reason=trace["final_reason"], original=trace["model2_grade"],
                support=analysis.get("final_support"), crack=trace["crack_hypothesis"],
                feature_frame=fusion.get("feature_observation_frame_id"), applied=weights,
                basis={k: c.get("scoring_basis") for k,c in components.items()},
                exclusion={k: c.get("exclusion_reason") for k,c in components.items()},
                calibration_exclusion={k: c.get("calibration_exclusion_reason") for k,c in components.items()}))
        if step["observations"]:
            step["sampling_reason"] = scheduler.last_reason
        print(source, index, step.get("sampling_reason"), step["seconds"],
              [(r["track_id"], r["grade"], r["reason"]) for r in step["observations"] if r["locked"]])
    return report


def check_against_media(reports):
    """Match by input hash and rounded box, never by grade or tracker order."""
    stills = {r["sha256"]: r for r in json.loads((HERE/"replay.json").read_bytes())
              if r["profile"] == "60_40" and r["mode"] == "quick"}
    assert len(reports) == len(stills) and set(stills) == {r["sha256"] for r in reports}
    checked = 0
    for run in reports:
        frames = run["frames"]
        assert frames[0]["sampling_reason"] == "first_sample"
        assert frames[-1]["sampling_reason"] == "live_decision_refresh"
        assert frames[-1]["samples"] == 2 and not any(r["locked"] for r in frames[0]["observations"])
        remaining = list(stills[run["sha256"]]["fish"])
        for observed in frames[-1]["observations"]:
            # The upload API stores each bounding box coordinate to two decimals.
            match, = [row for row in remaining if np.allclose(row["bbox"], observed["bbox"], rtol=0., atol=.00501)]
            remaining.remove(match)
            for key in ("grade", "state", "reason", "original"):
                assert observed[key] == match[key], (run["source"], match["id"], key)
            assert observed["locked"] == (observed["grade"] != "Ungraded")
            if observed["locked"]:
                assert observed["support"] == match["support"]
            assert observed["applied"].keys() == match["applied"].keys()
            for name, weight in observed["applied"].items():
                assert abs(weight-match["applied"][name]) <= 1e-8
            assert (observed["crack"] or {}).get("decision_rule") == (match["crack_hypothesis"] or {}).get("decision_rule")
            checked += 1
        assert not remaining
    print(f"Matched {checked} camera observations to Quick 60/40 by source hash and bounding box.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check_against_media(json.loads((HERE/"live_replay.json").read_bytes())["runs"])
        sys.exit(0)
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(tmp) / "temp.db")
        from src.api import app
        assert app.model.load() and app.quality_model.load()
        reports = [replay(app, code, tmp) for code in ("20261218_035717", "20261218_184137", "20261217_071233")]
    results = dict(scope="diagnostic_only_repeated_stills_corner_pixel_varied_frozen_scheduler_clock", runs=reports)
    (HERE / "live_replay.json").write_text(json.dumps(results, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    check_against_media(reports)
