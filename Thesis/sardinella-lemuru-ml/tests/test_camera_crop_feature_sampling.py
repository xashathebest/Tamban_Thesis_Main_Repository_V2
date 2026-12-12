"""Live crop features share the adaptive native-frame segmentation schedule."""
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.api.camera import CameraInspectionService
from src.api.domain import Detection, InspectionState
from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule
from src.inference.yolo_quality_model import FishQualityObservation, YoloQualityModel
from test_experimental_segmentation_pipeline import Service


@pytest.fixture
def live(tmp_path, monkeypatch):
    decoder = Service()
    monkeypatch.setattr("src.inference.mobilesam_backend.get_mobilesam_service", lambda: decoder)
    def create(detections=None, backend="mobilesam_experimental"):
        detections = detections or [Detection(0, "Fish", .9, (20, 30, 280, 90), 1)]
        detector = SimpleNamespace(model=object(), predict=lambda _: detections, weights_path=None)
        quality = YoloQualityModel(Path("fixture.pt"), device="cpu")
        quality.model = object()
        service = CameraInspectionService(InspectionState(), detector, quality_model=quality,
            quality_inference_mode="crop", quality_interval=1, segmentation_backend=backend,
            camera_profile_path=tmp_path / "camera.yaml")
        observed = []
        def predict(crop, track_id, **options):
            context = options["mask_context"]
            observed.append((context, options))
            return FishQualityObservation(track_id, None, None, (), {},
                {"fish_mask": {"status": "refined_after_current_part_inference"}})
        quality.predict = predict
        recorded = []
        monkeypatch.setattr(service, "_record_quality_observation", lambda detection, result, *args, **kwargs: recorded.append(result))
        monkeypatch.setattr(service, "_update_image_statistics", lambda *args: None)
        monkeypatch.setattr(service, "_save_hard_negative_candidate", lambda *args, **kwargs: None)
        monkeypatch.setattr(service, "_annotate", lambda frame, *args: frame)
        monkeypatch.setattr(service, "_annotate_quality", lambda frame, *args: frame)
        monkeypatch.setattr(service.state, "process_detections", lambda *args, **kwargs: [])
        return service, decoder, observed, recorded
    return create


def test_crop_samples_native_frame_once_then_reports_explicit_stable_deferral(live):
    service, decoder, observed, recorded = live()
    now = [0.]
    service._sam_schedule = AdaptiveSegmentationSchedule(minimum_frame_interval=1,
        minimum_seconds=0., refresh_frame_interval=10, clock=lambda: now[0])
    frame = np.zeros((120, 640, 3), np.uint8)
    service.process_frame(frame, cv2)
    assert len(observed) == 1
    context, options = observed[0]
    assert context.backend == "mobilesam_experimental"
    assert [parent.track_id for parent in context._experimental.parents] == [1]
    assert len(decoder.frames) == len(decoder.prompts) == 1
    assert service._sam_schedule.samples == 1
    assert options["frame_quality"]["adaptive_segmentation"]["last_reason"] == "first_sample"
    # The model revalidates ownership after part inference; its metadata wins.
    assert recorded[0].analysis["fish_mask"]["status"] == "refined_after_current_part_inference"
    now[0] = 1.
    service.process_frame(frame.copy(), cv2)
    context, options = observed[-1]
    assert context.backend == "geometry_only"
    assert options["frame_quality"]["adaptive_segmentation"]["last_reason"] == "stable_geometry_waiting_for_refresh"
    assert options["frame_quality"]["adaptive_segmentation"]["backend"] == "geometry_only"
    assert service._sam_schedule.samples == 1
    assert len(decoder.frames) == 1


def test_crop_mask_ownership_includes_untracked_duplicate_and_finalized_neighbors(live, monkeypatch):
    detections = [Detection(0, "Fish", .9, (20, 30, 280, 90), 1),
        Detection(0, "Fish", .9, (340, 30, 600, 90), 2),
        Detection(0, "Fish", .8, (300, 30, 320, 90), None),
        Detection(0, "Fish", .8, (310, 30, 330, 90), 1)]
    service, decoder, observed, _ = live(detections)
    monkeypatch.setattr(service.state.tracking, "is_counted", lambda track_id: track_id == 2)
    service.process_frame(np.zeros((120, 640, 3), np.uint8), cv2)
    assert len(observed) == 1
    parents = observed[0][0]._experimental.parents
    assert [parent.track_id for parent in parents] == [1, 2, -1, -2]
    assert [parent.bbox for parent in parents] == [row.bbox for row in detections]
    assert len(decoder.frames) == 1 and len(decoder.prompts) == 4


def test_explicit_geometry_only_does_not_claim_adaptive_deferral(live):
    service, decoder, observed, _ = live(backend="geometry_only")
    service.process_frame(np.zeros((120, 640, 3), np.uint8), cv2)
    context, options = observed[0]
    assert context.backend == "geometry_only"
    assert options["frame_quality"]["adaptive_segmentation"] == {}
    assert not decoder.frames
