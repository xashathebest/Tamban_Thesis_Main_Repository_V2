"""Experimental regional arbitration and independent physical rejection audit.

An intact-looking region does not disprove a localized defect. Conversely,
detector labels and unvalidated dark-line proxies cannot prove severe damage.
"""
from src.inference.inspection_timing import timed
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
    c_ok = yellow_ok and complete_size and size.get('eligible') and isinstance(wide,(int,float)) and wide >= size.get('wide_support_threshold', .5)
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
        and fish_id is not None and source.get('frame_id') is not None
        and structural.get('parent_track_id') == fish_id and structural.get('frame_id') == source.get('frame_id')
        and (not structural.get('source_id') or structural.get('source_id') == source.get('source_id'))
        and (structural.get('defect_kind', 'crack') == 'crack' or (
            bool(structural.get('body_mask_sha256')) and structural.get('body_mask_sha256') == source.get('body_mask_sha256')))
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
    fusion = analysis.get('supporting_feature_fusion') or {}
    color = (fusion.get('components') or {}).get('color') or {}
    attributes = color.get('provisional_attributes') or {}
    quality = analysis.get('frame_quality') or {}
    visibility_flags = ('frame_clipped', 'parent_frame_clipped', 'out_of_frame', 'bbox_clipped', 'occluded', 'association_ambiguous')
    latest = quality.get('latest') or {}
    visibility_blocked = any(details.get('usable') is False or any(details.get(key) for key in visibility_flags)
                             for details in (quality, latest))
    rejected_leads_both = all(regions[region].get('Rejected', 0.) > max(
        (value for grade, value in regions[region].items() if grade != 'Rejected'), default=0.) for region in required)
    # The historical whole-fish color override is not a validated physical
    # rejection rule for any of the new profiles.
    legacy_color_rule = (fusion.get('configuration') or {}).get('weight_profile', '70_30') == '70_30'
    color_pass = bool(legacy_color_rule and required_agree and rejected_leads_both and anatomy_ready and not blockers
        and not visibility_blocked and head.get('grade_effect') != 'withhold'
        and source.get('frame_id') is not None and fusion.get('feature_observation_frame_id') == source['frame_id']
        and color.get('measurement_scope') == 'whole_fish_exclusive_native_mask'
        and color.get('visibility_complete') is True
        and color.get('measurement_reliable') is True and color.get('eligible') is True
        and attributes.get('yellow_coverage_support') is not None
        and any(attributes.get(name) == 1. for name in ('brown_coverage_support', 'dark_coverage_support')))
    accepted = bool(confirmed_absence or (severe_rule and not source_identity_uncertain) or color_pass)
    return {'policy_id':'independent_physical_rejection_v2', 'assessed':True, 'automatic_rejection':accepted,
            'model1':model1, 'required_region_support':support, 'required_regions_agree':required_agree,
            'required_regions_available':anatomy_ready, 'optional_tail_is_veto':False,
            'weighted_model2_rejected_support':(analysis.get('weighted_scores') or {}).get('Rejected'),
            'confirmed_head_absence':confirmed_absence, 'validated_severe_damage':bool(verified_severe),
            'corroborated_provisional_color_rejection':color_pass,
            'validated_rejection_rule':bool(severe_rule), 'blocking_reasons':sorted(blockers),
            'supporting_features':{k:{'reliable':v.get('measurement_reliable'), 'used':v.get('used_in_final_decision'),
                'provisional':v.get('scoring_basis')=='experimental_unvalidated'}
                for k,v in ((analysis.get('supporting_feature_fusion') or {}).get('components') or {}).items() if k!='model2'},
            'reason':'confirmed_physical_head_absence' if confirmed_absence else
                'validated_severe_damage' if severe_rule and not source_identity_uncertain else
                'corroborated_provisional_color_threshold' if color_pass else
                'rejection_model_agreement_requires_validated_physical_corroboration' if required_agree else
                'physical_rejection_criteria_not_established',
            'confidence_kind':'required_region_support_not_probability'}


@timed("physical_rejection")
def apply_physical_rejection(observation, policy, *, source=None):
    analysis = dict(observation.analysis)
    report = assess_physical_rejection(analysis,policy,source=source,fish_id=observation.track_id)
    analysis['physical_rejection_assessment'] = report
    if not report['automatic_rejection'] or report['confirmed_head_absence']:
        return replace(observation,analysis=analysis)
    if (analysis.get('anatomical_verification') or {}).get('automatic_rejection') is True:
        return replace(observation, analysis=analysis)
    explanation = 'Source-bound severe structural damage meets the validated mandatory rejection rule.'
    override = 'validated_structural_rejection'
    code = STRUCTURAL_REJECTION_CODE
    if report['reason'] == 'corroborated_provisional_color_threshold':
        if observation.quality == 'Rejected':
            report.update(automatic_rejection=False, corroborated_provisional_color_rejection=False,
                          reason='existing_rejected_verdict_preserved')
            return replace(observation, analysis=analysis)
        explanation = 'Reliable whole-fish brown or dark coverage meets the provisional threshold and both required Model 2 regions support Rejected.'
        override = 'corroborated_provisional_color_rejection'
        code = 'RJ_CORROBORATED_COLOR_THRESHOLD'
    analysis.update(final_grade='Rejected', ai_final_grade='Rejected', final_score=None, final_support=None,
                    verdict_status='AUTO_GRADED', verdict_reason_code=code,
                    reason_codes=[code], verdict_reason_text=explanation,
                    verdict_source=PHYSICAL_REJECTION_SOURCE,
                    override={'applied': True, 'source': override, 'reason': explanation})
    analysis['feature_fusion'] = {**(analysis.get('feature_fusion') or {}),'final_grade':'Rejected','final_support':None}
    from src.inference.inspection_evidence import supersede_supporting_decision
    supersede_supporting_decision(analysis, 'independent_physical_rejection')
    if override == 'corroborated_provisional_color_rejection':
        fusion = analysis['supporting_feature_fusion']
        fusion['reason'] = 'corroborated_provisional_color_threshold'
        fusion['experimental'] = True
        fusion['changed_classification'] = fusion.get('original_grade') != 'Rejected'
        analysis['feature_fusion']['contributions_applied'] = [override]
        for name in ('model2', 'color'):
            entry = fusion['components'].get(name)
            if entry:
                entry.update(used_in_final_decision=True, decision_rule=override, exclusion_reason=None,
                             actual_influence={'used': True, 'changed_classification': observation.quality != 'Rejected'})
                if name in report['supporting_features']:
                    report['supporting_features'][name]['used'] = True
    return replace(observation, quality='Rejected',quality_confidence=None,analysis=analysis)
