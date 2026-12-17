"""Synthetic workflow checks, not fish accuracy estimates or real annotations."""
from copy import deepcopy
import importlib
import json
import sqlite3

import cv2
from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
import pytest

from src.api.learning_router import create_learning_router
from src.api.learning_store import LearningStore
from src.inference.case_learning import descriptors, retrieve


PIPELINE = {"feature_schema": "owned_mask_geometry_v1", "model1_sha256": "frozen-1", "model2_sha256": "frozen-2", "pipeline_source_sha256": "fixed"}


def image(seed=1):
    return np.random.default_rng(seed).integers(0, 255, (64, 96, 3), dtype=np.uint8)


def fish(grade="Ungraded"):
    return {"id": 4, "bbox": [4., 5., 50., 58.], "quality": grade, "parts": [], "analysis": {
        "final_grade": grade, "reason_codes": ["insufficient_support"],
        "segmentation": {"backend": "mobilesam_experimental", "mask_overlay": {
            "coordinate_space": "original_frame", "contours": [[[5, 6], [45, 6], [45, 55], [5, 55]]]}},
        "head_integrity": {"reliable_ownership": True, "classification": "unverified_nondetection",
            "clipping_checks": {"native_frame_contact": False}, "failed_rejection_gates": [],
            "head_detection_status": {"accepted_count": 0},
            "mathematical_geometry": {"status": "measured", "orientation_reliable": True,
                "fish_length_px": 100., "body_width_px": 20., "reasons": [],
                "features": {"anterior_to_body_width_ratio": .8, "anterior_taper_ratio": .9,
                    "endpoint_flatness": .01, "contour_curvature": .1,
                    "abrupt_body_termination": .9, "normalized_anterior_shape_deviation": .2},
                "width_profile": [{"position": p / 100, "width_to_body_ratio": .8} for p in (5, 10, 20, 35, 50, 65, 80, 90, 95)]}}}}


def label(**changes):
    return {"grade": "Rejected", "head_condition": "obscured/uncertain", "reviewer": "Synthetic test reviewer",
        "annotation_source": "Synthetic test labels", "annotation_reference": "synthetic-only.json#4",
        "matches_external_annotation": True, "verification_status": "verified", **changes}


@pytest.fixture
def store(tmp_path):
    return LearningStore(tmp_path / "inspection.sqlite3", tmp_path / "media")


def observe(store, *, seed=1, grade="Ungraded", split="learning_train", pipeline=None):
    source = store.register_source(image(seed), name="synthetic.png", split=split)
    return store.observe(source["source_id"], fish(grade), pipeline=pipeline or PIPELINE)


def test_unspecified_upload_split_reuses_registered_split_and_defaults_for_new_sources(store):
    held_out = store.register_source(image(), split="held_out_test")
    assert store.register_source(image(), split=None) == held_out
    assert store.register_source(image(17), split=None)["split"] == "learning_train"
    with pytest.raises(ValueError, match="Source split is immutable"):
        store.register_source(image(), split="learning_train")


@pytest.mark.parametrize("grade", ["Class A", "Class B", "Class C", "Rejected"])
def test_graded_fish_cannot_be_taught_or_overwritten(store, grade):
    item = observe(store, grade=grade)
    assert not item["eligible_for_review"]
    with pytest.raises(ValueError, match="originally Ungraded"):
        store.review(item["observation_id"], label())
    assert store.assist(item["observation_id"])["category"] == "Ineligible"
    assert store.observation(item["observation_id"])["original"]["quality"] == grade


def test_grade_once_rerun_and_restart_restores_separate_human_grade(store):
    item = observe(store)
    first = store.review(item["observation_id"], label())
    retry = store.review(item["observation_id"], label())
    assert retry["revision"] == first["revision"] == 1
    assert len(store.audit(first["case_id"])) == 1
    restarted = LearningStore(store.path, store.media_root)
    source = restarted.register_source(image(), name="renamed-image.png")
    rerun = fish()
    restarted.attach(source["source_id"], rerun, pipeline=PIPELINE)
    assert rerun["quality"] == rerun["analysis"]["final_grade"] == "Ungraded"
    assert rerun["learning"]["human_verified_grade"] == "Rejected"
    assert rerun["learning"]["display_grade_source"] == "Original AI Grade"
    assert rerun["grade_sources"]["original_ai_grade"] == "Ungraded"
    assert rerun["grade_sources"]["human_verified_grade"] == "Rejected"
    assert rerun["learning"]["observation_id"] == item["observation_id"]
    assert len(restarted.cases()) == 1
    with sqlite3.connect(store.path) as db, pytest.raises(sqlite3.IntegrityError, match="immutable"):
        db.execute("UPDATE learning_observations SET original_ai_grade='Rejected'")


def test_review_survives_pipeline_change_box_jitter_and_detector_id_reordering(store):
    item = observe(store)
    saved = store.review(item['observation_id'], label())
    original = deepcopy(store.observation(item['observation_id'])['original'])
    rerun = fish(); rerun['id'] = 99; rerun['bbox'] = [4.01, 5.02, 50.01, 58.02]
    store.attach(item['source_id'], rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'updated'})
    current = rerun['learning']
    assert current['observation_id'] != item['observation_id']
    assert current['review_observation_id'] == item['observation_id']
    assert current['case']['case_id'] == saved['case_id']
    assert current['review_match']['status'] == 'matched_exact_source_and_unique_bbox'
    assert current['review_match']['bbox_iou'] >= .99
    assert current['review_match']['pipeline_changed']
    assert current['human_verified_grade'] == 'Rejected'
    assert rerun['quality'] == rerun['grade_sources']['original_ai_grade'] == 'Ungraded'
    assert store.observation(current['observation_id'])['case'] is None
    assert store.observation(item['observation_id'])['original'] == original
    assert len(store.cases()) == 1
    assert current['learning_assisted']['grade'] is None


def test_retained_review_can_be_shown_beside_a_new_automatic_grade_but_cannot_teach_it(store):
    item = observe(store); store.review(item['observation_id'], label())
    rerun = fish('Class A')
    store.attach(item['source_id'], rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'updated'})
    learning = rerun['learning']
    assert rerun['grade_sources']['original_ai_grade'] == 'Class A'
    assert rerun['grade_sources']['human_verified_grade'] == 'Rejected'
    assert not learning['eligible_for_review']
    assert learning['review_observation_id'] == item['observation_id']
    with pytest.raises(ValueError, match='originally Ungraded'):
        store.review(learning['observation_id'], label())


@pytest.mark.parametrize('inactive', ['deleted', 'excluded', 'uncertain', 'disputed'])
def test_relinking_never_restores_an_inactive_or_unverified_human_grade(store, inactive):
    item = observe(store)
    saved = store.review(item['observation_id'], label())
    if inactive == 'deleted':
        store.delete(saved['case_id'], reviewer='Synthetic reviewer', expected_revision=saved['revision'])
    else:
        store.review(item['observation_id'], label(expected_revision=saved['revision'],
            **({'excluded': True} if inactive == 'excluded' else {'verification_status': inactive})))
    rerun = fish()
    store.attach(item['source_id'], rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'updated'})
    assert rerun['grade_sources']['human_verified_grade'] is None
    assert rerun['quality'] == 'Ungraded'
    assert len(store.cases(include_deleted=True)) == 1


def test_conflicting_source_box_cases_do_not_select_an_arbitrary_grade(store):
    item = observe(store); store.review(item['observation_id'], label())
    second = store.observe(item['source_id'], fish(), pipeline={**PIPELINE, 'pipeline_source_sha256': 'second'})
    store.review(second['observation_id'], label(grade='Class B'))
    rerun = fish()
    store.attach(item['source_id'], rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'third'})
    assert rerun['grade_sources']['human_verified_grade'] is None
    assert rerun['learning']['review_match'] == {'status': 'ambiguous_source_bbox_reviews', 'matching_cases': 2}
    assert len(store.cases()) == 2


def test_same_fish_repeated_grade_reviews_restore_once_without_merging_cases(store):
    item = observe(store); store.review(item['observation_id'], label(head_condition='intact', head_condition_verified=True))
    second = store.observe(item['source_id'], fish(), pipeline={**PIPELINE, 'pipeline_source_sha256': 'second'})
    latest = store.review(second['observation_id'], label())
    rerun = fish()
    store.attach(item['source_id'], rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'third'})
    assert rerun['learning']['human_verified_grade'] == 'Rejected'
    assert rerun['learning']['case']['case_id'] == latest['case_id']
    assert rerun['learning']['case']['review']['head_condition'] == 'obscured/uncertain'
    assert rerun['learning']['review_match']['matching_cases'] == 2
    assert rerun['learning']['review_observation_id'] == second['observation_id']
    assert len(store.cases()) == 2


@pytest.mark.parametrize('different', ['source_pixels', 'fish_bbox', 'held_out'])
def test_historical_review_matching_keeps_source_fish_and_split_boundaries(store, different):
    item = observe(store); store.review(item['observation_id'], label())
    source_id = item['source_id']; rerun = fish()
    if different != 'fish_bbox':
        source_id = store.register_source(image(17), split='held_out_test' if different == 'held_out' else 'learning_train')['source_id']
    else:
        rerun['bbox'] = [5., 5., 51., 58.]
    store.attach(source_id, rerun, pipeline={**PIPELINE, 'pipeline_source_sha256': 'updated'})
    assert rerun['grade_sources']['human_verified_grade'] is None
    assert rerun['learning']['review_observation_id'] is None


def test_display_relink_never_transfers_mask_validation_or_cross_pipeline_learning(store):
    item = observe(store)
    store.review(item['observation_id'], label(mask_manually_verified=True, bbox_manually_verified=True))
    changed = {**PIPELINE, 'pipeline_source_sha256': 'updated'}
    rerun = fish(); analysis = deepcopy(rerun['analysis'])
    store.attach(item['source_id'], rerun, pipeline=changed)
    assert rerun['learning']['human_verified_grade'] == 'Rejected'
    assert rerun['analysis'] == analysis
    query = observe(store, seed=19, pipeline=changed)
    assert store.assist(query['observation_id'])['neighbors'] == []
    assert all(row['pipeline'] == PIPELINE for row in store.export()['items'])


@pytest.mark.parametrize("changes", [
    {"matches_external_annotation": False}, {"annotation_reference": ""}, {"reviewer": ""},
    {"head_condition": "missing", "head_condition_verified": False},
    {"grade": "Class A", "head_condition": "missing", "head_condition_verified": True}])
def test_external_annotation_and_separate_head_confirmation_required(store, changes):
    item = observe(store)
    with pytest.raises(ValueError):
        store.review(item["observation_id"], label(**changes))
    assert not store.cases()


def test_exclusion_correction_delete_and_audit_update_retrieval(store):
    item = observe(store)
    saved = store.review(item["observation_id"], label())
    query = observe(store, seed=5)
    found = store.assist(query["observation_id"])
    assert found["neighbors"][0]["case_id"] == saved["case_id"]
    excluded = store.review(item["observation_id"], label(expected_revision=1, excluded=True))
    assert not store.assist(query["observation_id"])["neighbors"]
    with pytest.raises(ValueError, match="changed"):
        store.review(item["observation_id"], label(expected_revision=1, grade="Class B"))
    corrected = store.review(item["observation_id"], label(expected_revision=excluded["revision"], grade="Class B"))
    assert store.assist(query["observation_id"])["neighbors"][0]["grade"] == "Class B"
    store.delete(corrected["case_id"], reviewer="Synthetic reviewer", expected_revision=corrected["revision"])
    assert not store.cases() and not store.assist(query["observation_id"])["neighbors"]
    assert [r["action"] for r in store.audit(saved["case_id"])] == ["verify", "correct", "correct", "delete"]
    assert store.assist(query["observation_id"])["bank_version"] > found["bank_version"]


def test_heldout_and_near_duplicate_sources_are_isolated_before_lookup(store):
    item = observe(store, split="held_out_test")
    assert store.assist(item["observation_id"])["neighbors"] == []
    assert not item["eligible_for_review"]
    with pytest.raises(ValueError):
        store.review(item["observation_id"], label())
    with pytest.raises(ValueError, match="split"):
        store.register_source(image(), split="learning_train")
    with pytest.raises(ValueError, match="crosses"):
        store.register_source(np.rot90(image()), split="learning_train")
    validation = observe(store, seed=5, split="validation")
    saved = store.review(validation["observation_id"], label())
    assert saved["state"] == "review_only"
    assert store.export()["items"] == []


def test_uncertain_masks_are_remembered_as_human_labels_but_never_teach(store):
    source = store.register_source(image())
    record = fish()
    record["analysis"]["head_integrity"]["reliable_ownership"] = False
    item = store.observe(source["source_id"], record, pipeline=PIPELINE)
    case = store.review(item["observation_id"], label())
    assert case["state"] == "review_only"
    result = store.assist(item["observation_id"])
    assert result["grade"] is None and "mask_ownership_unreliable" in result["decision_reasons"]


def test_deleted_case_can_be_explicitly_reverified_without_losing_history(store):
    item = observe(store)
    saved = store.review(item["observation_id"], label())
    store.delete(saved["case_id"], reviewer="Synthetic reviewer", expected_revision=1)
    current = store.observation(item["observation_id"])
    assert current["case"] is None and current["case_tombstone_revision"] == 2
    restored = store.review(item["observation_id"], label(expected_revision=2, grade="Class B"))
    assert restored["revision"] == 3 and restored["review"]["grade"] == "Class B"
    assert len(store.audit(saved["case_id"])) == 3


def test_uncertain_and_disputed_annotations_never_enter_the_bank(store):
    item = observe(store)
    saved = store.review(item["observation_id"], label(verification_status="disputed"))
    assert saved["state"] == "review_only" and not saved["ready"]
    source = store.register_source(image())
    row = fish()
    store.attach(source["source_id"], row, pipeline=PIPELINE)
    assert row["learning"]["human_verified_grade"] is None
    assert not store.export()["items"]


def test_simplified_review_generates_reference_and_records_actual_verification_basis(store):
    item = observe(store)
    payload = {"review_workflow": "direct_review", "grade": "Rejected", "head_condition": "missing",
        "reviewer": "Synthetic reviewer", "verification_status": "verified"}
    saved = store.review(item["observation_id"], payload)
    review = saved["review"]
    assert review["annotation_reference"] == "RT-" + item["observation_id"]
    assert review["annotation_source"] == "Review & Teach reviewer selection"
    assert review["reviewer_confirmed_grade"] and review["reviewer_confirmed_head_condition"]
    assert review["head_condition_verified"]
    assert review["matches_external_annotation"] is False
    assert review["external_head_annotation_verified"] is False
    assert review["verification_basis"] == "reviewer_selection"
    assert store.review(item["observation_id"], payload)["revision"] == saved["revision"]
    changed = store.review(item["observation_id"], {**payload, "expected_revision": saved["revision"], "head_condition": "obscured/uncertain"})
    assert not changed["review"]["head_condition_verified"]
    assert not changed["review"]["reviewer_confirmed_head_condition"]


def test_new_images_are_not_silently_graded_from_a_nearest_neighbor(store):
    for seed in (1, 2, 3):
        item = observe(store, seed=seed)
        store.review(item["observation_id"], label(grade="Class A", head_condition="intact", head_condition_verified=True))
    query = observe(store, seed=10)
    result = store.assist(query["observation_id"])
    assert len(result["neighbors"]) == 3
    assert result["class_agreement"] and result["suggested_grade"] == "Class A"
    assert result["grade"] is None and result["confidence"] is None
    assert "automatic_assistance_not_validated" in result["decision_reasons"]
    original = store.observation(query["observation_id"])["original"]
    assert original["quality"] == "Ungraded"
    exported = store.export()
    assert len(exported["items"]) == 3
    assert all(not row["mask_validated"] and not row["bbox_validated"] for row in exported["items"])


def test_api_review_crop_audit_and_delete(store):
    item = observe(store)
    app = FastAPI()
    app.include_router(create_learning_router(lambda: store))
    client = TestClient(app)
    base = '/api/learning/observations/' + item["observation_id"]
    assert client.get(base + '/crop?overlay=true').headers['content-type'] == 'image/png'
    assert client.post(base + '/review', json=label()).status_code == 200
    case = client.get(base).json()["case"]
    assert client.get('/api/learning/cases').json()["total"] == 1
    assert len(client.get('/api/learning/cases/' + case['case_id'] + '/audit').json()['items']) == 1
    assert client.post(base + '/review', content='{').status_code == 400
    assert client.post(base + '/review', json=[]).status_code == 422
    assert client.request('DELETE', '/api/learning/cases/' + case['case_id'], json={}).status_code == 422
    response = client.request('DELETE', '/api/learning/cases/' + case['case_id'], json={'reviewer': 'Synthetic reviewer', 'expected_revision': 1})
    assert response.status_code == 200


def test_analyze_media_grade_once_and_rerun_api(tmp_path, monkeypatch):
    app = importlib.import_module('src.api.app')
    store = LearningStore(tmp_path / 'app.sqlite3', tmp_path / 'media')
    monkeypatch.setattr(app, 'get_learning_store', lambda: store)
    monkeypatch.setattr(app, '_learning_pipeline', lambda fish: PIPELINE)
    monkeypatch.setattr(app.model, 'model', object())
    class Analyzer:
        def analyze(self, frame, **kwargs):
            ok, png = cv2.imencode('.png', frame)
            return {'fish': [fish()], 'annotated_image': 'data:image/png;base64,synthetic',
                    'quality_counters': {'Ungraded': 1}}
    monkeypatch.setattr(app, 'image_analyzer', Analyzer())
    monkeypatch.setattr(app.mask_preview_snapshots, 'remember', lambda *args: None)
    monkeypatch.setattr(app, 'complete_inspection_payload', lambda result, **kwargs: result)
    client = TestClient(app.app)
    ok, encoded = cv2.imencode('.png', image())
    headers = {'x-filename': 'synthetic.png', 'content-type': 'image/png'}
    first = client.post('/api/analyze-image', content=encoded.tobytes(), headers=headers)
    assert first.status_code == 200, first.text
    row = first.json()['fish'][0]
    observation_id = row['learning']['observation_id']
    reviewed = client.post('/api/learning/observations/' + observation_id + '/review', json=label())
    assert reviewed.status_code == 200, reviewed.text
    second = client.post('/api/analyze-image', content=encoded.tobytes(), headers=headers).json()
    assert second['fish'][0]['quality'] == 'Ungraded'
    assert second['fish'][0]['learning']['human_verified_grade'] == 'Rejected'
    assert second['fish'][0]['learning']['observation_id'] == observation_id
    assert second['quality_counters'] == {'Ungraded': 1}
    assert second['original_ai_annotated_image'] == first.json()['annotated_image']
    assert second['annotated_image'] == first.json()['annotated_image']
    assert second['display_annotation_source'] == 'Original AI Grade'
    assert second['grade_source_summary']['automatic_classified'] == 0
    assert second['grade_source_summary']['human_verified'] == 1
