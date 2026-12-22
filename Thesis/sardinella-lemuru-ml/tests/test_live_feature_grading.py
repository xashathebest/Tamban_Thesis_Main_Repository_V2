"""Camera-path contracts. Synthetic pixels and labels exercise wiring, not accuracy."""
from dataclasses import replace
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.api.camera import CameraInspectionService
from src.api.domain import Detection, FishLifecycle, InspectionState
from src.api.export import inspection_row
from src.api.image_analysis import StillImageAnalyzer
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.part_types import PartDetection
from src.inference.supporting_feature_fusion import (
    WHOLE_IMPLEMENTATION_SHA256, load_supporting_fusion_config, profile_settings,
)
from src.inference.whole_fish_measurements import WHOLE_METHODS
from src.inference.yolo_fish_detector import FishDetection
from test_experimental_segmentation_pipeline import PARENTS, Service, model
from test_fusion_profiles import CHECKPOINT, setup_policy


@pytest.fixture
def camera_scene(tmp_path, monkeypatch):
    monkeypatch.delenv("FISH_LIVE_PERFORMANCE_PROFILE", raising=False)
    decoder = Service()
    decoder.status = lambda: {"status": "available"}
    monkeypatch.setattr("src.inference.mobilesam_backend.get_mobilesam_service", lambda: decoder)

    def create(*, mode="assisted", profile="60_40", inference="full_frame", calibrations=None, camera_index=2):
        base = load_supporting_fusion_config(weight_profile=profile)
        cfg = replace(base, enabled=True, mode=mode, measurement_profile="realtime",
                      calibrations={**base.calibrations, **(calibrations or {})}, **profile_settings(profile))
        quality = model()
        quality.checkpoint_sha256_full = CHECKPOINT
        quality._grading_engine = WeightedGradingEngine(
            GradingConfig(grading_mode="tail_optional_v1", head_weight=.25, body_weight=.60,
                          tail_weight=.15, image_diagnostics_enabled=False), supporting_fusion_config=cfg)
        x, y = (20, 30) if inference == "crop" else (0, 0)
        parts = [PartDetection.from_source_class(i, .96, (l-x, t-y, r-x, b-y)) for i, (l,t,r,b) in enumerate(
            [(90, 38, 215, 82), (30, 47, 75, 73), (230, 50, 260, 70)])]
        quality._infer_parts = lambda _: (parts, parts)
        box = PARENTS[0].bbox
        detector = SimpleNamespace(model=object(), weights_path=None,
            predict=lambda _: [Detection(0, "Fish", .99, box, 1, lifecycle=FishLifecycle.CONFIRMED)],
            detect=lambda _: [FishDetection(box, .99)])
        camera = CameraInspectionService(InspectionState(), detector, camera_index=camera_index,
            quality_model=quality, quality_inference_mode=inference, quality_interval=1,
            segmentation_backend="mobilesam_experimental", camera_profile_path=tmp_path/"camera.yaml")
        camera._sam_schedule.clock = lambda: 0.
        frame = np.full((120, 320, 3), (65, 168, 190), np.uint8)
        return camera, frame, decoder
    return create


def observe(camera, frame, index):
    current = frame.copy()
    current[0, 0, 0] += index
    camera.process_frame(current, cv2, captured_at=100. + index * .1)
    return camera._track_grades[1]


def mark(frame):
    frame = frame.copy()
    cv2.line(frame, (110, 54), (170, 66), (20, 20, 20), 3)
    return frame


@pytest.mark.parametrize("mode", ["assisted", "experimental"])
@pytest.mark.parametrize("profile", ["60_40", "50_50"])
def test_live_rechecks_native_pixels_before_grade_lock_and_matches_media(camera_scene, mode, profile):
    camera, frame, decoder = camera_scene(mode=mode, profile=profile)
    initial = observe(camera, frame, 1)
    assert initial.quality is None and not camera.state.tracking.is_grade_locked(1)
    verdict = observe(camera, mark(frame), 2)
    assert len(decoder.frames) == 2
    assert camera._sam_schedule.last_reason == "live_decision_refresh"
    assert camera.state.tracking.is_grade_locked(1)
    assert verdict.quality == "Class B" and verdict.quality_confidence is None
    report = verdict.analysis["supporting_feature_fusion"]
    assert report["feature_observation_frame_id"] == report["current_observation_frame_id"] == 2
    assert report["configuration"]["weight_profile"] == profile
    assert verdict.analysis["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    assert report["components"]["crack"]["used_in_final_decision"]
    assert all(c["measurement_source_id"] == "camera:2" for k,c in report["components"].items() if k != "model2")
    assert inspection_row(dict(id=1, quality=verdict.quality, analysis=verdict.analysis))["grade"] == "Class B"
    assert observe(camera, frame, 3).quality == "Class B"
    assert len(decoder.frames) == 2
    still = StillImageAnalyzer(camera.model, camera.quality_model).analyze(
        mark(frame), frame_id="same-pixels", segmentation_backend="mobilesam_experimental", analysis_profile="quick")
    photo, = still["fish"]
    assert photo["quality"] == verdict.quality
    assert photo["analysis"]["grade_trace"]["crack_hypothesis"]["span_width_fraction"] == pytest.approx(
        verdict.analysis["grade_trace"]["crack_hypothesis"]["span_width_fraction"])


def test_live_monitor_counts_rule_based_change(camera_scene):
    from test_feature_monitor import node, feature

    camera, frame, _ = camera_scene()
    observe(camera, frame, 1)
    result = observe(camera, mark(frame), 2)
    view = node([dict(id=1, quality=result.quality, analysis=result.analysis)])
    assert view["overview"]["changed"] == 1 and view["overview"]["mixtureApplied"] == 0
    crack = feature(view, "crack")
    assert crack["applied"] and crack["sourceId"] == "camera:2"
    assert "crack" in crack["applicationReason"].lower() and "rejection" not in crack["applicationReason"]


def test_track_counted_before_confirmation_updates_one_live_event(camera_scene):
    from src.api.domain import TrackingConfig

    camera, frame, decoder = camera_scene()
    camera.state = InspectionState(TrackingConfig(line_position=150.5 / frame.shape[1]))
    camera.quality_interval = 3
    camera.quality_model.finalize_track = lambda _: None  # Keep this test free of saved crops.
    observe(camera, frame, 1)
    camera.model.predict = lambda _: [
        Detection(0, "Fish", .99, (21, 30, 281, 90), 1, lifecycle=FishLifecycle.CONFIRMED)]
    observe(camera, frame, 2)
    pending, = camera.state.tracking.history()
    assert pending["quality"] in (None, "Ungraded")
    observe(camera, frame, 3)
    observe(camera, mark(frame), 4)
    event, = camera.state.tracking.history()
    assert len(decoder.frames) == 2
    assert event["track_id"] == pending["track_id"] and event["quality"] == "Class B"
    assert event["analysis"]["grade_lock"]["locked"]
    assert event["analysis"]["supporting_feature_fusion"]["feature_observation_frame_id"] == 4
    assert inspection_row(event)["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    observe(camera, frame, 5)
    assert len(camera.state.tracking.history()) == 1


def test_crop_camera_uses_same_profile_and_native_measurement_source(camera_scene):
    camera, frame, _ = camera_scene(inference="crop")
    observe(camera, frame, 1)
    verdict = observe(camera, mark(frame), 2)
    assert verdict.quality == "Class B"
    report = verdict.analysis["supporting_feature_fusion"]
    assert report["configuration"]["weight_profile"] == "60_40"
    assert report["components"]["crack"]["measurement_source_id"] == "camera:2"
    assert verdict.analysis["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"


def test_old_crack_cannot_limit_a_fresh_intact_observation(camera_scene):
    camera, frame, decoder = camera_scene(mode="experimental")
    assert observe(camera, mark(frame), 1).quality is None
    result = observe(camera, frame, 2)
    assert result.quality == "Class A"
    assert not result.analysis["grade_trace"]["crack_hypothesis"]
    assert result.analysis["supporting_feature_fusion"]["feature_observation_frame_id"] == 2


def test_owned_pixels_can_change_the_grade_with_identical_anatomy(camera_scene):
    # Each branch uses a fresh owner. Only the second observation's native
    # pixels differ. The detector, anatomy labels and active policy are fixed.
    results = []
    for change in (False, True):
        camera, frame, _ = camera_scene()
        observe(camera, frame, 1)
        result = observe(camera, mark(frame) if change else frame, 2)
        fusion = result.analysis["supporting_feature_fusion"]
        assert fusion["configuration"]["weight_profile"] == "60_40"
        assert fusion["feature_observation_frame_id"] == 2
        results.append(result)
    intact, damaged = results
    assert intact.quality == "Class A"
    assert damaged.quality == "Class B"
    assert damaged.analysis["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    assert damaged.analysis["supporting_feature_fusion"]["components"]["crack"]["used_in_final_decision"]
    assert intact.analysis["observed_regions"] == damaged.analysis["observed_regions"]


def test_all_four_supporting_features_can_weight_live_grade(camera_scene):
    camera, frame, _ = camera_scene()
    # Keep the real crack detector but isolate the numeric path from the size rule.
    engine = camera.quality_model._grading_engine
    engine.supporting_fusion_config = replace(engine.supporting_fusion_config, crack_class_b_width_fraction=1.)
    frame = frame.copy()
    cv2.line(frame, (110, 54), (134, 66), (20, 20, 20), 3)
    observe(camera, frame, 1)
    verdict = observe(camera, frame, 2)
    assert verdict.quality == "Class A"
    report = verdict.analysis["supporting_feature_fusion"]
    assert report["contribution_applied"] and report["applied_weight_total"] == pytest.approx(1.)
    for name, component in report["components"].items():
        assert component["applied_weight"] > 0, (name, component["reason"], component["measurement_method"])
        assert component["actual_weighted_contribution"]["Class A"] > 0
        assert component["scoring_basis"] == ("model2" if name == "model2" else "experimental_unvalidated")


def camera_calibration():
    # Synthetic calibration fixture accepted only for the named camera and checkpoint.
    row = setup_policy(outcomes={"color": "Class A"}).calibrations["color"]
    row.update(source_id="camera:2", measurement_method=WHOLE_METHODS["color"],
               measurement_implementation_sha256=WHOLE_IMPLEMENTATION_SHA256,
               validation_metrics={"class_counts": {"Class A": 1, "Class B": 1, "Class C": 1},
                   "source_group_bootstrap_improvement_90_interval": [.1, .2], "brier_improvement": .1})
    row["paired_model2_validation"]["measurement_method"] = row["measurement_method"]
    return {"color": row}


@pytest.mark.parametrize("camera_index", [2, 3])
@pytest.mark.parametrize("mode", ["validated", "assisted"])
def test_live_calibration_requires_the_matching_camera(camera_scene, camera_index, mode):
    camera, frame, _ = camera_scene(calibrations=camera_calibration(), mode=mode, camera_index=camera_index)
    observe(camera, frame, 1)
    result = observe(camera, frame, 2)
    report = result.analysis["supporting_feature_fusion"]
    color = report["components"]["color"]
    assert color["measurement_source_id"] == f"camera:{camera_index}"
    assert color["calibration_source_id"] == "camera:2"
    if camera_index == 2:
        assert color["scoring_basis"] == "validated"
        assert color["calibration_exclusion_reason"] is None and color["applied_weight"] > 0
    else:
        assert color["calibration_exclusion_reason"] == "calibration_capture_context_mismatch"
        assert color["scoring_basis"] == ("experimental_unvalidated" if mode == "assisted" else None)
        if mode == "validated":
            assert color["applied_weight"] == 0


def test_new_session_resets_segmentation_clock_and_reloads_measurement_profile(camera_scene):
    camera, frame, decoder = camera_scene()
    observe(camera, frame, 1)
    observe(camera, frame, 2)
    camera.reset_session()
    assert not camera._decision_samples and not camera._sam_schedule.samples
    assert observe(camera, frame, 1).quality is None
    assert len(decoder.frames) == 3 and camera._sam_schedule.last_reason == "first_sample"
    engine = camera.quality_model._grading_engine
    engine.supporting_fusion_config = replace(engine.supporting_fusion_config, measurement_profile="research")
    camera.reset_session()
    assert camera.performance_profile == "research" and camera._sam_schedule is None
    assert observe(camera, frame, 1).analysis["measurement_execution"]["research"]


def test_policy_update_clears_live_samples_and_reports_the_camera_scope(camera_scene, monkeypatch, tmp_path):
    from src.api import app

    camera, frame, _ = camera_scene(calibrations=camera_calibration())
    monkeypatch.setattr(app, "service", camera)
    monkeypatch.setattr(app, "state", camera.state)
    monkeypatch.setattr(app, "quality_model", camera.quality_model)
    monkeypatch.setattr(app, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(app, "inspection_sessions", SimpleNamespace(active=False))
    monkeypatch.setattr(app, "_status_payload", lambda: {})
    (tmp_path/"configs").mkdir()
    observe(camera, frame, 1)
    assert camera._track_grades
    status = app._update_feature_settings({"feature_measurement_profile": "research"})
    live = status["supporting_features"]["live"]
    assert live["source_id"] == "camera:2" and live["source_matched_calibrations"] == ["color"]
    assert live["measurement_profile"] == "research" and camera._sam_schedule is None
    assert not camera._track_grades and not camera.quality_model._feature_windows
    assert not camera.surface_damage_evidence() and camera._frame_mask_context is None
    assert not camera.state.tracking.active_tracks()


def test_failed_confirmation_can_start_a_new_measurement_window(camera_scene):
    camera, frame, _ = camera_scene()
    observe(camera, frame, 1)
    camera._decision_samples.add(1)
    camera._record_model2_failures(frame, camera.model.predict(frame), "fixture inference failure")
    assert not camera._decision_samples and not camera.quality_model._feature_windows
    assert observe(camera, frame, 2).quality is None
    assert observe(camera, mark(frame), 3).quality == "Class B"
    assert camera._sam_schedule.last_reason == "live_decision_refresh"


@pytest.mark.parametrize("key", ["source_id", "model2_checkpoint_sha256"])
def test_retained_features_cannot_cross_source_or_checkpoint(key):
    from collections import deque
    from test_assisted_feature_grading import evidence, score

    window = deque(maxlen=4)
    initial = evidence(frame=1)
    assert score(initial, window=window).quality == "Class B"
    deferred = evidence(frame=2)
    deferred[-1][key] = "different"
    analysis = deferred[0].analysis
    analysis.pop("whole_fish_feature_measurements")
    analysis["frame_quality"] = {"latest": {"adaptive_segmentation": {
        "backend": "geometry_only", "last_reason": "stable_geometry_waiting_for_refresh"}}}
    assert score(deferred, window=window).quality is None and not window
