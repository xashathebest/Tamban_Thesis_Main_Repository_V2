"""Native, exclusively owned visible geometry; completeness is a separate claim.

Ratios belong to a named protocol. Pixel lengths never imply physical size.
Transects stop at the first missing pixel instead of bridging ownership cuts.
"""
from __future__ import annotations

import cv2
import numpy as np


VERSION = "owned_curved_transects_v1"


def _boundary(mask, offset):
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return [(cv2.approxPolyDP(c, .75, True)[:, 0, :] + offset).astype(float).tolist()
            for c in contours if len(c) >= 3]


def _profile(mask, offset=(0, 0)):
    """Fit a smooth medial profile then intersect native perpendicular rays."""
    binary = np.asarray(mask, dtype=np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n < 2:
        return None
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    pixels = int(stats[largest, cv2.CC_STAT_AREA])
    if pixels < 64:
        return None
    selected = (labels == largest).astype(np.uint8)
    ys, xs = np.nonzero(selected)
    points = np.column_stack((xs, ys)).astype(np.float32)
    # Orientation is sampled only; native pixels define every final intersection.
    mean, axes, eigen = cv2.PCACompute2(points[::max(1, len(points)//40000)], mean=None)
    axis = axes[0].astype(float)
    if axis[0] < 0 or (abs(axis[0]) < 1e-7 and axis[1] < 0):
        axis = -axis
    normal = np.array([-axis[1], axis[0]])
    center = mean[0].astype(float)
    projection = (points - center) @ np.column_stack((axis, normal))
    first, last = float(projection[:, 0].min()), float(projection[:, 0].max())
    bins = np.floor(projection[:, 0] - first).astype(np.int32)
    count = int(bins.max()) + 1
    low, high = np.full(count, np.inf), np.full(count, -np.inf)
    np.minimum.at(low, bins, projection[:, 1])
    np.maximum.at(high, bins, projection[:, 1])
    valid = np.isfinite(low)
    columns = np.flatnonzero(valid)
    if len(columns) < 8 or last - first < 6:
        return None
    mid = (low[valid] + high[valid]) * .5
    widths = high[valid] - low[valid] + 1
    # Weighted low-order fit suppresses fins; native intersections verify it.
    t = 2 * columns / max(1, count - 1) - 1
    coeff = np.polynomial.polynomial.polyfit(t, mid, min(3, len(columns)-1), w=np.sqrt(widths))
    positions = np.linspace(first, last, min(128, max(16, count)))
    transverse = np.polynomial.polynomial.polyval(2*(positions-first)/max(last-first, 1)-1, coeff)
    path = center + positions[:, None]*axis + transverse[:, None]*normal
    tangents = np.gradient(path, axis=0)
    normals = tangents[:, ::-1] * [-1, 1]
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-8)
    distance = np.arange(0, min(np.hypot(*binary.shape), float(widths.max())*1.6)+1, .5)
    endpoints = []
    center_valid = np.ones(len(path), dtype=bool)
    for sign in (-1, 1):
        ray = np.rint(path[:, None, :] + sign*normals[:, None, :]*distance[None, :, None]).astype(np.int32)
        x, y = ray[..., 0], ray[..., 1]
        inside = (x >= 0) & (x < binary.shape[1]) & (y >= 0) & (y < binary.shape[0])
        inside[inside] = selected[y[inside], x[inside]] > 0
        center_valid &= inside[:, 0]
        # A sentinel handles rays entirely inside the mask without argmax=0.
        stops = np.argmax(np.column_stack((~inside, np.ones(len(path), bool))), axis=1)
        extent = np.maximum(0, stops-1)*.5
        endpoints.append(path + sign*normals*extent[:, None])
    transect_widths = np.linalg.norm(endpoints[1]-endpoints[0], axis=1)+1
    if np.count_nonzero(center_valid) < .8*len(path):
        return None  # A fold, branch or gap is not a measurable anatomical axis.
    starts=np.flatnonzero(np.diff(np.r_[False,center_valid,False].astype(np.int8))==1)
    stops=np.flatnonzero(np.diff(np.r_[False,center_valid,False].astype(np.int8))==-1)
    segment=int(np.argmax(stops-starts));first_index,last_index=int(starts[segment]),int(stops[segment])
    continuity=(last_index-first_index)/len(path)
    if last_index-first_index<8:
        return None
    path=path[first_index:last_index]
    endpoints=[p[first_index:last_index] for p in endpoints]
    transect_widths=transect_widths[first_index:last_index]
    center_valid=center_valid[first_index:last_index]
    arc = np.linalg.norm(np.diff(path, axis=0), axis=1)
    length = float(arc.sum()+1)
    central = (np.linspace(0, 1, len(path)) >= .1) & (np.linspace(0, 1, len(path)) <= .9) & center_valid
    robust = float(np.percentile(transect_widths[central], 85))
    body = central & (transect_widths >= robust*.35)
    # Isolated fin spikes are displayable contours, not representative body width.
    body &= transect_widths <= max(robust*1.35, robust+3)
    if not body.any():
        return None
    eligible = np.flatnonzero(body)
    maximum_index = int(eligible[np.argmax(transect_widths[body])])
    maximum = float(transect_widths[maximum_index])
    delta = np.asarray(offset, dtype=float)
    rect = cv2.minAreaRect(points)
    return {
        "length_px": length, "centerline_length_px": length,
        "max_width_px": maximum, "mean_width_px": float(transect_widths[body].mean()),
        "median_width_px": float(np.median(transect_widths[body])), "width_p85_px": robust,
        "height_to_width_ratio": length/maximum, "width_to_height_ratio": maximum/length,
        "robust_width_to_length_ratio": robust/length,
        "visible_height_px": int(ys.max()-ys.min()+1), "visible_width_px": int(xs.max()-xs.min()+1),
        "area_px": int(binary.sum()), "measured_component_area_px": pixels,
        "component_fraction": pixels/max(1, int(binary.sum())),
        "centerline_continuity_fraction":continuity,
        "area_to_length_squared": pixels/length**2,
        "orientation_degrees": float(np.degrees(np.arctan2(axis[1], axis[0]))),
        "axis_eigenvalue_ratio": float(eigen[0, 0]/max(eigen[1, 0], 1e-6)),
        "centerline_arc_to_chord_ratio": length/(float(np.linalg.norm(path[-1]-path[0]))+1),
        "width_distribution_px": transect_widths[body].tolist(),
        "visualization": {"coordinate_space": "original_frame", "centerline": (path+delta).tolist(),
            "principal_axis": (path+delta).tolist(), "width_axis": [(p[maximum_index]+delta).tolist() for p in endpoints],
            "transects": [[(endpoints[0][i]+delta).tolist(), (endpoints[1][i]+delta).tolist()] for i in eligible[::max(1, len(eligible)//12)]],
            "silhouette_boundaries": _boundary(selected, delta),
            "rotated_rectangle": (cv2.boxPoints(rect)+delta).tolist(), "measured": True},
    }


def measure_visible_geometry(owned_mask, *, body_mask=None, metadata=None, offset=(0, 0)):
    metadata = dict(metadata or {})
    result = {"schema_version": VERSION, "status": "unavailable", "calculated": False,
              "partial": False, "eligible": False, "applied": False, "units": "px",
              "measurement_validated": False, "physical_size_available": False,
              "reason": "No sufficiently meaningful exclusively owned region.", "protocols": {}}
    if owned_mask is None:
        return result
    mask = np.asarray(owned_mask, dtype=bool)
    if mask.ndim != 2 or mask.sum() < 64:
        return result
    if metadata.get("identity_mismatch") or metadata.get("ownership_ambiguous"):
        result["reason"] = "Fish identity or pixel ownership is unresolved."
        return result
    clipped = any(metadata.get(k) for k in ("clipped", "partially_visible", "mask_clipped", "source_crop_clipped"))
    excluded = int(metadata.get("ambiguous_pixel_count", 0) or 0) + int(metadata.get("shared_pixels_excluded", 0) or 0)
    whole = _profile(mask, offset)
    if whole:
        complete = bool(metadata.get("whole_fish_complete") and not clipped and not excluded and whole["component_fraction"] >= .98 and whole["centerline_continuity_fraction"] >= .98)
        whole.update(scope="complete_whole_fish" if complete else "partial_visible_fish", complete=complete)
        result["protocols"]["whole_fish"] = whole
    anatomical = body_mask is not None
    body = (np.asarray(body_mask, bool) & mask) if anatomical else mask
    if body.shape != mask.shape:
        raise ValueError("Body mask must match exclusively owned mask.")
    body_profile = _profile(body, offset)
    if body_profile:
        complete_body = bool(anatomical and metadata.get("body_complete") and not metadata.get("body_clipped")
                             and body_profile["component_fraction"] >= .98 and body_profile["centerline_continuity_fraction"] >= .98)
        body_profile.update(scope="complete_anatomical_body" if complete_body else "partial_visible_body" if anatomical else "partial_visible_fish",
                            complete=complete_body, anatomical_body_region=anatomical)
        result["protocols"]["body"] = body_profile
    primary = body_profile or whole
    if whole and whole["complete"]:
        primary = dict(whole)
        if body_profile:
            for key in ("max_width_px", "mean_width_px", "median_width_px", "width_p85_px", "width_distribution_px"):
                if key in body_profile:
                    primary[key] = body_profile[key]
            primary["height_to_width_ratio"] = primary["length_px"]/primary["max_width_px"]
            primary["width_to_height_ratio"] = 1/primary["height_to_width_ratio"]
            primary["robust_width_to_length_ratio"] = body_profile.get("width_p85_px",body_profile["median_width_px"])/primary["length_px"]
            primary["visualization"] = {**whole["visualization"], "width_axis":body_profile["visualization"].get("width_axis"),
                                        "transects":body_profile["visualization"].get("transects",[])}
    if primary is None:
        return result
    scope = primary["scope"]
    if whole and whole["complete"]:
        scope = "complete_whole_fish"
    partial = scope.startswith("partial")
    reliability = min(.95, primary["component_fraction"]*.95) * (.8 if partial else 1)
    result.update(calculated=True, status="partial" if partial else "calculated", partial=partial,
        measurement_scope=scope, measurement_protocol=VERSION+":"+scope,
        measurement_reliability=reliability, reliable_for_display=True,
        reason="Visible owned pixels measured; completeness and grading eligibility are assessed separately.",
        label={"complete_whole_fish":"Whole-fish measurements available", "complete_anatomical_body":"Complete anatomical body measurements available",
               "partial_visible_body":"Partial body measurements available", "partial_visible_fish":"Partial visible fish measurements available"}[scope],
        values={"visible_fish_length_px": whole["length_px"] if whole else None,
                "complete_fish_length_px": whole["length_px"] if whole and whole["complete"] else None,
                "visible_body_length_px": body_profile["length_px"] if anatomical and body_profile else None,
                "visible_silhouette_area_px": int(mask.sum()), "anatomical_body_area_px": int(body.sum()) if anatomical else None,
                **{k: v for k, v in primary.items() if k not in {"visualization", "scope", "complete"}}},
        visualization={**primary["visualization"], "scope": scope, "partial": partial, "reliability": reliability},
        limitations=[] if whole and whole["complete"] else ["Complete fish length unavailable: clipping, missing endpoints, or ownership exclusions."])
    return result
