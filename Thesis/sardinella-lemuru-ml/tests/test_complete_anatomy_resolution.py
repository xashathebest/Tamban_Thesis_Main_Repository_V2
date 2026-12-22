"""Software controls for arbitration, not biological reference observations."""
from dataclasses import replace
import os

import pytest

from src.api.export import inspection_row
from src.inference.grading_policy import FishGradingInput, GradingPolicy, grade_fish
from src.inference.inspection_evidence import sync_inspection_evidence
from src.inference.feature_fusion import integrate_structural_support
from src.inference.supporting_feature_fusion import SupportingFusionConfig, profile_settings, apply_supporting_fusion
from test_assisted_feature_grading import evidence
from test_crack_hypothesis import line
from test_structural_feature_fusion import calibrated, evidence as reviewed, SOURCE
from test_fusion_profiles import setup_policy, CHECKPOINT
from test_supporting_feature_fusion import scene, apply, SOURCE as CAMERA

POLICY = GradingPolicy(head_weight=.25, tail_weight=.25, grading_mode="tail_optional_v1")


def conflict(body=.9995, head=.9999, tail=.801, span=12., mutate=None):
    obs, damage, metadata, source = evidence(body="Class A", head="Class B",
        scores=(body*.5, head*.25, 0., tail*.25))
    a = obs.analysis
    a.update(final_grade="Ungraded", provisional_grade="Class A", provisional_score=body*.5,
             observed_regions=["Head", "Body", "Tail"], head_integrity={"state": "PRESENT"})
    for name, grade, confidence in (("Head", "Class B", head), ("Body", "Class A", body), ("Tail", "Rejected", tail)):
        a["part_results"][name] = dict(present=True, grade_evidence={grade: confidence}, presence_confidence=confidence)
    whole = a["whole_fish_feature_measurements"]
    whole["surface_evidence"] = {"status": "suspected", "locations": [line(estimated_length_px=span, skeleton_length_px=span)]}
    from src.inference.scoped_body_geometry import VISIBLE_TORSO_METHOD
    a["scoped_body_geometry"] = dict(source="central_exclusive_visible_fish_pixels",
        measurement_method=VISIBLE_TORSO_METHOD, measurement_scope="exclusive_visible_torso",
        measurement_reliable=True, measurement_reason="fixture", raw_measurements={"visible_torso_width_p85_px":120.})
    if mutate:
        mutate(a)
    cfg = SupportingFusionConfig(enabled=True, mode="assisted", **profile_settings("60_40"))
    result = apply_supporting_fusion(obs, damage, metadata, cfg, POLICY, source_context=source)
    return result, sync_inspection_evidence(result.analysis)["decision_audit"]


@pytest.mark.parametrize("values,grade", [((.9995,.9999,.801,12.),"Class A"), ((.9616,.9997,.998,48.),"Class B")])
def test_review_only_when_the_line_is_not_verified(values, grade):
    result, audit = conflict(*values)
    assert result.quality is None and audit["final_grade"] == "Ungraded"
    advice = audit["review_recommendation"]
    assert advice["grade"] == grade and not advice["automatic"]
    assert sum(advice["weights"].values()) == pytest.approx(1.)
    assert advice["support"] == audit["candidate_support"][grade]
    assert not audit["crack_verified"] and advice["regional_votes"]["Tail"] == "Rejected"
    assert not any(v["used"] for v in audit["features"].values())
    row = inspection_row({"id": 1, "quality": "Ungraded", "analysis": result.analysis})
    assert row["recommended_grade"] == grade


@pytest.mark.parametrize("mutate", [
    lambda a: a.update(reason_codes=[]),
    lambda a: a.update(reason_codes=["UG_LOW_MARGIN", "UG_TEMPORAL_EVIDENCE"]),
    lambda a: a["part_results"]["Head"].update(anatomical_identity_verified=False),
    lambda a: a["anatomical_verification"]["primary"]["Body"].update(association_valid=False),
    lambda a: a["anatomical_verification"]["primary"]["Head"].update(fish_id=88),
    lambda a: a["anatomical_verification"]["parts"]["Body"].update(state="UNCERTAIN"),
    lambda a: a["part_results"]["Head"].update(grade_evidence={"Rejected":.9}),
    lambda a: a["temporal_stability"].update(ready=False),
    lambda a: a["head_integrity"].update(grade_effect="withhold"),
])
def test_review_never_relaxes_other_gates(mutate):
    result, audit = conflict(mutate=mutate)
    assert result.quality is None and not audit["review_recommendation"]


def test_current_reviewed_crack_resolves_hold_without_tail():
    inputs = FishGradingInput(part_scores={r:{"Class A":.45, "Class B":.48} for r in ("Head","Body")},
                              presence_confidence={"Head":.96,"Body":.96})
    baseline = grade_fish(inputs, POLICY)
    assert baseline.final_grade is None
    cfg = calibrated(maximum_structural_contribution=.04,
                     severity_support={"moderate":{"target":"Class B","fraction":.04}})
    def score(original, record):
        return integrate_structural_support(original, record, cfg, POLICY,
            fish_id=7,frame_id="frame-1",source_context=SOURCE)
    verdict, report, _ = score(baseline, reviewed("moderate"))
    assert verdict.final_grade == "Class B" and verdict.final_support == pytest.approx(.52)
    assert report["resolved_score_hold"] and report["score_scale"] == "weighted_support"
    for bad in ({"parent_track_id":3}, {"frame_id":"other"}, {"ownership_ambiguous": True}, {"status":"suspected"}):
        assert score(baseline, reviewed("moderate", **bad))[0] == baseline
    assert score(replace(baseline,reason_codes=("UG_TEMPORAL_EVIDENCE",)),reviewed("moderate"))[0].final_grade is None


def test_calibrated_head_agreement_can_resolve_conflict_without_body_unanimity():
    obs, damage, metadata = scene(.49)
    obs = replace(obs, quality=None, quality_confidence=None)
    a = obs.analysis
    a.update(final_grade="Ungraded", reason_codes=["UG_LOW_MARGIN"],
             part_results={"Head":{"grade_evidence":{"Class B":.96}}, "Body":{"grade_evidence":{"Class A":.73}}})
    a["feature_fusion"]["primary_anatomical"]["scores"] = {"Class A":.49,"Class B":.48,"Class C":.01,"Rejected":.01}
    cfg = setup_policy(outcomes={"color":"Class B","texture":"Class B"})
    result = apply(obs, damage, metadata, cfg=cfg, source={**CAMERA, "model2_checkpoint_sha256":CHECKPOINT})
    assert result.quality == "Class B"
    report = result.analysis["supporting_feature_fusion"]
    assert report["validated_score_recovery"] and not report["experimental"]
    assert sum(c["applied_weight"] for c in report["components"].values()) == pytest.approx(1.)


@pytest.mark.skipif(not os.getenv("TAMBAN_RESOLUTION_ARCHIVE"), reason="external archive optional")
def test_recorded_regressions():
    from src.evaluation.replay_grade_resolution import replay_archive
    rows = replay_archive(os.environ["TAMBAN_RESOLUTION_ARCHIVE"])
    by_number = {r["fish"]: r for r in rows}
    for index, support, grade in ((1,.4997,"Class A"),(4,.4808,"Class B")):
        row = by_number[index]
        assert row["model_support"]["Class A"] == pytest.approx(support, abs=.00005)
        assert row["recommendation"]["grade"] == grade and row["after"] == "Ungraded"
    assert by_number[8]["after"] == "Class B" and by_number[8]["crack_size_met"]


def test_optional_tail_contributes_but_does_not_override_the_pair():
    inputs = FishGradingInput({"Body":{"Class A":.96},"Head":{"Class A":.93},"Tail":{"Rejected":.99}},
                             {"Body":.96,"Head":.93,"Tail":.99})
    result = grade_fish(inputs, replace(POLICY, rejected_override_threshold=.9))
    assert result.final_grade == "Class A" and not result.override
    assert result.weighted_scores["Rejected"] == pytest.approx(.2475)


@pytest.mark.parametrize("support,expected", [(.45,"Class C"), (.21,None)])
def test_reviewed_transfers_do_not_inflate_a_weak_baseline(support, expected):
    from src.inference.color_support import integrate_color_support
    from src.inference.geometric_support import integrate_geometric_support
    from test_feature_mask_integration import fixture_policy, reading
    from test_anatomical_width_features import calibrated as geometry_policy

    scores = {r:{"Class A":support,"Class C":support} for r in ("Head","Body")}
    original = grade_fish(FishGradingInput(scores, {"Body":.95,"Head":.93}), POLICY)
    assert original.final_grade is None
    color, _ = integrate_color_support(original, {"Body":reading()}, fixture_policy(), POLICY,
        source_context=reading()["mask_metadata"], adjustment_enabled=True)
    width = {"measurement_available":True, "reliable_for_scoring":True,
             "score_status":"Calibrated","class_c_supporting_points":10.}
    geometry, _, _ = integrate_geometric_support(original,width,geometry_policy(),POLICY,part_scores=scores)
    for verdict in (geometry,color):
        assert verdict.final_grade == expected
        assert sum(verdict.weighted_scores.values()) == pytest.approx(2*support)


def test_part_annotations_and_wrong_protocol_cannot_become_whole_fish_calibration():
    from src.evaluation.build_whole_fish_calibration import split_records, feature_rows
    from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256
    from src.inference.whole_fish_normalization import NORMALIZATION_ID, CALIBRATION_METHODS
    row = dict(label_scope="annotator_verified_whole_fish_grade", source_kind="annotated_dataset",
               measurement_implementation_sha256=NORMALIZED_IMPLEMENTATION_SHA256)
    assert not any(split_records([row])[0].values())
    measurement = dict(measurement_reliable=True, measurement_method="body_only", raw_measurements={"mean_saturation":.4})
    reviewed = dict(annotation_verified=True, reviewer="software control", annotation_reference="synthetic",
                    mask_metadata=dict(feature_pixels_reliable=True,native_pixels_modified=False),
                    normalization=dict(protocol=NORMALIZATION_ID), features=dict(color=measurement))
    assert not feature_rows([reviewed], "color")
    measurement["measurement_method"] = CALIBRATION_METHODS["color"]
    assert len(feature_rows([reviewed], "color")) == 1
    reviewed["mask_metadata"]["stale_source_frame"] = True
    assert not feature_rows([reviewed], "color")


def test_approved_whole_measurement_survives_body_preference_and_provisional_disagreement():
    from test_whole_fish_strategy import density_fixture
    from src.inference.body_feature_measurements import BODY_METHODS
    from src.inference.whole_fish_normalization import CALIBRATION_METHODS, NORMALIZATION_ID
    obs, damage, metadata, source = evidence(baseline=None, body="Class A", head="Class B",
                                              scores=(.48,.25,0.,.24), frame=1)
    obs.analysis.update(final_grade="Ungraded", observed_regions=["Head","Body","Tail"])
    whole = obs.analysis["whole_fish_feature_measurements"]
    whole["normalization"] = {"protocol": NORMALIZATION_ID, "visibility_scope":"complete"}
    whole["calibration_features"]["color"] = dict(measurement_reliable=True,
        measurement_method=CALIBRATION_METHODS["color"], measurement_reason="synthetic",
        raw_measurements={"chromatic_red_green_log_ratio":.1})
    body = dict(whole["mask_metadata"], body_region_corroborated=True, body_window_complete=True,
                body_window_clipped=False, source="mobilesam_exclusive_body_roi_pixels")
    obs.analysis["body_feature_measurements"] = dict(mask_metadata=body,
        features={"color": dict(measurement_reliable=True, measurement_method=BODY_METHODS["color"],
            measurement_reason="synthetic", raw_measurements={"yellow_ratio_proxy":.8, "mean_value":.55})})
    calibration = density_fixture()
    paired = setup_policy(outcomes={"color":"Class A"}).calibrations["color"]["paired_model2_validation"]
    calibration["paired_model2_validation"] = dict(paired, measurement_method=CALIBRATION_METHODS["color"])
    config = SupportingFusionConfig(enabled=True,mode="assisted",calibrations={"color":calibration},
                                     **profile_settings("60_40"))
    result = apply_supporting_fusion(obs, damage, metadata, config, POLICY,
                                    source_context={**source,"model2_checkpoint_sha256":CHECKPOINT})
    report = result.analysis["supporting_feature_fusion"]
    assert result.quality == "Class A" and report["validated_score_recovery"]
    assert report["components"]["color"]["measurement_method"] == CALIBRATION_METHODS["color"]
    assert report["components"]["texture"]["applied_weight"] == 0
    assert report["components"]["color"]["actual_influence"]["changed_classification"]
    assert all(c["scoring_basis"] in ("validated","model2") for c in report["components"].values()
               if c["used_in_final_decision"])
