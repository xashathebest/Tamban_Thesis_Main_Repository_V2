"""Non-production isolated CUDA tests. From the application directory, run with CUDA Python."""
from pathlib import Path
import hashlib
import json
import os
import statistics
import sys
import tempfile
import time

import cv2
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from ultralytics import YOLO

sys.path.insert(0, str(Path.cwd()))
out = Path(__file__).resolve().parent


def recorded_inputs():
    path = Path('../../NEW  DATASET/BESTCASE/video/WIN_20261105_13_28_18_Pro.mp4')
    cap = cv2.VideoCapture(str(path))
    cap.set(1, int(.42 * cap.get(7)) - 45)
    frames = []
    for _ in range(16):
        ok, im = cap.read()
        assert ok
        frames.append(cv2.resize(im, (640,360), interpolation=cv2.INTER_AREA))
        cap.grab()
        cap.grab()
    cap.release()
    return frames


def summary(values):
    if not values:
        return None
    return dict(zip(("p50","p90","p95","max"), map(float, np.percentile(values, [50,90,95,100]))))


def iou(first, second):
    x,y,r,b = first.bbox
    a,c,d,e = second.bbox
    intersection = max(0,min(r,d)-max(x,a))*max(0,min(b,e)-max(y,c))
    return intersection / max(1.e-9, (r-x)*(b-y)+(e-c)*(d-a)-intersection)


def compare(ref, rows):
    matches = same = unchanged = 0
    overlap, conf = [], []
    for expected, seen in zip(ref, rows):
        if not seen or not expected:
            unchanged += int(len(seen)==len(expected))
            continue
        costs = np.array([[iou(a,b) for b in seen] for a in expected])
        valid = 0
        for i,j in zip(*linear_sum_assignment(-costs)):
            if costs[i,j] < .5:
                continue
            matches += 1
            overlap.append(costs[i,j])
            conf.append(abs(expected[i].confidence - seen[j].confidence))
            if expected[i].source_class_id == seen[j].source_class_id:
                same += 1
                valid += 1
        unchanged += int(valid == len(expected) == len(seen))
    return dict(reference_count=sum(map(len,ref)),count=sum(map(len,rows)), matched_at_iou_50=matches,
                same_label=same, unchanged_label_sets_and_count=unchanged, frames=len(ref),
                confidence_absolute_error=summary(conf), iou=summary(overlap))


def timed(fn, frames):
    torch.cuda.synchronize()
    start = time.perf_counter()
    fn(frames[0])
    torch.cuda.synchronize()
    warm_ms = (time.perf_counter()-start)*1000
    torch.cuda.reset_peak_memory_stats()
    ms, rows = [], []
    for frame in frames:
        start = time.perf_counter()
        rows.append(fn(frame))
        torch.cuda.synchronize()
        ms.append((time.perf_counter()-start)*1000)
    return rows, dict(first_ms=warm_ms, wall_ms=summary(ms), peak_allocated=torch.cuda.max_memory_allocated(),
                      peak_reserved=torch.cuda.max_memory_reserved())


def run(app):
    s = app.service
    assert s.prepare_models()
    frames = recorded_inputs()
    sha = hashlib.sha256(b''.join(x.tobytes() for x in frames)).hexdigest()
    assert sha == json.loads((out/'before.json').read_text())['input_sha256']
    detector, quality = s.model, s.quality_model
    adapter = quality.adapter
    transform = adapter.model.transform
    base = int(transform.max_size)
    assert not adapter.fp16 and not detector.fp16
    report = dict(device=torch.cuda.get_device_name(), memory_bytes=torch.cuda.get_device_properties(0).total_memory,
                  torch=torch.__version__,input_sha256=sha, model1=detector.checkpoint_sha256_full,
                  model2=quality.checkpoint_sha256_full, native_max_size=base, results={})
    for half in (False,True):
        # Fresh predictor per precision. Ultralytics can retain a prior predictor's dtype.
        detector.model = YOLO(str(detector.model_path)).to(detector.device)
        detector.fp16 = half
        rows, metrics = timed(detector.detect, frames)
        assert bool(detector.model.predictor.model.fp16)==half
        if not half:
            reference = rows
        metrics.update(compare(reference, rows))
        report["results"]["model1_"+("fp16" if half else "fp32")] = metrics
    detector.model = YOLO(str(detector.model_path)).to(detector.device)
    detector.fp16 = False
    detector.detect(frames[0])
    for size,half in [(base,False),(base,True),(round(base*.8/32)*32,False)]:
        # V3's image_size argument is not used by its torchvision transform.
        transform.min_size, transform.max_size = (size,), size
        adapter.fp16 = half
        label = f"model2_{size}_" + ("amp" if half else "fp32")
        try:
            adapter.benchmark_stages = False
            rows, metrics = timed(lambda frame:quality._infer_parts(frame)[0], frames)
            if size==base and not half:
                reference = rows
            metrics.update(compare(reference, rows))
            # Deliberate sync only for isolated stage profiling. Exclude from throughput.
            adapter.benchmark_stages = True
            stages = []
            for frame in frames[:4]:
                quality._infer_parts(frame)
                stages.append(adapter.last_stage_ms)
            metrics["profile_ms"] = {k:statistics.median(d[k] for d in stages) for k in stages[0]}
            report["results"][label] = metrics
        except RuntimeError as error:
            report["results"][label] = {"error":str(error)}
        print(label, report["results"][label], flush=True)
    (out/'gpu.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['FISH_INSPECTION_DB_PATH']=str(Path(tmp)/'gpu.sqlite3')
        os.environ['SEGMENTATION_BACKEND']='mobilesam_experimental'
        from src.api import app
        try:
            run(app)
        finally:
            app.event_persistence_dispatcher.shutdown(timeout=10)
            app.live_audit.close()
