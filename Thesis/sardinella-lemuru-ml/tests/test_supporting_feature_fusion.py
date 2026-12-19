"""Exact evidence arithmetic and source/label gates, not fish accuracy claims."""
from copy import deepcopy
from dataclasses import replace
from itertools import combinations
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from src.inference.supporting_feature_fusion import (
    WEIGHTS, METHODS, SupportingFusionConfig, apply_supporting_fusion, load_supporting_fusion_config,
)
from src.inference.grading_policy import GradingPolicy
from test_development_feature_support import inputs
from test_sam_preview_ui import INCLUDE

SOURCE = {'source_id': 'fixture-camera', 'frame_pixels_sha256': 'a'*64}
METRICS = {'size': ('anatomical_width_to_length_ratio', .4), 'crack': ('candidate_length_to_fish_length', .1),
           'color': ('brown_ratio_proxy', .25), 'texture': ('glcm_contrast', 2.)}


def calibration(name, grade='Class C'):
    metric, value = METRICS[name]
    def row(index):
        return {'specimen_id': 'synthetic-'+str(index), 'image_sha256': str(index)*64, 'capture_group': 'group-'+str(index),
            'grade': grade, 'annotation_verified': True, 'measurement_validated': True, 'ownership_validated': True,
            'reviewer': 'software-fixture-only', 'annotation_reference': 'synthetic-not-real-labels', 'metrics': {metric: value}}
    return {'enabled': True, 'calibration_validated': True, 'calibration_id': 'synthetic-'+name, 'source_id': SOURCE['source_id'],
        'measurement_method': METHODS[name], 'review_provenance': {'reviewer': 'synthetic-only', 'review_reference': 'synthetic', 'validation_report': 'software-fixture'},
        'bins': [{'ranges': {metric: [0., 10.]}}], 'reference_records': [row(1), row(2)], 'validation_records': [row(3)]}


def scene(a=.55):
    observation, damage, metadata = inputs(a)
    observation.analysis['fish_geometry']['candidate_measurements']['anatomical_height_to_width_ratio'] = 2.5
    observation.analysis['supporting_image_measurements']['texture'] = {'status': 'measured', 'mask_metadata': deepcopy(metadata),
        'values': {'glcm_valid_pair_count': 100, 'lbp_valid_pixel_count': 50, 'glcm_contrast': 2.}}
    damage['locations'][0]['area_px'] = 10
    return observation, damage, metadata


def config(names=METHODS):
    return SupportingFusionConfig(enabled=True, calibrations={n: calibration(n) for n in names})


def test_real_body_calibration_passes_only_color_and_texture_and_cannot_flip_failed_flags():
    from src.inference.supporting_feature_fusion import validate_reference
    root = Path(__file__).resolve().parents[1]
    artifact = json.loads((root/'configs/body_feature_calibration_reference.json').read_text(encoding='utf-8'))
    cfg = SupportingFusionConfig(enabled=True, calibrations=artifact['features'])
    assert {k for k, v in cfg.calibrations.items() if v['enabled']} == {'color', 'texture'}
    for name in ('size', 'crack'):
        bad = {**deepcopy(artifact['features'][name]), 'enabled': True, 'calibration_validated': True}
        with pytest.raises(ValueError, match='holdout validation did not pass'):
            validate_reference(name, bad)
    bad = deepcopy(artifact['features']['color'])
    bad['measurement_implementation_sha256'] = '0'*64
    with pytest.raises(ValueError, match='fingerprint mismatch'):
        validate_reference('color', bad)


def test_multiple_annotated_fish_in_one_reference_image_are_allowed_but_cross_split_images_are_not():
    from src.inference.supporting_feature_fusion import validate_reference
    data = calibration('color')
    data['reference_records'][1]['image_sha256'] = data['reference_records'][0]['image_sha256']
    data['reference_records'][1]['capture_group'] = data['reference_records'][0]['capture_group']
    validate_reference('color', data)
    data['validation_records'][0]['image_sha256'] = data['reference_records'][0]['image_sha256']
    with pytest.raises(ValueError, match='leakage'):
        validate_reference('color', data)


def apply(observation, damage, metadata, cfg=None, policy=None, source=None):
    return apply_supporting_fusion(observation, damage, metadata, cfg or config(), policy or GradingPolicy(), source_context=source or SOURCE)


def test_all_five_sources_use_exact_requested_weights_and_actual_final_verdict():
    original, damage, metadata = scene()
    before = deepcopy((original, damage, metadata))
    final = apply(original, damage, metadata)
    report = final.analysis['supporting_feature_fusion']
    assert final.quality == final.analysis['final_grade'] == final.analysis['feature_fusion']['final_grade'] == 'Class C'
    assert final.quality_confidence == pytest.approx(.615)
    assert final.analysis['weighted_scores']['Class A'] == pytest.approx(.385)
    assert final.analysis['effective_weights'] == original.analysis['effective_weights'] == {'Head': .3, 'Body': .5, 'Tail': .2}
    assert final.analysis['part_results'] == original.analysis['part_results']
    assert final.analysis['fish_geometry']['used_for_grading']
    assert final.analysis['color']['Body']['used_for_grading']
    assert final.analysis['supporting_image_measurements']['texture']['used_for_grading']
    assert final.analysis['surface_damage']['used_for_grading']
    assert not any(text.startswith('HSV metrics are descriptive only') for text in final.analysis['explanation'])
    assert report['configured_weight_total'] == pytest.approx(1.) and report['effective_weight_total'] == pytest.approx(1.)
    for name, weight in WEIGHTS.items():
        assert report['components'][name]['effective_weight'] == weight
    for grade in final.analysis['weighted_scores']:
        assert sum(c['weighted_contribution'][grade] for c in report['components'].values()) == pytest.approx(final.analysis['weighted_scores'][grade])
    assert (original, damage, metadata) == before
    assert apply(final, damage, metadata) is final


@pytest.mark.parametrize('protected', [False, True])
def test_exports_distinguish_eligible_mixture_from_applied_evidence(protected):
    import csv
    from io import BytesIO, StringIO
    from openpyxl import load_workbook
    from src.api.export import make_csv, make_xlsx
    original, damage, metadata = scene()
    if protected:
        original.analysis['head_integrity'] = {'grade_effect': 'withhold'}
    final = apply(original, damage, metadata)
    event = {'id': 7, 'quality': final.quality, 'quality_confidence': final.quality_confidence, 'analysis': final.analysis}
    fields = ('overall_effective_weights', 'overall_mixture_applied', 'overall_applied_weights', 'overall_actual_contributions')
    row = next(csv.DictReader(StringIO(make_csv([event], fields).decode('utf-8-sig'))))
    assert json.loads(row['Overall Effective Weights (JSON)']) == WEIGHTS
    assert row['Overall Weighted Mixture Applied'] == ('No' if protected else 'Yes')
    applied_weights = json.loads(row['Overall Applied Decision Weights (JSON)'])
    actual = json.loads(row['Overall Actual Weighted Contributions (JSON)'])
    assert applied_weights == ({name: 0 for name in WEIGHTS} if protected else WEIGHTS)
    assert sum(sum(vector.values()) for vector in actual.values()) == pytest.approx(0 if protected else 1.)
    workbook = load_workbook(BytesIO(make_xlsx([event], fields, {})), data_only=True)
    sheet = workbook['Supporting Feature Evidence']
    rows = [dict(zip(next(sheet.values), values)) for values in list(sheet.values)[1:]]
    assert len(rows) == 5
    assert all(r['Fish ID'] == 7 and r['Mixture applied'] is not protected for r in rows)
    color = next(r for r in rows if r['Feature'] == 'color')
    assert color['Eligible mixture weight'] == pytest.approx(.05)
    assert color['Applied decision weight'] == pytest.approx(0 if protected else .05)
    summary = {r[0]: r for r in workbook['Feature Summary'].values}
    assert summary['HSV color used in weighted decision'][1] == (0 if protected else 1)
    if not protected:
        assert 'not used for grading' not in summary['HSV colour metrics'][3]


@pytest.mark.parametrize('name', METHODS)
def test_each_component_can_have_a_measurable_pivotal_class_influence(name):
    original, damage, metadata = scene(.51)
    final = apply(original, damage, metadata, cfg=config([name]))
    assert original.quality == 'Class A' and final.quality == 'Class C'
    influence = final.analysis['supporting_feature_fusion']['components'][name]['actual_influence']
    assert influence['used'] and influence['changed_classification'] and influence['grade_without_feature'] == 'Class A'
    assert influence['final_class_support_delta'] > 0


def test_uncalibrated_pixel_length_cannot_be_used_as_absolute_size_grade():
    item = calibration('size')
    item['bins'] = [{'ranges': {'fish_length_px': [0., 1000.]}}]
    with pytest.raises(ValueError): SupportingFusionConfig(enabled=True, calibrations={'size': item})


def test_conflicting_calibrated_features_can_withhold_an_uncertain_final_grade():
    original, damage, metadata = scene()
    cfg = SupportingFusionConfig(enabled=True, calibrations={n: calibration(n, 'Class B') for n in METHODS})
    final = apply(original, damage, metadata, cfg=cfg)
    assert original.quality == 'Class A' and final.quality is None and final.quality_confidence is None
    assert final.analysis['final_grade'] == 'Ungraded'
    assert final.analysis['supporting_feature_fusion']['reason'] == 'combined_support_or_margin_uncertain'
    assert final.analysis['feature_fusion']['primary_anatomical']['grade'] == 'Class A'


@pytest.mark.parametrize('active', [combo for n in range(5) for combo in combinations(METHODS, n)])
def test_every_availability_subset_renormalizes_valid_sources_only(active):
    original, damage, metadata = scene()
    final = apply(original, damage, metadata, cfg=config(active))
    report = final.analysis['supporting_feature_fusion']
    denominator = .7 + sum(WEIGHTS[n] for n in active)
    assert report['components']['model2']['effective_weight'] == pytest.approx(.7/denominator)
    for name in METHODS:
        assert report['components'][name]['effective_weight'] == pytest.approx(WEIGHTS[name]/denominator if name in active else 0.)
    assert sum(c['effective_weight'] for c in report['components'].values()) == pytest.approx(1.)
    if not active:
        assert final.quality == original.quality and final.quality_confidence == original.quality_confidence
        assert final.analysis['weighted_scores'] == original.analysis['weighted_scores']


@pytest.mark.parametrize('gate', ['wrong_owner', 'stale', 'partial', 'pixels', 'context', 'curvature', 'bad_reciprocal', 'no_texture_interior'])
def test_measurement_failures_are_excluded_without_penalizing_quality(gate):
    observation, damage, metadata = scene()
    source = dict(SOURCE)
    if gate == 'wrong_owner': metadata['parent_track_id'] = 2
    if gate == 'stale': metadata['stale_source_frame'] = True
    if gate == 'partial': metadata['feature_mask_partial_crop'] = True
    if gate == 'pixels': metadata['frame_pixels_sha256'] = 'b'*64
    if gate == 'context': source['source_id'] = 'another-camera'
    if gate == 'curvature': observation.analysis['fish_geometry']['reasons'].append('curved_silhouette_requires_validated_centerline')
    if gate == 'bad_reciprocal': observation.analysis['fish_geometry']['candidate_measurements']['anatomical_height_to_width_ratio'] = 8
    if gate == 'no_texture_interior': observation.analysis['supporting_image_measurements']['texture']['values']['lbp_valid_pixel_count'] = 0
    final = apply(observation, damage, metadata, source=source)
    entries = final.analysis['supporting_feature_fusion']['components']
    if gate in {'curvature', 'bad_reciprocal'}: assert not entries['size']['eligible']
    elif gate == 'no_texture_interior': assert not entries['texture']['eligible']
    else: assert all(not entries[n]['eligible'] for n in METHODS)


@pytest.mark.parametrize('gate', ['missing_head', 'head_rejected', 'head_hold', 'ambiguous', 'temporal'])
def test_support_cannot_bypass_essential_anatomy_or_independent_integrity(gate):
    original, damage, metadata = scene()
    if gate == 'missing_head':
        original.analysis['observed_regions'] = ['Body', 'Tail']
        original = replace(original, quality=None, quality_confidence=None)
    if gate == 'head_rejected':
        original.analysis['head_integrity'] = {'grade_effect': 'reject'}
        original = replace(original, quality='Rejected', quality_confidence=None)
    if gate == 'head_hold': original.analysis['head_integrity'] = {'grade_effect': 'withhold'}
    if gate in {'ambiguous', 'temporal'}:
        original = replace(original, quality=None, quality_confidence=None)
        original.analysis['reason_codes'] = ['UG_ASSOCIATION_AMBIGUOUS' if gate == 'ambiguous' else 'UG_INSUFFICIENT_TEMPORAL_EVIDENCE']
    final = apply(original, damage, metadata)
    assert final.quality == original.quality and final.quality_confidence == original.quality_confidence


def test_tail_optional_model_component_keeps_existing_redistribution():
    from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
    from src.inference.part_types import PartDetection
    import numpy as np
    engine = WeightedGradingEngine(GradingConfig(grading_mode='tail_optional_v1'), supporting_fusion_config=config())
    parts = [PartDetection.from_source_class(0, .9, (30, 10, 70, 40)), PartDetection.from_source_class(1, .8, (5, 15, 25, 35))]
    verdict = engine.evaluate(1, np.full((60, 100, 3), 100, np.uint8), parts, stabilize=False)
    assert verdict.effective_weights == pytest.approx({'Body': .625, 'Head': .375, 'Tail': 0.})
    assert verdict.weighted_scores['Class A'] == pytest.approx(.625*.9 + .375*.8)


@pytest.mark.parametrize('gate', ['unverified', 'leak', 'duplicate', 'overlap', 'method', 'empty_validation'])
def test_invalid_reference_approval_and_leakage_are_rejected(gate):
    item = calibration('size')
    if gate == 'unverified': item['reference_records'][0]['annotation_verified'] = False
    if gate == 'leak': item['validation_records'][0]['capture_group'] = 'group-1'
    if gate == 'duplicate': item['reference_records'][1]['specimen_id'] = 'synthetic-1'
    if gate == 'overlap': item['bins'] += deepcopy(item['bins'])
    if gate == 'method': item['measurement_method'] = 'arbitrary-numeric-grade'
    if gate == 'empty_validation': item['validation_records'] = []
    with pytest.raises(ValueError): SupportingFusionConfig(enabled=True, calibrations={'size': item})


def test_missing_calibration_never_activates_provisional_scoring(monkeypatch):
    monkeypatch.setenv('FISH_WEIGHTED_SUPPORT', '1')
    loaded = load_supporting_fusion_config()
    assert loaded.weight_profile == '60_40' and loaded.weights['model2'] == .60
    original, damage, metadata = scene()
    final = apply(original, damage, metadata, cfg=loaded)
    assert final.quality_confidence == original.quality_confidence
    assert all(final.analysis['supporting_feature_fusion']['components'][n]['effective_weight'] == 0 for n in METHODS)


def test_browser_reads_actual_weighted_grade_and_per_feature_contributions():
    if not shutil.which('node'): pytest.skip('Node unavailable')
    original, damage, metadata = scene()
    final = apply(original, damage, metadata)
    event = {'quality': final.quality, 'analysis': final.analysis}
    root = Path(__file__).resolve().parents[1]
    script = INCLUDE + r"""
include('weightedFinalSupport');
const monitor=require('./frontend/feature-monitor.js');
const event=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify({grade:aiFinalGrade(event),support:weightedFinalSupport(event),features:monitor.stateForFish(event).features}));
"""
    output = json.loads(subprocess.run([shutil.which('node'), '-e', script], cwd=root, input=json.dumps(event), text=True,
        capture_output=True, check=True).stdout)
    assert output['grade'] == 'Class C' and output['support'] == pytest.approx(.615)
    features = {feature['name']: feature for feature in output['features']}
    assert features['model2']['configuredWeight'] == features['model2']['effectiveWeight'] == .7
    assert features['size']['configuredWeight'] == features['size']['effectiveWeight'] == .15
    assert features['size']['influence']['used'] and features['texture']['actualContribution']


@pytest.mark.parametrize('protocol', ['legacy', 'whole'])
def test_actual_analyze_media_fuses_only_matching_feature_protocols_and_exports_final_grade(monkeypatch, protocol):
    from src.api.image_analysis import StillImageAnalyzer
    from src.api.export import make_csv
    from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
    from src.inference.part_types import PartDetection
    from src.inference.yolo_fish_detector import FishDetection
    from src.inference.development_feature_support import DevelopmentFeatureConfig
    from test_feature_mask_integration import scene as image_scene
    from test_experimental_segmentation_pipeline import model, PARENTS, Service
    from types import SimpleNamespace
    import csv
    from io import StringIO
    monkeypatch.setattr(Service, 'status', lambda self: {'status': 'synthetic'}, raising=False)
    image, _ = image_scene(monkeypatch)
    quality = model()
    cfg = config()
    cfg = replace(cfg, calibrations={k: {**v, 'source_id': 'uploaded_photo'} for k, v in cfg.calibrations.items()})
    if protocol == 'whole':
        from src.inference.supporting_feature_fusion import WHOLE_METHODS, WHOLE_IMPLEMENTATION_SHA256
        # Synthetic protocol-approved references exercise arithmetic only.
        cfg = replace(cfg, calibrations={k: {**v, 'measurement_method':WHOLE_METHODS[k],
            'measurement_implementation_sha256':WHOLE_IMPLEMENTATION_SHA256,
            'validation_metrics':{'class_counts':{'Class A':1,'Class B':1,'Class C':1},
                'source_group_bootstrap_improvement_90_interval':[.01,.02],'brier_improvement':.01}}
            for k,v in cfg.calibrations.items()})
    quality._grading_engine = WeightedGradingEngine(GradingConfig(grading_mode='tail_optional_v1'), supporting_fusion_config=cfg)
    parts = [PartDetection.from_source_class(kind, value, (x1+shift, y1, x2+shift, y2)) for shift in (0, 320)
             for kind, value, x1, y1, x2, y2 in ((6, .9, 90, 38, 215, 82), (1, 1., 30, 47, 75, 73), (2, 1., 225, 47, 265, 73))]
    quality._infer_parts = lambda _: (parts, parts)
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(p.bbox, p.confidence) for p in PARENTS])
    # Even an explicitly enabled legacy development mode cannot stack transfers.
    result = StillImageAnalyzer(detector, quality, development_feature_config=DevelopmentFeatureConfig(enabled=True)).analyze(
        image, segmentation_backend='mobilesam_experimental')
    expected_grade = 'Class C' if protocol == 'whole' else 'Class A'
    expected_support = .615 if protocol == 'whole' else .5
    assert result['quality_counters'][expected_grade] == 2, [f['analysis']['supporting_feature_fusion'] for f in result['fish']]
    for fish in result['fish']:
        report = fish['analysis']['supporting_feature_fusion']
        assert fish['quality'] == fish['analysis']['final_grade'] == expected_grade
        assert fish['quality_confidence'] == pytest.approx(expected_support)
        if protocol == 'whole':
            assert all(report['components'][name]['eligible'] for name in WEIGHTS)
            assert fish['analysis']['whole_fish_surface_damage']['used_for_grading']
            assert all(entry['used_for_grading'] for entry in fish['analysis']['whole_fish_feature_measurements']['features'].values())
        else:
            assert all(not report['components'][name]['eligible'] and report['components'][name]['reason']=='calibration_measurement_protocol_mismatch' for name in METHODS)
        assert 'development_support' not in fish['analysis']['feature_fusion']
    fields = ('grade', 'final_weighted_score', 'overall_configured_weights', 'overall_effective_weights', 'overall_feature_reason')
    rows = list(csv.DictReader(StringIO(make_csv(result['fish'], fields).decode('utf-8-sig'))))
    assert all(row['AI Final Grade'] == expected_grade and float(row['AI Final Support (%)']) == pytest.approx(expected_support*100) for row in rows)
    if protocol == 'whole': assert all(json.loads(row['Overall Effective Weights (JSON)']) == WEIGHTS for row in rows)
