"""Research ZIP pixel fidelity, mathematical provenance and split isolation."""
from copy import deepcopy
from contextlib import nullcontext
import csv
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import cv2
import numpy as np
import pytest

from src.api.learning_store import LearningStore
from src.api.research_export import build_research_zip
from src.api.research_pixels import decode_runs, retain_candidate_mask
from src.api.research_provenance import split_audit
from src.inference.feature_pixels import mask_runs
from src.inference.whole_fish_measurements import measure_whole_fish, publish_whole_fish_visualizations


def setup_case(tmp_path, grade='Ungraded', split='learning_train'):
    root = tmp_path/'repo'; (root/'configs').mkdir(parents=True)
    (root/'configs/research_export.json').write_text(json.dumps({'reference_record_files': [], 'calibration_files': []}))
    frame = np.random.default_rng(12).integers(40, 210, (96, 260, 3), dtype=np.uint8)
    mask = np.zeros(frame.shape[:2], np.uint8)
    cv2.ellipse(mask, (130, 48), (105, 22), 0, 0, 360, 1, -1)
    mask[45:49, 129:132] = 0  # a real hole must survive binary export
    pixel_hash = hashlib.sha256(frame.tobytes()).hexdigest()
    metadata = {'feature_pixels_reliable': True, 'frame_id': 'test-frame', 'parent_track_id': 1,
        'native_pixels_modified': False, 'native_frame_shape': list(mask.shape), 'full_fish_measurements_allowed': True,
        'frame_pixels_sha256': pixel_hash}
    whole = measure_whole_fish(frame, mask.astype(bool), metadata)
    bounds = SimpleNamespace(x1=0, y1=0, x2=260, y2=96)
    overlay = publish_whole_fish_visualizations(whole, bounds, 'test-frame', 1, image_bgr=frame, fish_mask=mask.astype(bool))
    candidate = {'coordinate_space': 'original_frame', 'frame_height_px': 96, 'frame_width_px': 260,
        'frame_pixels_sha256': pixel_hash, 'sample_pixel_count': int(mask.sum()), 'support_runs': mask_runs(mask.astype(bool))}
    fish = {'id': 1, 'bbox': [24., 25., 237., 72.], 'quality': grade, 'quality_confidence': .7, 'parts': [],
        'analysis': {'final_grade': grade, 'whole_fish_feature_measurements': whole, **overlay,
            'verdict_reason_text': 'Head evidence below threshold', 'reason_codes': ['UG_INSUFFICIENT_EVIDENCE'],
            'weighted_scores': {'Class B': .68, 'Class C': .32},
            'frame_performance': {'total_processing_ms': 128.5, 'model2_inference_ms': 37, 'timing_scope': 'whole decoded frame'},
            'performance': {'grading_engine_ms': 18.5, 'total_processing_ms': 128.5},
            'model1_detection': {'confidence': .9, 'bbox': [24, 25, 237, 72]},
            'model2_debug': {'raw_detections': [], 'reasons': ['software_fixture']},
            'research_masks': {'raw_mobilesam': candidate},
            'supporting_feature_fusion': {'contribution_applied': False, 'components': {
                'size': {'configured_weight': .15, 'effective_weight': 0, 'eligible': False, 'exclusion_reasons': ['unvalidated']}}}}}
    store = LearningStore(root/'history.sqlite3', root/'learning_media')
    source = store.register_source(frame, name='source.png', split=split, group_id='capture-1')
    observation = store.observe(source['source_id'], fish, pipeline={'fixture': 'v1'})
    return root, store, source, observation, frame, mask, fish


def archive_for(root, store, observation):
    stream = build_research_zip([], root=root, database=store.path, media_root=store.media_root,
        observation_ids=[observation['observation_id']])
    return stream, zipfile.ZipFile(stream)


def one_json(archive, suffix):
    paths = [n for n in archive.namelist() if n.endswith(suffix)]
    assert len(paths) == 1, paths
    return json.loads(archive.read(paths[0]))


def test_shared_evidence_and_policy_are_traceable_to_the_recorded_fish(tmp_path):
    root, store, _, _, _, _, fish = setup_case(tmp_path)
    fish['analysis']['frame_performance']['fixture'] = 'x' * 10000
    fish['analysis']['grading_config'] = {'supporting_features': {'enabled': True, 'mode': 'validated'}}
    fish['analysis']['supporting_feature_fusion']['schema_version'] = 'recorded_policy_projection_v1'
    fish['analysis']['supporting_feature_fusion']['mode'] = 'measure_only'
    second = {**fish, 'id': 2, 'bbox': [24., 48., 237., 72.]}
    stream = build_research_zip([fish, second], root=root, database=store.path, media_root=store.media_root, detail='recorded')
    with stream, zipfile.ZipFile(stream) as archive:
        files = [name for name in archive.namelist() if name.endswith('/recorded_ai_event.json')]
        first, second = [json.loads(archive.read(name)) for name in files]
        reference = first['analysis']['frame_performance']
        assert second['analysis']['frame_performance'] == reference
        content = archive.read(reference['$tamban_ref'])
        assert hashlib.sha256(content).hexdigest() == reference['sha256']
        assert json.loads(content) == fish['analysis']['frame_performance']
        policy = json.loads(archive.read('provenance/grading_policy.json'))
        assert list(policy['recorded_configurations'].values()) == [{'enabled': True, 'mode': 'validated'}]
        assert [row['recorded_mode'] for row in policy['observations']] == ['measure_only'] * 2
        assert all(not row['weighted_mixture_applied'] for row in policy['observations'])


@pytest.mark.parametrize('detail', ['recorded', 'full'])
def test_export_preserves_active_assisted_policy_and_used_score_components(tmp_path, detail):
    from test_assisted_feature_grading import evidence, score

    root, store, _, _, _, _, fish = setup_case(tmp_path)
    result = score(evidence(frame=1))
    assert result.quality == 'Class B'
    fish.update(quality=result.quality, quality_confidence=result.quality_confidence, analysis=result.analysis)
    stream = build_research_zip([fish], root=root, database=store.path, media_root=store.media_root, detail=detail)
    with stream, zipfile.ZipFile(stream) as archive:
        assert archive.testzip() is None
        policy = json.loads(archive.read('provenance/grading_policy.json'))
        captured, = policy['recorded_configurations'].values()
        assert captured['enabled'] is True and captured['mode'] == 'assisted'
        assert policy['observations'][0]['weighted_mixture_applied'] is True
        components = list(csv.DictReader(io.StringIO(archive.read('summary/grading_components.csv').decode('utf-8-sig'))))
        color, = [row for row in components if row['feature'] == 'color']
        assert color['used_in_final_decision'] == 'True' and float(color['applied_weight']) > 0.
        assert color['feature_observation_frame_id'] == '1'
        actual = [json.loads(row['actual_weighted_contribution'])['Class B'] for row in components]
        assert sum(actual) == pytest.approx(result.quality_confidence)


def test_background_api_streams_the_completed_archive(tmp_path, monkeypatch):
    from importlib import import_module
    from time import monotonic, sleep
    from fastapi.testclient import TestClient
    from src.api.research_jobs import ResearchExportJobs

    root, store, _, observation, _, _, _ = setup_case(tmp_path)
    app = import_module('src.api.app')
    jobs = ResearchExportJobs()
    monkeypatch.setattr(app, 'REPO_ROOT', root)
    monkeypatch.setattr(app, 'inspection_database', SimpleNamespace(path=store.path))
    monkeypatch.setattr(app, 'research_export_jobs', jobs)
    client = TestClient(app.app)
    try:
        submitted = client.post('/api/export/research?background=true', json={
            'observation_ids': [observation['observation_id']], 'detail': 'recorded'})
        assert submitted.status_code == 200
        url = '/api/export/research/' + submitted.json()['job_id']
        deadline = monotonic() + 5
        while monotonic() < deadline:
            status = client.get(url).json()
            if status['status'] != 'running':
                break
            sleep(.01)
        assert status['status'] == 'ready', status
        assert status['processed_fish'] == status['total_fish'] == 1
        response = client.get(url + '/download')
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert archive.testzip() is None
        assert client.get(url + '/download').status_code == 404
    finally:
        jobs.close()


def test_exact_pixels_masks_geometry_and_no_state_mutation(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    before_db = hashlib.sha256(store.path.read_bytes()).hexdigest()
    before_fish = deepcopy(fish)
    stream, archive = archive_for(root, store, observation)
    with stream, archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['fish_count'] == manifest['original_image_count'] == 1
        # No recorded configuration for this legacy inspection. Never invent a mixture.
        assert manifest['configured_weights'] is None
        summary, = csv.DictReader(io.StringIO(archive.read('summary/fish.csv').decode('utf-8-sig')))
        assert summary['grade_comparison'] == 'no_verified_label'
        assert summary['verdict_reason_text'] == 'Head evidence below threshold'
        assert json.loads(summary['class_support']) == {'Class B': .68, 'Class C': .32}
        assert summary['frame_runtime_ms'] == '128.5'
        assert summary['frame_timing_scope'] == 'whole decoded frame'
        assert json.loads(summary['frame_timing_stages_ms']) == {'model2_inference_ms': 37}
        assert json.loads(summary['fish_stage_timings_ms']) == {'grading_engine_ms': 18.5}
        assert json.loads(summary['excluded_supporting_features']) == {'size': ['unvalidated']}
        for suffix in ('/exclusive_feature_sample.png', '/raw_mobilesam.png'):
            name = next(n for n in archive.namelist() if n.endswith(suffix))
            decoded = cv2.imdecode(np.frombuffer(archive.read(name), np.uint8), cv2.IMREAD_GRAYSCALE)
            assert np.array_equal(decoded, mask*255)
        image = cv2.imdecode(np.frombuffer(archive.read('images/decoded/'+source['content_sha256']+'.png'), np.uint8), cv2.IMREAD_COLOR)
        assert np.array_equal(image, frame)
        geometry = one_json(archive, '/derived_geometry.json')
        assert geometry['matches_recorded_dimensions']
        assert geometry['used_for_grading'] is False
        widths = []
        for t in geometry['transects']:
            tangent = np.array(t['tangent_unit']); normal = np.array(t['normal_unit'])
            assert abs(np.dot(tangent, normal)) < 1e-10
            endpoints = np.array(t['endpoints']); widths.append(t['width_px'])
            assert abs(np.linalg.norm(endpoints[1]-endpoints[0])+1-t['width_px']) < 1e-8
            xy = np.rint(endpoints).astype(int)
            assert mask[xy[:, 1], xy[:, 0]].all()
        assert max(widths) == pytest.approx(geometry['recorded_dimensions']['width_px'])
        distributions = one_json(archive, '/pixel_distributions.json')
        for h in distributions['histograms'].values():
            assert sum(h['counts']) == int(mask.sum())
        table = np.load(io.BytesIO(archive.read(distributions['per_pixel_table']['path'])), allow_pickle=False)
        assert len(table['x']) == int(mask.sum())
        assert np.array_equal(table['rgb'], frame[table['y'], table['x'], ::-1])
        assert np.allclose(table['hsv'][:, 2], table['rgb'].max(axis=1)/255)
        assert len(distributions['glcm']['matrix']) == 16
        assert sum(distributions['lbp']['histogram']) == pytest.approx(1)
        for entry in json.loads(archive.read('artifact_manifest.json'))['artifacts']:
            if entry['status'] == 'available':
                assert hashlib.sha256(archive.read(entry['path'])).hexdigest() == entry['sha256']
        identity = one_json(archive, '/identity.json')
        assert identity['physical_specimen_id'] is None
        assert one_json(archive, '/recorded_ai_event.json') == observation['original']
        assert archive.testzip() is None
    assert fish == before_fish
    assert hashlib.sha256(store.path.read_bytes()).hexdigest() == before_db


def test_recorded_zip_keeps_grade_source_and_saved_evidence_without_rebuilding_pixels(tmp_path, monkeypatch):
    from src.api import research_export

    root, store, source, observation, _, mask, _ = setup_case(tmp_path)

    def unexpected(*args):
        pytest.fail("The recorded export must not rebuild pixel-level artifacts")

    monkeypatch.setattr(research_export, "geometry_detail", unexpected)
    monkeypatch.setattr(research_export, "pixel_distributions", unexpected)
    monkeypatch.setattr(research_export, "pixel_table", unexpected)
    stream = build_research_zip([], root=root, database=store.path, media_root=store.media_root,
        observation_ids=[observation['observation_id']], detail="recorded")
    with stream, zipfile.ZipFile(stream) as archive:
        source_name = f"images/original/{source['content_sha256']}.png"
        assert hashlib.sha256(archive.read(source_name)).hexdigest() == source["content_sha256"]
        assert json.loads(archive.read("manifest.json"))["export_detail"] == "recorded"
        assert "provenance/split_audit.json" in archive.namelist()
        assert one_json(archive, "/grading_decision.json")["final_grade"] == "Ungraded"
        recorded = one_json(archive, "/recorded_ai_event.json")
        assert np.array_equal(decode_runs(recorded["analysis"]["whole_fish_mask_overlay"], mask.shape), mask)
        assert not any("/decoded/" in name or name.endswith("pixel_values.npz") for name in archive.namelist())
        assert archive.testzip() is None


def test_partial_or_missing_evidence_is_explained_not_invented(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    (root/'configs/research_export.json').write_text(json.dumps({
        'reference_record_files': ['missing-references.json'], 'calibration_files': [],
    }))
    fish['analysis']['whole_fish_feature_measurements']['features']['size'].update(measurement_reliable=False, measurement_reason='clipped_fish')
    fish['analysis']['research_masks'] = {}
    fish['analysis'].pop('whole_fish_mask_overlay')
    stream = build_research_zip([fish], root=root, database=root/'nonexistent.sqlite', media_root=store.media_root)
    with stream, zipfile.ZipFile(stream) as archive:
        missing = [a for a in json.loads(archive.read('artifact_manifest.json'))['artifacts'] if a['status'] == 'unavailable']
        assert {'raw_mobilesam', 'exclusive_feature_sample', 'pixel_distributions', 'original_image', 'individual_crop'} <= {a['artifact'] for a in missing}
        assert {'artifact': 'missing-references.json', 'reason': 'reference_records_not_retained', 'status': 'unavailable'} in missing
        assert not any(n.endswith('/derived_geometry.json') or n.startswith('images/') for n in archive.namelist())
        assert one_json(archive, '/identity.json')['dataset_split'] is None
        assert one_json(archive, '/learning.json')['review_teach_policy_eligible'] is False


def test_source_tampering_blocks_original_pixels_and_recomputation(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    (store.media_root/(source['content_sha256']+'.source')).write_bytes(b'tampered')
    stream, archive = archive_for(root, store, observation)
    with stream, archive:
        missing = json.loads(archive.read('artifact_manifest.json'))['artifacts']
        assert any(a.get('reason') == 'retained_original_hash_mismatch' for a in missing)
        assert not any(n.endswith('/pixel_values.npz') for n in archive.namelist())


def test_saved_raw_mask_survives_without_source_or_feature_metadata(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    fish['analysis']['whole_fish_feature_measurements'] = {}
    stream = build_research_zip([fish], root=root, database=root/'missing.sqlite', media_root=store.media_root)
    with stream, zipfile.ZipFile(stream) as archive:
        path = next(n for n in archive.namelist() if n.endswith('/raw_mobilesam.png'))
        decoded = cv2.imdecode(np.frombuffer(archive.read(path), np.uint8), cv2.IMREAD_GRAYSCALE)
        assert np.array_equal(decoded, mask*255)
        assert not any(n.endswith('/pixel_values.npz') for n in archive.namelist())


def test_verified_annotation_separate_and_rejected_review_restriction_preserved(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    store.review(observation['observation_id'], {'grade': 'Class B', 'verification_status': 'verified',
        'reviewer': 'research reviewer', 'annotation_source': '=annotator supplied grade', 'annotation_reference': 'sheet-12',
        'matches_external_annotation': True, 'head_condition': 'intact', 'head_condition_verified': True})
    stream, archive = archive_for(root, store, observation)
    with stream, archive:
        record = one_json(archive, '/recorded_ai_event.json')
        assert record['quality'] == 'Ungraded'
        rows = list(csv.DictReader(io.StringIO(archive.read('ground_truth/learning_train/annotations.csv').decode('utf-8-sig'))))
        assert rows[0]['verified_grade'] == 'Class B'
        summary, = csv.DictReader(io.StringIO(archive.read('summary/fish.csv').decode('utf-8-sig')))
        assert summary['grade_comparison'] == 'abstained'
        assert rows[0]['annotation_source'].startswith("'=")
        assert rows[0]['crack_severity'] == ''
        assert any(n.startswith('ground_truth/learning_train/') and n.endswith('.json') for n in archive.namelist())
    rejected = store.observe(source['source_id'], {**fish, 'quality': 'Rejected', 'analysis': {**fish['analysis'], 'final_grade': 'Rejected'}}, pipeline={'different': True})
    with pytest.raises(ValueError, match='Only originally Ungraded'):
        store.review(rejected['observation_id'], {})


def test_transitive_identity_groups_quarantine_all_cross_role_derivatives():
    rows = [{'research_record_id': 'learning', 'research_role': 'learning_train', 'image_sha256': 'a', 'capture_group': 'g1'},
            {'research_record_id': 'reference', 'research_role': 'calibration_reference', 'image_sha256': 'a', 'capture_group': 'g2'},
            {'research_record_id': 'test', 'research_role': 'held_out_test', 'image_sha256': 'b', 'capture_group': 'g2'},
            {'research_record_id': 'independent', 'research_role': 'held_out_test', 'image_sha256': 'c', 'capture_group': 'g3'}]
    audit = split_audit(rows)
    assert len(audit['conflicts']) == 1
    for key in ('learning', 'reference', 'test'):
        assert audit['records'][key]['quarantined']
        assert not audit['records'][key]['learning_eligible_by_split']
        assert not audit['records'][key]['calibration_eligible_by_split']
    assert audit['records']['independent']['held_out_evaluation_only']
    assert not audit['records']['independent']['calibration_eligible_by_split']


def test_existing_reference_and_learning_overlap_is_partitioned_into_quarantine(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    (root/'references.json').write_text(json.dumps([{'specimen_id': 'coco:instance', 'image_sha256': source['content_sha256'],
        'capture_group': 'different-group', 'source_split': 'train', 'grade': 'Class A', 'label_scope': 'annotator_verified_whole_fish_grade'}]))
    (root/'configs/research_export.json').write_text(json.dumps({'reference_record_files': ['references.json'], 'calibration_files': []}))
    stream, archive = archive_for(root, store, observation)
    with stream, archive:
        audit = json.loads(archive.read('provenance/split_audit.json'))
        assert audit['conflicts']
        reference = json.loads(archive.read('ground_truth/quarantine/reference_records.json'))[0]
        assert reference['physical_specimen_id'] is None
        assert not reference['split_guard']['calibration_eligible_by_split']
        assert one_json(archive, '/learning.json')['learning_eligible'] is False


@pytest.mark.parametrize('conflict', [False, True])
def test_external_verified_labels_are_separate_and_conflicts_withheld(tmp_path, conflict):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path, grade='Rejected', split='held_out_test')
    folder = root/'results/external_ground_truth'; folder.mkdir(parents=True)
    row = {'image_sha256': source['content_sha256'], 'parent_bbox': fish['bbox'], 'source_split': 'test',
        'grade': 'Class C', 'label_scope': 'annotator_verified_whole_fish_grade', 'verification_status': 'verified',
        'annotation_source': 'annotator sheet', 'annotation_reference': 'external-7'}
    (folder/'annotations.json').write_text(json.dumps({'schema_version': 'external_fish_ground_truth_v1',
        'records': [row, {**row, 'grade': 'Class A'}] if conflict else [row]}))
    stream, archive = archive_for(root, store, observation)
    with stream, archive:
        rows = list(csv.DictReader(io.StringIO(archive.read('ground_truth/held_out_test/annotations.csv').decode('utf-8-sig'))))
        assert rows[0]['verified_grade'] == ('' if conflict else 'Class C')
        summary, = csv.DictReader(io.StringIO(archive.read('summary/fish.csv').decode('utf-8-sig')))
        assert summary['grade_comparison'] == ('conflicting_verified_labels' if conflict else 'mismatch')
        assert rows[0]['head_condition'] == rows[0]['crack_severity'] == ''
        assert one_json(archive, '/recorded_ai_event.json')['quality'] == 'Rejected'
        assert one_json(archive, '/learning.json')['learning_eligible'] is False
        assert one_json(archive, '/learning.json')['review_teach_policy_eligible'] is False
        partition = 'quarantine' if conflict else 'held_out_test'
        reference = json.loads(archive.read(f'ground_truth/{partition}/reference_records.json'))[0]
        assert reference['annotation_eligibility']['verified_whole_fish_grade_eligible'] is (not conflict)
        assert reference['split_guard']['calibration_eligible_by_split'] is False


@pytest.mark.parametrize('runs', [[[1, -1, 5]], [[100, 1, 5]], [[1, 2, 5], [1, 4, 6]], [[1.5, 2, 5]]])
def test_bad_mask_runs_are_never_clamped_into_plausible_masks(runs):
    with pytest.raises(ValueError):
        decode_runs({'coordinate_space': 'original_frame', 'frame_height_px': 10, 'frame_width_px': 10, 'support_runs': runs}, (10, 10))


def test_raw_candidate_retention_does_not_exclude_conflict_pixels():
    frame = np.zeros((10, 12, 3), np.uint8); mask = np.ones((10, 12), np.uint8)
    experimental = SimpleNamespace(is_current=lambda: True, frame=frame, frame_id='f', candidates={1: {'mask': mask}})
    result = retain_candidate_mask(SimpleNamespace(_experimental=experimental), 1)
    assert np.array_equal(decode_runs(result, mask.shape), mask)
    assert result['ownership_approved'] is False and result['used_for_grading'] is False


def test_research_route_uses_saved_records_and_rejects_client_labels(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import app
    root, store, source, observation, *_ = setup_case(tmp_path)
    monkeypatch.setattr(app, 'REPO_ROOT', root)
    monkeypatch.setattr(app, 'inspection_database', SimpleNamespace(path=store.path))
    # Route media convention is a sibling learning_media directory.
    with nullcontext(TestClient(app.app)) as client:
        response = client.post('/api/export/research', json={'observation_ids': [observation['observation_id']]})
        assert response.status_code == 200
        assert response.headers['content-type'] == 'application/zip'
        assert response.headers['cache-control'] == 'private,no-store'
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert json.loads(archive.read('manifest.json'))['fish_count'] == 1
        response = client.post('/api/export/research', json={
            'observation_ids': [observation['observation_id']], 'detail': 'recorded'})
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert json.loads(archive.read('manifest.json'))['export_detail'] == 'recorded'
        response = client.post('/api/export/research', json={'source_id': source['source_id']})
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            manifest = json.loads(archive.read('manifest.json'))
            assert manifest['selection_scope'] == 'source_only'
            assert manifest['fish_count'] == 0 and manifest['original_image_count'] == 1
            row, = csv.DictReader(io.StringIO(archive.read('summary/sources.csv').decode('utf-8-sig')))
            assert row['source_id'] == source['source_id']
            assert row['selected_fish_count'] == '0'
            assert row['original_image_available'] == 'True'
        for payload in ({'events': []}, {'observation_ids': []}, {'observation_ids': ['x'], 'grade': 'Class A'},
                        {'track_ids': [1]}, {'observation_ids': [False]}, {'start_date': 12}, {'range': 'unknown'},
                        {'detail': 'unsupported'}, {'fish_ids': [1]}, {'video_job_id': 'x', 'fish_ids': [False]}, {'source_id': 'unknown'},
                        {'source_id': source['source_id'], 'observation_ids': [observation['observation_id']]}):
            assert client.post('/api/export/research', json=payload).status_code == 422
        assert client.post('/api/export/research', content=b'bad json').status_code == 400


def test_trusted_video_and_history_snapshots_export_without_client_measurements(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import app
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    monkeypatch.setattr(app, 'REPO_ROOT', root)
    monkeypatch.setattr(app, 'inspection_database', SimpleNamespace(path=store.path, session=lambda _: {'session_id': 'run-1', 'grading_config': {'recorded_threshold': .73}}))
    monkeypatch.setattr(app, 'video_jobs', {'job-1': {'status': 'complete', 'result': {
        'fish': [fish], 'performance': {'total_processing_ms': 340, 'timing_scope': 'whole sampled video'},
    }}})
    client = TestClient(app.app)
    response = client.post('/api/export/research', json={'video_job_id': 'job-1', 'fish_ids': [1]})
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert one_json(archive, '/recorded_ai_event.json') == fish
        assert json.loads(archive.read('provenance/sessions.json'))[0]['analysis_job_id'] == 'job-1'
        summary, = csv.DictReader(io.StringIO(archive.read('summary/fish.csv').decode('utf-8-sig')))
        assert summary['video_runtime_ms'] == '340'
        assert summary['video_timing_scope'] == 'whole sampled video'
    assert client.post('/api/export/research', json={'video_job_id': 'expired', 'fish_ids': [1]}).status_code == 404
    assert client.post('/api/export/research', json={'video_job_id': 'job-1', 'fish_ids': [2]}).status_code == 404
    history = {**fish, 'session_id': 'run-1', 'track_id': 42}
    monkeypatch.setattr(app, '_durable_events', lambda **_: [history])
    monkeypatch.setattr(app, '_processing_guard', nullcontext)
    monkeypatch.setattr(app, '_require_drained_event_persistence', lambda _: None)
    response = client.post('/api/export/research', json={'session_id': 'run-1', 'track_ids': [42]})
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert one_json(archive, '/recorded_ai_event.json') == history
        assert json.loads(archive.read('provenance/sessions.json'))[0]['grading_config']['recorded_threshold'] == .73


def test_finalized_track_identity_survives_box_and_timestamp_changes(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    first = {**fish, 'session_id': 'run-1', 'track_id': 42, 'timestamp': '2026-12-01T12:00:00Z'}
    next_snapshot = {**first, 'bbox': [25, 25, 237, 72], 'timestamp': '2026-12-01T12:00:04Z'}
    other_session = {**next_snapshot, 'session_id': 'run-2'}

    def identities(rows):
        stream = build_research_zip(rows, root=root, database=store.path, media_root=store.media_root)
        with stream, zipfile.ZipFile(stream) as archive:
            return json.loads(archive.read('provenance/identities.json'))

    stable, distinct = identities([first, next_snapshot, other_session])
    assert stable['fish_id'] == identities([next_snapshot])[0]['fish_id']
    assert stable['inspection_track_id'] == distinct['inspection_track_id'] == 42
    assert stable['fish_id'] != distinct['fish_id']
    assert stable['legacy_export_fish_id'] != stable['fish_id']


def test_old_recorded_width_is_preserved_and_discrepancy_explicit(tmp_path):
    root, store, source, observation, frame, mask, fish = setup_case(tmp_path)
    fish['analysis']['whole_fish_geometry_overlay']['width_px'] = 1000.
    fish['analysis']['whole_fish_feature_measurements']['features']['size']['measurement_method'] = 'whole_fish_native_centerline_normals_v1'
    stream = build_research_zip([fish], root=root, database=store.path, media_root=store.media_root)
    with stream, zipfile.ZipFile(stream) as archive:
        geometry = one_json(archive, '/derived_geometry.json')
        assert not geometry['matches_recorded_dimensions']
        assert geometry['recorded_dimensions']['width_px'] == 1000
        assert geometry['recomputed_measurements']['max_perpendicular_width_px'] < 60
        assert geometry['recorded_measurement_discrepancy_reason']
        assert one_json(archive, '/recorded_ai_event.json') == fish


@pytest.mark.parametrize("detail", ["summary", "recorded", "standard", "full"])
def test_exported_decision_trace_and_applied_profile_match_runtime(tmp_path, detail):
    from test_fusion_profiles import setup_policy, run
    root, store, _, _, _, _, fish = setup_case(tmp_path)
    cfg = setup_policy(outcomes={"color": "Class C", "texture": "Class C"})
    result = run(cfg)
    fish.update(quality=result.quality, quality_confidence=result.quality_confidence, analysis=result.analysis)
    stream = build_research_zip([fish], root=root, database=store.path, media_root=store.media_root, detail=detail)
    with stream, zipfile.ZipFile(stream) as archive:
        assert json.loads(archive.read("manifest.json"))["configured_weights"] == cfg.weights
        summary, = csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig")))
        assert summary["weight_profile"] == "60_40" and summary["model2_grade"] == "Class A"
        assert summary["feature_changed_grade"] == "True"
        assert summary["assisted_grade"] == summary["final_classification"] == "Class C"
        rows = list(csv.DictReader(io.StringIO(archive.read("summary/grading_components.csv").decode("utf-8-sig"))))
        assert len(rows) == 5
        for row in rows:
            component = result.analysis["supporting_feature_fusion"]["components"][row["feature"]]
            for field in ("configured_weight", "effective_weight", "applied_weight"):
                assert float(row[field]) == component[field]
            assert json.loads(row["actual_weighted_contribution"]) == component["actual_weighted_contribution"]
        assert sum(float(row["applied_weight"]) for row in rows) == pytest.approx(1.)


@pytest.mark.parametrize("detail", ["summary", "recorded", "standard", "full"])
def test_large_crack_limit_is_exported_as_a_rule_without_numeric_support(tmp_path, detail):
    from test_crack_hypothesis import sized_grade, line
    from src.api.export import inspection_row
    from src.inference.inspection_evidence import sync_inspection_evidence

    root, store, _, _, _, _, fish = setup_case(tmp_path)
    result = sized_grade(line())
    fish.update(quality=result.quality, quality_confidence=result.quality_confidence,
                analysis=sync_inspection_evidence(result.analysis))
    exported = inspection_row(fish)
    assert exported["grade"] == "Class B" and exported["verdict_source"] == "Experimental crack size rule"
    assert exported["feature_crack_used"] == "Yes"
    assert exported["feature_crack_reason"] == "experimental_single_crack_class_b_v1"
    stream = build_research_zip([fish], root=root, database=store.path, media_root=store.media_root, detail=detail)
    with stream, zipfile.ZipFile(stream) as archive:
        summary, = csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig")))
        assert summary["model2_grade"] == "Class A"
        assert summary["assisted_grade"] == summary["final_classification"] == "Class B"
        assert summary["feature_changed_grade"] == "True" and summary["final_reason"] == "GR_LARGE_CRACK_CLASS_B"
        assert not summary["assisted_support"] and not summary["final_support"]
        rows = list(csv.DictReader(io.StringIO(archive.read("summary/grading_components.csv").decode("utf-8-sig"))))
        crack, = [row for row in rows if row["feature"] == "crack"]
        h = json.loads(crack["crack_hypothesis"])
        assert h["span_width_fraction"] == h["class_b_width_fraction"] == .25
        assert crack["used_in_final_decision"] == "True"
        assert crack["decision_rule"] == "experimental_single_crack_class_b_v1"
        assert not any(float(row["applied_weight"]) for row in rows)
