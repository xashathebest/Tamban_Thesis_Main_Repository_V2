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
R=Path(__file__).resolve().parents[2];O=R/'Model_2_Comparative_Analysis';D=O/'11_Raw_CSV_Data'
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
bar('mean_wall_seconds_decode_and_RLE','CPU wall time: decode + inference + RLE','seconds per image','06_Computational_Performance/wall_time')
bar('reciprocal_images_per_second','CPU throughput: reciprocal mean wall time','images per second','06_Computational_Performance/throughput')
audit=json.loads((O/'12_Evaluation_Scripts/checkpoint_audit.json').read_text(encoding='utf-8'));byname={Path(a['file']).name:a for a in audit}
size=[byname['YOLO26_Model2_V3.pt']['size_bytes']/1e6,byname['ResNet50_Best_Model.pt']['size_bytes']/1e6,byname['efficientnet_maskrcnn_best.pt']['size_bytes']/1e6];params=[11444396,45939613,41428909]
training=pd.DataFrame([{'model':label,'checkpoint':filename,'sha256':byname[filename]['sha256'],'checkpoint_MB':mb,'parameters':n,'best_epoch':epoch,'training_duration':'N/A','training_history':'YOLO history retained' if label=='YOLO26' else 'N/A in checkpoint'} for (_,label,_),filename,mb,n,epoch in zip(specs,['YOLO26_Model2_V3.pt','ResNet50_Best_Model.pt','efficientnet_maskrcnn_best.pt'],size,params,[17,2,14])]);training.to_csv(D/'checkpoint_provenance.csv',index=False)
environment={'device':'CPU','threads':3,'image_size_requested':1024,'batch':1,'prediction_floor':.001,'operating_confidence':.25,'mask_iou':.5,'model_NMS_iou':.7,'max_detections':100,'mask_binarization_threshold':.5,'warmup':'not standardized; first image run separately','timing':'sequential full-image wall time including image decode, model inference, postprocess and RLE; system contention possible','python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'test_annotation_sha256':hashlib.file_digest((DATA/'test.coco.json').open('rb'),'sha256').hexdigest()}
(O/'12_Evaluation_Scripts/evaluation_protocol.json').write_text(json.dumps(environment,indent=2),encoding='utf-8')
yhist=pd.DataFrame(byname['YOLO26_Model2_V3.pt']['tamban_benchmark_v3']['history']);yhist.to_csv(D/'yolo_historical_training_history.csv',index=False)
if len(yhist):
    fig,ax=plt.subplots(figsize=(8,5));ax.plot(yhist.epoch,yhist.val_mask_ap,color=specs[0][2],marker='o',markersize=3);ax.set(xlabel='Training epoch',ylabel='Historical validation mask AP50–95',title='YOLO26 historical validation trajectory');ax.grid(alpha=.2);save(fig,'04_Training_Comparison/yolo_validation_history')
import torch
ycheckpoint=torch.load(R/'Models _matrix/YOLO26_Model2_V3.pt',map_location='cpu',weights_only=False)
native=pd.DataFrame(ycheckpoint['train_results']);native.to_csv(D/'yolo_native_training_history.csv',index=False);del ycheckpoint
if 'train/seg_loss' in native and 'val/seg_loss' in native:
    fig,ax=plt.subplots(figsize=(8,5));ax.plot(native.epoch,native['train/seg_loss'],label='Training',color='#2878bd');ax.plot(native.epoch,native['val/seg_loss'],label='Validation',color='#d5902a');ax.set(xlabel='Recorded epoch',ylabel='YOLO native segmentation loss',title='YOLO26 historical native loss');ax.legend();ax.grid(alpha=.2);save(fig,'04_Training_Comparison/yolo_native_segmentation_loss')
for values,title,unit,name in [(size,'Checkpoint file size','MB (decimal)','file_size'),(params,'Model parameters','Parameters','parameter_count')]:
    fig,ax=plt.subplots(figsize=(7.5,4.8))
    for i,((_,lab,c),x) in enumerate(zip(specs,values)):ax.bar(i,x,color=c);ax.annotate(f'{x:,.1f}',(i,x),xytext=(0,4),textcoords='offset points',ha='center')
    ax.set_xticks(range(3),[s[1] for s in specs]);ax.set(title=title,ylabel=unit);ax.margins(y=.2);save(fig,'06_Computational_Performance/'+name)
def heat(ax,m,norm,vmax):
    mat=m.astype(float);mat[12,12]=np.nan
    if norm:
        for i in range(12):
            den=np.nansum(mat[i]);mat[i]=mat[i]/den*100 if den else np.nan
        mat[12,:]=np.nan # No finite background truth denominator.
    cmap=plt.colormaps['Blues'].copy();cmap.set_bad('#e9e9e9');ax.imshow(mat,cmap=cmap,vmin=0,vmax=vmax,aspect='equal')
    for i in range(13):
        for j in range(13):
            value=mat[i,j];s='–' if np.isnan(value) else (f'{value:.0f}%' if norm else str(int(value)))
            ax.text(j,i,s,ha='center',va='center',fontsize=5.6,color='white' if np.isfinite(value) and value>vmax*.58 else 'black')
    labels=[x.replace('Grade_','').replace('Rejected_','R_') for x in classes]+['Background'];ax.set_xticks(range(13),labels,rotation=55,ha='right',fontsize=7);ax.set_yticks(range(13),labels,fontsize=7);ax.set_xlabel('Predicted');ax.set_ylabel('Actual')
vmax=max(m.max() for m in matrices.values())
for key,label,color in specs:
    for norm in [False,True]:
        fig,ax=plt.subplots(figsize=(10,8));heat(ax,matrices[key],norm,100 if norm else vmax);ax.set_title(label+' — mask-IoU confusion '+('(row percentages)' if norm else '(counts)'));save(fig,f'02_Confusion_Matrices/Normalized/{label}' if norm else f'02_Confusion_Matrices/{label}/confusion')
for norm in [False,True]:
    fig,axes=plt.subplots(1,3,figsize=(21,7.5))
    for ax,(key,label,color) in zip(axes,specs):heat(ax,matrices[key],norm,100 if norm else vmax);ax.set_title(label)
    fig.suptitle('Class-agnostic one-to-one mask matching, IoU ≥ 0.50; confidence ≥ 0.25');save(fig,'02_Confusion_Matrices/Side_by_Side/'+('normalized' if norm else 'counts'))
for metric in ['precision','recall','F1']:
    fig,ax=plt.subplots(figsize=(8,4.8))
    for _,label,c in specs:
        t=cc[cc.model==label];ax.plot(t.confidence,t[metric],label=label,color=c)
    ax.set(xlabel='Confidence threshold',ylabel=metric,title=f'{metric} versus confidence — mask IoU ≥ 0.50',xlim=(0,1),ylim=(0,1));ax.legend();ax.grid(alpha=.2);save(fig,f'05_Precision_Recall_Curves/{metric}_confidence')
fig,ax=plt.subplots(figsize=(8,5))
for _,label,c in specs:
    t=cc[cc.model==label];ax.plot(t.recall,t.precision,label=label,color=c)
ax.set(xlabel='Recall',ylabel='Precision',title='Micro precision–recall (mask IoU ≥ 0.50)',xlim=(0,1),ylim=(0,1));ax.legend();ax.grid(alpha=.2);save(fig,'05_Precision_Recall_Curves/precision_recall')
for metric in ['precision','recall','F1','mask_AP50_95']:
    fig,ax=plt.subplots(figsize=(12,6));x=np.arange(12)
    for i,(_,label,c) in enumerate(specs):
        p=pc[pc.model==label].set_index('class').reindex(classes);ax.bar(x+(i-1)*.25,p[metric],.25,label=label,color=c)
    ax.set_xticks(x,[c.replace('Grade_','').replace('Rejected_','R_') for c in classes],rotation=55,ha='right');ax.set(ylabel=metric,ylim=(0,1.05),title=f'Per-class {metric}');ax.legend();ax.grid(axis='y',alpha=.2);save(fig,'03_Per_Class_Analysis/'+metric)
fig,ax=plt.subplots(figsize=(7,5))
for _,label,c in specs:ax.scatter(df.loc[label,'recall'],df.loc[label,'precision'],s=90,label=label,color=c)
ax.set(xlabel='Recall',ylabel='Precision',xlim=(0,1),ylim=(0,1),title='Precision versus recall — fixed confidence 0.25');ax.legend();ax.grid(alpha=.2);save(fig,'09_Overall_Model_Comparison/precision_recall_scatter')
fig,ax=plt.subplots(figsize=(7,5))
for _,label,c in specs:ax.scatter(df.loc[label,'mean_wall_seconds_decode_and_RLE'],df.loc[label,'mask_mAP50_95'],s=90,label=label,color=c)
ax.set(xlabel='CPU wall seconds / image, including decode and RLE',ylabel='Mask AP50–95',title='Segmentation AP versus observed CPU processing time');ax.legend();ax.grid(alpha=.2);save(fig,'09_Overall_Model_Comparison/mask_ap_vs_wall_time')
fig,ax=plt.subplots(figsize=(8,5));metrics=['precision','recall','F1','mask_mAP50','mask_mAP75','mask_mAP50_95'];x=np.arange(len(metrics))
for i,(_,label,c) in enumerate(specs):ax.bar(x+(i-1)*.25,df.loc[label,metrics],.25,label=label,color=c)
ax.set_xticks(x,['Precision','Recall','F1','Mask AP50','Mask AP75','Mask AP50–95'],rotation=30,ha='right');ax.set(ylabel='Score',ylim=(0,1.05),title='Model comparison on common provisional test split');ax.legend();ax.grid(axis='y',alpha=.2);save(fig,'09_Overall_Model_Comparison/grouped_metrics')
comparison=[('Precision','precision'),('Recall','recall'),('F1','F1'),('Mask AP50–95','mask_mAP50_95'),('Matched mask IoU','mean_matched_mask_IoU')]
fig,ax=plt.subplots(figsize=(10,4.5));ax.axis('off');cells=[]
for title,col in comparison:
    row=df[col];winner=row.idxmax();cells.append([title,winner,f'{row[winner]:.3f}'])
tab=ax.table(cellText=cells,colLabels=['Measure','Observed leader','Score'],cellLoc='center',loc='center');tab.auto_set_font_size(False);tab.set_fontsize(11);tab.scale(1,1.8)
ax.set_title('Provisional test leaders — independent conveyor validation still needed',pad=22);save(fig,'10_Final_Model_Recommendation/provisional_leaders')
availability=pd.DataFrame([('Independent test','N/A','Fish/specimen independence and complete historical training memberships unverified'),('Background true negatives / accuracy','N/A','No natural finite background true-negative denominator'),('Inference-only, preprocessing and postprocessing time','N/A','Recorded wall time combines decoding, inference and mask RLE'),('GPU latency and end-to-end conveyor FPS','N/A','No target-device, camera-to-display paired replay'),('CPU/GPU utilization and peak RAM/VRAM','N/A','Not measured under a controlled protocol'),('Training loss history for both Mask R-CNN models','N/A','Not retained in provided best checkpoints'),('Training duration comparison','N/A','Comparable complete durations not retained'),('Condition-specific overlap, lighting, orientation performance','N/A','Independent condition-specific ground-truth strata not supplied'),('Mask boundary expert agreement','N/A','No independently adjudicated boundary annotations')],columns=['measure','status','reason']);availability.to_csv(D/'availability.csv',index=False)
with pd.ExcelWriter(O/'Model_2_Comparison.xlsx',engine='openpyxl') as w:
    for name,t in [('Overall',df.reset_index()),('Per class',pc),('Confidence curves',cc),('Per image',per_image),('Class support',counts.reset_index()),('Training and checkpoints',training),('YOLO training history',yhist),('Unavailable measures',availability)]+[(f'{label} confusion',pd.DataFrame(matrices[key],index=classes+['Background'],columns=classes+['Background']).reset_index()) for key,label,_ in specs]:t.to_excel(w,sheet_name=name,index=False)
    for sh in w.book:
        sh.freeze_panes='B2';sh.auto_filter.ref=sh.dimensions
        from openpyxl.utils import get_column_letter
        for i,col in enumerate(sh.columns,1):sh.column_dimensions[get_column_letter(i)].width=min(32,max(13,max(len(str(c.value or '')) for c in list(col)[:100])+2))
print('ALL DONE',flush=True)
