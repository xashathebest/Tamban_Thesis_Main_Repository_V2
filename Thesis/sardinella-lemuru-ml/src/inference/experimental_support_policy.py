"""Directional, provisional support for the approved A/B/C criteria."""

from dataclasses import replace
from math import atan2, degrees, hypot, isfinite, sqrt

from src.inference.grading_policy import GRADE_NAMES, GR_CONFIDENT, GR_LARGE_CRACK, LARGE_CRACK_RULE
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD


POLICY_ID = 'provisional_tamban_attributes_v3'
CRACK_HYPOTHESIS_ID = 'native_crack_hypothesis_v1'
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


def _finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


def signal(value, low, high):
    if not _finite(value):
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


def _axis(row):
    pair = row.get("endpoints")
    if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(
            isinstance(p, (list, tuple)) and len(p) == 2 and all(_finite(n) for n in p) for p in pair):
        return None
    (x, y), (u, v) = pair
    span = hypot(u-x, v-y)
    if span > 0:
        return (x, y, (u-x)/span, (v-y)/span, span)


def _same_line(axis, other):
    # Require nearly parallel, coincident support, not just overlapping boxes.
    x, y, dx, dy, length = axis
    u, v, du, dv, span = other
    dot = dx*du + dy*dv
    if abs(dot) < .99:
        return False
    start = (u-x)*dx + (v-y)*dy
    end = start + dot*span
    overlap = min(length, max(start, end)) - max(0., min(start, end))
    distance = (u-x)*dy - (v-y)*dx
    return (overlap >= .9*min(length, span) and abs(distance) <= 1.
            and abs(distance + span*(du*dy-dv*dx)) <= 1.)


def _structure_supported(row, meta, fish_id):
    from src.features.crack_structure import METHOD
    proof = row.get("crack_structure") or {}
    return (isinstance(proof, dict) and proof.get("method") == METHOD
            and proof.get("finding") == "split_like" and fish_id is not None
            and proof.get("parent_track_id") == meta.get("parent_track_id") == fish_id
            and meta.get("frame_id") is not None and proof.get("frame_id") == meta["frame_id"]
            and bool(meta.get("frame_pixels_sha256"))
            and proof.get("frame_pixels_sha256") == meta["frame_pixels_sha256"]
            and meta.get("feature_pixels_reliable") is True and meta.get("parent_isolation_reliable") is True
            and not any(meta.get(k) for k in ("feature_mask_blockers", "clipped", "ownership_ambiguous",
                                            "shared_pixels_excluded", "stale_source_frame", "feature_mask_partial_crop"))
            and (meta.get("source_frame_quality") or {}).get("usable") is not False)


def _surface_locations(analysis, scope, *, require_structure=False):
    group = ('body_feature_measurements' if scope == 'assigned_body_observation_window'
             else 'whole_fish_feature_measurements')
    evidence = (analysis.get(group) or {}).get('native_surface_evidence' if group.startswith('body') else 'surface_evidence') or {}
    if not isinstance(evidence, dict) or evidence.get('status') not in (None, 'suspected'):
        return []
    locations = evidence.get('locations')
    if not isinstance(locations, (list, tuple)):
        return []
    meta = (analysis.get(group) or {}).get("mask_metadata") or {}
    retained, seen, axes = [], set(), []
    for row in locations:
        # Preserve source numbering for diagnostics even when a candidate is excluded.
        if (not isinstance(row, dict) or row.get("ownership_validated") is False
                or (require_structure and (scope != "whole_fish_exclusive_native_mask"
                    or not _structure_supported(row, meta, analysis.get("fish_id"))))
                or any(row.get(k) for k in ("ownership_ambiguous", "background", "touches_mask_edge",
                       "specular_highlight", "anatomical_boundary", "shadow", "clipped",
                       "scale_pattern", "fin_boundary", "skeletal_structure", "wrinkle"))
                or any(row.get(k) is not None and row[k] != meta.get(k)
                       for k in ("frame_id", "frame_pixels_sha256"))
                or (row.get("parent_track_id") is not None and row["parent_track_id"] != analysis.get("fish_id"))):
            retained.append(None)
            continue
        box = tuple(row.get(k) for k in ("x", "y", "width", "height"))
        if all(_finite(v) for v in box):
            if box[0] < 0 or box[1] < 0 or min(box[2:]) <= 0:
                retained.append(None)
                continue
            # Two lines can cross the same rectangle. Include their endpoints.
            key = (box, repr(row.get("endpoints")))
            if key in seen:
                retained.append(None)
                continue
            seen.add(key)
        axis = _axis(row)
        if axis is not None:
            if any(_same_line(axis, prev) for prev in axes):
                retained.append(None)
                continue
            axes.append(axis)
        retained.append(row)
    return retained


def surface_candidates(analysis, scope, *, require_structure=False):
    """Strict historical evidence, also used to corroborate score-only holds."""
    strong = []
    for row in _surface_locations(analysis, scope, require_structure=require_structure):
        if not isinstance(row, dict) or row.get('skeleton_status') not in (None, 'estimated_candidate_support'):
            continue
        length = row.get('estimated_length_px') or 0.
        skeleton = row.get('skeleton_length_px') or 0.
        if any(not _finite(row.get(key)) for key in (
                'estimated_length_px', 'skeleton_length_px', 'elongation',
                'original_rgb_support_fraction', 'original_rgb_contrast_255')):
            continue
        if not _finite(row.get('area_px', 0.)):
            continue
        if (length > 0 and .75 <= skeleton/length <= 1.65
                and row['elongation'] >= 6 and .75 <= row['original_rgb_support_fraction'] <= 1
                and 18. <= row['original_rgb_contrast_255'] <= 255.):
            strong.append((length, skeleton, row.get('area_px', 0.)))
    return strong


def _crack_width_reference(size):
    """Use only native measurements already checked for current instance ownership."""
    if not size or size.get('measurement_reliable') is not True:
        return None, None
    raw = size.get('raw_measurements') or {}
    for key in ('body_width_p85_px', 'visible_torso_width_p85_px', 'max_body_width_px',
                'body_region_max_width_px'):
        width = raw.get(key)
        if _finite(width) and width > 0:
            return key, width
    return None, None


def crack_hypothesis(analysis, scope, measured_area, density_bounds, *, size=None, width_fraction=.25,
                     require_structure=False):
    """Score retained native line candidates. This is not a fracture probability."""
    if not _finite(measured_area) or measured_area <= 0:
        return None
    total = weighted = 0.
    count = 0
    width_metric, width = _crack_width_reference(size)
    cutoff = width * width_fraction if width else None
    longest = 0.
    longest_index = None
    largest = {}
    for index, row in enumerate(_surface_locations(analysis, scope, require_structure=require_structure)):
        if not isinstance(row, dict) or row.get('skeleton_status') not in (None, 'estimated_candidate_support'):
            continue
        values = [row.get(key) for key in ('estimated_length_px', 'skeleton_length_px', 'area_px',
                  'elongation', 'original_rgb_support_fraction', 'original_rgb_contrast_255')]
        if any(not _finite(x) or x <= 0 for x in values):
            continue
        length, skeleton, area, elongation, support, contrast = values
        # Retain the native detector's minimum two-sided contrast, geometry
        # and pixel support. Never restore rejected shadows or parallel lines.
        if not (8 <= area <= measured_area and elongation >= 4 and .60 <= support <= 1 and 12 <= contrast <= 255):
            continue
        coherence = min(1., skeleton / length / .75, 1.65 * length / skeleton)
        likeness = (coherence * min(1., elongation / 6.) * min(1., support / .75)
                    * min(1., contrast / 18.))
        # A branched skeleton can be much longer than the visible line.
        extent = min(length, skeleton)
        if extent > longest:
            longest, longest_index = extent, index
            axis = _axis(row)
            largest = dict(orientation_deg=degrees(atan2(axis[3], axis[2])) % 180 if axis else None,
                           branch_pixel_count=row.get("branch_pixel_count"),
                           skeleton_to_span=skeleton/length,
                           line_geometry_consistent=.75 <= skeleton/length <= 1.65,
                           median_width_px=row.get("median_width_px"),
                           location={k: row[k] for k in ("x","y","width","height") if k in row},
                           estimated_line_width_px=area/skeleton,
                           relative_line_width=area/skeleton/width if width else None,
                           local_area_fraction=area/measured_area,
                           location_scope=scope, candidate_confidence=row.get("confidence"))
            if row.get("crack_structure"):
                largest["crack_structure"] = row["crack_structure"]
        total += extent
        weighted += extent * likeness
        count += 1
    if not weighted:
        return None
    low, high = density_bounds
    density = weighted / sqrt(measured_area)
    # The old onset becomes a ramp. Even short lines can contribute, in
    # proportion to their measured extent and the quality of their support.
    score = min(weighted / total, density / low) if low > 0 else weighted / total
    return dict(method=CRACK_HYPOTHESIS_ID, candidate_count=count,
                largest_candidate_number=longest_index + 1, largest_span_px=longest, **largest,
                width_metric=width_metric, reference_width_px=width,
                span_width_fraction=longest / width if width else None,
                class_b_width_fraction=width_fraction, class_b_cutoff_px=cutoff,
                meets_class_b_size=longest >= cutoff if cutoff is not None else None,
                capped_extent_px=total, weighted_extent_px=weighted, sample_area_px=measured_area,
                weighted_density=density, extent_weighted_likeness=weighted / total,
                hypothesis_score=score, severity_support=min(1., density / high),
                reliability=.58 * score, damage_cause_verified=False)


def apply_large_crack_limit(observation, analysis, policy, source):
    """Limit a supported A to B using one current, owned candidate. Never score a rejection."""
    report = analysis['supporting_feature_fusion']
    crack = report['components']['crack']
    h = crack.get('crack_hypothesis') or {}
    if (observation.quality != 'Class A' or not crack['eligible'] or h.get('meets_class_b_size') is not True
            or (report['configuration'].get('require_crack_structure') and h.get('line_geometry_consistent') is not True)
            or set(analysis.get('reason_codes') or ()) != {GR_CONFIDENT}
            or 'Class B' in report['restricted_grades']
            or source.get('frame_id') is None or report['feature_observation_frame_id'] != source['frame_id']
            or (analysis.get('temporal_stability') or {}).get('ready') is False
            or (analysis.get('head_integrity') or {}).get('state') not in (None, 'PRESENT')
            or (analysis.get('anatomical_verification') or {}).get('automatic_rejection')):
        return None
    from src.inference.anatomical_resolution import assess_physical_rejection
    from src.inference.inspection_evidence import supersede_supporting_decision
    if assess_physical_rejection(analysis, policy, source=source, fish_id=observation.track_id)['automatic_rejection']:
        return None

    explanation = (f"Experimental crack rule changed Class A to Class B. Candidate #{h['largest_candidate_number']} "
                   f"spans {h['largest_span_px']:.2f} px, or {h['span_width_fraction']:.2%} of the "
                   f"{h['reference_width_px']:.2f} px width. The cutoff is {h['class_b_width_fraction']:.2%} "
                   f"({h['class_b_cutoff_px']:.2f} px). Damage cause is unverified. Review the candidate.")
    analysis.update(final_grade='Class B', ai_final_grade='Class B', final_support=None, final_score=None,
                    verdict_status='AUTO_GRADED', verdict_reason_code=GR_LARGE_CRACK, reason_codes=[GR_LARGE_CRACK],
                    verdict_source='Experimental crack size rule', verdict_reason_text=explanation,
                    grading_evidence_mode=LARGE_CRACK_RULE,
                    override={'applied': True, 'source': LARGE_CRACK_RULE, 'reason': explanation})
    analysis['explanation'] = [*(analysis.get('explanation') or ()), explanation]
    analysis['feature_fusion'] = {**(analysis.get('feature_fusion') or {}), 'final_grade': 'Class B',
                                  'final_support': None, 'contributions_applied': [LARGE_CRACK_RULE]}
    supersede_supporting_decision(analysis, LARGE_CRACK_RULE)
    report = analysis['supporting_feature_fusion']
    report.update(reason=LARGE_CRACK_RULE, experimental=True, changed_classification=True)
    for name, entry in report['components'].items():
        if name in ('model2', 'crack'):
            entry.update(used_in_final_decision=True, decision_rule=LARGE_CRACK_RULE, exclusion_reason=None,
                         actual_influence={'used': True, 'changed_classification': name == 'crack',
                                           'grade_without_feature': 'Class A' if name == 'crack' else 'Ungraded'})
        elif entry['eligible']:
            entry['exclusion_reason'] = 'large_crack_limit_supersedes_weighted_score'
    return replace(observation, quality='Class B', quality_confidence=None, analysis=analysis)


def provisional_evidence(measured, analysis, active_features, size_references=None, thresholds=None,
                         *, allow_body_highlights=False, extended_appearance=False, crack_class_b_width_fraction=.25,
                         require_crack_structure=False):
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
    diffuse = profile.get("diffuse_interior") or {}
    if diffuse and extended_appearance:
        # V2 is a provisional proxy only. A shadow cannot demonstrate spoilage.
        yellow = signal(diffuse.get("yellow_fraction"), *limits["yellow_fraction"]) if diffuse.get("reliable") else None
        raw_color["brown_ratio_proxy"] = diffuse.get("brown_fraction") if diffuse.get("reliable") else None
        raw_color.pop("dark_patch_ratio_proxy", None)
        raw_color.pop("discoloration_coverage_proxy", None)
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
    discoloration = raw_color.get('discoloration_coverage_proxy') if extended_appearance else None
    clean_color = 1.-max(yellow or 0., brown or 0., dark or 0., signal(discoloration, 0., 1.) or 0.)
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
    if extended_appearance:
        rows['color']['provisional_attributes'].update(
            exposure_v90=exposure, mean_saturation=profile.get('mean_relative_saturation', raw_color.get('mean_saturation')),
            discoloration_coverage=discoloration, specular_fraction=raw_color.get('specular_ratio_proxy'))
    crack = measured['crack']
    lines = surface_candidates(analysis, crack.get('measurement_scope'),
                               require_structure=require_crack_structure) if crack['measurement_reliable'] else []
    count = len(lines)
    length = sum(line[1] for line in lines)
    area = sum(line[2] for line in lines)
    scope = crack.get('measurement_scope')
    measured_area = ((analysis.get('body_feature_measurements') or {}).get('mask_metadata') or {}).get('feature_foreground_pixels') if scope == 'assigned_body_observation_window' else (analysis.get('whole_fish_feature_measurements') or {}).get('sample_pixel_count')
    relative = length/sqrt(measured_area) if _finite(measured_area) and measured_area > 0 else None
    severity = signal(relative, *limits['crack_density'])
    hypothesis = None
    if extended_appearance and 'crack' in active_features and crack['measurement_reliable']:
        hypothesis = crack_hypothesis(analysis, scope, measured_area, limits['crack_density'],
                                      size=measured['size'], width_fraction=crack_class_b_width_fraction,
                                      require_structure=require_crack_structure)
    # Only the original strict structural_signal can independently support
    # recovery of a score-only hold. A weak hypothesis can adjust grade support.
    strength = hypothesis['severity_support'] if hypothesis else (None if extended_appearance else severity)
    crack_vector = None
    if 'crack' in active_features and strength is not None and strength > 0:
        crack_vector = (.22, .61+.34*strength, .61+.34*strength if wide_and_yellow else .53)
    record('crack', crack_vector, hypothesis['reliability'] if hypothesis else .58, {
           'strong_candidate_count': count, 'strong_skeleton_length_px': length,
           'strong_candidate_area_px': area, 'candidate_mean_width_proxy_px': area/length if length else None,
           'candidate_skeleton_density': relative, 'structural_signal': severity, 'damage_cause_verified': False},
           'provisional_native_crack_hypothesis' if hypothesis else
           'native_structural_candidates_provisional' if crack_vector else 'insufficient_specific_native_crack_support')
    if hypothesis:
        rows['crack']['crack_hypothesis'] = hypothesis
    texture = measured['texture']['raw_measurements']
    roughness = signal(texture.get('normalized_edge_density_proxy', texture.get('edge_density_proxy')), *limits['texture_edge_density'])
    homogeneous = signal(texture.get('normalized_glcm_homogeneity', texture.get('glcm_homogeneity')), *limits['texture_homogeneity'])
    texture_vector = None
    contrast = texture.get('normalized_glcm_contrast', texture.get('glcm_contrast'))
    energy = texture.get('glcm_energy')
    latest = (analysis.get("frame_quality") or {}).get("latest") or {}
    texture_blocked = (latest.get("usable") is False or any(latest.get(k) is True for k in (
        "blurred", "out_of_focus", "severe_compression", "insufficient_resolution", "overexposed"))
        or bool(set(latest.get("reasons") or ()) & {"low_sharpness", "insufficient_sharpness", "motion_blur"})
        or (diffuse and not diffuse.get("reliable")))
    if not texture_blocked and roughness is not None and homogeneous is not None and (not crack_vector or hypothesis):
        entropy = signal(texture.get('normalized_glcm_entropy', texture.get('glcm_entropy')), *limits['texture_entropy'])
        gradient = signal(texture.get('normalized_gradient_std_proxy', texture.get('gradient_std_proxy')), *limits['texture_gradient'])
        indicators = [value for value in (roughness, 1.-homogeneous, entropy, gradient) if value is not None]
        if extended_appearance:
            # Unitless GLCM contrast at the existing 16 gray levels and non-uniformity.
            from src.features.texture import TextureSettings
            c = signal(contrast, 0., float((TextureSettings().glcm_levels - 1)**2))
            uniformity = signal(energy, 0., 1.)
            if c is not None:
                indicators.append(sqrt(c))
            if uniformity is not None:
                indicators.append(1.-uniformity)
        surface = sum(indicators)/len(indicators)
        texture_vector = (.72-.30*surface, .48+.26*surface, .48+.18*surface)
    record('texture', texture_vector, .45, {'edge_roughness': roughness, 'homogeneity': homogeneous},
           'texture_capture_quality_unreliable' if texture_blocked else
           'surface_signal_already_attributed_to_crack' if crack_vector and not hypothesis else
           'canonical_texture_supplement' if texture_vector else 'normalized_texture_metrics_unavailable')
    if extended_appearance:
        rows['texture']['provisional_attributes'].update(contrast=contrast, uniformity=energy,
            entropy=texture.get('normalized_glcm_entropy', texture.get('glcm_entropy')))
    return rows, class_c_attributes
