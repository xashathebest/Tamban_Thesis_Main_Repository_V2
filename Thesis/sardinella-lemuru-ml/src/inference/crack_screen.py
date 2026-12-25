"""Attach same-frame profile evidence without modifying calibrated measurements."""
import cv2
import numpy as np

from src.features.crack_structure import assess_structure, METHOD
from src.features.fish_surface import _geometry


def attach_live_openings(damage, frame, parts, bounds, track_id, frame_id):
    """Reuse the live surface worker's exact owned pixels and original Model 2 parts."""
    from src.features.masked_damage import body_openings, DamageSettings
    from src.inference.inspection_runtime import _part_mask, decode_runs

    brightness = damage.get("brightness") or {}
    meta = brightness.get("mask_metadata") or {}
    if ("body_openings" in damage or bounds is None or not parts or brightness.get("status") != "measured"
            or frame_id is None or track_id is None or damage.get("status") == "unavailable"
            or damage.get("coordinate_space") != "crop_local_native_pixels"
            or brightness.get("coordinate_space") != "crop_local_native_pixels"
            or brightness.get("frame_key") != damage.get("frame_key")
            or meta.get("ownership_ambiguous") or meta.get("surface_eligible") is not True
            or any(row.get("frame_id") != frame_id or row.get("parent_track_id") != track_id
                   for row in (damage, brightness, meta))
            or any(row.get("frame_height_px") != frame.shape[0] or row.get("frame_width_px") != frame.shape[1]
                   for row in (damage, brightness))
            or brightness.get("crop_bounds") != damage.get("crop_bounds")
            or any(getattr(p, "parent_track_id", None) not in (None, track_id) for p in parts)
            or sum(p.region == "Body" and p.confidence >= .25 for p in parts) != 1):
        return
    left, top, right, bottom = brightness["crop_bounds"]
    if (not (0 <= left < right <= frame.shape[1] and 0 <= top < bottom <= frame.shape[0])
            or brightness["owned_mask"]["shape"] != [bottom-top, right-left]):
        return
    owned = decode_runs(brightness["owned_mask"])
    if owned.sum() != brightness["brightness_pixel_count"]:
        return
    origin = (left-bounds.x1, top-bounds.y1)
    body = _part_mask(parts, "Body", owned.shape, origin)
    if body is None:
        return
    head = _part_mask(parts, "Head", owned.shape, origin)
    gray = cv2.cvtColor(frame[top:bottom,left:right], cv2.COLOR_BGR2GRAY).astype(np.float32)
    damage["body_openings"] = body_openings(
        gray, owned, body, head if head is not None else np.zeros_like(owned), DamageSettings(),
        {**meta, "crop_bounds":brightness["crop_bounds"], "frame_width_px":frame.shape[1],
         "frame_height_px":frame.shape[0]})


def screen_native_surface(analysis, frame_bgr, owned, track_id, frame_id):
    """Check exact native support runs. Never infer support from a display box."""
    group = analysis.get("whole_fish_feature_measurements") or {}
    rows = (group.get("surface_evidence") or {}).get("locations") or []
    if not rows:
        return
    meta = group.get("mask_metadata") or {}
    overlay = analysis.get("whole_fish_surface_damage") or {}
    displayed = overlay.get("locations") or []
    offset = group.get("offset_to_frame")
    dx, dy = offset or (0, 0)
    reliable = (offset is not None and meta.get("parent_track_id") == track_id and track_id is not None
                and meta.get("frame_id") == frame_id and frame_id is not None
                and meta.get("frame_pixels_sha256") and meta.get("feature_pixels_reliable") is True
                and meta.get("parent_isolation_reliable") is True
                and not any(meta.get(k) for k in ("stale_source_frame", "feature_mask_blockers",
                            "ownership_ambiguous", "feature_mask_partial_crop", "clipped", "shared_pixels_excluded"))
                and (meta.get("source_frame_quality") or {}).get("usable") is not False
                and isinstance(owned, np.ndarray) and owned.dtype == bool and owned.shape == frame_bgr.shape[:2])
    for index, row in enumerate(rows):
        fallback = dict(method=METHOD, finding="inconclusive", damage_cause_verified=False,
                        reason="unreliable_source" if not reliable else "invalid_pixel_support")
        proof = fallback
        if reliable:
            try:
                proof = _profile(frame_bgr, owned, row, dx, dy) or fallback
            except (ValueError, KeyError, TypeError, IndexError, cv2.error):
                # Missing optional geometry cannot prevent a measurement or imply a split.
                proof = fallback
        row["crack_structure"] = dict(proof, frame_id=frame_id, parent_track_id=track_id,
                                      frame_pixels_sha256=meta.get("frame_pixels_sha256"))
        # Display geometry is an independently translated copy made by the
        # original producer. Only attach to its corresponding source row.
        if (index < len(displayed) and overlay.get("frame_id") == frame_id
                and overlay.get("parent_track_id") == track_id
                and displayed[index].get("x") == row.get("x", 0)+dx
                and displayed[index].get("y") == row.get("y", 0)+dy):
            displayed[index]["crack_structure"] = row["crack_structure"].copy()


def _profile(frame, owned, row, dx, dy):
    x, y, w, h = (row[k] for k in ("x", "y", "width", "height"))
    left, top = x+dx, y+dy
    if not (0 <= left < left+w <= owned.shape[1] and 0 <= top < top+h <= owned.shape[0]):
        return None
    region = np.zeros((h, w), bool)
    for r, lo, end in row["support_runs"]:
        if not (y <= r < y+h and x <= lo < end <= x+w):
            return None
        region[r-y, lo-x:end-x] = True
    if not region.any() or region.sum() != row["area_px"] or not owned[top:top+h, left:left+w][region].all():
        return None
    skeleton, geometry = _geometry(region)
    # Include both banks. No interpolation, scaling or normalized color input.
    x0, y0 = max(0, left-96), max(0, top-96)
    roi = np.s_[y0:top+h+96, x0:left+w+96]
    gray = cv2.cvtColor(frame[roi], cv2.COLOR_BGR2GRAY)
    return assess_structure(gray, owned[roi], region, skeleton, geometry, left-x0, top-y0)
