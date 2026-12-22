"""V4 two-class detection benchmark. Do not interpret its merged box labels as whole-fish adjudications."""
import csv,hashlib,sys,time,json
from collections import Counter
from pathlib import Path
import numpy as np
import cv2,torch
from scipy.optimize import linear_sum_assignment
from ultralytics import YOLO
sys.path.insert(0,str(Path.cwd()))
from src.inference.model_registry import get_model_registry
from src.inference.yolo_fish_detector import YoloFishDetector
out=Path(__file__).resolve().parent
root=Path.home()/"Downloads/Fish_Defect_V5_COCO_Training/model1_fresh_20261207_000137_559308"
registry=get_model_registry()
entry=registry.get_model('fish_parent_detector')
path=registry.resolve_checkpoint_path(entry)
assert hashlib.file_digest(path.open('rb'),'sha256').hexdigest()==entry.sha256
model=YOLO(str(path))
assert model.task=='detect' and list(model.names.values())==['Fish','Rejected']
assert torch.cuda.is_available()
opts=dict(agnostic_nms=True,device="cuda:0",half=False,imgsz=entry.input_size,iou=.70,max_det=132,verbose=False)
for _ in range(4):model.predict(np.zeros((360,640,3),np.uint8),conf=.48,**opts)
def match(boxes,truth):
    m=np.zeros((len(truth),len(boxes)))
    for i,(a,b,c,d) in enumerate(truth):
        for j,(x,y,w,h) in enumerate(boxes):
            intersection=max(0,min(w,c)-max(x,a))*max(0,min(h,d)-max(y,b))
            m[i,j]=intersection/((c-a)*(d-b)+(w-x)*(h-y)-intersection)
    rows,cols=linear_sum_assignment(np.where(m>=.5,1-m,1e6))
    return [(i,j) for i,j in zip(rows,cols) if m[i,j]>=.5]
results=[]
detail=[]
for split in ('val','test'):
    images=sorted(x for x in (root/'dataset/images'/split).iterdir() if x.suffix.lower() in ('.jpg','.png','.jpeg'))
    assert images
    # Same operating detector, different rejection evidence floor on validation only.
    floors=(.48,.50,.55,.60,.70,.80,.90) if split=='val' else (.50,)
    tally={k:Counter() for k in floors}
    for ix,p in enumerate(images):
        img=cv2.imread(str(p))
        h,w=img.shape[:2]
        coords=[];classes=[]
        for line in (root/'dataset/labels'/split/(p.stem+'.txt')).read_text().splitlines():
            if not line.strip():continue
            k,x,y,dx,dy=map(float,line.split())
            coords.append(((x-dx/2)*w,(y-dy/2)*h,(x+dx/2)*w,(y+dy/2)*h));classes.append(int(k))
        t=time.perf_counter()
        output=model.predict(img,conf=.48,**opts)[0]
        boxes=YoloFishDetector._raw_detections(output,w,h,.48,("Fish","Rejected"))
        ms=(time.perf_counter()-t)*1000
        pairs=match([d.bbox for d in boxes],coords)
        detail.append(dict(split=split,image=p.name,gt=len(coords),pred=len(boxes),matched=len(pairs),ms=ms))
        for level,c in tally.items():
            for i,j in pairs:
                box=boxes[j]
                k=int(box.source_class_id)
                c[f"gt{classes[i]}_pred{k}"]+=1
                x,y,a,b=box.bbox
                if k==1 and box.confidence>=level:
                    c[f"above_threshold_gt{classes[i]}"]+=1
                    if 0<x<a<w and 0<y<b<h:c[f"unclipped_gt{classes[i]}"]+=1
            for i in set(range(len(coords)))-{i for i,j in pairs}:c[f"missed_gt{classes[i]}"]+=1
            for j in set(range(len(boxes)))-{j for i,j in pairs}:
                box=boxes[j];k=int(box.source_class_id)
                c[f"unmatched_pred{k}"]+=1
                x,y,a,b=box.bbox
                if k==1 and box.confidence>=level and 0<x<a<w and 0<y<b<h:c["unmatched_unclipped_rejections"]+=1
        if (ix+1)%100==0:print(split,ix+1,flush=True)
    for level,c in tally.items():
        def ratio(a,b):return round(a/b,6) if b else None
        n=c['gt1_pred1']+c['gt1_pred0']+c['missed_gt1']
        k=c["unclipped_gt1"]
        row=dict(split=split,images=len(images),rejection_floor=level,annotated_rejected_boxes=n,
                 raw_rejected_recall=ratio(c["gt1_pred1"],n),unclipped_direct_recall=ratio(k,n),
                 unclipped_direct_precision=ratio(k,k+c["unclipped_gt0"]+c["unmatched_unclipped_rejections"]),
                 rejected_boxes_labeled_fish_rate=ratio(c["gt1_pred0"],n),**c)
        for label in (0,1):
            correct=c[f'gt{label}_pred{label}']
            ref=correct+c[f'gt{label}_pred{1-label}']+c[f'missed_gt{label}']
            pred=correct+c[f'gt{1-label}_pred{label}']+c[f'unmatched_pred{label}']
            row[f'precision_{label}']=ratio(correct,pred);row[f'recall_{label}']=ratio(correct,ref)
            row[f'f1_{label}']=ratio(2*correct,ref+pred)
        row["macro_f1"]=(row["f1_0"]+row["f1_1"])/2
        results.append(row)
    print(split,len(images),n,flush=True)
    for filename,records in [('MODEL1_VALIDATION',results),('model1_frames',detail)]:
        with (out/(filename+'.csv')).open('w',newline='') as file:
            fields=list(dict.fromkeys(k for row in records for k in row))
            writer=csv.DictWriter(file,fieldnames=fields)
            writer.writeheader()
            writer.writerows({k:r.get(k,0) for k in fields} for r in records)

