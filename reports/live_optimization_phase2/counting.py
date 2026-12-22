"""Deterministic detections, real ByteTrack, live verifier, display projection and SQLite. Simulated monotonic time."""
import sys,tempfile,time
from pathlib import Path
from collections import Counter
import numpy as np
import lap
sys.path.insert(0,str(Path.cwd()))
from events import write
from src.api.domain import InspectionState,TrackingConfig
from src.api.database import InspectionDatabase
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.yolo_fish_detector import YoloFishDetector,FishDetection
from src.inference.fish_detector import _default_tracker_factory

def run():
    cfg=TrackingConfig(line_position=.5,line_hysteresis=.008,counting_confidence_threshold=.7)
    state=InspectionState(cfg)
    detector=YoloFishDetector(None,device="cpu",candidate_config=CandidateVerificationConfig(),conveyor=cfg)
    detector.tracker_backend="ByteTrack"
    tracker=detector._tracker=_default_tracker_factory("bytetrack.yaml")
    detector.class_names=("Fish","Rejected")
    img=np.zeros((640,640,3),dtype=np.uint8)
    detector._detect=lambda image,threshold:current
    clock=0.
    def frame(items,dt=.1):
        nonlocal current,clock
        current=items
        clock+=dt
        detections=detector.predict(img,timestamp=clock)
        verifier=detector.candidate_verification
        state.process_detections(verifier.publish(detections),(640,640),timestamp=clock,
                                 retained_track_ids=verifier.retained_ids())
        assert detector._tracker is tracker
        assert sum(state.tracking.quality_counters().values())==state.tracking.counters()['total']
    def observation(x,y):
        return FishDetection((x-32,y-36,x+32,y+36),.95)
    results=[]
    with tempfile.TemporaryDirectory() as folder:
        db=InspectionDatabase(Path(folder)/'replay.sqlite3')
        session=db.create_session()
        def save(action,event):
            for _ in range(2):db.upsert_event(session,event)
        state.tracking.add_event_listener(save)
        current=[]
        for _ in range(3000):frame([])
        assert state.tracking.counters()['total']==0
        for i in range(600):frame([observation(320+(i%3)-1,310)])
        assert state.tracking.counters()['total']==0
        for _ in range(40):frame([])
        # Each pass has separate lanes. We can verify identities from geometry
        # independently of the internal ID and count missed and repeated lanes.
        for n in (1,2,4,5,8):
            for j in range(5):
                offset=state.tracking.counters()['total']
                start=time.perf_counter()
                lanes=[65+i*510/max(1,n-1) for i in range(n)]
                for k in range(30):
                    if k==12:continue
                    items=[observation(96+16*k,y) for i,y in enumerate(lanes) if not (i==0 and k in (9,10))]
                    frame(items[::-1] if k%2 else items,dt=.2 if k==13 else .1)
                for _ in range(40):frame([])
                dt=time.perf_counter()-start
                events=[r for r in state.tracking.archive_history() if r["fish_number"]>offset]
                found=Counter()
                for e in events:
                    y=(e["bbox"][1]+e["bbox"][3])/2
                    closest=min(lanes,key=lambda z:abs(y-z))
                    assert abs(closest-y)<5
                    found[closest]+=1
                results.append(dict(density=n,pass_index=j+1,expected=n,counted=len(events),missed=n-len(found),
                               repeats=len(events)-len(found),wall_s=round(dt,5),tracker=type(tracker).__name__,lap=lap.__version__))
        rows=db.events(session_id=session)
        write('synthetic_passes.csv',results)
        expected=sum(x['expected'] for x in results)
        print('Expected',expected,'counted',state.tracking.counters()['total'],'saved',len(rows),
              'missed',sum(x['missed'] for x in results),'repeats',sum(x['repeats'] for x in results))
        assert expected==100==len(rows)==state.tracking.counters()['total']
        assert sorted(r['fish_number'] for r in rows)==list(range(1,101))
        assert all(not r['missed'] and not r['repeats'] for r in results)
        print('No false completions over 300 s empty and 60 s stationary input. All 100 lanes matched.')
if __name__=='__main__':run()

