from pathlib import Path
import hashlib,json,math,collections
import numpy as np,pandas as pd
from openpyxl import load_workbook
R=Path(__file__).resolve().parents[2];O=R/'Model_2_Comparative_Analysis';D=O/'11_Raw_CSV_Data'
DATA=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets');gt=json.loads((DATA/'test.coco.json').read_text(encoding='utf8'))
classes=[c['name'] for c in sorted(gt['categories'],key=lambda x:x['id'])];counts=collections.Counter(a['category_id'] for a in gt['annotations']);audit=json.loads((O/'12_Evaluation_Scripts/checkpoint_audit.json').read_text(encoding='utf8'));checks=[]
for model in audit:
    p=Path(model['file']);h=hashlib.file_digest(p.open('rb'),'sha256').hexdigest();assert h==model['sha256'],p;checks.append({'check':'checkpoint SHA-256 unchanged','file':str(p),'passed':True})
summary=pd.read_csv(D/'overall_metrics.csv').set_index('model');pc=pd.read_csv(D/'per_class_metrics.csv')
for key,label in [('yolo','YOLO26'),('resnet','ResNet50'),('efficientnet','EfficientNet')]:
    data=[json.loads(line) for line in (D/f'{key}_predictions.jsonl').read_text(encoding='utf8').splitlines()];ids=[x['image_id'] for x in data];assert len(ids)==150 and len(set(ids))==150 and set(ids)==set(i['id'] for i in gt['images'])
    selected=sum(p['score']>=.25 for im in data for p in im['predictions']);m=pd.read_csv(D/f'{key}_confusion_counts.csv',index_col=0);assert list(m.index)==classes+['Background'] and list(m.columns)==classes+['Background']
    assert m.iloc[:12,:].sum(axis=1).tolist()==[counts[i] for i in range(1,13)]
    assert int(m.iloc[:,:12].to_numpy().sum())==selected
    s=summary.loc[label];assert int(s.TP+s.FN)==len(gt['annotations']) and int(s.TP+s.FP)==selected
    assert math.isclose(s.precision,s.TP/(s.TP+s.FP),rel_tol=1e-8) and math.isclose(s.recall,s.TP/(s.TP+s.FN),rel_tol=1e-8)
    assert math.isclose(s.F1,2*s.TP/(2*s.TP+s.FP+s.FN),rel_tol=1e-8)
    each=pc[pc.model==label];assert len(each)==12 and int(each.tp.sum())==int(s.TP) and int(each.fp.sum())==int(s.FP) and int(each.fn.sum())==int(s.FN)
    checks.append({'check':'150 unique test images; class supports, matrix and micro-metrics consistent','model':label,'passed':True})
book=load_workbook(O/'Model_2_Comparison.xlsx',read_only=True);assert len(book.sheetnames)>=8
assert len(list(O.rglob('*.png')))==len(list(O.rglob('*.svg')))
checks.append({'check':'workbook opens; PNG/SVG graph counts match','passed':True,'figure_pairs':len(list(O.rglob('*.png')))})
(O/'12_Evaluation_Scripts/verification.json').write_text(json.dumps(checks,indent=2),encoding='utf8');print(json.dumps(checks,indent=2))
