"""From the application directory run python ../../reports/live_stability_audit/replay.py LABEL [MODEL_ID] [FRAMES]."""
import os, sys, tempfile, time, json, csv, cProfile, pstats, io
from pathlib import Path
import cv2
sys.path.insert(0, str(Path.cwd()))
out = Path(__file__).resolve().parent
tag = sys.argv[1]
temp = tempfile.TemporaryDirectory()
os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(temp.name)/"bench.sqlite3")
os.environ["FISH_RUNTIME_TELEMETRY"] = "1"
if len(sys.argv)>2:
    reg = json.loads(Path("models/MODEL_REGISTRY.json").read_text())
    entry = next(e for e in reg["models"] if e["id"] == sys.argv[2])
    os.environ["FISH_QUALITY_MODEL_PATH"] = str(Path(entry["path"]).resolve())
import src.api.app as app
from src.api.runtime_diagnostics import RuntimeDiagnostics
service, state = app.service, app.state
state.tracking.remove_event_listener(app._enqueue_tracking_event)
assert service.prepare_models(), state.snapshot()["message"]
print(app.model.tracker_backend, app.quality_model.active_model_id,app.quality_model.image_size,flush=True)
frames = int(sys.argv[3]) if len(sys.argv)>3 else 30
files=sorted(Path("../../NEW  DATASET/BESTCASE/video").glob("*.mp4"))
prof = cProfile.Profile()
metrics = RuntimeDiagnostics(sample_limit=10000)
rows=[]
for v, path in enumerate(files):
    cap=cv2.VideoCapture(str(path))
    count=int(cap.get(7))
    stride=3 if count>100 else 1
    cap.set(1, max(0,int(.42*count)-frames*stride//2))
    service.reset_session()
    service._runtime_metrics=metrics
    for i in range(min(count, frames)):
        t=time.perf_counter()
        ok, im=cap.read()
        if not ok: break
        metrics.record_latency("video_read_decode",time.perf_counter()-t)
        t=time.perf_counter()
        im=cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA)
        metrics.record_latency("resize", time.perf_counter()-t)
        if v==0 and i==0:
            service.process_frame(im,cv2,captured_at=1.)
            service.reset_session()
            metrics=service._runtime_metrics=RuntimeDiagnostics(sample_limit=10000)
        if os.getenv("PROFILE"): prof.enable()
        t=time.perf_counter()
        annotated=service.process_frame(im, cv2,captured_at=10+i*stride/cap.get(5))
        dt=(time.perf_counter()-t)*1000
        if os.getenv("PROFILE"): prof.disable()
        t=time.perf_counter()
        cv2.imencode(".jpg",annotated,[cv2.IMWRITE_JPEG_QUALITY,82])
        metrics.record_latency("jpeg",time.perf_counter()-t)
        t=time.perf_counter()
        snap=state.snapshot()
        if tag != 'before':
            from src.api.live_audit import compact_status
            compact_status(snap)
        length=len(json.dumps(snap, default=str))
        metrics.record_latency("snapshot_json",time.perf_counter()-t)
        measurements = [g.analysis for g in service._track_grades.values()]
        rows.append([path.name,i,round(dt,3),len(snap["detections"]),snap["active_fish_count"],snap["counters"]["total"],length,
            '|'.join(str(x.get('verdict_reason_code')) for x in measurements),
            '|'.join(str(x.get('observation_count')) for x in measurements)])
        if measurements and not (out.parent.parent/'Thesis/sardinella-lemuru-ml/tmp'/('example_'+tag+'.json')).exists():
            Path('tmp', 'example_'+tag+'.json').write_text(json.dumps(measurements[0],default=str))
        for _ in range(stride-1): cap.grab()
    cap.release()
    with (out/(tag+"_outcomes.csv")).open("w" if v==0 else "a",newline="") as f:
        w=csv.writer(f)
        if v==0: w.writerow(["file","track","number","grade","reason","observations","applied","excluded"])
        for event in state.tracking.archive_history():
            a=event["analysis"]
            components=(a.get("supporting_feature_fusion") or {}).get("components",{})
            w.writerow([path.name,event["track_id"],event.get("fish_number"),event["quality"] or "Ungraded",
                        a.get("verdict_reason_code"),a.get("observation_count",0),
                        json.dumps({k:c.get("applied_weight") for k,c in components.items()}),
                        json.dumps({k:c.get("exclusion_reason") for k,c in components.items()})])
    print(path.name,rows[-1],state.snapshot()['segmenter_message'],flush=True)
with (out/(tag+'_frames.csv')).open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['file','sample','ms','detections','active','crossed','snapshot_bytes','reason','observations']);w.writerows(rows)
stats=metrics.snapshot()
stats.update(tracker=app.model.tracker_backend,model2=app.quality_model.active_model_id,image_size=app.quality_model.image_size)
(out/(tag+'.json')).write_text(json.dumps(stats,indent=2))
print(stats['timings']['total_processing'])
if os.getenv("PROFILE"):
    stream=io.StringIO();pstats.Stats(prof,stream=stream).strip_dirs().sort_stats('cumtime').print_stats(70)
    Path('tmp',tag+'_profile.txt').write_text(stream.getvalue())
