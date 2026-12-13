"""Audit real dataset exports, ZIP annotation views, and image-byte lineage."""
from __future__ import annotations
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile
from audit_repository import ROOT, OUT, RAW, write_csv, rel

def lineage(name):
    text = Path(name).name.lower()
    text = re.sub(r'^[0-9a-f]{12}_', '', text)
    text = re.sub(r'\.rf\.[0-9a-f]+', '', text)
    text = re.sub(r'_(jpg|jpeg|png)(\.[a-z]+)?$', '', text)
    return re.sub(r'\.(jpg|jpeg|png)$', '', text)

def digest_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def polygon_area(poly):
    pts = list(zip(poly[::2], poly[1::2]))
    return abs(sum(x*b-a*y for (x,y),(a,b) in zip(pts,pts[1:]+pts[:1])))/2 if len(pts)>2 else 0

def main():
    files = json.loads((RAW/'structured_records.json').read_text(encoding='utf-8'))
    summaries, classes, images, annotations, issues = [], [], [], [], []
    hash_cache = {}
    dataset_sources = []
    for item in files:
        path = item['path']
        if item.get('kind')!='COCO' or any(s in path for s in ['/tmp/','/qa/','/docudraft/','/.audit_tmp/']):
            continue
        if '/annotation_workspace/' in path and '/baseline/' not in path:
            continue
        dataset_sources.append((path, json.loads((ROOT/path).read_text(encoding='utf-8')), None))
    archive_names = ['Fish_Annotations_Cleaned.zip',
        'Thesis/sardinella-lemuru-ml/notebooks/tamban_dataset_corrected.coco.zip',
        'Thesis/sardinella-lemuru-ml/notebooks/version-1-(auto-label-argon).coco.zip']
    archive_handles = []
    for name in archive_names:
        z = zipfile.ZipFile(ROOT/name)
        archive_handles.append(z)
        for member in z.namelist():
            if not member.endswith('.json'):
                continue
            obj=json.loads(z.read(member))
            if isinstance(obj,dict) and 'images' in obj and 'annotations' in obj:
                dataset_sources.append((name+'::'+member,obj,z))
    for source,coco,z in dataset_sources:
        print('Auditing',source,flush=True)
        disk = source.split('::')[0]
        member = source.split('::')[-1]
        split=PurePosixPath(member).parent.name if z else Path(disk).parent.name
        cohort = disk if z else str(PurePosixPath(disk).parent.parent)
        if split not in ['train','valid','val','test']:
            split='unsplit'
        cats={c['id']:c['name'] for c in coco.get('categories',[])}
        counts=Counter(a['category_id'] for a in coco['annotations'])
        by_image=defaultdict(list)
        for a in coco['annotations']: by_image[a['image_id']].append(a)
        ids={im['id'] for im in coco['images']}
        total_poly=0
        for a in coco['annotations']:
            seg=a.get('segmentation')
            has_poly=isinstance(seg,list) and bool(seg) and any(isinstance(p,list) and len(p)>=6 for p in seg)
            area=sum(polygon_area(p) for p in seg if isinstance(p,list)) if has_poly else None
            x,y,w,h=a.get('bbox',[0,0,0,0])
            ratio=area/(w*h) if area is not None and w*h>0 else None
            total_poly+=has_poly
            category=cats.get(a.get('category_id'),'UNKNOWN')
            annotations.append({'source':source,'cohort':cohort,'split':split,'annotation_id':a.get('id'),
                'image_id':a['image_id'],'class':category,'bbox_width_px':w,'bbox_height_px':h,
                'bbox_area_px2':w*h,'has_polygon':has_poly,'polygon_area_px2':area,
                'polygon_to_bbox_area_ratio':ratio,'rectangle_like_polygon':ratio is not None and abs(ratio-1)<.001})
            if a['image_id'] not in ids: issues.append({'source':source,'type':'orphan_annotation','id':a.get('id')})
            if w<=0 or h<=0: issues.append({'source':source,'type':'nonpositive_bbox','id':a.get('id')})
            if a.get('category_id') not in cats: issues.append({'source':source,'type':'unknown_category','id':a.get('id')})
        missing=0
        members=set(z.namelist()) if z else set()
        for im in coco['images']:
            name=im['file_name']
            image_sha=None
            if z:
                member_name=str(PurePosixPath(member).parent/name)
                if member_name not in members:
                    options=[n for n in members if PurePosixPath(n).name==PurePosixPath(name).name]
                    member_name=options[0] if len(options)==1 else member_name
                cache_key=disk+'::'+member_name
                if member_name in members:
                    if cache_key not in hash_cache:
                        with z.open(member_name) as f: hash_cache[cache_key]=hashlib.file_digest(f,'sha256').hexdigest()
                    image_sha=hash_cache[cache_key]
                else: missing+=1
            else:
                path=(ROOT/disk).parent/name
                if path.is_file():
                    cache_key=str(path.resolve())
                    if cache_key not in hash_cache: hash_cache[cache_key]=digest_file(path)
                    image_sha=hash_cache[cache_key]
                else: missing+=1
            images.append({'source':source,'cohort':cohort,'split':split,'image_id':im['id'],
                'filename':name,'width':im.get('width'),'height':im.get('height'),
                'annotations':len(by_image[im['id']]),'sha256':image_sha,'source_lineage_candidate':lineage(name),
                'augmentation_status':'unverified; filename alone is insufficient'})
        for cid,name in cats.items(): classes.append({'source':source,'cohort':cohort,'split':split,
            'class_id':cid,'class':name,'annotations':counts[cid]})
        summaries.append({'source':source,'cohort':cohort,'split':split,'image_entries':len(coco['images']),
            'annotations':len(coco['annotations']),'polygon_annotations':total_poly,
            'bbox_only_annotations':len(coco['annotations'])-total_poly,
            'missing_image_files':missing,'images_without_annotations':sum(not by_image[im['id']] for im in coco['images']),
            'unique_image_ids':len(ids),'role':'annotation view; do not sum overlapping exports'})
    for z in archive_handles:z.close()
    duplicates=[]
    for cohort in sorted({r['cohort'] for r in images}):
        members=[r for r in images if r['cohort']==cohort]
        for field,kind in [('sha256','exact_byte'),('source_lineage_candidate','filename_lineage_candidate')]:
            groups=defaultdict(list)
            for row in members:
                if row[field]: groups[row[field]].append(row)
            for value,rs in groups.items():
                splits=sorted({x['split'] for x in rs})
                if len(rs)>1:
                    duplicates.append({'cohort':cohort,'kind':kind,'value':value,'entries':len(rs),
                        'splits':';'.join(splits),'cross_split':len(splits)>1,
                        'files':json.dumps([{'split':x['split'],'filename':x['filename']} for x in rs])})
    historical=[]
    with (ROOT/'Other Files/data/training_manifest.csv').open(newline='',encoding='utf-8-sig') as f:
        hashes={r['original_sha256'] for r in __import__('csv').DictReader(f)}
    for s in summaries:
        rs=[r for r in images if r['source']==s['source']]
        historical.append({'source':s['source'],'images':len(rs),'images_hashed':sum(bool(r['sha256']) for r in rs),
            'exact_matches_to_historical_training_manifest':sum(r['sha256'] in hashes for r in rs),
            'interpretation':'Exact exposure screen only; unmatched bytes do not establish specimen independence.'})
    for name,rs in [('dataset_summary',summaries),('dataset_class_counts',classes),('dataset_images',images),
        ('dataset_annotation_geometry',annotations),('dataset_duplicate_groups',duplicates),
        ('dataset_annotation_issues',issues),('historical_training_exposure',historical)]:
        write_csv(RAW/(name+'.csv'),rs)
    print(json.dumps({'annotation_sources':len(summaries),'image_entries':len(images),'annotations':len(annotations),
        'duplicate_groups':len(duplicates),'issues':len(issues)}),flush=True)

if __name__=='__main__':main()
