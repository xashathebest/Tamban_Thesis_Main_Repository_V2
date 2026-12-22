"""Independent evidence, scheduling, memory and audit regression cases."""
from collections import deque
from itertools import product

import numpy as np
import pytest

from src.api.live_evidence import EvidencePolicy, EvidenceTrail
from src.api.live_audit import grade_audit, compact_status
from src.api.domain import TrackingConfig, TrackingManager
from src.api.runtime_diagnostics import RuntimeDiagnostics
from src.features.fish_surface import _thin
from src.inference.inspection_runtime import InspectionPreviewCache, TrackMeasurements
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.yolo_quality_model import YoloQualityModel
from test_assisted_feature_grading import evidence, score
from test_grade_locking import update, summary
from test_grading_engine import crop, part


def test_single_view_can_grade_static_but_not_an_unvalidated_live_verdict():
    policy = EvidencePolicy.read()
    assert policy.single_observation_mode == "audit_only"
    engine = WeightedGradingEngine(GradingConfig(grading_mode="tail_optional_v1", minimum_track_observations=2))
    pair = [part(k, "Class A", .99) for k in ("Head", "Body")]
    assert engine.evaluate(4, crop(), pair, stabilize=False).final_grade == "Class A"
    for i in (1,1):
        v = engine.evaluate(4, crop(), pair, frame_id=i, stabilize=True)
        assert v.final_grade is None
        assert v.temporal_stability["required_region_deficit"] == {"Head":1,"Body":1}
    assert v.temporal_stability["duplicate_frame_count"] == 1
    assert v.temporal_stability["current_observation"] == "duplicate"
    valid = engine.evaluate(4, crop(), pair, frame_id=2, stabilize=True)
    assert valid.final_grade == "Class A"
    assert valid.temporal_stability["current_observation"] == "complete"


def test_split_anatomy_retains_only_the_qualifying_unique_sources():
    engine = WeightedGradingEngine(GradingConfig(grading_mode="tail_optional_v1", minimum_track_observations=2))
    for i, region in enumerate(["Head", "Body", "Tail", "Head", "Body"]):
        p = part(region, "Class B", .91)
        v = engine.evaluate(55, crop(), [p], frame_id=i, stabilize=True)
        if i < 4:
            assert v.final_grade is None
    assert v.final_grade == "Class B"
    t = v.temporal_stability
    assert set(t["pooled_regions"]) == {"Head","Body"}
    assert t["evidence_bearing_frame_count"] == 4
    assert t["regional_observations"] == {"Head":2,"Body":2,"Tail":1}
    assert t["complete_observations"] == 0
    assert t["current_observation"] == "pooled"
    assert v.effective_weights["Tail"] == 0
    other = engine.evaluate(56, crop(), [p], frame_id=5, stabilize=True)
    assert other.final_grade is None and other.temporal_stability["regional_observations"]["Head"] == 0


def test_ambiguous_or_foreign_evidence_never_supplies_missing_head():
    engine = WeightedGradingEngine(GradingConfig(grading_mode="tail_optional_v1",minimum_track_observations=2))
    for i in range(4):
        v = engine.evaluate(20, crop(), [part("Body" if i>1 else "Head","Class B",.9)],
                            frame_id=i, stabilize=True, association_status="ambiguous" if i==1 else None)
    assert v.final_grade is None
    assert v.temporal_stability["required_region_deficit"]["Head"] == 2


def test_deadline_and_duplicate_pixels_are_identity_local_and_bounded():
    a,b = EvidenceTrail(1), EvidenceTrail(1)
    for t in (a,b):
        t.observe(1,-.2)
        t.mark_attempt(1)
        assert t.remember_pixels("a",2)
        assert not t.remember_pixels("a",2)
        assert t.remember_pixels("b",2) and t.remember_pixels("c",2)
        assert list(t.recent_pixels) == ["b","c"]
    a.observe(1.05,-.10)
    b.observe(1.05,-.20)
    assert a.due(3,.4,.45,True)
    assert not a.due(3,.4,.45,False)
    assert not b.due(3,.4,.45,True)
    b.observe(1.52,-.20)
    assert b.due(3,.4,.45,True)


def test_trail_does_not_lose_the_best_source_or_duplicate_cached_results():
    t=EvidenceTrail(1)
    held={"measurement_reliable":True, "eligible":True,"measurement_reliability":.8,
          "raw_measurements":{"yellow_ratio":.17,"pixels":[1,2]},"calculation_status":"measured"}
    values={"supporting_feature_fusion":{"components":{"color":held}},
            "temporal_stability":{"complete_observations":1},"provisional_grade":"Class B"}
    t.record(3,values,[part("Head","Class B",.9)])
    t.record(3,values,[part("Head","Class B",.95)])
    held["measurement_reliability"]=.2
    t.record(4,values,[part("Head","Class B",.6)])
    values["quality_inference"]={"association":{"ambiguous":True}}
    t.record(5,values,[part("Head","Class B",.99)])
    report=t.snapshot()
    assert report["regional_observations"]=={"Head":2}
    assert report["best_assigned_parts"]["Head"]=={"confidence":.9,"frame_id":3}
    assert report["best_reliable_measurements"]["color"]["frame_id"]==3
    assert report["best_reliable_measurements"]["color"]["values"]=={"yellow_ratio":.17}
    assert report["single_observation_audit"]["mode"]=="audit_only"


def test_count_line_does_not_freeze_insufficient_measurements():
    model=object.__new__(YoloQualityModel)
    model._inspection_measurements=TrackMeasurements()
    model._finalized_best_frames={1:{"best_frame_id":2}}
    model._inspection_measurements.observe(1,{"source":{"frame_id":2}})
    model.finalize_track(1,lock_measurements=False)
    best=model._inspection_measurements.observe(1,{"geometry":{"measurement_scope":"complete_whole_fish"},"source":{"frame_id":7}})
    assert best["source"]["frame_id"]==7
    model.finalize_track(1)
    assert model._inspection_measurements.tracks[1]["finalized"]


def test_durable_eviction_keeps_counts_history_and_pending_upgrades():
    tracker=TrackingManager(TrackingConfig(line_position=.5,history_limit=2))
    for key in range(1,9):
        update(tracker, "Class A", track_id=key, when=key)
        update(tracker, "Class A", track_id=key, when=key+.1, x=60)
        item=tracker.update_event_analysis(key,{"live_evidence":{"retired":True}})
        assert item["fish_number"]==key
        if key!=1:
            tracker.acknowledge_retirement(item)
        tracker.prune_live_cache({2})
    assert set(tracker._events_by_track)=={1,2,7,8}
    assert [row["fish_number"] for row in tracker.history()]==[8,7]
    assert tracker.counters()["total"]==tracker.quality_counters()["Class A"]==8
    assert not tracker.accept_evidence(summary("Rejected",3))
    assert update(tracker,"Class C",track_id=3,when=10,x=65)==[]
    assert tracker.quality_counters()["Class A"]==8
    tracker.reset_session()
    assert not tracker._saved_retired


def test_observation_cache_limits_small_metadata_records():
    cache=InspectionPreviewCache(maximum_items=3)
    pixel=np.zeros((1,1,3),dtype=np.uint8)
    ids=[cache.put(pixel,None,None,None,{"index":i}) for i in range(200)]
    assert len(cache.items)==3
    with pytest.raises(KeyError): cache.get(ids[0])
    assert cache.get(ids[-1])[1]=={"index":199}


def test_compact_status_preserves_grade_fields_without_transmitting_contours():
    row=dict(fish_number=1,quality=None,track_id=34,parts=[{"mask":[1]*1000}],
             analysis={"observation_count":1,"observed_regions":["Head"],"provisional_grade":"Class B",
                       "provisional_score":.6,"ignored":[1]*2000})
    data=compact_status(dict(recent_history=[row],latest_event=row))
    assert data["recent_history"][0]["analysis"]["provisional_score"]==.6
    assert not data["recent_history"][0]["parts"] and "ignored" not in data["recent_history"][0]["analysis"]
    assert data["latest_event"]["analysis"]["observation_count"]==1
    assert row["parts"][0]["mask"]


def test_measurement_requested_is_different_from_measured_and_used():
    a=grade_audit({"supporting_feature_fusion":{"configuration":{"scoring_families":["color"]},
        "components":{"color":{"raw_measurements":{"yellow":None},"calculation_status":"unavailable",
                               "applied_weight":0,"calibration_exclusion_reason":"missing"}}}})
    item=a["features"]["color"]
    assert item["requested"] and not item["measurement_available"]
    assert item["applied_weight"]==0 and item["calibration_exclusion_reason"]=="missing"


def test_stable_geometry_retains_complete_feature_frame_only_with_agreement():
    window=deque(maxlen=4)
    def make(frame,yellow):
        observations=evidence(frame=frame,yellow=yellow,baseline="Class A",scores=(.8,.2,.1,0.))
        if frame>1:
            a=observations[0].analysis
            a["frame_quality"]={"latest":{"adaptive_segmentation":{"backend":"geometry_only","last_reason":"stable_geometry_waiting_for_refresh"}}}
            whole=a["whole_fish_feature_measurements"]
            whole["calibration_features"]["texture"].update(measurement_reliable=False,raw_measurements={})
            whole["features"]["crack"]["measurement_reliable"]=False
        return score(observations,("color","texture"),window=window).analysis["supporting_feature_fusion"]
    a=make(1,.29)
    assert a["components"]["texture"]["eligible"]
    b=make(2,.29)
    assert b["feature_observation_frame_id"]==1
    assert make(3,.03)["feature_observation_frame_id"]==3


def test_latency_percentiles_share_one_sorted_window():
    stats=RuntimeDiagnostics._summary([100,0,50])
    assert stats["p99"]==99 and stats["p50"]==50


def test_binary_thinning_all_local_patterns():
    for pattern in product((False, True),repeat=9):
        mask=np.array(pattern).reshape(3,3)
        out,converged=_thin(mask)
        assert not (out & ~mask).any()
        if converged:
            assert np.array_equal(_thin(out)[0],out)

