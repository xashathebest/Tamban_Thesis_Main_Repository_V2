"""Provisional support tests. Synthetic cases do not validate fracture detection."""
from dataclasses import replace

import pytest

from src.features.damage import analyze_surface_damage
from src.inference.experimental_support_policy import crack_hypothesis
from src.inference.grading_policy import GradingPolicy
from src.inference.inspection_evidence import grade_trace
from src.inference.supporting_feature_fusion import (
    SupportingFusionConfig, apply_supporting_fusion, combine_components, profile_settings,
)
from test_assisted_feature_grading import evidence
from test_damage_reliability import line_scene


def line(**changes):
    return {**dict(estimated_length_px=30., skeleton_length_px=60., area_px=80,
                   elongation=5., original_rgb_support_fraction=.70, original_rgb_contrast_255=17.), **changes}


def hypothesis(row, area=12000):
    analysis = {"whole_fish_feature_measurements": {"surface_evidence": {
        "status":"suspected", "locations":[row]}}}
    return crack_hypothesis(analysis, "whole_fish_exclusive_native_mask", area, (.12,.85))


def grade(*locations, profile="60_40", mode="assisted", reliable=True, quality="Class B",
          families=("crack","texture"), protected=False):
    value = .49 if not quality else .73
    obs, damage, metadata, source = evidence(baseline=quality, scores=(.20,value,.10,0.))
    whole = obs.analysis["whole_fish_feature_measurements"]
    whole["features"]["crack"]["measurement_reliable"] = reliable
    whole["surface_evidence"] = {"locations":list(locations), "status":"suspected" if locations else "not_detected"}
    if protected:
        obs.analysis["head_integrity"] = {"grade_effect":"reject", "state":"CONFIRMED_ABSENT"}
        obs = replace(obs, quality="Rejected", quality_confidence=None)
    config = SupportingFusionConfig(enabled=True, mode=mode, comparison_features=families,
                                    **profile_settings(profile))
    return apply_supporting_fusion(obs, damage, metadata, config, GradingPolicy(), source_context=source)


def test_soft_score_tracks_native_evidence_and_caps_branch_length():
    row = line()
    h = hypothesis(row)
    expected = (1.65/2)*(5/6)*(.70/.75)*(17/18)
    assert h["hypothesis_score"] == pytest.approx(expected)
    assert h["weighted_extent_px"] == pytest.approx(30*expected)
    assert h["severity_support"] == pytest.approx(30*expected/(12000**.5)/.85)
    assert h["reliability"] == pytest.approx(.58*expected)
    assert h["damage_cause_verified"] is False
    for improved in (line(skeleton_length_px=30), line(elongation=8),
                     line(original_rgb_contrast_255=20), line(original_rgb_support_fraction=.95)):
        assert hypothesis(improved)["hypothesis_score"] > h["hypothesis_score"]
    assert hypothesis(line(skeleton_length_px=300))["hypothesis_score"] < h["hypothesis_score"]
    assert 0 < hypothesis(row, 2_000_000)["hypothesis_score"] < h["hypothesis_score"]


@pytest.mark.parametrize("row", [line(estimated_length_px=0.), line(skeleton_length_px=None),
    line(skeleton_status="unavailable_bounded_morphology"), line(original_rgb_support_fraction=.55),
    line(original_rgb_support_fraction=1.1), line(elongation=float("nan")), line(elongation=3.9),
    line(original_rgb_contrast_255=10.), line(area_px=-1), line(area_px=2000000), {}])
def test_invalid_or_unsupported_lines_never_supply_a_vote(row):
    assert hypothesis(row) is None
    result = grade(row)
    crack = result.analysis["supporting_feature_fusion"]["components"]["crack"]
    assert crack["applied_weight"] == 0. and not crack.get("crack_hypothesis")


@pytest.mark.parametrize("profile", ["60_40","50_50"])
@pytest.mark.parametrize("mode", ["assisted", "experimental"])
def test_weak_edges_contribute_without_overwriting_texture(profile, mode):
    result = grade(line(), profile=profile, mode=mode)
    report = result.analysis["supporting_feature_fusion"]
    c = report["components"]
    assert result.quality == "Class B"
    assert 0 < c["crack"]["applied_weight"] < c["texture"]["applied_weight"]
    assert c["crack"]["actual_weighted_contribution"]["Class B"] > 0
    assert c["crack"]["actual_weighted_contribution"]["Rejected"] == 0
    assert not c["crack"]["calibration_validated"]
    assert c["crack"]["actual_influence"]["final_class_support_delta"] != 0
    assert sum(row["applied_weight"] for row in c.values()) == pytest.approx(1)
    for g, score in result.analysis["weighted_scores"].items():
        assert sum(row["actual_weighted_contribution"][g] for row in c.values()) == pytest.approx(score)
    shared = [c["crack"],c["texture"]]
    assert sum(row["configured_weight"] * row["measurement_reliability"] for row in shared) == pytest.approx(
        max(row["configured_weight"] * row["unpooled_reliability"] for row in shared))
    trace = grade_trace(result.analysis)["crack_hypothesis"]
    assert trace["applied_weight"] == c["crack"]["applied_weight"]
    assert trace["surface_pool_factor"] < 1
    assert not trace["damage_cause_verified"]
    without_crack = {k:v for k,v in c.items() if k != "crack"}
    _, weights = combine_components(without_crack, report["configuration"]["weights"])
    texture_mass = c["texture"]["configured_weight"] * c["texture"]["unpooled_reliability"]
    assert weights["texture"] == pytest.approx(texture_mass / (texture_mass + c["model2"]["configured_weight"]))


def test_missing_unreliable_and_baseline_measurements_are_excluded():
    for result in (grade(), grade(line(),reliable=False), grade(line(),profile="70_30"),
                   grade(line(),profile="100_0"), grade(line(),mode="validated")):
        c = result.analysis["supporting_feature_fusion"]["components"]
        assert c["crack"]["applied_weight"] == 0.
        assert not grade_trace(result.analysis)["crack_hypothesis"]


def test_hypothesis_cannot_lift_a_hold_or_reverse_physical_rejection():
    assert grade(line(), quality=None, families=("crack",)).quality is None
    result = grade(line(), protected=True)
    assert result.quality == "Rejected"
    assert result.analysis["supporting_feature_fusion"]["applied_weight_total"] == 0.


def test_native_candidate_survives_as_provisional_evidence():
    location, = analyze_surface_damage(*line_scene())["locations"]
    result = grade(location)
    trace = grade_trace(result.analysis)["crack_hypothesis"]
    assert trace["candidate_count"] == 1 and trace["applied_weight"] > 0
    assert trace["severity_support"] <= 1 and trace["hypothesis_score"] <= 1


def test_body_hypothesis_is_separate_from_whole_fish_candidates():
    body_scope = "assigned_body_observation_window"
    analysis = {"body_feature_measurements":{"native_surface_evidence":{"status":"suspected","locations":[line()]}},
                "whole_fish_feature_measurements":{"surface_evidence":{"status":"not_detected","locations":[]}}}
    assert crack_hypothesis(analysis, body_scope, 12000, (.12,.85))["candidate_count"] == 1
    assert crack_hypothesis(analysis, "whole_fish_exclusive_native_mask", 12000, (.12,.85)) is None
    analysis["body_feature_measurements"]["native_surface_evidence"]["status"] = "unavailable"
    assert crack_hypothesis(analysis, body_scope, 12000, (.12,.85)) is None


def test_new_policy_keeps_strict_signal_separate_from_weak_support():
    new = grade(line()).analysis["supporting_feature_fusion"]
    assert new["configuration"]["provisional_crack_method"] == "native_crack_hypothesis_v1"
    assert new["components"]["crack"]["provisional_attributes"]["structural_signal"] == 0
    assert new["components"]["crack"]["crack_hypothesis"]["hypothesis_score"] > 0
    strong = line(estimated_length_px=70, skeleton_length_px=70, elongation=9,
                  original_rgb_support_fraction=.95, original_rgb_contrast_255=30)
    historical = grade(strong,profile="70_30").analysis["supporting_feature_fusion"]
    assert historical["components"]["crack"]["applied_weight"] > 0
    assert historical["components"]["texture"]["applied_weight"] == 0
    assert historical["configuration"]["provisional_crack_method"] is None


def sized_grade(*locations, width=120., cutoff=.25, quality="Class A", profile="60_40",
                mode="assisted", blocker=None, ready=True, window=None, frame=1):
    from src.inference.scoped_body_geometry import VISIBLE_TORSO_METHOD

    scores = tuple(.96 if g == quality else .01 for g in ("Class A", "Class B", "Class C", "Rejected"))
    obs, damage, metadata, source = evidence(baseline=quality, body=quality or "Class A", scores=scores, frame=frame)
    a = obs.analysis
    a["feature_fusion"]["primary_anatomical"].update(grade=quality or "Ungraded", support=obs.quality_confidence)
    a["temporal_stability"] = {"ready": ready}
    a["head_integrity"] = {"state": "PRESENT"}
    whole = a["whole_fish_feature_measurements"]
    whole["features"]["crack"]["raw_measurements"] = {"candidate_count": len(locations)}
    whole["surface_evidence"] = {"status": "suspected", "locations": list(locations)}
    a["scoped_body_geometry"] = {
        "source": "central_exclusive_visible_fish_pixels", "measurement_method": VISIBLE_TORSO_METHOD,
        "measurement_scope": "exclusive_visible_torso", "measurement_reliable": width is not None,
        "measurement_reason": "fixture", "raw_measurements": {"visible_torso_width_p85_px": width}}
    if blocker == "wrong_owner":
        whole["mask_metadata"]["parent_track_id"] = 42
    if blocker == "withhold":
        a["head_integrity"] = {"state": "UNCERTAIN", "grade_effect": "withhold"}
    if blocker == "absent":
        a["head_integrity"] = {"state": "CONFIRMED_ABSENT", "grade_effect": "reject"}
        obs = replace(obs, quality="Rejected", quality_confidence=None)
    if blocker == "restricted":
        a["feature_fusion"]["eligibility"] = {"restricted_grades": ["Class B"]}
    if blocker == "deferred":
        whole["features"]["crack"]["measurement_reliable"] = False
        a["frame_quality"] = {"latest": {"adaptive_segmentation": {
            "backend": "geometry_only", "last_reason": "stable_geometry_waiting_for_refresh"}}}
    cfg = SupportingFusionConfig(enabled=True, mode=mode, comparison_features=("crack",),
                                 crack_class_b_width_fraction=cutoff, **profile_settings(profile))
    return apply_supporting_fusion(obs, damage, metadata, cfg, GradingPolicy(),
                                   source_context=source, feature_window=window, retention_limit=3)


@pytest.mark.parametrize("profile", ["60_40", "50_50"])
@pytest.mark.parametrize("mode", ["assisted", "experimental"])
def test_one_quarter_width_limits_even_a_strong_grade_a_and_reports_rule(profile, mode):
    from src.inference.inspection_evidence import sync_inspection_evidence

    result = sized_grade(line(estimated_length_px=8), line(), profile=profile, mode=mode)
    a = sync_inspection_evidence(result.analysis)
    h = a["grade_trace"]["crack_hypothesis"]
    assert h["largest_candidate_number"] == 2
    assert h["span_width_fraction"] == h["class_b_width_fraction"] == .25
    assert h["class_b_cutoff_px"] == h["largest_span_px"] == 30.
    assert h["meets_class_b_size"] and h["decision_rule"] == "experimental_single_crack_class_b_v1"
    assert a["grade_trace"]["model2_grade"] == "Class A"
    assert a["grade_trace"]["model2_support"] == .96
    assert a["grade_trace"]["assisted_grade"] == a["final_grade"] == result.quality == "Class B"
    assert result.quality_confidence is a["final_support"] is a["final_score"] is None
    assert a["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    assert "25.00%" in a["verdict_reason_text"]
    report = a["supporting_feature_fusion"]
    assert report["combined_scores"]["Class A"] > report["combined_scores"]["Class B"]
    assert report["changed_classification"] and not report["contribution_applied"]
    assert a["inspection_evidence"]["utilization"]["crack"]["changed_final_decision"]
    for c in report["components"].values():
        assert c["applied_weight"] == 0. and not any(c["actual_weighted_contribution"].values())


def test_short_or_fragmented_marks_never_add_up_to_the_class_b_limit():
    short = line(estimated_length_px=29.99, skeleton_length_px=85.)
    for rows in ([short], [short]*8, [line(estimated_length_px=80, skeleton_length_px=25)]):
        result = sized_grade(*rows)
        h = grade_trace(result.analysis)["crack_hypothesis"]
        assert result.quality == "Class A" and not h["meets_class_b_size"]
        assert h["applied_weight"] > 0 and not h["decision_rule"]


def test_cutoff_is_configurable_and_scale_invariant():
    assert sized_grade(line(), cutoff=.26).quality == "Class A"
    assert sized_grade(line(), cutoff=.20).quality == "Class B"
    assert sized_grade(line(estimated_length_px=60, skeleton_length_px=120), width=240).quality == "Class B"
    assert sized_grade(line(estimated_length_px=59.99, skeleton_length_px=120), width=240).quality == "Class A"
    assert sized_grade(line(original_rgb_support_fraction=.59)).quality == "Class A"
    for bad in (True, 0, -1, 1.1, None, float("nan")):
        with pytest.raises(ValueError, match="width fraction"):
            sized_grade(line(), cutoff=bad)


@pytest.mark.parametrize("options", [
    {"width": None}, {"width": float("nan")}, {"width": 0}, {"profile": "100_0"},
    {"profile": "70_30"}, {"mode": "validated"}, {"blocker": "wrong_owner"},
    {"blocker": "withhold"}, {"blocker": "restricted"}, {"ready": False},
    {"quality": "Class B"}, {"quality": "Class C"}, {"quality": "Rejected"}, {"quality": None},
    {"blocker": "absent"},
])
def test_large_crack_respects_scope_and_cannot_replace_other_grades_or_holds(options):
    result = sized_grade(line(), **options)
    assert result.quality == ("Rejected" if options.get("blocker") == "absent" else options.get("quality", "Class A"))
    assert result.analysis.get("verdict_reason_code") != "GR_LARGE_CRACK_CLASS_B"


def test_video_and_live_track_preserve_rule_without_bypassing_temporal_checks():
    from collections import deque
    from src.api.domain import is_lockable_verdict
    from src.api.image_analysis import VideoUploadAnalyzer

    window = deque(maxlen=4)
    limited = sized_grade(line(), window=window)
    assert is_lockable_verdict(limited.summary(), require_temporal_evidence=True)
    deferred = sized_grade(line(), blocker="deferred", window=window, frame=2)
    assert deferred.quality == "Class A"
    first = {"quality": "Class B", "id": 1, "analysis": limited.analysis}
    for quality in ("Class A", "Class C", "Rejected"):
        track = dict(fish={"quality": quality, "id": 2}, evidence_frame=2, crack_limit=(1, first),
                     first_seen_frame=1, last_seen_frame=2, hits=2)
        selected = VideoUploadAnalyzer._finalize_track(track, 1)
        assert selected["quality"] == ("Class B" if quality == "Class A" else quality)
    limited.analysis["temporal_stability"]["ready"] = False
    assert not is_lockable_verdict(limited.summary(), require_temporal_evidence=True)
    limited.analysis["supporting_feature_fusion"]["feature_observation_frame_id"] = 99
    assert not is_lockable_verdict(limited.summary())
