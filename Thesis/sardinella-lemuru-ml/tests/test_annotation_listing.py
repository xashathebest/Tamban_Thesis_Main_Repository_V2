"""Listing summaries follow canonical writes across processes and rollbacks."""
import json
import cv2
import numpy as np
import pytest
from concurrent.futures import ThreadPoolExecutor

from src.annotation.store import AnnotationStore


def test_summary_backfill_cross_connection_updates_and_rollback(tmp_path):
    store = AnnotationStore(tmp_path / 'workspace', tmp_path / 'none')
    doc = store.upload(cv2.imencode('.png', np.zeros((20, 20, 3), np.uint8))[1].tobytes(), 'fish.png')
    other = AnnotationStore(store.root, store.manual_source)
    assert other.list()['images'][0]['annotation_count'] == 0
    with store.connection(write=True) as db:
        updated = {**doc, 'revision': 2, 'annotations': [{'status': 'corrected'}]}
        db.execute('UPDATE images SET document=? WHERE id=?', (json.dumps(updated), doc['id']))
    summary = other.list()['images'][0]
    assert summary['revision'] == 2 and summary['unreviewed_count'] == summary['annotation_count'] == 1
    assert 'annotations' not in summary
    with pytest.raises(RuntimeError):
        with store.connection(write=True) as db:
            db.execute('DELETE FROM images WHERE id=?', (doc['id'],))
            raise RuntimeError('rollback')
    assert other.list()['images'][0] == summary
    # Migration of an existing database rebuilds only missing derived rows.
    with store.connection(write=True) as db:
        db.execute('DELETE FROM image_listing')
    assert AnnotationStore(store.root, store.manual_source).list()['images'][0] == summary


def test_queue_read_does_not_wait_for_background_snapshot(tmp_path):
    store = AnnotationStore(tmp_path / 'workspace', tmp_path / 'none')
    store.list()
    with ThreadPoolExecutor(max_workers=1) as executor:
        with store.connection() as snapshot:
            snapshot.execute('SELECT count(*) FROM images').fetchone()
            assert executor.submit(store.list).result(timeout=2)['images'] == []
