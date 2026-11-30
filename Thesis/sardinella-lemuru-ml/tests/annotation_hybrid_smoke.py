"""Real-model acceptance run, isolated from human annotations and approval state.

Run: python -m tests.annotation_hybrid_smoke --output results/qa/hybrid-YYYYMMDD
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import time

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.annotation.engine import AnnotationEngine
from src.annotation.masks import segmentation_to_mask
from src.annotation.store import AnnotationStore
from src.api.annotation_workspace import create_annotation_router
from src.api.annotation_library import create_library_router
from src.api.annotation_automation import _boxlike_mask


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True)
    parser.add_argument('--limit',type=int,default=6)
    args=parser.parse_args()
    destination=Path(args.output).resolve()
    destination.mkdir(parents=True,exist_ok=False)
    production=AnnotationStore()
    engine=AnnotationEngine(production)
    isolated=AnnotationStore(destination/'workspace', destination/'no-manual')
    with isolated.connection(write=True) as db:
        for category in production.classes()['classes']:
            db.execute('INSERT OR REPLACE INTO classes VALUES (?,?)',(category['id'],json.dumps(category)))
    app=FastAPI()
    app.include_router(create_annotation_router(isolated,automation=engine))
    app.include_router(create_library_router(isolated))
    client=TestClient(app)
    diagnosis=json.loads(Path('results/qa/automated_reviewer/initial_diagnosis.json').read_text())
    report=[]
    for index,row in enumerate(diagnosis['images'][:args.limit]):
        path=Path(row['path'])
        document=isolated.upload(path.read_bytes(),path.name)
        started=time.perf_counter()
        response=client.post(f"/api/annotations/images/{document['id']}/auto",json={'expected_revision':document['revision']})
        assert response.status_code==200,response.text[:2000]
        saved=response.json()
        reopened=AnnotationStore(isolated.root,isolated.manual_source).get(saved['id'])
        assert reopened==saved and saved['annotations'] and saved['status']=='unreviewed'
        frame=isolated.frame(saved['id'])
        overlay=frame.copy()
        for ann in saved['annotations']:
            mask=segmentation_to_mask(ann['segmentation'],saved['height'],saved['width'])
            assert mask.any() and not _boxlike_mask(mask)
            assert np.array_equal(cv2.imread(str(isolated.root/ann['mask_path']),0)>0,mask>0)
            color=np.array([(ann['class_id']*67)%230+25,(ann['class_id']*37)%230+25,(ann['class_id']*97)%230+25])
            overlay[mask>0]=(overlay[mask>0]*.5+color*.5).astype(np.uint8)
            contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(overlay,contours,-1,color.tolist(),2)
            x,y,_,_=ann['bbox']
            cv2.putText(overlay,ann['class_name'],(x,max(20,y)),cv2.FONT_HERSHEY_SIMPLEX,.6,(0,255,255),1)
        cv2.imwrite(str(destination/f'overlay-{index}.jpg'),cv2.resize(overlay,(1280,720)))
        entry={'source':str(path),'image_id':saved['id'],'seconds':time.perf_counter()-started,
            'masks':len(saved['annotations']),'parts':sum(a['class_id']!=13 for a in saved['annotations']),
            'automation':saved['automation'],'persisted_and_reloaded':True}
        report.append(entry)
        (destination/'report.json').write_text(json.dumps(report,indent=2))
        print(json.dumps({k:v for k,v in entry.items() if k!='automation'}),flush=True)
    # Exercise real SAM point refinement and geometry-independent label changes.
    doc=isolated.get(report[0]['image_id'])
    part=next(a for a in doc['annotations'] if a['class_id']!=13)
    mask=segmentation_to_mask(part['segmentation'],doc['height'],doc['width'])
    _,_,_,point=cv2.minMaxLoc(cv2.distanceTransform(mask,cv2.DIST_L2,5))
    response=client.post(f"/api/annotations/images/{doc['id']}/refine",json={'expected_revision':doc['revision'],
        'annotation_id':part['id'],'points':[list(point),[0,0]],'labels':[1,0]})
    assert response.status_code==200,response.text
    proposal=response.json()
    assert proposal['provenance']['backend']=='sam2.1'
    refined=segmentation_to_mask(proposal['segmentation'],doc['height'],doc['width'])
    assert refined[point[1],point[0]] and not refined[0,0]
    edits=deepcopy(doc['annotations'])
    selected=next(a for a in edits if a['id']==part['id'])
    selected['class_id']=(part['class_id']-1+3)%12+1
    changed=isolated.save(doc['id'],doc['revision'],edits)
    assert next(a for a in changed['annotations'] if a['id']==part['id'])['mask_sha256']==part['mask_sha256']
    # QA-only review receipt/export check. It is not a real human approval.
    checked=deepcopy(changed['annotations'])
    checked=[a for a in checked if a['class_id']!=13]
    changed=isolated.save(doc['id'],changed['revision'],checked)
    response=client.post(f"/api/annotation-library/images/{doc['id']}/verify",json={'base_version':changed['revision'],'review_time_ms':1234})
    assert response.status_code==200,response.text
    output=client.post('/api/annotations/verified/export',json={'package':False})
    assert output.status_code==200,output.text[:1000]
    exported=output.json()
    (destination/'qa-export.json').write_text(json.dumps(exported))
    checks={'point_refinement':True,'grade_geometry_unchanged':True,'approval_receipt':True,'export':True,
            'production_approvals_changed':False,'scope':'Isolated QA workspace; no accuracy or human verification claim.'}
    (destination/'checks.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(checks),flush=True)


if __name__=='__main__':
    main()
