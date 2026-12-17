"""Readable export columns from recorded feature evidence; no inference or scoring."""
import json
import math

from src.api.domain import MODEL1_DIRECT_REJECTION

FEATURE_LABELS = {'model2': 'Model 2', 'size': 'Size / H-W', 'crack': 'Crack candidates',
                  'color': 'Color / HSV', 'texture': 'Texture'}
FEATURE_DETAILS = {
    'raw': 'Raw measurements (JSON)', 'calculation': 'Calculation status', 'validation': 'Validation status',
    'configured_weight': 'Configured weight (%)', 'effective_weight': 'Effective weight (%)',
    'applied_weight': 'Applied weight (%)', 'used': 'Used for grading',
    'contribution': 'Actual contribution (JSON; support 0-1)', 'reason': 'Reason / exclusion',
    'method': 'Measurement method', 'scope': 'Measurement scope', 'reliability': 'Measurement reliability factor',
    'eligibility': 'Scoring eligibility', 'evidence': 'Class support (JSON)',
}
# Aliases refer to the selected producer's raw values; they never combine
# measurements from different Body/whole-fish protocols.
FEATURE_METRICS = {
    'size': [('length_px', 'Length (px)', ('body_region_length_px', 'fish_length_px')),
             ('width_px', 'Width (px)', ('body_region_max_width_px', 'max_perpendicular_width_px', 'max_body_width_px')),
             ('height_width_ratio', 'H/W ratio', ('anatomical_height_to_width_ratio', 'body_height_to_width_ratio')),
             ('width_length_ratio', 'W/L ratio', ('anatomical_width_to_length_ratio', 'body_width_to_length_ratio'))],
    'crack': [('candidate_count', 'Candidate count', ('candidate_count',)),
              ('extent_px', 'Candidate extent (px; not confirmed fracture length)', ('candidate_length_px', 'estimated_length_px')),
              ('area_ratio', 'Candidate / sampled area', ('candidate_area_to_body_area', 'candidate_area_to_fish_area'))],
    'color': [(key, title, (key,)) for key, title in [
        ('mean_hue_deg', 'Hue (degrees)'), ('mean_saturation', 'Saturation (0-1)'), ('mean_value', 'Brightness / V (0-1)'),
        ('yellow_ratio_proxy', 'Yellow proxy (0-1)'), ('brown_ratio_proxy', 'Brown proxy (0-1)'),
        ('dark_patch_ratio_proxy', 'Dark proxy (0-1)'),
        ('body_highlight_contrast', 'Body brightness contrast (V99 / diffuse V90 minus 1)'),
        ('body_highlight_yellow_fraction', 'Body yellow fraction outside highlights (0-1)'),
        ('body_highlight_diffuse_warmth', 'Body diffuse red-blue chromaticity (-1 to 1)'),
        ('body_highlight_specular_fraction', 'Body specular highlight fraction (0-1)'),
        ('body_highlight_exposure_v90', 'Body diffuse brightness V90 (0-1)')]],
    'texture': [(key, title, (f'normalized_{key}', key)) for key, title in [
        ('glcm_contrast', 'GLCM contrast'), ('glcm_homogeneity', 'GLCM homogeneity'),
        ('glcm_energy', 'GLCM energy'), ('glcm_entropy', 'GLCM entropy'), ('lbp_entropy', 'LBP entropy'),
        ('edge_density_proxy', 'Edge density proxy')]],
}
FEATURE_EXPORT_FIELDS = {
    f'feature_{name}_{key}': f'{label}: {title}'
    for name, label in FEATURE_LABELS.items()
    for key, title in [*FEATURE_DETAILS.items(), *[(k, title) for k, title, _ in FEATURE_METRICS.get(name, [])]]
}


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _has_values(values):
    return any(_finite(value) for value in values.values())


def feature_export_values(analysis):
    report = analysis.get('supporting_feature_fusion') or {}
    body = analysis.get('body_feature_measurements') or {}
    whole = analysis.get('whole_fish_feature_measurements')
    output = {}
    for name in FEATURE_LABELS:
        component = (report.get('components') or {}).get(name) or {}
        whole_protocol = isinstance(whole, dict) and name != 'model2'
        observed = ((whole if whole_protocol else body).get('features') or {}).get(name) or {}
        body_protocol = str(component.get('measurement_method') or (observed.get('measurement_method') if not component else '') or '').startswith('owned_body_')
        if not body_protocol and not whole_protocol:
            observed = {'size': analysis.get('fish_geometry'), 'color': (analysis.get('color') or {}).get('Body'),
                'texture': (analysis.get('supporting_image_measurements') or {}).get('texture'),
                'crack': analysis.get('surface_damage')}.get(name) or {}
        raw = component.get('raw_measurements')
        if not isinstance(raw, dict):
            raw = observed.get('raw_measurements') if body_protocol or whole_protocol else observed.get('values')
            if not isinstance(raw, dict):
                raw = observed.get('candidate_measurements') or observed if name in {'size', 'color'} else {}
            if name == 'crack' and not body_protocol and not whole_protocol and observed.get('status') in {'suspected', 'not_detected'}:
                raw = {'candidate_count': len(observed.get('locations') or []), 'estimated_length_px': observed.get('estimated_length_px')}
        original = (report.get('original_model2_decision') or {}) if name == 'model2' else {}
        rule = component.get('decision_rule') if component.get('used_in_final_decision') is True else None
        used = bool(rule) or original.get('used') is True or report.get('contribution_applied') is True and component.get('eligible') is True and component.get('used_in_final_decision') is not False
        calculated = bool(raw) and (_has_values(raw) or name == 'model2')
        reliable = component.get('measurement_reliable', observed.get('measurement_reliable', observed.get('status') == 'measured'))
        if name == 'model2':
            calculated = _has_values(component.get('class_evidence') or analysis.get('weighted_scores') or {})
            reliable = component.get('measurement_reliable', calculated)
        validation = component.get('validation_status') or ('validated_for_grading' if component.get('eligible') is True else 'not_validated_for_grading' if calculated else 'unavailable')
        if name == 'model2' and 'observed_regions' in analysis and not {'Head', 'Body'} <= set(analysis['observed_regions']):
            validation = 'essential_anatomy_unavailable'
        configured = component.get('configured_weight', (report.get('configuration') or {}).get('weights', {}).get(name))
        effective = component.get('effective_weight')
        applied = original.get('applied_weight') if original.get('used') else component.get('applied_weight', effective) if used else 0.
        contribution = original.get('actual_weighted_contribution') if original.get('used') else component.get('actual_weighted_contribution', component.get('weighted_contribution', {})) if used else {}
        data = {'raw': json.dumps(raw, ensure_ascii=False, sort_keys=True),
            'calculation': component.get('calculation_status') or ('measured' if calculated and reliable else 'calculated_unreliable' if calculated else 'unavailable'),
            'validation': validation, 'configured_weight': configured*100 if _finite(configured) else '',
            'effective_weight': effective*100 if _finite(effective) else '', 'applied_weight': applied*100 if _finite(applied) else '',
            'used': 'Yes' if used else 'No', 'contribution': json.dumps(contribution or {}, sort_keys=True),
            'reliability': component.get('measurement_reliability', ''),
            'eligibility': ('Yes' if component.get('eligible') else 'No') if component else '',
            'evidence': json.dumps(component.get('class_evidence') or {}, sort_keys=True),
            'reason': rule or component.get('exclusion_reason') or component.get('reason') or observed.get('measurement_reason') or observed.get('reason') or (
                'Excluded from the Model 1 direct verdict' if analysis.get('verdict_source') == MODEL1_DIRECT_REJECTION
                else 'No recorded feature evidence'),
            'method': component.get('measurement_method') or observed.get('measurement_method') or observed.get('method') or '',
            'scope': component.get('measurement_scope') or observed.get('measurement_scope') or ('assigned_body_observation_window' if body_protocol else observed.get('scope')) or ''}
        metrics = raw
        if name == 'color' and component.get('scoring_basis') == 'experimental_unvalidated' and raw.get('owned_color_profile'):
            profile = raw['owned_color_profile']
            metrics = {**raw, 'yellow_ratio_proxy': profile.get('yellow_nonspecular_fraction'),
                       'brown_ratio_proxy': profile.get('brown_nonspecular_fraction'),
                       'dark_patch_ratio_proxy': profile.get('dark_nonspecular_fraction')}
        for key, _, aliases in FEATURE_METRICS.get(name, []):
            data[key] = next((metrics[k] for k in aliases if _finite(metrics.get(k))), '')
        if name == 'crack' and data['extent_px'] == '' and calculated:
            damage = analysis.get('whole_fish_surface_damage' if whole_protocol else 'body_surface_damage' if body_protocol else 'surface_damage') or {}
            if _finite(damage.get('estimated_length_px')):
                data['extent_px'] = damage['estimated_length_px']
        output.update({f'feature_{name}_{key}': value for key, value in data.items()})
    return output
