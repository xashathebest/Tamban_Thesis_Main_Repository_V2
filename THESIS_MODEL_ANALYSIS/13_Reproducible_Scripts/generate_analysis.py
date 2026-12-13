"""Generate thesis figures and numerical tables from audited repository evidence.

Run after audit_repository.py, audit_datasets.py and the optional inference scripts.
Every figure has a CSV, a caption, a 300-DPI PNG and a vector SVG.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

from audit_repository import ROOT, OUT, RAW, FOLDERS, rel
os.environ['MPLCONFIGDIR']=str(OUT/'13_Reproducible_Scripts/runtime_settings/matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from analysis_metrics import evaluate,confusion

PROJECT=ROOT/'Thesis/sardinella-lemuru-ml'
COLORS={'V1':'#7B6BA8','V2':'#247BA0','V3':'#D17A22','EfficientNet':'#8E6C8A','RCNN':'#2A9D8F','YOLO':'#E9A03B',
        'Class A':'#2878B5','Class B':'#59A14F','Class C':'#E6A23C','Rejected':'#C44E52','Ungraded':'#888888','Undetected':'#444444'}
MODEL_NAMES={'effnetv2m_retinanet':'EfficientNet','fasterrcnn_r50fpn_v2':'RCNN','yolo26m_partdet':'YOLO'}
GRADES=['Class A','Class B','Class C','Rejected']
FIGURES=[]
TABLES={}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.titlesize':13,
    'axes.labelsize':11,'legend.fontsize':9,'figure.dpi':120,'savefig.dpi':300,
    'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def json_save(path,value):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(value,indent=2,default=str),encoding='utf-8')
def table(name,df):
    df=pd.DataFrame(df);TABLES[name]=df
    df.to_csv(OUT/'10_Summary_Tables'/f'{name}.csv',index=False,encoding='utf-8-sig')
    return df
def figure(folder,name,fig,data,caption,interpretation,sources,scope='development evidence'):
    target=OUT/folder/name;target.parent.mkdir(parents=True,exist_ok=True)
    fig.tight_layout()
    fig.savefig(target.with_suffix('.png'),dpi=300,bbox_inches='tight',facecolor='white')
    fig.savefig(target.with_suffix('.svg'),bbox_inches='tight',facecolor='white')
    plt.close(fig)
    frame=pd.DataFrame(data);frame.to_csv(target.with_suffix('.csv'),index=False,encoding='utf-8-sig')
    index=len(FIGURES)+1
    srcs=[str(s) for s in sources]
    caption_text=f'Figure {index}. {caption}\n\nInterpretation: {interpretation}\n\nEvidence scope: {scope}.\n\nSources:\n'+''.join(f'- `{s}`\n' for s in srcs)
    target.with_suffix('.caption.md').write_text(caption_text,encoding='utf-8')
    ready=OUT/'11_Thesis_Ready_Figures'/f'Fig_{index:03d}_{name}'
    for ext in ['.png','.svg','.csv','.caption.md']:shutil.copy2(target.with_suffix(ext),ready.with_suffix(ext))
    FIGURES.append({'figure':index,'filename':target.relative_to(OUT).as_posix(),
        'ready_filename':ready.relative_to(OUT).as_posix(),'caption':caption,'interpretation':interpretation,
        'scope':scope,'data_sources':'; '.join(srcs),'data_rows':len(frame)})
    TABLES[f'Fig_{index:03d}']=frame

def bars(folder,name,df,columns,title,ylabel,caption,interpretation,sources,limit=None,label='model'):
    fig,ax=plt.subplots(figsize=(max(7,len(columns)*1.5),4.8));x=np.arange(len(columns));width=.78/max(len(df),1);annotations=[]
    for i,(_,row) in enumerate(df.iterrows()):
        vals=[row.get(c,np.nan) for c in columns];model=str(row[label]);pos=x+(i-(len(df)-1)/2)*width
        b=ax.bar(pos,vals,width,label=model,color=COLORS.get(model,plt.cm.tab10(i%10)))
        if len(df)*len(columns)<=20:
            annotations.extend(ax.bar_label(b,fmt='%.3f' if limit else '%.1f',padding=3,fontsize=8))
    labels={'mAP50':'mAP@50','mAP50_95':'mAP@50–95','map50':'mAP@50','map50_95':'mAP@50–95',
        'accuracy_all_labeled_fish':'Accuracy including\nabstentions','automatic_coverage':'Automatic\ncoverage',
        'Ungraded_rate_all_truth':'Ungraded\nrate','Undetected_or_unresolved_rate':'Undetected /\nunresolved rate',
        'baseline_width_px':'Before width','corrected_width_px':'Corrected maximum','median_width_px':'Median width',
        'missed_fish':'Missed fish','tp':'True positives','fp':'False positives',
        'size_MB_decimal':'Checkpoint size','parameters':'Parameters','latency_ms':'Adapter latency'}
    ax.set_xticks(x,[labels.get(c,c.replace('_',' ')) for c in columns]);ax.set_ylabel(ylabel);ax.set_title(title,pad=16);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1));ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    if limit:ax.set_ylim(*limit)
    else:ax.set_ylim(bottom=0)
    # Stagger only labels whose rendered extents would actually collide.
    fig.tight_layout();fig.canvas.draw();placed=[]
    for annotation in annotations:
        for _ in range(15):
            box=annotation.get_window_extent(fig.canvas.get_renderer()).expanded(1.06,1.15)
            if not any(box.overlaps(other) for other in placed):break
            px,py=annotation.get_position();annotation.set_position((px,py+7));fig.canvas.draw()
        placed.append(annotation.get_window_extent(fig.canvas.get_renderer()).expanded(1.06,1.15))
    figure(folder,name,fig,df,caption,interpretation,sources)

def heatmap(folder,name,matrix,row_names,col_names,title,caption,interpretation,sources,vmax=None):
    matrix=np.asarray(matrix,dtype=float);fig,ax=plt.subplots(figsize=(max(7,len(col_names)*.7),max(4.4,len(row_names)*.48)))
    cmap=plt.cm.Blues.copy();cmap.set_bad('#E5E5E5')
    im=ax.imshow(matrix,cmap=cmap,vmin=0,vmax=vmax,aspect='auto')
    ax.set_xticks(range(len(col_names)),col_names,rotation=45,ha='right');ax.set_yticks(range(len(row_names)),row_names)
    ax.set_title(title,pad=16)
    for (i,j),v in np.ndenumerate(matrix):
        text='N/A' if np.isnan(v) else (f'{v:.2f}' if vmax==1 else f'{v:g}')
        ax.text(j,i,text,ha='center',va='center',fontsize=8,color='white' if np.isfinite(v) and v>(vmax or np.nanmax(matrix) or 1)*.6 else '#202020')
    fig.colorbar(im,ax=ax,shrink=.8)
    data=[{'row':r,'column':c,'value':matrix[i,j]} for i,r in enumerate(row_names) for j,c in enumerate(col_names)]
    figure(folder,name,fig,data,caption,interpretation,sources)

def model1():
    src=PROJECT/'models/fish_detector/comparison_v2_v3/summary.json';s=read(src)
    oldpath=PROJECT/'notebooks/Tamban_Model1_Retrain/Model1_V1_vs_V2_Comparison/metrics/comparison_summary.csv'
    old=pd.read_csv(oldpath);old['F1_derived_from_recorded_PR']=2*old.precision*old.recall/(old.precision+old.recall)
    table('model1_historical_v1_v2',old)
    bars('01_Model_1_Comparison/Comparative_Graphs','historical_v1_v2_ap',old,['mAP50','mAP50_95'],
        'Model 1: historical V1/V2 validation','Average precision (0–1)',
        'Historical V1 and V2 detection AP on the earlier shared validation cohort.',
        'V2 improves both AP measures on this cohort. These values cannot be spliced into the later V2/V3 cohort as a three-version ranking.',[rel(oldpath)],(0,1.12))
    current=pd.DataFrame([{'model':m.upper(),**{k:v for k,v in d.items() if isinstance(v,(int,float,str,bool))}} for m,d in s['models'].items()])
    current['FPS_inference_stage_only']=1000/current.inference_ms_mean
    table('model1_historical_v2_v3',current)
    bars('01_Model_1_Comparison/Comparative_Graphs','historical_v2_v3_metrics',current,
        ['precision','recall','f1','map50','map50_95'],'Model 1: 332-image development validation','Score (0–1)',
        'Recorded V2/V3 comparison; confidence 0.70 for P/R/F1 and IoU 0.50 for matches.',
        'V3 gains 7.56 percentage points of recall and 6.17 points of F1; AP50–95 gains 4.47 points. Validation exposure limits generalization claims.',[rel(src)],(0,1.12))
    bars('08_Error_Analysis','model1_historical_detection_errors',current,['tp','fp','missed_fish'],
        'Model 1: recorded detection outcomes','Fish/detections (count)',
        'Recorded true positives, false positives and missed fish in 2,501 ground-truth instances.',
        'V3 has 189 more matches, 19 fewer false positives, and 189 fewer misses at the fixed operating confidence.',[rel(src)])
    for model,d in s['models'].items():
        matrix=[[d['tp'],d['missed_fish']],[d['fp'],np.nan]]
        heatmap(f'01_Model_1_Comparison/{model.upper()}',f'{model}_historical_detection_matrix',matrix,
            ['Fish truth','Background / unmatched'],['Fish prediction','Background / missed'],
            f'Model 1 {model.upper()}: detection outcome matrix',
            'Detection matrix at confidence 0.70; background/background has no defined true-negative count.',
            'This is a detection outcome matrix, not binary image-classification accuracy.',[rel(src)])
    dates=[]
    for date,versions in s['per_capture_date'].items():
        for m,d in versions.items():dates.append({'capture_date':date,'model':m.upper(),**d})
    dates=pd.DataFrame(dates);table('model1_by_capture_date',dates)
    fig,ax=plt.subplots(figsize=(8,4.6))
    for m,g in dates.groupby('model'):ax.plot(g.capture_date,g.recall,marker='o',label=m,color=COLORS[m])
    ax.set(ylabel='Recall at confidence 0.70',xlabel='Capture date (YYYYMMDD)',ylim=(0,1.05),title='Recall differs strongly by acquisition date');ax.legend();ax.grid(alpha=.2)
    figure('08_Error_Analysis','model1_capture_date_recall',fig,dates,
        'Recorded recall by capture date for V2 and V3.',
        'Most recall improvement occurs in 2026-11-06 captures; the 209 September images remain near 50% recall. The one-image November 4 stratum is too small for a general claim.',[rel(src)])
    cp=PROJECT/'notebooks/Tamban_Model1_Retrain/Model1_V1_vs_V2_Comparison/metrics/counting_thresholds.csv'
    counts=pd.read_csv(cp);table('model1_count_thresholds',counts)
    fig,axes=plt.subplots(1,2,figsize=(10,4.5))
    for m,g in counts.groupby('model'):
        axes[0].plot(g.confidence,g.MAE,marker='.',label=m,color=COLORS[m]);axes[1].plot(g.confidence,g.exact_accuracy,marker='.',label=m,color=COLORS[m])
    axes[0].set(ylabel='Mean absolute count error (fish/image)',ylim=(0,None));axes[1].set(ylabel='Exact count agreement',ylim=(0,1))
    for ax in axes:ax.set_xlabel('Confidence threshold');ax.legend();ax.grid(alpha=.2)
    fig.suptitle('Historical counting threshold sensitivity (validation)')
    figure('01_Model_1_Comparison/Comparative_Graphs','counting_confidence_sensitivity',fig,counts,
        'Historical V1/V2 count error and exact-count agreement across recorded thresholds.',
        'Detection AP and correct counts measure different behavior. Threshold selection on validation is a tuning result, not independent test performance.',[rel(cp)])
    newpath=RAW/'common_model1_results.json'
    if newpath.exists():
        results=read(newpath);rows=[];curves=[];truth=read(RAW/'common_model1_truth.json')
        for item in results:
            m=item['version'];metrics=item['metrics'];rows.append({'model':m,**metrics['overall'],
                'latency_ms':item['mean_adapter_ms'],'FPS_adapter':item['adapter_fps']})
            curves.extend({'model':m,**r} for r in metrics['curves'])
            pred=read(RAW/f'common_model1_predictions_{m}.json')
            mat=confusion(truth,pred,1,.7,132)
            heatmap(f'01_Model_1_Comparison/{m}',f'{m.lower()}_common_confusion',mat,['Fish','Background'],['Fish','Background'],
                f'{m}: common development confusion',f'{m} detection outcome matrix on the same 332 development images.',
                'No true-negative background count exists; detector metrics include missed and unmatched instances.',[rel(newpath)])
            table(f'model1_{m.lower()}_per_image',metrics['per_image'])
        df=table('model1_common_development',rows)
        bars('01_Model_1_Comparison/Comparative_Graphs','three_version_common_metrics',df,
            ['Precision','Recall','F1','mAP50','mAP50_95'],'All Model 1 versions: common development cohort','Score (0–1)',
            'Fresh V1/V2/V3 evaluation with the same 332 images, image size 768 and confidence 0.70.',
            'This provides a within-cohort comparison of all three versions. It remains development validation; AP uses the documented 101-point implementation.',[rel(newpath)],(0,1.12))
        draw_curves('01_Model_1_Comparison/Comparative_Graphs','model1_common',pd.DataFrame(curves),[rel(newpath)])
    return current

def draw_curves(folder,prefix,curves,sources):
    table(prefix+'_curves',curves)
    for x,y,name,title in [('confidence','f1_micro','confidence_f1','Confidence versus micro F1'),
        ('recall_micro','precision_micro','precision_recall','Micro precision–recall operating curve')]:
        fig,ax=plt.subplots(figsize=(7,4.8))
        for m,g in curves.groupby('model',sort=False):ax.plot(g[x],g[y],label=m,color=COLORS.get(m),linewidth=2)
        ax.set(xlabel=x.replace('_',' ').capitalize(),ylabel=y.replace('_',' ').capitalize(),xlim=(0,1),ylim=(0,1.04),title=title);ax.legend();ax.grid(alpha=.2)
        figure(folder,prefix+'_'+name,fig,curves,
            title+' at IoU 0.50 on the stated development cohort.',
            'Curves recompute class-aware matches from saved predictions over 101 confidence thresholds. These are micro operating curves, distinct from interpolated macro AP; choosing a threshold here would tune on this cohort.',sources)

def training():
    metadata=read(RAW/'checkpoint_metadata.json');summaries=[];histories={}
    for i,item in enumerate(metadata):
        model=['V1','V2','V3','EfficientNet','RCNN','YOLO'][i]
        args=item.get('train_args',{})
        history=item.get('train_results')
        row={'model':model,'checkpoint':item['path'],'sha256':item['sha256'],
            'size_MB_decimal':item['size_bytes']/1e6,'parameters':item.get('parameter_count'),
            'training_image_size':args.get('imgsz'),'configured_epochs':args.get('epochs'),
            'selected_epoch_if_recorded':item.get('epoch') if item.get('epoch',-1)>=0 else None,
            'optimizer':args.get('optimizer'),'batch':args.get('batch'),'seed':args.get('seed'),
            'training_dataset_path':args.get('data'),'mosaic':args.get('mosaic'),
            'mixup':args.get('mixup'),'degrees':args.get('degrees'),'scale':args.get('scale'),
            'fliplr':args.get('fliplr'),'hsv_h':args.get('hsv_h'),'hsv_s':args.get('hsv_s'),'hsv_v':args.get('hsv_v')}
        if isinstance(history,dict) and 'epoch' in history:
            df=pd.DataFrame(history);histories[model]=df
            table(model.lower()+'_training_history',df)
            row['recorded_epochs']=len(df);row['recorded_training_minutes']=float(df.time.iloc[-1])/60 if 'time' in df else None
            ap='metrics/mAP50-95(B)'
            if ap in df:row['best_epoch_from_history']=int(df.loc[df[ap].idxmax(),'epoch'])
            folder=f'01_Model_1_Comparison/{model}' if model.startswith('V') else '02_Model_2_Comparison/YOLO'
            fig,axes=plt.subplots(1,3,figsize=(12,3.9))
            for ax,component in zip(axes,['box','cls','l1']):
                for phase,style in [('train','-'),('val','--')]:
                    key=f'{phase}/{component}_loss'
                    if key in df:ax.plot(df.epoch,df[key],style,label=phase,linewidth=1.4)
                ax.set(title=f'{component.upper()} loss',xlabel='Epoch',ylabel='Native objective (unitless)',ylim=(0,None));ax.legend();ax.grid(alpha=.2)
            fig.suptitle(f'{model}: recorded training and validation objectives')
            figure(folder,model.lower()+'_training_losses',fig,df,
                f'{model} loss history recovered from the checkpoint training log.',
                'Native component losses are plotted separately. Loss scales and datasets differ across runs; a lower native loss alone does not establish a better model.',[item['path']])
            fig,ax=plt.subplots(figsize=(8,4.8))
            for k,label in [('metrics/precision(B)','Precision'),('metrics/recall(B)','Recall'),('metrics/mAP50(B)','mAP50'),('metrics/mAP50-95(B)','mAP50–95')]:
                if k in df:ax.plot(df.epoch,df[k],label=label,linewidth=1.5)
            ax.set(xlabel='Epoch',ylabel='Recorded validation score',ylim=(0,1.04),title=f'{model}: validation scores per epoch');ax.legend();ax.grid(alpha=.2)
            figure(folder,model.lower()+'_epoch_validation',fig,df,
                f'{model} recorded validation precision, recall and average precision by epoch.',
                'Validation curves show development convergence. Their native P/R operating point differs from fixed-confidence re-evaluation; some V1 logs were recorded with val=False and require that caveat.',[item['path']])
        summaries.append(row)
    df=table('checkpoint_training_provenance',summaries)
    fig,ax=plt.subplots(figsize=(8,4.7))
    for m,h in histories.items():
        if m.startswith('V'):ax.plot(h.epoch,h['metrics/mAP50-95(B)'],label=m,color=COLORS[m])
    ax.set(xlabel='Epoch within recorded run',ylabel='Native validation mAP50–95',ylim=(0,1.04),title='Model 1 convergence on version-specific datasets');ax.legend();ax.grid(alpha=.2)
    figure('03_Training_Analysis','model1_convergence_context',fig,pd.concat([h.assign(model=m) for m,h in histories.items() if m.startswith('V')],ignore_index=True),
        'Model 1 validation AP histories; each version retains its own training/validation dataset.',
        'Different starting checkpoints and validation cohorts make these trajectories descriptive rather than a controlled architecture comparison.',[rel(RAW/'checkpoint_metadata.json')])
    bars('09_Computational_Performance','checkpoint_file_sizes',df,['size_MB_decimal'],'Existing checkpoint storage size','MB (decimal)',
        'Serialized checkpoint file size for the six principal models.',
        'File size is observed storage, not peak RAM/VRAM, FLOPs or computational complexity. Serialization precision and stored metadata can affect it.',[rel(RAW/'checkpoint_metadata.json')])
    return df

def model2():
    results=read(RAW/'common_model2_results.json');rows=[];classrows=[];curves=[]
    names=list(read(PROJECT/'models/MODEL_REGISTRY.json')['models'][1]['class_names'].values())
    # Registry class_names is serialized in source ID order, explicitly sort IDs.
    mapping=read(PROJECT/'models/MODEL_REGISTRY.json')['models'][1]['class_names'];names=[mapping[str(i)] for i in range(12)]
    for item in results:
        m=MODEL_NAMES[item['model_id']]
        for split,result in item['splits'].items():
            truth=read(RAW/f'common_model2_truth_{split}.json');pred=read(RAW/f'common_model2_predictions_{item["model_id"]}_{split}.json')
            detail=evaluate(truth,pred,names,.25,100)
            for key in ['Precision','Recall','mAP50','mAP50_95']:
                if not np.isclose(detail['overall'][key],result['metrics']['overall'][key]):
                    raise AssertionError(f'Independent metric implementation disagrees for {m}/{split}/{key}')
            rows.append({'model':m,'split':split,**detail['overall'],'latency_ms':result['mean_adapter_ms'],
                'FPS_adapter':result['adapter_fps'],'parameters':item.get('parameter_count'),'images':result['images']})
            classrows.extend({'model':m,'split':split,**r} for r in detail['per_class'])
            curves.extend({'model':m,'split':split,**r} for r in detail['curves'])
            if split=='test':
                heatmap(f'02_Model_2_Comparison/{m}',m.lower()+'_part_confusion',confusion(truth,pred,12,.25,100),
                    names+['Background'],names+['Background'],f'{m}: part-detection confusion (development test)',
                    'Class-agnostic IoU 0.50 confusion association at confidence 0.25; background accounts for unmatched detections/labels.',
                    'This diagnostic measures anatomical-part labels. It does not measure final fish grades, and Grade A has no test instances.',[rel(RAW/'common_model2_results.json')])
    df=table('model2_common_development',rows);perclass=table('model2_per_class',classrows)
    for split in ['valid','test']:
        bars('02_Model_2_Comparison/Comparative_Graphs','model2_'+split+'_metrics',df[df.split==split],['Precision','Recall','F1','mAP50','mAP50_95'],
            f'Model 2: common {split} cohort (development)','Score (0–1)',
            f'Three trained detectors on the identical local {split} split, 768-pixel requested input and fixed confidence 0.25.',
            'F1 is the mean of available per-class F1 scores; macro P/R, support-weighted metrics and micro curves remain separate. Missing ground-truth classes are excluded, never filled with zero.',[rel(RAW/'common_model2_results.json')],(0,1.12))
    test=df[df.split=='test'];bars('09_Computational_Performance','model2_cpu_adapter_latency',test,['latency_ms'],
        'Model 2: CPU adapter latency on 17 development images','Milliseconds per image',
        'Mean CPU FP32 adapter wall time after three warmups, one traversal per model; four PyTorch threads.',
        'Timing includes preprocessing, model forward and box conversion, and excludes decoding, load, grading, tracking and UI. It cannot be labeled end-to-end conveyor FPS.',[rel(RAW/'common_model2_protocol.json'),rel(RAW/'common_model2_results.json')])
    pc=perclass[perclass.split=='test'];pivot=pc.pivot(index='class',columns='model',values='F1').reindex(index=names,columns=['EfficientNet','RCNN','YOLO'])
    heatmap('02_Model_2_Comparison/Comparative_Graphs','model2_per_class_f1',pivot.values,list(pivot.index),list(pivot.columns),
        'Per-class F1: common development test', 'Per-class fixed-confidence F1 across the three part detectors.',
        'A test class with no ground truth is N/A. Zero-valued scores in supported classes represent measured failure, including the EfficientNet checkpoint behavior.',[rel(RAW/'common_model2_results.json')],1)
    draw_curves('02_Model_2_Comparison/Comparative_Graphs','model2_test',pd.DataFrame(curves).query("split=='test'"),[rel(RAW/'common_model2_results.json')])
    return df

def datasets():
    summary=pd.read_csv(RAW/'dataset_summary.csv');classes=pd.read_csv(RAW/'dataset_class_counts.csv');images=pd.read_csv(RAW/'dataset_images.csv')
    table('dataset_sources',summary);table('annotation_class_distribution',classes)
    chosen=summary[summary.source.str.contains('Dried Fish Quality Grading.v7i.coco-segmentation/',regex=False)]
    fig,axes=plt.subplots(1,2,figsize=(9,4.5));g=chosen.set_index('split').reindex(['train','valid','test'])
    for ax,col,lab in zip(axes,['image_entries','annotations'],['Image entries','Part annotation instances']):
        b=ax.bar(g.index,g[col],color=['#2878B5','#59A14F','#E6A23C']);ax.bar_label(b,fmt='%d');ax.set(ylabel=lab,ylim=(0,float(g[col].max())*1.15))
    fig.suptitle('v7 export: images and part instances have different units')
    figure('05_Dataset_Analysis','v7_split_counts',fig,chosen,
        'Audited v7 train, validation and test image/part-annotation counts.',
        'The 910 image entries comprise 861 train, 32 validation and 17 test images. Part annotations are not whole-fish counts.',[rel(RAW/'dataset_summary.csv')])
    counts=classes[classes.source.str.contains('Dried Fish Quality Grading.v7i.coco-segmentation/',regex=False)]
    p=counts.pivot_table(index='class',columns='split',values='annotations',aggfunc='sum').fillna(0)
    p=p[p.sum(axis=1)>0].reindex(columns=['train','valid','test'])
    heatmap('05_Dataset_Analysis','v7_class_split_distribution',p.values,list(p.index),list(p.columns),
        'v7 source classes by split (annotation counts)', 'Part-and-grade annotation support by v7 split.',
        'Test has no Grade A parts; Grade B contributes only four instances. Image-level grade frequencies cannot be inferred by summing part annotations.',[rel(RAW/'dataset_class_counts.csv')])
    ziprows=summary[summary.source.str.contains('coco.zip::',regex=False)]
    z=ziprows.groupby('cohort')[['image_entries','annotations','polygon_annotations','bbox_only_annotations']].sum().reset_index()
    z['model']=z.cohort.map(lambda x:'Corrected COCO' if 'corrected' in x else 'Auto-label COCO')
    bars('05_Dataset_Analysis','recent_export_annotation_views',z,['image_entries','annotations','polygon_annotations'],
        'Recent COCO export views','Entries / annotations (separate units)',
        'Image and annotation inventories of the original auto-label and corrected ZIP exports.',
        'These are overlapping versions of the same image cohort. Annotation changes must not be described as additional unique photographs or independent test data.',[rel(RAW/'dataset_summary.csv')])
    growth=[]
    for label,path,fields in [('V2 whole-fish cohort','notebooks/Tamban_Model1_Retrain/model1_20261101T161439Z/audit/audit_summary.json',None),
        ('V3 whole-fish cohort','notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/split_manifest.json',None)]:
        d=read(PROJECT/path)
        growth.append({'cohort':label,'images':d.get('cleaned_images',sum(d.get('counts',{}).values())),
            'whole_fish_boxes':d.get('whole_fish_boxes',sum(d.get('box_counts',{}).values())),'source':rel(PROJECT/path)})
    g=pd.DataFrame(growth);table('model1_dataset_evolution',g)
    fig,axes=plt.subplots(1,2,figsize=(10,4.7))
    for ax,key in zip(axes,['images','whole_fish_boxes']):
        b=ax.bar(g.cohort,g[key],color=[COLORS['V2'],COLORS['V3']]);ax.bar_label(b,fmt='%d');ax.set_ylabel(key.replace('_',' '));ax.set_ylim(0,g[key].max()*1.15)
    fig.suptitle('Model 1 dataset revisions change both coverage and density')
    figure('05_Dataset_Analysis','model1_dataset_evolution',fig,g,
        'Recorded V2 and V3 training/validation dataset inventories.',
        'More V3 images do not mean more annotated fish: the cohorts differ in sources, cleanup and density, and V2 includes a test split while V3 has train/validation.',list(g.source))
    ann=pd.read_csv(RAW/'dataset_annotation_geometry.csv');v7=ann[ann.source.str.contains('Dried Fish Quality Grading.v7i.coco-segmentation/',regex=False)]
    geom=v7.groupby('class').agg(annotations=('annotation_id','size'),polygon_count=('has_polygon','sum'),rectangle_like=('rectangle_like_polygon','sum')).reset_index()
    table('v7_segmentation_geometry_audit',geom)
    fig,ax=plt.subplots(figsize=(9,4.6));b=ax.bar(geom['class'],geom.polygon_count,label='Polygon annotations',color='#2878B5');ax.bar(geom['class'],geom.rectangle_like,label='Rectangle-like area ratio',color='#E6A23C');ax.set_xticks(range(len(geom)),geom['class'],rotation=45,ha='right');ax.set(ylabel='Annotation count',title='Polygon presence does not prove detailed segmentation');ax.legend()
    figure('05_Dataset_Analysis','polygon_geometry_audit',fig,geom,
        'Polygon availability and rectangle-like polygon areas in the v7 export.',
        'Polygon-area/bounding-box-area ratios near one flag rectangle-like geometry for review, not an adjudicated segmentation-quality error.',[rel(RAW/'dataset_annotation_geometry.csv')])
    exposure=pd.read_csv(RAW/'historical_training_exposure.csv');exposure=exposure[exposure.source.str.contains('Dried Fish Quality Grading.v7i.coco-segmentation/',regex=False)]
    exposure['split']=exposure.source.map(lambda p:Path(p).parent.name);table('v7_historical_exposure_recomputed',exposure)
    fig,ax=plt.subplots(figsize=(7,4.7));x=np.arange(len(exposure));ax.bar(x,exposure.images,label='Images audited',color='#AFC7D8');b=ax.bar(x,exposure.exact_matches_to_historical_training_manifest,label='Exact historical training hash matches',color='#C44E52');ax.bar_label(b,fmt='%d');ax.set_xticks(x,exposure.split);ax.set(ylabel='Image count',title='Current image-byte exposure audit against historical training');ax.legend()
    figure('05_Dataset_Analysis','historical_training_exposure',fig,exposure,
        'Fresh SHA-256 overlap screen against Other Files/data/training_manifest.csv.',
        'A nonzero exact match establishes exposure to that historical training record. Nonmatching bytes do not establish independence because augmentation, crops and shared specimens may retain lineage.',[rel(RAW/'historical_training_exposure.csv'),'Other Files/data/training_manifest.csv'])
    return summary

def features():
    source=ROOT/'Other Files/data/body_features_per_photo.csv';df=pd.read_csv(source)
    mapping={'A':'Class A','B':'Class B','C':'Class C','Rejected':'Rejected','R':'Rejected'}
    df['grade_label']=df.grade.map(mapping).fillna(df.grade)
    table('historical_photo_grade_features',df)
    selected=['yellow_candidate_ratio','lab_b_mean','glcm_contrast','edge_density_proxy']
    stats=[]
    for feat in selected:
        for grade,g in df.groupby('grade_label'):
            vals=g[feat].dropna();stats.append({'feature':feat,'grade':grade,'records':len(vals),'mean':vals.mean(),'std':vals.std(),'median':vals.median(),'q25':vals.quantile(.25),'q75':vals.quantile(.75)})
    table('photo_grade_feature_statistics',stats)
    for feat,folder,label in [('yellow_candidate_ratio','Color_Features','Yellow-candidate pixel fraction (proxy)'),
        ('lab_b_mean','Color_Features','Mean Lab b* (camera-dependent)'),('glcm_contrast','Defect_Features','GLCM contrast (texture proxy)'),
        ('edge_density_proxy','Defect_Features','Edge-density proxy (not verified crack severity)')]:
        fig,ax=plt.subplots(figsize=(7,4.7));gs=[g for g in GRADES if (df.grade_label==g).any()]
        vals=[df.loc[df.grade_label==g,feat].dropna() for g in gs]
        b=ax.boxplot(vals,tick_labels=[g+f'\n(n={len(v)})' for g,v in zip(gs,vals)],patch_artist=True,showfliers=False)
        for patch,g in zip(b['boxes'],gs):patch.set_facecolor(COLORS[g]);patch.set_alpha(.65)
        ax.set(ylabel=label,title='Historical Body feature distributions by source grade')
        figure('04_Feature_Analysis/'+folder,feat+'_by_grade',fig,df[['source','grade','grade_label',feat]],
            label+' by recorded grade, one row per source/grade aggregate.',
            'These historical measurements describe image-derived associations. They do not establish biological thresholds, confirmed crack frequency, or independent fish-level feature importance; lighting and source grade can confound them.',[rel(source)],'historical exploratory features')
    corrcols=['value_mean','saturation_mean','yellow_candidate_ratio','lab_b_mean','glcm_contrast','glcm_homogeneity','glcm_entropy','edge_density_proxy']
    corr=df[corrcols].corr(method='spearman');fig,ax=plt.subplots(figsize=(8,7));im=ax.imshow(corr,vmin=-1,vmax=1,cmap='RdBu_r');ax.set_xticks(range(len(corr)),corr.columns,rotation=45,ha='right');ax.set_yticks(range(len(corr)),corr.index)
    for (i,j),v in np.ndenumerate(corr.values):ax.text(j,i,f'{v:.2f}',ha='center',va='center',fontsize=8)
    ax.set_title('Spearman correlations: historical source/grade Body features');fig.colorbar(im,ax=ax,shrink=.8)
    figure('04_Feature_Analysis/Feature_Correlation','historical_feature_spearman',fig,corr.reset_index(),
        'Spearman feature correlations across historical source/grade records.',
        'Correlation describes co-variation rather than causal or predictive importance. Repeated source groups and grade/lighting confounding prevent independent significance claims.',[rel(source)],'historical descriptive statistics')
    parts=pd.read_csv(ROOT/'Other Files/data/part_features.csv');body=parts[parts.part=='Body'].copy()
    agg=body.groupby(['source','grade'],as_index=False)[['part_width_px','part_height_px','foreground_area_px_proxy','part_aspect_proxy']].median();table('historical_body_shape_by_source_grade',agg)
    fig,axes=plt.subplots(1,3,figsize=(12,4.3));grades=sorted(agg.grade.unique())
    for ax,key in zip(axes,['part_width_px','part_height_px','foreground_area_px_proxy']):
        vals=[agg.loc[agg.grade==g,key].dropna() for g in grades];ax.boxplot(vals,tick_labels=grades,showfliers=False);ax.set(xlabel='Recorded source grade',ylabel=key,title=key.replace('_',' '))
    fig.suptitle('Historical Body ROI geometry (median per source/grade)')
    figure('04_Feature_Analysis/Morphological_Features','historical_body_geometry',fig,agg,
        'Historical Body-region width, height and foreground-area proxy, aggregated per source and grade.',
        'These pixel-based ROI measurements are not calibrated fish lengths or native whole-fish mask measurements. Resolution and pose can dominate differences.', ['Other Files/data/part_features.csv'],'historical exploratory morphology')
    cal=read(PROJECT/'configs/supporting_feature_calibration.json');rows=[]
    for name,cfg in cal['features'].items():
        v=cfg['validation_metrics'];ci=v['source_group_bootstrap_improvement_90_interval']
        rows.append({'feature':name,'enabled':cfg['enabled'],'calibration_validated':cfg['calibration_validated'],
            'metric':cfg.get('selected_metric'),'records':v['records'],'source_groups':v['source_groups'],
            'brier_gain':v['brier_improvement'],'ci90_low':ci[0],'ci90_high':ci[1],
            'reason':'; '.join(cfg.get('validation_failure_reasons',[]))})
    validation=table('active_feature_validation',rows)
    fig,ax=plt.subplots(figsize=(8,4.7));y=np.arange(len(validation));ax.errorbar(validation.brier_gain,y,
        xerr=[validation.brier_gain-validation.ci90_low,validation.ci90_high-validation.brier_gain],fmt='o',capsize=5,color='#2878B5');ax.axvline(0,color='#C44E52',linestyle='--');ax.set_yticks(y,validation.feature);ax.set(xlabel='Brier improvement versus prior (positive is better)',title='Active feature calibration: recorded 90% source-bootstrap intervals');ax.grid(axis='x',alpha=.2)
    figure('04_Feature_Analysis','active_feature_validation_intervals',fig,validation,
        'Active supporting-feature validation gains and recorded source-bootstrap intervals.',
        'Every interval includes zero, and all enabled/validated flags are false. Configured feature weights therefore do not demonstrate actual grade influence.',['Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json'],'source-validation evidence; no independent biological claim')
    ranges=[]
    for feat,cfg in cal['features'].items():
        for grade,group in cfg.get('class_reference_ranges',{}).items():
            for metric,values in group.get('metrics',{}).items():
                if values.get('available'):ranges.append({'feature':feat,'grade':grade,'metric':metric,**values})
    ref=table('active_feature_reference_ranges',ranges)
    metric='anatomical_width_to_length_ratio';r=ref[ref.metric==metric].set_index('grade').reindex(GRADES).dropna(subset=['median'])
    fig,ax=plt.subplots(figsize=(7,4.8));b=[]
    for grade,row in r.iterrows():b.append({'label':grade,'med':row['median'],'q1':row['q25'],'q3':row['q75'],'whislo':row['q05'],'whishi':row['q95'],'fliers':[]})
    ax.bxp(b,showfliers=False);ax.set(ylabel='Fin-inclusive silhouette width / native length',title='Corrected whole-fish reference geometry (5th–95th whiskers)')
    figure('04_Feature_Analysis/Morphological_Features','corrected_reference_width_length',fig,r.reset_index(),
        'Recorded corrected whole-fish width/length reference quantiles by supplied grade; whiskers are 5th and 95th percentiles.',
        'These distribution summaries use the current measurement protocol. The size validation gate failed, so group separation cannot justify automatic feature grading.',['Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json'],'reference fitting data')
    weights=pd.DataFrame([{'policy':'All three regions','Body':.5,'Head':.3,'Tail':.2},
        {'policy':'Tail unavailable; Body+Head eligible','Body':.625,'Head':.375,'Tail':0}]);table('tail_optional_weights',weights)
    fig,ax=plt.subplots(figsize=(8,4.3));bottom=np.zeros(2)
    for col,c in [('Body','#2878B5'),('Head','#59A14F'),('Tail','#E6A23C')]:
        b=ax.barh(weights.policy,weights[col],left=bottom,label=col,color=c);ax.bar_label(b,labels=[f'{v:.1%}' if v else '' for v in weights[col]],label_type='center');bottom+=weights[col]
    ax.set(xlim=(0,1),xlabel='Effective anatomical evidence weight',title='Configured optional-tail weight redistribution');ax.legend(loc='upper center',bbox_to_anchor=(.5,-.15),ncol=3)
    figure('04_Feature_Analysis/Anatomical_Features','tail_weight_redistribution',fig,weights,
        'Configured Body/Head/Tail weights and their mathematical redistribution when Tail is unavailable.',
        'Both Body and Head remain mandatory. An unobserved Tail is not physical absence; this diagram shows policy arithmetic and supplies no accuracy ablation.',['Thesis/sardinella-lemuru-ml/configs/grading_engine.yaml','Thesis/sardinella-lemuru-ml/src/inference/grading_policy.py'],'implemented policy; not an experiment')
    return validation

def grading():
    path=PROJECT/'results/qa/features1_execution_20261117/evaluation/locked_test_comparison.json';d=read(path);rows=pd.DataFrame(d['rows']);table('historical_fish_level_predictions',rows)
    outcomes=GRADES+['Ungraded','Undetected'];cm=pd.crosstab(rows.true_grade,rows.improved_grade).reindex(index=GRADES,columns=outcomes,fill_value=0)
    heatmap('06_Final_Grading_Evaluation','historical_fish_level_confusion',cm.values,GRADES,outcomes,
        'Historical fish-level safeguard regression (100 annotation-linked fish)',
        'Historical integrated-pipeline confusion matrix with Ungraded and Undetected retained.',
        'Only 45/100 annotated fish receive a correct automatic verdict; 24 abstain and 31 have unresolved/undetected matches. No Grade A labels exist, and specimen/training independence is not established.',[rel(path)])
    metrics=[]
    unmatched=Counter()
    for image in d['images']:unmatched.update(image['unmatched_prediction_counts']['improved'])
    for grade in GRADES:
        support=int((rows.true_grade==grade).sum());tp=int(((rows.true_grade==grade)&(rows.improved_grade==grade)).sum())
        pred=int((rows.improved_grade==grade).sum());fp=pred-tp+unmatched[grade];fn=support-tp
        metrics.append({'grade':grade,'support':support,'tp':tp,'fp_including_unmatched_predictions':fp,'fn_including_abstention_and_undetected':fn,
            'precision':tp/(tp+fp) if support and tp+fp else (0 if support else None),
            'recall':tp/support if support else None,'f1':2*tp/(2*tp+fp+fn) if support else None})
    met=table('historical_fish_per_grade',metrics)
    summary=[]
    for policy in ['baseline','improved']:
        x=d[policy];summary.append({'model':policy,'accuracy_all_labeled_fish':x['accuracy_including_abstentions'],
            'automatic_coverage':x['automatic_coverage'],'selective_accuracy_matched_only':x['selective_accuracy_on_automatic_verdicts'],
            'Ungraded_rate_all_truth':x['abstentions']/x['examples'],
            'Undetected_or_unresolved_rate':x['unresolved_instance_matches']/x['examples'],
            'unmatched_extra_predictions':sum(sum(im['unmatched_prediction_counts'][policy].values()) for im in d['images'])})
    summ=table('historical_integrated_pipeline',summary)
    bars('06_Final_Grading_Evaluation','historical_pipeline_before_after',summ,['accuracy_all_labeled_fish','automatic_coverage','Ungraded_rate_all_truth','Undetected_or_unresolved_rate'],
        'Historical before/after safeguard regression','Fraction of 100 labeled fish',
        'Recorded baseline and improved pipeline outcomes on the same historical fish-level cohort.',
        'The recorded outcomes are unchanged. Selective 100% correctness is restricted to 45 matched automatic verdicts and excludes extra unmatched predictions; it cannot be reported as overall 100% accuracy.',[rel(path)],(0,1.08))
    distributions=[]
    for grade in outcomes:
        distributions.append({'grade':grade,'truth':int((rows.true_grade==grade).sum()),'matched_or_missed_prediction':int((rows.improved_grade==grade).sum()),'extra_unmatched_predictions':unmatched[grade]})
    dist=table('historical_grade_distribution',distributions);fig,ax=plt.subplots(figsize=(9,4.8));x=np.arange(len(dist));w=.26
    for offset,key,color in [(-1,'truth','#2878B5'),(0,'matched_or_missed_prediction','#59A14F'),(1,'extra_unmatched_predictions','#C44E52')]:ax.bar(x+offset*w,dist[key],w,label=key.replace('_',' '),color=color)
    ax.set_xticks(x,dist.grade);ax.set(ylabel='Fish / predictions (count)',title='Historical truth, linked predictions and unmatched extras');ax.legend(fontsize=8)
    figure('06_Final_Grading_Evaluation','historical_grade_distributions',fig,dist,
        'Grade distributions retaining truth-linked outcomes and extra unmatched predictions separately.',
        'Extra unmatched predictions cannot be assigned to a labeled fish or silently discarded from detection-to-grading error accounting.',[rel(path)])
    db=PROJECT/'results/inspection_history.sqlite3';conn=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
    history=pd.read_sql_query('SELECT session_id,track_id,timestamp,final_grade,final_support,evidence_coverage,observed_regions_json,reason_codes_json,processing_time_ms FROM fish_inspections',conn)
    reviews=pd.read_sql_query('SELECT session_id,track_id,previous_grade,manual_grade,source FROM inspection_review_audit',conn);conn.close()
    table('operational_history_observations',history);table('operational_manual_review_inventory',reviews)
    counts=history.final_grade.value_counts().rename_axis('grade').reset_index(name='records');table('operational_history_grade_counts',counts)
    fig,ax=plt.subplots(figsize=(7,4.5));b=ax.bar(counts.grade,counts.records,color=[COLORS.get(g,'#2878B5') for g in counts.grade]);ax.bar_label(b,fmt='%d');ax.set(ylabel='Persisted fish records',title='Observed operational history snapshot (no independent truth)');ax.set_ylim(0,counts.records.max()*1.15)
    figure('06_Final_Grading_Evaluation','operational_history_grade_distribution',fig,counts,
        'Read-only snapshot of persisted fish grades in the local inspection database.',
        'These are operational predictions, potentially including development sessions. A single saved manual review does not form an independent accuracy study; session-to-session specimen reuse is unknown.',[rel(db)],'operational observations; no accuracy claim')
    return summ,met

def current_features():
    source=PROJECT/'results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json'
    records=read(source);rows=[];availability=[]
    for r in records:
        row={k:r.get(k) for k in ['specimen_id','capture_group','source_split','grade','image_sha256','mask_manually_verified']}
        bbox=r['parent_bbox'];row['parent_bbox_area_px2']=(bbox[2]-bbox[0])*(bbox[3]-bbox[1])
        for name,feature in r['native_features'].items():
            row[name+'_reliable']=feature.get('measurement_reliable',False)
            row[name+'_reason']=feature.get('measurement_reason')
            for key,value in feature.get('raw_measurements',{}).items():
                if isinstance(value,(int,float)) and not isinstance(value,bool):row['native_'+name+'_'+key]=value if feature.get('measurement_reliable') else None
        for name,feature in r['features'].items():
            for key,value in feature.get('raw_measurements',{}).items():
                if isinstance(value,(int,float)) and not isinstance(value,bool):row['normalized_'+name+'_'+key]=value if feature.get('measurement_reliable') else None
            availability.append({'feature':name,'grade':r['grade'],'source_split':r['source_split'],
                'reliable':bool(feature.get('measurement_reliable')),'reason':feature.get('measurement_reason')})
        rows.append(row)
    df=table('corrected_whole_fish_feature_records',rows)
    av=pd.DataFrame(availability);avs=av.groupby(['feature','grade']).agg(records=('reliable','size'),reliable_records=('reliable','sum')).reset_index();avs['availability']=avs.reliable_records/avs.records
    table('corrected_feature_availability',avs)
    pivot=avs.pivot(index='feature',columns='grade',values='availability').reindex(columns=GRADES)
    heatmap('04_Feature_Analysis','corrected_feature_availability',pivot.values,list(pivot.index),list(pivot.columns),
        'Measurement availability by feature and supplied grade',
        'Fraction of archived annotated fish records with reliable feature extraction.',
        'Measurement availability is distinct from grading approval. Segmentation masks remain experimental and not manually adjudicated; reliable extraction does not establish biological validity.',[rel(source)],1)
    # Descriptive grade distributions use train export only, and aggregate by source/grade.
    numeric=df.select_dtypes(include='number').columns
    agg=df[df.source_split=='train'].groupby(['capture_group','grade'],as_index=False)[list(numeric)].median()
    table('corrected_train_source_grade_features',agg)
    specs=[('native_size_fish_length_px','Morphological_Features','Native supported length (px)'),
        ('native_size_max_perpendicular_width_px','Morphological_Features','Fin-inclusive transverse width (px)'),
        ('native_size_silhouette_area_px','Morphological_Features','Owned silhouette area (pixel²)'),
        ('normalized_color_yellow_ratio_proxy','Color_Features','Yellow-pixel fraction (normalized proxy)'),
        ('normalized_crack_normalized_crack_count_density','Defect_Features','Canonical dark-line candidate count density'),
        ('normalized_texture_normalized_glcm_entropy','Defect_Features','Canonical GLCM entropy (texture proxy)')]
    for key,folder,label in specs:
        if key not in agg:continue
        grades=[g for g in GRADES if agg.loc[agg.grade==g,key].notna().any()];vals=[agg.loc[agg.grade==g,key].dropna() for g in grades]
        fig,ax=plt.subplots(figsize=(7.5,4.8));boxes=ax.boxplot(vals,tick_labels=[g+f'\n(n={len(v)})' for g,v in zip(grades,vals)],showfliers=False,patch_artist=True)
        for p,g in zip(boxes['boxes'],grades):p.set_facecolor(COLORS[g]);p.set_alpha(.65)
        ax.set(ylabel=label,title='Corrected measurement archive: train-source grade distributions')
        figure('04_Feature_Analysis/'+folder,'corrected_'+key,fig,agg[['capture_group','grade',key]],
            label+' from the corrected whole-fish archive, medians per train source/grade.',
            'Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.',[rel(source)],'historical corrected measurement archive; train export only')
    paired=df[['specimen_id','source_split','grade','parent_bbox_area_px2','native_size_silhouette_area_px']].dropna().copy()
    paired['mask_to_parent_bbox_area_ratio']=paired.native_size_silhouette_area_px/paired.parent_bbox_area_px2
    table('parent_bbox_vs_owned_mask_area',paired)
    fig,ax=plt.subplots(figsize=(7,4.8));ax.scatter(paired.parent_bbox_area_px2,paired.native_size_silhouette_area_px,s=8,alpha=.35,color='#2878B5');mx=max(paired.parent_bbox_area_px2.max(),paired.native_size_silhouette_area_px.max());ax.plot([0,mx],[0,mx],'--',color='#777777',label='Equal areas');ax.set(xlabel='Annotation-derived parent rectangle area (pixel²)',ylabel='Owned native silhouette area (pixel²)',title='Rectangle and owned-mask measurements use different support',xlim=(0,mx*1.03),ylim=(0,mx*1.03));ax.legend()
    figure('04_Feature_Analysis/Morphological_Features','bbox_vs_mask_area_readouts',fig,paired,
        'Paired parent-rectangle and owned-mask area readouts in records with reliable native size.',
        'A bounding rectangle includes background and a silhouette follows visible support. The area difference is a measurement comparison, not mask IoU accuracy or a controlled grading ablation.',[rel(source)],'descriptive paired measurement comparison')
    p=PROJECT/'results/qa/features1_execution_20261117/csv23_saved_mask_geometry_comparison.json';repair=pd.DataFrame(read(p));table('saved_mask_width_repair',repair)
    repair['model']='Fish '+repair.fish_id.astype(str)
    bars('07_Ablation_Study','same_mask_width_repair',repair,['baseline_width_px','corrected_width_px','median_width_px'],
        'Recorded width repair on identical saved masks','Width (pixels)',
        'Paired development regression before/after correcting transverse-width normals on identical masks.',
        'The repair removes inflated longitudinal transects: Fish 1 changes from 1748 to 425.5 px, Fish 7 from 1390.5 to 417.5 px. This verifies a geometry correction on two cases and does not measure grading accuracy.',[rel(p)])
    statuses=[
        ('Bounding boxes vs segmentation masks','descriptive paired areas only','No controlled common expert fish-grade evaluation with both measurement branches.'),
        ('With/without anatomical association','unavailable','No locked, paired real-instance ownership truth and executable saved branch results.'),
        ('Mandatory/optional Tail','implemented policy; accuracy ablation unavailable','Policy weights are executable; independent tail-visibility/condition labels and paired video results are absent.'),
        ('With/without width and size','historical feature exclusion; accuracy effect not established','Current size calibration fails its validation gate and is disabled.'),
        ('With/without color','historical feature exclusion; accuracy effect not established','Current color calibration fails its validation gate and is disabled.'),
        ('With/without defects','historical feature exclusion; accuracy effect not established','Candidate dark lines have no validated defect-cause labels; feature is disabled.'),
        ('With/without weighted grading','unavailable','No matched equal-vote versus weighted fish-level study under locked settings.'),
        ('With/without grade locking','unavailable','No independent annotated per-specimen temporal video and matched replay.'),
        ('Geometry normals before/after repair','recorded controlled measurement regression','Two identical saved masks; quantitative width readouts exist, no accuracy claim.'),
        ('Whole-fish calibration before/after','recorded safeguard regression','100 historical annotation-linked fish; results unchanged; calibration remained excluded.')]
    table('ablation_evidence_status',[{'comparison':a,'status':b,'reason':c} for a,b,c in statuses])

def additional_comparisons():
    # Computational quantities must keep architecture, metric, and timing scopes explicit.
    m2=TABLES['model2_common_development'];params=m2[m2.split=='test'][['model','parameters']]
    bars('09_Computational_Performance','model2_parameter_counts',params,['parameters'],
        'Loaded detector parameter counts','Parameters (count)',
        'Parameter counts from the loaded three Model 2 inference networks.',
        'Parameter count measures stored learned coefficients, not FLOPs, peak memory or measured deployment efficiency. CPU timings are reported separately.',[rel(RAW/'common_model2_results.json')])
    m1=TABLES.get('model1_common_development')
    if m1 is not None:
        bars('09_Computational_Performance','model1_cpu_adapter_latency',m1,['latency_ms'],
            'Model 1: same-cohort CPU adapter latency','Milliseconds per image',
            'Mean model predict wall times on 332 development images, CPU FP32, four threads and three warmups.',
            'These fresh CPU wall times differ in hardware and scope from historical GPU inference-stage means. They exclude image decode, Model 2, grading, tracking and UI.',[rel(RAW/'common_model1_results.json')])
        truth=read(RAW/'common_model1_truth.json');lookup={r['image']:r for r in truth};scenes=[]
        from analysis_metrics import ious
        for row in truth:
            max_iou=0
            for i,box in enumerate(row['boxes']):
                if i: max_iou=max(max_iou,float(max(ious(box,row['boxes'][:i]),default=0)))
            scenes.append({'image':row['image'],'fish_count':len(row['boxes']),
                'scene_count_group':'Single fish' if len(row['boxes'])==1 else ('Multiple fish' if row['boxes'] else 'Empty'),
                'bbox_overlap_proxy':'Pair box IoU >=0.10' if max_iou>=.1 else 'All pair box IoU <0.10', 'max_pair_bbox_iou':max_iou})
        scenes=pd.DataFrame(scenes);table('model1_scene_proxies',scenes);groups=[]
        for m in ['V1','V2','V3']:
            per=TABLES[f'model1_{m.lower()}_per_image'].merge(scenes,left_on='image',right_on='image')
            for field in ['scene_count_group','bbox_overlap_proxy']:
                for group,g in per.groupby(field):
                    tp=g.tp.sum();fp=g.fp.sum();fn=g.fn.sum();groups.append({'model':m,'stratum_type':field,'stratum':group,'images':len(g),'gt_fish':g.gt_instances.sum(),
                        'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/(tp+fn) if tp+fn else None,
                        'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None})
        groups=table('model1_scene_strata',groups)
        if len(groups):
            p=groups[groups.stratum_type=='bbox_overlap_proxy'].pivot(index='stratum',columns='model',values='recall')
            heatmap('08_Error_Analysis','model1_box_overlap_proxy_recall',p.values,list(p.index),list(p.columns),
                'Model 1 recall by ground-truth box-overlap proxy',
                'Recall stratified by whether any pair of ground-truth boxes has IoU at least 0.10.',
                'This is an analysis-defined rectangle-overlap screen, not adjudicated physical overlap severity. Single-fish strata exist only when supported by actual labels.',[rel(RAW/'common_model1_truth.json'),rel(RAW/'common_model1_results.json')],1)
    feature_status=[
        ('Head/Body/Tail grade evidence','active','12 trained grade-part labels; source class confidence is not a calibrated physical-quality probability'),
        ('Optional-tail redistribution','active proposed rule','Body+Head required; Tail unobserved does not imply missing anatomy'),
        ('Whole-fish width/height/area','measured; grading excluded','Current owned-mask protocol; native pixels are not physical units; size gate failed'),
        ('Yellow/brown/dark color proxies','measured; grading excluded','Normalized owned pixel color; no validated biological yellowing cutoff'),
        ('Dark-line/crack candidates','experimental; grading excluded','Candidate geometry/frequency exists; verified cause and severity truth absent'),
        ('Texture/GLCM/LBP','measured; grading excluded','Source-validation interval crosses zero'),
        ('Head integrity / missing anatomy','conditional rule and development regressions','Missing detections alone do not prove physical absence; independently adjudicated accuracy absent'),
        ('Historical Body feature classifier','retained research artifact','docudraft/body_feature_classifier.joblib is not the active three-detector runtime'),
        ('EfficientDet-D3 and YOLOv8n canonical comparison','historical unfinished experiment','N/A metrics from not_trained tables belong to different models, not current r03 checkpoints')]
    table('feature_and_experiment_lifecycle',[{'feature_or_branch':a,'status':b,'interpretation':c} for a,b,c in feature_status])

def finalize():
    index=pd.DataFrame(FIGURES);index.to_csv(OUT/'FIGURE_INDEX.csv',index=False,encoding='utf-8-sig')
    text='# Figure index\n\nEach figure has a 300-DPI PNG, SVG, numerical CSV and caption. Numbered copies are in `11_Thesis_Ready_Figures`. N/A is unavailable, not zero.\n\n'
    for f in FIGURES:
        text+=f'## Figure {f["figure"]}: {f["caption"]}\n\n- Files: [{Path(f["filename"]).name}.png]({f["filename"]}.png), [SVG]({f["filename"]}.svg), [data]({f["filename"]}.csv)\n- Evidence: {f["scope"]}\n- Sources: {f["data_sources"]}\n\n{f["interpretation"]}\n\n'
    (OUT/'FIGURE_INDEX.md').write_text(text,encoding='utf-8')
    workbook=OUT/'10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx'
    with pd.ExcelWriter(workbook,engine='openpyxl') as writer:
        index.to_excel(writer,sheet_name='Figure_Index',index=False)
        for i,(name,frame) in enumerate(TABLES.items(),1):
            sheet=(f'{i:03d}_'+name)[:31];frame.to_excel(writer,sheet_name=sheet,index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
            for cell in sheet[1]:cell.font=__import__('openpyxl').styles.Font(bold=True,color='FFFFFF');cell.fill=__import__('openpyxl').styles.PatternFill('solid',fgColor='24445C')
            for col in sheet.columns:
                letter=col[0].column_letter;sheet.column_dimensions[letter].width=min(48,max(12,len(str(col[0].value or ''))+3))
    print(f'Generated {len(FIGURES)} figure sets, {len(TABLES)} workbook tables.',flush=True)

def main():
    for folder in FOLDERS:(OUT/folder).mkdir(parents=True,exist_ok=True)
    model1();training();model2();datasets();features();grading();current_features();additional_comparisons();finalize()

if __name__=='__main__':main()
