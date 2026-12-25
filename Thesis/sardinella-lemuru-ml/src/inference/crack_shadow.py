"""Offline/shadow eligibility experiment. Nothing in the grading policy consumes this report."""
from math import hypot, isfinite
from src.inference.experimental_support_policy import _surface_locations


def continuity(points):
    # Largest connected fraction of the original 8-neighbour skeleton.
    remaining = {tuple(p) for p in points}
    total, largest = len(remaining), 0
    if total >= 512:  # the detector may have subsampled the graph
        return None
    while remaining:
        todo = [remaining.pop()]
        size = 0
        while todo:
            x, y = todo.pop()
            size += 1
            for i in range(x-1, x+2):
                for j in range(y-1, y+2):
                    if (i, j) in remaining:
                        remaining.remove((i, j))
                        todo.append((i, j))
        largest = max(largest, size)
    return largest / total if total else None


def assess(analysis, identity, frame_id, previous=None, annotation=None):
    """A manual label must bind the exact pixels, owner and candidate. No grade writes."""
    fusion = analysis.get("supporting_feature_fusion") or {}
    crack = (fusion.get("components") or {}).get("crack") or {}
    h = crack.get("crack_hypothesis") or {}
    if not h:
        return None
    scope = h.get("location_scope")
    group = analysis.get("whole_fish_feature_measurements") or {}
    meta = group.get("mask_metadata") or {}
    digest = meta.get("frame_pixels_sha256")
    number = h.get("largest_candidate_number") or 0
    locations = _surface_locations(analysis, scope)
    row = locations[number-1] if 0 < number <= len(locations) else None
    connected = continuity((row or {}).get("skeleton_points") or [])
    width, span = h.get("relative_line_width"), h.get("span_width_fraction")
    key = dict(identity=identity, frame_id=frame_id, pixels=digest, candidate=number)
    blockers = []
    structure = (row or {}).get("crack_structure")
    if structure:
        from src.inference.experimental_support_policy import _structure_supported
        if not _structure_supported(row, meta, identity):
            blockers.append("split_structure_not_supported")
    if (scope != "whole_fish_exclusive_native_mask" or not row or not digest
            or frame_id != fusion.get("feature_observation_frame_id") or frame_id != meta.get("frame_id")
            or identity != meta.get("parent_track_id") or not meta.get("feature_pixels_reliable")
            or not meta.get("parent_isolation_reliable") or meta.get("clipped")
            or not crack.get("measurement_reliable") or not crack.get("eligible")):
        blockers.append("unreliable_or_different_source")
    if h.get("line_geometry_consistent") is not True:
        blockers.append("inconsistent_geometry")
    if connected is None or connected < .75:
        blockers.append("fragmented_or_unavailable_skeleton")
    if not (isinstance(width, (float, int)) and isfinite(width) and 0 < width <= .10
            and h.get("meets_class_b_size") is True):
        blockers.append("relative_width_or_span")
    center = None
    bounds = meta.get("full_frame_foreground_bbox")
    if row and bounds:
        x, y, right, bottom = bounds
        dx, dy = group.get("offset_to_frame") or (0, 0)
        center = [(dx + row["x"] + row["width"]/2 - x) / max(1, right-x),
                  (dy + row["y"] + row["height"]/2 - y) / max(1, bottom-y)]
    corroborated = bool(previous and previous.get("screen_passed") and center and previous.get("center")
        and previous["identity"] == identity and previous["frame_id"] < frame_id
        and previous["pixels"] != digest and hypot(*(a-b for a,b in zip(center, previous["center"]))) <= .10)
    verified = bool(annotation and annotation.get("reviewer") and annotation.get("verified") is True
                    and all(annotation.get(k) == v for k, v in key.items()))
    if verified and annotation.get("cause") != "crack":
        blockers.append("reviewed_non_crack")
    screen = not blockers
    if not corroborated and not verified:
        blockers.append("needs_distinct_corroboration_or_review")
    return dict(**key, center=center, continuity=connected, relative_width=width, relative_span=span,
                corroborated=corroborated, manually_verified=verified, screen_passed=screen,
                blockers=blockers, eligible_in_experiment=not blockers, used_for_grading=False)
