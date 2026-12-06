"""Owned-pixel surface sheen: an image proxy, never a chemical oil measurement."""
from __future__ import annotations

import numpy as np

from src.features.color import ColorSettings
from src.features.damage import _rgb_and_mask
from src.features.fish_surface import pixel_runs


def unavailable_oiliness(*, metadata=None, shape=(1, 1)):
    """A complete null measurement, also usable after diagnostic failures."""
    metadata = dict(metadata or {})
    settings = ColorSettings()
    result = {
        "status": "unavailable",
        "method": "owned_whole_fish_specular_highlights_v1",
        "units": "percent_of_owned_surface", "highlight_fraction_percent": None,
        "highlight_pixel_count": None, "analyzed_pixel_count": 0,
        "mask_coverage": 0. if metadata.get("complete_mask_pixel_count") else None,
        "measurement_reliability": "unavailable", "mask_source": metadata.get("source"),
        "mask_metadata": metadata, "validation_status": "unvalidated_proxy",
        "calibrated_measurements": None, "used_for_grading": False,
        "thresholds": {"hsv_value_min": settings.specular_value_min,
                       "hsv_saturation_max": settings.specular_saturation_max},
        "interpretation": "Oiliness is a visual surface-sheen proxy: bright, low-saturation highlights. "
                          "Lighting, water and silver scales also cause highlights; this does not measure oil content or determine grade.",
        "reason": metadata.get("reason") or "No usable owned whole-fish mask.",
        "binary_mask": {"encoding": "row_runs", "shape": list(shape), "runs": []},
    }
    result["raw_measurements"] = {key: result[key] for key in (
        "highlight_fraction_percent", "highlight_pixel_count", "analyzed_pixel_count", "mask_coverage")}
    return result


def measure_oiliness(image_rgb, owned_mask, *, metadata=None):
    """Report bright, low-saturation pixels using the existing color definition.

    Silver scales, water, exposure and illumination can produce the same image
    response as oil. A zero is a measured absence of qualifying highlights,
    while an absent owned mask must yield null rather than an invented zero.
    """
    image, owned = _rgb_and_mask(image_rgb, owned_mask)
    metadata = dict(metadata or {})
    count = int(owned.sum())
    complete_count = metadata.get("complete_mask_pixel_count", count)
    result = unavailable_oiliness(metadata=metadata, shape=owned.shape)
    settings = ColorSettings()
    highlights = np.zeros(owned.shape, bool)
    if count:
        maximum = image.max(axis=2).astype(np.float64)
        minimum = image.min(axis=2).astype(np.float64)
        saturation = np.divide(maximum - minimum, maximum, out=np.zeros_like(maximum), where=maximum > 0)
        highlights = owned & (maximum / 255. >= settings.specular_value_min) & (saturation <= settings.specular_saturation_max)
        highlight_count = int(highlights.sum())
        result.update(status="measured", highlight_fraction_percent=100. * highlight_count / count,
                      highlight_pixel_count=highlight_count,
                      analyzed_pixel_count=count, mask_coverage=count / complete_count if complete_count else None,
                      measurement_reliability="reviewed_mask" if metadata.get("ownership_validated") is True else "estimated_mask",
                      reason="All uniquely owned pixels of the visible whole fish; bright, low-saturation highlights use the recorded image thresholds.")
        if metadata.get("ownership_ambiguous") or count != complete_count:
            result["measurement_reliability"] = "limited_ownership"
            result["reason"] += " Shared pixels are excluded; coverage reports the retained fraction."
        if metadata.get("clipped"):
            result["measurement_reliability"] = "partial_visible_fish"
            result["reason"] += " Fish touches the frame edge; only its visible surface is measured."
    result["binary_mask"] = {"encoding": "row_runs", "shape": list(owned.shape), "runs": pixel_runs(highlights)}
    result["raw_measurements"] = {key: result[key] for key in (
        "highlight_fraction_percent", "highlight_pixel_count", "analyzed_pixel_count", "mask_coverage")}
    return result
