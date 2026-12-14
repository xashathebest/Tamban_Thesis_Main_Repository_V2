"""User-authorized provisional policy controls, not biological validation."""
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import csv
from types import SimpleNamespace
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest
from test_sam_preview_ui import INCLUDE


@pytest.fixture(autouse=True)
def provisional_policy_under_test(monkeypatch):
    """The historical provisional stage is mutually exclusive with 70/30 fusion."""
    monkeypatch.setenv('FISH_WEIGHTED_SUPPORT', '0')

from src.inference.development_feature_support import (
    DevelopmentFeatureConfig, apply_development_features, load_development_feature_config,
)
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.grading_policy import GradingPolicy
from src.inference.part_types import PartDetection
from src.inference.yolo_quality_model import FishQualityObservation


def inputs(a=.55, alternative='Class C'):
    image = np.full((60, 100, 3), 100, np.uint8)
    offset = {'Class B': 3, 'Class C': 6}[alternative]
    parts = [PartDetection.from_source_class(group + index, value, (5+25*index, 10, 25+25*index, 40))
             for group, value in ((0, a), (offset, 1-a)) for index in range(3)]
    verdict = WeightedGradingEngine(GradingConfig(image_diagnostics_enabled=False)).evaluate(1, image, parts, stabilize=False)
    metadata = {'source': 'mobilesam_exclusive_native_feature_pixels', 'parent_track_id': 1,
                'feature_pixels_reliable': True, 'native_pixels_modified': False, 'feature_mask_blockers': [],
                'measurement_validated': False, 'ownership_validated': False}
    analysis = verdict.to_dict()
    analysis['color']['Body'] = {'status': 'measured', 'foreground_only': True,
        'yellow_ratio_proxy': 0., 'brown_ratio_proxy': .25, 'mask_metadata': deepcopy(metadata)}
    analysis['fish_geometry'] = {'measurement_validated': False,
        'reasons': ['experimental_mask_requires_ownership_validation'],
        'candidate_measurements': {'fish_length_px': 100., 'max_body_width_px': 40., 'anatomical_width_to_length_ratio': .4}}
    observation = FishQualityObservation(1, verdict.final_grade, verdict.final_score, tuple(parts), verdict.weighted_scores, analysis)
    damage = {'status': 'suspected', 'estimated_length_px': 10., 'locations': [{'x': 10, 'y': 10}],
              'mask_metadata': deepcopy(metadata), 'used_for_grading': False, 'validation_status': 'unvalidated'}
    return observation, damage, metadata


def run(observation, damage, metadata, **changes):
    return apply_development_features(observation, damage, metadata, DevelopmentFeatureConfig(enabled=True, **changes), GradingPolicy())


def test_all_three_features_jointly_change_final_verdict_preserving_anatomical_weights():
    original, damage, metadata = inputs()
    before = deepcopy((original, damage, metadata))
    final = run(original, damage, metadata)
    report = final.analysis['feature_fusion']['development_support']
    assert original.quality == 'Class A' and final.quality == 'Class C'
    assert final.quality_confidence == pytest.approx(.51)
    assert final.analysis['final_grade'] == final.analysis['feature_fusion']['final_grade'] == final.quality
    assert final.analysis['final_score'] == final.quality_confidence
    assert final.analysis['final_support'] == final.analysis['top_support'] == final.quality_confidence
    assert final.analysis['second_support'] == final.analysis['weighted_scores'][final.analysis['second_grade']]
    assert report['total_score_shift'] == pytest.approx(.09)
    assert all(f['applied_shift'] == pytest.approx(.03) for f in report['features'].values())
    assert report['calibration_validated'] is False
    assert final.analysis['effective_weights'] == original.analysis['effective_weights']
    assert final.analysis['part_results'] == original.analysis['part_results']
    assert (original, damage, metadata) == before
    assert sum(final.analysis['weighted_scores'].values()) == pytest.approx(1)
    assert apply_development_features(final, damage, metadata, DevelopmentFeatureConfig(enabled=True), GradingPolicy()) is final


@pytest.mark.parametrize('feature,alternative', [('color', 'Class B'), ('width', 'Class C'), ('surface', 'Class C')])
def test_each_feature_can_independently_change_final_class(feature, alternative):
    observation, damage, metadata = inputs(.51, alternative)
    if feature != 'color': observation.analysis['color']['Body']['brown_ratio_proxy'] = 0.
    if feature != 'width': observation.analysis['fish_geometry']['candidate_measurements']['anatomical_width_to_length_ratio'] = .2
    if feature != 'surface': damage['status'] = 'not_detected'
    final = run(observation, damage, metadata)
    assert final.quality == alternative and final.quality_confidence == pytest.approx(.52)
    report = final.analysis['feature_fusion']['development_support']
    assert report['features'][feature]['applied_shift'] == pytest.approx(.03)
    assert report['total_score_shift'] == pytest.approx(.03)


@pytest.mark.parametrize('gate', ['ungraded', 'rejected', 'override', 'head_hold', 'wrong_owner', 'unreliable', 'partial_crop', 'stale'])
def test_development_mode_preserves_original_decision_safeguards(gate):
    observation, damage, metadata = inputs()
    if gate == 'ungraded': observation = replace(observation, quality=None, quality_confidence=None)
    if gate == 'rejected': observation = replace(observation, quality='Rejected', quality_confidence=None)
    if gate == 'override': observation.analysis['override'] = {'reason': 'existing'}
    if gate == 'head_hold': observation.analysis['head_integrity'] = {'grade_effect': 'withhold'}
    if gate == 'wrong_owner': metadata['parent_track_id'] = 2
    if gate == 'unreliable': metadata['feature_pixels_reliable'] = False
    if gate == 'partial_crop': metadata['feature_mask_partial_crop'] = True
    if gate == 'stale': metadata['stale_source_frame'] = True
    final = run(observation, damage, metadata)
    assert final.quality == observation.quality and final.quality_confidence == observation.quality_confidence
    assert final.analysis['weighted_scores'] == observation.analysis['weighted_scores']
    assert not final.analysis['feature_fusion']['development_support']['contribution_applied']


def test_ambiguous_geometry_cannot_score_width_or_normalized_surface_length():
    observation, damage, metadata = inputs()
    observation.analysis['fish_geometry']['reasons'].append('curved_silhouette_requires_validated_centerline')
    observation.analysis['color']['Body']['brown_ratio_proxy'] = 0.
    final = run(observation, damage, metadata)
    assert final.quality == observation.quality and final.quality_confidence == observation.quality_confidence


def test_no_second_contribution_for_features_already_scored_by_validated_stages():
    observation, damage, metadata = inputs()
    fusion = observation.analysis['feature_fusion']
    fusion['color']['contribution_applied'] = True
    fusion['geometric']['contribution_applied'] = True
    fusion['structural']['used_for_grading'] = True
    final = run(observation, damage, metadata)
    assert not final.analysis['feature_fusion']['development_support']['contribution_applied']


def test_cannot_bypass_final_support_or_margin_gates():
    observation, damage, metadata = inputs(.51)
    observation.analysis['fish_geometry']['candidate_measurements']['anatomical_width_to_length_ratio'] = .2
    damage['status'] = 'not_detected'
    final = run(observation, damage, metadata)
    report = final.analysis['feature_fusion']['development_support']
    assert report['reason'] == 'final_support_margin_or_existing_grade_safeguard'
    assert report['total_score_shift'] == 0
    assert not any(f['applied_shift'] for f in report['features'].values())
    assert final.quality_confidence == observation.quality_confidence


@pytest.mark.parametrize('changes', [{'maximum_feature_contribution': .1}, {'maximum_total_contribution': .5},
                                   {'enabled': 'yes'}, {'width_normal_max': .5, 'width_extreme': .2}])
def test_malformed_or_excessive_development_rules_fail_explicitly(changes):
    with pytest.raises(ValueError): DevelopmentFeatureConfig(**changes)


def test_disable_restores_original_and_environment_can_disable_default(monkeypatch):
    observation, damage, metadata = inputs()
    assert apply_development_features(observation, damage, metadata, DevelopmentFeatureConfig(), GradingPolicy()) is observation
    monkeypatch.setenv('FISH_DEVELOPMENT_FEATURE_SUPPORT', '0')
    assert not load_development_feature_config().enabled


def test_width_keeps_the_existing_configured_independent_c_requirement():
    observation, damage, metadata = inputs()
    observation.analysis['color']['Body']['brown_ratio_proxy'] = 0.
    damage['status'] = 'not_detected'
    final = apply_development_features(observation, damage, metadata, DevelopmentFeatureConfig(enabled=True),
        GradingPolicy(), minimum_body_class_c_evidence=.5)
    assert not final.analysis['feature_fusion']['development_support']['contribution_applied']
    assert final.quality_confidence == observation.quality_confidence


def test_frontend_reads_the_feature_final_grade_support_and_explanation():
    if not shutil.which('node'):
        pytest.skip('Node is unavailable')
    observation, damage, metadata = inputs()
    final = run(observation, damage, metadata)
    event = {'quality': final.quality, 'quality_confidence': final.quality_confidence, 'analysis': final.analysis}
    root = Path(__file__).resolve().parents[1]
    script = INCLUDE + r"""
for(const name of ['weightedFinalSupport','finalExplanationRows','decisionFusionEvidence','decisionFusionState',
  'decisionFusionSummaryRows','anatomicalReviewHeld','finiteNumber','asFraction','scoreText']) include(name);
global.formatPercent=String;
global.manualGrade=()=>null;global.verdictReason=event=>({text:event.analysis.verdict_reason_text});global.resultValue=String;
const event=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify({grade:aiFinalGrade(event),support:weightedFinalSupport(event),rows:finalExplanationRows(event)}));
"""
    result = subprocess.run([shutil.which('node'), '-e', script], input=json.dumps(event), cwd=root,
        capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output['grade'] == 'Class C' and output['support'] == pytest.approx(.51)
    rows = dict(output['rows'])
    for name in ('color', 'width', 'surface'):
        assert rows[f'Provisional {name} contribution'].startswith('0.0300')
    assert 'calibration pending' in rows['Development feature contribution']


def test_actual_analyze_media_updates_grade_confidence_counters_and_csv(monkeypatch):
    from src.api.export import make_csv
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.yolo_fish_detector import FishDetection
    from test_feature_mask_integration import scene
    from test_experimental_segmentation_pipeline import model, parts, PARENTS, Service
    monkeypatch.setattr(Service, 'status', lambda self: {'status': 'synthetic'}, raising=False)
    frame, _ = scene(monkeypatch, foreground=(20, 60, 110))
    quality = model()
    quality._grading_engine = WeightedGradingEngine(GradingConfig(grading_mode='tail_optional_v1'))
    original = parts()
    # One genuine class hypothesis per anatomical region survives association:
    # Body A contributes .50; Head/Tail B contribute .285 + .190.
    detections = [PartDetection.from_source_class(0 if p.region == 'Body' else 4,
        1. if p.region == 'Body' else .95, p.bbox) for p in original]
    detections += [PartDetection.from_source_class(5, .95, (225+shift, 47, 265+shift, 73)) for shift in (0, 320)]
    quality._infer_parts = lambda _: (detections, detections)
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(p.bbox, p.confidence) for p in PARENTS])
    analyzer = StillImageAnalyzer(detector, quality, development_feature_config=DevelopmentFeatureConfig(enabled=True))
    result = analyzer.analyze(frame, segmentation_backend='mobilesam_experimental')
    assert result['quality_counters']['Class B'] == 2, [(f['quality'], f['analysis']['final_grade'], f['analysis']['weighted_scores'], f['analysis']['feature_fusion']['development_support']['final_grade']) for f in result['fish']]
    for fish in result['fish']:
        assert fish['quality'] == fish['analysis']['final_grade'] == 'Class B'
        assert fish['quality_confidence'] == pytest.approx(.475/.975+.03)
        assert fish['analysis']['feature_fusion']['development_support']['original_grade'] == 'Class A'
    exported = make_csv(result['fish'], ('fish_id', 'grade', 'final_weighted_score', 'development_feature_mode',
        'development_feature_shift', 'development_feature_evidence')).decode('utf-8-sig')
    rows = list(csv.DictReader(StringIO(exported)))
    assert len(rows) == 2 and all(row['Feature Grading Mode'] == 'provisional_development' for row in rows)
    assert all(row['AI Final Grade'] == 'Class B' for row in rows)
    assert all(float(row['AI Final Support (%)']) == pytest.approx((.475/.975+.03)*100, abs=.0001) for row in rows)
    assert all(float(row['Provisional Feature Support Shift']) == pytest.approx(.03) for row in rows)
