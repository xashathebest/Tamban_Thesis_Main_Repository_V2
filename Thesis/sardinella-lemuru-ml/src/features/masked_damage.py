"""Mask-aware luminance candidates, including irregular and edge-connected damage.

Engineering acceptance means usable candidate evidence, never a confirmed crack.
Background and disputed ownership never enter normalization or coverage.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from time import perf_counter

import cv2
import numpy as np

from src.features.crack_structure import assess_structure
from src.features.damage import _rgb_and_mask
from src.features.fish_surface import _geometry, pixel_runs
from src.features.pixel_records import FrozenSequence


@dataclass(frozen=True)
class DamageSettings:
    sensitivity: float = 1.0
    local_darkness: float = 10.0
    minimum_area: int = 6
    maximum_area_fraction: float = .20
    minimum_contrast: float = 12.0
    noise_filter: int = 0
    window_size: int = 31
    morphology: int = 0
    structural_sensitivity: float = 1.0
    max_candidates: int = 128

    def __post_init__(self):
        limits = {"sensitivity": (.25, 3), "local_darkness": (2, 80), "minimum_area": (2, 10000),
                  "maximum_area_fraction": (.001, .5), "minimum_contrast": (2, 100),
                  "noise_filter": (0, 2), "window_size": (7, 151), "morphology": (0, 2),
                  "structural_sensitivity": (.25, 3), "max_candidates": (1, 256)}
        for name, (low, high) in limits.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"Invalid {name}: expected {low} to {high}.")
        for name in ("minimum_area", "noise_filter", "window_size", "morphology", "max_candidates"):
            if not isinstance(getattr(self, name), int):
                raise ValueError(f"{name} must be an integer.")
        if self.window_size % 2 != 1:
            raise ValueError("window_size must be odd.")


def _normalized_blur(gray, mask, sigma):
    weight = mask.astype(np.float32)
    mass = cv2.GaussianBlur(weight, (0, 0), sigma)
    return cv2.GaussianBlur(gray*weight, (0, 0), sigma)/np.maximum(mass, 1e-6)


def _encode(mask):
    return {"encoding": "row_runs", "shape": list(mask.shape), "runs": FrozenSequence(pixel_runs(mask))}


def body_openings(gray, owned, body, excluded, settings, metadata):
    """Find large, dark interiors that a narrow ridge filter can outline or miss.

    Body polygons do not identify the ventral side. Prioritize localized openings
    near either margin. Never synthesize missing pixels or infer physical damage.
    """
    surface = body & owned & ~excluded
    selected = np.zeros_like(owned)
    result = dict(method="owned_dark_body_openings_v1", status="unavailable", candidates=[],
                  used_for_grading=False, damage_cause_verified=False, belly_side_verified=False,
                  binary_mask=_encode(selected), reason="Insufficient visible Body pixels.")
    if surface.sum() < 128 or metadata.get("stale_source_frame"):
        return result
    # A rotation-independent scale estimate, even when the crop hugs the fish.
    depth = cv2.distanceTransform(np.pad(owned.astype(np.uint8), 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
    thickness = 2*float(depth[surface].max())
    median, bright = np.percentile(gray[surface], [50, 75])
    if thickness < 12 or median < 35 or median >= 250:
        result["reason"] = "Insufficient thickness or exposure for dark-opening review."
        return result
    # Look for dark cores relative to this fish, including wide patches where
    # the local blur is itself dark. Opening removes isolated scales and noise.
    cutoff = float(min(.55*median, .45*bright))
    dark = surface & (gray <= cutoff)
    radius = max(1, min(5, round(.018*thickness)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1,)*2)
    core = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, kernel,
                            borderType=cv2.BORDER_CONSTANT, borderValue=0)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(core, 8)
    minimum = max(24, settings.minimum_area, int(.012*thickness**2))
    maximum = settings.maximum_area_fraction*surface.sum()
    proposals = sorted((i for i in range(1, count) if minimum <= stats[i, 4] <= maximum),
                       key=lambda i: -int(stats[i, 4]))
    result.update(status="not_detected", threshold_255=round(cutoff, 2), minimum_area_px=minimum,
                  thickness_px=round(thickness, 2), omitted=max(0, len(proposals)-settings.max_candidates),
                  reason="No localized dark openings found on the inspected Body pixels.")
    bounds = metadata.get("crop_bounds") or [0, 0, *owned.shape[::-1]]
    for index in proposals[:settings.max_candidates]:
        x, y, w, h, area = map(int, stats[index])
        # Exclude long dark backs and marks cut off at the camera border.
        if max(w, h) > 1.6*thickness or (metadata.get("clipped") and (
                min(x+bounds[0], y+bounds[1]) <= 0 or
                x+w+bounds[0] >= (metadata.get("frame_width_px") or bounds[2]) or
                y+h+bounds[1] >= (metadata.get("frame_height_px") or bounds[3]))):
            continue
        pad = max(3, min(16, round(.07*thickness)))
        roi = np.s_[max(0,y-pad):y+h+pad, max(0,x-pad):x+w+pad]
        patch = labels[roi] == index
        distances = depth[roi][patch]
        # A narrow sliver of the conveyor can be dark and very sharp. Require
        # depth across the patch, not just one inward-pointing pixel.
        median_depth = float(np.median(distances))
        if median_depth < .08*thickness or np.max(distances) < .10*thickness:
            continue
        ring = (cv2.dilate(patch.astype(np.uint8), np.ones((3,3), np.uint8),
                           iterations=pad) > 0) & surface[roi] & ~patch
        if ring.sum() < max(12, .15*area):
            continue
        pixels = gray[roi]
        inside = float(np.median(pixels[patch]))
        contrast = float(np.median(pixels[ring])) - inside
        if contrast < max(25., settings.minimum_contrast/settings.sensitivity, .25*median):
            continue
        # Require an abrupt transition on the visible rim. A gradual shadow
        # can have a very dark center, but lacks a distinct lip at the opening.
        outside = np.where(ring, pixels, -1.)
        bank = cv2.dilate(outside, np.ones((3, 3), np.uint8))
        edge = patch & (bank >= 0)
        if edge.sum() < 6:
            continue
        sharp = float(np.mean((bank[edge]-pixels[edge]) >= max(15., .30*contrast)))
        if sharp < .35:
            continue
        selected[roi] |= patch
        near_margin = median_depth <= .30*thickness
        result["candidates"].append(dict(x=x, y=y, width=w, height=h, area_px=area,
            near_body_margin=near_margin, median_depth_px=round(median_depth, 2),
            median_gray_255=inside, surrounding_contrast_255=round(contrast, 2),
            sharp_rim_fraction=round(sharp, 4)))
    if selected.any():
        result["candidates"].sort(key=lambda c: (not c["near_body_margin"], -c["area_px"]))
        result.update(status="review_required", binary_mask=_encode(selected),
                      reason="Review the large dark patches for a possible belly opening. The ventral side and cause are unverified.")
    return result


def analyze_masked_damage(image_rgb, owned_mask, *, body_mask=None, head_mask=None,
                          excluded_anatomy_mask=None, metadata=None, settings=None):
    started = perf_counter()
    settings = settings or DamageSettings()
    image, owned = _rgb_and_mask(image_rgb, owned_mask)
    metadata = dict(metadata or {})
    body = np.zeros_like(owned) if body_mask is None else np.asarray(body_mask, bool) & owned
    head = np.zeros_like(owned) if head_mask is None else np.asarray(head_mask, bool) & owned
    anatomy = np.zeros_like(owned) if excluded_anatomy_mask is None else np.asarray(excluded_anatomy_mask, bool) & owned
    if any(m.shape != owned.shape for m in (body, head, anatomy)):
        raise ValueError("Anatomical masks must match the owned mask.")
    count = int(owned.sum())
    accepted = np.zeros_like(owned)
    linear = np.zeros_like(owned)
    uncertain = np.zeros_like(owned)
    result = {"schema_version": "masked_luminance_damage_v1", "method": "masked_multiscale_local_luminance",
        "status": "unavailable", "calculated": False, "measurement_validated": False,
        "validation_status": "experimental_unvalidated", "used_for_grading": False,
        "settings": asdict(settings), "settings_validated": False,
        "foreground_pixel_count": count, "valid_fish_pixel_count": count,
        "confirmed_count": 0, "locations": [], "candidates": [], "overlay_mask": accepted.astype(np.uint8),
        "binary_mask": _encode(accepted), "uncertain_mask": _encode(uncertain),
        "reason": "Insufficient exclusively owned pixels.", "scope": "visible_owned_surface",
        "absence_of_damage_established": False, "confidence_kind": "engineering_score_not_probability"}
    if count < 64 or metadata.get("ownership_ambiguous") or metadata.get("identity_mismatch"):
        return result
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).astype(np.float32)
    raw = gray.copy()
    if settings.noise_filter:
        # Normalized convolution, unlike an unmasked median, cannot import black padding.
        gray = _normalized_blur(gray, owned, .45*settings.noise_filter)
    response = np.zeros_like(gray)
    scales = (max(1., settings.window_size/16), settings.window_size/6, settings.window_size/3)
    for sigma in scales:
        baseline = _normalized_blur(gray, owned, sigma)
        response = np.maximum(response, baseline-gray)
    local_mean = _normalized_blur(gray, owned, scales[1])
    variance = np.maximum(0, _normalized_blur(gray*gray, owned, scales[1])-local_mean**2)
    local_std = np.sqrt(variance)
    values = raw[owned]
    noise = float(np.median(np.abs(values-np.median(values))))*1.4826
    response_values = response[owned]
    mad = float(np.median(np.abs(response_values-np.median(response_values))))*1.4826
    threshold = max(settings.local_darkness, min(30., 2.5*mad))/settings.sensitivity
    # Local abnormality is required for both line and dark patch candidates.
    seeds = owned & (response >= threshold) & ((local_mean-gray) >= .25*local_std)
    if settings.morphology:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        closed = cv2.morphologyEx(seeds.astype(np.uint8), cv2.MORPH_CLOSE, kernel, iterations=settings.morphology)>0
        # Filling a geometric gap does not manufacture dark pixels.
        seeds = closed & owned & (response >= threshold*.65)
    labels_count, labels, stats, _ = cv2.connectedComponentsWithStats(seeds.astype(np.uint8), connectivity=8)
    valid_labels = [i for i in range(1, labels_count) if stats[i, cv2.CC_STAT_AREA] >= settings.minimum_area]
    valid_labels.sort(key=lambda i: -int(stats[i, cv2.CC_STAT_AREA]))
    omitted = max(0, len(valid_labels)-settings.max_candidates)
    edge = owned & ~(cv2.erode(owned.astype(np.uint8), np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT)>0)
    candidates, masks, directions = [], [], []
    for identity in valid_labels[:settings.max_candidates]:
        x, y, w, h, area = map(int, stats[identity])
        component = labels[y:y+h, x:x+w] == identity
        rows, columns = np.nonzero(component)
        points = np.column_stack((columns, rows)).astype(np.float32)
        _, axes, eigen = cv2.PCACompute2(points, mean=None)
        elongation = float(np.sqrt(eigen[0, 0]/max(eigen[1, 0], .25)))
        contours, _ = cv2.findContours(component.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        perimeter = sum(cv2.arcLength(c, True) for c in contours)
        compactness = float(4*math.pi*area/max(1., perimeter**2))
        skeleton, metrics = _geometry(component)
        length = float(metrics.get("skeleton_length_px") or 0)
        width = float(metrics.get("median_width_px") or 1)
        rx, ry, rr, rb = max(0, x-5), max(0, y-5), min(owned.shape[1], x+w+5), min(owned.shape[0], y+h+5)
        inner = labels[ry:rb, rx:rr] == identity
        ring = (cv2.dilate(inner.astype(np.uint8), np.ones((9, 9), np.uint8))>0) & ~inner & owned[ry:rb, rx:rr]
        surrounding = raw[ry:rb, rx:rr][ring]
        contrast = float(np.median(surrounding)-np.median(raw[y:y+h, x:x+w][component])) if surrounding.size else 0.
        local_contrast = float(np.median(response[y:y+h, x:x+w][component]))
        boundary_fraction = float(np.count_nonzero(edge[y:y+h, x:x+w] & component)/area)
        head_fraction = float(np.count_nonzero(head[y:y+h, x:x+w] & component)/area)
        body_fraction = float(np.count_nonzero(body[y:y+h, x:x+w] & component)/area)
        anatomical_fraction = float(np.count_nonzero(anatomy[y:y+h, x:x+w] & component)/area)
        linear_shape = length >= 8 and length/max(width, 1) >= 4 and (elongation >= 2.5 or metrics["branch_point_count"] > 0)
        strong = contrast >= settings.minimum_contrast/settings.sensitivity and local_contrast >= threshold
        compact_dark = area/count <= settings.maximum_area_fraction
        irregular = compactness < .72 or metrics["branch_point_count"] > 0
        kind, accepted_candidate, reason = "uncertain_dark_region", False, "Insufficient local structural evidence."
        if anatomical_fraction > .25 or head_fraction > .5:
            kind, reason = "natural_dark_anatomical_region", "Head/eye/gill context; expert review required before defect use."
        elif strong and compact_dark and linear_shape:
            kind, accepted_candidate, reason = "suspected_linear_crack", True, "Localized continuous dark structure."
        elif strong and compact_dark and irregular and body_fraction > .65 and area >= 12/settings.structural_sensitivity:
            kind = "possible_belly_damage" if boundary_fraction > .01 else "suspected_dark_structural_damage"
            accepted_candidate, reason = True, "Locally abnormal irregular Body pixels; damage cause remains unvalidated."
        elif area/count > settings.maximum_area_fraction or contrast < settings.minimum_contrast*.5:
            kind, reason = "shadow_or_uncertain_dark_region", "Broad or gradual brightness change lacks sufficient local contrast."
        confidence = float(np.clip(.30+.25*min(max(contrast, 0)/40, 1)+.20*min(local_contrast/30, 1)+.1*body_fraction, 0, .85))
        if not accepted_candidate:
            confidence = min(confidence, .49)
        candidate = {"candidate_id": f"D{len(candidates)+1}", "candidate_type": kind,
            "category": kind, "accepted": accepted_candidate, "confirmed": False,
            "validation_status": "suspected" if accepted_candidate else "uncertain", "exclusion_reason": reason,
            "confidence": confidence, "confidence_kind": "heuristic_not_probability", "x": x, "y": y, "width": w, "height": h,
            "area_px": area, "relative_area": area/count, "perimeter_px": perimeter,
            "compactness": compactness, "irregularity": 1/max(compactness, .01), "elongation": elongation,
            "aspect_ratio": elongation, "local_contrast_255": local_contrast, "surrounding_contrast_255": contrast,
            "boundary_fraction": boundary_fraction, "body_fraction": body_fraction, "head_fraction": head_fraction,
            "anatomical_location": "Body_edge_unoriented_belly_candidate" if kind == "possible_belly_damage" else "Head" if head_fraction>.5 else "Body" if body_fraction>.65 else "unresolved",
            "contours": FrozenSequence([(c[:, 0, :]+[x, y]).astype(int).tolist() for c in contours]),
            "pixel_runs": FrozenSequence([[row+y, start+x, run] for row, start, run in pixel_runs(component)]),
            "used_for_grading": False, **metrics}
        if kind == "suspected_linear_crack":
            candidate["crack_structure"] = assess_structure(raw, owned, component, skeleton, metrics, x, y)
        candidates.append(candidate)
        masks.append((x, y, component))
        directions.append(axes[0])
    # Scale/bone patterns: repeated, separated parallel fine structures carry uncertainty.
    for i, candidate in enumerate(candidates):
        if candidate["candidate_type"] != "suspected_linear_crack":
            continue
        peers = [j for j, other in enumerate(candidates) if other["candidate_type"] == "suspected_linear_crack"
                 and abs(float(directions[i] @ directions[j])) > .97
                 and min(candidate["skeleton_length_px"], other["skeleton_length_px"])/max(candidate["skeleton_length_px"], other["skeleton_length_px"], 1) > .65]
        if len(peers) >= 3:
            for j in peers:
                candidates[j].update(accepted=False, validation_status="uncertain", category="natural_dark_anatomical_region",
                    candidate_type="natural_dark_anatomical_region", confidence=.35,
                    exclusion_reason="Repeated parallel surface texture or scales; not confirmed cracks.")
    # Keep the original parallel-pattern veto and the full dark-region mask
    # used by inspection_policy. Only the linear subset is a crack proposal.
    findings = {}
    for c, (x, y, component) in zip(candidates, masks):
        if c["candidate_type"] == "suspected_linear_crack":
            proof = c["crack_structure"]
            finding = proof["finding"]
            findings[finding] = findings.get(finding, 0) + 1
            if finding not in ("split_like", "line_only"):
                c.update(candidate_type="nonspecific_dark_region", category="nonspecific_dark_region",
                         exclusion_reason="Excluded from crack mask. " + proof["reason"].replace("_", " ") + ".")
            elif finding == "line_only":
                c["exclusion_reason"] = "Uniform line. Review for a seam or natural surface marking."
            else:
                c["exclusion_reason"] = "Sharp opposing edges with a variable opening or fork. Cause unverified."
        destination = accepted if c["accepted"] else uncertain
        destination[y:y+component.shape[0], x:x+component.shape[1]] |= component
        if c["accepted"] and c["candidate_type"] == "suspected_linear_crack":
            linear[y:y+component.shape[0], x:x+component.shape[1]] |= component
    accepted_rows = [c for c in candidates if c["accepted"]]
    crack_rows = [c for c in accepted_rows if c["candidate_type"] == "suspected_linear_crack"]
    image_usable = count >= 128 and float(np.percentile(values, 95)-np.percentile(values, 5)) >= 8
    if np.median(values) < 15 or np.mean(values >= 250) > .35:
        image_usable = False
    # A processing budget limits a negative assessment, not evidence already
    # inspected. Only strong, localized Body candidates support a positive
    # assessment when other components remain unexamined.
    strong_positive = any(c["confidence"] >= .70 and c["body_fraction"] >= .65
                          and c["head_fraction"] < .25 and c["local_contrast_255"] >= threshold*1.5
                          for c in accepted_rows)
    if strong_positive and count >= 128 and np.median(values) >= 15 and np.mean(values >= 250) <= .35:
        image_usable = True
    usable = image_usable and (omitted == 0 or strong_positive)
    unexamined_area = sum(int(stats[i, cv2.CC_STAT_AREA]) for i in valid_labels[settings.max_candidates:])
    area = int(accepted.sum())
    linear_area = int(linear.sum())
    result.update(calculated=True, status="suspected" if area else "not_detected", candidates=candidates,
        locations=accepted_rows, overlay_mask=accepted.astype(np.uint8)*255, binary_mask=_encode(accepted),
        linear_crack_mask=_encode(linear), uncertain_mask=_encode(uncertain),
        body_openings=body_openings(raw, owned, body, head | anatomy, settings, metadata),
        structure_counts={k: findings.get(k, 0) for k in
                          ("split_like", "line_only", "inconclusive", "diffuse_band", "closed_contour")},
        accepted_candidate_count=len(accepted_rows), accepted_crack_candidate_count=len(crack_rows),
        total_suspected_crack_count=len(crack_rows), suspected_crack_count=len(crack_rows),
        suspected_count=len(accepted_rows), uncertain_count=len(candidates)-len(accepted_rows),
        total_crack_pixel_area=linear_area, crack_area_px=linear_area, damage_area_px=area,
        mean_crack_area_px=float(np.mean([c["area_px"] for c in crack_rows])) if crack_rows else 0.,
        largest_crack_area_px=max((c["area_px"] for c in crack_rows), default=0),
        total_crack_length_px=sum(c["skeleton_length_px"] or 0 for c in crack_rows),
        maximum_crack_length_px=max((c["skeleton_length_px"] or 0 for c in crack_rows), default=0),
        mean_crack_width_px=float(np.mean([c["median_width_px"] for c in crack_rows])) if crack_rows else 0.,
        crack_coverage_percent=100*linear_area/count, dark_damage_coverage_percent=100*area/count,
        uncertain_coverage_percent=100*int(uncertain.sum())/count, crack_density=linear_area/count,
        relative_damage_severity=area/count, severity_validated=False,
        regional_distribution={region: sum(c["area_px"] for c in accepted_rows if c["anatomical_location"] == region)
                               for region in ("Body", "Head", "Body_edge_unoriented_belly_candidate", "unresolved")},
        assessment_reliable=usable, detection_reliability="usable_experimental_assessment" if usable else "limited_image_quality",
        measurement_reliability=(.7 if omitted else .80) if usable else .3, candidates_omitted=omitted,
        assessment_complete=omitted == 0, positive_evidence_reliable=image_usable and strong_positive,
        unexamined_candidate_pixels=unexamined_area, unexamined_coverage_percent=100*unexamined_area/count,
        coverage_is_lower_bound=omitted > 0,
        grayscale_statistics={"mean": float(values.mean()), "median": float(np.median(values)), "std": float(values.std()),
                              "percentiles": {str(p):float(np.percentile(values,p)) for p in (5,25,50,75,95)}},
        engineering_thresholds={"local_darkness":threshold, "noise_mad":noise},
        reason="Suspected regions are measured pixels, not confirmed defects." if area else
               "No candidates detected on the visible surface; this does not establish a defect-free fish.",
        performance={"damage_ms": (perf_counter()-started)*1000, "native_pixel_count": count})
    result["raw_measurements"] = {k:result[k] for k in ("accepted_candidate_count", "accepted_crack_candidate_count",
        "total_crack_pixel_area", "dark_damage_coverage_percent", "crack_coverage_percent", "uncertain_coverage_percent",
        "total_crack_length_px", "maximum_crack_length_px", "mean_crack_width_px", "regional_distribution")}
    return result
