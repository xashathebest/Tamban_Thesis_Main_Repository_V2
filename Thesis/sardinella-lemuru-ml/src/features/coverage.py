"""Consistent per-fish feature availability for dashboards and exports."""
from __future__ import annotations

import math

from src.api.domain import FEATURE_CAPABILITIES


def update_feature_counters(counters: dict[str, dict[str, object]], event: dict[str, object]) -> None:
    """Account for each finalized fish once, including unavailable evidence.

    A diagnostic count records measurement availability, never oil content,
    confirmed cracks, or a quality grade. Missing historical evidence remains
    unavailable rather than becoming a negative feature measurement.
    """
    analysis = event.get("analysis")
    analysis = analysis if isinstance(analysis, dict) else {}
    parts = analysis.get("part_results")
    parts = parts if isinstance(parts, dict) else {}
    observed = {region: isinstance(parts.get(region), dict) and parts[region].get("present") is True
                for region in FEATURE_CAPABILITIES}

    def measured_percent(key, metric):
        evidence = analysis.get(key)
        evidence = evidence if isinstance(evidence, dict) else {}
        value = evidence.get(metric)
        return (evidence.get("status") == "measured" and not isinstance(value, bool)
                and isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 100)

    observed["Brightness"] = measured_percent("brightness", "mean_brightness")
    observed["Oiliness"] = measured_percent("oiliness", "highlight_fraction_percent")
    damage = analysis.get("surface_damage")
    damage = damage if isinstance(damage, dict) else {}
    pixels = damage.get("foreground_pixel_count")
    observed["Cracks"] = (damage.get("status") in {"not_detected", "suspected", "validated"}
                          and not isinstance(pixels, bool) and isinstance(pixels, (int, float))
                          and math.isfinite(pixels) and pixels > 0)
    for name, counter in counters.items():
        counter["total"] += 1
        counter["count" if observed[name] else "unavailable"] += 1


def feature_counters(events: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    """Return measured/observed and unavailable fish for every feature."""
    capabilities = {name: {**capability, "basis": "observed"}
                    for name, capability in FEATURE_CAPABILITIES.items()}
    capabilities.update({
        "Brightness": {"available": True, "basis": "measured",
                       "source": "Whole owned fish mask; HSV image brightness."},
        "Oiliness": {"available": True, "basis": "measured",
                     "source": "Whole owned fish mask; surface highlight proxy, not oil content."},
        "Cracks": {"available": True, "basis": "assessed",
                   "source": "Fish assessed for crack candidates; not confirmed damage."},
    })
    counters = {name: {"count": 0, "total": 0, "unavailable": 0, **capability}
                for name, capability in capabilities.items()}
    for event in events:
        update_feature_counters(counters, event)
    return counters
