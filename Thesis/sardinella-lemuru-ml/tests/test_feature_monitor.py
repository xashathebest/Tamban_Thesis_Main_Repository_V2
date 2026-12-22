"""Read-only runtime monitoring; software fixtures do not establish accuracy."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
GRADES = ['Class A', 'Class B', 'Class C', 'Rejected']


def monitor_event():
    vector = {g: float(g == 'Class B') for g in GRADES}
    weights = {'model2': .875, 'size': 0., 'crack': 0., 'color': .0625, 'texture': .0625}
    nominal = {'model2': .7, 'size': .15, 'crack': .05, 'color': .05, 'texture': .05}
    raw = {'size': {'body_width_to_length_ratio': .2}, 'crack': {'candidate_count': 0},
           'color': {'brown_ratio_proxy': .2}, 'texture': {'glcm_contrast': 2.}}
    components = {}
    features = {}
    for name in weights:
        reliable = name in {'model2', 'color', 'texture'}
        scores = {g: vector[g]*(.8 if name == 'model2' else 1.) for g in GRADES} if reliable else {}
        contribution = {g: weights[name]*scores.get(g, 0.) for g in GRADES}
        components[name] = {'eligible': reliable, 'measurement_reliable': reliable,
            'measurement_method': 'owned_body_fixture' if name != 'model2' else None,
            'raw_measurements': raw.get(name, {}), 'configured_weight': nominal[name], 'effective_weight': weights[name],
            'class_evidence': scores, 'weighted_contribution': contribution, 'actual_weighted_contribution': deepcopy(contribution),
            'used_in_final_decision': reliable, 'calibration_validated': reliable,
            'reason': 'reviewed_empirical_class_evidence' if reliable else 'class_calibration_failed_acquisition_holdout_validation'}
        if name != 'model2':
            features[name] = {'measurement_reliable': reliable, 'raw_measurements': raw[name]}
    return {'id': 1, 'quality': 'Class B', 'quality_confidence': .825, 'analysis': {
        'observed_regions': ['Head', 'Body'], 'verdict_status': 'AUTO_GRADED', 'final_grade': 'Class B',
        'inspection_source': {'frame_id': 'monitor-fixture'},
        'supporting_image_measurements': {'texture': {'status': 'unavailable'}},
        'body_feature_measurements': {'features': features, 'mask_metadata': {'feature_pixels_reliable': True,
            'frame_id': 'monitor-fixture', 'parent_track_id': 1,
            'body_window_complete': True, 'body_window_clipped': False, 'native_pixels_modified': False}},
        'segmentation': {'backend': 'mobilesam_experimental', 'status': 'candidate', 'ownership_status': 'checks_passed_unvalidated'},
        'fish_geometry': {'candidate_visualization': {'status': 'estimated', 'silhouette_boundary': [[0, 0], [100, 0], [100, 20], [0, 20]],
            'length_path': [[0, 10], [100, 10]], 'width_axis': [[50, 0], [50, 20]]}},
        'supporting_feature_fusion': {'configuration': {'enabled': True, 'weights': nominal}, 'components': components,
            'contribution_applied': True, 'original_grade': 'Class B', 'original_support': .8, 'final_grade': 'Class B', 'final_support': .825,
            'combined_scores': {g: .825*vector[g] for g in GRADES}, 'reason': 'weighted_evidence_accepted'}}}


def node(events):
    executable = shutil.which('node')
    if not executable: pytest.skip('Node required for feature monitor checks')
    script = "const fs=require('fs'),m=require('./frontend/feature-monitor.js'),d=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify({fish:d.map(m.stateForFish),overview:m.overview(d),unchanged:d}));"
    result = subprocess.run([executable, '-e', script], cwd=ROOT, input=json.dumps(events), text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def feature(result, name):
    return next(f for f in result['fish'][0]['features'] if f['name'] == name)


def test_validated_and_applied_are_distinct_and_matching_protocol_is_authoritative():
    event = monitor_event()
    before = deepcopy(event)
    result = node([event])
    assert result['unchanged'] == [before]
    assert not result['fish'][0]['warnings']
    assert feature(result, 'color')['applied']
    assert feature(result, 'texture')['status'] == 'Active'
    assert 'separate Body-window texture protocol' in feature(result, 'texture')['runtimeNote']
    assert feature(result, 'size')['status'] == 'Unreliable'
    assert feature(result, 'crack')['calculated']  # zero candidates is measured, not missing
    assert not feature(result, 'crack')['validated']
    assert not feature(result, 'crack')['applied']
    assert feature(result, 'sam')['validated'] and feature(result, 'sam')['scope'] == 'Exclusive Body window only'
    assert result['overview']['mixtureApplied'] == 1


def test_configuration_alone_never_promotes_missing_stages():
    result = node([{}, {'analysis': {'supporting_feature_fusion': {'configuration': {'enabled': True}}}}])
    assert all(not f['applied'] and f['calculated'] is None and f['validated'] is None
               for r in result['fish'] for f in r['features'] if f['name'] != 'sam')
    assert all(f['applied'] == 0 for f in result['overview']['features'])
    assert result['fish'][0]['modelOnly']['grade'] == 'Not recorded'


def test_disabled_status_requires_explicit_runtime_policy():
    event = {'analysis': {'supporting_feature_fusion': {'configuration': {'enabled': False}}}}
    result = node([event])
    assert feature(result, 'texture')['status'] == 'Disabled'
    assert feature(result, 'texture')['calculated'] is None


def test_legacy_measurements_are_visible_without_inventing_scoring_eligibility():
    event = {'analysis': {'color': {'Body': {'status': 'measured', 'mean_value': .5}},
        'surface_damage': {'status': 'not_detected', 'locations': []},
        'fish_geometry': {'candidate_measurements': {'fish_length_px': 200., 'max_body_width_px': 40.}},
        'supporting_image_measurements': {'texture': {'status': 'measured', 'values': {'glcm_contrast': 2.}}}}}
    result = node([event])
    for name in ('color', 'crack', 'size', 'texture'):
        f = feature(result, name)
        assert f['calculated'] is True
        assert f['validated'] is None and f['applied'] is None
        assert f['status'] != 'Active'


def test_backend_error_message_takes_precedence_over_old_eligibility_text():
    event = monitor_event()
    event['analysis']['body_feature_measurements']['features']['texture'].update(error='Texture extraction failed')
    result = node([event])
    assert feature(result, 'texture')['status'] == 'Error'
    assert feature(result, 'texture')['reason'] == 'Texture extraction failed'
    assert next(f for f in result['overview']['features'] if f['name'] == 'texture')['applied'] == 0


def test_independent_head_mask_validation_does_not_approve_body_quality_pixels():
    event = {'id': 6, 'quality': 'Rejected', 'analysis': {
        'segmentation': {'backend': 'mobilesam_experimental', 'status': 'candidate', 'ownership_status': 'ambiguous'},
        'fish_mask': {'measurement_validated': False, 'ownership_validated': False, 'parent_track_id': 6},
        'head_integrity': {'used_for_grading': True, 'grade_effect': 'reject', 'mask_eligibility': {
            'eligible': True, 'geometry_checks_passed': True, 'blocking_reasons': [], 'ownership_conflicts': []}}}}
    result = node([event])
    sam = feature(result, 'sam')
    assert sam['calculated'] and sam['validated'] and sam['applied']
    assert sam['scope'] == 'Head-integrity geometry only'
    assert not sam['raw']['body_window_checks_passed'] and not sam['raw']['whole_mask_validated']
    assert not result['fish'][0]['warnings']
    assert not feature(result, 'color')['applied']


@pytest.mark.parametrize('change', [{'frame_id': 'old'}, {'frame_id': None}, {'parent_track_id': 9},
    {'body_window_clipped': True}, {'native_pixels_modified': True}, {'feature_mask_blockers': ['foreign_pixels']}])
def test_body_scope_cannot_pass_with_wrong_source_parent_or_pixel_checks(change):
    event = monitor_event()
    event['analysis']['body_feature_measurements']['mask_metadata'].update(change)
    sam = feature(node([event]), 'sam')
    assert not sam['raw']['body_window_checks_passed']
    assert sam['status'] == 'Error'  # Contradictory reported use stays visible.


def test_anatomical_withholding_does_not_apply_otherwise_eligible_features():
    event = monitor_event()
    report = event['analysis']['supporting_feature_fusion']
    report.update(contribution_applied=False, reason='essential_anatomy_or_original_evidence_gates_not_satisfied')
    for c in report['components'].values():
        c['used_in_final_decision'] = False
        c['actual_weighted_contribution'] = {g: 0. for g in GRADES}
    event['analysis']['observed_regions'] = ['Body']
    result = node([event])
    color = feature(result, 'color')
    assert color['calculated'] and color['validated'] and not color['applied']
    assert color['effectiveWeight'] > 0 and color['appliedWeight'] == 0
    assert not result['fish'][0]['warnings']
    assert not feature(result, 'sam')['applied']


@pytest.mark.parametrize('fault', ['producer', 'unreliable', 'calibration', 'contribution', 'actual', 'use_flag', 'missing_weight', 'mask'])
def test_inconsistencies_are_flagged_and_never_count_as_success(fault):
    event = monitor_event()
    a = event['analysis']; c = a['supporting_feature_fusion']['components']['texture']
    if fault == 'producer': a['body_feature_measurements']['features']['texture']['measurement_reliable'] = False
    if fault == 'unreliable': c['measurement_reliable'] = False
    if fault == 'calibration': c['calibration_validated'] = False
    if fault == 'contribution': c['weighted_contribution']['Class B'] += .1
    if fault == 'actual': c['actual_weighted_contribution']['Class B'] += .1
    if fault == 'use_flag': c['used_in_final_decision'] = False
    if fault == 'missing_weight': del c['effective_weight']
    if fault == 'mask': a['body_feature_measurements']['mask_metadata']['feature_mask_blockers'] = ['foreign_pixels']
    result = node([event])
    name = 'sam' if fault == 'mask' else 'texture'
    assert feature(result, name)['status'] == 'Error'
    assert result['fish'][0]['warnings']
    assert next(f for f in result['overview']['features'] if f['name'] == name)['applied'] == 0


def test_weighted_grade_change_is_reported_without_recalculating_the_grade():
    event = monitor_event()
    event['analysis']['supporting_feature_fusion']['original_grade'] = 'Class A'
    result = node([event])
    assert result['fish'][0]['changed']
    assert result['fish'][0]['combined']['grade'] == 'Class B'
    assert result['overview']['changed'] == 1


def test_model_only_renormalization_is_not_mislabeled_as_zero_model_use():
    event = monitor_event(); report = event['analysis']['supporting_feature_fusion']
    report.update(contribution_applied=False, reason='model_only_all_supporting_features_excluded')
    for name, c in report['components'].items():
        c.update(eligible=name == 'model2', used_in_final_decision=False, effective_weight=1. if name == 'model2' else 0.)
        c['actual_weighted_contribution'] = {g: 0. for g in GRADES}
    result = node([event])
    assert feature(result, 'model2')['applied'] and feature(result, 'model2')['appliedWeight'] == 1
    assert not feature(result, 'texture')['applied']


def test_live_video_and_image_use_the_shared_result_renderer():
    source = (ROOT/'frontend/app.js').read_text(encoding='utf-8')
    assert 'TambanFeatureMonitor?.renderOverview' in source
    assert 'TambanFeatureMonitor.renderFish' in source
    assert 'renderResultsDashboard(fish, {source: "upload"' in source
    assert 'renderResultsDashboard((data.recent_history || []).map(row => ({...row, session_id: incoming})), {' in source
    assert 'active: (data.active_tracks || []).filter(track => track.finalized_state !== "counted")' in source
