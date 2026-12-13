"""Versioned measurements on an exclusive, assigned Body observation window.

The window is not claimed to be an expert Body-tissue segmentation. Native
shape/color and a fixed-resolution masked surface view have separate scopes.
No anatomical absence, damage cause, quality label or validation is inferred.
"""
import cv2
import numpy as np

from src.features.color import ColorSettings, extract_color_features
from src.features.texture import TextureSettings, extract_texture_features
from src.features.damage import analyze_surface_damage
from src.inference.fish_geometry import _aligned_profile
from src.inference.body_size_geometry import native_body_geometry
from src.inference.body_axis import supported_body_axis

BODY_METHODS = {'size': 'owned_body_parent_axis_native_proportions_v4', 'color': 'owned_body_native_hsv_v3',
                'texture': 'owned_body_128px_masked_texture_v2', 'crack': 'owned_body_native_surface_pattern_v5'}
CANONICAL_LENGTH = 128


def measure_body_window(image_bgr, body_mask, metadata=None):
    metadata = dict(metadata or {})
    result = {'schema_version': 'body_window_measurements_v1', 'scope': 'assigned_body_observation_window',
        'body_tissue_manually_verified': metadata.get('body_region_validated') is True,
        'mask_metadata': metadata, 'features': {}, 'native_pixels_modified': False,
        'quality_labels_inferred': False, 'damage_cause_validated': False}
    for name, method in BODY_METHODS.items():
        result['features'][name] = {'measurement_method': method, 'measurement_reliable': False,
                                   'measurement_reason': 'body_owned_pixels_unavailable', 'raw_measurements': {}}
    if (not isinstance(image_bgr, np.ndarray) or image_bgr.ndim != 3
            or not isinstance(body_mask, np.ndarray) or body_mask.shape != image_bgr.shape[:2]
            or body_mask.dtype != bool or not body_mask.any()):
        return result
    source_reliable = (metadata.get('feature_pixels_reliable') is True or metadata.get('validated') is True)
    if not source_reliable or metadata.get('stale_source_frame') or metadata.get('feature_mask_blockers'):
        return result
    x, y, width, height = cv2.boundingRect(body_mask.astype(np.uint8))
    # Padding belongs to this local array only; it never changes native masks.
    native = np.pad(body_mask[y:y+height, x:x+width].astype(np.uint8), 2)
    rgb = np.pad(image_bgr[y:y+height, x:x+width, ::-1], ((2, 2), (2, 2), (0, 0)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(native, 8)
    areas = sorted(stats[1:, cv2.CC_STAT_AREA].tolist(), reverse=True)
    area = int(native.sum())
    if area < 128 or sum(areas[1:])/area > .02:
        for feature in result['features'].values(): feature['measurement_reason'] = 'body_window_fragmented_or_too_small'
        return result
    main = (labels == 1+int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    profile, columns, _, fitted_centers, transform, lower, upper = _aligned_profile(main)
    observed = (lower+upper)/2
    smoothed = cv2.GaussianBlur(observed.reshape(1, -1), (0, 0), max(1., len(observed)*.02)).ravel()
    smoothed = np.clip(smoothed, lower, upper)
    aligned = cv2.warpAffine(main, transform, (int(columns[-1])+3, int(np.ceil(upper.max()))+4), flags=cv2.INTER_NEAREST)
    for index, column in enumerate(columns):
        if not aligned[min(aligned.shape[0]-1, max(0, round(smoothed[index]))), column]:
            present = np.flatnonzero(aligned[:, column])
            smoothed[index] = present[np.argmin(np.abs(present-smoothed[index]))]
    inverse = cv2.invertAffineTransform(transform)
    path = np.column_stack((columns, smoothed))@inverse[:, :2].T+inverse[:, 2]
    length = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum()+1.)
    visualization = {}
    # Size uses independent parent orientation when the Body detector observes
    # a short section. Keep color/texture's established sampling protocol intact.
    axis = supported_body_axis(metadata)
    geometry_profile, geometry_centers = profile, fitted_centers
    if axis is not None:
        geometry_profile, _, _, geometry_centers, _, _, _ = _aligned_profile(main, longitudinal_axis=axis)
        geometry_profile['parent_axis_supported'] = True
    shape_ok, shape, shape_reason = native_body_geometry(main, geometry_profile, geometry_centers, visualization)
    if visualization:
        result['body_geometry_visualization'] = {**visualization, 'offset_to_crop': [x-2, y-2]}
    contours, _ = cv2.findContours(native.copy(), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    polygons = [c[:, 0, :].astype(int).tolist() for c in contours if len(c) >= 3]
    if sum(len(p) for p in polygons) <= 4096:
        result['body_window_visualization'] = {'contours': polygons, 'offset_to_crop': [x-2, y-2],
            'scope': 'exclusive_body_window', 'feature_pixels_reliable': True}
    result['features']['size'].update(measurement_reliable=shape_ok, raw_measurements=shape,
        measurement_reason=shape_reason)
    # Keep the established texture sampling protocol and its references stable.
    # Corrected anatomical length is a distinct size measurement above.
    result['sampling_reference_length_px'] = length
    surface = analyze_surface_damage(rgb, native.astype(bool))
    result['native_surface_evidence'] = {k: v for k, v in surface.items() if k not in {'overlay_mask', 'locations'}}
    result['native_surface_evidence'].update(offset_to_crop=[x-2, y-2], locations=[
        {k: v for k, v in location.items() if k not in {'skeleton_points', 'frame_contours', 'frame_bbox'}}
        for location in surface.get('locations') or []])
    extent = surface.get('estimated_length_px')
    if surface['status'] == 'not_detected': extent = 0.
    anatomical_length = shape.get('body_region_length_px') if shape_ok else None
    locations = surface.get('locations') or []
    skeleton_values = [v.get('skeleton_length_px') for v in locations]
    skeleton = sum(skeleton_values) if all(isinstance(v, (int, float)) and np.isfinite(v) for v in skeleton_values) else None
    surface_values = {'candidate_count': len(locations),
        'candidate_length_to_body_region_length': extent/anatomical_length if extent is not None and anatomical_length else None,
        'candidate_total_skeleton_to_body_region_length': skeleton/anatomical_length if anatomical_length and skeleton is not None else None,
        'candidate_area_to_body_area': sum(v.get('area_px', 0) for v in locations)/area}
    result['features']['crack'].update(measurement_reliable=surface['status'] in {'suspected', 'not_detected'},
        raw_measurements=surface_values, measurement_reason='native_exclusive_body_surface_pattern',
        surface_status=surface['status'], damage_cause_validated=False,
        native_pixels_only=True, normalization_geometry_validated=shape_ok)
    colors = extract_color_features(rgb, native.astype(bool), ColorSettings(), summary_only=True)
    color_values = {k: float(v) for k, v in colors.items() if isinstance(v, (int, float)) and np.isfinite(v)}
    color_values['mean_hue_deg'] = color_values.pop('circular_mean_hue_deg', None)
    result['features']['color'].update(measurement_reliable=True, raw_measurements=color_values,
        measurement_reason='native_exclusive_body_color')
    result['native_body_length_px'] = length
    if length < CANONICAL_LENGTH:
        for name in ('texture',):
            result['features'][name]['measurement_reason'] = 'insufficient_native_body_resolution_for_128px_protocol'
        return result
    scale = CANONICAL_LENGTH/length
    # Premultiplied alpha prevents background or neighboring colors bleeding
    # into foreground while rotating/downsampling the observed Body window.
    mask = native.astype(np.float32)
    corners = np.array([[0, 0], [native.shape[1], 0], [0, native.shape[0]], [native.shape[1], native.shape[0]]])
    mapped = corners@transform[:, :2].T+transform[:, 2]
    out_size = tuple(max(3, int(np.ceil(mapped[:, axis].max()))+3) for axis in (0, 1))
    alpha = cv2.warpAffine(mask, transform, out_size, flags=cv2.INTER_LINEAR)
    premultiplied = cv2.warpAffine(rgb.astype(np.float32)*mask[..., None], transform, out_size, flags=cv2.INTER_LINEAR)
    active = alpha > 0
    tx, ty, tw, th = cv2.boundingRect(active.astype(np.uint8))
    size = (max(3, round(tw*scale)), max(3, round(th*scale)))
    alpha = cv2.resize(alpha[ty:ty+th, tx:tx+tw], size, interpolation=cv2.INTER_AREA)
    premultiplied = cv2.resize(premultiplied[ty:ty+th, tx:tx+tw], size, interpolation=cv2.INTER_AREA)
    canonical = np.clip(np.rint(premultiplied/np.maximum(alpha[..., None], 1e-6)), 0, 255).astype(np.uint8)
    support = alpha >= .99
    support = cv2.erode(support.astype(np.uint8), np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT).astype(bool)
    result['canonical_sampling'] = {'length_px': CANONICAL_LENGTH, 'native_body_length_px': length,
        'shape': list(support.shape), 'premultiplied_alpha': True, 'upsampling': False}
    if not support.any(): return result
    texture = extract_texture_features(canonical, support, TextureSettings())
    texture = {k: v if not isinstance(v, float) or np.isfinite(v) else None for k, v in texture.items()}
    texture_ok = texture['glcm_valid_pair_count'] > 0 and texture['lbp_valid_pixel_count'] > 0
    result['features']['texture'].update(measurement_reliable=bool(texture_ok), raw_measurements=texture,
        measurement_reason='canonical_body_texture' if texture_ok else 'insufficient_texture_interior')
    return result
