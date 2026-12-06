"""Anatomical proposals first; quality labels never veto mask recovery.

The retained 12-class network supplies anatomical evidence across every grade.
Lower-confidence proposals and batched full-resolution fish crops recover small
parts. A foreground silhouette is never sliced into invented anatomical parts.
"""
from dataclasses import replace
from types import SimpleNamespace

import cv2
import numpy as np

from src.inference.part_model import part_detections_from_result


def box_iou(a, b):
    area = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return area / max(1, (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - area)


def contained_overlap(a, b):
    intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return intersection / max(1, min((a[2]-a[0])*(a[3]-a[1]), (b[2]-b[0])*(b[3]-b[1])))


def foreground_proposals(frame):
    """Conservative dark-belt proposals; bright/table backgrounds are not assumed dark."""
    height, width = frame.shape[:2]
    scale = min(1., 1024/max(height, width))
    small = cv2.resize(frame, None, fx=scale, fy=scale) if scale < 1 else frame
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    border = np.concatenate([gray[:max(1,gray.shape[0]//12)].ravel(), gray[-max(1,gray.shape[0]//12):].ravel(),
                             gray[:, :max(1,gray.shape[1]//12)].ravel(), gray[:, -max(1,gray.shape[1]//12):].ravel()])
    background = float(np.percentile(border, 40))
    if background > 105 or float(np.mean(border < 120)) < .55:
        return [], {'dark_background': False, 'background_luminance': background}
    threshold = max(65, background + 38)
    binary = (gray > threshold).astype(np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3,3),np.uint8))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((5,5),np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    proposals=[]
    for i in range(1,n):
        x,y,w,h,area=map(int,stats[i])
        if area < max(40,binary.size*.0004) or area > binary.size*.65 or w < 5 or h < 5:
            continue
        # Ignore thin belt edges and fixtures. Detached pieces remain eligible.
        if max(w,h)/min(w,h)>25:
            continue
        component=(labels==i).astype(np.uint8)
        _,_,_,point=cv2.minMaxLoc(cv2.distanceTransform(component,cv2.DIST_L2,5))
        pad=max(4, int(min(w,h)*.08))
        proposals.append({'bbox': [max(0,(x-pad)/scale), max(0,(y-pad)/scale),
            min(width,(x+w+pad)/scale), min(height,(y+h+pad)/scale)],
            'point':[point[0]/scale,point[1]/scale], 'pixels':int(area/scale**2)})
    proposals.sort(key=lambda p:p['pixels'],reverse=True)
    return proposals[:40], {'dark_background':True,'background_luminance':background,'threshold':threshold,
                           'components':len(proposals),'truncated':len(proposals)>40}


def prepare_predictions(frame, detector, parts, *, crop_batch=2, geometry=None):
    parents=list(detector.detect(frame)) if getattr(detector,'model',None) is not None else []
    proposals, foreground=foreground_proposals(frame)
    missed=[]
    for proposal in proposals:
        box=proposal['bbox']
        cx,cy=proposal['point']
        if any(box_iou(box,p.bbox)>.3 or (p.bbox[0]<=cx<=p.bbox[2] and p.bbox[1]<=cy<=p.bbox[3]) for p in parents):
            continue
        parents.append(SimpleNamespace(bbox=box,confidence=.35))
        missed.append(proposal)
    grade_candidates=list(parts.predict(frame))
    anatomy_model = geometry or parts
    candidates=list(geometry.predict(frame)) if geometry is not None else grade_candidates[:]
    primary_count=len(candidates)
    height,width=frame.shape[:2]
    crops=[]
    for p in parents[:32]:
        if any(box_iou(p.bbox, previous) > .5 for previous in [item[3] for item in crops]):
            continue
        supported = {c.region for c in candidates if contained_overlap(c.bbox, p.bbox) > .8}
        if supported == {'Head', 'Body', 'Tail'}:
            continue
        x1,y1,x2,y2=p.bbox
        pad=max(12,(x2-x1)*.08,(y2-y1)*.08)
        x1,y1=max(0,int(x1-pad)),max(0,int(y1-pad))
        x2,y2=min(width,int(x2+pad)),min(height,int(y2+pad))
        if x2-x1<16 or y2-y1<16:
            continue
        crops.append((frame[y1:y2,x1:x2],x1,y1,p.bbox))
    for offset in range(0,len(crops),crop_batch):
        batch=crops[offset:offset+crop_batch]
        results=anatomy_model.model.predict(source=[item[0] for item in batch],conf=.2 if geometry is not None else .04,imgsz=640,
                                    device=anatomy_model.device,verbose=False)
        for result,(_,x,y,_) in zip(results,batch):
            for p in part_detections_from_result(result):
                shifted = replace(p,bbox=(p.bbox[0]+x,p.bbox[1]+y,p.bbox[2]+x,p.bbox[3]+y),
                    mask=tuple((px+x,py+y) for px,py in p.mask) if p.mask else None)
                # Crop retries recover missing regions; they must not add
                # fragments of an already detected anatomical region.
                if not any(c.region == shifted.region and contained_overlap(c.bbox, shifted.bbox) > .6 for c in candidates):
                    candidates.append(shifted)
    # Collapse competing grades for the same anatomical proposal before masks.
    # Its suggested grade remains editable metadata and never gates segmentation.
    kept=[]
    for p in sorted(candidates,key=lambda p:p.confidence,reverse=True):
        if not any(p.region==other.region and box_iou(p.bbox,other.bbox)>.6 for other in kept):
            kept.append(p)
    if geometry is not None:
        # Grading is a separate suggestion. Missing grade evidence never drops
        # an anatomical mask or alters its boundary/confidence.
        for index, part in enumerate(kept):
            matches = [g for g in grade_candidates if g.region == part.region and box_iou(g.bbox, part.bbox) >= .3]
            if matches:
                grade = max(matches, key=lambda g: g.confidence)
                kept[index] = replace(part, source_class_id=grade.source_class_id,
                    source_class_name=grade.source_class_name, grade=grade.grade)
    return (SimpleNamespace(model=True,detect=lambda _:parents,weights_path=getattr(detector,'weights_path','')),
            SimpleNamespace(model=True,infer_crop=lambda _:kept,weights_path=anatomy_model.weights_path),
            {'primary_parts':primary_count,'crop_recovered_parts':len(kept)-primary_count,
             'crop_count':len(crops),'crop_batch_size':crop_batch,'foreground':foreground,
             'foreground_recoveries':len(missed), 'separate_geometry_model': geometry is not None,
             'grading_checkpoint': str(parts.weights_path),
             'anatomy_policy':'All quality grades contribute anatomical evidence; no grade or baseline-category veto.'})
