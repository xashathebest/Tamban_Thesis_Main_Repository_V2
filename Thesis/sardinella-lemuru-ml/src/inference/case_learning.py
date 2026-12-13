"""Geometry-only case retrieval. No network, model loading or weight updates."""
from __future__ import annotations

import math
from time import perf_counter

import numpy as np


SCHEMA = "owned_mask_geometry_v1"
DEFAULT_POLICY = {
    "schema": SCHEMA, "provisional": True, "automatic_decisions_enabled": False,
    "minimum_neighbors": 3, "maximum_distance": .12, "minimum_class_margin": .08,
    "maximum_neighbor_spread": .08, "minimum_shared_features": 10,
    "normalization": "bounded_anatomical_ratios_v1",
    "calibration_reference": None, "validation_manifest_sha256": None,
}
# Fixed semantic scales avoid silently renormalizing the bank after every save.
# They are engineering ranges, not population standard deviations.
SCALES = {"anterior_width_ratio": 2., "anterior_taper": 2., "flatness": 1.,
          "curvature": 20., "termination": 1., "shape_deviation": 2., "slenderness": 20.,
          **{f"width_{p}": 2. for p in (5, 10, 20, 35, 50, 65, 80, 90, 95)}}


def descriptors(fish):
    analysis = fish.get("analysis") or {}
    integrity = analysis.get("head_integrity") or {}
    geometry = integrity.get("mathematical_geometry") or {}
    features = geometry.get("features") or {}
    values = {"anterior_width_ratio": features.get("anterior_to_body_width_ratio"),
        "anterior_taper": features.get("anterior_taper_ratio"), "flatness": features.get("endpoint_flatness"),
        "curvature": features.get("contour_curvature"), "termination": features.get("abrupt_body_termination"),
        "shape_deviation": features.get("normalized_anterior_shape_deviation")}
    length, width = geometry.get("fish_length_px"), geometry.get("body_width_px")
    values["slenderness"] = length / width if isinstance(length, (int, float)) and isinstance(width, (int, float)) and width > 0 else None
    profile = geometry.get("width_profile") or []
    for p in (5, 10, 20, 35, 50, 65, 80, 90, 95):
        point = next((r for r in profile if abs(r.get("position", -1) - p / 100) < .001), {})
        values[f"width_{p}"] = point.get("width_to_body_ratio")
    values = {k: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None for k, v in values.items()}
    segmentation = analysis.get("segmentation") or {}
    heads = integrity.get("head_detection_status") or {}
    clipping = integrity.get("clipping_checks") or {}
    failed = {g.get("gate") for g in integrity.get("failed_rejection_gates", [])}
    association = (analysis.get("quality_inference") or {}).get("association") or {}
    blockers = []
    if fish.get("learning_evidence_source_matched") is False:
        blockers.append("source_frame_does_not_match_anatomical_evidence")
    if segmentation.get("backend") != "mobilesam_experimental":
        blockers.append("individual_mobilesam_mask_unavailable")
    if integrity.get("reliable_ownership") is not True:
        blockers.append("mask_ownership_unreliable")
    if geometry.get("orientation_reliable") is not True:
        blockers.append("anatomical_orientation_uncertain")
    if geometry.get("status") != "measured" or geometry.get("reasons") and any(r in geometry["reasons"] for r in (
            "branched_skeleton_uncertain", "centerline_leaves_owned_mask", "fragmented_native_mask", "native_mask_holes", "skeleton_not_resolved")):
        blockers.append("mask_geometry_unreliable")
    if clipping.get("native_frame_contact") or clipping.get("analysis_crop_truncated"):
        blockers.append("clipped_or_crop_truncated")
    if failed & {"no_mask_contamination", "no_occlusion_evidence", "part_association", "independent_head_endpoint", "source_context", "tail_polarity", "centerline_geometry"}:
        blockers.append("anatomy_or_source_safeguard_failed")
    if association.get("status") == "AMBIGUOUS" or association.get("ambiguous"):
        blockers.append("part_association_uncertain")
    if heads.get("foreign_head_intersects") or heads.get("unassigned_head_intersects"):
        blockers.append("head_ownership_unresolved")
    if heads.get("accepted_count", 0) > 0 and heads.get("owned_head_intersects"):
        head_state = "present"
    elif integrity.get("classification") == "confirmed_absent":
        head_state = "missing"
    elif blockers:
        head_state = "obscured_or_unknown"
    else:
        head_state = "not_detected"
    return {"schema": SCHEMA, "values": values, "length_px": length, "body_width_px": width,
        "width_profile": profile, "orientation_reliable": geometry.get("orientation_reliable") is True,
        "head_state": head_state, "blockers": list(dict.fromkeys(blockers)),
        "reliable": not blockers and sum(v is not None for v in values.values()) >= DEFAULT_POLICY["minimum_shared_features"]}


def retrieve(query, cases, *, version, policy=None):
    started = perf_counter()
    rules = {**DEFAULT_POLICY, **(policy or {})}
    matches = []
    query_values = query["descriptors"]["values"]
    skipped = {"schema_or_provenance": 0, "insufficient_shared_features": 0}

    def finite(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    for case in cases:
        evidence = case["descriptors"]
        if (evidence.get("schema") != SCHEMA or evidence.get("reliable") is not True
                or case["review"].get("verification_status") != "verified"):
            skipped["schema_or_provenance"] += 1
            continue
        shared = [k for k in SCALES if finite(query_values.get(k)) and finite(evidence["values"].get(k))]
        if len(shared) < rules["minimum_shared_features"]:
            skipped["insufficient_shared_features"] += 1
            continue
        distances = [(query_values[k] - evidence["values"][k]) / SCALES[k] for k in shared]
        distance = math.sqrt(sum(v * v for v in distances) / len(distances))
        matches.append({"case_id": case["case_id"], "source_group": case["source_group"],
            "grade": case["review"]["grade"], "head_condition": case["review"]["head_condition"],
            "distance": distance, "similarity": 1 / (1 + distance), "features_used": shared,
            "case_revision": case["revision"]})
    matches.sort(key=lambda r: (r["distance"], r["case_id"]))
    # Multiple fish/crops from one capture group never count as independent votes.
    independent, seen = [], set()
    for match in matches:
        if match["source_group"] not in seen:
            independent.append(match)
            seen.add(match["source_group"])
    neighbors = independent[:rules["minimum_neighbors"]]
    grade = neighbors[0]["grade"] if neighbors else None
    agreement = bool(neighbors) and all(r["grade"] == grade for r in neighbors)
    dissent = next((r["distance"] for r in independent if r["grade"] != grade), None)
    margin = dissent - neighbors[-1]["distance"] if dissent is not None and neighbors else None
    reasons = list(query["descriptors"]["blockers"])
    if not query["descriptors"]["reliable"]:
        reasons.append("query_geometry_not_reliable")
    if len(neighbors) < rules["minimum_neighbors"]:
        reasons.append("insufficient_independent_verified_neighbors")
    if not agreement:
        reasons.append("neighbors_disagree")
    if neighbors and neighbors[-1]["distance"] > rules["maximum_distance"]:
        reasons.append("weak_similarity")
    if neighbors and neighbors[-1]["distance"] - neighbors[0]["distance"] > rules["maximum_neighbor_spread"]:
        reasons.append("neighbor_spread_too_large")
    if margin is None or margin < rules["minimum_class_margin"]:
        reasons.append("class_margin_not_established")
    if grade == "Rejected" and any(r["head_condition"] == "missing" for r in neighbors) and query["descriptors"]["head_state"] != "missing":
        reasons.append("head_absence_not_independently_established")
    if grade in {"Class A", "Class B", "Class C"} and query["descriptors"]["head_state"] == "missing":
        reasons.append("intact_grade_contradicts_missing_head")
    if not rules["automatic_decisions_enabled"] or rules["provisional"] or not rules["calibration_reference"] or not rules["validation_manifest_sha256"]:
        reasons.append("automatic_assistance_not_validated")
    accepted = not reasons
    review_candidate = (agreement and query["descriptors"]["reliable"] and len(neighbors) >= rules["minimum_neighbors"]
                        and neighbors[-1]["distance"] <= rules["maximum_distance"]
                        and not any(reason in reasons for reason in ("head_absence_not_independently_established",
                                                                    "intact_grade_contradicts_missing_head")))
    per_class = {}
    for row in independent:
        entry = per_class.setdefault(row["grade"], {"source_groups": 0, "nearest_distance": row["distance"]})
        entry["source_groups"] += 1
    return {"category": "Learning-Assisted Grade" if accepted else "Review suggestions only",
        "grade": grade if accepted else None, "suggested_grade": grade if review_candidate else None,
        "experimental_recommendation": bool(review_candidate and not accepted),
        "original_ai_grade": "Ungraded", "bank_version": version, "schema": SCHEMA,
        "neighbors": independent[:10], "class_agreement": agreement, "distance_margin": margin,
        "class_reference_support": per_class, "reference_exclusions": skipped,
        "eligibility_checks": {"query_reliable": query["descriptors"]["reliable"], "accepted": accepted},
        "decision_reasons": list(dict.fromkeys(reasons)), "policy": rules,
        "confidence": None, "similarity_is_probability": False,
        "latency_ms": round((perf_counter() - started) * 1000, 3)}
