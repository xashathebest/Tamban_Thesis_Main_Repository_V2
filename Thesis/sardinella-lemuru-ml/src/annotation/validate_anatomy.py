"""Validate geometry independently of grades on the immutable primary holdout.

An accepted model supplies Head/Body/Tail geometry only. This never promotes
its quality predictions or changes the graded active-learning incumbent.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import time

import cv2
import numpy as np

from src.annotation.masks import segmentation_to_mask
from src.annotation.store import AnnotationStore
from src.inference.part_model import part_detections_from_result
from src.api.annotation_automation import _native_part_mask


def evaluate(model, documents, store, device):
    totals={region:{'gt':0,'predictions':0,'matches':0,'iou_sum':0.} for region in ('body','head','tail')}
    classes={c['id']:c for c in store.classes()['classes']}
    for document in documents:
        frame=store.frame(document['id'])
        result=model.predict(frame,conf=.2,imgsz=640,device=device,verbose=False)[0]
        predictions=part_detections_from_result(result)
        for region,stats in totals.items():
            gt=[segmentation_to_mask(a['segmentation'],document['height'],document['width']).astype(bool) for a in document['annotations'] if classes[a['class_id']].get('region')==region]
            masks=[_native_part_mask(p,frame.shape[:2]) for p in predictions if p.region.lower()==region]
            masks=[m for m in masks if m is not None]
            stats['gt']+=len(gt);stats['predictions']+=len(masks)
            pairs=[]
            for i,a in enumerate(gt):
                for j,b in enumerate(masks):
                    intersection=np.count_nonzero(a&b)
                    if intersection:
                        pairs.append((intersection/max(1,np.count_nonzero(a|b)),i,j))
            used_gt,used_pred=set(),set()
            for iou,i,j in sorted(pairs,reverse=True):
                if i in used_gt or j in used_pred: continue
                used_gt.add(i);used_pred.add(j)
                stats['iou_sum']+=iou
                stats['matches']+=int(iou>=.5)
    for stats in totals.values():
        stats['mean_iou']=stats['iou_sum']/max(1,stats['gt'])
        stats['recall_50']=stats['matches']/max(1,stats['gt'])
        stats['precision_50']=stats['matches']/max(1,stats['predictions'])
    return totals


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--activate',action='store_true')
    args=parser.parse_args()
    from src.annotation.primary_baseline import primary_profile, dataset_id
    from src.preprocessing.dataset_utils import project_root
    from ultralytics import YOLO
    import torch
    store=AnnotationStore();profile=primary_profile(store)
    if not profile or profile['status']!='ready':raise ValueError('Verified primary baseline required.')
    docs=[store.get_revision(d['id'], 1) for d in store._selected()
          if dataset_id(d)==profile['dataset_id'] and d.get('split') in {'val','valid'}]
    if not docs:raise ValueError('Independent baseline validation set is missing.')
    incumbent=project_root()/'models/yolo_parts/yolo26n_seg_exp4/weights/exp-4.pt'
    candidate=Path(args.candidate).resolve()
    evidence={'baseline_sha256':profile['source_sha256'],'validation_images':[{'id':d['id'],'image_sha256':d['image_sha256'],'revision':1} for d in docs],
        'candidate_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'incumbent_sha256':hashlib.sha256(incumbent.read_bytes()).hexdigest(),
        'scope':'Anatomical geometry only, grades ignored. Greedy same-anatomy mask matching at IoU 0.5; unmatched ground truth contributes zero IoU.',
        'validated_at':time.time()}
    for label,path in [('incumbent',incumbent),('candidate',candidate)]:
        evidence[label]=evaluate(YOLO(str(path)),docs,store,0 if torch.cuda.is_available() else 'cpu')
        print(label,json.dumps(evidence[label]),flush=True)
    evidence['accepted']=all(evidence['candidate'][r]['gt']>0 and all(evidence['candidate'][r][m]>=evidence['incumbent'][r][m] for m in ('mean_iou','recall_50','precision_50')) for r in ('body','head','tail')) and sum(evidence['candidate'][r]['mean_iou']-evidence['incumbent'][r]['mean_iou'] for r in ('body','head','tail'))/3>=.005
    evidence['accepted'] = bool(evidence['accepted'])
    output=Path(args.output);output.parent.mkdir(exist_ok=True,parents=True)
    output.write_text(json.dumps(evidence,indent=2))
    if args.activate and evidence['accepted']:
        target=store.root/'learning'/'anatomy'/evidence['candidate_sha256']/ 'geometry.pt'
        target.parent.mkdir(exist_ok=True,parents=True)
        if not target.exists():shutil.copy2(candidate,target)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=evidence['candidate_sha256']:raise ValueError('Checkpoint changed during validation.')
        descriptor={'checkpoint':str(target),'version':'anatomy-'+evidence['candidate_sha256'][:16],'evidence':str(output.resolve()),**evidence}
        with store.connection(write=True) as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES ('validated_anatomy_model',?)",(json.dumps(descriptor),))
        print('Activated validated anatomical geometry; graded incumbent unchanged.',flush=True)
    print('accepted',evidence['accepted'],flush=True)


if __name__=='__main__':main()
