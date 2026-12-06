"""Regression coverage for real detector serialization and independent grading."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from src.annotation.hybrid import prepare_predictions
from src.inference.association import ParentAnchor, score_part_parent
from src.inference.part_types import PartDetection


@pytest.mark.parametrize('dtype', [np.float32, np.float64])
def test_detector_numpy_coordinates_can_be_persisted(dtype):
    box = tuple(dtype(x) for x in (1, 2, 90, 80))
    score = score_part_parent(box, ParentAnchor(1, box, .9))
    restored = json.loads(json.dumps(score.to_dict(), allow_nan=False))
    assert restored['center_inside'] is True
    assert restored['part_inside_fraction'] == 1


@pytest.mark.parametrize('has_grade', [False, True])
def test_grade_evidence_never_changes_or_removes_geometry(has_grade):
    part = PartDetection.from_source_class(0, .8, (5, 5, 25, 25), [(5, 5), (25, 5), (15, 25)])
    grade = PartDetection.from_source_class(9, .4, part.bbox)
    geometry = SimpleNamespace(predict=lambda _: [part], weights_path='validated-geometry.pt')
    grader = SimpleNamespace(predict=lambda _: [grade] if has_grade else [], weights_path='graded.pt')
    detector = SimpleNamespace(model=None)
    _, prepared, evidence = prepare_predictions(np.full((32, 32, 3), 255, np.uint8), detector, grader, geometry=geometry)
    predictions = prepared.infer_crop(None)
    assert len(predictions) == 1
    assert predictions[0].mask == part.mask
    assert predictions[0].confidence == part.confidence
    assert predictions[0].source_class_id == (9 if has_grade else 0)
    assert evidence['separate_geometry_model'] is True


def test_crop_recovery_does_not_duplicate_existing_body(monkeypatch):
    body = PartDetection.from_source_class(0, .8, (5, 5, 25, 25), [(5, 5), (25, 5), (15, 25)])
    fragment = PartDetection.from_source_class(0, .9, (8, 8, 20, 20))
    tail = PartDetection.from_source_class(2, .7, (24, 24, 30, 30))
    geometry = SimpleNamespace(predict=lambda _: [body], weights_path='geometry.pt', device='cpu',
        model=SimpleNamespace(predict=lambda **_: [object()]))
    monkeypatch.setattr('src.annotation.hybrid.part_detections_from_result', lambda _: [fragment, tail])
    grader = SimpleNamespace(predict=lambda _: [], weights_path='grades.pt')
    detector = SimpleNamespace(model=True, detect=lambda _: [SimpleNamespace(bbox=(1, 1, 31, 31), confidence=.9)])
    _, prepared, _ = prepare_predictions(np.full((32, 32, 3), 255, np.uint8), detector, grader, geometry=geometry)
    predictions = prepared.infer_crop(None)
    assert [p.region for p in predictions] == ['Body', 'Tail']
    assert predictions[0].mask == body.mask
