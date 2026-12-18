"""Production Head rules with synthetic geometry and explicit native provenance."""
import numpy as np
import pytest

from src.inference.association import ParentAnchor, PartAssociation
from src.inference.endpoint_crop import native_part, normalize_crop, shadow_review
from src.inference.head_integrity import assess_head_integrity, apply_head_integrity
from src.inference.head_state import protect_presence, publish_head_state
from src.inference.mask_ownership import validate_candidate_masks
from src.inference.part_types import PartDetection
from test_head_integrity import specimen


def clipped_scene(*, no_tail=False, stale=False, occluded=False, head_side=False):
    mask, parts = specimen()
    if head_side:
        mask = mask[:, 70:]
        parts = [PartDetection.from_source_class(p.source_class_id, p.confidence,
                  (max(0., p.bbox[0]-70), p.bbox[1], p.bbox[2]-70, p.bbox[3])) for p in parts]
    else:
        mask = mask[:, :247]
        parts[-1] = PartDetection.from_source_class(2, .92, (190., 120., 247., 160.))
    if no_tail:
        parts = parts[:1]
    shape = mask.shape
    parent = ParentAnchor(1, (0., 95., float(shape[1]), 185.))
    candidate = dict(mask=mask.astype(bool), parent_id=1,
                     provenance=dict(backend="mobilesam_experimental", source="mobilesam_box_prompt_candidate",
                        frame_key="fresh", parent_id=1, coordinate_space="original_frame", mask_shape=list(shape),
                        original_bbox_global=list(parent.bbox), prompt_bbox_global=list(parent.bbox)))
    assignments = [PartAssociation(p, "ASSIGNED", 1, .95, 1., ()) for p in parts]
    ownership = validate_candidate_masks({1: candidate}, [parent], parts, associations=assignments,
                                         frame_shape=shape, expected_frame_key="fresh")
    return assess_head_integrity(mask, parts, clipped=True,
        mask_metadata=dict(backend="mobilesam_experimental", native_frame_shape=list(shape),
                           ownership=ownership[1], head_occluded=occluded),
        native_instance_context=dict(candidates={1:candidate}, parents=[parent], parent_id=1, ownership=ownership,
                                     frame_shape=shape, frame_key="stale" if stale else "fresh"))


def test_visible_cut_can_reject_with_only_a_clipped_tail():
    h = clipped_scene()
    assert h["state"] == "CONFIRMED_ABSENT", (h["failed_rejection_gates"], h["head_endpoint_ownership"], h["endpoint_review"])
    assert h["endpoint_review"]["verified_posterior_contact_only"]
    assert not h["mask_eligibility"]["engineering_checks_passed"]
    assert h["failed_rejection_gates"] == []
    a = dict(final_grade="Class A", final_support=.96, anatomical_verification=dict(
        parts={"Head": dict(state="UNCERTAIN", source="model2")}), part_results={"Head": {}})
    assert apply_head_integrity(a, "Class A", h) == "Rejected"
    publish_head_state(a)
    assert a["verdict_reason_code"] == "RJ_CONFIRMED_HEAD_ABSENCE"
    assert a["anatomical_verification"]["parts"]["Head"]["state"] == "CONFIRMED_ABSENT"
    assert a["part_results"]["Head"]["physical_missing"] and a["final_support"] is None


@pytest.mark.parametrize("flag", ["stale", "occluded", "no_tail", "head_side"])
def test_frame_exception_requires_independent_polarity_and_visibility(flag):
    h = clipped_scene(**{flag: True})
    assert not h["endpoint_review"]["verified_posterior_contact_only"]
    assert h["grade_effect"] == "none"
    assert h["state"] in {"OCCLUDED_OR_OUT_OF_FRAME", "UNCERTAIN"}


@pytest.mark.parametrize("source", ["reviewed_anatomy", "temporal_model2", "model2"])
def test_independent_presence_vetoes_geometry(source):
    h = clipped_scene()
    a = dict(anatomical_verification=dict(parts={"Head": dict(state="PRESENT", source=source, reason="verified")}))
    protect_presence(a, h)
    assert h["state"] == "PRESENT" and h["grade_effect"] == "none"
    assert not h["measurements"]["used_for_grading"]


def test_rotated_mask_keeps_native_pixels_and_coordinate_roundtrip():
    frame = np.arange(120*60*3, dtype=np.uint8).reshape(120, 60, 3)
    orig = frame.copy()
    mask = np.zeros(frame.shape[:2], bool)
    mask[10:110, 20:40] = True
    view, owned, inverse, angle = normalize_crop(frame, mask, (50, 10))
    assert abs(angle) == 90 and view.shape[:2] == (60,120)
    np.testing.assert_array_equal(frame, orig)
    np.testing.assert_array_equal(np.sort(view[owned], axis=0), np.sort(frame[mask], axis=0))
    part = PartDetection.from_source_class(10, .92, (10,20,25,38), [(10,20),(25,20),(25,38)])
    recovered = native_part(part, inverse, [50,10,110,130])
    assert recovered.grade == "Rejected" and recovered.region == "Head"
    np.testing.assert_allclose(recovered.mask[0], inverse @ [10,20,1])

    class Fake:
        def predict(self, pixels):
            return np.ones(pixels.shape[:2], np.uint8)

    result = shadow_review(view, owned, inverse, Fake())
    assert len(result["ends"]) == 2 and all(end["head_pixels"] for end in result["ends"])
    assert not result["used_for_grading"]



def test_pending_frame_is_not_a_published_anatomical_rejection():
    head = clipped_scene()
    a = dict(anatomical_verification=dict(parts={"Head": dict(state="UNCERTAIN", source="model2",
             presence_detail="temporarily_undetected")}), part_results={"Head": {}}, final_grade="Ungraded")
    apply_head_integrity(a, None, head)
    a.update(verdict_reason_code="UG_ANATOMICAL_REJECTION_PENDING", verdict_reason_text="Awaiting second frame.",
             final_grade="Ungraded")
    publish_head_state(a)
    assert a["head_integrity"]["state"] == a["anatomical_verification"]["head_state"] == "UNCERTAIN"
    assert a["head_integrity"]["grade_effect"] == "none"
    assert not a["head_integrity"]["clipping_checks"]["headless_rejection_approved"]
    assert a["part_results"]["Head"]["physical_missing"] is None
    assert a["explanation"][-1] == "Awaiting second frame."


def test_rejected_quality_head_is_present():
    mask, parts = specimen(head=True)
    parts[-1] = PartDetection.from_source_class(10, .98, parts[-1].bbox)
    from test_head_integrity import ownership
    result = assess_head_integrity(mask, parts, mask_metadata=ownership())
    assert result["state"] == "PRESENT"
    assert result["grade_effect"] == "none" and parts[-1].grade == "Rejected"


def test_direct_whole_fish_rejection_does_not_claim_a_missing_head():
    from src.api.domain import model1_rejection_analysis, confirmed_head_absence
    result = model1_rejection_analysis({"minimum_confidence": .99}, reason="Model 1")
    assert result["verdict_reason_code"] == "MODEL1_DIRECT_REJECTION"
    assert result["head_integrity"]["state"] == "UNCERTAIN"
    assert not result["anatomical_verification"]["automatic_rejection"]
    assert not confirmed_head_absence(result)
