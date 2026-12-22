"""Frame-scoped diagnostic reuse and original-image measurement overlays."""
from __future__ import annotations
from src.inference.inspection_timing import timed

import json
import logging
from time import perf_counter
import cv2
import numpy as np

from src.features.damage import analyze_surface_damage
from src.inference.association import ParentAnchor
from src.inference.mask_ownership import MaskOwnershipConfig, validate_candidate_masks
from src.inference.preprocessing import CropBounds, RuntimeMaskContext, RuntimeMaskSettings, crop_fish, generate_runtime_fish_mask


def rejection_foreground(frame, detection, *, frame_id, neighbors=()):
    """Corroborate a reject track with isolated foreground, without part labels."""
    x1, y1, x2, y2 = detection.bbox
    pad = max(4, round(.15 * min(x2 - x1, y2 - y1)))
    crop, bounds = crop_fish(frame, detection.bbox, padding=pad)
    bbox = (x1 - bounds.x1, y1 - bounds.y1, x2 - bounds.x1, y2 - bounds.y1)
    settings = RuntimeMaskSettings(maximum_dimension=320, maximum_pixels=64_000)
    try:
        mask, metadata = generate_runtime_fish_mask(crop, settings=settings)
        if mask is None or metadata.get("raw_second_component_fraction", 1.) > .02:
            return None
        key = int(detection.track_id)
        candidates = {key: {"mask": mask, "parent_id": key}}
        parents = [ParentAnchor(key, bbox, detection.confidence)]
        ownership = MaskOwnershipConfig()
        result = validate_candidate_masks(candidates, parents, associations=(), frame_shape=crop.shape, config=ownership)[key]
        metrics = result["metrics"]
        if not result["mask_geometry_checks_passed"] or metrics["intended_box_occupancy"] > .95:
            return None
        for other in neighbors:
            if other is detection:
                continue
            l, t, r, b = other.bbox
            left, top = max(0, int(np.floor(l)) - bounds.x1), max(0, int(np.floor(t)) - bounds.y1)
            right = min(bounds.width, int(np.ceil(r)) - bounds.x1)
            bottom = min(bounds.height, int(np.ceil(b)) - bounds.y1)
            if right > left and bottom > top:
                fraction = int(mask[top:bottom, left:right].sum()) / metrics["foreground_pixels"]
                if fraction > ownership.maximum_neighbor_exclusive_fraction:
                    return None
    except (ValueError, cv2.error) as error:
        logging.getLogger(__name__).debug("Reject foreground unavailable for candidate %s: %s", detection.track_id, error)
        return None
    return {"source": "isolated_crop_foreground", "frame_id": frame_id,
            "parent_track_id": key, "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
            "mask_geometry": metrics}


def _parent_damage(frame, bounds: CropBounds, parent_id, *, mask_context=None,
                  parent_context=None, frame_id=None, single_use=False):
    context = mask_context if isinstance(mask_context, RuntimeMaskContext) and mask_context.is_for_frame(frame) else RuntimeMaskContext(frame, frame_id=frame_id)
    flags = dict(parent_context or {})
    name = "surface_damage_v2:" + json.dumps(flags, sort_keys=True, separators=(",", ":"))
    def calculate():
        lookup_started = perf_counter()
        if context.backend == "mobilesam_experimental":
            from src.inference.surface_evidence import measure_owned_surface
            evidence = measure_owned_surface(context._experimental, parent_id, cache_result=not single_use)
            return {**evidence["surface_damage"], "brightness": evidence["brightness"], "oiliness": evidence["oiliness"]}
        else:
            mask, metadata = context.get(parent_id, bounds)
        lookup_ms = round((perf_counter() - lookup_started) * 1000, 3)
        crop = frame[bounds.y1:bounds.y2, bounds.x1:bounds.x2]
        color_started = perf_counter()
        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        color_ms = round((perf_counter() - color_started) * 1000, 3)
        damage_started = perf_counter()
        feature_flags = dict(flags)
        if flags.get("bbox_clipped"):
            native_checks = metadata.get("native_ownership") or metadata.get("ownership") or {}
            native_metrics = native_checks.get("metrics") or {}
            complete_native = (metadata.get("feature_pixels_reliable") is True
                               and native_metrics.get("mask_touches_frame_boundary") is False)
            feature_flags["clipped"] = flags.get("clipped") is True or not complete_native
            feature_flags["bbox_clipping_resolved_by_native_mask"] = complete_native
        if (metadata.get("feature_pixels_reliable") is True
                and not metadata.get("feature_mask_blockers")):
            feature_flags["overlapping"] = False
            feature_flags["bbox_overlap_resolved_by_exclusive_mask"] = bool(flags.get("overlapping"))
        result = analyze_surface_damage(
            rgb,
            mask if mask is not None else np.zeros(crop.shape[:2], dtype=bool),
            mask_source=str(metadata.get("source", "runtime_mask_unavailable")),
            mask_metadata=metadata, parent_context=feature_flags,
        )
        result["mask_support_status"] = "reviewed" if metadata.get("validated") is True else "estimated_exclusive_foreground"
        result["body_region_validated"] = metadata.get("body_region_validated") is True
        result["mask_validated_for_cracks"] = (metadata.get("validated") is True
            and metadata.get("body_region_validated") is True and bool(metadata.get("validation_provenance"))
            and result.get("status") != "unavailable")
        result["severity_calibration_required"] = True
        result.update(mask_metadata=metadata, parent_track_id=parent_id, frame_id=frame_id,
                      coordinate_space="crop_local_native_pixels",
                      crop_bounds=[bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                      performance={"mask_lookup_ms": lookup_ms, "rgb_conversion_ms": color_ms,
                                   "structural_detection_ms": round((perf_counter() - damage_started) * 1000, 3),
                                   "scope": "cached factory execution; cache hits reuse this original evidence"})
        from src.inference.surface_evidence import unavailable_surface_measurements
        result.update(unavailable_surface_measurements(
            reason="Whole-fish pixel ownership is unavailable for this segmentation backend; review a native fish-mask preview.",
            parent_id=parent_id, frame_id=frame_id, frame_shape=frame.shape,
            crop_bounds=[bounds.x1, bounds.y1, bounds.x2, bounds.y2]))
        for location in result.get("locations", []):
            location["frame_bbox"] = [location["x"] + bounds.x1, location["y"] + bounds.y1,
                                      location["x"] + location["width"] + bounds.x1,
                                      location["y"] + location["height"] + bounds.y1]
            location["frame_contours"] = [
                [[x + bounds.x1, y + bounds.y1] for x, y in contour]
                for contour in location.get("contours", [])
            ]
        return result
    # The live caller already holds this one result for rendering and persistence.
    return calculate() if single_use else context.cached_feature(parent_id, bounds, name, calculate)


@timed("supplementary_surface")
def parent_damage(frame, bounds: CropBounds, parent_id, *, mask_context=None,
                  parent_context=None, frame_id=None, single_use=False):
    try:
        return _parent_damage(frame, bounds, parent_id, mask_context=mask_context,
                              parent_context=parent_context, frame_id=frame_id, single_use=single_use)
    except Exception as error:
        logging.getLogger(__name__).warning("Optional damage diagnostics failed for fish %s: %s", parent_id, error)
        from src.inference.surface_evidence import unavailable_surface_measurements
        return {"status": "unavailable", "label": "No reliable evidence", "evidence_state": "No reliable evidence",
                "confidence": None, "severity": "unassessed", "estimated_length_px": None, "locations": [],
                "mask_validated_for_cracks": False, "used_for_grading": False,
                "reason": "surface_diagnostics_failed", "error_type": type(error).__name__,
                "parent_track_id": parent_id, "frame_id": frame_id,
                "coordinate_space": "crop_local_native_pixels",
                "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                "overlay_mask": np.zeros((bounds.height, bounds.width), dtype=np.uint8),
                **unavailable_surface_measurements(
                    reason="surface_diagnostics_failed", parent_id=parent_id, frame_id=frame_id,
                    frame_shape=frame.shape, crop_bounds=[bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                    error_type=type(error).__name__)}


def draw_damage(frame, damage, bounds: CropBounds):
    if damage.get("status") != "suspected": return
    overlay = damage.get("overlay_mask")
    if not isinstance(overlay, np.ndarray) or overlay.ndim != 2: return
    left, top, right, bottom = damage.get("crop_bounds", [bounds.x1, bounds.y1, bounds.x2, bounds.y2])
    target = frame[top:bottom, left:right]
    if target.shape[:2] != overlay.shape: return
    selected = overlay > 0
    # Blend only the selected ROI pixels; no full-frame colour allocation.
    target[selected] = (.65 * target[selected] + .35 * np.array((0, 0, 220))).astype(np.uint8)


def draw_geometry(frame, geometry):
    visual = geometry.get("visualization", {})
    if geometry.get("status") != "measured" or visual.get("measured") is not True or visual.get("coordinate_space") != "original_frame": return
    height, width = frame.shape[:2]
    def points(key, minimum):
        array = np.asarray(visual.get(key, []), dtype=float)
        if array.ndim != 2 or array.shape[1] != 2 or len(array) < minimum or not np.isfinite(array).all(): return None
        if (array[:, 0].min() < 0 or array[:, 1].min() < 0 or array[:, 0].max() >= width or array[:, 1].max() >= height): return None
        return np.rint(array).astype(np.int32)
    for key, color in (("silhouette_boundary", (220, 170, 0)), ("body_region_boundary", (190, 160, 100))):
        vertices = points(key, 3)
        if vertices is not None: cv2.polylines(frame, [vertices], True, color, 1, cv2.LINE_AA)
    for key, color in (("principal_axis", (40, 220, 80)), ("width_axis", (0, 190, 255))):
        vertices = points(key, 2)
        if vertices is None: continue
        cv2.line(frame, tuple(vertices[0]), tuple(vertices[-1]), color, 2, cv2.LINE_AA)
        for endpoint in (vertices[0], vertices[-1]): cv2.circle(frame, tuple(endpoint), 3, color, -1)
    axis = points("principal_axis", 2)
    length, body_width = geometry.get("fish_length_px"), geometry.get("max_body_width_px")
    if axis is not None and isinstance(length, (float, int)) and isinstance(body_width, (float, int)):
        origin = (int(axis[:, 0].min()), max(14, int(axis[:, 1].min()) - 8))
        cv2.putText(frame, f"L {length:.1f}px W {body_width:.1f}px", origin,
                    cv2.FONT_HERSHEY_SIMPLEX, .4, (40, 220, 80), 1, cv2.LINE_AA)
