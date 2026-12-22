"""30 wall-clock minutes of paced synthetic detections, real LAP/ByteTrack and SQLite."""
import sys, time, json, tempfile, os
from pathlib import Path
import numpy as np
import psutil
sys.path.insert(0,str(Path.cwd()))
from src.api.domain import InspectionState, TrackingConfig
from src.api.database import InspectionDatabase
from src.api.event_persistence import OrderedPersistenceDispatcher
from src.api.runtime_diagnostics import LatestFrameQueue, RuntimeDiagnostics
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.yolo_fish_detector import YoloFishDetector, FishDetection
from src.inference.fish_detector import _default_tracker_factory
from src.api.live_audit import compact_status
import lap
from threading import Event, Thread
out=Path(__file__).resolve().parent
config=TrackingConfig(line_hysteresis=.008,counting_confidence_threshold=.7)
state=InspectionState(config)
detector=YoloFishDetector(None,device="cpu",candidate_config=CandidateVerificationConfig(),conveyor=config)
detector.tracker_backend="ByteTrack"
native=detector._tracker=_default_tracker_factory("bytetrack.yaml")
detector.class_names=("Fish","Rejected")
queue=LatestFrameQueue()
stats=RuntimeDiagnostics(sample_limit=30000)
stopped=Event()
def capture():
    while not stopped.wait(1/30):
        queue.offer(time.monotonic()-start)
def detect(frame, threshold):
    if elapsed<300: return []
    cycle=(elapsed-300)%15
    if cycle>9 or 4.7<cycle<4.9: return []
    x=80+52*cycle
    return [FishDetection((x-37,84,x+37,330),.95)]
detector._detect=detect
img=np.zeros((480,640,3),dtype=np.uint8)
with tempfile.TemporaryDirectory() as folder:
    db=InspectionDatabase(Path(folder)/'soak.sqlite3')
    sid=db.create_session()
    dispatcher=OrderedPersistenceDispatcher(lambda item: db.upsert_event(sid,item),capacity=32,thread_name="soak-save")
    state.tracking.add_event_listener(lambda action,record: dispatcher.submit(record))
    start=time.monotonic()
    producer=Thread(target=capture,daemon=True)
    producer.start()
    samples=[]
    tick=0
    while time.monotonic()-start<1800:
        packet=queue.take(timeout=.25)
        if packet is None:continue
        elapsed=packet.frame
        t=time.monotonic()
        ds=detector.predict(img,timestamp=packet.captured_at)
        verifier=detector.candidate_verification
        state.process_detections(verifier.publish(ds),(640,480),timestamp=packet.captured_at,retained_track_ids=verifier.retained_ids())
        stats.record_latency('tracking_domain',time.monotonic()-t)
        if elapsed>=tick:
            snap=compact_status(state.snapshot())
            assert sum(snap['quality_counters'].values())==snap['counters']['total']
            assert detector._tracker is native
            samples.append([round(elapsed,2),snap['counters']['total'],psutil.Process().memory_info().rss//1024**2])
            tick+=30
            (out/'soak_progress.csv').write_text("seconds,completed,rss_mib\n"+"".join(f"{a},{b},{c}\n" for a,b,c in samples))
        time.sleep(.075)
    stopped.set()
    producer.join()
    assert dispatcher.shutdown(timeout=10)
    db.end_session(sid)
    rows=db.events(session_id=sid)
    report=dict(seconds=time.monotonic()-start,tracker=type(native).__name__,lap=lap.__version__,
        expected=100,actual=state.tracking.counters(),sqlite=len(rows),empty_belt_seconds=300,
        unique_numbers=len({r["fish_number"] for r in rows}),queue=queue.snapshot(),metrics=stats.snapshot())
    (out/'soak.json').write_text(json.dumps(report,indent=2))
    print(report)
    assert report['actual']['total']==len(rows)==report['unique_numbers']==100
