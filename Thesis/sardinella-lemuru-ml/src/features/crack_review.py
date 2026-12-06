"""Measured crack-candidate amount and configurable engineering review cutoffs.

These cutoffs prioritize inspection. They are not biological severity or grade
boundaries. Dimensions use visible mask pixels, never physical units.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class CrackReviewThresholds:
    area_percent: float = 1.0
    span_percent: float = 20.0

    def __post_init__(self):
        for name, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= 100:
                raise ValueError(f"{name} must be a finite percentage greater than zero and at most 100.")


def load_crack_review_thresholds(path=None):
    target = Path(path) if path else Path(__file__).resolve().parents[2] / "configs/crack_review.json"
    if not target.exists():
        return CrackReviewThresholds()
    values = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("Crack review thresholds must be an object.")
    return CrackReviewThresholds(**values)


def principal_spans(mask):
    """Visible pixel-center extents (+ one pixel) along silhouette PCA axes.

    Coordinates are translation invariant; outside-mask padding contributes
    neither to orientation nor to the length and width denominators.
    """
    ys, xs = np.where(mask)
    if not len(xs):
        return None, None
    if len(xs) == 1:
        return 1., 1.
    points = np.column_stack((xs, ys)).astype(float)
    points -= points.mean(axis=0)
    _, axes = np.linalg.eigh(points.T @ points / len(points))
    projected = points @ axes
    spans = np.ptp(projected, axis=0) + 1.
    return float(spans[1]), float(spans[0])


def assess_crack_amount(owned_mask, crack_mask, *, thresholds=None, limited=False, unavailable_reason=None):
    thresholds = thresholds if thresholds is not None else load_crack_review_thresholds()
    if not isinstance(thresholds, CrackReviewThresholds):
        raise ValueError("Expected CrackReviewThresholds.")
    owned, cracks = np.asarray(owned_mask, dtype=bool), np.asarray(crack_mask, dtype=bool)
    if owned.ndim != 2 or owned.shape != cracks.shape or (cracks & ~owned).any():
        raise ValueError("Crack pixels must be aligned and contained in the owned fish mask.")
    result = {
        "status": "unavailable", "area_percent": None, "component_count": None,
        "longest_span_px": None, "fish_axis_length_px": None, "longest_span_percent": None,
        "thresholds": asdict(thresholds), "area_threshold_exceeded": None,
        "span_threshold_exceeded": None, "threshold_exceeded": None,
        "threshold_basis": "engineering_review_only", "used_for_grading": False,
        "formula": {
            "area_percent": "100 * unique retained crack pixels / uniquely owned fish pixels",
            "longest_span_percent": "100 * longest connected crack PCA span / visible fish PCA major-axis span",
            "comparison": "area_percent >= area threshold OR longest_span_percent >= span threshold",
        },
        "reason": unavailable_reason or "No uniquely owned fish surface is available for calculation.",
    }
    if not owned.any() or unavailable_reason:
        return result
    fish_length, _ = principal_spans(owned)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(cracks.astype(np.uint8), 8)
    longest = 0.
    for identity in range(1, count):
        x, y, w, h, _ = map(int, stats[identity])
        span, _ = principal_spans(labels[y:y+h, x:x+w] == identity)
        longest = max(longest, span)
    area = 100. * int(cracks.sum()) / int(owned.sum())
    extent = 100. * longest / fish_length
    area_pass, span_pass = area >= thresholds.area_percent, extent >= thresholds.span_percent
    exceeded = area_pass or span_pass
    result.update(area_percent=area, component_count=count-1, longest_span_px=longest,
                  fish_axis_length_px=fish_length, longest_span_percent=extent,
                  area_threshold_exceeded=area_pass, span_threshold_exceeded=span_pass,
                  threshold_exceeded=exceeded,
                  status="threshold_exceeded" if exceeded else "below_threshold" if cracks.any() else "no_candidates",
                  reason=("Crack-candidate amount meets an engineering review threshold; inspect the original image."
                          if exceeded else "Retained candidate amount is below both review thresholds; this does not establish absence of damage."
                          if cracks.any() else "No retained crack candidates; this does not establish absence of cracks."))
    if limited:
        result.update(status="limited_evidence", threshold_exceeded=True if exceeded else None,
                      area_threshold_exceeded=True if area_pass else None,
                      span_threshold_exceeded=True if span_pass else None,
                      reason=("The measured portion meets a review threshold. " if exceeded else "A below-threshold conclusion is unavailable. ") +
                      "Ownership, visibility, or candidate coverage is incomplete; reported amounts describe retained pixels only.")
    return result
