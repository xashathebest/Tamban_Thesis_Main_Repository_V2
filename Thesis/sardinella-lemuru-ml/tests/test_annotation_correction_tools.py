"""Correction proposals preserve pixels and remain durable after explicit save."""
import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.annotation.store import AnnotationStore
from src.annotation.masks import mask_to_rle, segmentation_to_mask
from src.api.annotation_workspace import create_annotation_router


def test_brush_erase_split_merge_save_reload_and_stale_revision(tmp_path):
    store = AnnotationStore(tmp_path / 'workspace', tmp_path / 'no-manual')
    class_id = store.classes()['classes'][0]['id']
    doc = store.upload(cv2.imencode('.png', np.zeros((40, 40, 3), np.uint8))[1].tobytes(), 'fish.png')
    mask = np.zeros((40, 40), np.uint8)
    cv2.ellipse(mask, (20, 20), (15, 10), 0, 0, 360, 1, -1)
    doc = store.save(doc['id'], doc['revision'], [{'id': 'body', 'class_id': class_id, 'segmentation': mask_to_rle(mask)}])
    app = FastAPI()
    app.include_router(create_annotation_router(store))
    client = TestClient(app)
    base = f"/api/annotations/images/{doc['id']}"
    brushed = client.post(base + '/brush', json={'expected_revision': doc['revision'],
        'segmentation': mask_to_rle(mask), 'points': [[20, 20]], 'radius': 3, 'erase': True})
    assert brushed.status_code == 200
    pixels = segmentation_to_mask(brushed.json()['segmentation'], 40, 40)
    assert not pixels[20, 20] and pixels[20, 10]
    split = client.post(base + '/geometry', json={'expected_revision': doc['revision'],
        'operation': 'split', 'annotation_ids': ['body'], 'points': [[20, 0], [20, 39]]})
    assert split.status_code == 200
    pieces = split.json()['proposals']
    assert len(pieces) == 2
    doc = store.save(doc['id'], doc['revision'], [dict(p, id=f'piece-{i}', class_id=class_id) for i, p in enumerate(pieces)])
    merged = client.post(base + '/geometry', json={'expected_revision': doc['revision'],
        'operation': 'merge', 'annotation_ids': ['piece-0', 'piece-1']})
    assert merged.status_code == 200
    proposal = merged.json()['proposals'][0]
    combined = segmentation_to_mask(proposal['segmentation'], 40, 40)
    assert np.array_equal(combined, np.bitwise_or.reduce([segmentation_to_mask(p['segmentation'], 40, 40) for p in pieces]))
    saved = store.save(doc['id'], doc['revision'], [dict(proposal, id='merged', class_id=class_id)])
    reopened = AnnotationStore(store.root, store.manual_source).get(doc['id'])
    assert reopened == saved
    stale = client.post(base + '/geometry', json={'expected_revision': doc['revision'],
        'operation': 'split', 'annotation_ids': ['merged'], 'points': [[20, 0], [20, 39]]})
    assert stale.status_code == 409
