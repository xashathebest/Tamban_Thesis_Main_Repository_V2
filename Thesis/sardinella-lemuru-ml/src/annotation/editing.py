"""Mask operations return proposals; the editor saves one undoable revision."""
import cv2
import numpy as np
from src.annotation.masks import segmentation_to_mask, mask_to_rle
from src.annotation.store import AnnotationError


def geometry_proposal(store, image_id, body):
    document=store.get(image_id)
    store._check_revision(document,body.get('expected_revision'))
    ids=body.get('annotation_ids',[])
    if not isinstance(ids,list) or not ids or len(ids)>100 or any(not isinstance(i,str) for i in ids) or len(ids)!=len(set(ids)):
        raise AnnotationError('Select one mask to split or at least two masks to merge.')
    by_id={a['id']:a for a in document['annotations']}
    if any(i not in by_id for i in ids):
        raise AnnotationError('Selected mask no longer exists.')
    masks=[segmentation_to_mask(by_id[i]['segmentation'],document['height'],document['width']) for i in ids]
    operation=body.get('operation')
    if operation=='merge' and len(ids)>=2:
        result=[np.bitwise_or.reduce(masks)]
    elif operation=='split' and len(ids)==1:
        try:
            points=np.asarray(body.get('points',[]),dtype=float)
        except (ValueError,TypeError) as error:
            raise AnnotationError('Invalid cut line.') from error
        if points.ndim!=2 or points.shape[1]!=2 or len(points)<2 or len(points)>2000 or not np.isfinite(points).all() or (points<0).any() or (points[:,0]>=document['width']).any() or (points[:,1]>=document['height']).any():
            raise AnnotationError('Draw a cut line through the selected mask inside the image.')
        cut=masks[0].copy()
        cv2.polylines(cut,[np.rint(points).astype(np.int32)],False,0,2)
        count,components=cv2.connectedComponents(cut)
        result=[(components==i).astype(np.uint8) for i in range(1,count) if np.count_nonzero(components==i)>=4]
        if len(result)<2:
            raise AnnotationError('The line did not divide this mask. Draw across its complete width.')
        if len(result)>50:
            raise AnnotationError('Too many small fragments; refine the mask before splitting.')
    else:
        raise AnnotationError('Choose split with one mask or merge with two or more masks.')
    return {'expected_revision':document['revision'],'proposals':[
        {'segmentation':mask_to_rle(mask),'bbox':list(cv2.boundingRect(mask))} for mask in result]}
