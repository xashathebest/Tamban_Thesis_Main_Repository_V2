"""Synthetic contracts for paired quality decisions and independent endpoint vetoes."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from src.inference import anatomy_segmenter as anatomy
from src.inference.head_state import challenge_head
from src.inference.supporting_feature_fusion import (
    PROFILES, SupportingFusionConfig, combine_components, profile_settings,
)
from test_supporting_feature_fusion import SOURCE, apply, calibration, scene

CHECKPOINT = "b"*64


def setup_policy(name="60_40", outcomes=None, *, protocol=None):
    references = {}
    for feature, grade in (outcomes or {}).items():
        record = calibration(feature, grade)
        record["paired_model2_validation"] = {
            "feature": feature, "measurement_method": record["measurement_method"],
            "provenance": {"protocol_id": profile_settings(protocol or name)["policy_id"],
                           "model2_checkpoint_sha256": CHECKPOINT, "validation_reference": "val",
                           "held_out_reference": "sealed"},
            "results": {"validation": {"variants": {"model2_plus_"+feature: {
                "passed": True, "independent_source_groups": 8,
                "source_group_bootstrap_improvement_90_interval": [.1, .2]}}}}}
        references[feature] = record
    return SupportingFusionConfig(enabled=True, mode="assisted", calibrations=references,
                                  **profile_settings(name))


def run(cfg, **kwargs):
    return apply(*scene(**kwargs), cfg=cfg, source={**SOURCE, "model2_checkpoint_sha256": CHECKPOINT})


@pytest.mark.parametrize("profile", PROFILES)
def test_weight_totals_and_feature_exclusion(profile):
    cfg = setup_policy(profile)
    scores = {"Class B": 1., "Class C": 0.}
    inputs = {name: dict(eligible=name != "size", class_evidence=scores, measurement_reliability=rate)
              for name, rate in dict(model2=1., color=.6, texture=1., size=1., crack=float("nan")).items()}
    totals, effective = combine_components(inputs, cfg.weights)
    assert totals["Class B"] == pytest.approx(1.)
    assert effective["size"] == effective["crack"] == 0.
    assert effective["color"]/effective["model2"] == pytest.approx(.6*cfg.weights["color"]/cfg.weights["model2"])
    assert sum(effective.values()) == pytest.approx(1.)


def test_matching_calibration_can_change_supported_grade_before_test_is_opened():
    result = run(setup_policy(outcomes={"color": "Class C", "texture": "Class C"}))
    report = result.analysis["supporting_feature_fusion"]
    assert report["original_grade"] == "Class A"
    assert result.quality == "Class C" and report["changed_classification"]
    assert report["applied_weight_total"] == pytest.approx(1.)
    for grade, score in result.analysis["weighted_scores"].items():
        assert sum(c["actual_weighted_contribution"][grade] for c in report["components"].values()) == pytest.approx(score)


def test_conflict_or_wrong_calibration_protocol_cannot_change_grade():
    for cfg in [setup_policy(outcomes={"color":"Class C", "texture":"Class B"}),
                setup_policy(outcomes={"color":"Class C", "texture":"Class C"}, protocol="50_50"),
                setup_policy("100_0", {"color":"Class C", "texture":"Class C"})]:
        result = run(cfg)
        report = result.analysis["supporting_feature_fusion"]
        assert result.quality == "Class A" and not report["changed_classification"]
        assert report["components"]["model2"]["applied_weight"] == 1.


def candidate(monkeypatch, semantic, *, clipped=False, overlap=False, confidence=.2789, box_only=False):
    context = SimpleNamespace(frame=np.zeros((50,160,3)), candidates={1:{"mask":np.ones((50,160), bool)}})
    monkeypatch.setattr(anatomy, "scene_labels", lambda _: np.full((50,160), semantic, np.uint8))
    head = SimpleNamespace(confidence=confidence, bbox=(2,5,28,45),
                           mask=None if box_only else ((2,5),(28,22),(28,28),(2,45),(14,25)))
    analysis = {"anatomical_verification":{"parts":{"Head":{"state":"PRESENT","source":"model2"}}},
                "part_results":{"Head":{"present":True}}}
    report = {"endpoint_review":{"parent_id":1, "native_mask_matches":True, "head_contact":False,
                    "ends":[{"xy":[2,25], "axis":"minimum_projection", "frame_contact":False},
                            {"xy":[159,25],"axis":"maximum_projection", "frame_contact":clipped}]},
              "measurements":{"head_to_body_size_ratio":.25}, "mathematical_geometry":{}, "clipping_checks":{},
              "failed_rejection_gates":[{"reason":"overlapping_fish"}] if overlap else [],
              "rejection_gates":[], "evidence":["owned_head_on_silhouette"], "state":"PRESENT"}
    challenge_head(analysis, report, context, [head], (0,0,160,50), .5)
    return report, analysis


@pytest.mark.parametrize("clipped,overlap", [(False,False),(True,False),(False,True)])
def test_false_head_on_tail_never_proves_absence(monkeypatch, clipped, overlap):
    r, a = candidate(monkeypatch, 3, clipped=clipped, overlap=overlap)
    assert r["candidate_review"]["decision"] == "tail_conflict"
    assert r["grade_effect"] == "withhold"
    assert r["state"] == ("OCCLUDED_OR_OUT_OF_FRAME" if clipped or overlap else "UNCERTAIN")
    assert a["part_results"]["Head"]["excluded_from_final_grade"]
    assert not a["anatomical_verification"]["automatic_rejection"]


def test_semantic_head_can_corroborate_weak_detection_despite_tail_clipping(monkeypatch):
    r, _ = candidate(monkeypatch, 1, clipped=True)
    assert r["candidate_review"]["decision"] == "corroborated" and r["state"] == "PRESENT"


def test_unverified_weak_candidate_is_withheld(monkeypatch):
    r, _ = candidate(monkeypatch, 0)
    assert r["state"] == "UNCERTAIN" and r["grade_effect"] == "withhold"


def test_body_refinement_never_expands_ownership_or_overwrites_review(monkeypatch):
    context = SimpleNamespace(frame=np.zeros((80,80,3)))
    owned = np.ones((60,60),bool)
    owned[20:30] = False
    meta = dict(body_window_complete=True, feature_pixels_reliable=True)
    part = SimpleNamespace(region="Body",mask=((5,5),(40,5),(40,40),(5,40)))
    bounds = SimpleNamespace(x1=10,y1=10)
    monkeypatch.setattr(anatomy,"scene_labels",lambda _: np.full((80,80),2,np.uint8))
    mask, info = anatomy.verified_body_pixels(context, owned, meta, [part], bounds)
    assert info["body_region_corroborated"] and mask.sum() < owned.sum() and not (mask & ~owned).any()
    meta["source"] = "reviewed_native_body_mask"
    assert anatomy.verified_body_pixels(context, owned, meta, [part], bounds)[0] is owned


def test_temporally_confirmed_physical_rejection_supersedes_a_locked_quality_grade():
    from src.api.domain import QualitySummary, TrackState
    from src.inference.yolo_quality_model import YoloQualityModel
    from test_system_optimization import head_observation
    model = YoloQualityModel(None, device="cpu")
    track = TrackState(1, (0.,0.,50.,50.), "Fish", .9, 0., 1., None, (25.,25.))
    track.quality = "Class A"
    assert track.grade_locked
    for index, key in enumerate(("a", "b"), 1):
        grade, analysis = head_observation()
        grade = model._gate_live_anatomical_rejection(1, index, key*64, grade, analysis)
        track.set_grade(QualitySummary(1, grade, None, analysis=analysis))
        assert track.quality == ("Class A" if index == 1 else "Rejected")
    assert track.quality_analysis["verdict_reason_code"] == "RJ_CONFIRMED_HEAD_ABSENCE"


def test_disputed_rejected_head_is_not_a_quality_override(monkeypatch):
    from src.inference.head_integrity import apply_head_integrity
    report, analysis = candidate(monkeypatch, 3, clipped=True)
    analysis.update(final_grade="Rejected", override={"source":"Model 2 trained Rejected_* part label"})
    assert apply_head_integrity(analysis, "Rejected", report) == "Ungraded"
    assert analysis["verdict_reason_code"] == "UG_HEAD_NOT_VISIBLE"
    assert analysis["head_integrity"]["quality_grading_before_integrity"]["grade"] == "Rejected"


@pytest.mark.parametrize("name", ["100_0", "60_40", "50_50"])
def test_provisional_historical_color_override_cannot_reject_in_new_profiles(name):
    from src.inference.anatomical_resolution import apply_physical_rejection
    from src.inference.grading_policy import GradingPolicy
    from test_assisted_feature_grading import evidence
    original, damage, meta, source = evidence(scores=(.31,.15,.10,.48), body="Rejected", head="Rejected")
    whole = original.analysis["whole_fish_feature_measurements"]
    whole["mask_metadata"]["clipped"] = False
    whole["calibration_features"]["color"]["raw_measurements"]["brown_ratio_proxy"] = .65
    result = apply(original, damage, meta, cfg=setup_policy(name), source=source)
    outcome = apply_physical_rejection(result, GradingPolicy(), source=source)
    assert outcome.quality is None
    assert not outcome.analysis["physical_rejection_assessment"]["corroborated_provisional_color_rejection"]


def test_strong_detector_cannot_overrule_contradictory_body_appearance(monkeypatch):
    report, _ = candidate(monkeypatch, 2, confidence=.96)
    assert report["state"] == "UNCERTAIN" and report["grade_effect"] == "withhold"


@pytest.mark.parametrize("overlap", [False, True])
def test_only_visible_independently_confirmed_opposite_cut_rejects_a_disputed_head(monkeypatch, overlap):
    from src.inference.fish_geometry import FishGeometryConfig
    from src.inference.part_types import PartDetection
    from src.inference.yolo_quality_model import YoloQualityModel
    from test_head_integrity import specimen, ownership
    mask, parts = specimen()
    false_head = PartDetection.from_source_class(1,.29,(191,121,249,159))
    model = SimpleNamespace(_fish_geometry_config=FishGeometryConfig(),
        _grading_engine=SimpleNamespace(config=SimpleNamespace(minimum_part_confidence=.25, final_verdict_threshold=.5)))
    analysis = {"fish_id":1, "final_grade":"Class B", "part_results":{"Head":{}},
        "anatomical_verification":{"parts":{"Head":{"state":"PRESENT","source":"model2",
                                                   "reason":"assigned Head candidate"}}}}
    # Isolate the ordinary physical gates from the semantic classifier fixture.
    from src.inference.head_integrity import assess_head_integrity
    opposite = assess_head_integrity(mask, parts, mask_metadata=ownership())["measurements"]["cut_end_axis"]
    assert opposite is not None
    monkeypatch.setattr(anatomy, "review_head", lambda *args: dict(decision="tail_conflict", shape_prediction="Tail",
        opposite_contact=False, opposite_axis=opposite, reason="tail_appearance_at_proposed_head"))
    metadata = ownership()
    if overlap:
        # A box overlap alone can be harmless. Simulate contested native pixels.
        metadata["ownership"].update(conflicting_parent_ids=[2], mask_geometry_checks_passed=False,
                                     reasons=["overlapping_mask_ownership_conflict"])
    grade = YoloQualityModel._apply_head_integrity(model, analysis, "Class B", [*parts,false_head], mask,
        metadata, inference_metadata={}, bounds=[0,0,280,280], model2_available=True, model2_failed=False,
        overlapping=overlap, clipped=False, association_reliable=True, mask_context=None)
    assert grade == ("Ungraded" if overlap else "Rejected")
    if not overlap:
        assert analysis["verdict_reason_code"] == "RJ_CONFIRMED_HEAD_ABSENCE"
        assert not analysis["head_integrity"]["failed_rejection_gates"]


def test_active_verifier_failure_does_not_endorse_detector(monkeypatch):
    def unavailable(*args):
        raise OSError("checkpoint unavailable")
    monkeypatch.setattr(anatomy, "_labels_at", unavailable)
    report, _ = candidate(monkeypatch, 1, confidence=.94)
    assert report["candidate_review"]["error"] == "OSError"
    assert report["state"] == "UNCERTAIN"
    assert report["grade_effect"] == "withhold"


@pytest.mark.parametrize("semantic,confidence,state", [
    (0, .94, "PRESENT"), (2, .94, "PRESENT"), (3, .94, "UNCERTAIN"),
    (0, .28, "UNCERTAIN"), (3, .28, "UNCERTAIN"), (1, .28, "PRESENT"),
])
def test_box_only_endpoint_review(monkeypatch, semantic, confidence, state):
    report, _ = candidate(monkeypatch, semantic, confidence=confidence, box_only=True)
    assert report["state"] == state
    assert report["candidate_review"]["shape_prediction"] is None
    if state == "UNCERTAIN":
        assert report["grade_effect"] == "withhold"


@pytest.mark.parametrize("name", ["60_40", "50_50"])
@pytest.mark.parametrize("mode", ["assisted", "validated", "experimental"])
def test_conflicting_calibrations_never_flip_an_accepted_grade(name, mode):
    cfg = setup_policy(name, {"size":"Class C","color":"Class C","texture":"Class C","crack":"Class B"})
    result = run(replace(cfg, mode=mode), a=.51)
    report = result.analysis["supporting_feature_fusion"]
    assert result.quality == "Class A" and not report["changed_classification"]
    assert report["components"]["model2"]["applied_weight"] == 1.
