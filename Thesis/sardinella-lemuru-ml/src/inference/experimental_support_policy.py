"""Directional, provisional support for the approved A/B/C criteria."""

from math import isfinite, sqrt

from src.inference.grading_policy import GRADE_NAMES
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD


POLICY_ID = 'provisional_tamban_attributes_v2'


def signal(value, low, high):
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not isfinite(value):
        return None
    return max(0., min(1., (value-low)/(high-low)))


def yellow_signal(raw):
    exposure = raw.get('exposure_reference_v90', raw.get('value_p90', raw.get('mean_value')))
    if exposure is None or not .12 <= exposure <= 1. or (raw.get('specular_ratio_proxy') or 0.) > .30:
        return None
    return signal(raw.get('yellow_ratio_proxy'), .07, .26)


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


def provisional_evidence(measured, analysis, active_features, size_references=None):
    """Emit bounded support, scoped attributes and mismatches for review."""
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
    yellow = yellow_signal(raw_color) if color['measurement_reliable'] else None
    wide = width_signal(measured['size'], size_references)
    complete_size = measured['size']['measurement_method'] != VISIBLE_TORSO_METHOD
    class_c_attributes = (complete_size and 'size' in active_features and 'color' in active_features
                          and yellow is not None and wide is not None and yellow >= .5 and wide >= .5)
    rows = {}

    def record(name, values, strength, attributes, reason):
        rows[name] = {'experimental_policy': POLICY_ID, 'measurement_reliability': strength,
                      'provisional_attributes': attributes, 'experimental_reason': reason,
                      'provisional_class_evidence': dict(zip(GRADE_NAMES, (*values, 0.))) if values else {}}

    record('size', (.60-.14*wide, .61-.08*wide, .52+.43*wide) if wide is not None and class_c_attributes
           else (.67-.17*wide, .67-.10*wide, .35) if wide is not None else None,
           .83 if measured['size']['measurement_method'].startswith('whole_fish_') else .74, {'wide_proportion': wide},
           'scoped_proportion_support' if wide is not None else 'size_scope_requires_separate_validation')
    rows['size']['size_reference_id'] = (size_references or {}).get('reference_id')
    rows['size']['reference_protocol'] = measured['size']['measurement_method']
    rows['size']['partial_size_cannot_establish_whole_body_broadness'] = not complete_size
    brown = signal(raw_color.get('brown_ratio_proxy'), .12, .55)
    dark = signal(raw_color.get('dark_patch_ratio_proxy'), .12, .50)
    clean_color = 1.-max(yellow or 0., brown or 0., dark or 0.)
    color_vector = None if yellow is None else (.42+.40*clean_color,
        .48+.48*yellow, .48+.48*yellow if class_c_attributes else .36+.23*yellow)
    uneven = profile.get('regional_yellow_stddev') or 0.
    record('color', color_vector, .73*(1.-.25*min(1., uneven/.30)), {'yellow_coverage_support': yellow, 'brown_coverage_support': brown,
                                     'dark_coverage_support': dark},
           'owned_hsv_proxy_support' if color_vector else 'owned_color_exposure_or_chromatic_coverage_unavailable')
    crack = measured['crack']
    lines = surface_candidates(analysis, crack.get('measurement_scope')) if crack['measurement_reliable'] else []
    count = len(lines)
    length = sum(line[1] for line in lines)
    area = sum(line[2] for line in lines)
    scope = crack.get('measurement_scope')
    measured_area = ((analysis.get('body_feature_measurements') or {}).get('mask_metadata') or {}).get('feature_foreground_pixels') if scope == 'assigned_body_observation_window' else (analysis.get('whole_fish_feature_measurements') or {}).get('sample_pixel_count')
    relative = length/sqrt(measured_area) if measured_area and measured_area > 0 else None
    severity = signal(relative, .12, .85)
    crack_vector = None
    if 'crack' in active_features and count and severity is not None and severity > 0:
        crack_vector = (.22, .61+.34*severity, .61+.34*severity if class_c_attributes else .53)
    record('crack', crack_vector, .58, {'strong_candidate_count': count, 'strong_skeleton_length_px': length,
           'strong_candidate_area_px': area, 'candidate_mean_width_proxy_px': area/length if length else None,
           'candidate_skeleton_density': relative, 'structural_signal': severity, 'damage_cause_verified': False},
           'native_structural_candidates_provisional' if crack_vector else 'insufficient_specific_native_crack_support')
    texture = measured['texture']['raw_measurements']
    roughness = signal(texture.get('normalized_edge_density_proxy', texture.get('edge_density_proxy')), .06, .23)
    homogeneous = signal(texture.get('normalized_glcm_homogeneity', texture.get('glcm_homogeneity')), .45, .91)
    texture_vector = None
    if roughness is not None and homogeneous is not None and not crack_vector:
        entropy = signal(texture.get('normalized_glcm_entropy', texture.get('glcm_entropy')), 1.5, 6.)
        gradient = signal(texture.get('normalized_gradient_std_proxy', texture.get('gradient_std_proxy')), .02, .22)
        indicators = [value for value in (roughness, 1.-homogeneous, entropy, gradient) if value is not None]
        surface = sum(indicators)/len(indicators)
        texture_vector = (.72-.30*surface, .48+.26*surface, .48+.18*surface)
    record('texture', texture_vector, .45, {'edge_roughness': roughness, 'homogeneity': homogeneous},
           'surface_signal_already_attributed_to_crack' if crack_vector else
           'canonical_texture_supplement' if texture_vector else 'normalized_texture_metrics_unavailable')
    return rows, class_c_attributes
