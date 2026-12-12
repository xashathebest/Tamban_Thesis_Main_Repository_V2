"""Crop detections update frame-owned masks without repeating SAM inference."""
from copy import deepcopy

import numpy as np
import pytest

from src.inference.association import ParentAnchor
from src.inference.body_feature_scoring import load_artifact
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.preprocessing import RuntimeMaskContext, crop_fish
from test_experimental_segmentation_pipeline import PARENTS, Service, model, parts


def prepared(monkeypatch, *, parents=PARENTS):
    frame = np.random.default_rng(8).integers(30, 220, (120, 640, 3), dtype=np.uint8)
    service = Service()
    monkeypatch.setattr("src.inference.mobilesam_backend.get_mobilesam_service", lambda: service)
    context = RuntimeMaskContext(frame, frame_id="crop-frame", backend="mobilesam_experimental")
    context.prepare_instances(parents)
    quality = model()
    quality.quality_inference_mode = "crop"
    artifact, _, error = load_artifact()
    assert error is None
    artifact = deepcopy(artifact)
    artifact["body_feature_weights"] = {"size": 0., "color": .3, "texture": 0., "cracks": 0.}
    for family in artifact["families"].values():
        family["minimum"] = [-1e9] * len(family["keys"])
        family["maximum"] = [1e9] * len(family["keys"])
    quality._grading_engine = WeightedGradingEngine(GradingConfig(
        grading_mode="tail_optional_v1", image_diagnostics_enabled=False),
        body_feature_enabled=True, body_feature_artifact=artifact)
    return frame, service, context, quality


def inspect(quality, frame, context, parent, *, source_frame=None, frame_id="crop-frame", ambiguous=False):
    crop, bounds = crop_fish(frame, parent.bbox, padding=12)
    native = [part for part in parts() if (part.bbox[0] < 300) == (parent.track_id == 1)]
    local = [quality._part_to_crop(part, bounds.origin, crop.shape) for part in native]
    quality._infer_parts = lambda _: (local, local)
    return quality.predict(crop, parent.track_id, stabilize=False, frame_id=frame_id,
        parent_bbox=parent.bbox, detection_confidence=parent.confidence, frame_shape=frame.shape,
        crop_bounds=bounds, measurement_frame=frame if source_frame is None else source_frame,
        mask_context=context, frame_quality={"association_ambiguous": ambiguous})


def body(observation):
    return observation.analysis["frame_quality"]["latest"]["body_feature_evidence"]


def test_crop_detections_recover_cached_unavailable_mask_and_score_real_measurements(monkeypatch):
    frame, service, context, quality = prepared(monkeypatch)
    _, bounds = crop_fish(frame, PARENTS[0].bbox, padding=12)
    assert context.get(1, bounds)[0] is None  # SAM ran before crop anatomy existed.
    context.adaptive_segmentation = {"backend": "mobilesam_experimental", "last_reason": "first_sample"}
    observation = inspect(quality, frame, context, PARENTS[0])
    assert body(observation)["status"] == "estimated_measurements"
    assert body(observation)["values"]["color.mean_value"] > 0
    scoring = observation.analysis["feature_fusion"]["experimental_body_features"]
    assert scoring["used_for_grading"] and scoring["features"]["color"]["used_for_grading"]
    assert context.segmentation_report(1)["engineering_checks_passed"]
    assert len(service.frames) == 1 and len(service.prompts) == len(PARENTS)
    assert observation.analysis["frame_quality"]["latest"]["adaptive_segmentation"] == context.adaptive_segmentation


def test_each_crop_preserves_other_parents_and_previous_anatomical_evidence(monkeypatch):
    frame, service, context, quality = prepared(monkeypatch)
    first = inspect(quality, frame, context, PARENTS[0])
    second = inspect(quality, frame, context, PARENTS[1])
    assert body(first)["status"] == body(second)["status"] == "estimated_measurements"
    assert len(context._experimental.parents) == 2
    assert len(context._experimental.parts) == 4
    assert all(context.segmentation_report(identity)["engineering_checks_passed"] for identity in (1, 2))
    assert len(service.frames) == 1 and len(service.prompts) == 2


def test_crop_ownership_update_failure_preserves_model_verdict(monkeypatch):
    frame, service, context, quality = prepared(monkeypatch)
    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic ownership adapter failure")
    monkeypatch.setattr(context, "prepare_instances", fail)
    observation = inspect(quality, frame, context, PARENTS[0])
    assert observation.quality == "Class A"
    assert body(observation)["status"] == "unavailable"
    assert not observation.analysis["feature_fusion"]["experimental_body_features"]["used_for_grading"]
    assert len(service.frames) == 1 and len(service.prompts) == 2


@pytest.mark.parametrize("invalid", ["source_object", "source_pixels", "frame_id", "association", "neighbor_overlap"])
def test_crop_handoff_never_promotes_wrong_source_or_ambiguous_ownership(monkeypatch, invalid):
    parents = PARENTS
    if invalid == "neighbor_overlap":
        parents = (PARENTS[0], ParentAnchor(2, (200, 30, 460, 90), .98))
    frame, service, context, quality = prepared(monkeypatch, parents=parents)
    source = frame.copy() if invalid in {"source_object", "source_pixels"} else frame
    if invalid == "source_pixels":
        source[50, 100] ^= 1
    observation = inspect(quality, frame, context, parents[0], source_frame=source,
        frame_id="other-frame" if invalid == "frame_id" else "crop-frame",
        ambiguous=invalid == "association")
    assert body(observation)["status"] == "unavailable"
    assert not observation.analysis["feature_fusion"]["experimental_body_features"]["used_for_grading"]
    assert context._experimental.parts == []
    assert len(service.frames) == 1 and len(service.prompts) == len(parents)
