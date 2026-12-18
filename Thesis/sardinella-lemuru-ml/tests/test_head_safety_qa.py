"""Negative controls for native-mask identity and live Head rejection."""
import numpy as np
import pytest

from src.inference.association import ParentAnchor, PartAssociation
from src.inference.head_integrity import assess_head_integrity
from src.inference.mask_ownership import validate_candidate_masks
from src.inference.yolo_quality_model import YoloQualityModel
from test_head_integrity import specimen
from test_system_optimization import head_observation


def unclipped(corruption, *, left_margin=None, dark_end=None):
    mask, parts = specimen()
    parent = ParentAnchor(1, (50., 95., 265., 185.))
    if left_margin is not None:
        from src.inference.part_types import PartDetection
        offset = 70 - left_margin
        mask = np.ascontiguousarray(mask[:, offset:])
        parent = ParentAnchor(1, (1., 95., 265. - offset, 185.))
        parts = [PartDetection.from_source_class(p.source_class_id, p.confidence,
                 tuple(v - offset if i % 2 == 0 else v for i, v in enumerate(p.bbox))) for p in parts]
    candidate = dict(mask=mask.astype(bool), parent_id=1,
        provenance=dict(backend="mobilesam_experimental", source="mobilesam_box_prompt_candidate",
                        frame_key="current", parent_id=1, coordinate_space="original_frame",
                        mask_shape=list(mask.shape), original_bbox_global=list(parent.bbox),
                        prompt_bbox_global=list(parent.bbox)))
    assignments = [PartAssociation(p, "ASSIGNED", 1, .95, 1., ()) for p in parts]
    records = validate_candidate_masks({1: candidate}, [parent], parts, associations=assignments,
                                        frame_shape=mask.shape, expected_frame_key="current")
    meta = dict(backend="mobilesam_experimental", native_frame_shape=list(mask.shape), ownership=records[1])
    native = dict(candidates={1: candidate}, parents=[parent], ownership=records, parent_id=1,
                  frame_shape=mask.shape, frame_key="current")
    if left_margin is not None:
        native["frame"] = np.full((*mask.shape, 3), 128, np.uint8)
        if dark_end == "head":
            native["frame"][:, :left_margin] = 5
        elif dark_end == "tail":
            native["frame"][:, -25:] = 5
    if corruption == "stale":
        native["frame_key"] = "another"
    if corruption == "pixels":
        mask = np.roll(mask, 2, axis=1)
    if corruption == "parent":
        meta["expected_parent_id"] = 2
    if corruption == "missing":
        native["candidates"] = {}
    return assess_head_integrity(mask, parts, mask_metadata=meta, native_instance_context=native)


def test_current_unclipped_native_proof_still_rejects():
    assert unclipped(None)["state"] == "CONFIRMED_ABSENT"


@pytest.mark.parametrize("dark_end", [None, "tail"])
def test_visible_anterior_margin_survives_dark_posterior(dark_end):
    report = unclipped(None, left_margin=16, dark_end=dark_end)
    assert report["endpoint_review"]["anterior_margin_underexposed"] is False
    assert report["state"] == "CONFIRMED_ABSENT"


def test_dark_anterior_margin_blocks_rejection_and_preserves_independent_quality():
    from src.inference.head_integrity import apply_head_integrity
    h = unclipped(None, left_margin=16, dark_end="head")
    assert h["state"] == "OCCLUDED_OR_OUT_OF_FRAME"
    assert h["decision_reason"] == "anterior_margin_underexposed"
    assert not h["clipping_checks"]["headless_rejection_approved"]
    assert h["endpoint_review"]["anterior_margins"][0]["edge"] == "left"
    analysis = {"final_grade": "Class A", "final_support": .9}
    assert apply_head_integrity(analysis, "Class A", h) == "Ungraded"
    assert analysis["verdict_reason_code"] == "UG_HEAD_NOT_VISIBLE"
    assert analysis["final_support"] is None
    prior = {"final_grade": "Rejected", "override": {"source": "Model 2 trained Rejected_* part label"}}
    assert apply_head_integrity(prior, "Rejected", h) == "Rejected"
    assert prior["head_integrity"]["grade_effect"] == "preserved_model2_rejection"


@pytest.mark.parametrize("state", ["PRESENT", "UNCERTAIN", "OCCLUDED_OR_OUT_OF_FRAME", "CONFIRMED_ABSENT"])
def test_supporting_panel_follows_resolved_head_state(state):
    from src.inference.head_state import publish_head_state
    a = dict(head_integrity=dict(state=state, summary="review"), verdict_reason_text="review",
             anatomical_verification=dict(parts={"Head": dict(state=state, source="reviewed_anatomy")}),
             supporting_feature_fusion=dict(anatomical_presence={"Head": dict(quality_classified=False)}))
    publish_head_state(a)
    row = a["supporting_feature_fusion"]["anatomical_presence"]["Head"]
    assert row["physically_present"] == (state == "PRESENT")
    assert row["physically_absent"] == (state == "CONFIRMED_ABSENT")
    assert row["quality_classified"] is False


@pytest.mark.parametrize("state", ["MISSING", "CONFIRMED_ABSENT"])
def test_legacy_and_current_absence_have_the_same_display_state(state):
    from src.inference.head_state import presence_summary
    assert presence_summary(state, False) == dict(quality_classified=False, physically_present=False,
                                                  physically_absent=True, state="physically_absent")


@pytest.mark.parametrize("case", ["stale", "pixels", "parent", "missing"])
def test_bad_native_identity_withholds_unclipped_rejection(case):
    h = unclipped(case)
    assert h["state"] == "UNCERTAIN"
    assert h["grade_effect"] == "none" and h["failed_rejection_gates"]
    assert not h["clipping_checks"]["headless_rejection_approved"]
    assert not h["endpoint_review"].get("outline")


def test_mutation_after_crop_extraction_does_not_bypass_native_verification():
    from types import SimpleNamespace
    from test_head_integrity import ownership
    mask, parts = specimen()
    model = YoloQualityModel(None, device="cpu")
    analysis = {"fish_id": 1, "final_grade": "Ungraded"}
    context = SimpleNamespace(_experimental=SimpleNamespace(is_current=lambda: False))
    grade = model._apply_head_integrity(
        analysis, "Ungraded", parts, mask, ownership(), inference_metadata={}, bounds=None,
        model2_available=True, model2_failed=False, overlapping=False, clipped=False,
        association_reliable=True, mask_context=context)
    assert grade == "Ungraded"
    assert analysis["head_integrity"]["decision_reason"] == "unreliable_source_context"
    assert not analysis["head_integrity"]["clipping_checks"]["headless_rejection_approved"]


def observe(model, frame, digest):
    grade, a = head_observation()
    result = model._gate_live_anatomical_rejection(1, frame, digest, grade, a)
    assert (result == "Rejected") == a["anatomical_rejection_temporal"]["ready"]
    return result


@pytest.mark.parametrize("other, digest", [
    (8, "b"*64), (9, "b"*64), (10, "A"*64), (10, ""), (10, "wrong"),
    (10, "z"*64), (10, None), (True, "b"*64), (None, "b"*64),
])
def test_invalid_or_replayed_frame_cannot_confirm(other, digest):
    model = YoloQualityModel(None, device="cpu")
    assert observe(model, 9, "a"*64) is None
    assert observe(model, other, digest) is None
    assert observe(model, 11, "b"*64) == "Rejected"


@pytest.mark.parametrize("frame,digest", [(None,None), (1,"d"*64), (3,"b"*64), (4,"")])
def test_old_confirmation_cannot_authorize_unverified_current_frame(frame,digest):
    model = YoloQualityModel(None, device="cpu")
    assert observe(model, 1, "a"*64) is None
    assert observe(model, 2, "b"*64) == "Rejected"
    assert observe(model, frame, digest) is None


def test_duplicate_frame_does_not_reopen_earlier_frame_numbers():
    model = YoloQualityModel(None, device="cpu")
    assert observe(model, 5, "a"*64) is None
    assert observe(model, 7, "a"*64) is None
    assert observe(model, 6, "b"*64) is None
    assert observe(model, 8, "c"*64) == "Rejected"


@pytest.mark.parametrize("box,expected", [
    ((0., 0., 120., 60.), (0., 0., 60., 120.)),
    ((5., 12., 115., 50.), (10., 5., 48., 115.)),
])
def test_native_retry_boxes_use_pixel_edges_after_quarter_turn(box, expected):
    from src.inference.endpoint_crop import native_part, normalize_crop
    from src.inference.part_types import PartDetection
    frame = np.ones((120,60,3), np.uint8)
    _, _, inverse, angle = normalize_crop(frame, frame[:,:,0], (0,0))
    assert angle == pytest.approx(90.)
    recovered = native_part(PartDetection.from_source_class(1, .9, box), inverse, [0,0,60,120])
    assert recovered is not None
    np.testing.assert_allclose(recovered.bbox, expected, atol=1e-8)
    outside = PartDetection.from_source_class(1, .9, (0.,0.,120.,60.01))
    assert native_part(outside, inverse, [0,0,60,120]) is None
