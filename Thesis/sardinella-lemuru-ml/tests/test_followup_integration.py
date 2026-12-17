"""Execution and abstention regressions; synthetic evidence is not fish validation."""
from copy import deepcopy
from dataclasses import replace
import json

import numpy as np
import pytest

from src.inference.anatomical_resolution import resolve_regional_conflict, apply_physical_rejection
from src.inference.experimental_support_policy import width_signal
from src.inference.feature_runtime import measurement_plan
from src.inference.grading_policy import GradingPolicy, GRADE_NAMES
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD
from src.inference.supporting_feature_fusion import SupportingFusionConfig, apply_supporting_fusion
from test_experimental_supporting_features import fixture, current_source


def parts(analysis, head=('Class A',.8), body=('Class B',.76), tail=('Class A',.9)):
    analysis['part_results']={r:{'present':True,'grade_evidence':dict.fromkeys(GRADE_NAMES,0.)}
                             for r in ('Head','Body','Tail')}
    for region, (grade,confidence) in zip(('Head','Body','Tail'),(head,body,tail)):
        analysis['part_results'][region]['grade_evidence'][grade]=confidence


def test_local_defect_resolution_does_not_require_unanimous_regions_or_lower_threshold():
    observation,damage,metadata,source=fixture(baseline=None,scores=(.30,.38,0.,0.))
    parts(observation.analysis)
    cfg=SupportingFusionConfig(enabled=True,mode='experimental',comparison_features=('color',))
    output=apply_supporting_fusion(observation,damage,metadata,cfg,GradingPolicy(),source_context=source)
    assert output.quality=='Class B'
    report=output.analysis['supporting_feature_fusion']
    assert report['anatomical_conflict_resolution']['applied']
    assert report['anatomical_conflict_resolution']['threshold_unchanged']==.5
    assert report['components']['color']['actual_influence']['changed_classification']
    assert sum(v['actual_weighted_contribution']['Class B'] for v in report['components'].values())==pytest.approx(output.quality_confidence)
    observation.analysis['reason_codes']=['UG_ASSOCIATION_AMBIGUOUS']
    assert apply_supporting_fusion(observation,damage,metadata,cfg,GradingPolicy(),source_context=source).quality is None


def test_rejected_pair_never_rejects_without_validated_physical_evidence():
    original,*_=fixture(baseline=None,scores=(0.,.125,0.,.4458))
    parts(original.analysis,('Rejected',.578),('Rejected',.545),('Class B',.626))
    output=apply_physical_rejection(original,GradingPolicy(body_weight=.5,head_weight=.3,tail_weight=.2),source=current_source())
    report=output.analysis['physical_rejection_assessment']
    assert report['required_regions_agree'] and report['required_region_support']>.5
    assert report['optional_tail_is_veto'] is False
    assert not report['automatic_rejection'] and output.quality is None
    assert 'requires_validated_physical' in report['reason']


def test_validated_automatic_severe_damage_corroborates_rejection_and_syncs_payload():
    original,*_=fixture(baseline=None,scores=(0.,.125,0.,.4458))
    parts(original.analysis,('Rejected',.578),('Rejected',.545),('Class B',.626))
    source=current_source()
    severe={'severity':'major','severity_validated':True,'source_bound':True,'status':'confirmed',
        'calibration_status':'Calibrated','parent_track_id':original.track_id,'frame_id':source['frame_id'],
        'frame_pixels_sha256':source['frame_pixels_sha256'],'policy_id':'synthetic-validated-rule',
        'validation_provenance':{'reference':'synthetic'},'evidence_source':'validated_automatic_measurement',
        'rejection_rule':{'validated':True,'grade':'Rejected','validation_reference':'synthetic'}}
    original.analysis['feature_fusion']['structural']=severe
    original.analysis['supporting_feature_fusion'] = {'contribution_applied': True, 'applied_weight_total': 1.,
        'components': {'color': {'eligible': True, 'used_in_final_decision': True, 'applied_weight': .05,
                                 'actual_weighted_contribution': {'Class B': .05}}}}
    output=apply_physical_rejection(original,GradingPolicy(),source=source)
    assert output.quality==output.analysis['final_grade']==output.analysis['feature_fusion']['final_grade']=='Rejected'
    assert output.quality_confidence==output.analysis['final_support']
    fusion = output.analysis['supporting_feature_fusion']
    assert fusion['final_grade'] == 'Rejected' and not fusion['contribution_applied']
    assert fusion['components']['color']['eligible'] and fusion['components']['color']['applied_weight'] == 0.
    assert not fusion['components']['color']['used_in_final_decision']
    severe['evidence_source']='manual_correction'
    assert apply_physical_rejection(original,GradingPolicy(),source=source).quality is None
    severe['evidence_source']='validated_automatic_measurement';severe['frame_pixels_sha256']='b'*64
    assert apply_physical_rejection(original,GradingPolicy(),source=source).quality is None


def test_size_reference_protocol_and_partial_window_gates():
    refs={'methods':{ANATOMICAL_BODY_METHOD:{'independent_acquisition_groups':8,'metric':'robust_body_width_to_length_ratio',
        'q25':.2,'q75':.4}}}
    component={'measurement_reliable':True,'measurement_method':ANATOMICAL_BODY_METHOD,
        'raw_measurements':{'robust_body_width_to_length_ratio':.35}}
    assert width_signal(component,refs)==pytest.approx(.75)
    component['measurement_method']=VISIBLE_TORSO_METHOD
    assert width_signal(component,refs) is None
    assert width_signal(component,{}) is None


@pytest.mark.parametrize('mode,enabled',[('validated',True),('baseline',True),('experimental',False)])
def test_disabled_features_schedule_no_expensive_realtime_diagnostics(mode,enabled):
    config=SupportingFusionConfig(mode=mode,enabled=enabled,measurement_profile='realtime')
    plan=measurement_plan(config)
    assert plan['skip_optional'] and not plan['native_texture'] and not plan['diagnostic_overlays']
    assert measurement_plan(replace(config,measurement_profile='research'))['research']


def test_native_color_summary_optimization_is_numerically_equivalent():
    from src.features.color import ColorSettings,extract_color_features
    rng=np.random.default_rng(812)
    rgb=rng.integers(0,256,(38,75,3),dtype=np.uint8);mask=rng.random((38,75))>.45
    a=extract_color_features(rgb,mask,ColorSettings(),summary_only=True)
    b=extract_color_features(rgb,mask,ColorSettings())
    for key,value in a.items(): assert value==pytest.approx(b[key],abs=1e-12)


def test_native_texture_and_canonical_crack_not_called_in_experimental_realtime(monkeypatch):
    from src.inference import whole_fish_measurements as module
    from src.inference import whole_fish_normalization as normalized
    def forbidden(*args,**kwargs): raise AssertionError('Unrequested expensive diagnostic executed')
    monkeypatch.setattr(module,'extract_texture_features',forbidden)
    monkeypatch.setattr(normalized,'analyze_surface_damage',forbidden)
    image=np.full((240,90,3),120,np.uint8);mask=np.zeros((240,90),bool);mask[10:230,10:80]=True
    plan=measurement_plan(SupportingFusionConfig(enabled=True,mode='experimental',measurement_profile='realtime'))
    result=module.measure_whole_fish(image,mask,{'feature_pixels_reliable':True,'clipped':True},plan=plan)
    assert result['features']['color']['measurement_reliable']
    assert result['features']['texture']['measurement_reason']=='native_diagnostic_not_required_by_active_policy'
    assert not result['calibration_features']['crack']['measurement_reliable']
    assert result['calibration_features']['texture']['measurement_reliable']
