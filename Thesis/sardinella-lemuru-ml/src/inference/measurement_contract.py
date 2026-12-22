"""Projection of recorded producer facts. This module has no decision authority."""
from math import isfinite

import cv2
import numpy as np

from src.inference.inspection_timing import timed


def _number(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


@timed("brightness")
def project_brightness(analysis):
    whole = analysis.get("whole_fish_feature_measurements") or {}
    color = (whole.get("features") or {}).get("color") or {}
    meta = whole.get("mask_metadata") or {}
    value = (color.get("raw_measurements") or {}).get("mean_value")
    existing = analysis.get("brightness") or {}
    source = analysis.get("inspection_source") or {}
    if (color.get("measurement_reliable") is True and _number(value) and 0 <= value <= 1
            and meta.get("feature_pixels_reliable") is True and not meta.get("feature_mask_blockers")
            and not meta.get("stale_source_frame") and not meta.get("context_reliability_reasons")
            and meta.get("parent_track_id") is not None and meta.get("parent_track_id") == analysis.get("fish_id")
            and meta.get("frame_id") is not None and source.get("frame_id", meta["frame_id"]) == meta["frame_id"]):
        shape = meta.get("native_frame_shape")
        h, w = shape[:2] if isinstance(shape, (tuple, list)) and len(shape) >= 2 else (None, None)
        if source.get("frame_width_px", w) != w or source.get("frame_height_px", h) != h:
            return
        # A separate surface pass may describe a different crop. Do not mix
        # its percentiles, coverage or reliability with this native mean.
        if existing and existing.get("measurement_method") != "exclusive_native_hsv_v_mean":
            analysis.setdefault("surface_brightness", existing)
        count = whole.get("sample_pixel_count")
        analysis["brightness"] = {
            "status": "measured", "mean_brightness": 100 * value,
            "brightness_pixel_count": count, "units": "percent_of_255", "used_for_grading": False,
            "measurement_reliability": "partial_visible_fish" if meta.get("clipped") else
                                       "limited_ownership" if meta.get("shared_pixels_excluded") else
                                       "reviewed_mask" if meta.get("ownership_manually_verified") else "estimated_mask",
            "raw_measurements": {"mean_brightness": 100 * value, "brightness_pixel_count": count},
            "measurement_method": "exclusive_native_hsv_v_mean", "unit": "percent",
            "scope": "exclusive_visible_specimen", "sample_pixel_count": whole.get("sample_pixel_count"),
            "frame_id": meta["frame_id"], "parent_track_id": meta["parent_track_id"],
            "frame_width_px": w, "frame_height_px": h, "measurement_reliable": True,
            "interpretation": "Mean HSV value. Reflectance and chemical composition are not inferred."}


def retain_sampling_mask(analysis, mask, meta):
    """Keep the lossless sample for later diagnostics without building color maps."""
    from src.inference.feature_pixels import mask_runs
    if (mask is None or not meta.get("feature_pixels_reliable") or meta.get("feature_mask_blockers")
            or meta.get("stale_source_frame") or not mask.any()):
        return
    x, y, w, h = cv2.boundingRect(mask.view(np.uint8))
    analysis["whole_fish_mask_overlay"] = {
        "support_encoding": "native_row_runs_y_x0_x1_half_open",
        "support_runs": mask_runs(mask[y:y+h, x:x+w], x, y),
        "coordinate_space": "original_frame", "feature_pixels_reliable": True,
        "frame_height_px": mask.shape[0], "frame_width_px": mask.shape[1],
        "frame_pixels_sha256": meta.get("frame_pixels_sha256"),
        "frame_id": meta.get("frame_id"), "parent_track_id": meta.get("parent_track_id"),
        "sample_pixel_count": int(np.count_nonzero(mask)), "scope": meta.get("measurement_scope")}


def geometry_summary(analysis):
    whole = analysis.get("whole_fish_feature_measurements") or {}
    size = (whole.get("features") or {}).get("size") or {}
    body = analysis.get("scoped_body_geometry") or {}
    raw = size.get("raw_measurements") or {}
    br = body.get("raw_measurements") or {}
    meta = whole.get("mask_metadata") or {}
    measured = (size.get("measurement_reliable") is True and _number(raw.get("fish_length_px"))
                and _number(raw.get("max_perpendicular_width_px")) and raw["fish_length_px"] > 0
                and raw["max_perpendicular_width_px"] > 0 and not meta.get("stale_source_frame")
                and not meta.get("feature_mask_blockers") and not meta.get("context_reliability_reasons")
                and meta.get("feature_pixels_reliable") is not False)
    association = (analysis.get("quality_inference") or {}).get("association") or {}
    complete = (measured and not association.get("ambiguous") and not meta.get("feature_mask_partial_crop")
                and not meta.get("shared_pixels_excluded") and meta.get("full_fish_measurements_allowed") is not False
                and {"Head", "Body", "Tail"} <= set(analysis.get("observed_regions") or ())
                and not any(str(r).startswith("RJ_CONFIRMED_") for r in analysis.get("reason_codes") or ())
                and not (whole.get("mask_metadata") or {}).get("clipped"))
    component = ((analysis.get("supporting_feature_fusion") or {}).get("components") or {}).get("size") or {}
    used = component.get("used_in_final_decision") is True
    return dict(visible_length_px=raw.get("fish_length_px") if measured else None,
                visible_max_width_px=raw.get("max_perpendicular_width_px") if measured else None,
                visible_geometry_reliable=measured, whole_fish_reliable=complete,
                whole_fish_length_px=raw.get("fish_length_px") if complete else None,
                whole_fish_width_px=raw.get("max_perpendicular_width_px") if complete else None,
                body_length_px=br.get("body_region_length_px"), body_width_px=br.get("body_region_max_width_px"),
                body_height_to_width_ratio=br.get("body_height_to_width_ratio"),
                body_reliable=body.get("measurement_reliable") is True and body.get("complete_anatomical_extent") is True,
                body_scope=body.get("measurement_scope"), body_method=body.get("measurement_method"),
                grading_geometry_used=used, grading_geometry_scope=component.get("measurement_scope") if used else None,
                grading_geometry_method=component.get("measurement_method") if used else None)


def color_summary(analysis):
    """Keep exposure and reflection separate from visual discoloration proxies."""
    whole = analysis.get("whole_fish_feature_measurements") or {}
    profile = whole.get("experimental_color_profile") or {}
    meta = whole.get("mask_metadata") or {}
    ready = (meta.get("feature_pixels_reliable") is True and not meta.get("feature_mask_blockers")
             and not meta.get("context_reliability_reasons") and not meta.get("stale_source_frame")
             and meta.get("parent_track_id") == analysis.get("fish_id") and meta.get("frame_id") is not None)
    if not ready or not profile:
        return {"status": "unavailable", "cause_verified": False}
    return {"status": "descriptive", "cause_verified": False,
            "sampling_method": profile.get("method"), "sample_count": profile.get("native_sample_pixel_count"),
            "diffuse_interior": profile.get("diffuse_interior"),
            "specular_fraction": profile.get("specular_ratio_proxy"),
            "diffuse_yellow_fraction": profile.get("yellow_nonspecular_fraction"),
            "diffuse_brown_fraction": profile.get("brown_nonspecular_fraction"),
            "relative_dark_fraction": profile.get("dark_nonspecular_fraction"),
            "regional_diffuse_yellow": profile.get("regional_yellow_fraction"),
            "white_balance_reference": profile.get("white_balance_reference"),
            "interpretation": "Lighting, natural pigment and exposed flesh can affect these fractions. "
                              "Discoloration severity and chemical oil or moisture content are unverified."}


def damage_summary(analysis):
    whole = analysis.get("whole_fish_feature_measurements") or {}
    crack = (whole.get("features") or {}).get("crack") or {}
    surface = whole.get("surface_evidence") or {}
    comp = ((analysis.get("supporting_feature_fusion") or {}).get("components") or {}).get("crack") or {}
    structural = (analysis.get("feature_fusion") or {}).get("structural") or {}
    meta = whole.get("mask_metadata") or {}
    confirmed = (structural.get("severity_validated") is True and structural.get("source_bound") is True
                 and structural.get("status") == "confirmed" and structural.get("calibration_status") == "Calibrated"
                 and structural.get("evidence_source") == "validated_automatic_measurement"
                 and bool(structural.get("policy_id")) and bool(structural.get("validation_provenance"))
                 and structural.get("severity") in {"minor", "moderate", "major"}
                 and structural.get("parent_track_id") == analysis.get("fish_id")
                 and structural.get("frame_id") == meta.get("frame_id") and bool(meta.get("frame_pixels_sha256"))
                 and structural.get("frame_pixels_sha256") == meta["frame_pixels_sha256"])
    if confirmed:
        status = "confirmed_" + str(structural.get("severity"))
    elif crack.get("error") or whole.get("error") or surface.get("status") == "error":
        status = "extraction_failed"
    elif (whole.get("status") == "deferred" or not crack
          or crack.get("measurement_reason") == "native_diagnostic_not_required_by_active_policy"):
        status = "not_inspected"
    elif (meta.get("source_frame_quality") or {}).get("usable") is False:
        status = "insufficient_image_quality"
    elif (not meta.get("feature_pixels_reliable") or meta.get("feature_mask_blockers")
          or meta.get("stale_source_frame") or meta.get("context_reliability_reasons")):
        status = "insufficient_mask"
    elif crack.get("measurement_reliable") is not True:
        status = "insufficient_surface_support"
    elif surface.get("status") == "not_detected":
        status = "inspected_no_candidates"
    else:
        status = "uncertain_candidates"
    raw = crack.get("raw_measurements") or {}
    area = raw.get("candidate_area_to_fish_area")
    candidates = surface.get("locations") or []
    visible = geometry_summary(analysis)
    width = visible["visible_max_width_px"]
    length = visible["visible_length_px"]
    return dict(status=status, cause_validated=confirmed, candidate_count=raw.get("candidate_count"),
                candidate_area_percent=100 * area if _number(area) else None,
                measurement_reason=crack.get("measurement_reason"), grade_exclusion=comp.get("exclusion_reason"),
                calibration_validated=comp.get("calibration_validated") is True,
                applied=comp.get("used_in_final_decision") is True,
                reliability_factor=comp.get("measurement_reliability"),
                candidate_coordinate_space="tight_mask_local_px", offset_to_frame=whole.get("offset_to_frame"),
                candidates=[dict(x=c.get("x"), y=c.get("y"), rgb_support=c.get("original_rgb_support_fraction"),
                                 detector_confidence=c.get("confidence"), confidence_kind=c.get("confidence_kind"),
                                 relative_median_width=c["median_width_px"]/width if width and c.get("median_width_px") else None,
                                 relative_length=c["estimated_length_px"]/length if length and c.get("estimated_length_px") else None,
                                 relative_mean_width=c["area_px"]/c["skeleton_length_px"]/width
                                 if width and c.get("skeleton_length_px") and c.get("area_px") else None)
                            for c in candidates])


def project_measurements(analysis):
    if not analysis.get("whole_fish_feature_measurements"):
        return
    project_brightness(analysis)
    geometry = analysis["geometry_summary"] = geometry_summary(analysis)
    analysis["color_summary"] = color_summary(analysis)
    analysis["damage_summary"] = damage_summary(analysis)
    segmentation = analysis.get("segmentation") or {}
    whole = analysis["whole_fish_feature_measurements"]
    association = (analysis.get("quality_inference") or {}).get("association") or {}
    analysis["measurement_quality"] = {
        "model1_confidence": (analysis.get("model1_detection") or {}).get("confidence"),
        "association_ambiguous": association.get("ambiguous"),
        "exclusive_pixels_reliable": (whole.get("mask_metadata") or {}).get("feature_pixels_reliable"),
        "body_pixels_reliable": ((analysis.get("body_feature_measurements") or {}).get("mask_metadata") or {}).get("feature_pixels_reliable"),
        "whole_geometry_reliable": geometry["whole_fish_reliable"], "body_geometry_reliable": geometry["body_reliable"],
        "research_mask_checks_passed": segmentation.get("engineering_checks_passed"),
        "research_mask_reasons": segmentation.get("reasons", []),
        "annotation_verified": (whole.get("mask_metadata") or {}).get("ownership_manually_verified") is True,
        "native_whole_features": {k: v.get("measurement_reliable") for k, v in (whole.get("features") or {}).items()},
        "features": {k: v.get("measurement_reliable") for k, v in (whole.get("features") or {}).items()}}
    # The selected observation may use Body pixels, a normalized whole-fish
    # descriptor or a retained frame instead of the native diagnostic.
    components = (analysis.get("supporting_feature_fusion") or {}).get("components") or {}
    for name, entry in components.items():
        if name != "model2" and "measurement_reliable" in entry:
            analysis["measurement_quality"]["features"][name] = entry["measurement_reliable"]
