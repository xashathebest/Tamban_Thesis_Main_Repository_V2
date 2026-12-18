"""Research artifacts from exact retained pixels; never feed export work into grading."""
from __future__ import annotations

import hashlib
import io
import cv2
import numpy as np

from src.features.color import rgb_to_hsv
from src.features.texture import (TextureSettings, _validate_inputs, masked_glcm,
                                  glcm_features, uniform_lbp_histogram)
from src.inference.feature_pixels import mask_runs


PROTOCOL = "research_native_owned_pixels_v1"


def pixel_table(frame, mask):
    """Lossless per-pixel RGB and full-precision HSV with original coordinates."""
    rows, columns = np.nonzero(mask)
    rgb = frame[rows, columns, ::-1].copy()
    hsv = rgb_to_hsv(rgb.reshape(-1, 1, 3).astype(np.float64)/255.).reshape(-1, 3)
    stream = io.BytesIO()
    np.savez_compressed(stream, x=columns.astype(np.int32), y=rows.astype(np.int32), rgb=rgb, hsv=hsv)
    return stream.getvalue()


def retain_candidate_mask(context, parent_id):
    """Capture the unedited SAM output independently of ownership approval."""
    experimental = getattr(context, "_experimental", None)
    if experimental is None or not experimental.is_current():
        return None
    candidate = experimental.candidates.get(parent_id, {})
    mask = candidate.get("mask")
    if not isinstance(mask, np.ndarray) or mask.shape != experimental.frame.shape[:2]:
        return None
    return {"scope": "raw_mobilesam_candidate_before_ownership_exclusions",
            "coordinate_space": "original_frame", "support_encoding": "native_row_runs_y_x0_x1_half_open",
            "frame_height_px": mask.shape[0], "frame_width_px": mask.shape[1],
            "frame_id": experimental.frame_id, "parent_track_id": parent_id,
            "sample_pixel_count": int(np.count_nonzero(mask)), "support_runs": mask_runs(mask != 0),
            "frame_pixels_sha256": hashlib.sha256(memoryview(np.ascontiguousarray(experimental.frame))).hexdigest(),
            "ownership_approved": False, "used_for_grading": False,
            "interpretation": "Unedited model output, including any conflicts. Not verified ground truth."}


def decode_runs(record, shape):
    """Strict, lossless row-run decoding. Never substitute rectangles/contours."""
    if record.get("coordinate_space") != "original_frame":
        raise ValueError("mask_coordinate_space_not_original_frame")
    height, width = shape
    if (record.get("frame_height_px"), record.get("frame_width_px")) != (height, width):
        raise ValueError("mask_source_dimensions_mismatch")
    runs = record.get("support_runs")
    if not isinstance(runs, list):
        raise ValueError("lossless_mask_runs_not_retained")
    mask = np.zeros((height, width), np.uint8)
    last_y, last_x = -1, -1
    for run in runs:
        if (not isinstance(run, list) or len(run) != 3
                or any(isinstance(v, bool) or not isinstance(v, int) for v in run)):
            raise ValueError("invalid_mask_run")
        y, x0, x1 = run
        if not (0 <= y < height and 0 <= x0 < x1 <= width):
            raise ValueError("mask_run_outside_source")
        if y < last_y or y == last_y and x0 < last_x:
            raise ValueError("mask_runs_overlap_or_are_unordered")
        mask[y, x0:x1] = 1
        last_y, last_x = y, x1
    expected = record.get("sample_pixel_count")
    if expected is not None and expected != int(mask.sum()):
        raise ValueError("mask_pixel_count_mismatch")
    return mask


def pixel_distributions(frame, mask):
    """Full integer RGB/HSV histograms, joint HS, native GLCM and LBP."""
    ys, xs = np.nonzero(mask)
    if not len(xs):
        raise ValueError("empty_owned_sample")
    bounds = [int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1]
    x0, y0, x1, y1 = bounds
    rgb = frame[y0:y1, x0:x1, ::-1].copy()
    support = mask[y0:y1, x0:x1].astype(bool)
    values = rgb_to_hsv(rgb[support].astype(np.float64).reshape(-1, 1, 3)/255.).reshape(-1, 3)
    # One-degree hue bins and all 256 saturation/value bins; counts, not a
    # sampled/approximated percentile representation. RGB bytes remain exact.
    hist = {}
    for name, channel, edges in (("hue_degrees", values[:, 0], np.arange(361)),
                                 ("saturation", values[:, 1], np.linspace(0, 1, 257)),
                                 ("value", values[:, 2], np.linspace(0, 1, 257))):
        counts, bins = np.histogram(channel, bins=edges)
        hist[name] = {"bin_edges": bins.tolist(), "counts": counts.tolist()}
    for i, name in enumerate(("red", "green", "blue")):
        hist[name] = {"bin_values": list(range(256)),
                      "counts": np.bincount(rgb[..., i][support], minlength=256).tolist()}
    joint, hue_edges, saturation_edges = np.histogram2d(values[:, 0], values[:, 1],
        bins=(np.arange(361), np.linspace(0, 1, 257)))
    gray, binary = _validate_inputs(rgb, support)
    settings = TextureSettings()
    matrix, pairs = masked_glcm(gray, binary, levels=settings.glcm_levels, distance=settings.glcm_distance)
    lbp, centers = uniform_lbp_histogram(gray, binary)
    return {"protocol": PROTOCOL, "derived_at_export": True, "used_for_grading": False,
            "sample_pixel_count": len(xs), "coordinate_space": "original_frame", "crop_bounds": bounds,
            "histograms": hist, "hue_saturation_joint": {"counts": joint.astype(int).tolist(),
                "hue_edges_degrees": hue_edges.tolist(), "saturation_edges": saturation_edges.tolist()},
            "glcm": {"matrix": matrix.tolist(), "valid_pair_count": pairs, "symmetric": True,
                "levels": settings.glcm_levels, "distance_px": settings.glcm_distance,
                "offsets_row_column": [[0, 1], [1, 0], [1, 1], [-1, 1]],
                "gray_definition": "0.2126 R + 0.7152 G + 0.0722 B in [0,1]",
                "features": glcm_features(matrix) if pairs else None,
                "unavailable_reason": None if pairs else "no_owned_pixel_pairs"},
            "lbp": {"histogram": lbp.tolist() if centers else None, "valid_center_count": centers,
                "method": "existing_uniform_lbp_histogram_8_neighbors_10_bins",
                "unavailable_reason": None if centers else "no_complete_owned_3x3_neighborhoods"}}


def geometry_detail(mask, recorded):
    """Reproduce the current native spine and every perpendicular transect.

    This is derived evidence, never an approval or a replacement for recorded
    dimensions. Work on the exact bounding crop, matching the producer's input.
    """
    from src.inference.fish_geometry import _aligned_profile
    from src.inference.whole_fish_measurements import silhouette_geometry
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return {"status": "unavailable", "reason": "empty_owned_sample"}
    # The producer normally uses the full frame. PCA translation is invariant,
    # but rotation rasterization is not: retain the original canvas exactly.
    supported, raw, drawing, reason = silhouette_geometry(mask.astype(bool))
    if not supported:
        return {"status": "unavailable", "reason": reason, "derived_at_export": True}
    profile, columns, _, fitted, transform, _, _ = _aligned_profile(mask.astype(np.uint8))
    aligned = cv2.warpAffine(mask, transform, tuple(reversed(profile['aligned_mask_shape'])), flags=cv2.INTER_NEAREST)
    mapped = fitted @ transform[:, :2].T + transform[:, 2]
    for i, column in enumerate(columns):
        row = int(round(mapped[i, 1]))
        if not 0 <= row < aligned.shape[0] or not aligned[row, column]:
            rows = np.flatnonzero(aligned[:, column])
            mapped[i, 1] = rows[np.argmin(np.abs(rows-mapped[i, 1]))]
    inverse = cv2.invertAffineTransform(transform)
    path = mapped @ inverse[:, :2].T + inverse[:, 2]
    h, w = mask.shape
    def inside(points):
        pixels = np.rint(points).astype(int)
        valid = (pixels[:, 0] >= 0) & (pixels[:, 0] < w) & (pixels[:, 1] >= 0) & (pixels[:, 1] < h)
        result = np.zeros(len(points), bool)
        result[valid] = mask[pixels[valid, 1], pixels[valid, 0]] != 0
        return result
    for i in np.flatnonzero(~inside(path)):
        px, py = np.rint(path[i]).astype(int)
        left, top = max(0, px-2), max(0, py-2)
        yy, xx = np.nonzero(mask[top:min(h, py+3), left:min(w, px+3)])
        if not len(xx):
            return {"status": "unavailable", "reason": "unsupported_centerline_point"}
        options = np.column_stack((xx+left, yy+top))
        path[i] = options[np.argmin(np.linalg.norm(options-path[i], axis=1))]
    tangent = np.gradient(fitted, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    radii = np.arange(0, np.hypot(h, w)+1, .5)
    transects = []
    for i, (point, direction) in enumerate(zip(path, normal)):
        spans = []
        for sign in (-1, 1):
            hits = np.flatnonzero(inside(point+radii[:, None]*direction*sign))
            spans.append(float(radii[hits[-1]]) if len(hits) else 0.)
        endpoints = [point-direction*spans[0], point+direction*spans[1]]
        transects.append({"index": i, "fraction": i/max(1, len(path)-1), "center": point.tolist(),
            "tangent_unit": tangent[i].tolist(), "normal_unit": direction.tolist(),
            "endpoints": np.asarray(endpoints).tolist(), "width_px": sum(spans)+1.})
    recorded_length, recorded_width = recorded.get("length_px"), recorded.get("width_px")
    matches = (isinstance(recorded_length, (int, float)) and isinstance(recorded_width, (int, float))
               and abs(raw['fish_length_px']-recorded_length) < .05
               and abs(raw['max_perpendicular_width_px']-recorded_width) < .05)
    found, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    return {"status": "derived", "protocol": "research_native_spine_normal_transects_v1",
            "derived_at_export": True, "used_for_grading": False, "coordinate_space": "original_frame",
            "matches_recorded_dimensions": matches, "original_measurement_validated": False,
            "recorded_dimensions": {"length_px": recorded_length, "width_px": recorded_width},
            "recomputed_measurements": raw, "centerline": path.tolist(), "transects": transects,
            "measurement_endpoints": {"length": [path[0].tolist(), path[-1].tolist()], "maximum_width": drawing['width_axis']},
            "contours": [item.reshape(-1, 2).tolist() for item in found],
            "contour_hierarchy": hierarchy[0].tolist() if hierarchy is not None else []}
