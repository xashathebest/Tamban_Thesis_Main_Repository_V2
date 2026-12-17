from collections import deque
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess

import cv2
import numpy as np
import pytest

from src.api.feature_export import feature_export_values
from src.inference.grading_policy import GradingPolicy, UG_LOW_GRADE_SUPPORT
from src.inference.owned_color_profile import measure_owned_color
from src.inference.part_types import PartDetection
from src.inference.preprocessing import CropBounds
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD, measure_scoped_body
from src.inference.supporting_feature_fusion import SupportingFusionConfig, apply_supporting_fusion, require_paired_validation
from src.inference.whole_fish_measurements import WHOLE_METHODS
from src.inference.whole_fish_normalization import CALIBRATION_METHODS
from test_supporting_feature_fusion import SOURCE, calibration, scene


def test_provisional_color_rejection_requires_current_visible_fish_and_two_model_votes():
    from src.inference.anatomical_resolution import assess_physical_rejection
    from src.inference.experimental_support_policy import signal

    config = SupportingFusionConfig(provisional_thresholds={'dark_fraction': (.2, .65)})
    analysis = {
        'reason_codes': ['RJ_GRADE_EVIDENCE'],
        'observed_regions': ['Head', 'Body'],
        'part_results': {region: {'grade_evidence': {'Rejected': .95}} for region in ('Head', 'Body')},
        'supporting_feature_fusion': {'feature_observation_frame_id': 'frame-a', 'components': {
            'color': {'measurement_scope': 'whole_fish_exclusive_native_mask', 'eligible': True, 'visibility_complete': True,
                      'measurement_reliable': True, 'provisional_attributes': {
                          'yellow_coverage_support': 0.,
                          'dark_coverage_support': signal(.60, *config.provisional_thresholds['dark_fraction'])}}
        }},
    }
    source = {'frame_id': 'frame-a'}
    assert not assess_physical_rejection(analysis, GradingPolicy(), source=source)['automatic_rejection']
    color = analysis['supporting_feature_fusion']['components']['color']
    color['provisional_attributes']['dark_coverage_support'] = signal(.66, *config.provisional_thresholds['dark_fraction'])
    assert assess_physical_rejection(analysis, GradingPolicy(), source=source)['automatic_rejection']
    del color['visibility_complete']
    assert not assess_physical_rejection(analysis, GradingPolicy(), source=source)['automatic_rejection']
    color['visibility_complete'] = True
    assert not assess_physical_rejection(analysis, GradingPolicy(), source={'frame_id': 'frame-b'})['automatic_rejection']
    analysis['frame_quality'] = {'frame_clipped': True}
    assert not assess_physical_rejection(analysis, GradingPolicy(), source=source)['automatic_rejection']
    del analysis['frame_quality']
    analysis['part_results']['Head']['grade_evidence']['Rejected'] = .15
    assert not assess_physical_rejection(analysis, GradingPolicy(), source=source)['automatic_rejection']


def current_source(frame='frame-1'):
    return {**SOURCE, 'frame_id': frame}


def fixture(*, yellow=.29, baseline='Class A', scores=(.51, .50, .12, .0), frame='frame-1'):
    observation, damage, meta = scene()
    analysis = observation.analysis
    analysis['feature_fusion']['primary_anatomical']['scores'] = dict(zip(('Class A', 'Class B', 'Class C', 'Rejected'), scores))
    analysis['observed_regions'] = ['Head', 'Body']
    analysis['reason_codes'] = ['GR_CONFIDENT'] if baseline else [UG_LOW_GRADE_SUPPORT]
    source = current_source(frame)
    features = {name: {'measurement_reliable': name == 'crack', 'raw_measurements': {},
                       'measurement_method': method, 'measurement_reason': 'fixture'}
                for name, method in WHOLE_METHODS.items()}
    normalized = {name: {'measurement_reliable': True, 'raw_measurements': raw,
                         'measurement_method': CALIBRATION_METHODS[name], 'measurement_reason': 'fixture'} for name, raw in {
        'color': {'yellow_ratio_proxy': yellow, 'brown_ratio_proxy': .15, 'mean_value': .63, 'specular_ratio_proxy': .01},
        'texture': {'normalized_glcm_homogeneity': .62, 'normalized_edge_density_proxy': .18},
    }.items()}
    analysis['whole_fish_feature_measurements'] = {'mask_metadata': {**meta, **source, 'clipped': True},
        'features': features, 'calibration_features': normalized, 'sample_pixel_count': 12000}
    return replace(observation, quality=baseline, quality_confidence=max(scores) if baseline else None), damage, meta, source


def run(settings, names=('color',), *, window=None, mode='experimental'):
    observation, damage, metadata, source = settings
    cfg = SupportingFusionConfig(enabled=True, mode=mode, comparison_features=tuple(names))
    return apply_supporting_fusion(observation, damage, metadata, cfg, GradingPolicy(),
                                   source_context=source, feature_window=window)


def test_provisional_color_changes_grade_and_uses_actual_weight_once():
    original = fixture()
    high = run(original)
    low = run(fixture(yellow=.02))
    report = high.analysis['supporting_feature_fusion']
    color = report['components']['color']
    assert high.quality == 'Class B' and low.quality == 'Class A'
    assert report['experimental'] and color['calibration_validated'] is False
    assert color['measurement_reliability'] == .73
    assert color['applied_weight'] == pytest.approx(.05*.73/(.70+.05*.73))
    assert color['actual_weighted_contribution']['Class B'] > 0
    assert report['combined_scores']['Class B'] > low.analysis['supporting_feature_fusion']['combined_scores']['Class B']
    assert sum(c['actual_weighted_contribution']['Class B'] for c in report['components'].values()) == pytest.approx(high.quality_confidence)
    assert high.analysis['feature_fusion']['contributions_applied'] == ['weighted_color']
    assert run((high, *original[1:])) is high
    exported = feature_export_values(high.analysis)
    assert exported['feature_color_used'] == 'Yes'
    assert exported['feature_color_applied_weight'] == pytest.approx(color['applied_weight']*100)


def test_valid_anatomy_recovers_low_support_but_missing_anatomy_does_not():
    inputs = fixture(baseline=None, scores=(.40, .49, .08, .0))
    assert run(inputs).quality == 'Class B'
    inputs[0].analysis['observed_regions'] = ['Body', 'Tail']
    missing = run(inputs)
    assert missing.quality is None
    row = missing.analysis['supporting_feature_fusion']['components']['color']
    assert row['eligible'] and not row['used_in_final_decision'] and row['applied_weight'] == 0.


@pytest.mark.parametrize('mode', ['baseline', 'validated', 'experimental'])
def test_missing_or_excluded_features_redistribute_to_actual_model2_weight(mode):
    inputs = fixture()
    inputs[0].analysis['whole_fish_feature_measurements']['mask_metadata']['feature_mask_blockers'] = ['ambiguous_overlap']
    result = run(inputs, mode=mode)
    report = result.analysis['supporting_feature_fusion']
    model = report['components']['model2']
    assert result.quality == 'Class A' and result.quality_confidence == .51
    assert model['applied_weight'] == model['effective_weight'] == 1.
    assert model['used_in_final_decision'] and report['applied_weight_total'] == 1.
    assert not report['components']['color']['eligible']


def test_verified_rejection_survives_feature_fusion():
    inputs = fixture(baseline='Rejected', scores=(.14, .48, .10, .61))
    inputs[0].analysis['head_integrity'] = {'grade_effect': 'reject'}
    result = run(inputs)
    assert result.quality == 'Rejected'
    assert result.analysis['supporting_feature_fusion']['applied_weight_total'] == 0.


def test_native_high_specificity_crack_support_excludes_correlated_texture():
    inputs = fixture()
    whole = inputs[0].analysis['whole_fish_feature_measurements']
    whole['surface_evidence'] = {'locations': [{
        'estimated_length_px': 63, 'skeleton_length_px': 64, 'area_px': 170, 'elongation': 10,
        'original_rgb_support_fraction': .9, 'original_rgb_contrast_255': 29,
    }]}
    report = run(inputs, ('texture', 'crack')).analysis['supporting_feature_fusion']['components']
    assert report['crack']['applied_weight'] > 0
    assert report['crack']['actual_weighted_contribution']['Class B'] > 0
    assert report['texture']['reason'] == 'surface_signal_already_attributed_to_crack'
    assert report['texture']['applied_weight'] == 0.
    texture_only = run(inputs, ('texture',)).analysis['supporting_feature_fusion']['components']['texture']
    assert texture_only['applied_weight'] > 0.


def test_owned_color_uses_chromaticity_and_excludes_highlights_and_neighbors():
    frame = np.full((48, 80, 3), (65, 168, 190), np.uint8)
    frame[:, :20] = (255, 0, 0)
    frame[16:24, 36:44] = (255, 255, 255)
    mask = np.zeros(frame.shape[:2], bool)
    mask[4:44, 24:56] = True
    meta = {'feature_pixels_reliable': True}
    result = measure_owned_color(frame, mask, meta)
    assert result['yellow_nonspecular_fraction'] == pytest.approx(1.)
    assert result['specular_ratio_proxy'] == pytest.approx(64/1280)
    assert sum(result['hue_histogram_30deg']) == pytest.approx(1.)
    assert result['regional_yellow_stddev'] == pytest.approx(0.)
    assert measure_owned_color(frame, mask, {**meta, 'feature_mask_blockers': ['severe_overlap']}) == {}


def test_body_size_is_independent_of_tail_and_clipped_body_is_only_visible_torso():
    pixels = np.zeros((90, 210), np.uint8)
    cv2.ellipse(pixels, (105, 45), (74, 19), 0, 0, 360, 1, cv2.FILLED)
    contour = max(cv2.findContours(pixels, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
    part = PartDetection(0, 'Body_B', 'Body', 'Class B', .9, (31, 26, 179, 64),
                         tuple(tuple(int(i) for i in p[0]) for p in contour))
    meta = {'body_window_complete': True, 'body_window_clipped': False, 'feature_pixels_reliable': True, 'clipped': True}
    bounds = CropBounds(0, 0, 210, 90)
    complete = measure_scoped_body(pixels.astype(bool), meta, part, bounds)
    assert complete['measurement_method'] == ANATOMICAL_BODY_METHOD
    assert complete['raw_measurements']['body_width_p85_px'] <= complete['raw_measurements']['body_region_max_width_px'] + 1.
    assert complete['raw_measurements']['body_region_length_px'] > 140
    partial = measure_scoped_body(pixels.astype(bool), {**meta, 'body_window_clipped': True}, part, bounds)
    assert partial['measurement_method'] == VISIBLE_TORSO_METHOD
    assert 'body_region_length_px' not in partial['raw_measurements']
    assert measure_scoped_body(pixels.astype(bool), {**meta, 'feature_mask_blockers': ['overlap']}, part, bounds) == {}
    inputs = fixture()
    inputs[0].analysis.update(scoped_body_geometry=partial, body_feature_measurements={'mask_metadata': {
        **current_source(), 'parent_track_id': inputs[0].track_id, 'source': 'mobilesam_exclusive_body_roi_pixels',
        'feature_pixels_reliable': True, 'body_window_clipped': True, 'native_pixels_modified': False}})
    result = run(inputs, ('size',)).analysis['supporting_feature_fusion']['components']['size']
    assert result['measurement_scope'] == 'exclusive_visible_torso'
    assert result['measurement_reliable'] and not result['eligible']


def test_short_live_history_uses_best_complete_owned_observation_and_clears_on_ambiguity():
    window = deque(maxlen=4)
    first = fixture(frame='frame-1')
    assert run(first, window=window).quality == 'Class B'
    second = fixture(frame='frame-2')
    second[0].analysis['whole_fish_feature_measurements']['mask_metadata']['stale_source_frame'] = True
    result = run(second, window=window)
    assert result.quality == 'Class B'
    assert result.analysis['supporting_feature_fusion']['feature_observation_frame_id'] == 'frame-1'
    blocked = fixture(frame='frame-3', baseline=None)
    blocked[0].analysis['reason_codes'] = ['UG_ASSOCIATION_AMBIGUOUS']
    assert run(blocked, window=window).quality is None and not window


def test_old_feature_only_calibration_needs_paired_model2_validation_to_activate():
    artifact = calibration('color')
    approval = require_paired_validation('color', artifact)
    assert approval['enabled'] is False
    assert approval['calibration_validated'] is False
    assert approval['validation_failure_reasons'] == ['paired_model2_validation_unavailable_or_failed']
    assert artifact['enabled'] is True


def test_dashboard_uses_backend_applied_weights_in_experimental_and_baseline_modes():
    if shutil.which('node') is None:
        pytest.skip('Node.js unavailable')
    monitor = Path(__file__).resolve().parents[1]/'frontend/feature-monitor.js'
    rows = [run(fixture()), run(fixture(), mode='baseline')]
    events = [{'analysis': row.analysis, 'quality': row.quality, 'quality_confidence': row.quality_confidence} for row in rows]
    script = 'const m=require(process.argv[1]); const cases=JSON.parse(require("fs").readFileSync(0,"utf8")); console.log(JSON.stringify(cases.map(m.stateForFish)));'
    front = json.loads(subprocess.check_output(['node', '-e', script, str(monitor)], input=json.dumps(events), text=True))
    color = next(c for c in front[0]['features'] if c['name'] == 'color')
    assert front[0]['experimental'] and color['provisional'] and color['applied']
    assert color['warnings'] == []
    assert color['appliedWeight'] == rows[0].analysis['supporting_feature_fusion']['components']['color']['applied_weight']
    model2 = front[1]['features'][0]
    assert model2['appliedWeight'] == model2['effectiveWeight'] == 1 and model2['warnings'] == []


def test_technical_csv_records_color_rejection_rule_and_its_actual_inputs():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js unavailable')
    analysis = {'supporting_feature_fusion': {'contribution_applied': False, 'components': {'color': {
        'eligible': True, 'used_in_final_decision': True, 'applied_weight': 0.,
        'scoring_basis': 'experimental_unvalidated',
        'decision_rule': 'corroborated_provisional_color_rejection',
        'raw_measurements': {'brown_ratio_proxy': .4, 'owned_color_profile': {
            'yellow_nonspecular_fraction': .1, 'brown_nonspecular_fraction': .64, 'dark_nonspecular_fraction': .12}},
    }}}}
    monitor = Path(__file__).resolve().parents[1] / 'frontend/feature-monitor.js'
    script = '''const monitor=require(process.argv[1]);
      const analysis=JSON.parse(require("fs").readFileSync(0,"utf8"));
      console.log(JSON.stringify(monitor.exportRows({analysis}).find(row=>row.name==="color").values));'''
    frontend = json.loads(subprocess.check_output(
        [node, '-e', script, str(monitor)], input=json.dumps(analysis), text=True))
    backend = feature_export_values(analysis)
    for key in ('used', 'reason', 'applied_weight', 'yellow_ratio_proxy', 'brown_ratio_proxy', 'dark_patch_ratio_proxy'):
        assert frontend[key] == backend[f'feature_color_{key}']
    assert frontend['used'] == 'Yes' and frontend['applied_weight'] == 0
