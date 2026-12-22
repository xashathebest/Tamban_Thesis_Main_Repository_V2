"""Exposure and chromatic coverage from exclusive pixels."""
from src.inference.inspection_timing import timed

import cv2
import numpy as np

from src.features.color import ColorSettings, rgb_to_hsv


@timed("body_highlights")
def measure_owned_body_highlights(frame, owned, metadata, body):
    """Measure brightness contrast, shine, and diffuse color on an exclusive Body contour."""
    if (owned is None or metadata.get('feature_pixels_reliable') is not True
            or metadata.get('body_window_complete') is not True or metadata.get('body_window_clipped') is not False
            or metadata.get('feature_mask_blockers') or metadata.get('context_reliability_reasons')):
        return {}
    if metadata.get('body_region_validated') is True:
        x, y, w, h = cv2.boundingRect(owned.view(np.uint8))
        local = owned[y:y+h, x:x+w].astype(np.uint8)
        source = 'reviewed_body_contour'
    else:
        if body.mask is None or len(body.mask) < 3:
            return {}
        contour = np.rint(body.mask).astype(np.int32)
        x, y, w, h = cv2.boundingRect(contour)
        if x < 0 or y < 0 or x+w > frame.shape[1] or y+h > frame.shape[0]:
            return {}
        local = np.zeros((h, w), np.uint8)
        cv2.fillPoly(local, [contour - np.array([x, y], dtype=np.int32)], 1)
        area = local.sum()
        local &= owned[y:y+h, x:x+w]
        if local.sum() < .95 * area:
            return {}
        source = 'assigned_model2_body_contour_intersected_with_owned_pixels'
    indices = np.flatnonzero(local)
    if len(indices) < 128:
        return {}
    step = max(1, (len(indices) + 59999) // 60000)
    rows, cols = np.divmod(indices[::step], w)
    rgb = frame[y+rows, x+cols, ::-1].astype(np.float64) / 255.
    hue, saturation, value = rgb_to_hsv(rgb[:, None, :])[:, 0, :].T
    settings = ColorSettings()
    specular = (value >= settings.specular_value_min) & (saturation <= settings.specular_saturation_max)
    diffuse = ~specular
    if diffuse.sum() < 128 or specular.mean() > .30:
        return {}
    exposure = float(np.quantile(value[diffuse], .9))
    if exposure < .08:
        return {}
    margin = max(1, round(.025 * min(w, h)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*margin+1, 2*margin+1))
    interior = cv2.erode(local, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)[rows, cols] > 0
    if interior.sum() < 128:
        return {}
    yellow = ((hue >= settings.yellow_hue_min_deg) & (hue <= settings.yellow_hue_max_deg)
              & (saturation >= settings.yellow_saturation_min) & (value >= .28 * exposure))
    upper_value = float(np.quantile(value[interior], .99))
    interior_rgb = rgb[interior & diffuse]
    warmth = None
    if len(interior_rgb) >= 128:
        warmth = float(np.median((interior_rgb[:, 0] - interior_rgb[:, 2])
                                 / np.maximum(interior_rgb.sum(axis=1), 1./255.)))
    return {'source': source, 'body_highlight_contrast': upper_value / exposure - 1.,
            'body_highlight_yellow_fraction': float(yellow[diffuse].mean()),
            'body_highlight_diffuse_warmth': warmth, 'body_highlight_specular_fraction': float(specular.mean()),
            'body_highlight_exposure_v90': exposure, 'body_highlight_interior_sample_count': int(interior.sum())}


@timed("owned_color_profile")
def measure_owned_color(frame, mask, metadata, reference=None):
    if (not isinstance(mask, np.ndarray) or mask.shape != frame.shape[:2] or mask.dtype != bool
            or metadata.get('feature_pixels_reliable') is not True
            or metadata.get('feature_mask_blockers') or metadata.get('context_reliability_reasons')):
        return {}
    flat = np.flatnonzero(mask)
    if len(flat) < 128:
        return {}
    step = max(1, (len(flat)+59999)//60000)
    y, x = np.divmod(flat[::step], mask.shape[1])
    rgb = frame[y, x, ::-1].astype(np.float64)/255.
    if reference:
        rgb = np.clip(rgb*np.asarray(reference['rgb_gains']), 0., 1.)
    hue, saturation, value = rgb_to_hsv(rgb[:, None, :])[:, 0, :].T
    settings = ColorSettings()
    specular = (value >= settings.specular_value_min) & (saturation <= settings.specular_saturation_max)
    selected = ~specular
    if selected.sum() < 128:
        return {}
    exposure = float(np.quantile(value[selected], .9))
    if exposure < .08:
        return {}
    yellow = (hue >= settings.yellow_hue_min_deg) & (hue <= settings.yellow_hue_max_deg)
    yellow &= (saturation >= settings.yellow_saturation_min) & (value/exposure >= .28)
    brown = (hue >= settings.brown_hue_min_deg) & (hue <= settings.brown_hue_max_deg)
    brown &= (saturation >= settings.brown_saturation_min) & (value/exposure <= .82)
    hsv_mask = selected & (saturation >= .08)
    chromaticity = rgb[selected]/np.maximum(rgb[selected].sum(axis=1, keepdims=True), 1e-9)
    positions = np.column_stack((x, y)).astype(float)
    centered = positions - positions.mean(axis=0)
    _, directions = np.linalg.eigh(centered.T @ centered)
    longitudinal = centered @ directions[:, -1]
    regions = np.digitize(longitudinal, np.quantile(longitudinal, [.25, .50, .75]))
    region_fractions = [float(yellow[region].mean()) for i in range(4)
                        if (region := selected & (regions == i)).sum() >= 32]
    # Preserve the descriptive whole-mask fractions for historical comparison.
    # Only interior, adequately exposed, diffuse pixels enter the chromatic vote.
    interior_mask = cv2.erode(mask.view(np.uint8), np.ones((3, 3), np.uint8),
                              borderType=cv2.BORDER_CONSTANT, borderValue=0)
    interior = selected & (interior_mask[y, x] != 0)
    reference_v = float(np.quantile(value[interior], .9)) if interior.any() else 0.
    usable = interior & (value >= max(.08, .28 * reference_v)) & (value < .995)
    diffuse_n = int(usable.sum())
    diffuse = dict(protocol="exclusive_interior_diffuse_v2", sample_pixels=diffuse_n,
                   shadow_fraction=float((interior & (value < .28 * reference_v)).sum()/max(1, interior.sum())),
                   clipped_fraction=float((value >= .995).mean()),
                   exposure_v90=reference_v, reliable=bool(diffuse_n >= 128 and reference_v >= .12
                                                         and specular.mean() <= .30 and diffuse_n >= .5*len(x)),
                   color_cast_corrected=bool(reference), discoloration_cause_verified=False)
    if diffuse_n:
        diffuse.update(brightness_median=float(np.median(value[usable])),
                       relative_brightness_median=float(np.median(value[usable])/reference_v),
                       yellow_fraction=float(yellow[usable].mean()),
                       brown_fraction=float(brown[usable].mean()))
    hue_counts = np.histogram(hue[hsv_mask], bins=np.linspace(0., 360., 13))[0]
    return {
        'method': 'exclusive_relative_exposure_hue_profile_v1', 'white_balance_reference': reference['reference_id'] if reference else None,
        'diffuse_interior': diffuse, 'native_sample_pixel_count': len(x), 'exposure_reference_v90': exposure,
        'specular_ratio_proxy': float(specular.mean()), 'yellow_nonspecular_fraction': float(yellow[selected].mean()),
        'brown_nonspecular_fraction': float(brown[selected].mean()),
        'dark_nonspecular_fraction': float((value[selected]/exposure < .45).mean()),
        'hue_histogram_30deg': (hue_counts/max(1, int(hue_counts.sum()))).tolist(),
        'mean_relative_saturation': float(saturation[selected].mean()),
        'median_chromaticity_rgb': np.median(chromaticity, axis=0).tolist(),
        'regional_yellow_fraction': region_fractions,
        'regional_yellow_stddev': float(np.std(region_fractions)) if region_fractions else None,
    }
