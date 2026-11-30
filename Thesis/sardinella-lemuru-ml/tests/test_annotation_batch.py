"""Queue recovery, model routing, and lossless annotation candidates."""
from copy import deepcopy
import json

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.annotation.batch import BatchQueue
from src.annotation.engine import AnnotationEngine, get_annotation_engine
from src.annotation.masks import mask_to_rle, segmentation_to_mask
from src.annotation.store import AnnotationStore
from src.api.annotation_workspace import create_annotation_router


def png(value):
    return cv2.imencode('.png', np.full((32, 40, 3), value, np.uint8))[1].tobytes()


def prediction(document, frame, classes):
    return {'annotations': [{'id': 'fish', 'class_id': classes[0]['id'], 'parent_id': None,
                             'segmentation': [[3, 3, 20, 3, 20, 20, 3, 20]], 'confidence': .9}], 'automation': {}}


def run_queue(queue, engine=prediction):
    with queue.store.connection(True) as db:
        db.execute("UPDATE annotation_worker SET state='starting',token='fixture'")
    queue.run('fixture', engine=engine)


def test_folder_batch_registers_dataset_and_reuses_previously_saved_approval(tmp_path):
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    source = tmp_path / 'source'
    source.mkdir()
    for i in range(2):
        (source / f'{i}.png').write_bytes(png(70 + i))
    queue = BatchQueue(store)
    assert queue.register(source)['discovered'] == 2
    assert queue.register(source)['total'] == 2
    run_queue(queue)
    assert queue.status()['counts'] == {'completed': 2}
    docs = store._selected()
    assert len(docs) == 2
    assert all(d['dataset_id'] == store.datasets()['datasets'][0]['id'] for d in docs)
    verified = store.approve(docs[0]['id'], docs[0]['revision'])
    with store.connection(True) as db:
        db.execute("UPDATE annotation_queue SET state='pending' WHERE image_id=?", (verified['id'],))
    run_queue(queue, engine=lambda *_: pytest.fail('Approved labels must not be regenerated'))
    assert store.get(verified['id']) == verified
    assert queue.status()['counts'] == {'cached': 1, 'completed': 1}


def test_saved_images_need_no_folder_and_model_failure_preserves_remaining_queue(tmp_path):
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    for i in range(3):
        store.upload(png(80 + i), f'{i}.png')
    queue = BatchQueue(store)
    assert queue.register_saved() == 3
    def unavailable(*_):
        raise RuntimeError('Missing checkpoint')
    run_queue(queue, unavailable)
    status = queue.status()
    assert status['state'] == 'failed' and status['counts'] == {'failed': 1, 'pending': 2}
    with store.connection(True) as db:
        db.execute("UPDATE annotation_queue SET state='pending' WHERE state='failed'")
    run_queue(queue)
    assert queue.status()['counts'] == {'completed': 3}


def test_empty_folder_prediction_is_not_enqueued_twice_as_an_upload(tmp_path):
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'empty.png').write_bytes(png(80))
    queue = BatchQueue(store)
    queue.register(source)
    run_queue(queue, lambda *_: {'annotations': [], 'automation': {}})
    queue.register_saved()
    assert queue.status()['total'] == 1


def test_auto_button_uses_cached_annotation_engine_without_live_camera(tmp_path, monkeypatch):
    from src.annotation import engine
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    document = store.upload(png(50), 'fish.png')
    assert get_annotation_engine(store) is get_annotation_engine(AnnotationStore(store.root, store.manual_source))
    monkeypatch.setattr(engine, 'get_annotation_engine', lambda actual: prediction)
    app = FastAPI()
    app.include_router(create_annotation_router(store))
    client = TestClient(app)
    response = client.post(f"/api/annotations/images/{document['id']}/auto", json={'expected_revision': document['revision']})
    assert response.status_code == 200, response.text
    assert response.json()['annotations'] and response.json()['status'] == 'unreviewed'
    assert client.post(f"/api/annotations/images/{document['id']}/auto", json={'expected_revision': response.json()['revision']}).status_code == 409


@pytest.mark.parametrize('holes', [False, True])
def test_saved_segmentation_retains_every_predicted_pixel(tmp_path, monkeypatch, holes):
    from src.annotation import engine
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    model = AnnotationEngine(store)
    model.parts = object()  # Exercise candidate processing without loading weights.
    mask = np.zeros((32, 40), np.uint8)
    cv2.ellipse(mask, (16, 16), (12, 9), 25, 0, 360, 1, -1)
    if holes:
        mask[12:15, 12:15] = 0
    ann = {'id': 'part-1', 'class_id': 1, 'parent_id': None, 'segmentation': mask_to_rle(mask),
           'confidence': .9, 'bbox': [3, 3, 21, 21], 'metadata': {}, 'flags': []}
    monkeypatch.setattr(engine, 'primary_profile', lambda _: None)
    monkeypatch.setattr(engine, 'generate_annotations', lambda *args, **kwargs: {'annotations': [deepcopy(ann)], 'automation': {'errors': []}})
    output = model({'id': 'test', 'height': 32, 'width': 40}, np.zeros((32, 40, 3), np.uint8),
                   [{'id': 1, 'name': 'Head', 'kind': 'anatomy', 'active': True}])
    assert len(output['annotations']) == 1 and output['automation']['unresolved_detections'] == []
    assert np.array_equal(segmentation_to_mask(output['annotations'][0]['segmentation'], 32, 40), mask)


def test_competing_classes_keep_one_unverified_region_and_explicit_alternative(tmp_path, monkeypatch):
    from src.annotation import engine
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    model = AnnotationEngine(store)
    model.parts = object()
    mask = np.zeros((32, 40), np.uint8)
    cv2.ellipse(mask, (16, 16), (12, 9), 25, 0, 360, 1, -1)
    first = {'id': 'part-1', 'class_id': 1, 'parent_id': None, 'segmentation': mask_to_rle(mask),
             'status': 'unreviewed', 'confidence': .9, 'bbox': [3, 3, 21, 21], 'metadata': {}, 'flags': []}
    second = {**deepcopy(first), 'id': 'part-2', 'class_id': 2, 'confidence': .7}
    monkeypatch.setattr(engine, 'primary_profile', lambda _: None)
    monkeypatch.setattr(engine, 'generate_annotations', lambda *a, **k: {'annotations': [second, first], 'automation': {'errors': []}})
    output = model({'id': 'test', 'height': 32, 'width': 40}, np.zeros((32, 40, 3), np.uint8),
                   [{'id': i, 'name': f'Grade {i}', 'kind': 'anatomy', 'active': True} for i in (1, 2)])
    assert len(output['annotations']) == 1
    result = output['annotations'][0]
    assert result['class_id'] == 1 and result['status'] == 'unreviewed'
    assert result['metadata']['alternative_classes'] == [{'class_id': 2, 'confidence': .7, 'prediction_id': 'part-2'}]
    assert 'conflicting_class_candidates_require_review' in result['flags']


@pytest.mark.parametrize('rectangle', [False, True])
def test_uncovered_fish_mask_survives_part_baseline_filter_without_box_substitution(tmp_path, monkeypatch, rectangle):
    from src.annotation import engine
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    model = AnnotationEngine(store)
    model.parts = object()
    mask = np.zeros((32, 40), np.uint8)
    if rectangle:
        mask[3:24, 3:24] = 1
    else:
        cv2.ellipse(mask, (16, 16), (12, 9), 25, 0, 360, 1, -1)
    fish = {'id': 'fish-1', 'class_id': 13, 'parent_id': None, 'segmentation': mask_to_rle(mask),
            'status': 'unreviewed', 'confidence': .9, 'bbox': [3, 3, 21, 21], 'metadata': {}, 'flags': []}
    monkeypatch.setattr(engine, 'primary_profile', lambda _: {'status': 'ready', 'dataset_id': 'parts-baseline',
        'reference_profile_path': 'reference.json', 'category_mapping': [{'registry_class_id': 1, 'source_category_id': 1, 'source_name': 'Body'}]})
    monkeypatch.setattr(engine, 'generate_annotations', lambda *a, **k: {'annotations': [fish], 'automation': {'errors': []}})
    output = model({'id': 'test', 'height': 32, 'width': 40}, np.zeros((32, 40, 3), np.uint8),
        [{'id': 1, 'name': 'Body', 'kind': 'anatomy', 'active': True}, {'id': 13, 'name': 'Whole fish', 'kind': 'whole_fish', 'active': True}])
    assert output['automation']['mask_pipeline_version'] >= 2
    if rectangle:
        assert not output['annotations'] and len(output['automation']['unresolved_detections']) == 1
        assert output['automation']['whole_fish_masks'] == 0
    else:
        assert len(output['annotations']) == 1
        assert output['automation']['whole_fish_masks'] == 1
        for ann in output['annotations']:
            assert np.array_equal(segmentation_to_mask(ann['segmentation'], 32, 40), mask)


def test_mask_refresh_requeues_only_untouched_old_predictions_and_preserves_history(tmp_path):
    store = AnnotationStore(tmp_path / 'store', tmp_path / 'no-manual')
    source = tmp_path / 'source'
    source.mkdir()
    for i in range(3):
        (source / f'{i}.png').write_bytes(png(20 + i))
    queue = BatchQueue(store)
    queue.register(source)
    def old_prediction(*args):
        return {**prediction(*args), 'automation': {'models': {'model1': 'original.pt'}}}
    run_queue(queue, old_prediction)
    docs = store._selected()
    approved = store.approve(docs[0]['id'], docs[0]['revision'])
    edits = deepcopy(docs[1]['annotations'])
    edits[0]['segmentation'] = [[4, 4, 19, 4, 19, 19, 4, 19]]
    corrected = store.save(docs[1]['id'], docs[1]['revision'], edits)
    assert queue.register_mask_refresh() == 1
    def refreshed(*args):
        assert args[0]['id'] == docs[2]['id']
        return {**prediction(*args), 'automation': {'models': {'model1': 'original.pt'}, 'mask_pipeline_version': 99}}
    run_queue(queue, refreshed)
    assert store.get(approved['id']) == approved
    assert store.get(corrected['id']) == corrected
    assert store.get(docs[2]['id'])['revision'] == docs[2]['revision'] + 1
    assert len(store.history(docs[2]['id'])['revisions']) == 3
    assert queue.register_mask_refresh() == 0
