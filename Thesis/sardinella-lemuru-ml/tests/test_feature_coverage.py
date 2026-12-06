"""Every fish has one measured/observed or unavailable outcome per feature."""
from copy import deepcopy
import importlib

import pytest

from src.features.coverage import feature_counters, update_feature_counters


def fish(identity, **analysis):
    return {"track_id": identity, "quality": "Ungraded", "analysis": analysis}


def fixtures():
    return [
        fish(1, part_results={"Head": {"present": True}, "Body": {"present": True}},
             brightness={"status": "measured", "mean_brightness": 0.0},
             oiliness={"status": "measured", "highlight_fraction_percent": 0.0},
             surface_damage={"status": "not_detected", "foreground_pixel_count": 100, "suspected_count": 0}),
        fish(2, part_results={"Tail": {"present": True}},
             brightness={"status": "measured", "mean_brightness": 100.0},
             oiliness={"status": "measured", "highlight_fraction_percent": 100.0},
             surface_damage={"status": "suspected", "foreground_pixel_count": 40, "suspected_count": 5}),
        fish(3, brightness={"status": "unavailable", "mean_brightness": None},
             oiliness={"status": "unavailable", "highlight_fraction_percent": None},
             surface_damage={"status": "unavailable", "foreground_pixel_count": 0}),
        # Historical records with no measurements must still be accounted for.
        {"track_id": 4, "quality": "Rejected"},
    ]


def assert_complete(counters, total):
    assert set(counters) == {"Head", "Body", "Tail", "Brightness", "Oiliness", "Cracks"}
    for detail in counters.values():
        assert detail["total"] == total
        assert detail["count"] + detail["unavailable"] == total


def test_zero_measurements_and_fish_with_no_evidence_are_counted():
    events = fixtures()
    original = deepcopy(events)
    counts = feature_counters(events)
    assert_complete(counts, 4)
    assert counts["Brightness"]["count"] == counts["Oiliness"]["count"] == 2
    assert counts["Cracks"]["count"] == 2  # Fish assessed, not number of candidate cracks.
    assert counts["Cracks"]["basis"] == "assessed"
    assert counts["Head"]["count"] == counts["Body"]["count"] == counts["Tail"]["count"] == 1
    assert events == original


@pytest.mark.parametrize("value", [None, True, "50", float("nan"), float("inf"), -1, 101])
def test_invalid_numeric_metrics_are_unavailable(value):
    counts = feature_counters([fish(1,
        brightness={"status": "measured", "mean_brightness": value},
        oiliness={"status": "measured", "highlight_fraction_percent": value})])
    assert_complete(counts, 1)
    assert counts["Brightness"]["count"] == counts["Oiliness"]["count"] == 0


def test_unavailable_status_never_counts_as_measured_despite_a_stale_value():
    counts = feature_counters([fish(1,
        brightness={"status": "unavailable", "mean_brightness": 50},
        oiliness={"status": "unavailable", "highlight_fraction_percent": 50},
        surface_damage={"status": "unavailable", "foreground_pixel_count": 50})])
    assert_complete(counts, 1)
    assert counts["Brightness"]["count"] == counts["Oiliness"]["count"] == counts["Cracks"]["count"] == 0


def test_incremental_and_full_feature_accounting_agree_for_more_than_64_fish():
    events = [fish(identity, **deepcopy(fixtures()[identity % 4].get("analysis", {}))) for identity in range(71)]
    accumulated = feature_counters(events[:3])
    for event in events[3:]:
        update_feature_counters(accumulated, event)
    assert accumulated == feature_counters(events)
    assert_complete(accumulated, 71)


def test_analytics_incremental_and_full_rebuild_share_exact_coverage():
    app = importlib.import_module("src.api.app")
    events = fixtures()
    initial, saved = app._analytics(events[:2], {}, chronological_input=True, return_state=True)
    appended = app._analytics(events[2:], {}, chronological_input=True, previous=saved)
    rebuilt = app._analytics(events, {}, chronological_input=True)
    assert initial["feature_counts"] == feature_counters(events[:2])
    assert appended["feature_counts"] == rebuilt["feature_counts"] == feature_counters(events)
    assert app._feature_counters(events) == appended["feature_counts"]
    assert_complete(appended["feature_counts"], appended["trend_events_total"])
