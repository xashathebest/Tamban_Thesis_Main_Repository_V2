"""Checkpoint inventory, source fingerprints and archived numeric predictions."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from audit_repository import ROOT,OUT,RAW,write_csv

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    with (RAW/'repository_inventory.csv').open(encoding='utf-8-sig',newline='') as f:inventory=list(csv.DictReader(f))
    weights=[];sources=[]
    for item in inventory:
        p=ROOT/item['path'];suffix=item['suffix'];name=item['path'];test_fixture=any(s in name for s in ['/tmp/','/pytest','/test_','/basetemp'])
        if suffix in ['.pt','.pth','.joblib','.onnx']:
            weights.append({'path':name,'bytes':int(item['bytes']),'sha256':sha(p),
                'role':'test fixture; exclude from experimental evidence' if test_fixture else
                ('training checkpoint with optimizer/metadata; not an independent model' if '/epoch' in name else 'model artifact; role requires provenance')})
        if not test_fixture and suffix in ['.py','.ipynb','.yaml','.yml','.md','.json','.csv']:
            if '/images/' not in name and '/hard_negatives/' not in name and '/learning_media/' not in name:
                sources.append({'path':name,'bytes':p.stat().st_size,'sha256':sha(p)})
    write_csv(RAW/'all_weight_artifacts.csv',weights)
    write_csv(RAW/'source_fingerprints.csv',sources)
    notebooks=json.loads((RAW/'notebook_evidence.json').read_text(encoding='utf-8'))
    write_csv(RAW/'notebook_execution_inventory.csv',[{'path':n['path'],'cells':len(n['cells']),
        'executed_cells':sum(c.get('execution_count') is not None for c in n['cells']),
        'text_output_blocks':sum(len(c['outputs']) for c in n['cells'])} for n in notebooks])
    for p in RAW.glob('common_model*_predictions_*.json'):
        predictions=json.loads(p.read_text());rows=[]
        for im in predictions:
            for i,(box,score,label) in enumerate(zip(im['boxes'],im['scores'],im['labels'])):
                rows.append({'image':im['image'],'detection_index':i,'class_id':label,'confidence':score,
                    'xmin':box[0],'ymin':box[1],'xmax':box[2],'ymax':box[3],'adapter_wall_ms':im['adapter_wall_ms']})
        write_csv(p.with_suffix('.csv'),rows,['image','detection_index','class_id','confidence','xmin','ymin','xmax','ymax','adapter_wall_ms'])
    log=subprocess.run(['git','log','-40','--date=iso-strict','--format=%h%x09%ad%x09%s'],cwd=ROOT,capture_output=True,encoding='utf-8',errors='replace')
    (RAW/'git_history.tsv').write_text('commit\tdate\tsubject\n'+log.stdout,encoding='utf-8')
    status=subprocess.run(['git','status','--short'],cwd=ROOT,capture_output=True,encoding='utf-8',errors='replace')
    (RAW/'git_worktree_status.txt').write_text(status.stdout,encoding='utf-8')
    print(f'Fingerprinted {len(weights)} weight-like files and {len(sources)} source/evidence files.')

if __name__=='__main__':main()
