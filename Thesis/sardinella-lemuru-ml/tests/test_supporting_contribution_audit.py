"""Synthetic software controls, never evidence of real-fish accuracy."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.evaluation.research_archive import calibration_admission, split_exclusions
from src.evaluation.supporting_feature_analysis import grading_metrics, exported_effective_weights
from src.evaluation.calibrate_decision_fusion import validate_records
from src.inference.decision_fusion import DecisionFusionConfig, WEIGHTS, fuse_decision
from src.inference.grading_policy import FishGradingInput, grade_fish
from test_decision_fusion import CONFIG, POLICY, SOURCE, CONTEXT, artifact, baseline, measurements, verified_fixture_records


def fuse(original, measured, calibrated, config=CONFIG):
    return fuse_decision(original, measured, config, calibrated, fish_id=7, frame_id="frame-1",
                         source=SOURCE, model_context=CONTEXT)


def test_fallback_reports_actual_full_weight_and_immutable_baseline():
    original=baseline();snapshot=deepcopy(original.to_dict())
    decision,report=fuse(original,measurements(),None)
    assert decision.to_dict()==snapshot
    assert report['configured_weights']==WEIGHTS
    assert report['effective_weights']=={'model2':1.,'size':0.,'cracks':0.,'color':0.,'texture':0.}
    assert not report['contribution_applied']
    assert all(f['extracted'] and not f['calibration_validated'] for f in report['features'].values())


def test_mandatory_rejection_is_preserved_exactly_despite_valid_contrary_features():
    original=replace(baseline(),final_grade='Rejected',override={'applied':True,'source':'confirmed-policy'})
    decision,report=fuse(original,measurements({'size':'Class A'}),artifact())
    assert decision==original
    assert not report['features']['size']['used_for_grading']
    assert 'mandatory_rejection_preserved' in report['features']['size']['reasons']


def test_missing_optional_tail_still_allows_source_bound_valid_size_evidence():
    scores={'Class A':.51,'Class B':.49,'Class C':0.,'Rejected':0.}
    original=grade_fish(FishGradingInput(part_scores={p:scores for p in ('Head','Body')},
        presence_confidence={'Head':.9,'Body':.9}),POLICY)
    decision,report=fuse(original,measurements({'size':'Class B'}),artifact())
    assert original.final_grade=='Class A' and decision.final_grade=='Class B'
    assert report['contribution_applied'] and decision.effective_weights['Tail']==0.


def test_redundant_families_do_not_supply_multiple_corroborating_votes():
    calibrated=artifact();calibrated['redundancy_groups']=[['color','texture']]
    original=baseline({'Class A':.51,'Class B':.49,'Class C':0.,'Rejected':0.})
    decision,report=fuse(original,measurements({'color':'Class B','texture':'Class B'}),calibrated)
    assert report['features']['color']['used_for_grading']
    assert not report['features']['texture']['used_for_grading']
    assert report['features']['texture']['reasons']==['redundant_with_validated_family:color']
    assert decision.final_grade is None  # one 5% family cannot manufacture corroboration
    assert sum(report['effective_weights'].values())==pytest.approx(1.)


def test_changed_weights_require_matching_frozen_calibration_policy():
    config=replace(CONFIG,weights={'model2':.8,'size':.2,'cracks':0.,'color':0.,'texture':0.})
    original=baseline();calibrated=artifact()
    decision,report=fuse(original,measurements(),calibrated,config)
    assert decision==original and not report['contribution_applied']
    calibrated['fusion_policy_id']=config.policy_id()
    _,report=fuse(original,measurements(),calibrated,config)
    assert report['effective_weights']==pytest.approx(config.weights)
    for grade in original.weighted_scores:
        assert sum(v[grade] for v in report['per_source_class_contributions'].values())==pytest.approx(report['per_class_combined_support'][grade])


@pytest.mark.parametrize('weights',[{**WEIGHTS,'model2':.9},{**WEIGHTS,'size':-1},{**WEIGHTS,'size':True},{}])
def test_invalid_weights_rejected(weights):
    with pytest.raises(ValueError):DecisionFusionConfig(weights=weights)


def test_unlabelled_inspections_cannot_generate_accuracy_or_confusion_counts():
    result=grading_metrics([None,None],['Class A','Ungraded'])
    assert result['grading_coverage']==.5 and result['ungraded_rate']==.5
    assert result['all_eligible_fish']['accuracy'] is None
    assert result['all_eligible_fish']['confusion_matrix'] is None


def test_export_fallback_uses_executed_model_ledger_not_unused_proposed_components():
    record={'components':{f:{'applied_weight':0.} for f in ('model2','size','crack','color','texture')},
            'contribution_applied':False,'original_model2_decision':{'used':True,'applied_weight':1.}}
    assert exported_effective_weights(record)=={'model2':1.,'size':0.,'crack':0.,'color':0.,'texture':0.}


def test_export_mandatory_hold_retains_score_weights_without_inventing_applied_decision():
    record={'components':{f:{'applied_weight':0.,'effective_weight':1. if f=='model2' else 0.}
                          for f in ('model2','size','crack','color','texture')},'contribution_applied':False}
    before=deepcopy(record)
    assert exported_effective_weights(record)['model2']==1.
    assert record==before


def test_abstention_cannot_inflate_all_fish_accuracy():
    result=grading_metrics(['Class A','Class B'],['Class A','Ungraded'])
    assert result['all_eligible_fish']['accuracy']==.5
    assert result['successfully_graded_fish']['accuracy']==1.
    assert result['all_eligible_fish']['per_class']['Class B']['recall']==0.


def reference():
    guard={'role':'calibration_reference','quarantined':False,'calibration_eligible_by_split':True}
    row={'research_record_id':'reference:1','research_role':'calibration_reference','split_guard':guard,
         'physical_specimen_id':None,'physical_specimen_identity_verified':False,'mask_manually_verified':False,
         'label_scope':'annotator_verified_whole_fish_grade'}
    return row,{'records':{'reference:1':deepcopy(guard)},'conflicts':[]}


def test_central_quarantine_overrides_embedded_claims():
    row,audit=reference();audit['records']['reference:1']['quarantined']=True
    assert 'quarantined_or_quarantine_status_unknown' in split_exclusions(row,audit,'calibration_reference')


def test_transitive_conflict_members_cannot_fit_even_if_flags_are_stale():
    row,audit=reference();audit['conflicts']=[{'record_ids':['reference:1'],'roles':['calibration_reference','validation']}]
    assert 'linked_source_crosses_research_roles' in split_exclusions(row,audit,'calibration_reference')


def test_part_grade_approval_never_approves_whole_fish_targets_or_masks():
    row,audit=reference();reasons=calibration_admission(row,audit,confirmed_label_scope='independent_parts')
    assert set(reasons)=={'whole_fish_label_authority_not_confirmed','verified_physical_specimen_identity_missing','independent_mask_validation_missing'}


@pytest.mark.parametrize('change',[{'specimen_id':'coco:train:172:1838'}, {'specimen_id':'hitl:annotation'},
                                  {'physical_specimen_identity_verified':False}, {'quarantined':True},
                                  {'research_record_id':'reference:1'}])
def test_calibration_rejects_export_instance_ids_and_quarantine(change):
    rows=verified_fixture_records();rows[0].update(change)
    with pytest.raises(ValueError):validate_records(rows)
