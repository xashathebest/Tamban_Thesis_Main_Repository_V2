"""Only deserialize checked, in-repository first-party registry entries. Other files are inventoried as data."""
from pathlib import Path
import hashlib, json, csv, sys
import torch, numpy as np
from ultralytics import YOLO
from ultralytics.nn.modules.head import Segment
out=Path(__file__).resolve().parent
models=Path("models").resolve()
rows=[]
for row in csv.DictReader((out.parent/"live_stability_audit/checkpoints.csv").open(encoding="utf8")):
    if not row['id'] in ('yolo26m_partdet','yolo26_v3_seg','fish_parent_detector'): continue
    p=Path(row['path']).resolve()
    assert p.is_relative_to(models)
    digest=hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
    assert digest == row["sha256"]
    ckpt=torch.load(p,weights_only=False,map_location="cpu")
    model=ckpt.get("ema") or ckpt['model']
    head=model.model[-1]
    args=ckpt.get("train_args",{})
    print(row["id"],type(model).__name__,type(head).__name__,len(model.names),args.get('imgsz'),list(ckpt),flush=True)
    results=dict(id=row['id'],file=str(p),sha256=digest,model=type(model).__name__,head=type(head).__name__,
        mask_head=bool(hasattr(head,'proto')),params=sum(p.numel() for p in model.parameters()),
        yaml={k:model.yaml.get(k) for k in ('scale','yaml_file','nc')},classes=model.names,
        train={k:args.get(k) for k in ('task','model','data','imgsz','name','project','epochs','save_dir')},
        ckpt={k:ckpt.get(k) for k in ('date','epoch','best_fitness','version','best_epoch','best_ap','dataset_fingerprint','run_id')})
    assert (row['id']=='yolo26_v3_seg') == results['mask_head']
    if row["id"]=='yolo26_v3_seg':
        assert len(model.names)==12 and args.get('imgsz')==1024
    if row["id"]=='yolo26m_partdet':
        assert args.get('task')=='detect' and args.get('imgsz')==768
    rows.append(results)
assert len(rows)==3
(out/'verified_weights.json').write_text(json.dumps(rows,indent=2,default=str))
