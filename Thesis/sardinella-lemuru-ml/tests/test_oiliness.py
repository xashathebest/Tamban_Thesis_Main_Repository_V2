"""Numerical sheen checks, ownership isolation, and feature-record completeness."""
from copy import deepcopy
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.features.oiliness import measure_oiliness
from src.inference.association import ParentAnchor
from src.inference.frame_diagnostics import parent_damage
from src.inference.preprocessing import CropBounds, RuntimeMaskContext
from src.inference.surface_evidence import measure_owned_surface


def scene():
    image = np.full((90, 240, 3), 130, np.uint8)
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.ellipse(mask, (110, 45), (100, 35), 0, 0, 360, 1, -1)
    image[35:45, 35:80] = 245
    return image, mask.astype(bool)


def provider(image, masks, *, boxes=None):
    boxes = boxes or {identity: (0, 0, image.shape[1], image.shape[0]) for identity in masks}
    return SimpleNamespace(frame=cv2.cvtColor(image, cv2.COLOR_RGB2BGR), frame_id="frame", frame_key="key",
        candidates={identity: {"mask": mask} for identity, mask in masks.items()},
        ownership={identity: {"status": "checks_passed_unvalidated", "reasons": []} for identity in boxes},
        reviewed_instances={}, reviewed_ownership={}, parents=[ParentAnchor(identity, tuple(box)) for identity, box in boxes.items()],
        is_current=lambda: True)


def decode(encoded):
    result = np.zeros(encoded["shape"], bool)
    for row, start, length in encoded["runs"]:
        result[row, start:start+length] = True
    return result


def test_highlight_fraction_is_exact_and_saturated_colors_are_not_oiliness():
    image = np.array([[[230,230,230], [255,0,0], [229,229,229], [250,200,200], [250,199,200], [0,0,0]]], np.uint8)
    result = measure_oiliness(image, np.ones((1,6), bool))
    assert result["status"] == "measured"
    assert result["highlight_fraction_percent"] == pytest.approx(100/3)
    assert result["highlight_pixel_count"] == 2
    assert result["analyzed_pixel_count"] == 6
    assert decode(result["binary_mask"]).tolist() == [[True,False,False,True,False,False]]
    assert result["thresholds"] == {"hsv_value_min": .90, "hsv_saturation_max": .20}
    assert result["calibrated_measurements"] is None and result["used_for_grading"] is False


def test_outside_background_and_other_fish_do_not_change_surface_sheen():
    image, mask = scene()
    first = measure_oiliness(image, mask)
    image[~mask] = np.random.default_rng(37).integers(0, 256, (int((~mask).sum()), 3), dtype=np.uint8)
    assert measure_oiliness(image, mask) == first
    assert first["highlight_pixel_count"] == 450
    assert first["highlight_fraction_percent"] == pytest.approx(100*450/mask.sum())
    assert not (decode(first["binary_mask"]) & ~mask).any()


def test_measured_zero_highlights_is_distinct_from_no_measurement():
    image = np.full((2, 3, 3), 120, np.uint8)
    measured = measure_oiliness(image, np.ones((2,3), bool))
    unavailable = measure_oiliness(image, np.zeros((2,3), bool))
    assert measured["status"] == "measured" and measured["highlight_fraction_percent"] == 0
    assert measured["highlight_pixel_count"] == 0
    assert unavailable["status"] == "unavailable" and unavailable["highlight_fraction_percent"] is None
    assert unavailable["highlight_pixel_count"] is None and unavailable["reason"]


@pytest.mark.parametrize("fault", ["missing", "stale", "empty", "rectangle", "identity"])
def test_invalid_fish_masks_keep_both_feature_records_unavailable(fault):
    image, mask = scene()
    instance = provider(image, {7: mask})
    if fault == "missing": instance.candidates = {}
    elif fault == "stale": instance.is_current = lambda: False
    elif fault == "empty": instance.candidates[7]["mask"][:] = False
    elif fault == "rectangle": instance.candidates[7]["mask"][:] = True
    else: instance.ownership[7]["reasons"] = ["candidate_parent_identity_mismatch"]
    evidence = measure_owned_surface(instance, 7)
    for name, value in (("brightness", "mean_brightness"), ("oiliness", "highlight_fraction_percent")):
        assert evidence[name]["status"] == "unavailable"
        assert evidence[name][value] is None and evidence[name]["reason"]
        assert evidence[name]["parent_track_id"] == 7


def test_overlapping_and_unsegmented_neighbors_never_contribute_highlights():
    image, mask = scene()
    image[mask] = 245
    other = np.roll(mask, 35, axis=1)
    instance = provider(image, {7: mask, 8: other}, boxes={7:(10,10,211,81),8:(45,10,239,81),9:(0,0,40,90)})
    for identity in (7,8,9):
        result = measure_owned_surface(instance, identity)
        oiliness, brightness = result["oiliness"], result["brightness"]
        assert oiliness["analyzed_pixel_count"] == brightness["brightness_pixel_count"]
        assert oiliness["mask_coverage"] == brightness["brightness_mask_coverage"]
        highlights, owned = decode(oiliness["binary_mask"]), decode(brightness["owned_mask"])
        assert not (highlights & ~owned).any()
        if identity == 9:
            assert oiliness["status"] == "unavailable"
        else:
            x,y,right,bottom = oiliness["crop_bounds"]
            assert not (owned & (mask & other)[y:bottom,x:right]).any()
            assert oiliness["measurement_reliability"] == brightness["measurement_reliability"]
            assert oiliness["mask_coverage"] < 1


def test_oiliness_failures_preserve_brightness_and_crack_processing(monkeypatch):
    image, mask = scene()
    def fail(*args, **kwargs): raise RuntimeError("synthetic optional failure")
    monkeypatch.setattr("src.inference.surface_evidence.measure_oiliness", fail)
    result = measure_owned_surface(provider(image, {7:mask}), 7)
    assert result["brightness"]["status"] == "measured"
    assert result["surface_damage"]["status"] == "not_detected"
    assert result["oiliness"]["status"] == "unavailable"
    assert result["oiliness"]["highlight_fraction_percent"] is None
    assert result["oiliness"]["error_type"] == "RuntimeError"


def test_crack_failures_preserve_both_surface_measurements(monkeypatch):
    image, mask = scene()
    def fail(*args, **kwargs): raise RuntimeError("synthetic crack failure")
    monkeypatch.setattr("src.inference.surface_evidence.analyze_owned_surface", fail)
    result = measure_owned_surface(provider(image, {7:mask}), 7)
    assert result["brightness"]["status"] == result["oiliness"]["status"] == "measured"
    assert result["surface_damage"]["status"] == "unavailable"


def test_cached_oiliness_is_immutable_to_consumers():
    image, mask = scene()
    instance = provider(image, {7:mask})
    result = measure_owned_surface(instance, 7)
    saved = deepcopy(result["oiliness"])
    result["oiliness"]["highlight_fraction_percent"] = -1
    result["oiliness"]["binary_mask"]["runs"].clear()
    assert measure_owned_surface(instance, 7)["oiliness"] == saved


def test_runtime_without_whole_fish_ownership_has_explicit_feature_records():
    image, _ = scene()
    context = RuntimeMaskContext(image, frame_id="fallback", backend="geometry_only")
    result = parent_damage(image, CropBounds(0,0,240,90), 7, mask_context=context, frame_id="fallback")
    assert result["brightness"]["status"] == result["oiliness"]["status"] == "unavailable"
    assert result["brightness"]["mean_brightness"] is None
    assert result["oiliness"]["highlight_fraction_percent"] is None
    assert result["oiliness"]["binary_mask"]["shape"] == [90,240]


def test_still_upload_keeps_every_detected_fish_in_both_feature_records():
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.yolo_fish_detector import FishDetection
    image, _ = scene()
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection((0,0,110,90), .98), FishDetection((110,0,240,90), .97)])
    result = StillImageAnalyzer(detector, None).analyze(image, segmentation_backend="geometry_only")
    assert result["fish_detected"] == len(result["fish"]) == 2
    for record in result["fish"]:
        for name in ("brightness", "oiliness"):
            assert record["analysis"][name]["status"] == "unavailable"
            assert record["analysis"][name]["parent_track_id"] == record["id"]


def test_preview_reuses_exact_oiliness_and_unavailable_fish_is_not_dropped():
    from src.api.segmentation_preview import generate_mask_preview
    from test_coloredfish_preview_evidence import existing_provider, scene as preview_scene
    image, service, fish = preview_scene()
    provider_instance, context = existing_provider(image, service)
    provider_instance.candidates[2]["mask"] = None
    expected = {record["id"]: measure_owned_surface(provider_instance, record["id"])["oiliness"] for record in fish}
    result = generate_mask_preview(image, fish, image_sha256="source", reused=True, mask_context=context)
    assert len(result["fish"]) == len(fish)
    for record in result["fish"]:
        assert record["analysis"]["oiliness"] == expected[record["id"]]
    assert result["fish"][1]["analysis"]["oiliness"]["status"] == "unavailable"


@pytest.mark.parametrize("mode", ["crop", "full_frame"])
def test_live_observations_preserve_oiliness_outside_damage(mode, monkeypatch, tmp_path):
    from src.api.camera import CameraInspectionService
    from src.api.domain import Detection, InspectionState, TrackingConfig
    from src.evaluation.fixbody_benchmark import PARENT, quality, scene as live_scene
    monkeypatch.setenv("LEMURU_DEBUG_INFERENCE", "false")
    monkeypatch.setenv("LEMURU_RUNTIME_DIAGNOSTICS", "false")
    monkeypatch.setenv("SEGMENTATION_BACKEND", "geometry_only")
    frame = live_scene("clean")
    mask = np.zeros(frame.shape[:2], np.uint8)
    cv2.ellipse(mask, (240,160), (120,45), 0, 0, 360, 1, -1)
    expected = measure_owned_surface(provider(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), {7: mask.astype(bool)}), 7)
    monkeypatch.setattr("src.api.camera.parent_damage", lambda *args, **kwargs: {
        **deepcopy(expected["surface_damage"]), "brightness": deepcopy(expected["brightness"]),
        "oiliness": deepcopy(expected["oiliness"])})
    detection = Detection(0, "Fish", .98, PARENT, 7)
    detector = SimpleNamespace(model=object(), weights_path=None, confidence_threshold=.5, predict=lambda _: [detection])
    service = CameraInspectionService(InspectionState(TrackingConfig(line_position=.9)), detector,
        quality_model=quality(mode), quality_inference_mode=mode, quality_interval=1,
        camera_profile_path=tmp_path / "camera.yaml")
    for _ in range(2):
        service.process_frame(frame.copy(), cv2)
    actual = service._track_grades[7].analysis
    assert actual["oiliness"] == expected["oiliness"]
    assert actual["brightness"] == expected["brightness"]
    assert "oiliness" not in actual["surface_damage"]
