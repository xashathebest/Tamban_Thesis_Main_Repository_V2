"""Explicitly provisional support for Analyze Media; never validation approval.

This stage consumes current fish-owned measurements after anatomical and Head
integrity decisions. It can redistribute bounded A/B support toward B/C, never
establish missing anatomy, upgrade a fish, or create/replace Rejected.
"""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import math
import os
from pathlib import Path

from src.inference.grading_policy import GRADE_NAMES


@dataclass(frozen=True)
class DevelopmentFeatureConfig:
    enabled: bool = False
    policy_id: str = 'provisional_features_v1'
    maximum_feature_contribution: float = .03
    maximum_total_contribution: float = .09
    width_normal_max: float = .24
    width_extreme: float = .40
    color_coverage_start: float = .05
    color_coverage_extreme: float = .25
    surface_length_ratio_start: float = .02
    surface_length_ratio_extreme: float = .10

    def __post_init__(self):
        if not isinstance(self.enabled, bool) or not isinstance(self.policy_id, str) or not self.policy_id.strip():
            raise ValueError('Development feature policy requires an explicit boolean and policy ID')
        numeric = {k: v for k, v in asdict(self).items() if k not in {'enabled', 'policy_id'}}
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in numeric.values()):
            raise ValueError('Development limits must be finite numbers')
        if not (0 <= self.maximum_feature_contribution <= .03 and 0 <= self.maximum_total_contribution <= .09):
            raise ValueError('Development contributions exceed their software caps')
        for lower, upper in ((self.width_normal_max, self.width_extreme),
                             (self.color_coverage_start, self.color_coverage_extreme),
                             (self.surface_length_ratio_start, self.surface_length_ratio_extreme)):
            if not 0 <= lower < upper <= 1:
                raise ValueError('Development reference limits must be ordered within [0, 1]')


def load_development_feature_config(path=None):
    import yaml
    target = Path(path) if path else Path(__file__).resolve().parents[2] / 'configs/development_feature_support.yaml'
    payload = yaml.safe_load(target.read_text(encoding='utf-8')) if target.exists() else {}
    if not isinstance(payload, dict):
        raise ValueError('Development policy must be a mapping')
    config = DevelopmentFeatureConfig(**payload)
    override = os.getenv('FISH_DEVELOPMENT_FEATURE_SUPPORT')
    if override is not None:
        if override not in {'0', '1'}:
            raise ValueError('FISH_DEVELOPMENT_FEATURE_SUPPORT must be 0 or 1')
        config = replace(config, enabled=override == '1')
    return config


def _finite(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _owned(metadata, identity):
    return (isinstance(metadata, dict) and metadata.get('parent_track_id') == identity
            and metadata.get('feature_pixels_reliable') is True
            and metadata.get('native_pixels_modified') is False
            and not metadata.get('feature_mask_blockers') and not metadata.get('stale_source_frame')
            and metadata.get('source') == 'mobilesam_exclusive_native_feature_pixels')


def apply_development_features(observation, damage, metadata, config, policy, *, minimum_body_class_c_evidence=.25):
    """Return a fresh observation, preserving source data and per-feature reasons."""
    if not config.enabled:
        return observation
    if (observation.analysis.get('feature_fusion') or {}).get('development_support'):
        return observation
    analysis = deepcopy(observation.analysis)
    scores = dict(analysis.get('weighted_scores') or {})
    original_grade = observation.quality or 'Ungraded'
    report = {'mode': 'provisional_development', 'calibration_validated': False,
        'policy_id': config.policy_id, 'threshold_configuration': asdict(config),
        'minimum_independent_body_c_evidence': minimum_body_class_c_evidence,
        'original_grade': original_grade, 'original_support': observation.quality_confidence,
        'original_scores': scores.copy(), 'contribution_applied': False, 'total_score_shift': 0.,
        'final_grade': original_grade, 'final_support': observation.quality_confidence,
        'features': {name: {'measurement': None, 'requested_shift': 0., 'applied_shift': 0.,
                            'reason': 'not_evaluated', 'calibration_validated': False}
                     for name in ('color', 'width', 'surface')}, 'reason': 'not_evaluated'}

    def finish(reason):
        report['reason'] = reason
        for feature in report['features'].values():
            if feature['reason'] == 'not_evaluated':
                feature['reason'] = reason
        analysis.setdefault('feature_fusion', {})['development_support'] = report
        return replace(observation, analysis=analysis)

    # This stage follows the existing full decision, including Head integrity.
    if original_grade not in {'Class A', 'Class B', 'Class C'}:
        return finish('baseline_rejected_or_ungraded_preserved')
    if analysis.get('override') or (analysis.get('head_integrity') or {}).get('grade_effect') in {'reject', 'withhold'}:
        return finish('existing_integrity_or_override_safeguard')
    if not _owned(metadata, observation.track_id):
        return finish('current_exclusive_fish_pixels_unavailable')
    if metadata.get('feature_mask_partial_crop'):
        return finish('whole_fish_crop_incomplete')
    if any(not _finite(scores.get(grade)) or scores[grade] < 0 for grade in GRADE_NAMES) or sum(scores.values()) <= 0:
        return finish('invalid_original_support')

    fusion = analysis.get('feature_fusion') or {}
    geometry = analysis.get('fish_geometry') or {}
    values = geometry if geometry.get('measurement_validated') is True else geometry.get('candidate_measurements') or {}
    color = (analysis.get('color') or {}).get('Body') or {}
    features = report['features']

    def request(name, value, lower, upper, reliable, reason, target):
        item = features[name]
        item.update(measurement=value, reference_start=lower, reference_extreme=upper, target=target)
        if not reliable or not _finite(value):
            item['reason'] = reason
            return
        amount = min(1., max(0., (value-lower)/(upper-lower))) * config.maximum_feature_contribution
        item.update(requested_shift=amount, reason='provisional_support_requested' if amount > 0 else 'within_provisional_reference')

    color_measurement = None
    chromatic = [color.get(k) for k in ('yellow_ratio_proxy', 'brown_ratio_proxy')]
    if all(_finite(v) and 0 <= v <= 1 for v in chromatic):
        # Union cannot be reconstructed from summaries. Max avoids adding
        # overlapping yellow/brown pixels twice. Dark exposure alone is unused.
        color_measurement = max(chromatic)
    request('color', color_measurement, config.color_coverage_start, config.color_coverage_extreme,
        color.get('status') == 'measured' and color.get('foreground_only') is True
        and _owned(color.get('mask_metadata'), observation.track_id)
        and not (fusion.get('color') or {}).get('contribution_applied'),
        'body_color_unreliable_or_already_scored', 'Class B')
    allowed = {'experimental_mask_requires_ownership_validation', 'overlapping_parent_fish'}
    width_valid = (not set(geometry.get('reasons') or []) - allowed
        and _finite(values.get('fish_length_px')) and values['fish_length_px'] > 0
        and _finite(values.get('max_body_width_px')) and values['max_body_width_px'] > 0
        and not (fusion.get('geometric') or {}).get('contribution_applied'))
    body_c = ((analysis.get('part_results') or {}).get('Body') or {}).get('grade_evidence') or {}
    width_valid = (width_valid and _finite(minimum_body_class_c_evidence) and 0 < minimum_body_class_c_evidence <= 1
        and _finite(body_c.get('Class C')) and body_c['Class C'] >= minimum_body_class_c_evidence)
    request('width', values.get('anatomical_width_to_length_ratio'), config.width_normal_max, config.width_extreme,
        width_valid, 'geometry_unreliable_already_scored_or_no_independent_body_c', 'Class C')
    length = values.get('fish_length_px')
    line = damage.get('estimated_length_px')
    surface_ratio = line/length if _finite(line) and _finite(length) and length > 0 else None
    request('surface', surface_ratio, config.surface_length_ratio_start, config.surface_length_ratio_extreme,
        damage.get('status') == 'suspected' and _owned(damage.get('mask_metadata'), observation.track_id)
        and bool(damage.get('locations')) and not (fusion.get('structural') or {}).get('used_for_grading')
        and not set(geometry.get('reasons') or []) - allowed,
        'surface_unreliable_unavailable_or_already_scored', 'Class C')

    total = sum(scores.values())
    combined = {grade: scores[grade]/total for grade in GRADE_NAMES}
    restricted = set((fusion.get('eligibility') or {}).get('restricted_grades') or [])
    remaining = config.maximum_total_contribution
    for name, feature in features.items():
        target = feature['target']
        if target in restricted:
            feature['reason'] = 'existing_grade_eligibility_restriction'
            continue
        donors = ('Class A',) if target == 'Class B' else ('Class A', 'Class B')
        donor = sum(combined[g] for g in donors)
        amount = min(feature['requested_shift'], remaining, donor)
        if amount > 0:
            for grade in donors:
                combined[grade] -= amount * combined[grade]/donor
            combined[target] += amount
            remaining -= amount
            feature.update(applied_shift=amount, reason='provisional_support_applied')
    shift = sum(feature['applied_shift'] for feature in features.values())
    if shift <= 0:
        return finish('no_reliable_abnormal_feature_support')
    ranked = sorted((g for g in GRADE_NAMES if g not in restricted), key=lambda g: (-combined[g], GRADE_NAMES.index(g)))
    first, second = ranked[:2]
    if (first == 'Rejected' or combined[first] < policy.final_verdict_threshold
            or combined[first]-combined[second] < policy.minimum_grade_margin
            or GRADE_NAMES.index(first) < GRADE_NAMES.index(original_grade)):
        for feature in features.values():
            if feature['applied_shift']:
                feature.update(applied_shift=0., reason='final_support_margin_or_existing_grade_safeguard')
        report['candidate_scores'] = combined
        return finish('final_support_margin_or_existing_grade_safeguard')

    report.update(contribution_applied=True, total_score_shift=shift, final_grade=first,
        final_support=combined[first], final_scores=combined, changed_classification=first != original_grade,
        reason='provisional_feature_support_applied', score_scale='normalized_support_not_probability')
    explanation = (f'Provisional development features transferred {shift:.4f} normalized support; '
        f'{original_grade} → {first}, final support {combined[first]:.4f}. Thresholds are not independently validated.')
    analysis.update(final_grade=first, final_score=combined[first], final_support=combined[first], weighted_scores=combined,
        provisional_grade=first, provisional_score=combined[first], second_grade=second,
        top_grade=first, top_support=combined[first], second_score=combined[second], second_support=combined[second],
        grade_margin=combined[first]-combined[second],
        verdict_reason_code='GR_PROVISIONAL_FEATURE_SUPPORT', reason_codes=['GR_PROVISIONAL_FEATURE_SUPPORT'],
        verdict_reason_text=explanation)
    analysis['explanation'] = list(analysis.get('explanation') or []) + [explanation]
    analysis['adjustments'] = list(analysis.get('adjustments') or []) + [{'source': 'provisional_development_features', 'applied_score_shift': shift}]
    fusion.update(final_grade=first, final_support=combined[first], final_scores=combined)
    fusion['contributions_applied'] = list(fusion.get('contributions_applied') or []) + [
        'provisional_' + name for name, feature in features.items() if feature['applied_shift'] > 0]
    analysis['feature_fusion'] = fusion
    if features['color']['applied_shift']:
        analysis['color']['Body'].update(grade_adjustment=features['color']['applied_shift'],
            grade_adjustment_reason='provisional_development_color_support')
        analysis.setdefault('supporting_image_measurements', {}).update(used_for_final_grade=True,
            provisional_color_support=deepcopy(features['color']))
    if features['width']['applied_shift']:
        analysis['fish_geometry'].update(used_for_grading=True, grading_mode='provisional_development')
    observation = replace(observation, quality=first, quality_confidence=combined[first],
        quality_votes={g: round(v, 4) for g, v in combined.items()}, analysis=analysis)
    from src.inference.final_verdict import publish
    publish(analysis, first, combined[first])
    return finish(report['reason'])
