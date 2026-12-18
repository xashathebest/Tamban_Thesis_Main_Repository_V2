"""Localize the two visible ends in native coordinates. No grade information."""
from collections.abc import Mapping

import cv2
import numpy as np


def _anterior_margin(frame, mask, tip, outward, width):
    """Check the exterior gap to a nearby edge, only in front of a possible cut.

    A dark strip may be a foreground obstruction or a dark background. Neither
    establishes absence. Only a visibility hold can result from this check.
    """
    if (not isinstance(frame, np.ndarray) or frame.shape != (*mask.shape, 3)
            or frame.dtype != np.uint8 or not width or not np.isfinite(width) or width <= 0):
        return {}
    from src.inference.whole_fish_normalization import MIN_EXPOSURE_V90

    radius = int(np.ceil(width / 2))
    probes = []
    for dim, direction in enumerate(outward):
        if not direction:
            continue
        # Coordinates use x, y. Slice along the outward direction from the
        # terminal pixel to the frame edge, spanning one Body width.
        length = mask.shape[1 - dim]
        start = int(round(tip[dim]))
        center = int(round(tip[1 - dim]))
        gap = length - 1 - start if direction > 0 else start
        if not 0 < gap <= radius:
            continue
        along = slice(start + 1, None) if direction > 0 else slice(0, start)
        across = slice(max(0, center - radius), center + radius + 1)
        roi = (across, along) if dim == 0 else (along, across)
        pixels = frame[roi][mask[roi] == 0]
        if not len(pixels):
            continue
        exposure = float(np.quantile(pixels.max(axis=1), .9)) / 255.
        probes.append(dict(edge=(("left", "right"), ("top", "bottom"))[dim][int(direction > 0)],
                           gap_px=gap, exterior_pixels=len(pixels), exposure_v90=exposure,
                           underexposed=exposure < MIN_EXPOSURE_V90))
    return dict(anterior_margins=probes, anterior_margin_underexposed=any(
        probe["underexposed"] for probe in probes)) if probes else {}


def endpoint_review(mask, metadata, measurements, native_context, endpoint, parts):
    result = {"ends": [], "anterior": None, "verified_posterior_contact_only": False}
    shape = metadata.get("native_frame_shape")
    if not isinstance(mask, np.ndarray) or mask.ndim != 2 or not isinstance(shape, (list, tuple)) or len(shape) != 2:
        return result
    bounds = metadata.get("crop_bounds", [0, 0, shape[1], shape[0]])
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4 or not all(isinstance(v, (int, np.integer)) for v in (*bounds, *shape)):
        return result
    x, y, right, bottom = bounds
    if not (0 <= x < right <= shape[1] and 0 <= y < bottom <= shape[0] and mask.shape == (bottom-y, right-x)):
        return result
    axis = np.asarray(measurements.get("orientation_axis_vector"), dtype=float)
    if axis.shape != (2,) or not np.isfinite(axis).all() or not np.linalg.norm(axis):
        return result
    points = cv2.findNonZero(np.ascontiguousarray(mask, dtype=np.uint8))
    if points is None:
        return result
    points = points.reshape(-1, 2) + np.array([x, y])
    projected = points @ axis
    span = np.ptp(projected)
    if span <= 0:
        return result
    position = (projected - projected.min()) / span
    contact = ((points[:, 0] == 0) | (points[:, 1] == 0) |
               (points[:, 0] == shape[1]-1) | (points[:, 1] == shape[0]-1))
    names = ("minimum_projection", "maximum_projection")
    # Use the existing longitudinal quarters from anatomical_clipping.
    for name, distance in zip(names, (position, 1-position)):
        zone = distance <= .25
        tip = points[distance <= 1 / span].mean(0)
        result["ends"].append(dict(axis=name, xy=tip.round(2).tolist(),
                                   frame_contact=bool(contact[zone].any())))
    cut = measurements.get("cut_end_axis")
    tail = measurements.get("tail_anterior_end")
    anterior = (tail or cut) if measurements.get("anatomical_orientation_reliable") else None
    # For intact fish the actual Head takes priority over a cut-like silhouette.
    if len(parts) == 1 and measurements.get("head_pixels"):
        head = parts[0]
        box = head["bbox"] if isinstance(head, Mapping) else head.bbox
        center = np.asarray(box).reshape(2, 2).mean(0) + [x, y]
        anterior = names[int(center @ axis > (projected.min() + projected.max()) / 2)]
    result.update(anterior=anterior, middle_contact=bool(contact[(position > .25) & (position < .75)].any()),
                  frame_shape=list(shape), coordinate_space="original_frame")
    if not isinstance(native_context, Mapping) or endpoint.get("native_owner_verified") is not True:
        return result
    identity = native_context.get("parent_id")
    candidates = native_context.get("candidates")
    if not isinstance(candidates, Mapping) or not isinstance(candidates.get(identity), Mapping):
        return result
    candidate = candidates[identity]
    native = candidate.get("mask")
    if (not isinstance(native, np.ndarray) or native.shape != tuple(shape)
            or metadata.get("parent_track_id", identity) != identity
            or metadata.get("expected_parent_id", identity) != identity
            or not np.array_equal(native[y:bottom, x:right] != 0, mask != 0)
            or np.count_nonzero(native) != len(points)):
        return result
    contour, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    result.update(native_mask_matches=True, parent_id=identity, outline=(cv2.approxPolyDP(max(contour, key=cv2.contourArea),
                  1., True).reshape(-1, 2) + [x, y]).tolist())
    if anterior not in names:
        return result
    head, posterior = result["ends"][names.index(anterior)], result["ends"][1-names.index(anterior)]
    result.update(head_contact=head["frame_contact"], tail_contact=posterior["frame_contact"])
    if not parts and cut == anterior and not head["frame_contact"]:
        result.update(_anterior_margin(native_context.get("frame"), native, head["xy"],
                                      axis if anterior == names[1] else -axis,
                                      measurements.get("representative_body_width_px")))
    # The mask and the independent native recheck must agree, and a Tail
    # landmark must establish polarity independently of the apparent cut.
    result["verified_posterior_contact_only"] = bool(
        posterior["frame_contact"] and not head["frame_contact"] and not result["middle_contact"]
        and tail == cut == anterior and measurements.get("tail_pixels")
        and endpoint.get("verified") and endpoint.get("clear") and endpoint.get("anterior_end") == anterior
        and endpoint.get("parent_id") == identity and not metadata.get("head_out_of_frame")
        and not metadata.get("head_occluded"))
    return result

