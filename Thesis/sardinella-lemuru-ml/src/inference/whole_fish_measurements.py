"""Descriptive measurements of one exclusive native MobileSAM silhouette.

No Model 2 region or final grade selects these pixels. Methods are distinct
from Body protocols: their calibrations cannot approve whole-fish values.
"""
from time import perf_counter

import cv2
import numpy as np

from src.features.color import ColorSettings, extract_color_features
from src.features.damage import analyze_surface_damage
from src.features.texture import TextureSettings, extract_texture_features
from src.inference.fish_geometry import _aligned_profile
from src.inference.inspection_timing import stage, timed


WHOLE_SCOPE = 'whole_fish_exclusive_native_mask'
WHOLE_METHODS = {'size': 'whole_fish_native_centerline_normals_v2',
                 'color': 'whole_fish_native_hsv_v1',
                 'texture': 'whole_fish_native_masked_texture_v1',
                 'crack': 'whole_fish_native_surface_candidates_v1'}


@timed("silhouette_geometry")
def silhouette_geometry(mask):
    """Tip-to-tip supported centerline and maximum local-normal transect.

    All longitudinal sections participate, including both extremal sections.
    Forks may put their midpoint outside the fish; choose actual foreground
    there, never a detector-box corner or an invented filled-in tail notch.
    Width is the outer span of owned intersections on each local normal, so a
    tail notch or an internal hole cannot truncate the fish's transverse span.
    Those gaps never become sampled foreground pixels.
    """
    profile, columns, _, fitted, transform, _, _ = _aligned_profile(mask.astype(np.uint8))
    diagnostics = {'native_fish_pixels': int(mask.sum()), **profile}
    diagnostics['profile_estimated_length_px'] = diagnostics.pop('fish_length_px')
    if profile['principal_axis_ratio'] < 2 or profile['longitudinal_gap_pixels']:
        return False, diagnostics, {}, 'whole_fish_longitudinal_axis_unresolved'
    aligned = cv2.warpAffine(mask.astype(np.uint8), transform,
                            tuple(reversed(profile['aligned_mask_shape'])), flags=cv2.INTER_NEAREST)
    mapped = fitted @ transform[:, :2].T + transform[:, 2]
    for index, column in enumerate(columns):
        row = int(round(mapped[index, 1]))
        if not 0 <= row < aligned.shape[0] or not aligned[row, column]:
            available = np.flatnonzero(aligned[:, column])
            mapped[index, 1] = available[np.argmin(np.abs(available-mapped[index, 1]))]
    inverse = cv2.invertAffineTransform(transform)
    path = mapped @ inverse[:, :2].T + inverse[:, 2]
    height, width = mask.shape

    def inside(points):
        pixels = np.rint(points).astype(int)
        valid = ((pixels[:, 0] >= 0) & (pixels[:, 0] < width)
                 & (pixels[:, 1] >= 0) & (pixels[:, 1] < height))
        supported = np.zeros(len(points), bool)
        supported[valid] = mask[pixels[valid, 1], pixels[valid, 0]]
        return supported

    # Inverse nearest-neighbor rotation can introduce a subpixel mismatch.
    # Snap only those points to real native support in their immediate vicinity.
    for index in np.flatnonzero(~inside(path)):
        px, py = np.rint(path[index]).astype(int)
        left, top = max(0, px-2), max(0, py-2)
        yy, xx = np.nonzero(mask[top:min(height, py+3), left:min(width, px+3)])
        if not len(xx):
            return False, diagnostics, {}, 'whole_fish_centerline_crosses_missing_pixels'
        options = np.column_stack((xx+left, yy+top))
        path[index] = options[np.argmin(np.linalg.norm(options-path[index], axis=1))]
    length = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum()+1.)
    chord = float(np.linalg.norm(path[-1]-path[0])+1.)
    if length/chord > 1.20 or profile['profile_residual_width_ratio'] > .20:
        return False, diagnostics, {}, 'whole_fish_centerline_not_resolved'
    # Pixel support projection is a display/sampling constraint, not an
    # anatomical tangent estimator. A single snapped corner can otherwise
    # rotate a normal along the entire fish and inflate its apparent width.
    tangents = np.gradient(fitted, axis=0)
    # Preserve the half-pixel grid and last owned intersection, including
    # holes and forked tails. An enclosing slab bounds the search without
    # changing the pixel test. Batch small groups to bound scratch memory.
    indices = np.flatnonzero(np.linalg.norm(tangents, axis=1) > 1e-12)
    directions = tangents[indices] / np.linalg.norm(tangents[indices], axis=1)[:, None]
    normals = np.column_stack((-directions[:, 1], directions[:, 0]))
    widths, axes = [], []
    fractions = (indices/max(1, len(path)-1)).tolist()
    for start in range(0, len(indices), 32):
        points = path[indices[start:start+32]]
        normal = normals[start:start+32]
        # Row 1 of the rigid transform is the transverse unit axis.
        projection = np.abs(normal @ transform[1, :2])
        bound = min(np.hypot(height, width)+1, (aligned.shape[0]+3)/max(1e-9, projection.min()))
        radii = np.arange(0, bound+1, .5)
        endpoints = []
        for sign in (-1, 1):
            x = np.rint(points[:, 0, None]+radii*normal[:, 0, None]*sign).astype(np.int32)
            y = np.rint(points[:, 1, None]+radii*normal[:, 1, None]*sign).astype(np.int32)
            valid = (x >= 0) & (x < width) & (y >= 0) & (y < height)
            valid &= mask[y.clip(0, height-1), x.clip(0, width-1)]
            last = len(radii)-1-np.argmax(valid[:, ::-1], axis=1)
            endpoints.append(np.where(valid.any(axis=1), radii[last], 0.))
        widths.extend((endpoints[0]+endpoints[1]+1.).tolist())
        axes.extend(np.stack([points-normal*endpoints[0][:, None], points+normal*endpoints[1][:, None]], axis=1))
    if not widths or len(widths)/len(path) < .95:
        return False, diagnostics, {}, 'whole_fish_perpendicular_width_unresolved'
    maximum = float(max(widths)); median = float(np.median(widths)); widest = int(np.argmax(widths))
    raw = {**diagnostics, 'fish_length_px': length, 'max_body_width_px': maximum,
        'max_perpendicular_width_px': maximum, 'anatomical_height_to_width_ratio': length/maximum,
        'anatomical_width_to_length_ratio': maximum/length,
        'median_perpendicular_width_px': median, 'median_width_to_length_ratio': median/length,
        'perpendicular_width_profile_cv': float(np.std(widths)/np.mean(widths)),
        'silhouette_area_px': int(mask.sum()), 'silhouette_area_to_length_squared': int(mask.sum())/length**2,
        'width_scope': 'complete_silhouette_including_visible_fins',
        'width_section_count': len(widths), 'pixel_extent_convention': 'pixel_center_span_plus_one',
        'width_span_definition': 'outermost_owned_intersections_on_local_normal; holes_are_not_sampled_pixels',
        'length_method': 'native_supported_centerline_between_longitudinal_silhouette_extrema',
        'width_method': 'maximum_native_smooth_spine_normal_transect',
        'tangent_method': 'width_weighted_cubic_anatomical_spine_before_pixel_support_projection',
        'body_tissue_width_inferred': False}
    selected = np.unique(np.linspace(0, len(path)-1, min(4096, len(path))).astype(int))
    drawing = {'centerline': path[selected].tolist(), 'width_axis': np.asarray(axes[widest]).tolist(),
        'width_tangent_unit': directions[widest].tolist(),
        'width_profile': {'fraction':fractions,'widths_px':widths,'basis':'local_smooth_anatomical_spine_normals'},
        'median_width_px':median,'area_px':int(mask.sum()),'width_scope':'complete_silhouette_including_visible_fins',
        'length_px': length, 'width_px': maximum, 'height_to_width_ratio': length/maximum,
        'width_to_length_ratio': maximum/length}
    return True, raw, drawing, 'whole_fish_endpoint_centerline_and_maximum_perpendicular_width'


def measure_whole_fish(image_bgr, fish_mask, metadata=None, *, plan=None, timings=None):
    metadata = dict(metadata or {})
    result = {'schema_version': 'whole_fish_measurements_v1', 'scope': WHOLE_SCOPE,
        'mask_metadata': metadata, 'native_pixels_modified': False, 'features': {},
        'measurement_validated': False, 'quality_labels_inferred': False, 'damage_cause_validated': False}
    reason = '; '.join(metadata.get('feature_mask_blockers') or []) or metadata.get('reason') or 'exclusive_whole_fish_pixels_unavailable'
    for name, method in WHOLE_METHODS.items():
        result['features'][name] = {'measurement_method': method, 'measurement_scope': WHOLE_SCOPE,
            'measurement_reliable': False, 'measurement_reason': reason, 'raw_measurements': {}}
    if (not isinstance(image_bgr, np.ndarray) or image_bgr.ndim != 3
            or not isinstance(fish_mask, np.ndarray) or fish_mask.dtype != bool
            or fish_mask.shape != image_bgr.shape[:2] or not fish_mask.any()
            or metadata.get('feature_pixels_reliable') is not True
            or metadata.get('stale_source_frame') or metadata.get('feature_mask_blockers')):
        return result
    x, y, width, height = cv2.boundingRect(fish_mask.astype(np.uint8))
    native = np.pad(fish_mask[y:y+height, x:x+width], 2)
    rgb = np.pad(image_bgr[y:y+height, x:x+width, ::-1], ((2, 2), (2, 2), (0, 0)))
    result.update(sample_pixel_count=int(native.sum()), offset_to_frame=[x-2, y-2])
    count, _, stats, _ = cv2.connectedComponentsWithStats(native.astype(np.uint8), 8)
    complete = (not metadata.get('feature_mask_partial_crop') and not metadata.get('clipped')
                and not metadata.get('shared_pixels_excluded') and metadata.get('full_fish_measurements_allowed') is not False)
    size_reason = 'complete_anatomical_extent_unavailable_clipped_or_ownership_pixels_excluded'
    secondary_fraction = (int(native.sum())-int(stats[1:, cv2.CC_STAT_AREA].max()))/int(native.sum())
    result['component_count'] = count-1
    result['secondary_component_fraction'] = secondary_fraction
    if complete and secondary_fraction <= .02 and native.sum() >= 128:
        try:
            ok, raw, drawing, size_reason = silhouette_geometry(native)
            result['features']['size'].update(measurement_reliable=ok, raw_measurements=raw)
            if ok:
                result['geometry_visualization'] = drawing
        except (ValueError, cv2.error, np.linalg.LinAlgError):
            size_reason = 'whole_fish_geometry_processing_failed'
    elif complete:
        size_reason = 'whole_fish_silhouette_fragmented_or_too_small'
    result['features']['size']['measurement_reason'] = size_reason
    # Each surface producer runs independently: unresolved endpoints cannot
    # suppress brightness, native texture, or local surface observations.
    for name, extract in (
        ('color', lambda: extract_color_features(rgb, native, ColorSettings(), summary_only=True)),
        ('texture', lambda: extract_texture_features(rgb, native, TextureSettings())),
        # A whole-fish extent must not turn a local crack into a mandatory
        # 5%-of-fish-length line. Keep bounded native-resolution candidates;
        # original-RGB, boundary, shape and repeated-texture gates still apply.
        ('crack', lambda: analyze_surface_damage(rgb, native, mask_source=WHOLE_SCOPE,
            minimum_candidate_length_px=max(12., min(32., float(np.hypot(*native.shape))*.01)))),
    ):
        feature = result['features'][name]
        if plan and not plan['research'] and (name not in plan['families'] or name == 'texture'):
            feature['measurement_reason'] = 'native_diagnostic_not_required_by_active_policy'
            continue
        try:
            started = perf_counter()
            with stage("native_" + name):
                values = extract()
            if timings is not None:
                timings["native_" + name + "_ms"] = round((perf_counter()-started)*1000, 3)
            if name == 'crack':
                result['surface_evidence'] = {k: v for k, v in values.items() if k != 'overlay_mask'}
                length = result['features']['size']['raw_measurements'].get('fish_length_px') if result['features']['size']['measurement_reliable'] else None
                extent = 0. if values['status'] == 'not_detected' else values.get('estimated_length_px')
                raw = {'candidate_count': len(values['locations']), 'candidate_length_px': extent,
                    'candidate_length_to_fish_length': extent/length if extent is not None and length else None,
                    'candidate_area_to_fish_area': sum(v.get('area_px', 0) for v in values['locations'])/int(native.sum())}
                ok = values['status'] in {'suspected', 'not_detected'}
                feature.update(surface_status=values['status'], damage_cause_validated=False)
                reason = 'whole_visible_surface_boundary_and_texture_filtered_candidates' if ok else values.get('reason', 'insufficient_surface_interior')
            else:
                raw = {k: float(v) if isinstance(v, np.floating) else v for k, v in values.items()
                       if isinstance(v, (int, float, np.integer, np.floating))}
                raw = {k: v if np.isfinite(v) else None for k, v in raw.items()}
                if name == 'color':
                    raw['mean_hue_deg'] = raw.pop('circular_mean_hue_deg', None)
                    ok, reason = True, 'all_exclusive_native_fish_pixels_hsv'
                else:
                    ok = raw.get('glcm_valid_pair_count', 0) > 0 and raw.get('lbp_valid_pixel_count', 0) > 0
                    reason = 'whole_fish_native_owned_pairs_and_neighborhoods' if ok else 'insufficient_owned_texture_neighborhoods'
            feature.update(measurement_reliable=bool(ok), raw_measurements=raw, measurement_reason=reason)
        except Exception as error:
            feature.update(measurement_reason=f'whole_fish_{name}_processing_failed', error={'type': type(error).__name__, 'message': str(error)})
    try:
        from src.inference.whole_fish_normalization import normalize_whole_fish
        normalized_families = None if not plan or plan['research'] else set(plan['families']) - {'crack'}
        started = perf_counter()
        result['calibration_features'], result['normalization'] = timed("feature_normalization")(normalize_whole_fish)(
            rgb,native,result['features'], families=normalized_families)
        if timings is not None:
            timings["feature_normalization_ms"] = round((perf_counter()-started)*1000, 3)
        result['normalization']['visibility_scope'] = 'complete' if complete else 'visible_partial'
    except Exception as error:
        result['normalization'] = {'status':'unavailable','reason':'whole_fish_normalization_failed',
            'error_type':type(error).__name__}
    return result


def publish_whole_fish_visualizations(measured, bounds, frame_id, parent_id, *, image_bgr, fish_mask):
    """Publish exact sampled pixels and native coordinates with source gates."""
    from copy import deepcopy
    from src.inference.feature_pixels import fish_pixel_evidence
    metadata = measured.get('mask_metadata') or {}
    if (frame_id is None or metadata.get('frame_id') != frame_id or metadata.get('parent_track_id') != parent_id
            or metadata.get('feature_pixels_reliable') is not True or metadata.get('feature_mask_blockers')
            or metadata.get('stale_source_frame') or metadata.get('native_pixels_modified') is not False):
        return {}
    shared = {'frame_id': frame_id, 'parent_track_id': parent_id, 'coordinate_space': 'original_frame',
        'scope': WHOLE_SCOPE, 'feature_pixels_reliable': True, 'ownership_manually_verified': False,
        'crop_bounds': [bounds.x1, bounds.y1, bounds.x2, bounds.y2]}
    shape = metadata.get('native_frame_shape')
    if shape:
        shared.update(frame_height_px=shape[0], frame_width_px=shape[1])
    pixels = fish_pixel_evidence(image_bgr, fish_mask, bounds)
    output = {'whole_fish_mask_overlay': {**shared, **pixels}}
    output['whole_fish_mask_overlay']['interpretation'] = 'Exact whole-fish HSV sample; color proxies are descriptive, not verified damage or freshness.'
    dx, dy = measured.get('offset_to_frame', [0, 0])
    dx += bounds.x1; dy += bounds.y1
    def points(values): return [[x+dx, y+dy] for x, y in values]
    geometry = deepcopy(measured.get('geometry_visualization'))
    if geometry:
        for key in ('centerline', 'width_axis'): geometry[key] = points(geometry[key])
        output['whole_fish_geometry_overlay'] = {**geometry, **shared}
    surface = deepcopy(measured.get('surface_evidence'))
    if surface:
        for location in surface.get('locations', []):
            location['x'] += dx; location['y'] += dy
            for key in ('endpoints', 'skeleton_points'):
                if key in location: location[key] = points(location[key])
            if 'contours' in location: location['contours'] = [points(p) for p in location['contours']]
            if 'support_runs' in location:
                location['support_runs'] = [[y+dy, left+dx, right+dx] for y, left, right in location['support_runs']]
        output['whole_fish_surface_damage'] = {**surface, **shared}
    return output


def analyze_whole_fish_context(frame, mask_context, parent_id, *, context_reasons=(), frame_quality=None, plan=None, timings=None):
    """Shared entry point for normal grading and detector-only observations."""
    import hashlib
    from src.inference.preprocessing import CropBounds
    bounds = CropBounds(0,0,frame.shape[1],frame.shape[0])
    if not mask_context.is_for_frame(frame):
        context_reasons = [*context_reasons, 'source_mask_context_frame_mismatch']
    try:
        mask, metadata = mask_context.whole_fish_feature_mask(parent_id,bounds) if not context_reasons else (None,{})
    except Exception as error:
        mask, metadata = None, {'feature_mask_blockers':['whole_fish_mask_processing_failed'],
            'error':{'type':type(error).__name__,'message':str(error)}}
    metadata = {**metadata, 'frame_id':mask_context.frame_id, 'parent_track_id':parent_id,
        'native_frame_shape':list(frame.shape[:2]),
        'frame_pixels_sha256':hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest(),
        'context_reliability_reasons':list(context_reasons),
        'feature_mask_blockers':list(metadata.get('feature_mask_blockers') or [])+list(context_reasons),
        'measurement_scope':WHOLE_SCOPE, 'source_frame_quality':dict(frame_quality or {})}
    try:
        measured = measure_whole_fish(frame,mask,metadata, plan=plan, timings=timings)
        overlays = (publish_whole_fish_visualizations(measured,bounds,mask_context.frame_id,parent_id,
            image_bgr=frame,fish_mask=mask) if not plan or plan['diagnostic_overlays'] else {})
    except Exception as error:
        metadata['feature_mask_blockers'] = ['whole_fish_measurement_processing_failed']
        measured = measure_whole_fish(frame,None,metadata)
        measured['error'] = {'type':type(error).__name__,'message':str(error)}
        overlays = {}
    return {'primary_feature_scope':WHOLE_SCOPE, 'whole_fish_feature_measurements':measured, **overlays}
