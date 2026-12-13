"""Exact-byte split overlap for the locally prepared COCO dataset only."""
from pathlib import Path
import json,hashlib,collections
root=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets')
out=Path(__file__).resolve().parents[1]/'12_Evaluation_Scripts/split_audit.json'
parts={}
for split in ['train','val','test']:
    j=json.loads((root/f'{split}.coco.json').read_text(encoding='utf8'));d=collections.defaultdict(list);missing=[]
    for im in j['images']:
        p=root/im['file_name']
        if not p.is_file():missing.append(str(p));continue
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        d[h].append(im['file_name'])
    parts[split]={'unique_hashes':len(d),'images':len(j['images']),'missing':missing,'hashes':d}
result={'method':'exact SHA-256 file bytes; no perceptual/physical fish overlap guarantee','split_counts':{s:{k:v for k,v in d.items() if k!='hashes'} for s,d in parts.items()},'overlaps':{}}
for a,b in [('train','test'),('val','test'),('train','val')]:
    overlap=sorted(set(parts[a]['hashes'])&set(parts[b]['hashes']));result['overlaps'][a+'_'+b]={'hash_count':len(overlap),'examples':[{'sha256':h,a:parts[a]['hashes'][h],b:parts[b]['hashes'][h]} for h in overlap[:20]]}
result['limits']='This prepared dataset only; complete training membership of YOLO and all previous runs not verified. Exact-byte disjointness does not establish independence of fish, bursts, or augmented near-duplicates. Grouping is provisional.'
out.write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
