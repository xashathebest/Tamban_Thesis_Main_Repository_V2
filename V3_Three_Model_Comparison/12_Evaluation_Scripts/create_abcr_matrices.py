from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[2];O=R/'V3_Three_Model_Comparison';D=O/'11_Raw_CSV_Data';P=O/'02_Confusion_Matrices'/'ABCR_Grade_Matrices';P.mkdir(parents=True,exist_ok=True)
models=[('yolo','YOLO26'),('resnet','ResNet50'),('efficientnet','EfficientNet')]; labels=['A','B','C','Rejected','Background'];matrices={}
for key,name in models:
 src=pd.read_csv(D/f'{key}_confusion_counts.csv',index_col=0);expected=[f'Grade_{g}_{p}' for g in 'ABC' for p in ['Body','Head','Tail']]+[f'Rejected_{p}' for p in ['Body','Head','Tail']]+['Background'];assert list(src.index)==expected and list(src.columns)==expected
 v=src.values; groups=[range(0,3),range(3,6),range(6,9),range(9,12),range(12,13)]
 matrix=np.array([[v[np.ix_(list(a),list(b))].sum() for b in groups] for a in groups],dtype=int);assert matrix[:4,:].sum()==2039 and matrix.sum()==v.sum();matrices[name]=matrix
 pd.DataFrame(matrix,index=labels,columns=labels).rename_axis('Actual grade').to_csv(P/f'{name}_ABCR_counts_with_background.csv')
 normalized=np.full((5,5),np.nan);den=matrix[:4].sum(axis=1);normalized[:4]=np.divide(matrix[:4]*100.,den[:,None],out=np.zeros((4,5)),where=den[:,None]!=0);pd.DataFrame(normalized,index=labels,columns=labels).rename_axis('Actual grade').to_csv(P/f'{name}_ABCR_row_percent_with_background.csv',na_rep='N/A')
def plot(ax,m,mode):
 if mode=='counts':data=m.astype(float);data[-1,-1]=np.nan; ticks=labels;title='Counts, including unmatched parts'
 elif mode=='percent':
  data=np.full((5,5),np.nan);den=m[:4].sum(axis=1);data[:4]=np.divide(m[:4]*100.,den[:,None],out=np.zeros((4,5)),where=den[:,None]!=0);ticks=labels;title='Row %, including missed parts'
 else:data=m[:4,:4].astype(float);ticks=labels[:4];title='Matched parts only (counts)'
 cmap=plt.colormaps['Blues'].copy();cmap.set_bad('#e8e8e8');limit=100 if mode=='percent' else np.nanmax(data);ax.imshow(data,cmap=cmap,vmin=0,vmax=max(limit,1))
 for i in range(data.shape[0]):
  for j in range(data.shape[1]):
   v=data[i,j];s='N/A' if np.isnan(v) else f'{v:.1f}%' if mode=='percent' else f'{v:.0f}';ax.text(j,i,s,ha='center',va='center',fontsize=11,color='white' if np.isfinite(v) and v>limit*.55 else 'black')
 ax.set_xticks(range(len(ticks)),ticks,rotation=30,ha='right');ax.set_yticks(range(len(ticks)),ticks);ax.set_xlabel('Predicted grade');ax.set_ylabel('Actual grade');ax.set_title(title)
def save(fig,p):fig.savefig(p.with_suffix('.png'),dpi=200,bbox_inches='tight');fig.savefig(p.with_suffix('.svg'),bbox_inches='tight');plt.close(fig)
for name,m in matrices.items():
 for mode in ['counts','percent','matched']:
  fig,ax=plt.subplots(figsize=(7.4,6));plot(ax,m,mode);fig.suptitle(f'{name}: A/B/C/Rejected grade confusion — PARTS',fontsize=12);save(fig,P/f'{name}_ABCR_{mode}')
for mode in ['counts','percent','matched']:
 fig,axes=plt.subplots(1,3,figsize=(18,5.8))
 for ax,(name,m) in zip(axes,matrices.items()):plot(ax,m,mode);ax.set_title(name+' — '+ax.get_title(),fontsize=10)
 fig.suptitle('A/B/C/Rejected comparison — part instances, not whole fish');fig.tight_layout();save(fig,P/f'All_Three_Models_ABCR_{mode}')
(P/'README.md').write_text('''# A/B/C/Rejected confusion matrices\n\nThe folder contains an individual matrix for each of the three models and a side-by-side comparison. A, B, C and Rejected combine body, head and tail classes from the existing 12-class matrices. Each observation is an annotated or predicted **part**, not a fish. An A-head matched to an A-tail contributes to the A/A cell: part identity is intentionally collapsed.\n\n- `counts`: 5 × 5 matrix includes Background. Actual rows and predicted columns; the Background column is missed annotations and the Background row is unmatched predictions. Background/background is undefined.\n- `percent`: each actual grade row is divided by its total including missed annotations; the Background row has no meaningful denominator.\n- `matched`: 4 × 4 grade matrix excludes unmatched annotations and predictions, so it does not show misses or extra detections.\n- CSV files contain the 5 × 5 counts and row percentages.\n\nAll matrices reuse class-agnostic, score-ordered, one-to-one mask matching at confidence 0.25 and IoU 0.50. Aggregating matched parts by grade does not recompute matching after grade collapse.\n\n**Whole-fish grades are not established here.** The available reference annotations identify part classes but contain no verified fish identity linking the body, head and tail, nor an independent whole-fish grade. A valid whole-fish matrix needs fish-level reference grades and part-to-fish associations (or separately annotated fish crops) evaluated with a defined grading rule.\n''',encoding='utf8')
print('Created per-model and combined grade matrices; annotation totals:',{k:int(v[:4,:].sum()) for k,v in matrices.items()})
