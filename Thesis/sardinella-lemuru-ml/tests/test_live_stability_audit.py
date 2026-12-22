"""Deterministic conveyor traces and integration checks. No production history or camera."""
from concurrent.futures import Future
import csv
import io
import json
from types import SimpleNamespace
import zipfile

from fastapi.testclient import TestClient
import numpy as np
from openpyxl import load_workbook
import pytest

from src.api import app
from src.api.camera import CameraInspectionService
from src.api.database import InspectionDatabase, InspectionSessionContext
from src.api.domain import Detection, InspectionState, TrackingConfig, TrackingManager, QualitySummary
from src.api.live_audit import live_record
from src.inference.candidate_verification import CandidateFishIdentities, CandidateVerificationConfig
from src.inference.yolo_fish_detector import YoloFishDetector, FishDetection
from src.inference.fish_detector import _default_tracker_factory


class Belt:
    def __init__(self, direction="left_to_right", *, roi=(0., 0., 1., 1.)):
        self.horizontal = direction in ("top_to_bottom", "bottom_to_top")
        self.reverse = direction in ("right_to_left", "bottom_to_top")
        self.config = TrackingConfig(line_position=.5, counting_confidence_threshold=.7, line_hysteresis=.008,
                         line_orientation="horizontal" if self.horizontal else "vertical", conveyor_direction=direction)
        self.counter = TrackingManager(self.config)
        self.verifier = CandidateFishIdentities(CandidateVerificationConfig(roi=roi), self.config)

    def frame(self, timestamp, *observations, parts=0, continuous=False):
        rows = []
        for pos, lane, native in observations:
            x, y = (640-pos if self.reverse else pos), lane
            box = (x-32, y-120, x+32, y+120)
            if self.horizontal:
                box = (box[1], box[0], box[3], box[2])
            rows.append(Detection(0, "Fish", .94, box, native, model1_label="Fish", native_track_id=native))
        self.verifier.capture_continuity(continuous)
        observed = self.verifier.observe(rows, (640, 640), minimum_confidence=.5, timestamp=timestamp)
        for row in observed:
            if parts: self.verifier.corroborate(row.track_id, anatomical_regions=parts)
        published = self.verifier.publish(observed)
        events = self.counter.update(published, (640,640), timestamp=timestamp,
                                     retained_track_ids=self.verifier.retained_ids())
        assert sum(self.counter.quality_counters().values()) == self.counter.counters()["total"]
        return events

    def history(self):
        return self.counter.archive_history()


def test_historical_shape_stationary_at_line_rotating_ids_sixty_seconds():
    belt = Belt()
    for i in range(601):
        # Tall, nearly identical boxes and fresh native IDs, centered on the line.
        belt.frame(i/10, (320 + (i%3-1)*1.3, 310 + i%2, 500+i//4), parts=2)
    assert not belt.history()
    assert len(belt.verifier.retained_ids()) == 1
    assert belt.counter.active_tracks()[0]["fish_label"] == "Analyzing"


@pytest.mark.parametrize("direction", ["left_to_right","right_to_left","top_to_bottom","bottom_to_top"])
@pytest.mark.parametrize("positions", [[260,284,320,320,317,323,326,319,280,345], [277,362], list(range(260,346))])
def test_once_across_fast_slow_stop_and_jitter(direction, positions):
    belt = Belt(direction)
    for i,x in enumerate(positions): belt.frame(i*.09, (x,250,915))
    event, = belt.history()
    assert event["fish_number"] == 1 and event["fish_label"] == "Fish #1"
    assert event["track_id"] != 915 and event["analysis"]["track_stability"]["native_track_id"] == 915
    assert event["analysis"]["inspection_audit"]["primary"] == "UG_NO_GRADING_EVIDENCE"
    assert belt.counter.quality_counters()["Ungraded"] == 1


def test_wrong_way_start_downstream_roi_transient_and_empty_five_minutes():
    belt = Belt(roi=(.1,.25,.9,.75))
    for i in range(3001):
        belt.frame(i*.1)
    for i,x in enumerate([365,348,324,310,288]):
        belt.frame(301+i*.1,(x,265,35),(640-x,145,47),parts=2)
    belt.frame(305,(290,300,985))
    belt.frame(305.1)
    belt.frame(307,(362,300,985))
    assert not belt.history()


def test_occlusion_swapped_native_recovery_and_different_following_fish():
    belt = Belt()
    for t,x,key in [(0,285,12),(.1,304,12),(.2,None,12),(.3,328,88),(.4,338,88),(.6,340,99)]:
        belt.frame(t,*([(x,230,key)] if x else []),parts=2)
    assert len(belt.history()) == 1
    belt.frame(.7,(354,230,99),(265,230,509),parts=2)
    belt.frame(.8,(385,230,99),(299,230,509),parts=2)
    belt.frame(.9,(402,230,99),(351,230,509),parts=2)
    assert sorted(x["fish_number"] for x in belt.history()) == [1,2]


def test_overlapping_and_simultaneous_lanes():
    belt = Belt()
    for i,x in enumerate([258,280,305,345]):
        belt.frame(.1*i, (x,200,12), (x+1,265,13), (x,490,17))
    assert len({x["track_id"] for x in belt.history()}) == 3
    assert {x["fish_number"] for x in belt.history()} == {1,2,3}


def test_continuous_slow_inference_versus_long_camera_outage_and_stale_clock():
    belt=Belt()
    belt.frame(1,(281,282,1),parts=2)
    belt.frame(1.1,(306,282,1),parts=2)
    belt.frame(1.05,(370,282,1),parts=2)
    assert not belt.history()
    belt.frame(2.85,(329,282,1),parts=2,continuous=True)
    assert len(belt.history())==1
    belt.frame(5.25,(287,282,1),parts=2)
    belt.frame(5.45,(340,282,1),parts=2)
    assert len(belt.history())==2


def test_quality_generation_gap_reset_and_old_delivery():
    state=InspectionState()
    service=CameraInspectionService(state, SimpleNamespace())
    state.begin_start()
    state.mark_running()
    generation=service._quality_generation
    state.camera_gap("simulated interruption")
    assert generation==service._quality_generation
    service.reset_session()
    assert service._quality_generation!=generation
    completed=Future()
    completed.set_result([object()])  # Would fail unpacking if applied.
    service._pending_quality=(SimpleNamespace(generation=generation,context=SimpleNamespace(diagnostics=lambda:{})),completed)
    service._finish_quality()
    assert not service._track_grades and not state.tracking.archive_history()


def test_actual_lap_tracker_is_retained_and_backend_refresh_does_not_mutate(monkeypatch):
    import lap
    assert callable(lap.lapjv)
    belt=Belt()
    detector=YoloFishDetector(None,device="cpu",candidate_config=CandidateVerificationConfig(),conveyor=belt.config)
    detector.tracker_backend="ByteTrack"
    tracker=detector._tracker=_default_tracker_factory("bytetrack.yaml")
    detector.class_names=("Fish","Rejected")
    image=np.zeros((640,640,3),np.uint8)
    ids=set()
    for i in range(8):
        detector._detect=lambda im,t: [FishDetection((260+i*3,140,324+i*3,380),.98)]
        rows=detector.predict(image,timestamp=i*.1)
        ids.update(d.track_id for d in rows)
        assert detector._tracker is tracker
    assert len(ids)==1 and type(tracker).__name__=="BYTETracker"


def test_late_evidence_upgrades_once_duplicate_persistence_and_locked_final(tmp_path):
    db=InspectionDatabase(tmp_path/"history.sqlite3")
    sid=db.create_session()
    belt=Belt()
    belt.counter.add_event_listener(lambda action,event: db.upsert_event(sid,event))
    belt.frame(0,(275,310,917))
    belt.frame(.3,(354,310,917))
    before,=belt.history()
    def evidence(grade):
        return QualitySummary(before["track_id"],grade,.95,(),{},
             {"temporal_stability":{"ready":True},"verdict_status":"AUTO_GRADED","final_grade":grade})
    assert belt.counter.accept_evidence(evidence("Class B"))
    assert not belt.counter.accept_evidence(evidence("Rejected"))
    after,=belt.history()
    db.upsert_event(sid,after)
    db.upsert_event(sid,before)
    saved,=db.events(session_id=sid)
    assert saved["quality"]==after["quality"]=="Class B" and saved["fish_number"]==1
    assert belt.counter.quality_counters()["Class B"]==1 and belt.counter.quality_counters()["Ungraded"]==0
    assert live_record(after)["grading_state"]=="Finalized"


def test_scope_consistency_and_nonempty_exports(tmp_path,monkeypatch):
    db=InspectionDatabase(tmp_path/"history.sqlite3")
    sessions=InspectionSessionContext(db)
    monkeypatch.setattr(app,"inspection_database",db)
    monkeypatch.setattr(app,"inspection_sessions",sessions)
    client=TestClient(app.app)
    first=db.create_session({"model2_sha256":"recorded"})
    belt=Belt()
    belt.frame(0,(270,250,385))
    belt.frame(.2,(330,250,385))
    event,=belt.history()
    db.upsert_event(first,event)
    db.end_session(first)
    second=sessions.start({"model2_sha256":"new"})
    for route in ("/api/export","/api/export/research"):
        args={"fields":["fish_id"]} if route=="/api/export" else {}
        assert client.post(route,json=args).status_code==422
    assert client.get("/api/export/sessions").json()["latest_completed_id"]==first
    db.upsert_event(second,event)
    db.upsert_event(second,event)
    assert client.get("/api/history?compact=true").json()["items"][0]["fish_number"]==1
    ids=[second,first,second]
    csv_response=client.post("/api/export",json={"session_ids":ids,"format":"csv","fields":["fish_id"]})
    assert csv_response.status_code==200, csv_response.text[:400]
    rows=list(csv.DictReader(io.StringIO(csv_response.content.decode("utf-8-sig"))))
    assert len(rows)==2 and {row["Session ID"] for row in rows}==set(ids)
    assert {row["Model 2 SHA-256"] for row in rows}=={"new","recorded"}
    book=client.post("/api/export",json={"session_ids":ids,"format":"xlsx","fields":["fish_id"]})
    wb=load_workbook(io.BytesIO(book.content),read_only=True)
    assert len(list(wb["Fish Inspections"].values))==3
    assert {r[1] for r in list(wb["Row Session Mapping"].values)[1:]}==set(ids)
    for detail in ("summary","full"):
        response=client.post("/api/export/research",json={"session_ids":ids,"detail":detail})
        assert response.status_code==200,response.text[:300]
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            rows=list(csv.DictReader(io.StringIO(z.read("summary/fish.csv").decode("utf-8-sig"))))
            assert len(rows)==2 and all(row["fish_number"]=="1" for row in rows)
            assert {s["session_id"] for s in json.loads(z.read("provenance/sessions.json"))}==set(ids)
    empty=db.create_session()
    db.end_session(empty)
    assert client.post("/api/export",json={"range":"latest_completed","fields":["fish_id"]}).status_code==422


def test_stale_checkout_overrides_are_rejected(tmp_path):
    for name in ("models/old.pt","data/inspection_history.sqlite3"):
        with pytest.raises(ValueError,match="cross-repository"):
            app._workspace_override(str(tmp_path/"Tamban_Thesis_Main_Repository"/name))
    assert app._workspace_override(str(tmp_path/"portable.sqlite3"))

