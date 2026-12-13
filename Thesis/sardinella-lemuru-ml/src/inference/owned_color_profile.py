"""Exposure and chromatic coverage from exclusive pixels."""

import numpy as np

from src.features.color import ColorSettings, rgb_to_hsv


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
    hue_counts = np.histogram(hue[hsv_mask], bins=np.linspace(0., 360., 13))[0]
    return {
        'method': 'exclusive_relative_exposure_hue_profile_v1', 'white_balance_reference': reference['reference_id'] if reference else None,
        'native_sample_pixel_count': len(x), 'exposure_reference_v90': exposure,
        'specular_ratio_proxy': float(specular.mean()), 'yellow_nonspecular_fraction': float(yellow[selected].mean()),
        'brown_nonspecular_fraction': float(brown[selected].mean()),
        'dark_nonspecular_fraction': float((value[selected]/exposure < .45).mean()),
        'hue_histogram_30deg': (hue_counts/max(1, int(hue_counts.sum()))).tolist(),
        'mean_relative_saturation': float(saturation[selected].mean()),
        'median_chromaticity_rgb': np.median(chromaticity, axis=0).tolist(),
        'regional_yellow_fraction': region_fractions,
        'regional_yellow_stddev': float(np.std(region_fractions)) if region_fractions else None,
    }
