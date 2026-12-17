"""Directional, provisional support for the approved A/B/C criteria."""

from math import isfinite, sqrt

from src.inference.grading_policy import GRADE_NAMES
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD


POLICY_ID = 'provisional_tamban_attributes_v3'
QUALITY_GRADES = GRADE_NAMES[:3]
DEFAULT_THRESHOLDS = {
    'size_support': (0., 1.),
    'yellow_fraction': (.07, .26),
    'shine_fraction': (.04, .10),
    'body_highlight_contrast': (.216, .29),
    'body_highlight_yellow_fraction': (.34, .51),
    'body_highlight_exposure_v90': (.30, .60),
    'brown_fraction': (.12, .55),
    'dark_fraction': (.12, .50),
    'crack_density': (.12, .85),
    'texture_edge_density': (.06, .23),
    'texture_homogeneity': (.45, .91),
    'texture_entropy': (1.5, 6.),
    'texture_gradient': (.02, .22),
}


def clear_body_vote(analysis, grade, threshold):
    body = ((analysis.get('part_results') or {}).get('Body') or {}).get('grade_evidence') or {}
    support = body.get(grade, 0.)
    return (grade in QUALITY_GRADES and support >= threshold
            and all(score < support for other, score in body.items() if other != grade))


def corroboration_reason(grade, original_grade, analysis, components, policy):
    """Authorize a score-only recovery when the model and owned pixels agree."""
    if original_grade in QUALITY_GRADES:
        return None if grade == original_grade else 'provisional_features_cannot_replace_supported_model_grade'
    parts = analysis.get('part_results') or {}
    head = (parts.get('Head') or {}).get('grade_evidence') or {}
    body = (parts.get('Body') or {}).get('grade_evidence') or {}
    threshold = policy.final_verdict_threshold
    if max(head.get('Rejected', 0.), body.get('Rejected', 0.)) >= threshold:
        return 'required_region_rejection_needs_independent_evidence'
    if not clear_body_vote(analysis, grade, threshold):
        return 'no_clear_body_vote_for_feature_assisted_grade'

    def attribute(family, name):
        component = components[family]
        return (component.get('provisional_attributes') or {}).get(name) if component['eligible'] else None

    yellow = attribute('color', 'yellow_coverage_support')
    crack = attribute('crack', 'structural_signal')
    wide = attribute('size', 'wide_proportion')
    strong_yellow = yellow is not None and yellow >= .5
    strong_crack = crack is not None and crack >= .5
    size = components['size']
    complete_size = (size.get('measurement_scope') in {'complete_anatomical_body', 'whole_fish_exclusive_native_mask'}
                     and size.get('visibility_complete') is not False)
    width_threshold = size.get('wide_support_threshold', .5)
    strong_shine = attribute('color', 'shine_corroborates_class_c') is True
    body_highlights = (components['color'].get('scoring_basis') == 'experimental_unvalidated'
                       and attribute('color', 'body_highlights_corroborate_class_c') is True)
    if grade == 'Class C' and (strong_shine or body_highlights or (
            strong_yellow and complete_size and wide is not None and wide >= width_threshold)):
        return None
    if grade == 'Class B' and (strong_yellow or strong_crack):
        return None
    if grade == 'Class A' and yellow is not None and not strong_yellow and not strong_crack:
        head_support = head.get('Class A', 0.)
        if head_support >= threshold and all(score < head_support for other, score in head.items() if other != 'Class A'):
            return None
    return 'grade_specific_owned_measurement_did_not_corroborate_model'


def signal(value, low, high):
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not isfinite(value):
        return None
    return max(0., min(1., (value-low)/(high-low)))


def yellow_signal(raw, bounds=DEFAULT_THRESHOLDS['yellow_fraction']):
    exposure = raw.get('exposure_reference_v90', raw.get('value_p90', raw.get('mean_value')))
    if exposure is None or not .12 <= exposure <= 1. or (raw.get('specular_ratio_proxy') or 0.) > .30:
        return None
    return signal(raw.get('yellow_ratio_proxy'), *bounds)


def width_signal(component, references=None):
    method, raw = component['measurement_method'], component['raw_measurements']
    if not component['measurement_reliable']:
        return None
    reference = ((references or {}).get('methods') or {}).get(method) or {}
    if (reference.get('independent_acquisition_groups', 0) < 5
            or not isinstance(reference.get('q25'), (int,float))
            or not isinstance(reference.get('q75'), (int,float))
            or reference['q75'] <= reference['q25']):
        return None
    if method == VISIBLE_TORSO_METHOD and component.get('source') != 'central_exclusive_visible_fish_pixels':
        return None  # Unknown truncation cannot match a fixed 20–80% window.
    return signal(raw.get(reference['metric']), reference['q25'], reference['q75'])


def surface_candidates(analysis, scope):
    group = ('body_feature_measurements' if scope == 'assigned_body_observation_window'
             else 'whole_fish_feature_measurements')
    evidence = (analysis.get(group) or {}).get('native_surface_evidence' if group.startswith('body') else 'surface_evidence') or {}
    strong = []
    for row in evidence.get('locations') or []:
        length = row.get('estimated_length_px') or 0.
        skeleton = row.get('skeleton_length_px') or 0.
        if (length > 0 and .75 <= skeleton/length <= 1.65
                and row.get('elongation', 0.) >= 6 and row.get('original_rgb_support_fraction', 0.) >= .75
                and row.get('original_rgb_contrast_255', 0.) >= 18.):
            strong.append((length, skeleton, row.get('area_px', 0.)))
    return strong


def provisional_evidence(measured, analysis, active_features, size_references=None, thresholds=None,
                         *, allow_body_highlights=False):
    """Emit bounded support, scoped attributes and mismatches for review."""
    limits = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    color = measured['color']
    profile = color.get('experimental_color_profile') or {}
    raw_color = dict(color['raw_measurements'])
    if profile:
        raw_color.update(yellow_ratio_proxy=profile['yellow_nonspecular_fraction'],
                         brown_ratio_proxy=profile['brown_nonspecular_fraction'],
                         dark_patch_ratio_proxy=profile['dark_nonspecular_fraction'],
                         specular_ratio_proxy=profile['specular_ratio_proxy'])
    exposure = profile.get('exposure_reference_v90', (color.get('normalization') or {}).get('exposure_reference_v90'))
    if exposure is not None:
        raw_color['exposure_reference_v90'] = exposure
    yellow = yellow_signal(raw_color, limits['yellow_fraction']) if color['measurement_reliable'] else None
    wide = width_signal(measured['size'], size_references)
    width_threshold = sum(limits['size_support']) / 2
    complete_size = measured['size']['measurement_method'] != VISIBLE_TORSO_METHOD
    wide_and_yellow = (complete_size and 'size' in active_features and 'color' in active_features
                       and yellow is not None and wide is not None and yellow >= .5 and wide >= width_threshold)
    shine = (signal(raw_color.get('specular_ratio_proxy'), *limits['shine_fraction'])
             if yellow is not None and color.get('visibility_complete') is True
             and color.get('measurement_scope') == 'whole_fish_exclusive_native_mask' else None)
    strong_shine = 'color' in active_features and shine is not None and shine >= .5
    body_raw = color.get('body_highlights') or {}
    body_exposure = body_raw.get('body_highlight_exposure_v90')
    body_contrast = signal(body_raw.get('body_highlight_contrast'), *limits['body_highlight_contrast'])
    body_yellow = signal(body_raw.get('body_highlight_yellow_fraction'), *limits['body_highlight_yellow_fraction'])
    body_highlights = (allow_body_highlights and 'color' in active_features and yellow is not None
        and body_exposure is not None and limits['body_highlight_exposure_v90'][0] <= body_exposure <= limits['body_highlight_exposure_v90'][1]
        and body_contrast is not None and body_contrast > 0 and body_yellow is not None and body_yellow > 0)
    class_c_attributes = wide_and_yellow or strong_shine or body_highlights
    rows = {}

    def record(name, values, strength, attributes, reason):
        rows[name] = {'experimental_policy': POLICY_ID, 'measurement_reliability': strength,
                      'provisional_attributes': attributes, 'experimental_reason': reason,
                      'provisional_class_evidence': dict(zip(GRADE_NAMES, (*values, 0.))) if values else {}}

    record('size', (.60-.14*wide, .61-.08*wide, .52+.43*wide) if wide is not None and wide_and_yellow
           else (.67-.17*wide, .67-.10*wide, .35) if wide is not None else None,
           .83 if measured['size']['measurement_method'].startswith('whole_fish_') else .74, {'wide_proportion': wide},
           'scoped_proportion_support' if wide is not None else 'size_scope_requires_separate_validation')
    rows['size']['size_reference_id'] = (size_references or {}).get('reference_id')
    rows['size']['wide_support_threshold'] = width_threshold
    rows['size']['reference_protocol'] = measured['size']['measurement_method']
    rows['size']['partial_size_cannot_establish_whole_body_broadness'] = not complete_size
    brown = signal(raw_color.get('brown_ratio_proxy'), *limits['brown_fraction'])
    dark = signal(raw_color.get('dark_patch_ratio_proxy'), *limits['dark_fraction'])
    clean_color = 1.-max(yellow or 0., brown or 0., dark or 0.)
    color_vector = None if yellow is None else (.42+.40*clean_color,
        .48+.48*yellow, .48+.48*yellow if wide_and_yellow else .36+.23*yellow)
    color_reason = 'owned_hsv_proxy_support' if color_vector else 'owned_color_exposure_or_chromatic_coverage_unavailable'
    if strong_shine:
        color_vector = (*color_vector[:2], max(color_vector[2], .50+.50*shine))
        color_reason = 'owned_surface_shine_supports_class_c'
    if body_highlights:
        body_score = .75 + .25 * min(body_contrast, body_yellow)
        if body_score > color_vector[2]:
            color_vector = (*color_vector[:2], body_score)
            color_reason = 'owned_body_highlight_contrast_and_yellow_support_class_c'
    uneven = profile.get('regional_yellow_stddev') or 0.
    record('color', color_vector, .73*(1.-.25*min(1., uneven/.30)), {'yellow_coverage_support': yellow, 'brown_coverage_support': brown,
                                     'dark_coverage_support': dark, 'surface_shine_support': shine,
                                     'shine_corroborates_class_c': strong_shine, 'body_highlight_contrast_support': body_contrast,
                                     'body_highlight_yellow_support': body_yellow, 'body_highlights_corroborate_class_c': body_highlights},
           color_reason)
    crack = measured['crack']
    lines = surface_candidates(analysis, crack.get('measurement_scope')) if crack['measurement_reliable'] else []
    count = len(lines)
    length = sum(line[1] for line in lines)
    area = sum(line[2] for line in lines)
    scope = crack.get('measurement_scope')
    measured_area = ((analysis.get('body_feature_measurements') or {}).get('mask_metadata') or {}).get('feature_foreground_pixels') if scope == 'assigned_body_observation_window' else (analysis.get('whole_fish_feature_measurements') or {}).get('sample_pixel_count')
    relative = length/sqrt(measured_area) if measured_area and measured_area > 0 else None
    severity = signal(relative, *limits['crack_density'])
    crack_vector = None
    if 'crack' in active_features and count and severity is not None and severity > 0:
        crack_vector = (.22, .61+.34*severity, .61+.34*severity if wide_and_yellow else .53)
    record('crack', crack_vector, .58, {'strong_candidate_count': count, 'strong_skeleton_length_px': length,
           'strong_candidate_area_px': area, 'candidate_mean_width_proxy_px': area/length if length else None,
           'candidate_skeleton_density': relative, 'structural_signal': severity, 'damage_cause_verified': False},
           'native_structural_candidates_provisional' if crack_vector else 'insufficient_specific_native_crack_support')
    texture = measured['texture']['raw_measurements']
    roughness = signal(texture.get('normalized_edge_density_proxy', texture.get('edge_density_proxy')), *limits['texture_edge_density'])
    homogeneous = signal(texture.get('normalized_glcm_homogeneity', texture.get('glcm_homogeneity')), *limits['texture_homogeneity'])
    texture_vector = None
    if roughness is not None and homogeneous is not None and not crack_vector:
        entropy = signal(texture.get('normalized_glcm_entropy', texture.get('glcm_entropy')), *limits['texture_entropy'])
        gradient = signal(texture.get('normalized_gradient_std_proxy', texture.get('gradient_std_proxy')), *limits['texture_gradient'])
        indicators = [value for value in (roughness, 1.-homogeneous, entropy, gradient) if value is not None]
        surface = sum(indicators)/len(indicators)
        texture_vector = (.72-.30*surface, .48+.26*surface, .48+.18*surface)
    record('texture', texture_vector, .45, {'edge_roughness': roughness, 'homogeneity': homogeneous},
           'surface_signal_already_attributed_to_crack' if crack_vector else
           'canonical_texture_supplement' if texture_vector else 'normalized_texture_metrics_unavailable')
    return rows, class_c_attributes
