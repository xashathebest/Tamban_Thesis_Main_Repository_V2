"""One native, isolated crop retry for genuinely missing required part output.

Uses the same checkpoint and confidence floor. Existing detections are never
overwritten, confidence is never boosted, and ambiguous ownership is retained.
"""
from dataclasses import replace
from time import perf_counter

import cv2
import numpy as np

from src.inference.association import PartAssociation, required_pair_geometry
from src.inference.instance_association import part_support_region
from src.inference.preprocessing import CropBounds


def recover_missing_parts(frame,parents,parts,associations,context,infer,*,threshold=.25,selected_ids=None,
                          maximum_crops=None, recent_attempts=None, minimum_retry_gap=0):
    parts,associations=list(parts),list(associations)
    reports={}; additions=[]; raw_additions=[]; attempted=0
    bounds=CropBounds(0,0,frame.shape[1],frame.shape[0])
    for parent in parents:
        if selected_ids is not None and parent.track_id not in selected_ids: continue
        owned_parts = [row.part for row in associations if row.status == 'ASSIGNED'
                       and row.track_id == parent.track_id and row.part.confidence >= threshold]
        owned = {part.region for part in owned_parts}
        missing={'Head','Body'}-owned
        if not missing: continue
        record={'status':'withheld','missing_before':sorted(missing),'accepted':[], 'rejected':[],
            'checkpoint_changed':False,'confidence_floor':threshold,'source_frame_id':context.frame_id,
            'parent_track_id':parent.track_id,'coordinate_space':'original_frame'}
        reports[parent.track_id]=record
        previous_frame = (recent_attempts or {}).get(parent.track_id)
        if (isinstance(context.frame_id, int) and previous_frame is not None
                and context.frame_id-previous_frame < minimum_retry_gap):
            record.update(reason='track_retry_cooldown', previous_attempt_frame=previous_frame)
            continue
        if maximum_crops is not None and attempted>=maximum_crops:
            record['reason']='per_frame_retry_budget';continue
        if any(row.status == 'AMBIGUOUS' and parent.track_id in row.ambiguous_track_ids
               and row.part.region in {'Head', 'Body'} and row.part.confidence >= threshold for row in associations):
            record['reason']='existing_required_part_ownership_ambiguous';continue
        mask,metadata=context.whole_fish_feature_mask(parent.track_id,bounds)
        if mask is None or metadata.get('feature_pixels_reliable') is not True:
            record['reason']='exclusive_source_mask_unavailable';continue
        if 'Head' in missing and any(part.region=='Body' and part.grade=='Rejected' for part in owned_parts):
            # The retry is for a detector miss, not permission to convert an
            # existing anatomical rejection signal into a quality-class fish.
            missing.discard('Head')
            record['head_retry_withheld_reason']='model2_rejected_body_evidence_preserved'
            if not missing:
                record.update(status='not_needed',reason='model2_rejected_body_evidence_preserved');continue
        if 'Head' in missing:
            from src.inference.head_integrity import assess_head_integrity
            integrity_mask,integrity_meta=context.head_integrity_mask(parent.track_id,bounds)
            prior_integrity=assess_head_integrity(integrity_mask,owned_parts,mask_metadata=integrity_meta,
                minimum_part_confidence=threshold,
                native_instance_context={'candidates':context._experimental.candidates,'ownership':context._experimental.ownership,
                    'parents':parents,'parent_id':parent.track_id,'frame_key':context._experimental.frame_key,'frame_shape':frame.shape})
            record['original_head_integrity']=prior_integrity.get('classification')
            if prior_integrity.get('grade_effect')=='reject':
                missing.discard('Head')
                record['head_retry_withheld_reason']='independent_headless_rejection_preserved'
                if not missing:
                    record.update(status='not_needed',reason='independent_headless_rejection_preserved');continue
        x,y,w,h=cv2.boundingRect(mask.astype(np.uint8));padding=min(128,max(16,round(max(w,h)*.12)))
        left,top,right,bottom=max(0,x-padding),max(0,y-padding),min(frame.shape[1],x+w+padding),min(frame.shape[0],y+h+padding)
        local=mask[top:bottom,left:right]
        # Keep real background/context. Painting every non-target pixel gray
        # creates artificial fin/terminal edges that can resemble a Head.
        isolated=frame[top:bottom,left:right].copy()
        for other in parents:
            if other.track_id==parent.track_id:continue
            neighbor=context._experimental.candidates.get(other.track_id,{}).get('mask')
            if isinstance(neighbor,np.ndarray):
                foreign=neighbor[top:bottom,left:right].astype(bool)&~local
                isolated[foreign]=127
        isolated=cv2.copyMakeBorder(isolated,padding,padding,padding,padding,cv2.BORDER_CONSTANT,value=(127,127,127))
        origin=(left-padding,top-padding)
        record.update(crop_bounds=[left,top,right,bottom],padding_px=padding,
            native_crop_shape=list(isolated.shape[:2]),input_size_requested=1024,
            resize_note='Native source pixels retained; backend transform remains authoritative',
            neighbor_pixels_removed=True)
        attempted+=1;started=perf_counter()
        if recent_attempts is not None and isinstance(context.frame_id, int):
            recent_attempts[parent.track_id] = context.frame_id
        try: selected,raw=infer(isolated)
        except Exception as error:
            record.update(reason='crop_inference_failed',error_type=type(error).__name__,inference_ms=(perf_counter()-started)*1000)
            continue
        record['inference_ms']=(perf_counter()-started)*1000
        candidates={region:[] for region in sorted(missing)}
        for part in raw:
            box=tuple(v+origin[i%2] for i,v in enumerate(part.bbox))
            if not (left <= box[0] < box[2] <= right and top <= box[1] < box[3] <= bottom):
                continue
            translated=replace(part,bbox=box,mask=tuple((px+origin[0],py+origin[1]) for px,py in part.mask) if part.mask else None)
            raw_additions.append(translated)
        head_axis = None
        for part in selected:
            if part.region not in missing or part.confidence<threshold: continue
            box=tuple(v+origin[i%2] for i,v in enumerate(part.bbox))
            # Padding can map to valid full-frame coordinates even though it
            # did not contain source pixels in this inference crop.
            if not (left<=box[0]<box[2]<=right and top<=box[1]<box[3]<=bottom):
                record['rejected'].append({'region':part.region,'reason':'part_extends_into_synthetic_padding'});continue
            translated=replace(part,bbox=box,mask=tuple((px+origin[0],py+origin[1]) for px,py in part.mask) if part.mask else None)
            region = part_support_region(translated, frame.shape)
            if region is None:
                record['rejected'].append({'region':part.region,'reason':'invalid_part_support_region'});continue
            (x1,y1,x2,y2), part_pixels, denominator, basis = region
            support = mask[y1:y2,x1:x2]
            pixels = int(np.count_nonzero(support if part_pixels is None else support & part_pixels))
            fraction = pixels/max(1,denominator)
            cx,cy=int((box[0]+box[2])/2),int((box[1]+box[3])/2)
            foreign_support = np.zeros(support.shape, bool)
            provider=context._experimental
            for other in parents:
                if other.track_id==parent.track_id: continue
                neighbor=provider.candidates.get(other.track_id,{}).get('mask')
                if isinstance(neighbor,np.ndarray):
                    foreign_support |= neighbor[y1:y2,x1:x2] != 0
            foreign = int(np.count_nonzero(foreign_support if part_pixels is None else foreign_support & part_pixels))
            if pixels<32 or fraction<(.70 if part_pixels is not None else .25) or not mask[cy,cx] or foreign/max(1,pixels+foreign)>.05:
                record['rejected'].append({'region':part.region,'reason':'native_part_ownership_not_resolved',
                    'overlap_basis':basis,'owned_fraction':fraction,'foreign_pixels':foreign});continue
            if part.region=='Head':
                if head_axis is None:
                    yy,xx=np.nonzero(mask);points=np.column_stack((xx,yy)).astype(float)
                    _,vectors=np.linalg.eigh(np.cov(points.T));axis=vectors[:,-1]
                    projected=points@axis;lower,upper=projected.min(),projected.max()
                    head_axis = axis, lower, max(1., upper-lower)
                axis, lower, span = head_axis
                head_position=(np.dot([(box[0]+box[2])/2,(box[1]+box[3])/2],axis)-lower)/span
                tails=[p for p in owned_parts if p.region=='Tail']
                valid_endpoint=head_position<=.30 or head_position>=.70
                if len(tails)==1:
                    tail_position=(np.dot(tails[0].center,axis)-lower)/span
                    valid_endpoint &= (head_position-.5)*(tail_position-.5)<0
                if not valid_endpoint:
                    record['rejected'].append({'region':'Head','reason':'head_not_at_separate_anatomical_endpoint'});continue
            candidates[part.region].append(translated)
        proposed = {}
        for region,options in candidates.items():
            options.sort(key=lambda part:-part.confidence)
            if not options: continue
            if len(options)>1 and options[0].grade!=options[1].grade and options[0].confidence-options[1].confidence<.05:
                record['rejected'].append({'region':region,'reason':'conflicting_crop_class_evidence'});continue
            proposed[region] = options[0]
        required = {part.region: part for part in owned_parts if part.region in {'Head', 'Body'}}
        required.update(proposed)
        axis = parent.orientation if parent.orientation_reliable else None
        if {'Head', 'Body'} <= required.keys():
            checks = required_pair_geometry(required['Head'].bbox, required['Body'].bbox, reliable_axis=axis)
            if checks['required_pair_inconsistent']:
                record['rejected'].extend({'region': region, 'reason': 'required_anatomical_group_inconsistent'}
                                          for region in proposed)
                proposed.clear()
        for region, candidate in proposed.items():
            additions.append(candidate)
            associations.append(PartAssociation(candidate,'ASSIGNED',parent.track_id,1.,1.,(),
                reason='same_checkpoint_isolated_native_mask_crop_retry'))
            record['accepted'].append(candidate.to_dict())
        record.update(status='recovered' if record['accepted'] else 'no_new_reliable_parts',
            reason='real_crop_detector_output_only',missing_after=sorted(missing-{p['region'] for p in record['accepted']}))
    return parts+additions,associations,raw_additions,reports
