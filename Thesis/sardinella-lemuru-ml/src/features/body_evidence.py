"""Body-only measurements and opening proposals, never invented defect labels.

The caller supplies exclusive foreground and an associated Body region. A
detector rectangle may restrict that foreground for *descriptive* measurements,
but is not itself a tissue mask or a verified belly location. Holes in a mask
are segmentation voids until a reviewer identifies their cause. Open tears and
exposed flesh can remain foreground and are outside this topological detector.
"""
from __future__ import annotations

import cv2
import numpy as np

from src.features.color import ColorSettings, extract_color_features, rgb_to_hsv
from src.features.fish_surface import pixel_runs
from src.features.texture import TextureSettings, extract_texture_features
from src.features.body_shape_dark import profile_shape_descriptors, dark_region_candidates


BODY_EXTRACTOR_VERSION = "owned_body_measurements_v2"


def measure_associated_body(image_rgb, owned_mask, part, *, metadata=None):
    """Restrict owned pixels to one already associated Model 2 Body proposal."""
    metadata = dict(metadata or {})
    if part is None or owned_mask is None:
        return measure_body_evidence(image_rgb, None, None, metadata=metadata)
    image = np.asarray(image_rgb)
    region = np.zeros(image.shape[:2], np.uint8)
    polygon = getattr(part, "mask", None)
    if polygon is not None:
        points = np.asarray(polygon, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3 or not np.isfinite(points).all():
            raise ValueError("Body polygon must contain finite native pixel coordinates.")
        cv2.fillPoly(region, [np.rint(points).astype(np.int32)], 1)
        metadata["body_region_source"] = "associated_model2_polygon_unreviewed"
    else:
        bounds = np.asarray(part.bbox, dtype=float)
        if bounds.shape != (4,) or not np.isfinite(bounds).all():
            raise ValueError("Body bounds must be finite.")
        x1,y1 = np.floor(bounds[:2]).astype(int)
        x2,y2 = np.ceil(bounds[2:]).astype(int)
        h,w = region.shape
        if min(w,x2) > max(0,x1) and min(h,y2) > max(0,y1):
            region[max(0,y1):min(h,y2), max(0,x1):min(w,x2)] = 1
        metadata["body_region_source"] = "associated_model2_rectangle_window_unreviewed"
    return measure_body_evidence(image, owned_mask, region, metadata=metadata)


def _binary(value, shape, name):
    array = np.asarray(value)
    if array.shape != shape or array.dtype.kind not in "buif" or not np.isfinite(array).all() or not np.isin(array, (0, 1, 255)).all():
        raise ValueError(f"{name} must be a finite binary mask matching the image.")
    return array.astype(bool)


def body_profile(mask):
    """Rotation-aware native Body sections; lengths include one pixel of support.

    Ratios use Body axial extent, not a box dimension or a missing whole-fish
    endpoint. Sections are perpendicular to the Body PCA axis. This is a
    straight-axis descriptor, not a curved anatomical centerline measurement.
    """
    binary = np.asarray(mask, dtype=np.uint8)
    rows, columns = np.nonzero(binary)
    if len(rows) < 3:
        return {"status": "unavailable", "reason": "insufficient_body_pixels", "values": {}}
    points = np.column_stack((columns, rows)).astype(float)
    center = points.mean(axis=0)
    eigenvalues, vectors = np.linalg.eigh(np.cov(points.T, bias=True))
    axis = vectors[:, -1]
    if axis[0] < 0 or (abs(axis[0]) < 1e-12 and axis[1] < 0):
        axis = -axis
    normal = np.array((-axis[1], axis[0]))
    projected = (points - center) @ np.column_stack((axis, normal))
    length = float(np.ptp(projected[:, 0]) + 1.)
    if eigenvalues[-1] <= 0 or length <= 2:
        return {"status": "unavailable", "reason": "insufficient_body_extent", "values": {}}
    bins = np.floor(projected[:, 0] - projected[:, 0].min()).astype(int)
    count = int(bins.max()) + 1
    low, high = np.full(count, np.inf), np.full(count, -np.inf)
    np.minimum.at(low, bins, projected[:, 1]); np.maximum.at(high, bins, projected[:, 1])
    valid = np.isfinite(low)
    indices = np.flatnonzero(valid)
    width = high[valid] - low[valid] + 1.
    position = (indices + .5) / length
    central = (position >= .25) & (position <= .75)
    if not central.any():
        return {"status": "unavailable", "reason": "insufficient_central_sections", "values": {}}
    median = float(np.median(width[central]))
    maximum, p90 = float(width.max()), float(np.quantile(width, .90))
    representative = int(np.flatnonzero(central)[np.argmin(abs(width[central] - median))])
    values = {"body_axial_extent_px": length, "body_max_width_px": maximum,
              "body_central_median_width_px": median, "body_width_p90_px": p90,
              "body_max_width_to_extent": maximum / length,
              "body_median_width_to_extent": median / length,
              "body_p90_width_to_extent": p90 / length,
              "body_area_to_extent_squared": len(points) / length ** 2,
              "body_width_cv": float(np.std(width) / np.mean(width)),
              "body_axis_eigenvalue_ratio": float(eigenvalues[-1] / max(eigenvalues[0], 1e-12))}
    def line(i):
        longitudinal = projected[:, 0].min() + indices[i] + .5
        return [(center + axis * longitudinal + normal * y).tolist() for y in (low[indices[i]], high[indices[i]])]
    shape_values, shape_profile = profile_shape_descriptors(position, width, low[valid], high[valid])
    values.update(shape_values)
    shape_axes=[]
    if shape_profile["status"]=="measured":
        for label,start,stop in (("first_shoulder",.10,.25),("central",.35,.65),("second_shoulder",.75,.90)):
            choices=np.flatnonzero((position>=start)&(position<=stop))
            selected=int(choices[np.argmin(abs(width[choices]-np.median(width[choices])))])
            shape_axes.append({"region":label,"axis":line(selected),"observed_width_px":float(width[selected]),
                               "region_median_width_px":float(np.median(width[choices]))})
    return {"status": "measured", "method": "native_body_pca_perpendicular_sections",
            "values": values, "width_axis": line(int(np.argmax(width))),
            "representative_width_axis": line(representative),
            "principal_axis": [(center + axis * t).tolist() for t in (projected[:, 0].min(), projected[:, 0].max())],
            "shape_profile":shape_profile,"shape_measurement_axes":shape_axes,
            "section_count": len(indices), "longitudinal_gap_count": int((~valid).sum()),
            "interpretation": "Body-only axial ratio; not whole-fish length, physical size, or curved anatomical length."}


def opening_candidates(body_mask, *, excluded_mask=None, belly_region=None):
    """Enclosed mask voids only; neighbor removals can never become holes.

    No darkness, line elongation or grade threshold is used to call a defect.
    Even a void in an explicitly supplied belly region remains unconfirmed.
    """
    body = np.asarray(body_mask, dtype=bool)
    if body.ndim != 2:
        raise ValueError("Body mask must be two-dimensional.")
    excluded = np.zeros_like(body) if excluded_mask is None else _binary(excluded_mask, body.shape, "Excluded pixels")
    belly = None if belly_region is None else _binary(belly_region, body.shape, "Belly region")
    # Flood exterior on a padded image so every border-connected gap is exterior.
    inverse = np.pad((~body).astype(np.uint8), 1, constant_values=1)
    exterior = inverse.copy()
    cv2.floodFill(exterior, None, (0, 0), 2)
    holes = (exterior[1:-1, 1:-1] == 1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(holes.astype(np.uint8), connectivity=8)
    proposals, withheld = [], 0
    display = np.zeros_like(body)
    # One-pixel adjacency catches voids created at an ownership cut as well.
    excluded_near = cv2.dilate(excluded.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    for identity in range(1, n):
        region = labels == identity
        if (region & excluded_near).any():
            withheld += 1
            continue
        x, y, w, h, area = (int(v) for v in stats[identity])
        display |= region
        proposals.append({"candidate_id": len(proposals), "status": "unconfirmed_mask_void",
                          "bbox": [x, y, x+w, y+h], "area_px": area,
                          "area_to_body_pixels": area / max(int(body.sum()), 1),
                          "belly_localization": "inside_supplied_belly_region" if belly is not None and np.all(belly[region]) else "unverified",
                          "confirmed_defect": False})
    return {"status": "candidates_require_review" if proposals else "no_enclosed_void_candidates",
            "method": "enclosed_body_mask_voids_v1", "candidates": proposals,
            "candidate_count": len(proposals), "candidate_area_px": int(display.sum()),
            "ownership_voids_withheld": withheld, "confirmed_defect_count": None,
            "absence_of_defect_established": False, "used_for_grading": False,
            "binary_mask": {"encoding": "row_runs", "shape": list(body.shape), "runs": pixel_runs(display)},
            "limitations": "Does not establish tears, exposed tissue, or acceptable processing openings. Belly location requires a reviewed belly region. Filled segmentation masks can hide real openings."}


def measure_body_evidence(image_rgb, owned_mask, body_region, *, excluded_mask=None,
                          belly_region=None, metadata=None):
    metadata = dict(metadata or {})
    result = {"extractor_version": BODY_EXTRACTOR_VERSION, "status": "unavailable",
              "reference_unit": "independently_graded_body", "used_for_grading": False,
              "calibration_validated": False, "metadata": metadata, "values": {},
              "reason": "owned_foreground_and_associated_body_region_required"}
    if owned_mask is None or body_region is None:
        return result
    image = np.asarray(image_rgb)
    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Body measurements require uint8 RGB pixels.")
    shape = image.shape[:2]
    owned = _binary(owned_mask, shape, "Owned foreground")
    region = _binary(body_region, shape, "Body region")
    excluded = np.zeros(shape, bool) if excluded_mask is None else _binary(excluded_mask, shape, "Excluded pixels")
    body = owned & region & ~excluded
    if not body.any():
        result["reason"] = "no_exclusive_body_pixels"
        return result
    profile = body_profile(body)
    _,_,component_stats,_=cv2.connectedComponentsWithStats(body.astype(np.uint8),connectivity=8)
    largest_fraction=float(component_stats[1:,cv2.CC_STAT_AREA].max()/body.sum())
    # Erode before color/texture measurements: segmentation edges and box cuts
    # are not tissue roughness. The texture implementation also checks neighbors.
    interior = cv2.erode(body.astype(np.uint8), np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    values = dict(profile["values"])
    color_masks = {}
    if interior.any():
        color = extract_color_features(image, interior, ColorSettings(), summary_only=True)
        texture = extract_texture_features(image, interior, TextureSettings())
        values.update({"color."+k: float(v) for k, v in color.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)})
        values.update({"texture."+k: float(v) for k, v in texture.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)})
        hsv = rgb_to_hsv(image.astype(float) / 255.)
        settings = ColorSettings()
        yellow = interior & (hsv[..., 0] >= settings.yellow_hue_min_deg) & (hsv[..., 0] <= settings.yellow_hue_max_deg) & (hsv[..., 1] >= settings.yellow_saturation_min) & (hsv[..., 2] >= settings.yellow_value_min)
        sheen = interior & (hsv[..., 1] <= settings.specular_saturation_max) & (hsv[..., 2] >= settings.specular_value_min)
        color_masks = {name: {"encoding": "row_runs", "shape": list(shape), "runs": pixel_runs(binary)} for name, binary in (("yellow_proxy", yellow), ("specular_proxy", sheen))}
    openings = opening_candidates(body, excluded_mask=excluded | ~region, belly_region=belly_region)
    dark_regions=dark_region_candidates(image,interior)
    values.update({"dark."+key:value for key,value in dark_regions["values"].items()})
    complete_pixels = metadata.get("full_frame_foreground_pixels")
    exclusions_unknown = excluded_mask is None and (
        any(metadata.get(key, 0) for key in ("shared_pixels_excluded", "neighbor_box_pixels_excluded", "ambiguous_pixel_count"))
        or (isinstance(complete_pixels, (int, float)) and complete_pixels != int(owned.sum())))
    if exclusions_unknown:
        openings = {"status": "unavailable", "reason": "ownership_or_crop_exclusion_map_unavailable",
                    "candidate_count": None, "confirmed_defect_count": None,
                    "absence_of_defect_established": False, "used_for_grading": False}
    result.update(status="estimated_measurements", reason="body_mask_and_capture_validation_pending",
                  body_pixel_count=int(body.sum()), interior_pixel_count=int(interior.sum()),
                  largest_body_component_fraction=largest_fraction,
                  values=values, geometry=profile, belly_openings=openings, color_masks=color_masks,
                  dark_regions=dark_regions,
                  body_mask={"encoding": "row_runs", "shape": list(shape), "runs": pixel_runs(body)},
                  texture_region={"encoding": "row_runs", "shape": list(shape), "runs": pixel_runs(interior)},
                  interpretation="Brightness and sheen are image measurements, not automatic Class C evidence. Texture does not establish flawless, damaged, or wrecked tissue without reviewed defect targets.")
    return result
