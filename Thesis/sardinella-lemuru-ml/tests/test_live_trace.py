"""Cross-stage accounting must not affect grade eligibility or event count."""
from concurrent.futures import Future
from types import SimpleNamespace
import sqlite3

import pytest

from src.api import app
from src.api.live_audit import WriteReceipts
from src.api.live_evidence import EvidenceTrail
from src.api.runtime_diagnostics import RuntimeDiagnostics
from src.api.domain import TrackingManager, TrackingConfig
from test_grade_locking import update


def test_wait_is_bounded_and_history_counts_distinct_results():
    trail = EvidenceTrail(1.)
    assert trail.defer(1.) and not trail.defer(2.)
    assert trail.coalesced == 1 and trail.waiting_since == 1.
    trail.mark_attempt(3.)
    assert trail.waiting_since is None
    for index in range(40):
        trail.record(index, {}, [])
    trail.record(37, {"final_grade": "Class A"}, [])
    assert trail.results == 40 and trail.decision_observed is None
    assert len(trail.snapshot()["recent_observations"]) == 32


def test_crossing_after_grade_keeps_one_creation():
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    calls = []
    tracker.add_event_listener(lambda action, row: calls.append(action))
    update(tracker, "Class A", x=30, when=10.)
    update(tracker, "Class B", x=60, when=11.)
    assert calls == ["created"]
    row, = tracker.history()
    assert row["quality"] == "Class A" and row["analysis"]["quality_trace"]["line_crossed"] == 11.


def test_receipts_cannot_acknowledge_newer_write_or_reused_identity():
    receipts = WriteReceipts()
    view = {"latest_event": {"track_id": 7}}
    for status in ("submitting", "submitting", "committed"):
        receipts.note("original", 7, status)
    receipts.attach("next", view)
    assert "persistence" not in view["latest_event"]
    for status in ("pending", "committed", "failed"):
        if status != "pending":
            receipts.note("original", 7, status)
        receipts.attach("original", view)
        assert view["latest_event"]["persistence"]["state"] == status


def test_busy_retry_is_fifo_and_permanent_error_surfaces(monkeypatch):
    attempts = []
    def write(*args):
        attempts.append(args)
        if len(attempts) == 1:
            error = sqlite3.OperationalError("busy")
            error.sqlite_errorcode = sqlite3.SQLITE_BUSY
            raise error
        if len(attempts) > 2:
            raise sqlite3.OperationalError("disk full")
        return "session"
    monkeypatch.setattr(app.inspection_sessions, "record_event_for", write)
    monkeypatch.setattr(app, "live_audit", SimpleNamespace(emit=lambda *a, **kw: None))
    record = dict(action="created", session_id="session", event={"track_id": 9})
    app._persist_queued_tracking_event(record)
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    with pytest.raises(sqlite3.OperationalError, match="disk full"):
        app._persist_queued_tracking_event(record)
    assert len(attempts) == 3


@pytest.mark.parametrize("index,identity,first", [(3, 1, 0.), (5, 2, 0.), (5, 1, 3.)])
def test_stale_results_never_reach_evidence(monkeypatch, index, identity, first):
    service = app.service
    metrics = RuntimeDiagnostics()
    monkeypatch.setattr(service, "_runtime_metrics", metrics)
    monkeypatch.setattr(service, "_trails", {1: EvidenceTrail(first, last_result_frame=4)})
    monkeypatch.setattr(service, "_sam_schedule", None)
    monkeypatch.setattr(service, "audit", None)
    monkeypatch.setattr(service, "_record_quality_observation", lambda *a, **k: pytest.fail("stale"))
    future = Future()
    future.set_result([(SimpleNamespace(track_id=1), SimpleNamespace(track_id=identity), None, {})])
    batch = SimpleNamespace(index=index, flags={1: {}}, captured_at=2., generation=service._quality_generation)
    service._consume_quality(batch, future, discard=False)
    assert metrics.snapshot()["counters"]["invalidated_quality_results"] == 1


def test_failed_expired_work_cannot_pause_current_generation(monkeypatch):
    service = app.service
    monkeypatch.setattr(service, "_runtime_metrics", RuntimeDiagnostics())
    future = Future()
    future.set_exception(RuntimeError("old worker"))
    previous = service._model2_retry_after
    service._consume_quality(SimpleNamespace(generation=service._quality_generation-1), future, discard=False)
    assert service._model2_retry_after == previous
    assert service._runtime_metrics.snapshot()["counters"]["discarded_old_quality_batches"] == 1
