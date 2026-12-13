"""Three existing whole-fish checkpoints, same 332-image development holdout."""
from evaluate_common_models import ROOT,OUT,RAW,PROJECT,sha,save
import json
from pathlib import Path
import time
import sys
from analysis_metrics import evaluate

def main():
    import cv2
    import torch
    import numpy as np
    from ultralytics import YOLO
    torch.set_num_threads(4)
    dataset=PROJECT/'notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/dataset'
    truth=[]
    for path in sorted((dataset/'images/val').glob('*')):
        if path.suffix.lower() not in {'.jpg','.jpeg','.png'}:continue
        im=cv2.imread(str(path));h,w=im.shape[:2]; boxes=[]
        for line in (dataset/'labels/val'/path.with_suffix('.txt').name).read_text().splitlines():
            cid,x,y,bw,bh=map(float,line.split());boxes.append([(x-bw/2)*w,(y-bh/2)*h,(x+bw/2)*w,(y+bh/2)*h])
        truth.append({'image':path.name,'boxes':boxes,'labels':[0]*len(boxes),'image_sha256':sha(path)})
    if len(truth)!=332 or sum(len(r['boxes']) for r in truth)!=2501:
        raise ValueError('Dataset membership differs from the recorded 332 images / 2501 fish; review before evaluation.')
    save(RAW/'common_model1_truth.json',truth)
    save(RAW/'common_model1_protocol.json',{'scope':'internal development validation; prior exposure and specimen independence unknown',
        'images':332,'fish_boxes':2501,'device':'cpu','torch_threads':4,'image_size':768,
        'confidence':.70,'prediction_floor':.001,'iou_matching':.5,'iou_nms':.7,'max_det':132,
        'ap':'101 recall points, IoU .50:.05:.95; custom evaluator',
        'timing':'predict wall time including preprocessing/forward/postprocessing; excludes decoding and model load',
        'independent_test':False,'warmup_images':3})
    results=[]
    for version,name in [('V1','model1_v1_backup.pt'),('V2','model1_v2_yolo26s_best.pt'),('V3','model1_v3_finetuned_best.pt')]:
        path=PROJECT/'models/fish_detector/weights'/name;before=sha(path);model=YOLO(str(path))
        options={'imgsz':768,'conf':.001,'iou':.7,'max_det':132,'device':'cpu','verbose':False,'save':False}
        first=cv2.imread(str(dataset/'images/val'/truth[0]['image']))
        for _ in range(3):model.predict(first,**options)
        predictions=[]
        for i,row in enumerate(truth):
            im=cv2.imread(str(dataset/'images/val'/row['image']));started=time.perf_counter();result=model.predict(im,**options)[0]
            elapsed=(time.perf_counter()-started)*1000;b=result.boxes
            predictions.append({'image':row['image'],'boxes':b.xyxy.cpu().tolist(),'scores':b.conf.cpu().tolist(),
                'labels':[0]*len(b),'adapter_wall_ms':elapsed})
            if (i+1)%25==0: print(version,f'{i+1}/{len(truth)}',flush=True)
        save(RAW/f'common_model1_predictions_{version}.json',predictions)
        metrics=evaluate(truth,predictions,['Fish'],confidence=.7,max_det=132)
        times=[r['adapter_wall_ms'] for r in predictions]
        results.append({'version':version,'checkpoint_sha256':before,'checkpoint_unchanged':sha(path)==before,
            'metrics':metrics,'mean_adapter_ms':float(np.mean(times)),'median_adapter_ms':float(np.median(times)),
            'adapter_fps':1000/float(np.mean(times))})
        save(RAW/'common_model1_results.json',results)
    print('Model 1 evaluation completed',flush=True)

if __name__=='__main__':main()
