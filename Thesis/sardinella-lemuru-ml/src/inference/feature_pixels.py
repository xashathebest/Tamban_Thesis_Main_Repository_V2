"""Lossless native-pixel display support, separate from calibrated metrology."""
import cv2
import numpy as np

from src.features.color import ColorSettings, color_summary_from_maps, rgb_to_hsv, rgb_to_lab


def mask_runs(mask, dx=0, dy=0):
    """Half-open horizontal runs [y, left, right]; preserve holes and thin pixels."""
    padded = np.pad(np.asarray(mask, dtype=np.int8), ((0, 0), (1, 1)))
    changes = np.diff(padded, axis=1)
    # Zero padding guarantees alternating starts and ends on every row.
    indices = np.flatnonzero(changes).reshape(-1, 2)
    rows, left = np.divmod(indices[:, 0], changes.shape[1])
    right = indices[:, 1] - rows * changes.shape[1]
    return np.column_stack((rows+dy, left+dx, right+dx)).astype(int).tolist()


def whole_fish_visual_pixels(mask, parents, candidates, parent_id):
    """Entire visible SAM instance for display, with ambiguous pixels omitted.

    This derived context is not a calibrated measurement or ownership approval.
    Neither the native SAM candidate nor Body sampling pixels are changed.
    """
    visible = mask.astype(bool).copy()
    initial = int(visible.sum())
    for parent in parents:
        if parent.track_id == parent_id:
            continue
        neighbor = candidates.get(parent.track_id, {}).get('mask')
        if isinstance(neighbor, np.ndarray) and neighbor.shape == visible.shape:
            visible &= ~neighbor.astype(bool)
        else:
            left, top, right, bottom = parent.bbox
            visible[max(0, int(np.floor(top))):min(visible.shape[0], int(np.ceil(bottom))),
                max(0, int(np.floor(left))):min(visible.shape[1], int(np.ceil(right)))] = False
    x, y, width, height = cv2.boundingRect(visible.astype(np.uint8))
    runs = mask_runs(visible[y:y+height, x:x+width], x, y) if width and height else []
    if len(runs) > 262144:
        return np.zeros_like(visible), {'visual_pixels_exclusive': False, 'support_runs': [],
            'visualization_reason': 'Native visual support exceeds the display budget; rerun with fewer fish.'}
    return visible, {'support_runs': runs, 'support_encoding': 'native_row_runs_y_x0_x1_half_open',
        'visual_pixels_exclusive': True, 'display_only': True, 'scope': 'whole_fish_sam_visual_context',
        'native_candidate_pixels': initial, 'visual_pixel_count': int(visible.sum()),
        'ambiguous_or_neighbor_pixels_excluded': initial-int(visible.sum()),
        'measurement_scope': 'Exact sampled support and primary whole-fish measurements are recorded separately',
        'ownership_manually_verified': False}


def fish_pixel_evidence(image_bgr, mask, bounds):
    """Use all supplied fish-owned pixels and the existing HSV proxy definitions.

    Proxy masks locate measured colors; they do not validate discoloration,
    eliminate genuine Body shadows, or assign a biological damage diagnosis.
    """
    if (not isinstance(mask, np.ndarray) or mask.dtype != bool or not mask.any()
            or mask.shape != image_bgr.shape[:2]):
        return {}
    x, y, width, height = cv2.boundingRect(mask.astype(np.uint8))
    local = mask[y:y+height, x:x+width]
    rgb = image_bgr[y:y+height, x:x+width, ::-1][local].reshape(-1, 1, 3).astype(np.float64)/255.
    hsv = rgb_to_hsv(rgb)
    lightness = rgb_to_lab(rgb, lightness_only=True)
    hue, saturation, value = hsv[:, 0, :].T
    settings = ColorSettings()
    yellow = (hue >= settings.yellow_hue_min_deg) & (hue <= settings.yellow_hue_max_deg) & (saturation >= settings.yellow_saturation_min) & (value >= settings.yellow_value_min)
    brown = (hue >= settings.brown_hue_min_deg) & (hue <= settings.brown_hue_max_deg) & (saturation >= settings.brown_saturation_min) & (value <= settings.brown_value_max)
    dark = lightness[:, 0] <= settings.dark_lab_l_max
    specular = (value >= settings.specular_value_min) & (saturation <= settings.specular_saturation_max)
    regions = []
    for pixels in (yellow, brown, dark, specular, yellow | brown | dark):
        region = np.zeros_like(local)
        region[local] = pixels
        regions.append(region)
    dx, dy = bounds.x1+x, bounds.y1+y
    return {'support_encoding': 'native_row_runs_y_x0_x1_half_open',
        'support_runs': mask_runs(local, dx, dy), 'sample_pixel_count': int(local.sum()),
        'color_regions': {name: {'support_runs': mask_runs(region, dx, dy), 'pixel_count': int(region.sum())}
            for name, region in zip(('yellow_proxy', 'brown_proxy', 'dark_proxy', 'specular_proxy', 'discoloration_proxy'), regions)},
        'interpretation': 'Exact HSV sample region; color proxies are not verified abnormality or freshness. '
            'Dark Body pixels remain in the calibrated sample; shadows cannot be inferred away.',
        'heatmap_quantity': 'HSV V = max(original R, G, B) / 255'}


# Compatibility for the unchanged supplementary Body sampling protocol.
body_pixel_evidence = fish_pixel_evidence
