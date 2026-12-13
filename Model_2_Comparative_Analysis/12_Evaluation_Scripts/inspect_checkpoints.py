from pathlib import Path
import torch, gc, json, hashlib
root=Path(__file__).resolve().parents[2]
out=root/'Model_2_Comparative_Analysis';out.mkdir(exist_ok=True)
records=[]
for path in sorted((root/'Models _matrix').glob('*.pt')):
    ck=torch.load(path,map_location='cpu',weights_only=False)
    row={'file':str(path),'size_bytes':path.stat().st_size,'sha256':hashlib.file_digest(path.open('rb'),'sha256').hexdigest(),'keys':list(ck.keys())}
    for k in ['kind','epoch','best_metric','best_epoch','categories','class_names','cfg','config','metadata','fingerprint','val_metrics','tamban_benchmark_v3','train_args','train_metrics']:
        if k in ck: row[k]=ck[k]
    model=ck.get('ema') or ck.get('model')
    if isinstance(model,torch.nn.Module):row.update(model_type=type(model).__name__,names=getattr(model,'names',None),parameters=sum(p.numel() for p in model.parameters()))
    elif isinstance(model,dict):row['state_dict_keys_sample']=list(model)[:15]
    row['history_length']=len(ck.get('history') or [])
    if ck.get('train_results'):row['training_result_keys']=list(ck['train_results'])
    records.append(row); print(path.name, {k:str(v)[:2000] for k,v in row.items() if k not in ('tamban_benchmark_v3','train_args')},flush=True)
    del ck,model;gc.collect()
(out/'12_Evaluation_Scripts/checkpoint_audit.json').write_text(json.dumps(records,indent=2,default=str),encoding='utf-8')
