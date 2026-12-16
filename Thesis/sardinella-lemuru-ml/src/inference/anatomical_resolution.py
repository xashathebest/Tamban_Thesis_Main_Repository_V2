"""Experimental regional arbitration and independent physical rejection audit.

An intact-looking region does not disprove a localized defect. Conversely,
detector labels and unvalidated dark-line proxies cannot prove severe damage.
"""
from dataclasses import replace

from src.inference.grading_policy import GRADE_NAMES, UG_LOW_GRADE_SUPPORT, UG_LOW_MARGIN
from src.inference.feature_fusion import STRUCTURAL_REJECTION_CODE


PHYSICAL_REJECTION_SOURCE = "Independent Physical Rejection"


def regional_evidence(analysis):
    parts = analysis.get('part_results') or {}
    return {region: dict((parts.get(region) or {}).get('grade_evidence') or {})
            for region in ('Head', 'Body', 'Tail')}


def resolve_regional_conflict(analysis, model_scores, components, policy):
    regions = regional_evidence(analysis)
    report = {'policy_id':'localized_defect_relevance_v1', 'experimental':True, 'applied':False,
              'original_model2_scores':dict(model_scores), 'regional_scores':regions,
              'reason':'insufficient_corroborated_localized_defect', 'threshold_unchanged':policy.final_verdict_threshold}
    original = dict(model_scores)
    # This adjudication can resolve score-only holds, never ownership, missing
    # required anatomy, visibility or temporal uncertainty.
    reasons = set(analysis.get('reason_codes') or [])
    if (not {'Head','Body'} <= set(analysis.get('observed_regions') or [])
            or reasons - {UG_LOW_GRADE_SUPPORT, UG_LOW_MARGIN, 'GR_CONFIDENT'}):
        report['reason'] = 'original_evidence_gates_not_satisfied'
        return original, report
    rejection = max(regions['Head'].get('Rejected',0.), regions['Body'].get('Rejected',0.))
    if rejection >= policy.final_verdict_threshold:
        report['reason'] = 'required_region_rejection_needs_physical_assessment'
        return original, report
    color = components.get('color') or {}; crack = components.get('crack') or {}; size = components.get('size') or {}
    yellow = (color.get('provisional_attributes') or {}).get('yellow_coverage_support')
    cracked = (crack.get('provisional_attributes') or {}).get('structural_signal')
    wide = (size.get('provisional_attributes') or {}).get('wide_proportion')
    yellow_ok = color.get('eligible') and isinstance(yellow,(int,float)) and yellow >= .5
    crack_ok = crack.get('eligible') and isinstance(cracked,(int,float)) and cracked >= .5
    complete_size = size.get('measurement_scope') in {'complete_anatomical_body','whole_fish_exclusive_native_mask'}
    c_ok = yellow_ok and complete_size and size.get('eligible') and isinstance(wide,(int,float)) and wide >= .5
    # Body is the measurement's relevant region. Do not re-label Head/Tail or
    # promote a B region into C. Preserve all original evidence in telemetry.
    candidates = [('Class B', bool(yellow_ok or crack_ok)), ('Class C', bool(c_ok))]
    for grade, corroborated in candidates:
        support = regions['Body'].get(grade,0.)
        if corroborated and support >= policy.final_verdict_threshold and support > original.get(grade,0.):
            original[grade] = support
            report.update(applied=True, reason='body_grade_corroborated_by_owned_defect_measurements',
                          relevant_region='Body', candidate_grade=grade,
                          corroboration=[name for name, ok in (('yellowing',yellow_ok),('crack_candidates',crack_ok),('complete_size',c_ok)) if ok])
    report['resolved_model2_scores'] = original
    return original, report


def assess_physical_rejection(analysis, policy, *, source=None, fish_id=None):
    source = source or {}
    regions = regional_evidence(analysis)
    required = ('Head','Body')
    weight = policy.head_weight+policy.body_weight
    support = sum(policy.weight(r)*regions[r].get('Rejected',0.) for r in required)/weight if weight else 0.
    required_agree = all(regions[r].get('Rejected',0.) >= policy.final_verdict_threshold for r in required)
    head = analysis.get('head_integrity') or {}
    confirmed_absence = (head.get('classification') == 'confirmed_absent' and head.get('grade_effect') == 'reject'
                         and head.get('reliable_ownership') is True and (head.get('mask_eligibility') or {}).get('eligible') is True
                         and head.get('failed_rejection_gates') == [])
    model1 = analysis.get('model1_detection') or source.get('model1_detection') or {}
    # The existing structural producer verifies the evidence against its
    # reviewed calibration and binds it to the current fish/frame. No manual
    # correction label is accepted as a new automatic classification.
    structural = (analysis.get('feature_fusion') or {}).get('structural') or {}
    verified_severe = (structural.get('severity') == 'major' and structural.get('severity_validated') is True
        and structural.get('source_bound') is True and structural.get('status') == 'confirmed'
        and structural.get('calibration_status') == 'Calibrated'
        and structural.get('evidence_source') == 'validated_automatic_measurement'
        and structural.get('parent_track_id') == fish_id and structural.get('frame_id') == source.get('frame_id')
        and structural.get('frame_pixels_sha256') == source.get('frame_pixels_sha256')
        and bool(source.get('frame_pixels_sha256')) and bool(structural.get('policy_id'))
        and bool(structural.get('validation_provenance')))
    # Reviewed severity alone does not authorize a rejection consequence.
    rule = structural.get('rejection_rule') or {}
    severe_rule = verified_severe and rule.get('validated') is True and rule.get('grade') == 'Rejected' and bool(rule.get('validation_reference'))
    blockers = set(analysis.get('reason_codes') or []) - {UG_LOW_GRADE_SUPPORT, UG_LOW_MARGIN, 'GR_CONFIDENT', 'RJ_GRADE_EVIDENCE'}
    anatomy_ready = set(required) <= set(analysis.get('observed_regions') or [])
    model1_rejected = model1.get('predicted_label') == 'Rejected' and isinstance(model1.get('confidence'),(int,float)) and model1['confidence'] >= policy.final_verdict_threshold
    source_identity_uncertain = bool(blockers & {'UG_PARENT_UNCERTAIN', 'UG_EVIDENCE_IDENTITY_MISMATCH'})
    accepted = bool(confirmed_absence or (severe_rule and not source_identity_uncertain))
    return {'policy_id':'independent_physical_rejection_v2', 'assessed':True, 'automatic_rejection':accepted,
            'model1':model1, 'required_region_support':support, 'required_regions_agree':required_agree,
            'required_regions_available':anatomy_ready, 'optional_tail_is_veto':False,
            'weighted_model2_rejected_support':(analysis.get('weighted_scores') or {}).get('Rejected'),
            'confirmed_head_absence':confirmed_absence, 'validated_severe_damage':bool(verified_severe),
            'validated_rejection_rule':bool(severe_rule), 'blocking_reasons':sorted(blockers),
            'supporting_features':{k:{'reliable':v.get('measurement_reliable'), 'used':v.get('used_in_final_decision'),
                'provisional':v.get('scoring_basis')=='experimental_unvalidated'}
                for k,v in ((analysis.get('supporting_feature_fusion') or {}).get('components') or {}).items() if k!='model2'},
            'reason':'confirmed_physical_head_absence' if confirmed_absence else
                'validated_severe_damage' if accepted else
                'rejection_model_agreement_requires_validated_physical_corroboration' if required_agree else
                'physical_rejection_criteria_not_established',
            'confidence_kind':'required_region_support_not_probability'}


def apply_physical_rejection(observation, policy, *, source=None):
    analysis = dict(observation.analysis)
    report = assess_physical_rejection(analysis,policy,source=source,fish_id=observation.track_id)
    analysis['physical_rejection_assessment'] = report
    if not report['automatic_rejection'] or not report['validated_rejection_rule'] or report['confirmed_head_absence']:
        return replace(observation,analysis=analysis)
    if (analysis.get('anatomical_verification') or {}).get('automatic_rejection') is True:
        return replace(observation, analysis=analysis)
    explanation = 'Source-bound severe structural damage meets the validated mandatory rejection rule.'
    analysis.update(final_grade='Rejected', ai_final_grade='Rejected', final_score=None, final_support=None,
                    verdict_status='AUTO_GRADED', verdict_reason_code=STRUCTURAL_REJECTION_CODE,
                    reason_codes=[STRUCTURAL_REJECTION_CODE], verdict_reason_text=explanation,
                    verdict_source=PHYSICAL_REJECTION_SOURCE,
                    override={'applied': True, 'source': 'validated_structural_rejection', 'reason': explanation})
    analysis['feature_fusion'] = {**(analysis.get('feature_fusion') or {}),'final_grade':'Rejected','final_support':None}
    if 'supporting_feature_fusion' in analysis:
        analysis['supporting_feature_fusion'] = {**analysis['supporting_feature_fusion'], 'final_grade':'Rejected',
            'final_support':None, 'final_decision_authority':'independent_physical_rejection'}
    return replace(observation, quality='Rejected',quality_confidence=None,analysis=analysis)
