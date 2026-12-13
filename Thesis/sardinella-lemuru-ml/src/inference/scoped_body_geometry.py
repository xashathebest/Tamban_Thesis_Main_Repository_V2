"""Geometry for a complete Body segmentation or an exclusive visible torso."""

import cv2
import numpy as np

from src.inference.body_axis import supported_body_axis
from src.inference.body_size_geometry import native_body_geometry
from src.inference.fish_geometry import _aligned_profile


ANATOMICAL_BODY_METHOD = 'exclusive_model2_body_centerline_v1'
VISIBLE_TORSO_METHOD = 'exclusive_visible_torso_centerline_v1'


def interior_widths(mask, path):
    path = np.asarray(path)
    sample = np.arange(max(1, int(len(path)*.12)), min(len(path)-1, int(len(path)*.88)))
    tangents = np.gradient(path, axis=0)[sample]
    normals = tangents[:, ::-1] * [-1, 1]
    normals /= np.maximum(1e-12, np.linalg.norm(normals, axis=1, keepdims=True))
    distance = np.arange(0, np.hypot(*mask.shape)+.5, .5)
    points = np.rint(path[sample, None, :] + normals[:, None, :] * distance[None, :, None]).astype(int)
    reflected = np.rint(path[sample, None, :] - normals[:, None, :] * distance[None, :, None]).astype(int)
    widths = np.ones(len(sample), dtype=float)
    for pixels in (points, reflected):
        x, y = pixels[..., 0], pixels[..., 1]
        inside = (x >= 0) & (x < mask.shape[1]) & (y >= 0) & (y < mask.shape[0])
        inside[inside] = mask[y[inside], x[inside]] > 0
        widths += np.maximum(np.argmax(~inside, axis=1)-1, 0)*.5
    return widths


def measure_scoped_body(owned, metadata, part, crop_bounds):
    if (owned is None or not owned.any() or metadata.get('feature_mask_blockers')
            or metadata.get('feature_pixels_reliable') is not True):
        return {}
    complete = False
    mask = owned
    polygon = getattr(part, 'mask', None)
    if polygon:
        contour = np.asarray(polygon, dtype=np.float64)
        if contour.ndim == 2 and contour.shape[1] == 2 and len(contour) >= 3 and np.isfinite(contour).all():
            raster = np.zeros(owned.shape, np.uint8)
            cv2.fillPoly(raster, [np.rint(contour).astype(np.int32)], 1)
            intersection = owned & raster.astype(bool)
            if intersection.any():
                mask = intersection
                complete = (
                    metadata.get('body_window_complete') is True and metadata.get('body_window_clipped') is False
                    and int(intersection.sum()) >= .90 * int(raster.sum())
                    and not (raster[0].any() or raster[-1].any() or raster[:, 0].any() or raster[:, -1].any())
                )
    x, y, w, h = cv2.boundingRect(mask.astype(np.uint8))
    native = np.pad(mask[y:y+h, x:x+w].astype(np.uint8), 2)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(native, connectivity=8)
    if count < 2 or native.sum() < 128:
        return {}
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[largest, cv2.CC_STAT_AREA] < .98 * native.sum():
        return {}
    native = (labels == largest).astype(np.uint8)
    axis = supported_body_axis(metadata)
    profile, _, _, centerline, _, _, _ = _aligned_profile(native, longitudinal_axis=axis)
    if axis is not None:
        profile['parent_axis_supported'] = True
    overlay = {}
    reliable, raw, reason = native_body_geometry(native, profile, centerline, overlay)
    if reliable:
        length = raw['body_region_length_px']
        path = overlay['centerline']
        widths = interior_widths(native, path)
        p85 = float(np.percentile(widths, 85))
        raw.update(body_median_width_px=float(np.median(widths)), body_width_p85_px=p85,
                   robust_body_width_to_length_ratio=p85/length,
                   body_area_to_length_squared=int(native.sum())/length**2,
                   centerline_arc_to_chord_ratio=length/(np.linalg.norm(np.subtract(path[-1], path[0]))+1.))
        overlay['interior_width_profile_px'] = widths.tolist()
    method = ANATOMICAL_BODY_METHOD if complete else VISIBLE_TORSO_METHOD
    scope = 'complete_anatomical_body' if complete else 'exclusive_visible_torso'
    if not complete:
        raw = {
            'visible_torso_length_px': raw.get('body_region_length_px'),
            'visible_torso_width_p85_px': raw.get('body_width_p85_px'),
            'visible_torso_width_to_length_ratio': raw.get('robust_body_width_to_length_ratio'),
            'visible_torso_area_to_length_squared': raw.get('body_area_to_length_squared'),
            'native_body_pixels': raw.get('native_body_pixels'),
        }
    return {
        'measurement_method': method, 'measurement_scope': scope, 'measurement_reliable': reliable,
        'measurement_reason': reason, 'complete_anatomical_extent': complete,
        'raw_measurements': raw, 'units': 'pixels_and_scale_independent_proportions',
        'geometry_overlay': {**overlay, 'offset_to_frame': [crop_bounds.x1+x-2, crop_bounds.y1+y-2]},
    }


def measure_visible_torso(owned, metadata, crop_bounds):
    """Sample central visible pixels when no complete Body part is available."""
    if owned is None or metadata.get('feature_pixels_reliable') is not True:
        return {}
    y, x = np.nonzero(owned)
    if len(x) < 256:
        return {}
    points = np.column_stack((x, y)).astype(np.float32)
    mean, vectors, eigenvalues = cv2.PCACompute2(points, mean=None)
    if eigenvalues[0, 0] < 2*eigenvalues[1, 0]:
        return {}
    projected = (points-mean) @ vectors[0]
    first, last = np.quantile(projected, [.2, .8])
    central = (projected >= first) & (projected <= last)
    torso = np.zeros_like(owned)
    torso[y[central], x[central]] = True
    measurement = measure_scoped_body(torso, metadata, None, crop_bounds)
    if measurement:
        measurement['source'] = 'central_exclusive_visible_fish_pixels'
    return measurement
