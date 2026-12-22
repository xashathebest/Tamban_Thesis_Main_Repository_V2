"""Shadow screening cannot override grading or infer a cause from a missing label."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from src.api.camera import CameraInspectionService
from src.api.domain import FishLifecycle
from src.api.live_evidence import EvidenceTrail
from src.inference.crack_shadow import assess


def sample(index, digest):
    row = dict(skeleton_points=[[x, 7] for x in range(10)], x=10, y=7, width=10, height=2)
    hypothesis = dict(location_scope="whole_fish_exclusive_native_mask", largest_candidate_number=1,
        relative_line_width=.03, span_width_fraction=.4, line_geometry_consistent=True,
        meets_class_b_size=True)
    crack = dict(crack_hypothesis=hypothesis, eligible=True, measurement_reliable=True)
    return dict(fish_id=8, final_grade="Class B", supporting_feature_fusion=dict(
        components={"crack": crack}, feature_observation_frame_id=index),
        whole_fish_feature_measurements=dict(surface_evidence=dict(locations=[row]),
        mask_metadata=dict(frame_pixels_sha256=digest, frame_id=index, parent_track_id=8,
             feature_pixels_reliable=True, parent_isolation_reliable=True, full_frame_foreground_bbox=[0,0,100,50])))


def test_corroboration_and_review_bind_owner_candidate_and_pixels():
    raw = sample(2, "second")
    before = deepcopy(raw)
    first = assess(sample(1, "first"), 8, 1)
    assert not first["eligible_in_experiment"]
    assert not assess(sample(2, "first"), 8, 2, first)["eligible_in_experiment"]
    assert not assess(raw, 9, 2, first)["eligible_in_experiment"]
    assert assess(raw, 8, 2, first)["eligible_in_experiment"]
    label = dict(identity=8, frame_id=2, pixels="second", candidate=1, verified=True, reviewer="fixture", cause="crack")
    assert assess(raw, 8, 2, annotation=label)["eligible_in_experiment"]
    assert not assess(raw, 8, 2, annotation=dict(label, pixels="wrong"))["eligible_in_experiment"]
    rejected = assess(raw, 8, 2, first, dict(label, cause="shadow"))
    assert not rejected["eligible_in_experiment"] and not rejected["screen_passed"]
    assert not rejected["used_for_grading"] and raw == before


@pytest.mark.parametrize("flag", ["shadow", "scale_pattern", "anatomical_boundary", "ownership_ambiguous", "clipped"])
def test_confounders_fail_closed(flag):
    raw = sample(2, "second")
    raw["whole_fish_feature_measurements"]["surface_evidence"]["locations"][0][flag] = True
    assert not assess(raw, 8, 2, assess(sample(1, "first"), 8, 1))["eligible_in_experiment"]


def test_inconsistent_geometry_stays_out_of_shadow_even_if_corroborated():
    raw = sample(2, "second")
    raw["supporting_feature_fusion"]["components"]["crack"]["crack_hypothesis"].update(
        line_geometry_consistent=False, relative_line_width=.3)
    raw["whole_fish_feature_measurements"]["surface_evidence"]["locations"][0]["skeleton_points"] = [[0,0],[8,8]]
    report = assess(raw, 8, 2, assess(sample(1, "first"), 8, 1))
    assert set(report["blockers"]) == {"inconsistent_geometry","relative_width_or_span","fragmented_or_unavailable_skeleton"}


def test_only_one_native_retry_for_persistent_required_ambiguity():
    trail = EvidenceTrail(0.)
    service = SimpleNamespace(_trails={7:trail}, _track_grades={}, _decision_samples={7},
        _frame_damage_flags={7:{"clipped":True}},
        quality_model=SimpleNamespace(_grading_engine=SimpleNamespace(supporting_fusion_config=None)))
    item = SimpleNamespace(track_id=7, lifecycle=FishLifecycle.CONFIRMED)
    def pending():
        return CameraInspectionService._pending_native_decisions(service, [item])
    uncertain = {"quality_inference":{"association":{"required_regions_ambiguous":True}}}
    trail.record(1, uncertain, [])
    trail.record(2, uncertain, [])
    assert not pending()
    service._frame_damage_flags[7]["clipped"] = False
    assert pending() == {7}
    trail.recovery_attempted = True
    trail.record(3, uncertain, [])
    assert not pending() and not trail.regions
    trail.record(4, {"quality_inference":{"association":{"ambiguous":True, "required_regions_ambiguous":False}}}, [])
    assert not trail.ambiguity_streak and not trail.recovery_attempted and not pending()
