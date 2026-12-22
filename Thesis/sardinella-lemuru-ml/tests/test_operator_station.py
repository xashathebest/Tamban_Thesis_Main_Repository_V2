"""Station regressions use temporary databases and no physical camera."""
from __future__ import annotations

import importlib
from threading import RLock
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from src.api import operator_api, operator_camera, operator_records
from src.api.database import InspectionDatabase


@pytest.fixture
def records(tmp_path):
    db = InspectionDatabase(tmp_path / "history.db")
    for sid, source, grade in (("one", "camera", "Rejected"), ("two", "image", "Ungraded")):
        db.create_session({"model1_path": f"/weights/{sid}.pt", "model2_path": "quality.pt",
                           "started_at": "2026-03-01T08:00:00Z"}, session_id=sid)
        db.checkpoint_session_activity(sid, 60)
        event = {"track_id": 8, "quality": grade, "timestamp": "2026-03-01T08:00:30Z",
                 "processing_time_ms": 40, "final_confidence": .4 if sid == "two" else .9,
                 "analysis": {"final_grade": grade, "inspection_source": {"type": source},
                              "defects": ["crack", "crack"] if sid == "one" else [],
                              "reason_codes": ["head_absent" if sid == "one" else "low_evidence"],
                              "inspection_evidence": {"utilization": {"color": {"applied": True}}}}}
        db.upsert_event(sid, event)
        db.upsert_event(sid, event)
        db.end_session(sid, ended_at="2026-03-01T08:01:00Z")
    return db


def page(db, **filters):
    return db.events_page(session_id=None, range_name="all", start_date=None, end_date=None, page=1,
                          page_size=25, search=None, grade=None, feature=None, min_confidence=None, **filters)


def test_filter_counts_and_evidence_use_each_session_track_once(records):
    report = records.dashboard_analytics()
    assert report["kpis"]["total_inspected"] == 2
    assert report["kpis"]["accepted_count"] == 0
    assert report["kpis"]["rejected_count"] == report["kpis"]["ungraded_count"] == 1
    assert report["performance"]["fish_per_minute"] == 1
    assert report["performance"]["average_fish_processing_time_ms"] == 40
    assert report["defects"] == {"crack": 1}
    assert report["rejection_reasons"] == {"head_absent": 1}
    assert report["source_counts"] == {"image": 1, "camera": 1}
    assert report["features_used"] == {"color": 2}
    assert records.dashboard_analytics(source="image", model_pair="two.pt + quality.pt")["kpis"]["total_inspected"] == 1
    assert page(records, source="camera", defect="crack", model_pair="one.pt + quality.pt")[1] == 1
    assert page(records, source="image", defect="crack")[1] == 0
    assert page(records, review="low")[0][0]["session_id"] == "two"
    assert operator_records.defects({"defects": "unknown"}) == set()


def test_metadata_notes_and_manual_provenance_survive_reopening(records):
    api = FastAPI()
    api.include_router(operator_api.routes(records, SimpleNamespace(presentation={})))
    client = TestClient(api)
    assert client.put("/api/sessions/two/operator", json={"name": "Lot 1", "batch": "B7"}).is_success
    assert client.put("/api/sessions/two/notes/8", json={"notes": "Recheck", "flagged": True,
                                                           "reviewer": "A"}).is_success
    assert client.put("/api/sessions/two/notes/9", json={"flagged": True}).status_code == 404
    assert client.put("/api/sessions/two/notes/8", json={"flagged": True, "quality": "Class A"}).status_code == 422
    assert client.put("/api/operator/display", json={"mask_opacity": 1.2}).status_code == 422
    assert client.get("/api/operator/facets").json()["defects"] == {"crack": 1}
    records.apply_manual_review("two", 8, "Class A", reviewer="B")
    db = InspectionDatabase(records.path)
    assert db.session("two")["operator"]["name"] == "Lot 1"
    flagged, count = page(db, review="flagged")
    assert count == 1 and flagged[0]["operator_note"]["notes"] == "Recheck"
    assert flagged[0]["quality"] == "Ungraded" and flagged[0]["manual_grade"] == "Class A"
    assert page(db, review="verified")[1] == 1
    assert page(db, review="ungraded")[1] == 0
    assert db.review_audit("two", 8)[0]["reviewer"] == "B"


def test_compound_selection_and_filter_exports(records, monkeypatch):
    api = importlib.import_module("src.api.app")
    monkeypatch.setattr(api, "inspection_database", records)
    rows = api._export_records({"records": [["one", 8], ["two", 8], ["one", 8]]}, [], None)
    assert sorted(r["session_id"] for r in rows) == ["one", "two"]
    rows = api._export_records({"range": "all", "filters": {"defect": "crack"}}, [], None)
    assert [r["session_id"] for r in rows] == ["one"]
    with pytest.raises(HTTPException, match=".*") as error:
        api._export_records({"records": [["two", 99]]}, [], None)
    assert error.value.status_code == 404


def test_switch_releases_before_open_and_rejects_active_or_stale_device(monkeypatch):
    api = importlib.import_module("src.api.app")
    actions = []
    service = SimpleNamespace(camera_index=3, orientation=0, capture_mode=None,
                              has_live_worker=lambda: False, camera_status=lambda: {},
                              set_camera_index=lambda n: actions.append(("select", n)))
    catalog = {"backend": "dshow", "devices": [{"index": 3, "name": "First"},
               {"index": 7, "name": "Second", "modes": [[1280, 720, 30]]}]}
    monkeypatch.setattr(api, "service", service)
    monkeypatch.setattr(api, "_selected_camera_name", None)
    monkeypatch.setattr(api, "_camera_catalog", catalog)
    monkeypatch.setattr(api, "_persist_camera_index", lambda n: None)
    monkeypatch.setattr(api, "_release_test", lambda: actions.append("release"))
    assert api._select_camera({"device_index": 7, "name": "Second", "mode": [1280, 720, 30]})["changed"]
    assert actions == ["release", ("select", 7)]
    for change, status in (({"name": "Reordered"}, 409), ({"mode": [3840, 2160, 60]}, 422)):
        with pytest.raises(HTTPException) as exc:
            api._select_camera({"device_index": 7, **change})
        assert exc.value.status_code == status
    service.has_live_worker = lambda: True
    before = list(actions)
    with pytest.raises(HTTPException) as exc:
        api._select_camera({"device_index": 3})
    assert exc.value.status_code == 409 and actions == before


def test_disconnect_releases_preview_and_drops_last_frame():
    frames = iter([(True, np.zeros((8, 12, 3), dtype=np.uint8)), (False, None)])
    released = []
    capture = SimpleNamespace(read=lambda: next(frames), release=lambda: released.append(True))
    test = operator_camera.CameraTest()
    test.start(SimpleNamespace(_open_capture=lambda _: (capture, {}), orientation=90))
    test.worker.join(2)
    assert "Reconnect" in test.error and released == [True] and test.frame is None
    assert not test.active


def test_busy_camera_and_declined_capture_mode():
    test = operator_camera.CameraTest()
    test.start(SimpleNamespace(_open_capture=lambda _: (None, {})))
    test.worker.join(2)
    assert "permissions" in test.error and not test.active
    capture = SimpleNamespace(set=lambda k, v: True, get=lambda k: 0)
    with pytest.raises(ValueError, match="declined"):
        operator_camera.set_format(capture, cv2, [1280, 720, 30])


def test_pause_retains_identity_and_drops_frames_from_the_break(monkeypatch):
    api = importlib.import_module("src.api.app")
    events, counted = [], {8}
    service = SimpleNamespace(_processing_lock=RLock(), has_live_worker=lambda: True, session_id="one",
                              operator_paused=False, _latest_frames=[1], counted=counted)
    monkeypatch.setattr(api, "service", service)
    monkeypatch.setattr(api, "state", SimpleNamespace(inspection_status="running"))
    monkeypatch.setattr(api, "get_live_status", lambda: {"paused": service.operator_paused})
    monkeypatch.setattr(api, "inspection_sessions", SimpleNamespace(observe_activity=lambda v, force: events.append(v)))
    monkeypatch.setattr(api, "live_audit", SimpleNamespace(emit=lambda *args: None))
    assert api.pause_inspection()["paused"] and not service._latest_frames
    api.pause_inspection()
    service._latest_frames.append(2)
    assert not api.resume_inspection()["paused"]
    assert service.resume_after > 0 and service._latest_frames == []
    assert events == [False, True] and service.session_id == "one" and service.counted is counted

