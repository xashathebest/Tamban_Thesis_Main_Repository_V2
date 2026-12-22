"""Controlled protocol and decision consistency checks, independent of any archive."""
from dataclasses import replace

import numpy as np
import pytest

from src.api.grade_sources import original_ai_grade
from src.api.image_analysis import complete_inspection_payload
from src.api.export import inspection_row
from src.api.live_audit import live_record
from src.inference.experimental_support_policy import crack_hypothesis
from src.inference.final_verdict import finalize_observation, publish
from src.inference.grading_policy import GradingPolicy
from src.inference.owned_color_profile import measure_owned_color
from src.inference.supporting_feature_fusion import (BODY_METHODS, POLYGON_SOURCE,
    POLYGON_IMPLEMENTATION_SHA256, calibrated_evidence)
from test_crack_hypothesis import line
from test_fusion_profiles import setup_policy, CHECKPOINT
from test_supporting_feature_fusion import scene, apply, SOURCE


@pytest.mark.parametrize("old,target", [("Class A","Class C"), ("Class B","Class A"),
                                       ("Class C","Class B"), ("Class B","Class C")])
def test_only_validated_votes_decide_a_supported_change(old, target):
    obs, damage, meta = scene()
    scores = dict.fromkeys(("Class A","Class B","Class C","Rejected"), 0.)
    scores.update({old:.55, target:.45})
    obs = replace(obs, quality=old, quality_confidence=.55)
    obs.analysis["feature_fusion"]["primary_anatomical"]["scores"] = scores
    obs.analysis.update(final_grade=old, weighted_scores=scores)
    cfg = setup_policy(outcomes={"color":target, "texture":target})
    source = {**SOURCE, "model2_checkpoint_sha256": CHECKPOINT}
    result = apply(obs, damage, meta, cfg, source=source)
    report = result.analysis["supporting_feature_fusion"]
    assert report["validated_grade_change"] and result.quality == target
    assert not report["experimental"]
    assert result.quality_confidence == pytest.approx((.6*.45+.3)/.9)
    assert sum(c["applied_weight"] for c in report["components"].values()) == pytest.approx(1.)
    assert all(c["scoring_basis"] in {"validated","model2"} for c in report["components"].values()
               if c["used_in_final_decision"])
    final = finalize_observation(result, GradingPolicy(), source=source)
    assert final.analysis["final_verdict"]["grade"] == target
    for key in ("supporting_feature_fusion","feature_fusion","inspection_evidence","decision_audit"):
        assert final.analysis[key]["final_grade"] == target
    assert final.analysis["grade_trace"]["final_classification"] == target


def test_cached_counts_history_and_exports_read_the_committed_grade():
    a = {"verdict_reason_code":"GR_WEIGHTED_SUPPORT", "feature_fusion":{
        "schema_version":"feature_fusion_v1","final_grade":"Class A",
        "decision_fusion":{"final_fused_prediction":"Class A","decision_confidence":.91}}}
    publish(a, "Class B", .62)
    assert a["feature_fusion"]["decision_fusion"]["pre_override_prediction"]["grade"] == "Class A"
    row = {"track_id":91, "fish_number":1, "quality":"Class C", "analysis":a, "manual_grade":"Class A"}
    assert original_ai_grade(row) == inspection_row(row)["original_ai_grade"] == "Class B"
    assert live_record(row)["analysis"]["final_verdict"] == a["final_verdict"]
    payload = complete_inspection_payload({"fish":[row], "quality_counters":{"Class C":1}})
    assert payload["fish"][0]["quality"] == "Class B"
    assert payload["quality_counters"]["Class B"] == 1 and payload["quality_counters"]["Class C"] == 0
    assert row["quality"] == "Class C"
    publish(a, "Ungraded", .62)
    assert a["final_verdict"]["support"] is None and original_ai_grade(row) == "Ungraded"


def test_compact_record_keeps_authority_and_independent_rejection_clears_old_votes():
    from src.inference.inspection_policy import apply_model1_rejection
    from src.inference.inspection_results import normalize_inspection_result

    a = {"verdict_reason_code": "GR_LARGE_CRACK_CLASS_B",
         "grading_evidence_mode": "experimental_single_crack_class_b_v1",
         "supporting_feature_fusion": {"contribution_applied": True, "components": {}}}
    publish(a, "Class B", None)
    compact = {"analysis": {"final_verdict": a["final_verdict"]}, "quality": "Class A"}
    saved = normalize_inspection_result(compact)["analysis"]
    assert saved["final_verdict"] == a["final_verdict"]
    assert saved["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    rejected = apply_model1_rejection(a, confidence=.91)
    assert rejected["final_verdict"]["grade"] == "Rejected"
    assert rejected["final_verdict"]["authority"] == "model1_direct_rejection"
    assert not rejected["supporting_feature_fusion"]["contribution_applied"]
    assert a["final_verdict"]["grade"] == "Class B"


def test_shadow_highlight_and_background_cannot_supply_diffuse_yellow():
    frame = np.full((80,100,3), (0,200,220), np.uint8)
    mask = np.zeros((80,100),bool)
    mask[10:70,10:90] = True
    frame[mask] = (118,120,120)
    frame[10:70,10:22] = (1,12,14)
    frame[10:70,70:90] = 255
    def measure():
        return measure_owned_color(frame, mask, {"feature_pixels_reliable":True})["diffuse_interior"]
    first = measure()
    assert first["reliable"] and first["yellow_fraction"] == 0
    assert first["shadow_fraction"] > 0 and first["clipped_fraction"] > 0
    assert first["brightness_median"] == pytest.approx(120/255)
    frame[~mask] = 0
    assert first == measure()
    frame[mask] = 255
    assert not measure_owned_color(frame, mask, {"feature_pixels_reliable":True})


def test_reversed_duplicate_lines_and_wrong_frames_do_not_add_damage():
    item = line(x=1,y=1,width=32,height=3,endpoints=[[1,2],[31,2]],frame_id="f",parent_track_id=12)
    locations = [item, dict(item,endpoints=[[30,2],[2,2]]), dict(item, frame_id="stale"),
                 dict(item,parent_track_id=3), dict(item,fin_boundary=True),
                 dict(item,endpoints=[[8,1],[8,31]],width=3,height=32)]
    a = {"fish_id":12, "whole_fish_feature_measurements":{
        "mask_metadata":{"frame_id":"f"},"surface_evidence":{"locations":locations}}}
    report = crack_hypothesis(a, "whole_fish_exclusive_native_mask", 12000, (.12,.85))
    assert report["candidate_count"] == 2 and report["capped_extent_px"] == 60
    assert report["orientation_deg"] == 0 and not report["damage_cause_verified"]


def test_old_body_reference_cannot_approve_a_polygon_or_the_reverse():
    cfg = setup_policy("70_30")
    raw = dict(measurement_method=BODY_METHODS["color"], measurement_reliable=True, raw_measurements={},
               measurement_reason="measured", body_region_method_changed=True, body_region_source=POLYGON_SOURCE)
    result = calibrated_evidence("color", raw, cfg, SOURCE)
    assert result["reason"] == "independent_body_polygon_requires_separate_calibration"
    polygon = dict(measurement_method=BODY_METHODS["color"], body_region_source=POLYGON_SOURCE,
                   measurement_implementation_sha256=POLYGON_IMPLEMENTATION_SHA256, enabled=False)
    cfg = replace(cfg,calibrations={"color":polygon})
    assert calibrated_evidence("color", raw, cfg, SOURCE)["body_protocol_verified"]
    result = calibrated_evidence("color", dict(raw,body_region_method_changed=False), cfg, SOURCE)
    assert not result["eligible"] and not result["calibration_protocol_matches"]
