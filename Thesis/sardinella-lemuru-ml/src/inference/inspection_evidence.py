"""Single serialized measurement/utilization contract for all inspection consumers."""
from __future__ import annotations

from copy import deepcopy
from src.inference.decision_audit import decision_audit
import math

WEIGHTS = {"model2": .70, "size": .15, "crack": .05, "color": .05, "texture": .05}
GRADES = ("Class A", "Class B", "Class C", "Rejected")


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def feature_status(*, calculated=False, partial=False, eligible=False, applied=False, reason=None,
                   policy_weight=0., effective_weight=0., measurements=None, contributions=None):
    applied = bool(calculated and eligible and applied)
    return {"calculated": bool(calculated), "partial": bool(calculated and partial),
        "eligible": bool(calculated and eligible), "applied": applied,
        "excluded": bool(calculated and not applied), "unavailable": not bool(calculated),
        "status": "applied" if applied else "partial" if calculated and partial else "excluded" if calculated else "unavailable",
        "reason": reason, "policy_weight": policy_weight, "effective_weight": effective_weight if applied else 0.,
        "measurements": measurements or {}, "actual_weighted_contribution": contributions if applied else dict.fromkeys(GRADES, 0.)}


def supersede_supporting_decision(analysis, authority):
    """Keep candidate weights while clearing contributions to an overridden verdict."""
    policy = analysis.get("feature_fusion") or {}
    decision = policy.get("decision_fusion")
    if isinstance(decision, dict):
        snapshot = decision.get("pre_override_prediction") or {"grade": decision.get("final_fused_prediction"),
                                                               "support": decision.get("decision_confidence")}
        policy["decision_fusion"] = {**decision, "pre_override_prediction": snapshot,
            "final_fused_prediction": analysis.get("final_grade"), "decision_confidence": analysis.get("final_support"),
            "final_decision_authority": authority, "review_required": analysis.get("final_grade") == "Ungraded",
            "final_reason_codes": analysis.get("reason_codes", [])}
    fusion = analysis.get("supporting_feature_fusion")
    if not fusion:
        return
    fusion = {key: value for key, value in fusion.items() if key != "review_recommendation"}
    components = {name: {**entry, "used_in_final_decision": False, "applied_weight": 0., "decision_rule": None,
                         "actual_influence": {"used": False, "reason": authority},
                         "actual_weighted_contribution": dict.fromkeys(GRADES, 0.)}
                  for name, entry in (fusion.get("components") or {}).items()}
    analysis["supporting_feature_fusion"] = {**fusion, "components": components,
        "pre_override_mixture": {key: fusion.get(key) for key in (
            "final_grade", "final_support", "changed_classification", "contribution_applied")},
        "changed_classification": False,
        "contribution_applied": False, "applied_weight_total": 0., "original_model2_decision": {"used": False},
        "final_grade": analysis.get("final_grade"), "final_support": analysis.get("final_support"),
        "final_decision_authority": authority}


def grade_trace(analysis):
    """Compact decision columns shared by CSV, summary and research exports."""
    fusion = analysis.get("supporting_feature_fusion") or {}
    primary = (analysis.get("feature_fusion") or {}).get("primary_anatomical") or {}
    config = fusion.get("configuration") or (analysis.get("grading_config") or {}).get("supporting_features") or {}
    assisted = fusion.get("contribution_applied") is True or fusion.get("changed_classification") is True
    integrity = analysis.get("head_integrity") or {}
    physical = analysis.get("physical_rejection_assessment") or {}
    crack = (fusion.get("components") or {}).get("crack") or {}
    hypothesis = crack.get("crack_hypothesis")
    return dict(weight_profile=config.get("weight_profile"), model2_grade=primary.get("grade", fusion.get("original_grade")),
                model2_support=primary.get("support", fusion.get("original_support")),
                assisted_grade=fusion.get("final_grade") if assisted else None,
                assisted_support=fusion.get("final_support") if assisted else None,
                feature_changed_grade=bool(assisted and fusion.get("changed_classification")),
                crack_hypothesis=({**hypothesis, "surface_pool_factor": crack.get("surface_pool_factor"),
                                   "decision_rule": crack.get("decision_rule"),
                                   "applied_weight": crack.get("applied_weight"),
                                   "exclusion_reason": crack.get("exclusion_reason")} if hypothesis else None),
                head_state=integrity.get("state"), head_candidate_review=integrity.get("candidate_review"),
                physical_rejection_reason=analysis.get("verdict_reason_text") if (
                    physical.get("automatic_rejection") or (analysis.get("anatomical_verification") or {}).get("automatic_rejection")) else None,
                final_classification=analysis.get("final_grade"), final_reason=analysis.get("verdict_reason_code"))


def sync_inspection_evidence(analysis):
    """Project producer and decision facts, never infer use from a nonzero value."""
    from src.inference.measurement_contract import project_measurements
    project_measurements(analysis)
    if analysis.get('part_results') or analysis.get('supporting_feature_fusion'):
        analysis['decision_audit'] = decision_audit(analysis)
    fusion = analysis.get("supporting_feature_fusion") or {}
    inspection = analysis.get("inspection_evidence") or {}
    if not inspection:
        # Historical scoped results take precedence over legacy whole-fish failure.
        scope = analysis.get("scoped_body_geometry") or {}
        if scope.get("raw_measurements"):
            overlay = deepcopy(scope.get("geometry_overlay") or {})
            raw = scope["raw_measurements"]
            length = raw.get("body_region_length_px", raw.get("visible_torso_length_px"))
            width = raw.get("body_region_max_width_px", raw.get("visible_torso_width_p85_px"))
            offset = overlay.get("offset_to_frame", [0, 0])
            for key in ("centerline", "width_axis"):
                if overlay.get(key):
                    overlay[key] = [[p[0]+offset[0], p[1]+offset[1]] for p in overlay[key]]
            overlay["coordinate_space"] = "original_frame"
            geometry = {"calculated": finite(length), "partial": scope.get("complete_anatomical_extent") is not True,
                "measurement_scope": scope.get("measurement_scope"), "measurement_protocol": scope.get("measurement_method"),
                "values": {**raw, "visible_body_length_px":length, "length_px":length, "max_width_px":width,
                    "height_to_width_ratio": length/width if finite(length) and finite(width) and width>0 else None,
                    "width_to_height_ratio": width/length if finite(length) and finite(width) and length>0 else None},
                "visualization": overlay, "measurement_reliability": .8 if scope.get("measurement_reliable") else .4,
                "label": "Complete anatomical body measurements available" if scope.get("complete_anatomical_extent") else "Partial body measurements available",
                "limitations": ["Complete whole-fish dimensions are not established by this Body measurement."]}
            inspection = {"schema_version":"inspection_evidence_v1", "geometry":geometry, "historical_projection":True}
        elif not fusion:
            return analysis
    geometry = inspection.get("geometry") or {}
    components = fusion.get("components") or {}
    usage = {}
    recorded_config = fusion.get("configuration") or (analysis.get("grading_config") or {}).get("supporting_features") or {}
    for name in WEIGHTS:
        entry = components.get(name) or {}
        producer = geometry if name == "size" else inspection.get(name) or {}
        prior=inspection.get("positive_damage_observation") or {}
        prior_crack = prior.get("crack") or {}
        if name == "crack" and prior_crack.get("assessment_reliable") and prior_crack.get("accepted_candidate_count", 0) > 0:
            if not entry.get("used_in_final_decision") or prior_crack.get("frame_id") == entry.get("evidence_frame_id"):
                producer = prior_crack
        if entry.get("measurement_source") in {"recorded_decision_fusion","existing_body_texture_reference"} and entry.get("used_in_final_decision") and name!="model2":
            producer={"calculated":entry.get("calculated"),"values":entry.get("raw_measurements",{}),
                      "measurement_source":entry["measurement_source"],"frame_id":entry.get("evidence_frame_id")}
        elif (fusion.get("schema_version")=="supporting_feature_fusion_v1" and name!="model2"
              and (entry.get("used_in_final_decision") or entry.get("raw_measurements"))):
            # Explicit legacy/comparison experiments can use another protocol.
            # Attribute their actual recorded values, not the current preview's
            # different geometry or pixel detector, to the applied contribution.
            producer={"calculated":entry.get("calculation_status")=="measured" or bool(entry.get("raw_measurements")),
                "values":entry.get("raw_measurements",{}),"measurement_source":"recorded_supporting_fusion",
                "frame_id":fusion.get("feature_observation_frame_id")}
        elif name != "model2" and not producer.get("calculated"):
            whole = analysis.get("whole_fish_feature_measurements") or {}
            diagnostic = (whole.get("features") or {}).get(name) or {}
            if diagnostic.get("raw_measurements"):
                producer = {"calculated": True, "values": diagnostic["raw_measurements"],
                            "measurement_source": diagnostic.get("measurement_method"),
                            "reason": diagnostic.get("measurement_reason"),
                            "measurement_reliable": diagnostic.get("measurement_reliable"),
                            "frame_id": (whole.get("mask_metadata") or {}).get("frame_id")}
        calculated = producer.get("calculated", entry.get("calculated", bool(entry.get("raw_measurements"))))
        if name == "model2":
            calculated = bool(analysis.get("weighted_scores") or entry.get("class_evidence"))
        usage[name] = feature_status(calculated=calculated, partial=producer.get("partial", False),
            eligible=entry.get("eligible", False), applied=entry.get("used_in_final_decision", False),
            reason=entry.get("exclusion_reason") or producer.get("reason"),
            policy_weight=entry.get("configured_weight", (recorded_config.get("weights") or {}).get(name)),
            effective_weight=entry.get("applied_weight", 0.),
            measurements=producer.get("values", producer.get("raw_measurements", entry.get("raw_measurements", {}))),
            contributions=entry.get("actual_weighted_contribution", {}))
        usage[name]["candidate_effective_weight"] = entry.get("effective_weight")
        usage[name]["candidate_contribution"] = entry.get("weighted_contribution")
        usage[name]["scoring_basis"] = entry.get("scoring_basis")
        usage[name]["calibration_reason"] = entry.get("calibration_exclusion_reason")
        usage[name]["measurement_units"] = entry.get("measurement_units")
        usage[name]["applied_weight"] = entry.get("applied_weight")
        usage[name]["evidence_frame_id"] = producer.get("frame_id")
        usage[name]["measurement_source"] = producer.get("measurement_source","visible_owned_pixels")
        usage[name]["measurement_reliable"] = entry.get("measurement_reliable", producer.get("measurement_reliable"))
        usage[name]["calibration_available"] = bool(entry.get("calibration_id") or entry.get("calibration_enabled"))
        usage[name]["calibration_validated"] = entry.get("calibration_validated") is True
        if entry.get("decision_rule"):
            usage[name]["decision_rule"] = entry["decision_rule"]
        usage[name]["changed_final_decision"] = bool(usage[name]["applied"] and
            (entry.get("actual_influence") or {}).get("changed_classification"))
        if name != "model2":
            producer.update(eligible=usage[name]["eligible"],applied=usage[name]["applied"],used_for_grading=usage[name]["applied"],
                            grading_exclusion_reason=usage[name]["reason"])
    segmentation = analysis.get("segmentation") or {}
    usage["mobilesam"] = feature_status(calculated=(bool(segmentation) and segmentation.get("status") not in {"error", "unavailable"}) or
        inspection.get("source",{}).get("mask_backend") == "mobilesam_experimental",
        eligible=geometry.get("calculated", False), applied=any(v["applied"] for k,v in usage.items() if k != "model2"),
        reason="Mask support only; no independent grade weight.")
    geometry.update(eligible=usage["size"]["eligible"], applied=usage["size"]["applied"],
                    used_for_grading=usage["size"]["applied"], grading_exclusion_reason=usage["size"]["reason"])
    size = (fusion.get("components") or {}).get("size") or {}
    if (usage["size"].get("measurement_source") in {"recorded_decision_fusion","recorded_supporting_fusion"}
            and (not geometry.get("measurement_protocol") or geometry.get("measurement_protocol") != size.get("measurement_method")
                 or geometry.get("frame_id") != usage["size"].get("evidence_frame_id"))):
        geometry.update(eligible=False,applied=False,used_for_grading=False,
            grading_exclusion_reason="Visible geometry has a different or unverified scope. See the recorded size evidence for its grading status.")
    inspection.update(schema_version="inspection_evidence_v1", geometry=geometry, utilization=usage,
                      final_grade=analysis.get("final_grade", "Ungraded"), grading_mode=fusion.get("mode")
                      or (fusion.get("configuration") or {}).get("mode") or inspection.get("grading_mode", "historical"))
    analysis["inspection_evidence"] = inspection
    analysis["grade_trace"] = grade_trace(analysis)
    return analysis


def utilization_totals(events):
    totals = {name:dict.fromkeys(("calculated", "partial", "eligible", "applied", "excluded", "unavailable"),0)
              for name in (*WEIGHTS, "mobilesam")}
    for event in events:
        usage = event.get("analysis", {}).get("inspection_evidence", {}).get("utilization", {})
        for name, totals_for_feature in totals.items():
            entry = usage.get(name, {"unavailable":True})
            for key in totals_for_feature:
                totals_for_feature[key] += int(bool(entry.get(key)))
    return totals
