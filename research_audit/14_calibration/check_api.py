"""Check shared-evidence replay against separate, uninstrumented Quick API requests."""
import argparse
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import cv2
import numpy as np
import torch
from dataclasses import replace
from fastapi.testclient import TestClient
from extract import DEFAULT, HERE, fusion, sha


def camera_check(api, root, row, folder):
    """Exercise camera grading on the excluded smoke source. No motion or accuracy claims."""
    from src.api.camera import CameraInspectionService
    from src.api.domain import InspectionState
    from src.api.export import inspection_row
    from study import write_csv

    frame = cv2.imread(str(root/"datasets"/row["file"]))
    assert row["smoke_only"] and sha(frame.tobytes()) == row["pixels"]
    config = fusion.load_supporting_fusion_config(weight_profile="60_40")
    evidence = []
    for arm, cutoff in [("60_40", .25), ("cut_40", .40)]:
        api.model.reset_tracker()
        api.quality_model.reset_tracks()
        api.quality_model._grading_engine.supporting_fusion_config = replace(
            config, crack_class_b_width_fraction=cutoff)
        camera = CameraInspectionService(
            InspectionState(), api.model, camera_index=api.CAMERA_INDEX, quality_model=api.quality_model,
            quality_inference_mode=api.FISH_QUALITY_INFERENCE_MODE, quality_interval=api.FISH_QUALITY_INTERVAL,
            quality_roi_padding=api.FISH_QUALITY_ROI_PADDING, segmentation_backend=api.inspection_segmentation_backend(),
            camera_profile_path=Path(folder)/"camera.yaml")
        camera._sam_schedule.clock = lambda: 0.
        for index in range(1, camera.quality_interval + 2):
            image = frame.copy()
            image[0, 0, 0] = (int(image[0, 0, 0]) + index - 1) % 256
            camera.process_frame(image, cv2, captured_at=100 + .10*index)
        assert camera._sam_schedule.last_reason == "live_decision_refresh"
        remaining = list(row["parents"])
        for identity, obs in camera._track_grades.items():
            a = obs.analysis
            bbox = a["inference_debug"]["model1_detection"]["frame_bbox"]
            match, = [p for p in remaining if np.allclose(p["bbox"], bbox, rtol=0, atol=.00501)]
            remaining.remove(match)
            expected = match["decisions"][arm]
            export = inspection_row(dict(id=identity, quality=obs.quality, analysis=a))
            cfg = a["supporting_feature_fusion"]["configuration"]
            assert cfg["weight_profile"] == "60_40" and cfg["crack_class_b_width_fraction"] == cutoff
            evidence.append(dict(image=row["image"], parent=match["parent"], cutoff=cutoff,
                                 tracker=api.model.tracker_backend, live_grade=obs.quality or "Ungraded",
                                 exported_grade=export["grade"], still_grade=expected["grade"],
                                 live_reason=a["verdict_reason_code"], still_reason=expected["reason"]))
        assert not remaining
    write_csv(HERE/"camera_parity.csv", evidence)
    assert all(r["live_grade"] == r["exported_grade"] == r["still_grade"] and
               r["live_reason"] == r["still_reason"] for r in evidence)


def check(root):
    os.environ.pop("FISH_REVIEWED_FEATURES_PATH", None)
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    rows = [json.loads(line) for line in (HERE/"observations.jsonl").read_text().splitlines()]
    # Two earliest validation groups and one passing through Model 1's direct rejection.
    validation = [r for r in rows if r["split"] == "val"]
    sample = validation[:2] + [next(r for r in validation if any(
        f["decisions"]["60_40"]["reason"] == "MODEL1_DIRECT_REJECTION" for f in r["parents"]))]
    evidence = []
    with tempfile.TemporaryDirectory() as folder:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(folder) / "temp.db")
        from src.api import app as api
        from src.api.learning_store import LearningStore
        store = LearningStore(Path(folder)/"record.db", Path(folder)/"media")
        api.get_learning_store = lambda: store
        api.inspection_database = SimpleNamespace(path=store.path)
        assert api.model.load() and api.quality_model.load()
        client = TestClient(api.app)
        for row in sample:
            content = (root/"datasets"/row["file"]).read_bytes()
            assert sha(content) == row["sha256"]
            for arm in fusion.PROFILES:
                engine = api.quality_model._grading_engine
                engine.supporting_fusion_config = fusion.load_supporting_fusion_config(weight_profile=arm)
                response = client.post("/api/analyze-image", content=content,
                                       headers={"X-Analysis-Profile": "quick", "X-Filename": "pilot.jpg"})
                response.raise_for_status()
                fish = response.json()["fish"]
                assert [f["id"] for f in fish] == [p["parent"] for p in row["parents"]]
                for f, p in zip(fish, row["parents"]):
                    a = f["analysis"]
                    if a["verdict_reason_code"] != "MODEL1_DIRECT_REJECTION":
                        assert a["supporting_feature_fusion"]["configuration"]["weight_profile"] == arm
                    expect = p["decisions"][arm]
                    evidence.append(dict(image=row["image"], parent=f["id"], profile=arm,
                                         api_grade=f["quality"], replay_grade=expect["grade"],
                                         api_reason=a["verdict_reason_code"], replay_reason=expect["reason"]))
                print(row["image"], arm, len(fish), flush=True)
        from study import write_csv
        write_csv(HERE/"api_parity.csv", evidence)
        camera_check(api, root, next(r for r in rows if r["smoke_only"]), folder)
    assert all(r["api_grade"] == r["replay_grade"] and r["api_reason"] == r["replay_reason"] for r in evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT)
    check(parser.parse_args().root)
