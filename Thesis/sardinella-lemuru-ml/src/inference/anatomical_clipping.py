"""Distinguish native-frame contact from contact at the independently known Head side.

This diagnostic never certifies a missing Head or relaxes a rejection gate.
"""
import cv2
import numpy as np


def anatomical_clipping(mask,parts=(),metadata=None,*,parts_coordinate_space='original_frame'):
    metadata=metadata or {};shape=metadata.get('native_frame_shape');bounds=metadata.get('crop_bounds')
    result={'whole_fish_frame_contact':None,'head_side_frame_contact':None,'tail_side_frame_contact':None,
        'polarity_source':'unavailable','headless_rejection_approved':False}
    if not isinstance(mask,np.ndarray) or not mask.any() or not isinstance(shape,(list,tuple)) or len(shape)!=2:
        return result
    origin=np.zeros(2) if list(mask.shape)==list(shape) else np.array(bounds[:2] if isinstance(bounds,(tuple,list)) and len(bounds)==4 else [np.nan,np.nan])
    if not np.isfinite(origin).all(): return result
    yy,xx=np.nonzero(mask);points=np.column_stack((xx,yy)).astype(float)
    native=points+origin;contact=(native[:,0]<=0)|(native[:,1]<=0)|(native[:,0]>=shape[1]-1)|(native[:,1]>=shape[0]-1)
    result['whole_fish_frame_contact']=bool(contact.any())
    if not contact.any():
        result.update(head_side_frame_contact=False,tail_side_frame_contact=False,reason='complete_native_silhouette')
        return result
    covariance=np.cov(points.T);_,vectors=np.linalg.eigh(covariance);axis=vectors[:,-1]
    center=points.mean(axis=0);projection=(points-center)@axis
    field=lambda p,key: p.get(key) if isinstance(p,dict) else getattr(p,key,None)
    for region,sign in (('Head',1),('Tail',-1)):
        candidates=[p for p in parts if field(p,'region')==region and (field(p,'confidence') or 0)>=.25]
        if len(candidates)!=1: continue
        box=field(candidates[0],'bbox')
        # Whole-fish callers supply native parts, while head-integrity anatomy
        # already shifts its parts into mask coordinates.
        part_center=(np.array(box[:2])+np.array(box[2:]))/2
        if parts_coordinate_space=='original_frame':part_center-=origin
        elif parts_coordinate_space!='mask_local':
            result['reason']='part_coordinate_space_unavailable';return result
        direction=float((part_center-center)@axis)*sign
        if abs(direction)<np.ptp(projection)*.1: continue
        if direction<0: projection=-projection
        midpoint=(projection.max()+projection.min())/2; quarter=np.ptp(projection)*.25
        contacted=projection[contact]
        middle=bool(((contacted>midpoint-quarter)&(contacted<midpoint+quarter)).any())
        result.update(head_side_frame_contact=bool((contacted>=midpoint+quarter).any()) if not middle else None,
            tail_side_frame_contact=bool((contacted<=midpoint-quarter).any()) if not middle else None,
            polarity_source='owned_'+region.lower()+'_detection',
            reason='native_contact_projected_on_part_supported_longitudinal_axis' if not middle else 'transverse_contact_does_not_resolve_head_side')
        return result
    result['reason']='frame_contact_with_unresolved_head_tail_polarity'
    return result
