"""Evaluate saved original-resolution masks; never executes model training."""
from pathlib import Path
import json,sys,hashlib,time,platform,collections,os
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
from pycocotools import mask as mu
R=Path(__file__).resolve().parents[2];O=R/'V3_Three_Model_Comparison';D=O/'11_Raw_CSV_Data'
os.environ['YOLO_CONFIG_DIR']=str(O/'12_Evaluation_Scripts/runtime_settings');os.environ['YOLO_OFFLINE']='true'
DATA=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets');coco=COCO(str(DATA/'test.coco.json'))
categories=sorted(coco.dataset['categories'],key=lambda x:x['id']);classes=[c['name'] for c in categories]; assert [c['id'] for c in categories]==list(range(1,13))
specs=[('yolo','YOLO26','#2878bd'),('resnet','ResNet50','#e68b29'),('efficientnet','EfficientNet','#37a267')]
for p in ['01_Performance_Metrics','02_Confusion_Matrices/EfficientNet','02_Confusion_Matrices/ResNet50','02_Confusion_Matrices/YOLO26','02_Confusion_Matrices/Normalized','02_Confusion_Matrices/Side_by_Side','03_Per_Class_Analysis','04_Training_Comparison','05_Precision_Recall_Curves','06_Computational_Performance','07_Segmentation_Comparison','08_Error_Analysis','09_Overall_Model_Comparison','10_Final_Model_Recommendation','11_Raw_CSV_Data']: (O/p).mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.size':10,'savefig.dpi':300,'axes.spines.top':False,'axes.spines.right':False})
def save(fig,path):
    path=O/path;fig.savefig(path.with_suffix('.png'),dpi=300,bbox_inches='tight');fig.savefig(path.with_suffix('.svg'),bbox_inches='tight');plt.close(fig)
def rle(seg,h,w):
    if isinstance(seg,list):return mu.merge(mu.frPyObjects(seg,h,w))
    if isinstance(seg['counts'],list):return mu.frPyObjects(seg,h,w)
    return {'size':seg['size'],'counts':seg['counts'].encode('ascii') if isinstance(seg['counts'],str) else seg['counts']}
def iou_masks(dt,gt):
    if not dt or not gt:return np.zeros((len(dt),len(gt)))
    return np.asarray(mu.iou(dt,gt,[0]*len(gt)))
rows=[];perclass=[];matrices={};curves=[];matches=[];allpred={};times={};image_stats=[];evals={}
for key,label,color in specs:
    lines=[json.loads(x) for x in (D/f'{key}_predictions.jsonl').read_text(encoding='utf-8').splitlines()]; ids=[x['image_id'] for x in lines];assert len(ids)==150 and len(set(ids))==150 and set(ids)==set(coco.getImgIds()),(key,len(ids))
    allpred[key]=[p for line in lines for p in line['predictions']];times[key]=[line['elapsed_seconds_including_decode_rle'] for line in lines]
    # COCO segm detections omit bbox so the evaluator derives mask area from RLE.
    for typ in ['segm','bbox']:
        p=[({k:v for k,v in x.items() if k!='bbox'} if typ=='segm' else {k:v for k,v in x.items() if k!='segmentation'}) for x in allpred[key]]
        det=coco.loadRes(p);ev=COCOeval(coco,det,typ);ev.params.imgIds=sorted(ids);ev.params.maxDets=[1,10,100];ev.evaluate();ev.accumulate();ev.summarize();evals[key,typ]=ev
    # Class-aware score-ranked mask matching, and separately class-agnostic confusion matching.
    matrix=np.zeros((13,13),dtype=np.int64); counters={c:{'tp':0,'fp':0,'fn':0} for c in range(1,13)};events=[];ious=[]
    grouped=collections.defaultdict(list)
    for p in allpred[key]:
        if p['score']>=.001:grouped[p['image_id']].append(p)
    for im in coco.dataset['images']:
        imageid=im['id']; ann=coco.loadAnns(coco.getAnnIds(imgIds=[imageid],iscrowd=False));pred=sorted(grouped[imageid],key=lambda x:-x['score'])[:100]
        g=[rle(x['segmentation'],im['height'],im['width']) for x in ann];p=[rle(x['segmentation'],im['height'],im['width']) for x in pred];overlap=iou_masks(p,g); used=set();used_cm=set();image_tp=image_fp=0
        for i,d in enumerate(pred):
            eligible=[j for j,a in enumerate(ann) if j not in used and a['category_id']==d['category_id'] and overlap[i,j]>=.5]
            j=max(eligible,key=lambda j:overlap[i,j]) if eligible else None
            if j is not None:used.add(j)
            events.append((float(d['score']),j is not None,d['category_id']))
            if d['score']>=.25:
                cid=d['category_id'];counters[cid]['tp' if j is not None else 'fp']+=1
                if j is not None:ious.append(float(overlap[i,j]));image_tp+=1
                else:image_fp+=1
                eligible_cm=[j for j in range(len(ann)) if j not in used_cm and overlap[i,j]>=.5]
                cmj=max(eligible_cm,key=lambda j:overlap[i,j]) if eligible_cm else None
                if cmj is None:matrix[12,cid-1]+=1
                else:used_cm.add(cmj);matrix[ann[cmj]['category_id']-1,cid-1]+=1
        for j,a in enumerate(ann):
            # The confidence-ranked loop has claimed low-score truth too; threshold-specific
            # FNs follow threshold-specific TP counts, not the final used set.
            if j not in used_cm:matrix[a['category_id']-1,12]+=1
        image_stats.append({'model':label,'image_id':imageid,'truth_instances':len(ann),'tp':image_tp,'fp':image_fp,'fn':len(ann)-image_tp})
    for cid,c in counters.items():
        support=len(coco.getAnnIds(catIds=[cid],imgIds=ids,iscrowd=False));c['fn']=support-c['tp']; tp,fp,fn=c['tp'],c['fp'],c['fn']
        ap=evals[key,'segm'].eval['precision'][:,:,cid-1,0,2];ap=ap[ap>-1]
        perclass.append({'model':label,'class':classes[cid-1],'support':support,**c,'precision':tp/(tp+fp) if tp+fp else np.nan,'recall':tp/(tp+fn) if tp+fn else np.nan,'F1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else np.nan,'mask_AP50_95':float(ap.mean()) if len(ap) else np.nan})
    total={k:sum(x[k] for x in counters.values()) for k in ['tp','fp','fn']};tp,fp,fn=total.values();se=evals[key,'segm'].stats;be=evals[key,'bbox'].stats
    rows.append({'model':label,'precision':tp/(tp+fp),'recall':tp/(tp+fn),'F1':2*tp/(2*tp+fp+fn),'mask_mAP50':se[1],'mask_mAP75':se[2],'mask_mAP50_95':se[0],'box_mAP50':be[1],'box_mAP50_95':be[0],'mean_matched_mask_IoU':float(np.mean(ious)) if ious else np.nan,'mean_matched_Dice':float(np.mean([2*x/(1+x) for x in ious])) if ious else np.nan,'TP':tp,'FP':fp,'FN':fn,'false_detection_rate':fp/(tp+fp),'missed_detection_rate':fn/(tp+fn),'mean_wall_seconds_decode_and_RLE':float(np.mean(times[key])),'median_wall_seconds_decode_and_RLE':float(np.median(times[key])),'reciprocal_images_per_second':1/float(np.mean(times[key]))})
    matrices[key]=matrix;pd.DataFrame(matrix,index=classes+['Background'],columns=classes+['Background']).to_csv(D/f'{key}_confusion_counts.csv')
    events.sort(key=lambda x:-x[0]);truth_count=len(coco.dataset['annotations'])
    for threshold in np.linspace(0,1,101):
        chosen=[e for e in events if e[0]>=threshold];t=sum(e[1] for e in chosen);f=len(chosen)-t;n=truth_count-t;curves.append({'model':label,'confidence':threshold,'precision':t/(t+f) if t+f else np.nan,'recall':t/truth_count,'F1':2*t/(2*t+f+n) if 2*t+f+n else np.nan})
    print(label,'done',rows[-1],flush=True)
df=pd.DataFrame(rows).set_index('model');pc=pd.DataFrame(perclass);cc=pd.DataFrame(curves);per_image=pd.DataFrame(image_stats)
df.reset_index().to_csv(D/'overall_metrics.csv',index=False);pc.to_csv(D/'per_class_metrics.csv',index=False);cc.to_csv(D/'confidence_curves.csv',index=False);per_image.to_csv(D/'per_image_counts.csv',index=False)
counts=pc.groupby('class')['support'].first();counts.to_csv(D/'ground_truth_class_support.csv')
colors={label:color for _,label,color in specs}
fig,ax=plt.subplots(figsize=(12,5));ax.bar(np.arange(12),counts.reindex(classes),color='#657b90');ax.set_xticks(range(12),[c.replace('Grade_','').replace('Rejected_','R_') for c in classes],rotation=55,ha='right');ax.set(ylabel='Ground-truth masks',title='Test split: per-class mask support');ax.grid(axis='y',alpha=.2);save(fig,'03_Per_Class_Analysis/ground_truth_support')
def bar(col,title,unit,path):
    fig,ax=plt.subplots(figsize=(7.5,4.8))
    for i,(key,label,color) in enumerate(specs):
        x=df.loc[label,col];ax.bar(i,x,color=color,width=.62);ax.annotate(f'{x:.3f}' if x<10 else f'{x:,.1f}',(i,x),xytext=(0,4),textcoords='offset points',ha='center')
    ax.set_xticks(range(3),[s[1] for s in specs]);ax.set(title=title,ylabel=unit);ax.grid(axis='y',alpha=.2);ax.margins(y=.2);save(fig,path)
for col,title in [('precision','Precision'),('recall','Recall'),('F1','F1 score'),('mask_mAP50','Mask AP50'),('mask_mAP75','Mask AP75'),('mask_mAP50_95','Mask AP50–95'),('box_mAP50','Box AP50'),('mean_matched_mask_IoU','Mean matched mask IoU'),('mean_matched_Dice','Mean matched Dice')]:bar(col,title,'Score',f'01_Performance_Metrics/{col}')
for col,title in [('TP','True positives'),('FP','False positives'),('FN','False negatives'),('false_detection_rate','False detection rate'),('missed_detection_rate','Missed detection rate')]:bar(col,title,'Rate' if 'rate' in col else 'Instance count',f'08_Error_Analysis/{col}')
# Timing differs by hardware and is not compared.

fig,ax=plt.subplots(figsize=(9,5))
xx=np.arange(3); width=.23
for j,(metric,title) in enumerate([('precision','Precision'),('recall','Recall'),('F1','F1')]):
    ax.bar(xx+(j-1)*width,[df.loc[label,metric] for _,label,_ in specs],width,label=title)
ax.set_xticks(xx,[label for _,label,_ in specs]);ax.set_ylim(0,1);ax.set_ylabel('Score');ax.set_title('Fixed-threshold comparison');ax.legend();save(fig,'09_Overall_Model_Comparison/precision_recall_f1')
fig,ax=plt.subplots(figsize=(14,6))
xx=np.arange(12);width=.25
for j,(_,label,color) in enumerate(specs):
    values=pc[pc.model==label].set_index('class').reindex(classes)['recall']
    ax.bar(xx+(j-1)*width,values,width,label=label,color=color)
ax.set_xticks(xx,classes,rotation=55,ha='right');ax.set_ylim(0,1);ax.set_ylabel('Recall');ax.set_title('Recall by class');ax.legend();save(fig,'03_Per_Class_Analysis/recall_by_class')
