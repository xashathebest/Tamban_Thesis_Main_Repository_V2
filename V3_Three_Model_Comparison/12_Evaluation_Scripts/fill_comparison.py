from pathlib import Path
import json
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[2]; O=R/"V3_Three_Model_Comparison"; D=O/"11_Raw_CSV_Data"
specs=[("yolo","YOLO26","#2878bd"),("resnet","ResNet50","#e68b29"),("efficientnet","EfficientNet","#37a267")]
df=pd.read_csv(D/"overall_metrics.csv").set_index("model");pc=pd.read_csv(D/"per_class_metrics.csv");cc=pd.read_csv(D/"confidence_curves.csv")
classes=list(pc[pc.model=="YOLO26"]["class"]);matrices={key:pd.read_csv(D/f"{key}_confusion_counts.csv",index_col=0).values for key,_,_ in specs}
def save(fig,path):
 p=O/path; p.parent.mkdir(parents=True,exist_ok=True); fig.savefig(p.with_suffix(".png"),dpi=220,bbox_inches="tight");fig.savefig(p.with_suffix(".svg"),bbox_inches="tight");plt.close(fig)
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
fig,ax=plt.subplots(figsize=(8,5));metrics=['precision','recall','F1','mask_mAP50','mask_mAP75','mask_mAP50_95'];x=np.arange(len(metrics))
for i,(_,label,c) in enumerate(specs):ax.bar(x+(i-1)*.25,df.loc[label,metrics],.25,label=label,color=c)
ax.set_xticks(x,['Precision','Recall','F1','Mask AP50','Mask AP75','Mask AP50–95'],rotation=30,ha='right');ax.set(ylabel='Score',ylim=(0,1.05),title='Model comparison on common provisional test split');ax.legend();ax.grid(axis='y',alpha=.2);save(fig,'09_Overall_Model_Comparison/grouped_metrics')
comparison=[('Precision','precision'),('Recall','recall'),('F1','F1'),('Mask AP50–95','mask_mAP50_95'),('Matched mask IoU','mean_matched_mask_IoU')]
fig,ax=plt.subplots(figsize=(10,4.5));ax.axis('off');cells=[]
for title,col in comparison:
    row=df[col];winner=row.idxmax();cells.append([title,winner,f'{row[winner]:.3f}'])
tab=ax.table(cellText=cells,colLabels=['Measure','Observed leader','Score'],cellLoc='center',loc='center');tab.auto_set_font_size(False);tab.set_fontsize(11);tab.scale(1,1.8)
ax.set_title('Provisional test leaders — independent conveyor validation still needed',pad=22);save(fig,'10_Final_Model_Recommendation/provisional_leaders')

identity=json.loads((D/"checkpoint_identity.json").read_text(encoding="utf8")); by={x["model"]:x for x in identity}
fig,ax=plt.subplots(figsize=(7.5,4.8))
for i,(_,label,color) in enumerate(specs):
 value=by[label]["size_bytes"]/1e6;ax.bar(i,value,color=color);ax.annotate(f"{value:.1f}",(i,value),xytext=(0,4),textcoords="offset points",ha="center")
ax.set_xticks(range(3),[label for _,label,_ in specs]);ax.set(title="Checkpoint file size",ylabel="MB (decimal)");ax.margins(y=.2);save(fig,"06_Computational_Performance/checkpoint_file_size")
