"""Paced virtual capture. Use from the application directory. Never opens a physical camera."""
import os, sys, time, json, csv, sqlite3
from pathlib import Path
import cv2
import asyncio
from threading import Event, Thread
from collections import Counter
import psutil
from starlette.requests import Request
from fastapi.testclient import TestClient
sys.path.insert(0, str(Path.cwd()))
out = Path(__file__).resolve().parent
tag = sys.argv[2] if len(sys.argv)>2 else "paced"
temp = Path("tmp")/("phase2-"+tag)
temp.mkdir(parents=True, exist_ok=False)
os.environ['FISH_PAUSE_ANNOTATION_AUTOTRAIN']='1'
os.environ['FISH_REQUIRE_BYTETRACK']='1'
os.environ['FISH_STRICT_MODEL_INTEGRITY']='1' 
os.environ["FISH_INSPECTION_DB_PATH"] = str(temp/"paced.sqlite3")
os.environ["FISH_RUNTIME_TELEMETRY"] = "1"
import src.api.app as app
from src.api.runtime_diagnostics import RuntimeDiagnostics
service, state = app.service, app.state
app.inspection_database.initialize()
assert service.prepare_models(), state.snapshot()["message"]
print(app.model.tracker_backend,app.quality_model.active_model_id,service.raw_preview.enabled,flush=True)
files=sorted(Path("../../NEW  DATASET/BESTCASE/video").glob("*.mp4"))
path=max(files,key=lambda x:x.stat().st_size)
class Source:
    def __init__(self):
        self.video=cv2.VideoCapture(str(path))
        self.count=int(self.video.get(7))
        self.offset=max(0,int(.42*self.count)-300)
        self.video.set(1,self.offset)
        self.i=0
        self.loop=0
        self.t=time.monotonic()
        self.fail=False
    def read(self):
        self.t=max(self.t+1/30,time.monotonic())
        time.sleep(max(0,self.t-time.monotonic()))
        if self.fail:
            self.fail=False
            return False,None
        if self.video.get(1)>=self.count-1:
            self.video.set(1,self.offset)
            self.loop+=1
        self.frame_number=int(self.video.get(1))
        t=time.monotonic()
        ok,frame=self.video.read()
        service._runtime_metrics.record_latency("read_decode",time.monotonic()-t)
        assert ok
        t=time.monotonic()
        frame=cv2.resize(frame,(640,360),interpolation=cv2.INTER_AREA)
        service._runtime_metrics.record_latency("resize",time.monotonic()-t)
        self.i+=1
        return True,frame
    def release(self): self.video.release()
source=Source()
from telemetry import Monitor
runtime=Monitor(temp)
runtime.install(app, source)
kinds=Counter()
errors=[]
emit=app.live_audit.emit
def record(session,kind,**fields):
    kinds[kind]+=1
    if "error" in kind or "failure" in kind: errors.append([kind,str(fields)[:512]])
    return emit(session,kind,**fields)
app.live_audit.emit=record
monitor_stop=Event()
monitor=Thread(target=app._session_activity_monitor,args=(monitor_stop,),daemon=True)
monitor.start()
service._open_capture=lambda cv:(source,"replay")
service.camera_controls.initialize_camera_settings=lambda:{"success":True}
client=TestClient(app.app)
preview=service.raw_preview
preview.subscribe()
status=client.post("/api/inspection/start")
assert status.status_code==200 and status.json()["started"],status.text[:200]
sid=app.inspection_sessions.session_id
native=app.model._tracker
assert service._quality_pool is not None
service._runtime_metrics=runtime
next_sample=0
raw,annotated=-1,-1
done=Event()
async def consume():
    request=Request({"type":"http","client":("127.0.0.1",1234),"headers":[]})
    while not done.is_set():
        feed=app._mjpeg_frames(request)
        try:
            for _ in range(50):
                t=time.monotonic()
                part=await asyncio.wait_for(anext(feed),timeout=15)
                runtime.record_latency("mjpeg_interarrival",time.monotonic()-t)
                assert part.startswith(b"--frame") and b"image/jpeg" in part
                runtime.record_call("mjpeg_received")
                if done.is_set(): return
        finally:
            await feed.aclose()
def consume_recorded():
    try:
        asyncio.run(consume())
    except Exception as e:
        errors.append(["stream failure",str(e)])
        raise
consumer=Thread(target=consume_recorded)
consumer.start()
started=time.monotonic()
last_poll=-1
recovered=False
refresh=False
rows=[]
seen={}
duration=float(sys.argv[1]) if len(sys.argv)>1 else 45
progress=0
proc=psutil.Process()
samples=[]
start_model_ids=(id(app.model.model),id(app.quality_model.model))
data={}
first_window=min(duration,1800)
saved_half=False
try:
    while (elapsed:=time.monotonic()-started)<duration:
        if elapsed>=next_sample:
            runtime.sample(app,elapsed)
            next_sample+=5
        if elapsed >= progress:
            status=service._latest_frames.snapshot()
            samples.append([round(elapsed,2),status["captured_frames"],status["processed_frames"],status["dropped_frames"],
                            state.tracking.counters()["total"],round(proc.memory_info().rss/2**20,2),kinds.get("quality_result",0)])
            with (out/(tag+"_progress.csv")).open("w",newline="") as f:
                w=csv.writer(f)
                w.writerow(["seconds","captured","taken","dropped","completed","rss_mib","quality_results"])
                w.writerows(samples)
            progress+=30
        if duration>1800 and elapsed>=1800 and not saved_half:
            # Consistent read transaction while capture and grading continue.
            # The snapshot can lag queued work. Compare its row count with the
            # live counters and disclose any pending writes.
            saved_half=True
            snapshot=dict(seconds=elapsed,queue=service._latest_frames.snapshot(),
                          counters=state.tracking.counters(), quality=state.tracking.quality_counters(),
                          pending=app._event_persistence_snapshot(), sid=sid,
                          runtime=runtime.snapshot(),audit_events=dict(kinds))
            with sqlite3.connect((temp/"paced.sqlite3").resolve().as_uri()+"?mode=ro",uri=True) as db:
                with sqlite3.connect(temp/"first1800.sqlite3") as dest:
                    db.backup(dest)
                    snapshot["saved"]=dest.execute("select count(*) from fish_inspections").fetchone()[0]
            (out/(tag+"_first1800.json")).write_text(json.dumps(snapshot,indent=2))
        if elapsed>=first_window*.33 and not recovered:
            source.fail=True
            recovered=True
        if elapsed>=first_window*.67 and not refresh:
            preview.unsubscribe()
            client.close()
            client=TestClient(app.app)
            preview.subscribe()
            refresh=True
        frame,version=preview.frame()
        if frame and version!=raw:
            raw=version
            runtime.record_call("raw_preview_received")
        frame,version=state.frame()
        if frame and version!=annotated:
            annotated=version
            runtime.record_call("annotated_received")
        if elapsed-last_poll>=.45:
            last_poll=elapsed
            t=time.monotonic()
            response=client.get("/api/status/live")
            runtime.record_latency("status_http_testclient",time.monotonic()-t)
            assert response.status_code==200,response.text[:200]
            data=response.json()
            assert data["inspection_status"]!="errored",data["message"]
            assert data["counters"]["total"]==sum(data["quality_counters"].values())
            assert app.inspection_sessions.session_id==sid and native is app.model._tracker
            assert start_model_ids==(id(app.model.model),id(app.quality_model.model))
            rows.append([round(elapsed,2),source.i,service._frame_index,data["counters"]["total"],
                         data["active_fish_count"],len(response.content),data["segmenter_status"]])
            for key,g in service._track_grades.copy().items():
                a=g.analysis
                fusion=a.get("supporting_feature_fusion") or {}
                seen[key]=[key,g.quality or "Ungraded",a.get("verdict_reason_code"),a.get("observation_count"),
                           a.get("grading_evidence_mode"),json.dumps({k:v.get("applied_weight") for k,v in fusion.get("components",{}).items()}),
                           json.dumps({k:v.get("exclusion_reason") for k,v in fusion.get("components",{}).items()})]
        time.sleep(.004)
finally:
    seconds=time.monotonic()-started
    done.set()
    consumer.join(7)
    queue=service._latest_frames.snapshot()
    perf=runtime.snapshot()
    preview.unsubscribe()
    monitor_stop.set()
    monitor.join(3)
    runtime.sample(app,seconds)
    service.stop(timeout=None)
    app._close_durable_session("replay",timeout=None)
    db_rows=app.inspection_database.events(session_id=sid)
    with (out/(tag+"_events.csv")).open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["operator_number","identity","quality","reason","observations","provisional","provisional_support",
                    "regions","missing","source","decision_ms","applied","exclusions"])
        for row in db_rows:
            a=row["analysis"]
            audit=a.get("inspection_audit",{})
            features=audit.get("features",{})
            w.writerow([row.get("fish_number"),row["track_id"],row.get("quality"),audit.get("primary"),audit.get("model2_observations"),
                        audit.get("provisional_grade"),audit.get("provisional_score"),audit.get("observed_regions"),
                        audit.get("missing_required_regions"),a.get("verdict_source"),(a.get("conveyor_timing") or {}).get("first_detection_to_decision_ms"),
                        json.dumps({k:v.get("applied_weight") for k,v in features.items()}),
                        json.dumps({k:v.get("exclusion_reason") for k,v in features.items()})])
    diag=app.live_audit.snapshot(sid)
    runtime.close()
    app.live_audit.close()
    client.close()
    print(rows[-1:] or "no samples",flush=True)
    print("diagnostics",list(diag),flush=True)
    print("status sections",sorted([(len(json.dumps(v)),k) for k,v in data.items()],reverse=True)[:9],flush=True)
result=dict(session_id=sid,offset=source.offset,frames=source.count,source=path.name,seconds=seconds,queue=queue,performance=perf,
            backend=app.model.tracker_backend,model2=app.quality_model.active_model_id,
            saved=len(db_rows),counts=state.tracking.counters(),quality=state.tracking.quality_counters(),
            errors=errors,audit_events=kinds,diagnostic_drops=diag.get("dropped_log_entries"),timing_window=600)
(out/(tag+".json")).write_text(json.dumps(result,indent=2))
for name,columns,table in [(tag,"seconds source processed total active status_bytes segmenter",rows),
                           (tag+"_samples","identity latest_grade reason observations mode applied excluded",seen.values())]:
    with (out/(name+".csv")).open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(columns.split())
        w.writerows(table)
print(result["quality"],perf.get("counters"),flush=True)
assert len(db_rows)==state.tracking.counters()["total"]
assert {r["fish_number"] for r in db_rows}==set(range(1,len(db_rows)+1))
assert len({r["track_id"] for r in db_rows})==len(db_rows)
assert Counter(r.get("quality") or "Ungraded" for r in db_rows)==Counter(state.tracking.quality_counters())
assert recovered and refresh and kinds["camera_recovered"]>=1
assert not result["errors"] and all(row[-1]!="error" for row in rows)

