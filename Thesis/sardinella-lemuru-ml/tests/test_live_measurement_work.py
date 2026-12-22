"""Realtime-only optimization checks. No checkpoint or attached camera required."""
from types import SimpleNamespace
from dataclasses import replace

import numpy as np
import pytest

from src.api.domain import TrackingConfig, TrackingManager, QualitySummary, FishLifecycle
from src.api.live_evidence import EvidencePolicy, EvidenceTrail
from src.api.live_retention import SelectedFrames
from src.api.runtime_diagnostics import RuntimeDiagnostics
from test_grade_locking import fish, summary


def test_physical_budget_is_opt_in_and_lead_uses_real_batch_cost():
    policy = EvidencePolicy.read()
    assert policy.transit_seconds is None
    with pytest.raises(ValueError):
        _ = replace(policy, inspection_distance_mm=500.).transit_seconds
    transit = replace(policy, inspection_distance_mm=500., conveyor_speed_mm_s=100.).transit_seconds
    trail = EvidenceTrail(10., deadline=10.+transit)
    trail.observe(13., -.4)
    assert not trail.near_decision(3, 1.)
    assert trail.near_decision(3, 2.)


def test_review_does_not_count_before_crossing():
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    grade = QualitySummary(1, None, None, analysis={"terminal_review": "UG_INSPECTION_DISTANCE_EXHAUSTED",
        "verdict_status": "NEEDS_REVIEW", "final_grade": "Ungraded"})
    assert not tracker.update([fish()], (100,60), timestamp=1., grades={1: grade})
    row, = tracker.active_tracks()
    assert row["lifecycle"] == FishLifecycle.REVIEW_REQUIRED and row["grade_state"] == "review_required"
    event, = tracker.update([fish(x=65)], (100,60), timestamp=2.)
    assert event.analysis["verdict_status"] == "NEEDS_REVIEW"
    assert tracker.counters()["total"] == 1


def test_surface_result_requires_same_frame_and_does_not_change_grade():
    tracker = TrackingManager(TrackingConfig())
    grade = summary("Class A")
    grade.analysis["inspection_source"] = {"type":"live_camera","frame_id":3}
    tracker.update([fish()], (100,60), grades={1:grade})
    extra = {"surface_damage":{"status":"suspected"}}
    assert not tracker.attach_surface(1, 2, extra, .1)
    assert not tracker.attach_surface(2, 3, extra, .1)
    assert tracker.attach_surface(1, 3, extra, .1)
    row, = tracker.history()
    assert row["quality"] == "Class A" and row["analysis"]["surface_damage"] == extra["surface_damage"]
    assert tracker.counters()["total"] == 1


def test_retention_bounded_and_unowned_masks_excluded(tmp_path):
    metrics = RuntimeDiagnostics()
    provider = SimpleNamespace(is_current=lambda: True,
        ownership={1:{"engineering_checks_passed":True},2:{"engineering_checks_passed":False}},
        candidates={i:{"mask":np.ones((10,20),bool)} for i in (1,2)})
    batch = SimpleNamespace(context=SimpleNamespace(_experimental=provider), index=3, generation=2,
                            frame=np.ones((10,20,3),np.uint8), captured_at=10.)
    SelectedFrames(0, tmp_path).offer(batch, "s", [1], metrics)
    assert not list(tmp_path.iterdir())
    ring = SelectedFrames(1, tmp_path)
    for _ in range(2):
        ring.offer(batch, "s", [1,2], metrics)
        ring.pending.result()
    ring.close()
    path, = tmp_path.iterdir()
    with np.load(path, allow_pickle=False) as data:
        assert "mask_1" in data and "mask_2" not in data
        assert np.array_equal(data["bgr"], batch.frame)
    assert metrics.snapshot()["counters"]["validation_frames_saved"] == 2
