"""Collect source-bound measurements. Anatomical labels are descriptive only.

Only independently reviewed whole-fish records may enter grade calibration.
"""
import argparse
from collections import Counter,defaultdict
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import cv2
import numpy as np

from src.inference.association import ParentAnchor,PartAssociation
from src.inference.part_types import PartDetection
from src.inference.preprocessing import RuntimeMaskContext,CropBounds
from src.inference.whole_fish_measurements import analyze_whole_fish_context, measure_whole_fish
from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256


LABEL_AUTHORITY = {'basis': 'Independently annotated parts, even when their grades agree',
                   'label_scope': 'independent_part_grades'}

def annotated_instances(document,image_id):
    names = {c['id']:c['name'] for c in document['categories']}
    from src.preprocessing.audit_v7_exports import SOURCE_CLASSES
    reverse = {name:identity for identity,name in SOURCE_CLASSES.items()}
    annotations = [a for a in document['annotations'] if a['image_id']==image_id and names[a['category_id']] in reverse]
    parts = {}
    for a in annotations:
        x,y,w,h = a['bbox']
        if w>0 and h>0: parts[a['id']] = PartDetection.from_source_class(reverse[names[a['category_id']]],1.,(x,y,x+w,y+h))
    bodies = {identity:part for identity,part in parts.items() if part.region=='Body'}
    assigned = {identity:[identity] for identity in bodies}
    # Unique nearest anatomical anchor, with a transverse and distance guard.
    # Quality labels do not participate in either the costs or the margins.
    for identity,part in parts.items():
        if part.region=='Body': continue
        costs = []
        for owner,body in bodies.items():
            bw,bh = body.bbox[2]-body.bbox[0],body.bbox[3]-body.bbox[1]
            dx,dy = np.asarray(part.center)-body.center
            along,across = (dx,dy) if bw>=bh else (dy,dx)
            cost = float(np.hypot(along/max(bw,bh),across/max(min(bw,bh),1)))
            if abs(across)<=max(min(bw,bh),1) and abs(along)<=max(bw,bh)*1.15:
                costs.append((cost,owner))
        costs.sort()
        if costs and costs[0][0]<=1.2 and (len(costs)==1 or costs[1][0]-costs[0][0]>=.15):
            assigned[costs[0][1]].append(identity)
    parents,associations,labels = [],[],{}
    for owner,ids in assigned.items():
        body = bodies[owner]
        chosen = [owner]
        for region in ('Head','Tail'):
            options = [identity for identity in ids if parts[identity].region==region]
            if len(options)==1: chosen+=options
        group = [parts[identity] for identity in chosen]
        if len({part.grade for part in group})!=1:
            continue
        boxes = np.asarray([part.bbox for part in group])
        left,top = boxes[:,:2].min(axis=0); right,bottom = boxes[:,2:].max(axis=0)
        bw,bh = right-left,bottom-top
        pad_x,pad_y = (.05*bw,.05*bh) if len(group)>=2 else ((.35*bw,.12*bh) if bw>=bh else (.12*bw,.35*bh))
        parents.append(ParentAnchor(owner,(left-pad_x,top-pad_y,right+pad_x,bottom+pad_y),1.))
        labels[owner] = {'grade':body.grade,'annotation_ids':chosen,'head_condition':'missing' if body.grade=='Rejected' and not any(p.region=='Head' for p in group) else 'unverified'}
        associations.extend(PartAssociation(part,'ASSIGNED',owner,1.,1.,(),reason='unique_class_blind_annotation_geometry') for part in group)
    return parents,list(parts.values()),associations,labels


def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


def collect_dataset(dataset,output,limit=None):
    output.mkdir(parents=True,exist_ok=True)
    records,audit = [],{'images':0,'instances':0,'source_variants_deduplicated':0,'withheld':Counter(),
        'label_authority':LABEL_AUTHORITY,'physical_specimen_independence_known':False}
    originals = {};body_annotation_count=0
    for split in ('train','valid','test'):
        path = dataset/split/'_annotations.coco.json'; doc=json.loads(path.read_text(encoding='utf-8'))
        body_categories={c['id'] for c in doc['categories'] if c['name'].endswith('_Body')}
        groups=defaultdict(list)
        for im in doc['images']: groups[im.get('extra',{}).get('name',im['file_name'].split('.rf.')[0])].append(im)
        audit['source_variants_deduplicated'] += sum(len(v)-1 for v in groups.values())
        selected = [min(v,key=lambda r:r['file_name']) for _,v in sorted(groups.items())]
        if limit: selected=selected[:limit]
        for im in selected:
            body_annotation_count+=sum(a['image_id']==im['id'] and a['category_id'] in body_categories for a in doc['annotations'])
            name=im.get('extra',{}).get('name',im['file_name'].split('.rf.')[0])
            previous=originals.setdefault(name,split)
            if previous!=split:
                audit['withheld']['original_source_crosses_official_splits']+=1; continue
            source=dataset/split/im['file_name']; digest=hashlib.sha256(source.read_bytes()).hexdigest()
            cache=output/'images'/(digest+'.json'); cache.parent.mkdir(exist_ok=True)
            if cache.exists():
                cached=json.loads(cache.read_text());
                if (cached.get('implementation_sha256') == NORMALIZED_IMPLEMENTATION_SHA256
                        and all(r.get('label_scope') == LABEL_AUTHORITY['label_scope'] for r in cached['records'])):
                    records+=cached['records']; audit['images']+=1; continue
            frame=cv2.imread(str(source)); frame=np.frombuffer(frame.tobytes(),dtype=frame.dtype).reshape(frame.shape)
            parents,parts,associations,labels=annotated_instances(doc,im['id'])
            context=RuntimeMaskContext(frame,frame_id='reference:'+digest,backend='mobilesam_experimental')
            context.prepare_instances(parents,parts,associations)
            local=[]
            for parent in parents:
                measured=analyze_whole_fish_context(frame,context,parent.track_id)['whole_fish_feature_measurements']
                label=labels[parent.track_id]
                family=re.search(r'WIN_(\d{8})',name)
                row={'specimen_id':f'coco:{split}:{im["id"]}:{parent.track_id}','image_sha256':digest,
                    'pixel_sha256':hashlib.sha256(frame.tobytes()).hexdigest(),'capture_group':name,'source_split':split,
                    'acquisition_family':family.group(1) if family else 'phone_gallery','source_kind':'annotated_dataset',
                    'grade':label['grade'],'label_scope':LABEL_AUTHORITY['label_scope'],'label_authority':LABEL_AUTHORITY,
                    'annotation_reference':str(path.resolve())+'#annotations='+','.join(map(str,label['annotation_ids'])),
                    'image_path':str(source.resolve()),'parent_bbox':list(parent.bbox),
                    'features':measured.get('calibration_features') or {},'native_features':measured['features'],
                    'normalization':measured.get('normalization') or {},'mask_metadata':measured['mask_metadata'],
                    'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,'mask_manually_verified':False}
                local.append(row)
            records+=local; audit['images']+=1; audit['instances']+=len(local)
            write_json(cache,{'implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,'records':local})
            if audit['images']%10==0:
                print(json.dumps({'images':audit['images'],'fish':len(records),'split':split}),flush=True)
                write_json(output/'whole_fish_reference_records.json',records)
    audit['records']=len(records)
    audit['instances']=len(records)
    audit['raw_body_anchors']=body_annotation_count
    audit['withheld']['contradictory_or_unresolved_annotation_instance']=body_annotation_count-len(records)
    audit['classes']=dict(Counter(r['grade'] for r in records))
    audit['feature_availability']={name:sum((r['features'].get(name) or {}).get('measurement_reliable') is True for r in records) for name in ('size','crack','color','texture')}
    write_json(output/'whole_fish_reference_records.json',records);write_json(output/'collection_audit.json',audit)
    return records,audit


def sampling_mask(analysis, frame, metadata):
    """Recover the exact exclusive sample from the full-photo lossless overlay."""
    overlay = analysis.get('whole_fish_mask_overlay') or {}
    if (not overlay.get('support_runs') or metadata.get('feature_pixels_reliable') is not True
            or metadata.get('feature_mask_blockers') or metadata.get('stale_source_frame')
            or metadata.get('native_pixels_modified') is not False or metadata.get('context_reliability_reasons')):
        return None
    h, w = frame.shape[:2]
    pixels = hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest()
    if (metadata.get('frame_pixels_sha256') != pixels or overlay.get('frame_pixels_sha256', pixels) != pixels
            or not metadata.get('frame_id') or metadata.get('parent_track_id') is None
            or any(overlay.get(k) != metadata[k] for k in ('frame_id', 'parent_track_id'))
            or overlay.get('coordinate_space') != 'original_frame'
            or (overlay.get('frame_height_px'), overlay.get('frame_width_px')) != (h, w)):
        raise ValueError('Sampling mask source or parent mismatch')
    mask = np.zeros((h, w), dtype=bool)
    for y, left, right in overlay['support_runs']:
        if not (0 <= y < h and 0 <= left < right <= w) or mask[y, left:right].any():
            raise ValueError('Invalid native mask row')
        mask[y, left:right] = True
    count = int(mask.sum())
    if count != overlay.get('sample_pixel_count') or count != metadata.get('feature_foreground_pixels'):
        raise ValueError('Incomplete native mask')
    return mask


def deployment_observation(fish, frame=None):
    """Separate deployment measurements and decisions from human annotations."""
    analysis = fish['analysis']
    published = fish['quality'] or 'Ungraded'
    whole = analysis.get('whole_fish_feature_measurements') or {}
    # Realtime skips some normalized families until they have calibration.
    # Collect these offline, without changing the recorded grading inputs.
    if frame is not None:
        meta = whole.get('mask_metadata') or {}
        mask = sampling_mask(analysis, frame, meta)
        if mask is not None:
            whole = measure_whole_fish(frame, mask, meta)
        else:
            whole = {'mask_metadata': meta}
    return {
        'parent_bbox': list(fish['bbox']),
        'model2_checkpoint_sha256': ((analysis.get('frame_quality') or {}).get('latest') or {}).get('fusion_checkpoint_sha256'),
        'features':whole.get('calibration_features') or {},'native_features':whole.get('features') or {},
        'normalization':whole.get('normalization') or {},'mask_metadata':whole.get('mask_metadata') or {},
        'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,
        'original_ai_grade':published,
        'model2_scores':(analysis.get('supporting_feature_fusion') or {}).get(
            'original_model2_scores', analysis.get('weighted_scores') or {}),
        'deployment_features':{name:{k:entry.get(k) for k in (
            'measurement_method','measurement_scope','body_region_source','measurement_reliable',
            'measurement_reason','raw_measurements','calibration_exclusion_reason','visibility_complete')}
            for name,entry in (analysis.get('supporting_feature_fusion') or {}).get('components',{}).items()
            if name != 'model2'},
        'pre_fusion_grade':(analysis.get('supporting_feature_fusion') or {}).get('original_grade',published),
        'decision_audit':analysis.get('decision_audit') or {},
        'region_scores':{name:part.get('grade_evidence') or {} for name,part in
                         (analysis.get('part_results') or {}).items()},
        'pipeline_analysis':{k:analysis.get(k) for k in ('observed_regions','reason_codes','head_integrity')}}


def collect_learning(database,media,output,analyzer, *, analysis_profile=None):
    """Read only verified reviews; never modify splits or immutable snapshots."""
    from src.evaluation.evaluate_weighted_grading import iou
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute('''SELECT c.*,o.original_json,s.content_sha256,s.group_id,s.split,s.pixel_sha256,s.fingerprints_json
            FROM learning_cases c JOIN learning_observations o USING(observation_id)
            JOIN learning_sources s USING(source_id) WHERE c.deleted=0 AND c.excluded=0''').fetchall()
    accepted,excluded={},Counter()
    for source in rows:
        review=json.loads(source['review_json']); original=json.loads(source['original_json'])
        if review.get('verification_status')!='verified' or not (review.get('matches_external_annotation') is True or review.get('reviewer_confirmed_grade') is True):
            excluded['review_not_verified']+=1;continue
        key=(source['content_sha256'],tuple(round(v,2) for v in original['bbox']))
        entry={**dict(source),'review':review,'bbox':original['bbox']}
        accepted.setdefault(key,[]).append(entry)
    records=[]; predictions={}; matched=defaultdict(list)
    for (digest,_),duplicates in sorted(accepted.items()):
        if len({r['review']['grade'] for r in duplicates})!=1:
            excluded['conflicting_whole_fish_reviews']+=len(duplicates);continue
        row=duplicates[0]
        if digest not in predictions:
            data=(Path(media)/(digest+'.source')).read_bytes()
            if hashlib.sha256(data).hexdigest()!=digest: raise ValueError('Learning media digest mismatch')
            frame=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
            if frame is None or hashlib.sha256(frame.tobytes()).hexdigest() != row['pixel_sha256']:
                raise ValueError('Learning source decoded pixels changed')
            options = {"analysis_profile": analysis_profile} if analysis_profile else {}
            predictions[digest]=analyzer.analyze(frame,segmentation_backend='mobilesam_experimental', **options)
        ranked=sorted(((iou(row['bbox'],fish['bbox']),fish) for fish in predictions[digest]['fish']),key=lambda pair:-pair[0])
        if not ranked or ranked[0][0]<.90 or len(ranked)>1 and ranked[0][0]-ranked[1][0]<.05:
            excluded['instance_match_unresolved']+=1;continue
        fish=ranked[0][1]
        matched[(digest,tuple(fish['bbox']))].append({'specimen_id':'hitl:'+row['case_id'],'image_sha256':digest,'capture_group':row['group_id'],
            'pixel_sha256':row['pixel_sha256'],'fingerprints':json.loads(row['fingerprints_json']),
            'source_split':row['split'],'acquisition_family':'hitl:'+row['group_id'],'source_kind':'verified_learning_review',
            'verification_status':'verified', 'annotation_verified':True,
            'grade':row['review']['grade'],'label_scope':'annotator_verified_whole_fish_grade',
            'annotation_reference':row['review'].get('annotation_reference'),'reviewer':row['review'].get('reviewer'),
            'mask_manually_verified':row['review'].get('mask_manually_verified') is True,
            'reviewed_head_condition':row['review'].get('head_condition') if row['review'].get('head_condition_verified') is True else None,
            **deployment_observation(fish, frame if analysis_profile == "full" else None)})
    for candidates in matched.values():
        if len(candidates) == 1:
            records.extend(candidates)
        else:
            excluded['multiple_reviews_map_to_one_detection'] += len(candidates)
    write_json(output/'learning_reference_records.json',records)
    write_json(output/'learning_collection_audit.json',{'accepted':len(records),'withheld':dict(excluded),'read_only_database':True})
    return records,predictions


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,default=Path('Dried Fish Quality Grading.v7i.coco-segmentation'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--limit-per-split',type=int)
    args=parser.parse_args();cv2.setNumThreads(1)
    import torch
    torch.set_num_threads(1)
    _,audit=collect_dataset(args.dataset,args.output,args.limit_per_split)
    print(json.dumps(audit),flush=True)


if __name__=='__main__':main()
