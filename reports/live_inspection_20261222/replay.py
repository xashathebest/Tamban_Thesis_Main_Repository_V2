"""Run from the application directory with a CUDA Python. No webcam or production DB."""
import sys,os,json,hashlib,tempfile,time,threading,statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
out=Path(__file__).resolve().parent
sys.path.insert(0,str(Path.cwd()))
temp=tempfile.TemporaryDirectory()
os.environ['FISH_INSPECTION_DB_PATH']=str(Path(temp.name)/'isolated.sqlite3')
os.environ['SEGMENTATION_BACKEND']='mobilesam_experimental'
os.environ['FISH_RUNTIME_TELEMETRY']='1'
import cv2,torch,psutil
variant = sys.argv[2] if len(sys.argv)>2 else 'production'
paced = variant.startswith("paced_")
fixed = variant.startswith("fixed_")
variant = variant.removeprefix("paced_").removeprefix("fixed_")
if variant == "baseline":
    from baseline_modules import install
    install(Path(temp.name)/"baseline")
from src.api import app
s,state=app.service,app.state
app.inspection_database.initialize()
start=time.monotonic()
assert s.prepare_models(), state.snapshot()['message']
assert app.INSPECTION_DATABASE_PATH.parent == Path(temp.name).resolve()
if variant == 'model1_fp16':
    from ultralytics import YOLO
    s.model.model = YOLO(str(s.model.model_path)).to(s.model.device)
    s.model.fp16 = True
elif variant == 'model2_amp':
    s.quality_model.adapter.fp16 = True
elif variant == 'model2_832':
    transform = s.quality_model.adapter.model.transform
    transform.min_size, transform.max_size = (832,), 832
elif variant not in ('production', 'inline', 'baseline'):
    raise ValueError(variant)
if variant == 'inline':
    import src.api.camera as camera
    constructor = camera.QualityBatch
    def inline(*args, **kwargs):
        return constructor(*args, **{**kwargs, "defer_surface":False})
    camera.QualityBatch = inline
print('prepared',s.model.tracker_backend,s.quality_model.active_model_id,s.quality_model.device,s.segmentation_backend,flush=True)
warmup=time.monotonic()-start
path=Path('../../NEW  DATASET/BESTCASE/video/WIN_20261105_13_28_18_Pro.mp4')
cap=cv2.VideoCapture(str(path))
cap.set(1,int(.42*cap.get(7))-45)
frames=[]
for i in range(64 if paced else 16):
    ok,im=cap.read()
    assert ok
    frames.append(cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA))
    cap.grab()
    cap.grab()
cap.release()
s.process_frame(frames[0],cv2,captured_at=time.monotonic()-10)
s.reset_session()
if fixed:
    # Isolate scheduling feedback from throughput. Use identical latency inputs
    # from the archived session for both versions, never alter grading gates.
    measured = json.loads((out/'session.json').read_text())['per_record_ms']
    sam = s._sam_schedule
    record = sam.record
    sam.record = lambda ms: record(measured['segmentation_ms']['p50'])
    sam.clock = lambda: ((s._frame_index + 1) // 2) * 1.5
sid=s.session_id=app.inspection_sessions.start({})
created=Counter()
state.tracking.add_event_listener(lambda action,row: created.update([row['track_id']]) if action=='created' else None)
starts={}
tracks=[]
calls=[]
backends=[]
observations=[]
done={}
def verdict(action,row):
    if row["quality"] in ("Class A","Class B","Class C","Rejected"):
        trail=row["analysis"].get("live_evidence",{})
        first=trail.get("first_detection_monotonic",row["analysis"]["track_stability"]["first_seen_monotonic"])
        done.setdefault(row["track_id"], round(time.monotonic()-first,4))
state.tracking.add_event_listener(verdict)
orig=s.quality_model.predict_full_frame
def profile(*args,**kw):
    calls.append([kw['frame_id'],sorted(kw['grade_track_ids'])])
    backends.append(kw["mask_context"].backend)
    results = orig(*args,**kw)
    for key,(obs,_) in sorted(results.items()):
        a=obs.analysis
        ff=a.get("supporting_feature_fusion") or {}
        observations.append(dict(frame=kw["frame_id"], identity=key,
            quality=obs.quality, support=obs.quality_confidence, reason=a.get("verdict_reason_code"),
            head=(a.get("head_integrity") or {}).get("classification"),
            assignment=((a.get("quality_inference") or {}).get("association") or {}).get("status"),
            weights={key:value.get("applied_weight") for key,value in (ff.get("components") or {}).items()}))
    return results
s.quality_model.predict_full_frame=profile
samples=[]
stop=threading.Event()
def watch():
    proc=psutil.Process()
    proc.cpu_percent()
    while not stop.wait(.2):
        try: gpu=torch.cuda.utilization()
        except Exception: gpu=None
        samples.append((proc.cpu_percent(),gpu))
watcher=threading.Thread(target=watch,daemon=True)
watcher.start()
if torch.cuda.is_available(): torch.cuda.reset_peak_memory_stats()
start=time.monotonic()
try:
    with ThreadPoolExecutor(max_workers=1) as pool:
        s._quality_pool=pool
        for i,frame in enumerate(frames):
            # Fixed detector inputs and logical sample times, two frames per shared opportunity.
            if paced:
                # Eight samples/second at most. Do not fake queuing on slow detector calls.
                due=start+i/8
                while time.monotonic()<due:
                    s._latest_frames.take(timeout=due-time.monotonic())
                    s._finish_quality()
                captured=time.monotonic()
            else:
                captured=start+i*.05
            if fixed:
                s._last_batch_seconds = measured["capture_to_evidence_ms"]["p50"]/1000
            s.process_frame(frame,cv2,captured_at=captured)
            tracks.append(sorted(x['track_id'] for x in state.snapshot()['active_tracks']))
            if not paced and i%2==1: s._finish_quality(wait=True)
            for row in state.snapshot()['active_tracks']:
                if row['grade_locked']:
                    assert row['fish_number'] and row['lifecycle']=='Finalized'
                    starts.setdefault(row['track_id'],round(time.monotonic()-start,4))
        s._finish_quality(wait=True)
    if hasattr(s, "_collect_surfaces"):
        s._collect_surfaces(wait=True)
    if paced:
        s._retire_evidence(set())
    assert app.event_persistence_dispatcher.drain(timeout=20)
    elapsed=time.monotonic()-start
    rows=app.inspection_database.events(session_id=sid)
    assert all(r["analysis"].get("surface_damage",{}).get("status")!="pending" for r in rows)
    assert len(rows)==len(created)==state.tracking.counters()['total'] and all(v==1 for v in created.values())
    runtime=s._runtime_metrics.snapshot()
    report=dict(variant=variant, paced=paced, fixed_feedback=fixed, active_ids_by_frame=tracks,
        observations=observations, backends=backends,
        verdict_elapsed_by_track_s=done if paced else None,
        python=sys.version,torch=torch.__version__,device=str(s.quality_model.device),
        model=s.quality_model.active_model_id,backend=s.segmentation_backend,tracker=s.model.tracker_backend,
        input_sha256=hashlib.sha256(b''.join(x.tobytes() for x in frames)).hexdigest(),prepare_seconds=warmup,
        seconds=elapsed,fps=len(frames)/elapsed,frames=len(frames),calls=calls,first_lock_elapsed_s=starts,
        skips=s._skipped_model2_reasons,stats=runtime,peak_bytes=torch.cuda.max_memory_allocated(),
        cpu_percent=statistics.mean([r[0] for r in samples] or [0]),gpu_percent=statistics.mean([r[1] for r in samples if r[1]!=None] or [0]) or None,
        events=[dict(track=row['track_id'],grade=row['quality'],confidence=row['quality_confidence'],
            frame=row['analysis'].get('inspection_source',{}).get('frame_id'),trigger=row['analysis']['inspection_trigger'],
            head=row['analysis'].get('head_integrity',{}).get('classification'),reason=row['analysis'].get('verdict_reason_code')) for row in rows])
    (out/(sys.argv[1]+'.json')).write_text(json.dumps(report,indent=2,default=str))
    print(elapsed,calls,report['events'],report['skips'])
finally:
    stop.set()
    watcher.join()
    s._quality_pool=None
    app.event_persistence_dispatcher.shutdown(timeout=15)
    app.inspection_sessions.close()
    app.live_audit.close()
    temp.cleanup()
