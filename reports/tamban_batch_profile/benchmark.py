"""Run from the app directory. Process-local instrumentation and disposable SQLite data only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

here = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd()))
parser = argparse.ArgumentParser()
parser.add_argument("name")
parser.add_argument("--output", type=Path, default=here)
parser.add_argument("--options", default="transects,sam_input,nvml,surface",
                    help="comma-separated candidates, or 'none' to test production defaults")
parser.add_argument("--baseline", action="store_true")
parser.add_argument("--detail", action="store_true", help="separate transfer/fence probe, excluded from throughput")
parser.add_argument("--modes", nargs="+", default=["fixed", "paced"])
parser.add_argument("--warm", type=int, default=2)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
os.environ["FISH_EXPERIMENTAL_BATCH_OPTIONS"] = "" if args.baseline or args.options=="none" else args.options
temp = tempfile.TemporaryDirectory()
os.environ.update(FISH_INSPECTION_DB_PATH=str(Path(temp.name)/"isolated.sqlite3"),
                  SEGMENTATION_BACKEND="mobilesam_experimental", FISH_RUNTIME_TELEMETRY="1")
if args.baseline:
    from baseline_modules import install
    install(Path(temp.name)/"baseline")

import cv2
import numpy as np
import psutil
import torch
from src.api import app
from src.api.live_quality import QualityBatch
from src.inference.inspection_timing import _active, timed, stage
from src.inference import (mobilesam_backend as sam, whole_fish_normalization as normal,
                           mathematical_head_geometry as head, scoped_body_geometry as scoped,
                           yolo_quality_model as quality, body_feature_measurements as body,
                           surface_evidence as surface, whole_fish_measurements as whole)
from src.features import fish_surface
if not args.baseline:
    from src.inference import batch_options
    assert batch_options.ENABLED == set(filter(None,os.environ["FISH_EXPERIMENTAL_BATCH_OPTIONS"].split(",")))

s, state = app.service, app.state
assert app.INSPECTION_DATABASE_PATH.parent == Path(temp.name).resolve()
app.inspection_database.initialize()
assert s.prepare_models()
assert not s.quality_model.adapter.fp16 and not s.model.fp16
assert s.model.tracker_backend == "ByteTrack"
assert s.quality_model.active_model_id == "efficientnet_maskrcnn_v3"
assert s.segmentation_backend == "mobilesam_experimental"
clock = time.perf_counter
def bind(obj, method, name):
    setattr(obj, method, timed(name)(getattr(obj, method)))

bind(sam.get_mobilesam_service(), "_memory_probe", "memory_preflight")
for obj, method, name in [
    (head, "measure_mathematical_head_geometry", "head_geometry"),
    (scoped, "native_body_geometry", "scoped_transects"),
    (surface, "measure_oiliness", "oiliness"),
    (surface, "measure_brightness", "surface_brightness"),
    (sam._UltralyticsEngine, "set_image", "sam_encoder"),
    (sam._UltralyticsEngine, "predict", "sam_decode"),
    (body, "native_body_geometry", "body_geometry"),
    (body, "measure_body_window", "body_measurements"),
    (quality, "analyze_fish_geometry", "fish_geometry"),
    (normal, "normalize_whole_fish", "normalization"),
    (surface, "analyze_owned_surface", "diagnostic_damage"),
    (whole, "analyze_whole_fish_context", "whole_measurements"),
    (fish_surface, "_geometry", "diagnostic_geometry"),
    (fish_surface, "_two_sided", "diagnostic_contrast"),
    (quality, "association_summary", "association_summary"),
]:
    bind(obj, method, name)
for module in (whole, body, normal):
    for family in ("texture", "color"):
        method = "extract_" + family + "_features"
        if hasattr(module, method):
            bind(module, method, family)
original_parts = s.quality_model._infer_parts
def record_parts(image, **kwargs):
    label = "retry" if kwargs.get("image_size") is not None else "full"
    with stage(label+"_call"):
        result = original_parts(image, **kwargs)
    if current:
        current["model_calls"].append([label, list(image.shape), dict(s.quality_model.last_model2_stages)])
    return result
s.quality_model._infer_parts = record_parts
if args.detail:
    # No extra fences in measured throughput runs. Only the detail probe changes synchronization.
    s.quality_model.adapter.benchmark_stages = True
    bind(torch.cuda, "synchronize", "cuda_explicit_fence")
    bind(torch.Tensor, "cpu", "tensor_to_cpu")
    move = torch.Tensor.to
    def observe_to(tensor, *a, **kw):
        target = kw.get("device", a[0] if a else None)
        if _active.get() is not None and not tensor.is_cuda and str(target).startswith("cuda"):
            with stage("tensor_to_gpu"):
                return move(tensor, *a, **kw)
        return move(tensor, *a, **kw)
    torch.Tensor.to = observe_to

def profiled(fn, name):
    def profile(batch, *a, **kw):
        if not current:
            return fn(batch, *a, **kw)
        totals = {}
        token = _active.set((totals, []))
        begin = clock()
        cpu = time.thread_time()
        try:
            with stage(name):
                result = fn(batch, *a, **kw)
        finally:
            _active.reset(token)
        end = clock()
        self_cpu = time.thread_time()-cpu
        rows = {k: [n,round(inc/1e6,4),round(exc/1e6,4)] for k,(n,inc,exc) in totals.items()}
        assert abs(sum(v[2] for v in rows.values()) - rows[name][1]) < .01
        entry = dict(frame=batch.index, begin=begin-start, end=end-start, cpu=self_cpu, stages=rows,
                     parents=len(batch.parents), selected=[d.track_id for d in batch.selected],
                     backend=batch.context.backend, deferred=batch.defer_surface,
                     overlapping=sum(bool(batch.flags[d.track_id].get("overlapping")) for d in batch.selected))
        if name == "batch":
            entry["adapter"] = dict(s.quality_model.last_model2_stages)
            provider = getattr(batch.context, "_experimental", None)
            if provider is not None:
                for key, val in provider.candidates.items():
                    masks.append((batch.index,key,val.get("mask")))
            observations.extend((batch.index, obs) for _, obs, _, _ in result)
        current[name].append(entry)
        return result
    return profile

QualityBatch.run = profiled(QualityBatch.run,"batch")
QualityBatch.supplementary = profiled(QualityBatch.supplementary,"supplement")
persist = app._persist_tracking_event
def log_write(action, event, *a, **kw):
    t = clock()
    answer = persist(action, event, *a, **kw)
    if current:
        current["db"].append([action,event["track_id"],t-start,clock()-start])
    return answer
app._persist_tracking_event = log_write

current = {}
delivery = {"matched": (20,51), "sample14": (13,34,58), "sample16": (15,40)}
class HeldCompletion:
    """Keep a completed job resident until the recorded delivery boundary for a matched comparison."""
    def __init__(self, future):
        self.future = future

    def done(self):
        return False

    def __getattr__(self, name):
        return getattr(self.future, name)


class ReplayPool(ThreadPoolExecutor):
    def submit(self, fn, *args, **kwargs):
        future = super().submit(fn, *args, **kwargs)
        return HeldCompletion(future) if current["mode"] in delivery else future


def listener(action, row):
    if current:
        if action == "created":
            current["creates"].append(row["track_id"])
        if row["quality"] in ("Class A", "Class B", "Class C", "Rejected"):
            live = row["analysis"].get("live_evidence",{})
            first = live.get("first_detection_monotonic",row["analysis"]["track_stability"]["first_seen_monotonic"])
            current["latency"].setdefault(row["track_id"],round(time.monotonic()-first,5))
state.tracking.add_event_listener(listener)

clip = Path("../../NEW  DATASET/BESTCASE/video/WIN_20261105_13_28_18_Pro.mp4")
cap = cv2.VideoCapture(str(clip))
cap.set(1,int(.42*cap.get(7))-45)
frames = []
for _ in range(64):
    ok, im = cap.read()
    assert ok
    frames.append(cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA))
    cap.grab()
    cap.grab()
cap.release()
def segment(frame_index, count):
    capture = cv2.VideoCapture(str(clip))
    capture.set(1,frame_index)
    try:
        result = []
        for _ in range(count):
            ok, item = capture.read()
            assert ok
            result.append(cv2.resize(item,(640,360),interpolation=cv2.INTER_AREA))
            capture.grab()
            capture.grab()
        return result
    finally:
        capture.release()

segments = {name: segment(offset, 6) for name,offset in (("single",619), ("dense",1547)) if name in args.modes}
def digest(data):
    return hashlib.sha256(data).hexdigest()
def fingerprint(value):
    return digest(json.dumps(value,sort_keys=True,default=str,separators=(",",":")).encode())

def outcome(index, obs):
    a = obs.analysis
    comp = a.get("supporting_feature_fusion",{}).get("components",{})
    measures = {key: {family: [data.get("measurement_reliable"),data.get("raw_measurements")]
                for family,data in a.get(key,{}).get("features",{}).items()}
                for key in ("whole_fish_feature_measurements","body_feature_measurements")}
    return [index,obs.track_id,obs.quality,obs.quality_confidence,a.get("verdict_reason_code"),
            a.get("head_integrity",{}).get("classification"),
            a.get("quality_inference",{}).get("association",{}).get("status"),
            {key:v.get("applied_weight") for key,v in comp.items()},fingerprint(measures),
            fingerprint([(p.source_class_id,p.confidence,p.bbox,p.mask) for p in obs.parts])]
def run(mode, limit):
    global current, start, observations, masks
    s.reset_session()
    sid = s.session_id = app.inspection_sessions.start({})
    paced = mode == "paced"
    if paced:
        assert "record" not in vars(s._sam_schedule), "controlled segmentation clock leaked"
    if not paced:
        schedule = s._sam_schedule
        record = schedule.record
        schedule.record = lambda _: record(352.214)
        schedule.clock = (lambda: s._frame_index/8) if mode in delivery else (lambda: ((s._frame_index+1)//2)*1.5)
    observations, masks = [], []
    current = dict(mode=mode, batch=[], supplement=[], db=[], creates=[], latency={}, active=[], native=[], model_calls=[])
    sample = segments.get(mode, frames[:limit])
    current["frames"] = len(sample)
    current["input_sha256"] = digest(b"".join(x.tobytes() for x in sample))
    torch.cuda.reset_peak_memory_stats()
    cpu = time.process_time()
    start = clock()
    with ReplayPool(max_workers=1) as pool:
        s._quality_pool = pool
        for i, frame in enumerate(sample):
            if paced or mode in delivery:
                due = start+i/8
                while clock()<due:
                    s._latest_frames.take(timeout=max(0,due-clock()))
                    s._finish_quality()
                captured = time.monotonic()
                if mode in delivery:
                    if i in delivery[mode]:
                        s._finish_quality(wait=True)
                    captured = start+i/8
                    s._last_batch_seconds = 4.158934
            else:
                captured = start+i*.05
                s._last_batch_seconds = 4.158934
            s.process_frame(frame,cv2,captured_at=captured)
            snapshot = state.snapshot()
            current["active"].append(sorted(t["track_id"] for t in snapshot["active_tracks"]))
            current["native"].append(sorted((t.get("native_track_id"), t.get("bbox")) for t in snapshot["detections"]
                                     if t.get("native_track_id") is not None))
            if not paced and mode not in delivery and i%2:
                s._finish_quality(wait=True)
        current["input_end"] = clock()-start
        s._finish_quality(wait=True)
    current["quality_end"] = clock()-start
    s._quality_pool = None
    s._collect_surfaces(wait=True)
    current["surface_end"] = clock()-start
    s._retire_evidence(set())
    current["retire_end"] = clock()-start
    assert app.event_persistence_dispatcher.drain(timeout=35)
    current["total"] = clock()-start
    current["cpu"] = time.process_time()-cpu
    current["peak"] = torch.cuda.max_memory_allocated()
    current["stats"] = s._runtime_metrics.snapshot()
    current["observations"] = [outcome(i,obs) for i,obs in observations]
    current["masks"] = [[i,k,digest(a.tobytes()) if a is not None else None] for i,k,a in masks]
    rows = app.inspection_database.events(session_id=sid)
    assert len(rows)==len(set(current["creates"]))==len(current["creates"])==state.tracking.counters()["total"]
    assert all(r["analysis"].get("surface_damage",{}).get("status") != "pending" for r in rows)
    assert not current["stats"]["counters"].get("failed_quality_batches")
    current["events"] = sorted([r["track_id"],r["quality"],r["analysis"].get("head_integrity",{}).get("classification"),
                               r["analysis"].get("verdict_reason_code"),r["analysis"]["inspection_trigger"]] for r in rows)
    current["native"] = fingerprint(current["native"])
    current["active"] = fingerprint(current["active"])
    current["source_frames"] = sorted([r["track_id"],r["analysis"].get("inspection_source",{}).get("frame_id")] for r in rows)
    app.inspection_sessions.close()
    print(mode,round(current["total"],3),current["events"],current["latency"],flush=True)
    result, current = current, {}
    return result

def monitor():
    while not stop.wait(.5):
        try:
            samples.append([clock(), torch.cuda.utilization(),torch.cuda.temperature(),torch.cuda.clock_rate(),
                            psutil.virtual_memory().available//1048576])
        except Exception:
            return
stop = threading.Event()
samples = []
thread = threading.Thread(target=monitor,daemon=True)
thread.start()
try:
    report = dict(baseline=args.baseline, detail=args.detail, python=sys.version, torch=torch.__version__,
                  options=os.environ["FISH_EXPERIMENTAL_BATCH_OPTIONS"],
                  opencv=cv2.__version__, cv_threads=cv2.getNumThreads(), gpu=torch.cuda.get_device_name(),
                  checkpoints=[s.model.checkpoint_sha256_full,s.quality_model.checkpoint_sha256_full],
                  warmups=[],runs=[])
    for i in range(args.warm):
        report["warmups"].append(run("warm",4)["total"])
    for mode in args.modes:
        samples.clear()
        row = run(mode,64 if mode=="paced" or mode in delivery else 16)
        row["hardware"] = [sample[1:] for sample in samples if start<=sample[0]<=start+row["total"]]
        report["runs"].append(row)
        (args.output/(args.name+".json")).write_text(json.dumps(report,default=str,indent=1))
finally:
    stop.set()
    thread.join()
    app.event_persistence_dispatcher.shutdown(timeout=15)
    app.inspection_sessions.close()
    app.live_audit.close()
    temp.cleanup()
