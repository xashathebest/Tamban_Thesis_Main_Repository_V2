"""Known pixel patterns exercise crack detection and engineering review limits.

These tests do not establish biological crack accuracy or a grading standard.
"""
import json

import cv2
import numpy as np
import pytest

from src.features.crack_review import CrackReviewThresholds, assess_crack_amount, load_crack_review_thresholds
from src.features.fish_surface import analyze_owned_surface


def broad_split(thickness=19):
    mask = np.zeros((160, 320), np.uint8)
    cv2.ellipse(mask, (160, 80), (145, 55), 0, 0, 360, 1, -1)
    truth = np.zeros_like(mask)
    cv2.line(truth, (75, 80), (240, 80), 1, thickness)
    truth = truth.astype(bool) & mask.astype(bool)
    image = np.full((*mask.shape, 3), 180, np.uint8)
    image[truth] = 35
    return image, mask.astype(bool), truth


@pytest.mark.parametrize("thickness", [11, 19, 29, 39])
def test_large_supported_splits_retain_pixels_and_trigger_amount_review(thickness):
    image, mask, truth = broad_split(thickness)
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    prediction = result["overlay_mask"] > 0

    assert result["status"] == "suspected"
    assert np.count_nonzero(prediction & truth) / truth.sum() >= .85
    assert not (prediction & ~truth).any()
    assert not (prediction & ~mask).any()
    assert len(result["locations"]) == result["suspected_crack_count"] == 1
    assert result["crack_area_px"] == int(prediction.sum())
    assert result["crack_density"] == pytest.approx(prediction.sum() / mask.sum())
    review = result["crack_review"]
    assert review["area_percent"] == pytest.approx(100 * prediction.sum() / mask.sum())
    assert review["component_count"] == 1
    assert review["area_threshold_exceeded"] is True
    assert review["threshold_exceeded"] is True
    assert review["threshold_basis"] == "engineering_review_only"
    assert review["used_for_grading"] is result["used_for_grading"] is False
    assert result["validation_status"] == "unvalidated"
    assert result["severity"] == "unassessed"


def test_canvas_padding_does_not_change_crack_support_or_amount():
    image, mask, _ = broad_split(11)
    first = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    padded_image = np.pad(image, ((0, 160), (0, 320), (0, 0)), constant_values=255)
    padded_mask = np.pad(mask, ((0, 160), (0, 320)))
    second = analyze_owned_surface(padded_image, padded_mask, metadata={"parent_track_id": 7})

    np.testing.assert_array_equal(first["overlay_mask"], second["overlay_mask"][:160, :320])
    assert not second["overlay_mask"][160:, :].any()
    assert not second["overlay_mask"][:, 320:].any()
    assert first["crack_area_px"] > 0
    assert first["suspected_crack_count"] == second["suspected_crack_count"] == 1
    assert first["crack_review"] == second["crack_review"]
    assert first["total_crack_length_px"] == second["total_crack_length_px"]


@pytest.mark.parametrize("thickness", [19, 29])
def test_wide_branching_splits_do_not_require_a_straight_line_aspect(thickness):
    image, mask, _ = broad_split()
    image[:] = 180
    truth = np.zeros(mask.shape, np.uint8)
    for start, end in (((160,100),(160,45)), ((160,72),(110,45)), ((160,72),(210,45))):
        cv2.line(truth, start, end, 1, thickness)
    truth = truth.astype(bool) & mask
    image[truth] = 35
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    prediction = result["overlay_mask"] > 0
    assert np.count_nonzero(prediction & truth) / truth.sum() >= .85
    assert not (prediction & ~truth).any()
    assert result["crack_review"]["threshold_exceeded"] is True
    assert result["used_for_grading"] is False


def test_multiple_large_parallel_splits_are_counted_instead_of_discarded_as_fine_texture():
    image, mask, _ = broad_split()
    image[:] = 180
    truth = np.zeros(mask.shape, np.uint8)
    for y in (50, 80, 110):
        cv2.line(truth, (85, y), (235, y), 1, 19)
    truth = truth.astype(bool) & mask
    image[truth] = 35
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    prediction = result["overlay_mask"] > 0
    assert np.count_nonzero(prediction & truth) / truth.sum() >= .85
    assert not (prediction & ~truth).any()
    assert result["suspected_crack_count"] == result["crack_review"]["component_count"] == 3
    assert result["crack_review"]["area_threshold_exceeded"] is True
    assert result["crack_review"]["threshold_exceeded"] is True
    assert result["used_for_grading"] is False


def test_variable_contrast_collinear_split_is_not_mistaken_for_parallel_texture():
    image, mask, _ = broad_split()
    image[:] = 180
    truth = np.zeros(mask.shape, np.uint8)
    cv2.line(truth, (75,80), (240,80), 1, 3)
    cv2.line(image, (75,80), (240,80), (161,161,161), 3)
    cv2.line(image, (130,80), (190,80), (35,35,35), 3)
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    prediction = result["overlay_mask"] > 0
    assert np.count_nonzero(prediction & (truth > 0)) / truth.sum() >= .85
    assert not (prediction & ~(truth > 0)).any()
    # Contrast changes can leave real gaps in the retained mask; do not bridge
    # those gaps or present connected regions as a count of biological cracks.
    assert result["crack_review"]["component_count"] == cv2.connectedComponents(prediction.astype(np.uint8), 8)[0] - 1
    assert result["crack_review"]["threshold_exceeded"] is True


@pytest.mark.parametrize("ownership", ["no_owner", "ambiguous", "empty"])
def test_unassigned_pixels_cannot_produce_a_negative_amount_assessment(ownership):
    image, mask, _ = broad_split()
    metadata = {} if ownership == "no_owner" else {"parent_track_id": 7}
    ambiguous = None
    if ownership == "ambiguous":
        ambiguous = mask.copy()
        mask = np.zeros_like(mask)
    elif ownership == "empty":
        mask = np.zeros_like(mask)
    result = analyze_owned_surface(image, mask, metadata=metadata, ambiguous_mask=ambiguous)

    assert not result["overlay_mask"].any()
    assert result["locations"] == []
    review = result["crack_review"]
    assert review["status"] == "unavailable"
    assert review["area_percent"] is None
    assert review["threshold_exceeded"] is None
    assert review["used_for_grading"] is False


def test_known_owned_clean_surface_has_zero_amount_without_claiming_validated_absence():
    image, mask, _ = broad_split()
    image[:] = 180
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 7})
    review = result["crack_review"]
    assert review["area_percent"] == 0
    assert review["component_count"] == 0
    assert review["threshold_exceeded"] is False
    assert review["used_for_grading"] is False
    assert result["mask_validated_for_cracks"] is False


def test_exact_one_percent_of_owned_pixels_meets_inclusive_area_limit():
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[40:50, 40:50] = True
    review = assess_crack_amount(owned, cracks)

    assert review["thresholds"] == {"area_percent": 1., "span_percent": 20.}
    assert review["area_percent"] == 1.
    assert review["component_count"] == 1
    assert review["area_threshold_exceeded"] is True
    assert review["span_threshold_exceeded"] is False
    assert review["threshold_exceeded"] is True
    assert review["threshold_basis"] == "engineering_review_only"
    assert review["used_for_grading"] is False
    assert review["formula"]
    json.dumps(review, allow_nan=False)


def test_long_thin_split_meets_span_limit_despite_small_area():
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[50, 10:90] = True
    review = assess_crack_amount(owned, cracks)

    assert review["area_percent"] == .8
    assert review["area_threshold_exceeded"] is False
    assert review["span_threshold_exceeded"] is True
    assert review["threshold_exceeded"] is True
    assert review["longest_span_percent"] == pytest.approx(
        100 * review["longest_span_px"] / review["fish_axis_length_px"])


def test_span_comparison_is_inclusive_and_custom_thresholds_are_reported():
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[50, 10:90] = True
    measured = assess_crack_amount(owned, cracks)
    thresholds = CrackReviewThresholds(area_percent=5., span_percent=measured["longest_span_percent"])
    review = assess_crack_amount(owned, cracks, thresholds=thresholds)

    assert review["thresholds"] == {"area_percent": 5., "span_percent": measured["longest_span_percent"]}
    assert review["area_threshold_exceeded"] is False
    assert review["span_threshold_exceeded"] is True
    assert review["threshold_exceeded"] is True


def test_multiple_separate_short_splits_use_longest_component_instead_of_combined_gap():
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[50, 10:15] = True
    cracks[50, 85:90] = True
    review = assess_crack_amount(owned, cracks)

    assert review["component_count"] == 2
    assert review["area_percent"] == .1
    assert review["longest_span_px"] <= 5
    assert review["threshold_exceeded"] is False


def test_empty_owned_mask_abstains_instead_of_dividing_by_zero():
    owned = np.zeros((20, 20), bool)
    review = assess_crack_amount(owned, owned)
    assert review["status"] == "unavailable"
    assert review["area_percent"] is None
    assert review["threshold_exceeded"] is None
    json.dumps(review, allow_nan=False)


def test_limited_surface_measurement_cannot_return_below_threshold_as_complete():
    owned = np.ones((100, 100), bool)
    review = assess_crack_amount(owned, np.zeros_like(owned), limited=True)
    assert review["status"] != "below_threshold"
    assert review["reason"]
    assert review["used_for_grading"] is False


def test_limited_evidence_keeps_a_positive_review_trigger_but_withholds_negative_claims():
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[40:50, 40:50] = True
    review = assess_crack_amount(owned, cracks, limited=True)
    assert review["status"] == "limited_evidence"
    assert review["threshold_exceeded"] is review["area_threshold_exceeded"] is True
    assert review["span_threshold_exceeded"] is None


@pytest.mark.parametrize("invalid", [0., -1., 100.1, float("nan"), float("inf"), True])
def test_invalid_review_percentages_fail_explicitly(invalid):
    with pytest.raises(ValueError):
        CrackReviewThresholds(area_percent=invalid)
    with pytest.raises(ValueError):
        CrackReviewThresholds(span_percent=invalid)


@pytest.mark.parametrize("fault", ["mismatched", "outside_owned", "not_2d"])
def test_review_rejects_masks_that_cannot_describe_owned_fish_pixels(fault):
    owned = np.ones((10, 10), bool)
    cracks = np.zeros_like(owned)
    if fault == "mismatched":
        cracks = np.zeros((10, 9), bool)
    elif fault == "outside_owned":
        owned[0, 0] = False
        cracks[0, 0] = True
    else:
        owned = owned.ravel()
        cracks = cracks.ravel()
    with pytest.raises(ValueError):
        assess_crack_amount(owned, cracks)


def test_configured_thresholds_change_review_decision_without_changing_measurements(tmp_path):
    config = tmp_path / "crack_review.json"
    config.write_text(json.dumps({"area_percent": 5., "span_percent": 95.}), encoding="utf-8")
    owned = np.ones((100, 100), bool)
    cracks = np.zeros_like(owned)
    cracks[40:50, 40:50] = True
    default = assess_crack_amount(owned, cracks)
    configured = assess_crack_amount(owned, cracks, thresholds=load_crack_review_thresholds(config))
    assert default["threshold_exceeded"] is True
    assert configured["threshold_exceeded"] is False
    for key in ("area_percent", "component_count", "longest_span_px", "fish_axis_length_px", "longest_span_percent"):
        assert default[key] == configured[key]
    assert configured["thresholds"] == {"area_percent": 5., "span_percent": 95.}
