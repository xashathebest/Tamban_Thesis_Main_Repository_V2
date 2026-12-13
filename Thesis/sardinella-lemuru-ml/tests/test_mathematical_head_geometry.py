import json

import cv2
import numpy as np
import pytest

from src.inference.mathematical_head_geometry import FEATURES, METHOD, ProvisionalHeadGeometryConfig, measure_mathematical_head_geometry
from src.evaluation.head_geometry_reference import build_reference_report


def specimen(angle=0, intact=False):
    mask = np.zeros((400, 400), np.uint8)
    cv2.fillPoly(mask, [np.array([(90, 170), (220, 170), (310, 200), (220, 230), (90, 230)])], 1)
    if intact:
        cv2.ellipse(mask, (90, 200), (50, 30), 0, 90, 270, 1, -1)
    tail = np.zeros_like(mask)
    tail[:, 260:] = mask[:, 260:]
    transform = cv2.getRotationMatrix2D((200, 200), angle, 1)
    mask = cv2.warpAffine(mask, transform, (400, 400), flags=cv2.INTER_NEAREST)
    tail = cv2.warpAffine(tail, transform, (400, 400), flags=cv2.INTER_NEAREST)
    y, x = np.nonzero(tail)
    return mask, [{"region": "Tail", "confidence": .95, "bbox": (x.min(), y.min(), x.max()+1, y.max()+1)}]


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_native_profile_polarity_and_flat_terminal_plane(angle):
    mask, parts = specimen(angle)
    before = mask.copy()
    result = measure_mathematical_head_geometry(mask, parts)
    assert result["supports_head_removal"] is True
    assert result["orientation_source"] == "owned_model2_tail_and_skeleton"
    assert len(result["centerline_px"]) == len(result["width_profile"]) == 101
    assert result["fish_length_px"] == pytest.approx(220, abs=4)
    assert result["features"]["endpoint_flatness"] < .025
    assert result["provisional"] and not result["calibrated"]
    assert np.array_equal(mask, before)
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("angle", [0, 35, 90, 145, 180, 250])
def test_smooth_head_must_not_support_absence_even_without_head_detection(angle):
    result = measure_mathematical_head_geometry(*specimen(angle, intact=True))
    assert result["supports_head_removal"] is False


def test_missing_polarity_head_evidence_holes_and_fragments_withhold():
    mask, parts = specimen()
    unresolved = measure_mathematical_head_geometry(mask)
    assert not unresolved["supports_head_removal"]
    assert unresolved["profile_direction"] == "polarity_unresolved"
    assert all(value is None for value in unresolved["features"].values())
    head = {"region": "Head", "confidence": .95, "bbox": (80, 165, 120, 235)}
    assert not measure_mathematical_head_geometry(mask, parts + [head])["supports_head_removal"]
    mask[185:215, 130:180] = 0
    assert "native_mask_holes" in measure_mathematical_head_geometry(mask, parts)["reasons"]
    mask, parts = specimen()
    mask[20:70, 20:70] = 1
    assert "fragmented_native_mask" in measure_mathematical_head_geometry(mask, parts)["reasons"]


def test_invalid_config_and_empty_masks_are_explicit():
    with pytest.raises(ValueError):
        ProvisionalHeadGeometryConfig(profile_samples=50)
    assert measure_mathematical_head_geometry(None)["status"] == "unavailable"


@pytest.mark.parametrize("safeguard", ["none", "clipped", "unassigned_head", "association", "model2", "unknown_mask"])
def test_provisional_path_cannot_bypass_existing_safeguards(monkeypatch, safeguard):
    from src.inference import head_integrity
    original = head_integrity.measure_mask_anatomy

    def inconclusive_legacy_cut(*args, **kwargs):
        result = original(*args, **kwargs)
        result["cut_end_confirmed"] = False
        return result

    monkeypatch.setattr(head_integrity, "measure_mask_anatomy", inconclusive_legacy_cut)
    mask, parts = specimen()
    parts += [{"region": "Body", "confidence": .95, "bbox": (100, 172, 210, 228)}]
    metadata = {"backend": "mobilesam_experimental", "ownership": {
        "mask_geometry_checks_passed": True, "engineering_checks_passed": False,
        "conflicting_parent_ids": [], "reasons": ["required_head_evidence_unavailable"]}}
    options = dict(mask_metadata=metadata)
    if safeguard == "clipped":
        options["clipped"] = True
    elif safeguard == "unassigned_head":
        options["unassigned_heads"] = [{"region": "Head", "confidence": .9, "bbox": (85, 170, 120, 230)}]
    elif safeguard == "association":
        options["association_reliable"] = False
    elif safeguard == "model2":
        options["model2_available"] = False
    elif safeguard == "unknown_mask":
        options["mask_metadata"] = {}
    report = head_integrity.assess_head_integrity(mask, parts, **options)
    assert (report["grade_effect"] == "reject") == (safeguard == "none")
    assert report["mathematical_geometry"].get("used_for_grading", False) == (safeguard == "none")
    if safeguard == "none":
        assert report["cut_confirmation_source"] == "provisional_skeleton_terminal_plane"


def verified_manifest():
    rows = []
    for split in ("reference", "calibration", "test"):
        for label in ("intact", "headless"):
            for i in range(5):
                identity = f"{split}-{label}-{i}"
                rows.append(dict(label=label, split=split, verified=True, reviewer="independent",
                    mask_ownership_verified=True, orientation_verified=True, method=METHOD,
                    specimen_id=identity, image_sha256=identity, capture_session_id=identity,
                    features={k: float(i * .01 + (label == "headless")) for k in FEATURES}))
    return {"examples": rows}


def test_no_labels_means_no_metrics_and_no_runtime_activation():
    report = build_reference_report({"examples": []})
    assert report["metrics"] is None and report["calibrated"] is False
    assert not report["runtime_activation"]


def test_reference_protocol_rejects_leakage_and_unverified_predictions():
    manifest = verified_manifest()
    report = build_reference_report(manifest)
    assert report["metrics"]["false_positive"] == 0  # synthetic protocol check, not fish accuracy
    assert not report["runtime_activation"]
    manifest["examples"][-1]["capture_session_id"] = manifest["examples"][0]["capture_session_id"]
    with pytest.raises(ValueError, match="Leakage"):
        build_reference_report(manifest)
    manifest = verified_manifest()
    manifest["examples"][0]["verified"] = False
    with pytest.raises(ValueError, match="verified"):
        build_reference_report(manifest)
