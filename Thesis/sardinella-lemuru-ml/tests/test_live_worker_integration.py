"""Drive the real acquisition, quality, status and persistence workers without hardware."""
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
import numpy as np
import pytest

from src.api import app
from src.api.camera import CameraInspectionService
from src.api.database import InspectionDatabase, InspectionSessionContext
from src.api.domain import InspectionState, TrackingConfig
from src.api.live_audit import LiveAudit, grade_audit, live_record, verdict_diagnostics
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.part_types import PartDetection
from src.inference.preprocessing import crop_fish
from src.inference.yolo_fish_detector import FishDetection, YoloFishDetector
from src.inference.yolo_quality_model import YoloQualityModel
from test_candidate_verification import observation


def wait_for(condition, timeout=5.):
    deadline=monotonic()+timeout
    while monotonic()<deadline:
        if condition():
            return
        sleep(.01)
    raise AssertionError("Timed out waiting for live worker transition")


class Source:
    def __init__(self):
        self.position=0
        self.released=False
        self.failures=0

    def read(self):
        sleep(.015)
        if self.failures:
            self.failures-=1
            return False,None
        frame=np.zeros((144,192,3),np.uint8)
        frame[0,0,0]=self.position
        return True,frame

    def release(self):
        self.released=True


class NativeTracker:
    def __init__(self):
        self.resets=0

    def update(self, batch, frame):
        return [[*bbox,807,.96,0,index] for index,bbox in enumerate(batch.xyxy)]

    def reset(self):
        self.resets+=1


@pytest.fixture
def live(monkeypatch,tmp_path):
    monkeypatch.delenv("FISH_STRICT_MODEL_INTEGRITY",raising=False)
    config=TrackingConfig(line_position=.5, line_hysteresis=.008,counting_confidence_threshold=.7)
    state=InspectionState(config)
    detector=YoloFishDetector(None,device="cpu",candidate_config=CandidateVerificationConfig(),conveyor=config)
    detector.model=object()
    detector.class_names=("Fish","Rejected")
    detector._tracker=NativeTracker()
    detector.tracker_backend="simulation"
    def boxes(im,threshold):
        x=int(im[0,0,0])
        if not x:
            return []
        return [FishDetection((x-24,22,x+24,119),.96,source_class_id=0)]
    monkeypatch.setattr(detector,"_detect",boxes)
    quality=YoloQualityModel(None,device="cpu")
    quality.model=object()
    pending,release=Event(),Event()
    samples=[]
    def predict(frame,parents,**kwargs):
        samples.append((int(frame[0,0,0]),kwargs["frame_id"],kwargs["grade_track_ids"]))
        pending.set()
        assert release.wait(10)
        result={}
        for parent in parents:
            if parent.track_id in kwargs["grade_track_ids"]:
                _,bounds=crop_fish(frame,parent.bbox,padding=0)
                result[parent.track_id]=(observation(parent.track_id,"Class B",ready=True),bounds)
        return result
    monkeypatch.setattr(quality,"predict_full_frame",predict)
    monkeypatch.setattr(quality,"finalize_track",lambda _:None)
    monkeypatch.setattr("src.api.live_quality.parent_damage",lambda *args,**kwargs:{})
    db=InspectionDatabase(tmp_path/"records.sqlite3")
    sessions=InspectionSessionContext(db)
    camera=CameraInspectionService(state,detector,quality_model=quality,
        quality_inference_mode="full_frame",quality_interval=1,segmentation_backend="geometry_only",
        camera_profile_path=tmp_path/"camera.yaml")
    captures=[]
    def open_capture(cv):
        captures.append(Source())
        return captures[-1],"replay"
    monkeypatch.setattr(camera,"_open_capture",open_capture)
    monkeypatch.setattr(camera.camera_controls,"initialize_camera_settings",lambda:{"success":True})
    audit=camera.audit=LiveAudit(tmp_path/"logs")
    camera.on_worker_exit=app._close_worker_session
    dispatcher=app._new_event_persistence_dispatcher()
    for key,value in dict(service=camera,model=detector,quality_model=quality,state=state,
            inspection_database=db,inspection_sessions=sessions,live_audit=audit,
            event_persistence_dispatcher=dispatcher,_session_version=0,_prepared_session=None).items():
        monkeypatch.setattr(app,key,value)
    monkeypatch.setattr(app,"_session_metadata",lambda:{"model2_sha256":"synthetic-checkpoint"})
    state.tracking.add_event_listener(app._enqueue_tracking_event)
    state.set_model("ready","detector","test","ready")
    state.set_segmenter("ready","quality","test","ready")
    try:
        yield camera,sessions,captures,pending,release,samples
    finally:
        release.set()
        camera.stop(timeout=None)
        dispatcher.shutdown(timeout=5)
        audit.close()


def test_completed_candidate_publishes_while_paused_and_never_regrades(live, monkeypatch):
    camera, sessions, captures, pending, release, samples = live
    finalized = []
    monkeypatch.setattr(camera.quality_model, "finalize_track", finalized.append)
    client = TestClient(app.app)
    sid = client.post("/api/inspection/start").json()["durable_session"]["session_id"]
    wait_for(lambda: camera.state.inspection_status == "running")
    capture, = captures
    capture.position = 76  # Upstream of the inspection line at 96.
    assert pending.wait(3)
    with camera._processing_lock:
        camera.operator_paused = True
        frame = camera._frame_index
    assert camera.state.tracking.history() == []
    release.set()
    wait_for(lambda: sessions.database.event_exists(sid, 1))
    assert camera._frame_index == frame
    status = client.get("/api/status/live").json()
    track, = status["active_tracks"]
    event, = status["recent_history"]
    assert track["lifecycle"] == "Finalized" and track["grade_locked"]
    assert track["grading_state"] == "Finalized" and track["grade_state"] == "finalized"
    assert event["quality"] == track["quality"] == "Class B"
    assert track["fish_label"] == event["fish_label"] == "Fish #1"
    assert status["latest_event"]["analysis"]["inspection_trigger"] == "final_verdict"
    assert status["counters"]["total"] == status["quality_counters"]["Class B"] == 1
    assert status["detections"][0]["track_id"] == track["track_id"]
    assert app.event_persistence_dispatcher.drain(timeout=5)
    receipt = client.get("/api/status/live").json()["latest_event"]["persistence"]
    assert receipt["state"] == "committed" and receipt["record_persisted"] == receipt["verdict_persisted"]
    for grade in ("Class A","Class B","Class B"):
        response = client.post("/api/status/displayed",params={"session_id":sid,"track_id":1,"grade":grade})
        assert response.status_code == 204
    records = camera.audit.snapshot(sid)["records"]
    assert [r["grade"] for r in records if r["kind"] == "display_acknowledged"] == ["Class B"]
    result, = [r for r in records if r["kind"] == "quality_result"]
    assert result["accepted"] and result["verdict_status"] == "AUTO_GRADED"
    assert result["finalization_blockers"] == [] and result["pending_requirements"] == {}
    assert [r["action"] for r in records if r["kind"] == "inspection_persistence"
            and r["identity"] == 1 and r["persistence_status"] == "committed"] == ["created"]
    camera.operator_paused = False
    for x in (80, 92, 104, 110):
        capture.position = x
        wait_for(lambda: camera.state.tracking.active_tracks()[0]["current_center"][0] == x)
    assert client.post("/api/inspection/stop").json()["stopped"]
    saved, = sessions.database.events(session_id=sid)
    assert saved["quality"] == "Class B" and saved["fish_number"] == 1
    assert saved["analysis"]["inspection_source"]["frame_id"] == samples[0][1]
    trace = saved["analysis"]["quality_trace"]
    assert trace["submitted"] <= trace["worker_started"] <= trace["result_received"] <= trace["grade_locked"]
    assert trace["grade_locked"] <= trace["record_persisted"] <= trace["display_acknowledged"]
    assert trace["line_crossed"] > trace["grade_locked"]
    assert len(samples) == 1 and finalized == [1]


def test_valid_delayed_result_survives_exit_without_reviving_the_track(live):
    import cv2
    camera, sessions, _, pending, release, samples = live
    sid = camera.session_id = sessions.start({})
    frame = np.zeros((144, 192, 3), np.uint8)
    frame[0, 0, 0] = 76
    now = monotonic()
    with ThreadPoolExecutor(max_workers=1) as pool:
        camera._quality_pool = pool
        try:
            camera.process_frame(frame, cv2, captured_at=now - 3)
            assert pending.wait(3)
            camera.process_frame(np.zeros_like(frame), cv2, captured_at=now)
            assert not camera.model.candidate_verification.retained_ids()
            assert not camera.state.tracking.history()
            release.set()
            camera._finish_quality(wait=True)
            assert not camera.state.snapshot()["active_tracks"]
            assert not camera.model.candidate_verification.retained_ids()
            assert camera.state.tracking.latest_event()["quality"] == "Class B"
            camera.process_frame(frame, cv2, captured_at=now + .1)
            camera._finish_quality(wait=True)
        finally:
            release.set()
            camera._quality_pool = None
    assert app.event_persistence_dispatcher.drain(timeout=5)
    assert [s[2] for s in samples] == [{1}, {2}]
    rows = sessions.database.events(session_id=sid)
    assert sorted((row["track_id"], row["fish_number"]) for row in rows) == [(1, 1), (2, 2)]


@pytest.mark.parametrize("sufficient", [True, False])
def test_distance_limit_settles_one_in_time_sample_before_review(live, monkeypatch, sufficient):
    camera, sessions, captures, pending, release, samples = live
    policy = replace(camera._sampling_policy,
        inspection_distance_mm=10., conveyor_speed_mm_s=100.)
    monkeypatch.setattr(type(policy), "read", classmethod(lambda cls: policy))
    camera._sampling_policy = policy
    predict = camera.quality_model.predict_full_frame

    def last_sample(*args, **kwargs):
        rows = predict(*args, **kwargs)
        if sufficient:
            return rows
        # Two assigned regions confirm a fish, but one frame cannot confirm a grade.
        parts = (PartDetection(1, "Head_B", "Head", "Class B", .96, (6, 5, 38, 20)),
                 PartDetection(4, "Body_B", "Body", "Class B", .95, (4, 22, 40, 76)))
        return {key: (observation(key, parts=parts, verdict_reason_code="UG_TEMPORAL_EVIDENCE"), bounds)
                for key, (_, bounds) in rows.items()}

    monkeypatch.setattr(camera.quality_model, "predict_full_frame", last_sample)
    client = TestClient(app.app)
    sid = client.post("/api/inspection/start").json()["durable_session"]["session_id"]
    wait_for(lambda: camera.state.inspection_status == "running")
    capture, = captures
    capture.position = 76
    assert pending.wait(3)
    wait_for(lambda: camera._trails[1].skips["awaiting_last_observation"] > 0)
    assert camera.state.tracking.counters()["total"] == 0
    release.set()
    if sufficient:
        wait_for(lambda: camera.state.tracking.is_grade_locked(1))
    else:
        wait_for(lambda: any(t["grade_state"] == "review_required"
                            for t in camera.state.tracking.active_tracks()))
        assert camera.state.tracking.counters()["total"] == 0
        track, = client.get("/api/status/live").json()["active_tracks"]
        assert track["grading_state"] == "Needs Review"
        assert track["analysis"]["terminal_review"] == "UG_INSPECTION_DISTANCE_EXHAUSTED"
    capture.position = 111
    wait_for(lambda: camera.state.tracking.counters()["total"] == 1)
    assert client.post("/api/inspection/stop").json()["stopped"]
    row, = sessions.database.events(session_id=sid)
    assert row["quality"] == ("Class B" if sufficient else "Ungraded")
    assert len(samples) == 1


def test_blocked_model2_does_not_block_crossing_refresh_or_reset_drain(live):
    camera,sessions,captures,pending,release,samples=live
    client=TestClient(app.app)
    original=client.post("/api/inspection/start").json()
    assert original["started"]
    sid=original["durable_session"]["session_id"]
    wait_for(lambda: camera.state.inspection_status=="running")
    capture,=captures
    capture.position=76
    assert pending.wait(3)
    capture.position=111
    wait_for(lambda: camera.state.tracking.counters()["total"]==1)
    resets=camera.model._tracker.resets
    client.close()
    client=TestClient(app.app)
    current=client.get("/api/status/live").json()
    assert current["durable_session"]["session_id"]==sid
    assert current["quality_counters"]["Ungraded"]==1
    assert current["latest_event"]["fish_label"]=="Fish #1"
    diagnostics = client.get("/api/debug/live.json").json()
    assert diagnostics["session_id"] == sid
    assert diagnostics["counters"]["total"] == diagnostics["quality_counters"]["Ungraded"] == 1
    assert diagnostics["models"]["quality"]["status"] == current["segmenter_status"]
    assert all(r["session_id"] == sid for r in diagnostics["records"])
    assert not client.post("/api/inspection/start").json()["started"]
    assert len(captures)==1 and camera.model._tracker.resets==resets
    assert len(samples)==1 and samples[0][0]==76
    capture.position=0
    with ThreadPoolExecutor(max_workers=1) as pool:
        reset=pool.submit(client.post,"/api/session/reset")
        wait_for(lambda: app._session_version%2)
        assert client.get("/api/status/live").status_code==409
        assert not reset.done()
        release.set()
        response=reset.result(timeout=5)
    assert response.status_code==200
    snapshot=response.json()
    assert snapshot["counters"]["total"]==0 and snapshot["latest_event"] is None
    assert snapshot["active_fish_count"]==0 and snapshot["inspection_status"]=="running"
    fresh=snapshot["durable_session"]["session_id"]
    assert sid!=fresh and sessions.database.session(sid)["ended_at"]
    row,=sessions.database.events(session_id=sid)
    assert row["quality"]=="Class B" and row["fish_number"]==1
    assert row["analysis"]["inspection_source"]["frame_id"]==samples[0][1]
    assert row["analysis"]["live_evidence"]["retired"] is True
    assert sessions.database.events(session_id=fresh)==[]
    assert sessions.record_event_for(sid,"created",{"track_id":201,"quality":"Class A"}) is None
    assert sessions.database.events(session_id=fresh)==[]
    capture.position=77
    wait_for(lambda: len(samples)>1)
    capture.position=114
    wait_for(lambda: camera.state.tracking.counters()["total"]==1)
    assert client.post("/api/inspection/stop").json()["stopped"]
    assert capture.released and camera._quality_pool is None
    assert sessions.database.events(session_id=fresh)[0]["fish_label"]=="Fish #1"
    assert len(sessions.database.events(session_id=sid))==1
    assert all(x[2]=={1} for x in samples)


def test_stopped_reset_reserves_one_id_and_repeated_starts_are_new_sessions(live):
    camera,sessions,captures,_,release,_=live
    release.set()
    client=TestClient(app.app)
    reserved=client.post("/api/session/reset").json()["durable_session"]["session_id"]
    first=client.post("/api/inspection/start").json()
    assert first["durable_session"]["session_id"]==reserved
    wait_for(lambda: camera.state.inspection_status=="running")
    captures[-1].failures=3
    wait_for(lambda: len(captures)==2 and camera.state.inspection_status=="running")
    assert captures[0].released
    assert sessions.session_id==reserved
    assert client.post("/api/inspection/stop").json()["stopped"]
    second=client.post("/api/inspection/start").json()
    assert second["durable_session"]["session_id"]!=reserved and second["counters"]["total"]==0
    assert client.post("/api/inspection/stop").json()["stopped"]
    assert all(c.released for c in captures)
    assert len(sessions.database.export_choices())==2


def test_reset_flushes_delayed_surface_to_original_session(live):
    from test_grade_locking import summary, fish
    camera, sessions, *_ = live
    old = camera.session_id = sessions.start({})
    grade = summary("Class A")
    grade.analysis.update(inspection_source={"type": "live_camera", "frame_id": 3},
                          surface_damage={"status": "pending"})
    camera.state.tracking.update([fish()], (100, 60), grades={1: grade})
    delayed = Future()
    delayed.set_result({1: ({"surface_damage": {"status": "suspected"}}, .1)})
    camera._surface_jobs.append((SimpleNamespace(index=3, generation=camera._quality_generation), delayed))
    response = TestClient(app.app).post("/api/session/reset")
    assert response.status_code == 200 and old != sessions.session_id
    row, = sessions.database.events(session_id=old)
    assert row["analysis"]["surface_damage"]["status"] == "suspected"
    assert not sessions.database.events(session_id=sessions.session_id)


def test_pending_diagnostics_distinguish_model_hold_from_worker_state():
    held = verdict_diagnostics({"verdict_status": "NEEDS_REVIEW", "verdict_reason_code": "UG_TEMPORAL_EVIDENCE",
        "temporal_stability": {"ready": False, "required_region_deficit": {"Head": 1}}},
        confirmed=True, locked=False, recorded=True)
    assert held["inspection_created"] and not held["grade_locked"]
    assert held["finalization_blockers"] == ["UG_TEMPORAL_EVIDENCE"]
    assert held["pending_requirements"] == {"Head": 1}
    waiting = verdict_diagnostics({}, confirmed=False, locked=False, recorded=False, in_flight=True)
    assert waiting["finalization_blockers"] == ["identity_unconfirmed", "quality_in_flight"]


def test_compact_projection_reports_measurements_without_raw_masks():
    mask=[1]*500
    raw={"brightness":{"status":"measured","mean_brightness":64,"mask_metadata":mask},
         "oiliness":{"status":"measured","highlight_fraction_percent":1.5,"binary_mask":mask},
         "surface_damage":{"status":"suspected","locations":[dict(x=1,y=2,width=3,height=4,mask=mask)]},
         "part_results":{"Body":{"present":True,"grade":"Class C","pixels":mask}},
         "decision_audit":{"gate":"insufficient_support","threshold":.6,"threshold_gap":.05},
         "supporting_feature_fusion":{"components":{"color":{"raw_measurements":{"v":.7},
            "measurement_reliable":True,"applied_weight":.1}}},
         "verdict_reason_code":"UG_LOW_GRADE_SUPPORT","provisional_grade":"Class C","provisional_score":.55}
    slim=live_record({"fish_number":1,"analysis":raw})["analysis"]
    assert slim["brightness"]["mean_brightness"]==64 and "mask_metadata" not in slim["brightness"]
    assert slim["oiliness"]["highlight_fraction_percent"]==1.5 and "binary_mask" not in slim["oiliness"]
    assert "mask" not in slim["surface_damage"]["locations"][0]
    assert slim["part_results"]["Body"]=={"present":True,"grade":"Class C"}
    assert grade_audit(raw)["failed_gates"]==["UG_LOW_GRADE_SUPPORT","insufficient_support"]
    assert grade_audit(raw)["features"]["color"]["measurement_available"] is True
    assert raw["brightness"]["mask_metadata"] is mask


def test_monotonic_time_stops_during_camera_interruption_and_reset(monkeypatch):
    tick=[10.]
    monkeypatch.setattr("src.api.domain.monotonic",lambda:tick[0])
    s=InspectionState()
    assert s.begin_start()
    s.mark_running()
    tick[0]+=20
    s.camera_gap("simulated")
    tick[0]+=10
    assert s.snapshot()["session_capture_seconds"]==20
    s.mark_running()
    tick[0]+=2
    assert s.snapshot()["session_capture_seconds"]==22
    s.reset_session()
    tick[0]+=3
    s.mark_stopped()
    tick[0]+=30
    assert s.snapshot()["session_capture_seconds"]==3

