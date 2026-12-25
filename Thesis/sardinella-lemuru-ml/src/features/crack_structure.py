"""Review a dark ridge on the original, exclusively owned surface.

The shape screen can rule out particular lookalikes. A photograph alone cannot
verify a fracture, even if the shape passes every test.
"""
import cv2
import numpy as np


METHOD = "owned_cross_sections_v1"


def tangled(geometry):
    return geometry["branch_point_count"] >= 8 and geometry["endpoint_count"] >= 6


def separate_ridges(component, gray, response, minimum_length):
    """Try up to three distinct ridges inside one connected texture network.

    Split by local relative darkness using the already masked illumination
    estimate. The result is a proposal only, subject to all original gates.
    """
    brightness = gray[component].astype(np.float32)
    ratio = brightness / np.maximum(1., brightness + response[component])
    _, dark = cv2.threshold(np.rint(255*ratio).astype(np.uint8), 0, 255,
                            cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    core = np.zeros(component.shape, np.uint8)
    core[component] = dark.ravel()
    count, labels, stats, _ = cv2.connectedComponentsWithStats(core, 8)
    # Search by span, not just area. A compact dark patch can be much larger
    # than a long narrow tear. Do not bridge disjoint pixels or iterate again.
    order = sorted(range(1, count), key=lambda i: max(stats[i, 2:4]), reverse=True)
    for index in order[:3]:
        x, y, w, h, area = map(int, stats[index])
        if max(w, h) >= minimum_length and area >= 8:
            yield x, y, labels[y:y+h, x:x+w] == index


def assess_structure(gray, owned, component, skeleton, geometry, left, top):
    """Inspect profiles perpendicular to the local centerline, using at most 96 sites."""
    result = dict(method=METHOD, finding="inconclusive", damage_cause_verified=False,
                  profile_count=0, paired_edge_fraction=None, continuity=geometry["continuity"])

    def decision(finding, reason):
        return {**result, "finding": finding, "reason": reason}

    if geometry["skeleton_length_px"] is None or geometry["continuity"] < .85:
        return decision("inconclusive", "fragmented_support")
    if tangled(geometry):
        return decision("inconclusive", "intersecting_texture")
    if geometry["endpoint_count"] == 0:
        return decision("closed_contour", "no_open_end")
    ys, xs = np.nonzero(skeleton)
    if len(xs) < 5:
        return decision("inconclusive", "short_centerline")
    if len(xs) > 96:
        index = np.linspace(0, len(xs)-1, 96, dtype=int)
        xs, ys = xs[index], ys[index]

    # Estimate the local tangent from the skeleton, independently of intensity.
    # Searching several directions for the strongest contrast can instead
    # select a nearby scale or cross the wrong branch.
    dy, dx = np.mgrid[-4:5, -4:5].reshape(2, -1)
    near = np.pad(skeleton, 4)[ys[:, None]+dy+4, xs[:, None]+dx+4]
    xx = (near * (dx*dx)).sum(axis=1)
    yy = (near * (dy*dy)).sum(axis=1)
    xy = (near * (dx*dy)).sum(axis=1)
    tangent = .5 * np.arctan2(2*xy, xx-yy)
    normal = np.stack((-np.sin(tangent), np.cos(tangent)), axis=1)
    distances = cv2.distanceTransform(np.pad(component.astype(np.uint8), 1), cv2.DIST_L2, 5)
    radius = distances[ys+1, xs+1]
    # Evaluate both banks far enough past the edge to test whether intensity
    # still rises gradually. Sample every pixel so a missing owner cannot be
    # bridged by two valid endpoints. Bound work on unusually large regions.
    reach = np.ceil(1.6*radius+2).astype(int)
    limit = min(96, int(reach.max()))
    steps = np.arange(limit+1)
    offsets = np.array([-1, 1])[:, None, None] * steps
    px = np.rint(xs[:, None]+left+normal[:, 0, None]*offsets).astype(int)
    py = np.rint(ys[:, None]+top+normal[:, 1, None]*offsets).astype(int)
    inside = (0 <= px) & (px < gray.shape[1]) & (0 <= py) & (py < gray.shape[0])
    px = px.clip(0, gray.shape[1]-1)
    py = py.clip(0, gray.shape[0]-1)
    required = steps <= reach[:, None]
    valid = ((inside & owned[py, px]) | ~required).all(axis=(0, 2)) & (reach <= limit)
    result["profile_count"] = int(valid.sum())
    if valid.sum() < max(5, .55*len(xs)):
        return decision("inconclusive", "insufficient_owned_banks")
    values = gray[py, px].astype(np.float32)
    rise = values - values[:, :, :1]
    # A crisp edge has a concentrated intensity transition. Both a gradual
    # shadow and a one-sided tissue boundary fail the paired edge test.
    # A second nearby split may start before the outermost sample. Measure
    # the intervening bank instead of requiring that final pixel to be bright.
    bank = np.where(required, rise, 0).max(axis=2)
    jump = np.where(required[:, 1:], np.diff(values, axis=2), 0).max(axis=2)
    paired = (bank >= 10).all(axis=0)
    sharp = paired & (jump >= .45*bank).all(axis=0)
    fraction = float(sharp[valid].mean())
    result.update(paired_edge_fraction=round(fraction, 4),
                  two_sided_fraction=round(float(paired[valid].mean()), 4))
    if fraction < .55:
        if paired[valid].mean() >= .55:
            return decision("diffuse_band", "gradual_intensity_change")
        return decision("inconclusive", "weak_opposing_edges")
    # Distinguish a plain line from a variable opening or an actual fork.
    # Only count shape variation along the supported, owned profile sites.
    widths = 2*radius[valid & sharp]-1
    lo, hi = np.percentile(widths, [15, 85])
    result["width_range_px"] = [round(float(lo), 2), round(float(hi), 2)]
    if geometry["endpoint_count"] >= 3 and geometry["branch_point_count"] > 0:
        return decision("split_like", "open_branch_with_paired_edges")
    if hi-lo >= max(1.5, .25*hi):
        return decision("split_like", "variable_opening_with_paired_edges")
    return decision("line_only", "uniform_line_cause_unknown")
