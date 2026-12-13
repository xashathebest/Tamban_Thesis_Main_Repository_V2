"""Validate numerical semantics, output pairs, DPI, links and source integrity."""
from __future__ import annotations
import ast
import csv
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
import openpyxl
from audit_repository import ROOT,OUT,RAW,FOLDERS
from analysis_metrics import evaluate,confusion

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    checks=[]
    def check(name,value):
        checks.append({'check':name,'passed':bool(value)})
        if not value:raise AssertionError(name)
    truth=[{'image':'a','boxes':[[0,0,10,10]],'labels':[0]}]
    perfect=[{'image':'a','boxes':[[0,0,10,10]],'labels':[0],'scores':[.9]}]
    result=evaluate(truth,perfect,['Fish','Absent'])
    check('Perfect detection AP/precision/recall/F1 equal one',all(np.isclose(result['overall'][k],1) for k in ['Precision','Recall','F1','mAP50','mAP50_95']))
    check('Absent truth class remains unavailable',result['per_class'][1]['mAP50'] is None)
    empty=[{'image':'a','boxes':[],'labels':[],'scores':[]}]
    z=evaluate(truth,empty,['Fish']);check('No prediction on supported class is measured zero',z['overall']['mAP50']==0 and z['overall']['F1']==0)
    extra=[{'image':'a','boxes':[[20,20,30,30],[0,0,10,10]],'labels':[0,0],'scores':[.95,.9]}]
    r=evaluate(truth,extra,['Fish']);check('High-scoring false positive reduces AP to one half',np.isclose(r['overall']['mAP50'],.5))
    check('Precision denominator includes unmatched prediction',np.isclose(r['overall']['Precision'],.5))
    cm=confusion(truth,extra,1);check('Detection confusion has TP/FP and undefined TN',cm[0,0]==1 and cm[1,0]==1 and np.isnan(cm[-1,-1]))
    for folder in FOLDERS:check('Required folder '+folder,(OUT/folder).is_dir())
    with (OUT/'FIGURE_INDEX.csv').open(encoding='utf-8-sig',newline='') as f:figures=list(csv.DictReader(f))
    for row in figures:
        stem=OUT/row['filename'];ready=OUT/row['ready_filename']
        for ext in ['.png','.svg','.csv','.caption.md']:
            check('Figure artifact '+str(row['figure'])+ext,stem.with_suffix(ext).is_file() and ready.with_suffix(ext).is_file())
            check('Numbered copy matches '+str(row['figure'])+ext,sha(stem.with_suffix(ext))==sha(ready.with_suffix(ext)))
        with Image.open(stem.with_suffix('.png')) as im:
            dpi=im.info.get('dpi',(0,0));check('300 DPI figure '+row['figure'],all(v>=299 for v in dpi))
        xml=ET.parse(stem.with_suffix('.svg'));check('SVG parses '+row['figure'],xml.getroot().tag.endswith('svg'))
        with stem.with_suffix('.csv').open(encoding='utf-8-sig',newline='') as f:
            check('Figure CSV row count '+row['figure'],sum(1 for _ in csv.DictReader(f))==int(row['data_rows']))
    book=openpyxl.load_workbook(OUT/'10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx',read_only=True,data_only=True)
    check('Excel includes figure index and request ledger','Figure_Index' in book.sheetnames and 'Request_Coverage' in book.sheetnames)
    sheets=len(book.sheetnames);book.close()
    for name in ['README.md','EXECUTIVE_SUMMARY.md','MODEL_COMPARISON_REPORT.md','DATA_AVAILABILITY_REPORT.md','FIGURE_INDEX.md']:
        text=(OUT/name).read_text(encoding='utf-8');check('Nonempty report '+name,len(text)>100)
        check('No unexpected control characters in '+name,not any(ord(c)<32 and c not in '\n\r\t' for c in text))
        for link in re.findall(r'\]\(([^)]+)\)',text):
            if '://' not in link:check('Local report link '+link,(OUT/link.split('#')[0]).exists())
    metadata=json.loads((RAW/'checkpoint_metadata.json').read_text())
    for item in metadata:check('Principal checkpoint preserved '+item['path'],sha(ROOT/item['path'])==item['sha256'])
    for f in ['common_model1_results.json','common_model2_results.json']:
        records=json.loads((RAW/f).read_text());check('Three completed checkpoints '+f,len(records)==3)
        check('Post-inference hashes unchanged '+f,all(r['checkpoint_unchanged'] for r in records))
    source_changes=[]
    with (RAW/'source_fingerprints.csv').open(encoding='utf-8-sig',newline='') as f:
        for item in csv.DictReader(f):
            if not (ROOT/item['path']).is_file() or sha(ROOT/item['path'])!=item['sha256']:source_changes.append(item['path'])
    check('Fingerprinted source/evidence files preserved',not source_changes)
    # Parse, without creating bytecode in the source repository.
    for p in (OUT/'13_Reproducible_Scripts').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    receipt={'status':'passed','checks':len(checks),'figure_sets':len(figures),'workbook_sheets':sheets,
        'source_changes_since_fingerprint':source_changes,'checks_detail':checks}
    (RAW/'verification_results.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    manifest=[]
    for path in sorted(OUT.rglob('*')):
        if path.is_file() and 'runtime_settings' not in path.parts and path.name!='output_manifest.csv':
            manifest.append({'path':path.relative_to(OUT).as_posix(),'bytes':path.stat().st_size,'sha256':sha(path)})
    with (RAW/'output_manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['path','bytes','sha256']);writer.writeheader();writer.writerows(manifest)
    print(json.dumps({k:v for k,v in receipt.items() if k!='checks_detail'}),flush=True)

if __name__=='__main__':main()
