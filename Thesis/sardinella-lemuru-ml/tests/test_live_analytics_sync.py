"""Committed inspection synchronization, timestamps, scope and restart recovery."""
from contextlib import contextmanager
from datetime import datetime, timezone
import asyncio
import csv
from io import BytesIO, StringIO
import importlib
import json
import sqlite3
from threading import Thread
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from src.api.database import InspectionDatabase, InspectionSessionContext
from src.api.domain import Detection, TrackingConfig, TrackingManager
from src.api.inspection_time import local_time, utc_time
from src.api.saved_analytics import build_dashboard


@pytest.fixture
def database(tmp_path):
    db = InspectionDatabase(tmp_path / "analytics.sqlite3")
    db.create_session({"started_at": "2026-11-22T16:00:00+00:00"}, session_id="live-run")
    return db


def put(db, identity, grade="Class A", timestamp="2026-11-23T00:00:00+00:00", session="live-run", **extra):
    event = {"track_id": identity, "timestamp": timestamp, "quality": grade,
             "analysis": {"final_grade": grade, "final_score": .8 if grade != "Ungraded" else None,
                          "part_results": {"Head": {"present": True}, "Body": {"present": True}, "Tail": {"present": False}}},
             **extra}
    db.upsert_event(session, event)
    return event


def sync(db, **kwargs):
    return db.analytics_sync(granularity="day", timezone_name="Asia/Manila", **kwargs)


def test_one_finalized_fish_appears_once_and_unchanged_polls_do_not_scan_history(database, monkeypatch):
    initial = sync(database)
    assert initial["total_inspected"] == 0
    put(database, 1)
    result = sync(database, cursor=initial["cursor"])
    assert result["changed"] and result["total_inspected"] == 1
    assert len(result["latest_inspections"]) == 1
    statements = []
    original = database._connection
    @contextmanager
    def traced():
        with original() as connection:
            connection.set_trace_callback(statements.append)
            yield connection
    monkeypatch.setattr(database, "_connection", traced)
    unchanged = sync(database, cursor=result["cursor"])
    assert not unchanged["changed"]
    assert "latest_inspections" not in unchanged and "analytics_v2" not in unchanged
    assert not any("FROM fish_inspections" in sql for sql in statements)


def test_preliminary_observations_are_not_inspections_and_completion_uses_utc(database):
    sessions = InspectionSessionContext(database)
    sessions.start({})
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    tracker.add_event_listener(sessions.record_event)
    for x in (20, 25, 30):
        tracker.update([Detection(0, "Fish", .95, (x-5, 20, x+5, 40), 1)], (100, 100))
    assert sync(database)["total_inspected"] == 0
    for x in (60, 65, 70):
        tracker.update([Detection(0, "Fish", .95, (x-5, 20, x+5, 40), 1)], (100, 100))
    result = sync(database)
    assert result["total_inspected"] == 1
    assert result["latest_inspections"][0]["final_grade"] == "Ungraded"
    assert database.events()[0]["timestamp"].endswith("+00:00")


def test_repeated_observations_update_one_identity_and_preserve_completion_time(database):
    event = put(database, 1)
    first = sync(database)
    put(database, 1, "Class C", timestamp="2026-11-24T12:00:00+00:00")
    result = sync(database, cursor=first["cursor"])
    assert result["total_inspected"] == 1
    row = result["latest_inspections"][0]
    assert row["final_grade"] == "Class C"
    assert row["timestamp"] == utc_time(event["timestamp"])
    assert result["analytics_v2"]["kpis"]["grade_distribution"]["Class C"] == 1
    # An update with no timestamp must not substitute the update/refresh time.
    database.upsert_event("live-run", {"track_id": 1, "quality": "Ungraded"})
    assert sync(database)["latest_inspections"][0]["timestamp"] == row["timestamp"]


def test_every_grade_including_ungraded_and_missing_confidence_counts(database):
    grades = ("Class A", "Class B", "Class C", "Rejected", "Ungraded")
    for identity, grade in enumerate(grades, 1):
        put(database, identity, grade)
    result = sync(database)
    assert result["total_inspected"] == 5
    assert result["analytics_v2"]["kpis"]["grade_distribution"] == dict.fromkeys(grades, 1)
    ungraded = next(row for row in result["latest_inspections"] if row["final_grade"] == "Ungraded")
    assert ungraded["confidence"] is None
    assert ungraded["parts"] == ["Head", "Body"]


def test_latest_table_is_bounded_and_tied_timestamps_keep_every_identity(database):
    for identity in range(1, 42):
        put(database, identity)
    result = sync(database, latest_limit=20)
    assert result["total_inspected"] == 41 and len(result["latest_inspections"]) == 20
    assert [row["track_id"] for row in result["latest_inspections"]] == list(range(41, 21, -1))
    assert len({row["inspection_id"] for row in result["latest_inspections"]}) == 20


def test_near_identical_timestamps_and_mixed_offsets_order_by_actual_instant(database):
    # Lower identity is newer; SQLite julianday alone rounds away microseconds.
    put(database, 1, timestamp="2026-11-23T09:00:00.000001+08:00")
    put(database, 2, timestamp="2026-11-23T01:00:00Z")
    put(database, 3, timestamp="2026-11-23T02:00:00+00:00")
    assert [row["track_id"] for row in sync(database)["latest_inspections"]] == [3, 1, 2]
    assert [row["track_id"] for row in database.events()] == [3, 1, 2]


def test_late_out_of_order_insert_is_not_lost_and_grade_update_replaces_totals(database):
    put(database, 1, timestamp="2026-11-23T03:00:00Z")
    first = sync(database)
    put(database, 2, "Class B", timestamp="2026-11-23T01:00:00Z")
    result = sync(database, cursor=first["cursor"])
    assert result["changed"] and result["total_inspected"] == 2
    assert [row["track_id"] for row in result["latest_inspections"]] == [1, 2]
    put(database, 1, "Rejected")
    grades = sync(database)["analytics_v2"]["kpis"]["grade_distribution"]
    assert grades["Class A"] == 0 and grades["Rejected"] == 1 and grades["Class B"] == 1


def test_reopening_after_restart_resynchronizes_opaque_cursor_and_keeps_saved_results(database):
    put(database, 1)
    first = sync(database)
    reopened = InspectionDatabase(database.path)
    result = sync(reopened, cursor=first["cursor"])
    assert result["changed"] and result["cursor"] != first["cursor"]
    assert result["total_inspected"] == 1
    reopened.end_session("live-run")
    assert sync(reopened)["total_inspected"] == 1


def test_sessions_and_dates_grades_use_one_operator_timezone(database):
    database.create_session({"started_at": "2026-11-23T02:00:00Z"}, session_id="second")
    put(database, 1, "Class B", timestamp="2026-11-22T16:01:00Z")  # Manila Nov 23.
    put(database, 2, "Class A", timestamp="2026-11-23T16:01:00Z")  # Manila Nov 24.
    put(database, 1, "Class C", session="second")
    result = sync(database, range_name="custom", session_id="live-run", start_date="2026-11-23", end_date="2026-11-23", grade="Class B")
    assert result["total_inspected"] == 1
    assert result["latest_inspections"][0]["track_id"] == 1
    assert result["analytics_v2"]["activity"]["items"][0]["bucket"] == "2026-11-23"
    rows, count = database.events_page(session_id="live-run", range_name="custom", start_date="2026-11-23", end_date="2026-11-23",
                                      timezone_name="Asia/Manila", page=1, page_size=20, search=None, grade="Class B", feature=None, min_confidence=None)
    assert count == 1 and rows[0]["track_id"] == 1
    assert len({row["inspection_id"] for row in sync(database)["latest_inspections"]}) == 3


def test_latest_and_current_session_modes_keep_date_limits(database):
    put(database, 1, timestamp="2026-11-22T16:01:00Z")
    put(database, 2, timestamp="2026-11-23T16:01:00Z")
    for mode in ("latest", "current_session"):
        result = sync(database, range_name=mode, session_id="live-run" if mode == "current_session" else None,
                      start_date="2026-11-23", end_date="2026-11-23")
        assert result["total_inspected"] == 1
    empty = sync(database, range_name="current_session", start_date="2026-11-23", end_date="2026-11-23")
    assert empty["total_inspected"] == 0


def test_live_activity_is_a_rolling_minute_window_without_losing_total_fish():
    events = [{"track_id": 1, "session_id": "one", "quality": "Class A", "timestamp": "2026-11-23T00:10:42Z"},
              {"track_id": 2, "session_id": "one", "quality": "Ungraded", "timestamp": "2026-11-22T00:10:42Z"}]
    result = build_dashboard(events, [], scope={"timezone": "Asia/Manila"}, granularity="live", now=datetime(2026, 11, 23, 0, 15, tzinfo=timezone.utc))
    assert result["kpis"]["total_inspected"] == 2
    assert len(result["activity"]["items"]) == 60
    assert sum(point["fish_count"] for point in result["activity"]["items"]) == 1


@pytest.mark.parametrize("arguments", [{"grade": "Unknown"}, {"latest_limit": 100}, {"granularity": "wrong"},
                                     {"timezone_name": "invalid/place"}, {"start_date": "bad", "range_name": "custom"}])
def test_invalid_sync_filters_fail_clearly(database, arguments):
    with pytest.raises(ValueError):
        database.analytics_sync(**arguments)


def test_committed_changes_from_another_connection_are_seen(database):
    first = sync(database)
    writer = InspectionDatabase(database.path)
    put(writer, 1)
    assert sync(database, cursor=first["cursor"])["total_inspected"] == 1


def test_continuous_writer_and_polling_keep_one_consistent_committed_snapshot(database):
    writer = InspectionDatabase(database.path)
    failures = []
    def inspect():
        try:
            for identity in range(1, 31):
                put(writer, identity, "Ungraded")
                put(writer, identity, "Class B" if identity % 2 else "Class C")
        except Exception as error:
            failures.append(error)
    worker = Thread(target=inspect)
    worker.start()
    cursor = None
    try:
        while worker.is_alive():
            snapshot = sync(database, cursor=cursor)
            cursor = snapshot["cursor"]
            if snapshot["changed"]:
                assert sum(snapshot["analytics_v2"]["kpis"]["grade_distribution"].values()) == snapshot["total_inspected"]
                rows = snapshot["latest_inspections"]
                assert len(rows) == min(15, snapshot["total_inspected"])
                assert len({row["inspection_id"] for row in rows}) == len(rows)
    finally:
        worker.join(timeout=15)
    assert not failures and not worker.is_alive()
    final = sync(database)
    assert final["total_inspected"] == 30
    assert final["analytics_v2"]["kpis"]["grade_distribution"] == {
        "Class A": 0, "Class B": 15, "Class C": 15, "Rejected": 0, "Ungraded": 0}


def test_sync_api_retains_existing_graphs_and_reports_current_session(database, monkeypatch):
    module = importlib.import_module("src.api.app")
    monkeypatch.setattr(module, "inspection_database", database)
    sessions = InspectionSessionContext(database)
    current = sessions.start({})
    monkeypatch.setattr(module, "inspection_sessions", sessions)
    put(database, 1, session=current)
    result = module.get_analytics_sync(granularity="day")
    assert result["session_active"] and result["current_session_id"] == current
    assert result["total_inspected"] == 1
    assert result["legacy_analytics"]["total_inspected"] == 1
    assert result["legacy_analytics"]["grade_distribution"] == result["analytics_v2"]["kpis"]["grade_distribution"]
    assert "average_part_quality_scores" in result["legacy_analytics"]
    def no_live_tracker_copy():
        raise AssertionError("Unchanged Analytics polls must not copy live tracking evidence")
    monkeypatch.setattr(module.state, "snapshot", no_live_tracker_copy)
    assert not module.get_analytics_sync(cursor=result["cursor"], granularity="day")["changed"]


def test_original_ai_grade_is_shared_by_latest_cards_history_and_grade_filters(database):
    put(database, 1, "Class A", analysis={"feature_fusion": {"schema_version": "feature_fusion_v1", "final_grade": "Class C"}})
    result = sync(database, grade="Class C")
    assert result["total_inspected"] == 1
    assert result["latest_inspections"][0]["final_grade"] == "Class C"
    assert database.events()[0]["quality"] == "Class C"


def test_sessions_can_be_searched_by_operator_local_date(database):
    rows, count = database.sessions_page(search="2026-11-23", timezone_name="Asia/Manila")
    assert count == 1 and rows[0]["session_id"] == "live-run"


def test_unzoned_legacy_records_use_one_assumed_zone_for_display_and_date_filter(database):
    # Legacy data is read without a timestamp rewrite or a new completion time.
    put(database, 1, "Class B")
    with sqlite3.connect(database.path) as connection:
        connection.execute("UPDATE fish_inspections SET timestamp=?, event_json='{}', analysis_json='{}'",
                           ("2026-11-23T00:01:02",))
    assert database.events()[0]["quality"] == "Class B"
    assert local_time(database.events()[0]["finalized_at"], "UTC").date().isoformat() == "2026-11-22"
    result = database.analytics_sync(range_name="custom", start_date="2026-11-22", end_date="2026-11-22",
                                     grade="Class B", timezone_name="UTC", granularity="day")
    assert result["total_inspected"] == 1
    assert result["latest_inspections"][0]["final_grade"] == "Class B"
    with sqlite3.connect(database.path) as connection:
        assert connection.execute("SELECT timestamp FROM fish_inspections").fetchone()[0] == "2026-11-23T00:01:02"


@pytest.mark.parametrize("format", ["csv", "xlsx"])
def test_export_matches_dashboard_date_timezone_grade_and_session(database, monkeypatch, format):
    module = importlib.import_module("src.api.app")
    monkeypatch.setattr(module, "inspection_database", database)
    monkeypatch.setattr(module, "inspection_sessions", InspectionSessionContext(database))
    monkeypatch.setattr(module, "_require_drained_event_persistence", lambda *_: None)
    put(database, 1, "Class B", timestamp="2026-11-22T16:01:02Z")
    put(database, 2, "Class B", timestamp="2026-11-23T16:01:02Z")
    put(database, 3, "Class A", timestamp="2026-11-22T16:01:02Z")
    database.create_session({}, session_id="other")
    put(database, 1, "Class B", session="other", timestamp="2026-11-22T16:01:02Z")
    scope = dict(range_name="custom", start_date="2026-11-23", end_date="2026-11-23", session_id="live-run", grade="Class B")
    dashboard = sync(database, **scope)
    payload = {"format": format, "fields": ["fish_id", "timestamp", "grade"], "timezone": "Asia/Manila", **scope}
    payload["range"] = payload.pop("range_name")
    async def receive():
        return {"type": "http.request", "body": json.dumps(payload).encode(), "more_body": False}
    request = Request({"type": "http", "method": "POST", "path": "/api/export", "headers": []}, receive)
    response = asyncio.run(module.export_history(request))
    if format == "csv":
        rows = list(csv.reader(StringIO(response.body.decode("utf-8-sig"))))
    else:
        from openpyxl import load_workbook
        book = load_workbook(BytesIO(response.body), read_only=True)
        rows = list(book["Fish Inspections"].values)
        summary = dict(book["Session Summary"].values)
        assert summary["Total Fish"] == dashboard["total_inspected"]
        book.close()
    assert len(rows)-1 == dashboard["total_inspected"] == 1
    assert rows[1][0] == "Fish #1" and rows[1][2] == "Class B"
    assert rows[1][1].startswith("2026-11-23T00:01:02") and rows[1][1].endswith("+08:00")
