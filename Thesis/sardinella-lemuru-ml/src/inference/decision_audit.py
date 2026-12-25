"""Small read-only decision ledger. No prediction or threshold changes on read."""
from collections.abc import Mapping
import math

from src.inference.grading_policy import GRADE_NAMES, PART_NAMES

VERSION = "decision_audit_v1"


def obj(value):
    return value if isinstance(value, Mapping) else {}


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def unit(key):
    if key.endswith("_px"):
        return "px²" if "area" in key else "px"
    if key.endswith("_deg"):
        return "degrees"
    if key.endswith("_percent"):
        return "%"
    if key.endswith("_count") or key.endswith("_pixels"):
        return "count"
    if "entropy" in key:
        return "bits"
    if key in ("hue_cos", "hue_sin", "relative_value_iqr"):
        return "unitless"
    if key == "projected_corner_samples_excluded":
        return "count"
    if key.startswith(("lbp_uniform_bin_", "body_highlight_")):
        return "fraction" if key.startswith("lbp_") else "unitless"
    if key.endswith("glcm_contrast"):
        return "gray levels squared"
    if "glcm_" in key or "lbp_" in key:
        return "unitless"
    if key in ("mean_value", "median_value", "mean_saturation", "median_saturation"):
        return "fraction (0–1)"
    if any(term in key for term in ("fraction", "ratio", "_to_", "density", "coverage", "contrast", "proxy", "_cv")):
        return "unitless"
    return "extractor units"


def ranking(scores):
    values = [(g, scores[g]) for g in GRADE_NAMES if number(scores.get(g))]
    values.sort(key=lambda p: -p[1])
    if not values or values[0][1] <= 0:
        return {}
    margin = values[0][1] - values[1][1] if len(values) > 1 else None
    return {"leader": values[0][0] if margin is not None and margin > 1e-12 else None,
            "support": values[0][1], "runner_up": values[1][0] if len(values) > 1 else None,
            "margin": margin, "gap_from_lead": {grade: values[0][1]-score for grade, score in values}}


def region_status(name, part, anatomy, head):
    reviewed = obj(obj(anatomy.get("parts")).get(name))
    primary = obj(obj(anatomy.get("primary")).get(name))
    state = reviewed.get("state")
    if state in ("MISSING", "CONFIRMED_ABSENT") and anatomy.get("automatic_rejection"):
        return "confirmed_absent"
    if part.get("excluded_from_final_grade") or part.get("anatomical_identity_verified") is False:
        return "identity_uncertain"
    if primary.get("association_valid") is False and primary.get("status") != "unavailable":
        return "assignment_uncertain"
    if state == "PRESENT" or (not state and part.get("present")):
        return "present"
    if name == "Head":
        status = obj(head.get("head_detection_status"))
        if status.get("foreign_head_intersects") and not status.get("owned_head_intersects"):
            return "foreign_candidate"
        if head.get("classification") == "unverified_head_identity":
            return "identity_uncertain"
        if head.get("classification") == "ungraded_out_of_frame":
            return "frame_clipped"
    if (part.get("visibility_state") == "PARENT_FRAME_CLIPPED" or
            "frame_clipped" in (anatomy.get("uncertainty_causes") or [])):
        return "frame_clipped"
    if "occluded" in (anatomy.get("uncertainty_causes") or []):
        return "occluded"
    if state == "OCCLUDED_OR_OUT_OF_FRAME":
        return "visibility_uncertain"
    if primary.get("status") == "unavailable":
        return "model_unavailable"
    return "undetected" if not part.get("present") else "identity_uncertain"


def decision_method(a):
    grade = a.get('final_grade')
    fusion = obj(a.get('supporting_feature_fusion'))
    if grade == 'Ungraded' or not grade:
        if fusion.get('review_recommendation'):
            return 'Low-confidence recommended grade'
        return 'Ungraded with provisional grade' if a.get('provisional_grade') else 'Ungraded'
    if grade == 'Rejected' and a.get("model1_direct_rejection"):
        return "Model 1 direct rejection"
    if grade == 'Rejected' and obj(a.get("override")).get("source") in {
            "validated_structural_rejection", "corroborated_provisional_color_rejection"}:
        return "Independent physical rejection"
    if grade == 'Rejected' and (obj(a.get('physical_rejection_assessment')).get('automatic_rejection')
            or obj(a.get('anatomical_verification')).get('automatic_rejection')
            or obj(a.get('head_integrity')).get('grade_effect') == 'reject'):
        return 'Anatomical rejection'
    if fusion.get('experimental'):
        return 'Feature-assisted grading (experimental)'
    if (fusion.get('contribution_applied') or obj(a.get('feature_fusion')).get('contributions_applied')
            or obj(obj(a.get('feature_fusion')).get('decision_fusion')).get('mode') == 'calibrated_fusion'):
        return 'Feature-assisted grading'
    return 'Model-based grading'


def decision_audit(a):
    """Preserve detector sums. Only eligible regions enter the diagnostic denominator."""
    config = obj(a.get("grading_config"))
    anatomy = obj(a.get("anatomical_verification"))
    parts = obj(a.get("part_results"))
    head = obj(a.get("head_integrity"))
    regions, raw, usable = {}, dict.fromkeys(GRADE_NAMES, 0.), dict.fromkeys(GRADE_NAMES, 0.)
    coverage = eligible = confidence_mass = reliability_weight = 0.
    for name in PART_NAMES:
        part = obj(parts.get(name))
        state = region_status(name, part, anatomy, head)
        weight = part.get("original_weight", obj(config.get("part_weights")).get(name))
        confidence = part.get("presence_confidence")
        scores = obj(part.get("grade_evidence"))
        measured = (part.get("present") is True and number(weight) and 0 < weight <= 1
                    and any(number(scores.get(g)) and scores[g] > 0 for g in GRADE_NAMES))
        include = measured and state == "present"
        if measured:
            coverage += weight
            if include:
                eligible += weight
                if number(confidence) and 0 <= confidence <= 1:
                    confidence_mass += weight * confidence
                    reliability_weight += weight
            for grade in GRADE_NAMES:
                if number(scores.get(grade)):
                    raw[grade] += weight * scores[grade]
                    if include:
                        usable[grade] += weight * scores[grade]
        regions[name] = dict(state=state, grade=part.get("grade"), grade_confidence=part.get("grade_confidence"),
                             presence_confidence=confidence, configured_weight=weight,
                             policy_weight=part.get("effective_weight"), eligible=include,
                             source=obj(obj(anatomy.get("parts")).get(name)).get("source"))
    for row in regions.values():
        row["available_weight"] = row["configured_weight"]/eligible if row["eligible"] else 0.
    normalized = {g: score/eligible for g, score in usable.items()} if eligible else {}
    required = PART_NAMES if config.get("grading_mode") == "strict" else ("Head","Body")
    confirmed = [n for n in required if regions[n]["state"] == "present"]
    fusion = obj(a.get("supporting_feature_fusion"))
    candidate = obj(fusion.get("combined_scores"))
    threshold = config.get("active_final_verdict_threshold", config.get("final_verdict_threshold"))
    features = {}
    for name, entry in obj(fusion.get("components")).items():
        e = obj(entry)
        features[name] = dict(used=e.get("used_in_final_decision") is True,
            changed=obj(e.get("actual_influence")).get("changed_classification"),
            reason=e.get("exclusion_reason") or e.get("decision_rule") or e.get("reason"),
            basis=e.get("scoring_basis"), calibration=e.get("calibration_exclusion_reason"),
            reliability=e.get("measurement_reliability"), configured_weight=e.get("configured_weight"),
            candidate_weight=e.get("effective_weight"), applied_weight=e.get("applied_weight"),
            contributions=e.get("actual_weighted_contribution"), method=e.get("measurement_method"))
    crack = obj(obj(obj(fusion.get("components")).get("crack")).get("crack_hypothesis"))
    reviewed = {}
    policy = obj(a.get("feature_fusion"))
    for name, field, applied in (("color", "color", "contribution_applied"),
                                 ("size", "geometric", "contribution_applied"),
                                 ("structural", "structural", "used_for_grading")):
        rule = obj(policy.get(field))
        if rule.get(applied):
            reviewed[name] = {k: rule[k] for k in ("score_shift", "applied_score_shift", "score_target",
                "severity", "defect_kind", "policy_id", "contribution_reason", "resolved_score_hold") if k in rule}
    score = a.get("provisional_score")
    codes = a.get("reason_codes") or []
    if not isinstance(codes, (list,tuple)):
        codes = [str(codes)]
    return dict(version=VERSION, final_grade=a.get("final_grade"), reason=a.get("verdict_reason_code"),
        decision_method=decision_method(a), reviewed_rules=reviewed, final_verdict=a.get("final_verdict"),
        review_recommendation=fusion.get("review_recommendation") if a.get("final_grade") == "Ungraded" else None,
        decision_basis=a.get("verdict_source") or a.get("grading_evidence_mode"),
        required_regions=list(required), confirmed_present=confirmed, required_completeness=len(confirmed)/len(required),
        regions=regions, observed_weight=coverage, eligible_weight=eligible,
        mean_presence_confidence=confidence_mass/reliability_weight if reliability_weight else None,
        raw_region_support=raw if coverage else {}, available_region_support=normalized,
        normalized_is_diagnostic=True, policy_support=obj(fusion.get("original_model2_scores")) or
            obj(obj(obj(a.get("feature_fusion")).get("primary_anatomical")).get("scores")),
        recorded_ranking=ranking(obj(a.get("weighted_scores"))), candidate_ranking=ranking(candidate),
        candidate_support=candidate, gate=fusion.get("reason"), features=features,
        score_only_hold=bool(codes and set(codes) <= {"UG_LOW_GRADE_SUPPORT","UG_LOW_MARGIN","UG_WEIGHTED_SUPPORT_UNCERTAIN"}),
        threshold=threshold, threshold_gap=threshold-score if number(threshold) and number(score) else None,
        crack_size_met=crack.get("meets_class_b_size"), crack_verified=crack.get("damage_cause_verified"),
        crack_structure=obj(crack.get("crack_structure")).get("finding"),
        crack_structure_reason=obj(crack.get("crack_structure")).get("reason"),
        crack_rule=obj(obj(fusion.get("components")).get("crack")).get("decision_rule"),
        orientation_reliable=head.get("orientation_reliable"), orientation_deg=head.get("orientation_degrees"),
        physical_assessment=obj(a.get("physical_rejection_assessment")).get("reason"))
