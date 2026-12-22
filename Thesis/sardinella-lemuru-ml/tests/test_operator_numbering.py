"""Operator numbers have a different lifecycle from tracker and candidate IDs."""
import csv
import io
import json
import sqlite3
import zipfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from src.api import app
from src.api.database import InspectionDatabase, InspectionSessionContext
from tests.test_live_stability_audit import Belt


def test_thirty_passes_with_hundreds_of_discarded_candidates(tmp_path, monkeypatch):
    db = InspectionDatabase(tmp_path / "passes.sqlite3")
    sessions = InspectionSessionContext(db)
    monkeypatch.setattr(app, "inspection_database", db)
    monkeypatch.setattr(app, "inspection_sessions", sessions)
    client = TestClient(app.app)
    sid = sessions.start({})
    belt = Belt()

    def deliver_twice(action, event):
        db.upsert_event(sid, event)
        db.upsert_event(sid, event)

    belt.counter.add_event_listener(deliver_twice)
    t = 0.
    for i in range(30):
        # One-frame detections disappear before confirmation or crossing.
        for j in range(25):
            t += 2
            assert not belt.frame(t, (250, 320, 1000 + 25*i + j))
        t += 2
        for k, x in enumerate((265, 286, 305, 319, 331, 345, 359)):
            belt.frame(t + k*.1, (x, 310, 4000+i), parts=2)
        t += 1
        assert belt.counter.counters()["total"] == i+1
        assert belt.counter.history()[0]["fish_number"] == i+1
        assert belt.counter.active_tracks()[0]["fish_label"] == f"Fish #{i+1}"
    rows = db.events(session_id=sid)
    assert len(rows) == sum(belt.counter.quality_counters().values()) == 30
    assert max(row["track_id"] for row in rows) > 700
    expected = {row["track_id"]: row["fish_number"] for row in rows}
    assert sorted(expected.values()) == list(range(1, 31))
    history = client.get("/api/history", params={"session_id":sid, "page_size":100, "compact":True}).json()
    assert history["total"] == 30
    assert {row["track_id"]:row["fish_number"] for row in history["items"]} == expected
    for fmt in ("csv", "xlsx", "summary", "full"):
        if fmt in {"csv", "xlsx"}:
            response = client.post("/api/export", json={"session_id":sid, "format":fmt,
                                   "fields":["fish_id", "physical_id", "fish_number"]})
            assert response.status_code == 200, response.content[:180]
            if fmt == "csv":
                records = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))[1:]
            else:
                wb = load_workbook(io.BytesIO(response.content), read_only=True)
                records = list(wb["Fish Inspections"].values)[1:]
                wb.close()
            assert all(name == f"Fish #{n}" for name, _, n in records)
            actual = {int(track):int(n) for _, track, n in records}
        else:
            response = client.post("/api/export/research", json={"session_id":sid, "detail":fmt})
            assert response.status_code == 200, response.content[:180]
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                records = list(csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig"))))
            actual = {int(row["track_id"]):int(row["fish_number"]) for row in records}
        assert len(records) == 30 and actual == expected
    previous = sid
    sessions.close()
    belt.counter.reset_session()
    sid = sessions.start({})
    assert not belt.counter.active_tracks() and not belt.counter.history()
    belt.frame(t+2, (275, 320, 5000))
    belt.frame(t+2.2, (345, 320, 5000))
    new, = db.events(session_id=sid)
    assert new["fish_number"] == 1 and new["track_id"] > 700
    assert len(db.events(session_id=previous)) == 30


def test_legacy_numbers_cover_whole_session_preserving_source_and_review(tmp_path):
    db = InspectionDatabase(tmp_path / "legacy.sqlite3")
    sid = db.create_session()
    for i, track in enumerate((928, 420, 801)):
        db.upsert_event(sid, {"track_id":track, "fish_label":f"Fish #{track}", "quality":"Class A",
                        "timestamp":f"2026-05-06T14:0{i}:00+00:00"})
    second = db.create_session()
    db.upsert_event(second, {"track_id":928, "quality":"Class B"})
    opts = dict(session_id=sid, range_name="current_session", start_date=None, end_date=None,
                page=1, page_size=1, grade=None, feature=None, min_confidence=None)
    page, n = db.events_page(**opts, search="Fish #2")
    assert n == 1 and page[0]["track_id"] == 420
    assert page[0]["fish_label"] == "Fish #2" and page[0]["fish_number_source"] == "legacy_session_order"
    assert db.events_page(**opts, search="420")[1] == 0
    assert db.events_page(**opts, search=None, track_id=801)[0][0]["fish_number"] == 3
    assert db.events(session_id=second)[0]["fish_number"] == 1
    one, = db.events(session_id=sid, track_ids=[420, 420])
    assert one["fish_number"] == 2 and one["track_id"] == 420
    assert db.events(session_id=sid, track_ids=[]) == []
    event = db.apply_manual_review(sid, 420, "Class B", reviewer="test")
    assert event["fish_number"] == 2 and event["track_id"] == 420
    with sqlite3.connect(db.path) as connection:
        raw = json.loads(connection.execute(
            "SELECT event_json FROM fish_inspections WHERE session_id=? AND track_id=420", (sid,)).fetchone()[0])
    assert raw["fish_label"] == "Fish #420" and "fish_number" not in raw
    assert raw["manual_grade"] == "Class B"


def test_existing_number_wins_over_a_stale_label_and_mixed_legacy_rows(tmp_path):
    db = InspectionDatabase(tmp_path / "mixed.sqlite3")
    sid = db.create_session()
    db.upsert_event(sid, {"track_id":223, "fish_label":"Fish #223", "quality":"Rejected"})
    db.upsert_event(sid, {"track_id":450, "fish_number":1, "fish_label":"Fish #450", "quality":"Class C"})
    assert {row["track_id"]:row["fish_label"] for row in db.events(session_id=sid)} == {
        223:"Fish #2", 450:"Fish #1"}


def test_boolean_is_not_a_reserved_fish_number(tmp_path):
    # SQLite extracts JSON true as integer 1. It must agree with the Python
    # display projection, which treats a boolean as an unnumbered record.
    db = InspectionDatabase(tmp_path / "invalid.sqlite3")
    sid = db.create_session()
    db.upsert_event(sid, {"track_id": 705, "fish_number": True, "quality": "Class A"})
    db.upsert_event(sid, {"track_id": 809, "fish_number": 1, "quality": "Class B"})
    row, = db.events(session_id=sid, track_ids=[705])
    assert row["fish_label"] == "Fish #2"
    assert row["fish_number_source"] == "legacy_session_order"

