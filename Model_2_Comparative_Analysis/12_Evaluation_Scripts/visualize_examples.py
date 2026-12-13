"""Balanced, deterministic examples based on common per-image F1—not curated by eye."""
from pathlib import Path
import json,collections
import numpy as np,pandas as pd,cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pycocotools import mask as mu
R=Path(__file__).resolve().parents[2];O=R/'Model_2_Comparative_Analysis';D=O/'11_Raw_CSV_Data';DATA=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets')
coco=json.loads((DATA/'test.coco.json').read_text(encoding='utf8'));images={x['id']:x for x in coco['images']};gt=collections.defaultdict(list)
for a in coco['annotations']:gt[a['image_id']].append(a)
pred={}
for k in ['yolo','resnet','efficientnet']:
    records=[json.loads(line) for line in (D/f'{k}_predictions.jsonl').read_text(encoding='utf8').splitlines()];pred[k]={r['image_id']:r['predictions'] for r in records}
scores=pd.read_csv(D/'per_image_counts.csv');scores['f1']=2*scores.tp/(2*scores.tp+scores.fp+scores.fn).replace(0,np.nan);rank=scores.groupby('image_id').f1.mean().sort_values(kind='stable');ids=[rank.index[0],rank.index[1],rank.index[-2],rank.index[-1]]
names={c['id']:c['name'] for c in coco['categories']};rng=np.random.default_rng(42);palette=rng.integers(45,245,(13,3),dtype=np.uint8)
def mask(seg,h,w):
    if isinstance(seg,list):r=mu.merge(mu.frPyObjects(seg,h,w))
    elif isinstance(seg['counts'],list):r=mu.frPyObjects(seg,h,w)
    else:r={'size':seg['size'],'counts':seg['counts'].encode('ascii') if isinstance(seg['counts'],str) else seg['counts']}
    return mu.decode(r)
def render(img,annotations,score=False):
    out=img.copy();h,w=img.shape[:2]
    for a in annotations:
        if score and a['score']<.25:continue
        m=mask(a['segmentation'],a['segmentation']['size'][0],a['segmentation']['size'][1]) if isinstance(a['segmentation'],dict) else mask(a['segmentation'],a['_height'],a['_width'])
        m=cv2.resize(m,(w,h),interpolation=cv2.INTER_NEAREST)>0;col=palette[a['category_id']];out[m]=(out[m].astype(float)*.60+col*.40).astype(np.uint8)
        cont,_=cv2.findContours(m.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);cv2.drawContours(out,cont,-1,[int(x) for x in col],1)
        if cont:
            x,y,_,_=cv2.boundingRect(max(cont,key=cv2.contourArea));text=str(a['category_id'])+(f':{a["score"]:.2f}' if score else '')
            cv2.putText(out,text,(x,max(9,y)),cv2.FONT_HERSHEY_SIMPLEX,.29,(255,255,255),1,cv2.LINE_AA)
    return out
for rank_i,imageid in enumerate(ids):
    im=images[imageid];orig=cv2.imread(str(DATA/im['file_name']));orig=cv2.cvtColor(orig,cv2.COLOR_BGR2RGB);h,w=orig.shape[:2];size=(720,round(h*720/w));display=cv2.resize(orig,size,interpolation=cv2.INTER_AREA)
    annotations=[dict(a,_height=h,_width=w) for a in gt[imageid]]
    panels=[display,render(display,annotations),render(display,pred['yolo'][imageid],True),render(display,pred['resnet'][imageid],True),render(display,pred['efficientnet'][imageid],True)]
    fig,axes=plt.subplots(1,5,figsize=(22,5))
    for ax,image,title in zip(axes,panels,['Original','Ground truth','YOLO26','ResNet50','EfficientNet']):ax.imshow(image);ax.axis('off');ax.set_title(title)
    mean=rank.loc[imageid];fig.suptitle(f'Image {imageid} — {"lower" if rank_i<2 else "higher"} mean model F1 = {mean:.3f}; score ≥ 0.25; labels are class ID:confidence',fontsize=12)
    from matplotlib.patches import Patch
    legend=[Patch(facecolor=palette[i]/255,label=f'{i} {names[i]}') for i in sorted(names)];fig.legend(handles=legend,loc='lower center',ncol=6,fontsize=7,bbox_to_anchor=(.5,-.07))
    fig.tight_layout();p=O/'07_Segmentation_Comparison'/f'example_{rank_i+1}';fig.savefig(p.with_suffix('.png'),dpi=300,bbox_inches='tight');fig.savefig(p.with_suffix('.svg'),bbox_inches='tight');plt.close(fig)
pd.DataFrame([{'image_id':i,'mean_f1':float(rank.loc[i]),'selection':'lower' if n<2 else 'higher'} for n,i in enumerate(ids)]).to_csv(D/'example_selection.csv',index=False)
