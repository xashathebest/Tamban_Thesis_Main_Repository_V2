"""Provisional appearance decision for B/C ambiguity on still-image uploads."""

from dataclasses import dataclass, replace

from src.inference.grading_policy import GR_CONFIDENT
from src.inference.inspection_evidence import finite, supersede_supporting_decision
from src.inference.whole_fish_measurements import WHOLE_SCOPE


RULE = 'provisional_class_c_body_appearance'


@dataclass(frozen=True)
class ClassCAppearancePolicy:
    enabled: bool = False
    minimum_brightness_contrast: float = .26
    minimum_yellow_fraction: float = .38
    minimum_diffuse_warmth: float = .06

    def __post_init__(self):
        if not isinstance(self.enabled, bool) or not all(finite(value) and 0 < value <= 1 for value in (
                self.minimum_brightness_contrast, self.minimum_yellow_fraction, self.minimum_diffuse_warmth)):
            raise ValueError('Class C appearance requires a boolean flag and thresholds in (0, 1].')


def apply_class_c_appearance(observation, analysis, settings, grading_policy, source, exposure_bounds):
    """Apply a threshold verdict without changing the Model 2 scores or assigning a probability."""
    if not settings.enabled or observation.quality != 'Class B' or source.get('source_id') != 'uploaded_photo':
        return None
    report = analysis['supporting_feature_fusion']
    color = report['components']['color']
    parts = analysis.get('part_results') or {}
    required = ('Head', 'Body')
    from src.inference.experimental_support_policy import clear_body_vote
    model2_threshold = grading_policy.final_verdict_threshold
    if (set(analysis.get('reason_codes') or []) != {GR_CONFIDENT}
            or 'Class C' in (report.get('restricted_grades') or [])
            or not {'Head', 'Body'} <= set(analysis.get('observed_regions') or [])
            or not any(clear_body_vote(analysis, grade, model2_threshold) for grade in ('Class B', 'Class C'))
            or any(((parts.get(region) or {}).get('grade_evidence') or {}).get('Rejected', 0.) >= model2_threshold
                   for region in required)):
        return None
    if (not color['eligible'] or color.get('measurement_reliable') is not True
            or color.get('measurement_scope') != WHOLE_SCOPE or color.get('visibility_complete') is not True):
        return None

    limits = {'body_highlight_contrast': settings.minimum_brightness_contrast,
              'body_highlight_yellow_fraction': settings.minimum_yellow_fraction,
              'body_highlight_diffuse_warmth': settings.minimum_diffuse_warmth}
    raw = color.get('raw_measurements') or {}
    values = {name: raw.get(name) for name in limits}
    exposure = raw.get('body_highlight_exposure_v90')
    passed = {name: finite(values[name]) and values[name] >= minimum for name, minimum in limits.items()}
    passed['exposure'] = finite(exposure) and exposure_bounds[0] <= exposure <= exposure_bounds[1]
    decision = {'policy_id': RULE, 'provisional': True, 'source_grade': 'Class B', 'candidate_grade': 'Class C',
                'measurements': values, 'thresholds': limits, 'exposure': exposure,
                'allowed_exposure': list(exposure_bounds), 'thresholds_passed': passed, 'applied': False}
    analysis['class_c_appearance_promotion'] = decision
    if not all(passed.values()):
        return None

    from src.inference.anatomical_resolution import assess_physical_rejection
    if assess_physical_rejection(analysis, grading_policy, source=source, fish_id=observation.track_id)['automatic_rejection']:
        return None
    decision['applied'] = True
    contrast, yellow, warmth = values.values()
    explanation = (f'Class C appearance rule promoted Model 2 Class B. Owned Body brightness contrast '
                   f'{contrast:.1%}, yellow coverage {yellow:.1%}, and diffuse warmth {warmth:.3f} '
                   f'passed the configured thresholds at diffuse exposure {exposure:.3f}.')
    code = 'GR_CLASS_C_BODY_APPEARANCE'
    analysis.update(final_grade='Class C', ai_final_grade='Class C', final_score=None, final_support=None,
                    verdict_status='AUTO_GRADED', verdict_reason_code=code, reason_codes=[code],
                    verdict_reason_text=explanation, verdict_source='Provisional Body Appearance Rule',
                    grading_evidence_mode=RULE, override={'applied': True, 'source': RULE, 'reason': explanation})
    analysis['explanation'] = [*(analysis.get('explanation') or ()), explanation]
    analysis['feature_fusion'] = {**(analysis.get('feature_fusion') or {}),
                                  'final_grade': 'Class C', 'final_support': None, 'contributions_applied': [RULE]}
    supersede_supporting_decision(analysis, RULE)
    report = analysis['supporting_feature_fusion']
    report.update(reason=RULE, experimental=True, changed_classification=True)
    for name in ('model2', 'color'):
        report['components'][name].update(used_in_final_decision=True, decision_rule=RULE, exclusion_reason=None,
            actual_influence={'used': True, 'changed_classification': name == 'color', 'grade_without_feature': 'Class B'})
    return replace(observation, quality='Class C', quality_confidence=None, analysis=analysis)
