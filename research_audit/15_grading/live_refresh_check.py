"""Follow one native challenge through the subsequent deferred camera observation."""
from pathlib import Path
import json, os, tempfile, time
import cv2
import numpy as np
import torch
from replay import OUT, inputs


def main():
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(tmp)/"isolated.db")
        from src.api import app
        from src.api.camera import CameraInspectionService
        from src.api.domain import InspectionState
        from src.api.export import inspection_row
        assert app.model.load() and app.quality_model.load()
        camera = CameraInspectionService(InspectionState(),app.model,camera_index=app.CAMERA_INDEX,
            quality_model=app.quality_model,quality_inference_mode=app.FISH_QUALITY_INFERENCE_MODE,
            quality_interval=app.FISH_QUALITY_INTERVAL,quality_roi_padding=app.FISH_QUALITY_ROI_PADDING,
            segmentation_backend=app.inspection_segmentation_backend(),camera_profile_path=Path(tmp)/"camera.yaml")
        camera._sam_schedule.clock=lambda:0.
        source,raw,_ = next(inputs())
        frame=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
        observations=[]
        first_ids=set()
        for i in range(1,2*camera.quality_interval+2):
            current=frame.copy()
            current[0,0,0]=(int(current[0,0,0])+i-1)%256
            start=time.perf_counter()
            camera.process_frame(current,cv2,captured_at=100.+i/10)
            sample={"index":i,"seconds":time.perf_counter()-start,"fish":[],"sampling":camera._sam_schedule.last_reason}
            for track,grade in camera._track_grades.items():
                if camera._last_segmented_frame.get(track)!=i:
                    continue
                a=grade.analysis
                row=inspection_row(dict(track_id=track,quality=grade.quality or "Ungraded",analysis=a))
                assert row["grade"]==a["final_grade"]==(grade.quality or "Ungraded")
                identity=a.get("verdict_reason_code")=="UG_HEAD_IDENTITY_UNCERTAIN"
                if i==1 and identity:
                    first_ids.add(track)
                sample["fish"].append(dict(track=track,grade=row["grade"],provisional=a.get("provisional_grade"),
                     score=a.get("provisional_score"),reason=a.get("verdict_reason_code"),
                     locked=camera.state.tracking.is_grade_locked(track),
                     head=(a.get("head_integrity") or {}).get("decision_reason"),
                     dispute_frame=(a.get("head_integrity") or {}).get("dispute_frame_id")))
            observations.append(sample)
            print(i,sample["sampling"],round(sample["seconds"],3),[r["reason"] for r in sample["fish"]])
        result=dict(source=source,tracker=app.model.tracker_backend,frames=observations,
                    scope="Real pipeline, fixed repeated scene, synthetic timestamps and SAM cooldown, no camera or motion")
        (OUT/"live_refresh.json").write_text(json.dumps(result,indent=2,allow_nan=False))
        disputed = [r for r in observations[-1]["fish"] if r["track"] in first_ids]
        assert first_ids and len(disputed)==len(first_ids)
        assert all(not r["locked"] and r["grade"]=="Ungraded" and r["reason"]=="UG_HEAD_IDENTITY_UNCERTAIN" for r in disputed)
        print("All initial disputes remained unlocked through the deferred sample.")


if __name__=="__main__":
    main()
