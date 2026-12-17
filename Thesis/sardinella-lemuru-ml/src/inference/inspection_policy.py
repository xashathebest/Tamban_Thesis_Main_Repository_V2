"""Attribute-aware, explicitly experimental 70/15/5/5/5 evidence fusion.

No candidate detector establishes a confirmed defect or physical absence.
Original identity, temporal and independent rejection gates remain authoritative.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
from functools import lru_cache

from src.inference.inspection_evidence import GRADES, WEIGHTS, finite, sync_inspection_evidence


INDEPENDENT_OVERRIDES = {"secondary_anatomical_verification", "confirmed_physical_head_absence", "validated_structural_rejection",
                         "corroborated_provisional_color_rejection"}


def _support(a=0., b=0., c=0., rejected=0.):
    return dict(zip(GRADES, (a,b,c,rejected)))


def retain_recorded_policy(analysis, inspection, mode):
    """Project the existing decision without treating display pixels as a new rule."""
    result=dict(analysis)
    decision = (analysis.get("feature_fusion") or {}).get("decision_fusion") or {}
    recorded_features = decision.get("features") or {}
    recorded_weights = decision.get("effective_weights") or {}
    recorded_contributions = decision.get("per_source_class_contributions") or {}
    configuration = (analysis.get("grading_config") or {}).get("supporting_features")
    independent = (analysis.get("override") or {}).get("source") in INDEPENDENT_OVERRIDES
    components={}
    for name,weight in WEIGHTS.items():
        key="cracks" if name=="crack" else name
        original = recorded_features.get(key) or {}
        used=bool(original.get("used_for_grading"))
        if name=="model2":used=analysis.get("final_grade") in GRADES
        components[name]={"configured_weight":weight,"calculated":original.get("extracted",False),
            "eligible":used or original.get("eligible",False),"used_in_final_decision":used,
            "measurement_reliable":original.get("measurement_reliability"),
            "calibration_validated":original.get("calibration_validated"),
            "effective_weight":recorded_weights.get(key,1. if name=="model2" and used else 0.),
            "applied_weight":recorded_weights.get(key,1. if name=="model2" and used else 0.),
            "actual_weighted_contribution":recorded_contributions.get(key,
                original.get("weighted_class_contributions",analysis.get("weighted_scores",{}) if name=="model2" else {})),
            "exclusion_reason":"Recorded grading policy retained." if used else "Visible measurement only; recorded policy retained.",
            "measurement_source":"recorded_decision_fusion"}
        components[name]["raw_measurements"]=original.get("measurements",{})
        if independent:
            components[name].update(applied_weight=0., used_in_final_decision=False,
                                    actual_weighted_contribution=_support(),
                                    exclusion_reason="Independent rejection determined the verdict.")
    result["inspection_evidence"]={**inspection,"grading_mode":mode}
    result["supporting_feature_fusion"]={"schema_version":"recorded_policy_projection_v1","mode":mode,"components":components,
        "contribution_applied":any(row["used_in_final_decision"] for name,row in components.items() if name != "model2"),
        "final_grade":analysis.get("final_grade"),"final_support":analysis.get("final_support",analysis.get("final_score"))}
    if configuration:
        result["supporting_feature_fusion"]["configuration"] = configuration
    return sync_inspection_evidence(result)


def apply_inspection_policy(analysis, *, size_references=None):
    result = dict(analysis)
    inspection = deepcopy(analysis.get("inspection_evidence") or {})
    if not inspection or inspection.get("historical_projection"):
        return result
    decision = (analysis.get("feature_fusion") or {}).get("decision_fusion") or {}
    if (analysis.get("override") or {}).get("source") in INDEPENDENT_OVERRIDES:
        return retain_recorded_policy(analysis, inspection, "independent_rejection")
    if decision.get("mode")=="calibrated_fusion":
        return retain_recorded_policy(analysis,inspection,"calibrated_fusion")
    if os.getenv("TAMBAN_SUPPORTING_MODE", "experimental").strip().lower() == "measure_only" or inspection.get("policy_enabled") is False:
        return retain_recorded_policy(analysis,inspection,"measure_only")
    if not any(inspection.get(k,{}).get("calculated") for k in ("geometry","crack","color","texture")):
        return retain_recorded_policy(analysis,inspection,"unavailable_supporting_measurements")
    old = analysis.get("supporting_feature_fusion") or {}
    if old.get("schema_version") == "attribute_support_v1":
        return sync_inspection_evidence(result)
    result["inspection_evidence"] = inspection
    scores = dict(analysis.get("feature_fusion", {}).get("primary_anatomical", {}).get("scores") or analysis.get("weighted_scores") or {})
    scores = {g:float(scores.get(g,0) or 0) for g in GRADES}
    original_grade = analysis.get("final_grade", "Ungraded")
    geometry, damage, color, texture = (inspection.get(k) or {} for k in ("geometry", "crack", "color", "texture"))
    prior_damage=(inspection.get("positive_damage_observation") or {}).get("crack",{})
    if prior_damage.get("assessment_reliable") and prior_damage.get("accepted_candidate_count",0)>0:
        damage=prior_damage
    anatomy = analysis.get("anatomical_verification") or analysis.get("feature_fusion", {}).get("anatomical_verification", {})
    parts = analysis.get("part_results") or {}
    reason_codes = analysis.get("reason_codes") or []
    blocking = [r for r in reason_codes if str(r).startswith("UG_") and r not in {"UG_LOW_GRADE_SUPPORT", "UG_LOW_MARGIN", "UG_WEIGHTED_SUPPORT_UNCERTAIN"}]
    presence = {}
    for region in ("Head", "Body", "Tail"):
        classified = parts.get(region, {}).get("present") is True
        state = anatomy.get("parts", {}).get(region, {}).get("state", "UNCERTAIN")
        presence[region] = {"quality_classified": classified, "physically_present": classified or state=="PRESENT",
                            "physically_absent": state=="MISSING", "state": "visible_classified" if classified else "visible_unclassified" if state=="PRESENT" else "physically_absent" if state=="MISSING" else "clipped_or_occluded_or_unverified"}
    # A reviewed Head presence can satisfy anatomy without fabricating a quality score.
    if (presence["Head"]["physically_present"] and not presence["Head"]["quality_classified"]
            and presence["Body"]["quality_classified"]):
        blocking = [r for r in blocking if r not in {"UG_MISSING_PART_EVIDENCE", "UG_ANATOMY_UNCERTAIN", "UG_INSUFFICIENT_COVERAGE", "UG_INSUFFICIENT_REGIONS"}]
        available = [r for r in ("Body","Tail") if parts.get(r,{}).get("present")]
        weights = analysis.get("grading_config", {}).get("weights", {"Body":.6, "Head":.25, "Tail":.15})
        weights = {r:weights.get(r, weights.get(r.lower(), .6 if r=="Body" else .15)) for r in available}
        total = sum(weights.values())
        if total:
            scores = {g:sum(weights[r]*(parts[r].get("grade_evidence") or {}).get(g,0)/total for r in available) for g in GRADES}
    components = {}
    model_used = not blocking and any(scores.values())
    for name, weight in WEIGHTS.items():
        components[name] = {"configured_weight":weight, "eligible":False, "calculated":False,
            "used_in_final_decision":False, "applied_weight":0., "effective_weight":0., "class_evidence":{},
            "actual_weighted_contribution":_support(), "exclusion_reason":"No eligible measurement."}
    yellow = color.get("values", {}).get("yellow_coverage_percent")
    yellowing = bool(color.get("measurement_reliability",0)>=.6 and finite(yellow) and yellow>=10)
    damage_reliable = bool(damage.get("assessment_reliable"))
    accepted_damage = damage_reliable and damage.get("accepted_candidate_count",0)>0
    wide = False
    reference = (size_references or {}).get(geometry.get("measurement_protocol"), {})
    ratio = geometry.get("values", {}).get("robust_width_to_length_ratio")
    if geometry.get("calculated") and reference.get("fit_role")=="calibration_reference" and reference.get("independent_groups",0)>=5:
        lo, hi = reference.get("q25"), reference.get("q75")
        if finite(ratio) and finite(lo) and finite(hi) and hi>lo:
            broadness = max(0., min(1., (ratio-lo)/(hi-lo)))
            wide = broadness>=.8 and not geometry.get("partial")
            components["size"].update(eligible=True, class_evidence=_support(.85-.35*broadness, .6, .2+.65*broadness),
                                      reliability=geometry.get("measurement_reliability",0), exclusion_reason=None)
    if not components["size"]["eligible"]:
        components["size"]["exclusion_reason"] = "Matching geometry protocol reference is unavailable; visible values remain available."
    if damage_reliable:
        coverage = damage.get("dark_damage_coverage_percent",0)
        support = _support(.15,.85, .15) if accepted_damage else _support(.75,.2,.1)
        components["crack"].update(eligible=True, class_evidence=support,
                                  reliability=damage.get("measurement_reliability",.7), exclusion_reason=None,
                                  evidence_frame_id=damage.get("frame_id"),
                                  assessment="suspected_damage" if accepted_damage else "no_candidates_on_usable_visible_surface")
    if color.get("calculated") and color.get("measurement_reliability",0)>=.6 and finite(yellow):
        components["color"].update(eligible=True, class_evidence=_support(.2,.9,.85 if wide else .3) if yellowing else _support(.8,.2,.1),
                                  reliability=color["measurement_reliability"], exclusion_reason=None)
    # Descriptive texture is retained; no invented class-specific reference.
    components["texture"]["exclusion_reason"] = "Texture measured outside candidate damage; class calibration pending."
    body_reference=analysis.get("feature_fusion",{}).get("experimental_body_features",{})
    existing_texture=body_reference.get("features",{}).get("texture",{})
    texture_support=existing_texture.get("class_support") or {}
    if (existing_texture.get("used_for_grading") is True and not accepted_damage
            and all(finite(texture_support.get(g)) and 0<=texture_support[g]<=1 for g in GRADES)):
        components["texture"].update(eligible=True,class_evidence=dict(texture_support),reliability=.75,exclusion_reason=None,
            measurement_source="existing_body_texture_reference",
            raw_measurements=analysis.get("frame_quality",{}).get("latest",{}).get("body_feature_evidence",{}).get("values",{}),
            evidence_frame_id=body_reference.get("measurement_frame_id"))
    elif existing_texture.get("used_for_grading") is True and accepted_damage:
        components["texture"]["exclusion_reason"]="Existing Body texture support withheld to avoid penalizing the same suspected damage twice."
    components["model2"].update(eligible=model_used, class_evidence=scores, reliability=1., exclusion_reason=None if model_used else "; ".join(blocking))
    effective_model = 1.
    for name in ("size","crack","color","texture"):
        entry = components[name]
        producer = geometry if name=="size" else inspection.get(name) or {}
        entry["calculated"] = producer.get("calculated",False) or entry.get("measurement_source")=="existing_body_texture_reference"
        if entry["eligible"] and model_used:
            weight = WEIGHTS[name]*max(0., min(1., entry.get("reliability",0)))
            effective_model -= weight
            entry.update(used_in_final_decision=True, applied_weight=weight, effective_weight=weight,
                         actual_weighted_contribution={g:weight*entry["class_evidence"][g] for g in GRADES})
        elif entry["eligible"]:
            entry["exclusion_reason"] = "Calculated and eligible; final grading held by original evidence gates."
    components["model2"].update(calculated=any(scores.values()), used_in_final_decision=model_used,
        applied_weight=effective_model if model_used else 0., effective_weight=effective_model if model_used else 0.,
        actual_weighted_contribution={g:effective_model*scores[g] if model_used else 0. for g in GRADES})
    combined = {g:sum(c["actual_weighted_contribution"][g] for c in components.values()) for g in GRADES} if model_used else scores
    ordered = sorted(GRADES, key=lambda g:-combined[g])
    grade = ordered[0] if model_used else "Ungraded"
    holds = list(blocking)
    threshold = analysis.get("grading_config",{}).get("final_verdict_threshold",.5)
    margin = analysis.get("grading_config",{}).get("minimum_grade_margin",0.)
    if model_used and (combined[grade]<threshold or combined[grade]-combined[ordered[1]]<=max(1e-9,margin)):
        holds.append("UG_ATTRIBUTE_LOW_SUPPORT_OR_TIE")
    # Reliable part-level defects cannot be averaged away by a clean Body.
    region_defect = any(max((part.get("grade_evidence") or {}).get(g,0) for g in ("Class B","Class C"))>=.65
                        and max((part.get("grade_evidence") or {}).get(g,0) for g in ("Class B","Class C")) > (part.get("grade_evidence") or {}).get("Class A",0)
                        for part in parts.values() if isinstance(part,dict) and part.get("present"))
    if grade=="Class A" and (accepted_damage or yellowing or region_defect):
        holds.append("UG_CLASS_A_CONFLICTING_DEFECT_EVIDENCE")
    approved_wide=wide and reference.get("approved_class_c_width_criterion") is True
    if grade=="Class C" and not (yellowing and approved_wide):
        holds.append("UG_CLASS_C_YELLOWING_AND_APPROVED_SIZE_REQUIRED")
    if holds:
        grade="Ungraded"
    rejection = {"rejected":False, "reason":None, "suspected_candidates_can_reject":False}
    if original_grade=="Rejected" or anatomy.get("automatic_rejection"):
        grade="Rejected"
        rejection.update(rejected=True, reason="Existing independent Rejected or confirmed missing anatomy evidence preserved.")
    # A reviewed severe defect can reject; an unvalidated candidate cannot.
    if inspection.get("confirmed_rejection", {}).get("approved") is True and inspection["confirmed_rejection"].get("source_bound") is True:
        grade="Rejected"
        rejection.update(rejected=True,reason=inspection["confirmed_rejection"].get("reason"))
    independent_regional_conflict = original_grade == "Class A" and region_defect
    if grade == "Ungraded" and original_grade in GRADES[:3] and not blocking and not independent_regional_conflict:
        result = retain_recorded_policy(analysis, inspection, "unvalidated_conflict_retains_supported_grade")
        result["supporting_feature_fusion"]["experimental_review_reasons"] = holds
        return result
    if rejection["rejected"]:
        for name,c in components.items():
            if name != "model2":
                c.update(used_in_final_decision=False,applied_weight=0.,effective_weight=0.,actual_weighted_contribution=_support(),
                         exclusion_reason="Independent rejection determined the final verdict; measurement retained.")
        combined=dict(scores)
        components["model2"].update(used_in_final_decision=True,eligible=True,applied_weight=1.,effective_weight=1.,actual_weighted_contribution=dict(scores))
    support = (analysis.get("final_support",analysis.get("final_score")) if rejection["rejected"] else combined.get(grade)) if grade!="Ungraded" else None
    report = {"schema_version":"attribute_support_v1", "mode":"experimental_unvalidated", "components":components,
        "configured_weights":dict(WEIGHTS), "combined_scores":combined, "original_grade":original_grade,
        "final_grade":grade, "final_support":support, "changed_classification":grade!=original_grade,
        "contribution_applied":any(c["used_in_final_decision"] for k,c in components.items() if k!="model2"),
        "attributes":{"yellowing":yellowing, "wide_body":wide, "approved_wide_body":approved_wide, "suspected_damage":accepted_damage,
                      "confirmed_damage":False, "regional_model_defect":region_defect},
        "holds":holds, "anatomical_presence":presence, "independent_rejection":rejection,
        "accuracy_improvement_validated":False, "interpretation":"Experimental support and attribute safeguards; candidates remain unconfirmed."}
    fusion = deepcopy(analysis.get("feature_fusion") or {})
    fusion.update(final_grade=grade, final_support=support, final_scores=combined,
                  contributions_applied=[name for name,c in components.items() if c["used_in_final_decision"]])
    if isinstance(fusion.get("decision_fusion"), dict):
        fusion["decision_fusion"].update(final_fused_prediction=grade, decision_confidence=support,
            final_decision_authority="attribute_support_v1", final_reason_codes=holds,
            review_required=grade=="Ungraded", per_class_combined_support=combined)
    result.update(supporting_feature_fusion=report, final_grade=grade, final_score=support, final_support=support,
        feature_fusion=fusion,
        weighted_scores=combined, provisional_grade=ordered[0], provisional_score=combined[ordered[0]],
        verdict_status="NEEDS_REVIEW" if grade=="Ungraded" else "AUTO_GRADED",
        reason_codes=holds if grade=="Ungraded" else ["RJ_INDEPENDENT_EVIDENCE" if grade=="Rejected" else "GR_ATTRIBUTE_SUPPORT"],
        verdict_reason_code=holds[0] if grade=="Ungraded" and holds else "RJ_INDEPENDENT_EVIDENCE" if grade=="Rejected" else "GR_ATTRIBUTE_SUPPORT",
        verdict_reason_text="; ".join(holds) if grade=="Ungraded" else "Attribute-aware experimental evidence assessment.",
        grading_evidence_mode="experimental_unvalidated")
    return sync_inspection_evidence(result)


@lru_cache(maxsize=2)
def _read_size_references(path, modified_ns):
    return json.loads(Path(path).read_text(encoding="utf-8")).get("protocols",{})


def load_size_references():
    path = Path(__file__).resolve().parents[2]/"configs/visible_geometry_references.json"
    return _read_size_references(str(path), path.stat().st_mtime_ns) if path.exists() else {}


def apply_model1_rejection(analysis, *, confidence, source_class="Rejected"):
    """Explicit trained Model 1 rejection is independent of optional anatomy."""
    result=deepcopy(analysis)
    evidence={"source":"Model 1 trained Rejected label", "source_class":source_class,
              "confidence":confidence,"confidence_kind":"detector_evidence_not_final_grade_probability"}
    result.update(final_grade="Rejected",final_score=None,final_support=None,verdict_status="AUTO_GRADED",
        verdict_reason_code="RJ_MODEL1_TRAINED_EVIDENCE",reason_codes=["RJ_MODEL1_TRAINED_EVIDENCE"],
        verdict_reason_text="Explicit trained Model 1 rejection preserved independently of optional Tail evidence.",
        override=evidence,physical_rejection_assessment=evidence)
    fusion = result.setdefault("feature_fusion", {})
    if isinstance(fusion, dict):
        fusion.update(final_grade="Rejected",final_support=None)
        if isinstance(fusion.get("decision_fusion"),dict):
            fusion["decision_fusion"].update(final_fused_prediction="Rejected",decision_confidence=None,
                final_decision_authority="model1_trained_rejection",review_required=False)
    if isinstance(result.get("supporting_feature_fusion"),dict):
        result["supporting_feature_fusion"].update(final_grade="Rejected",final_support=None,independent_rejection=evidence)
        for c in result["supporting_feature_fusion"].get("components",{}).values():
            c.update(used_in_final_decision=False,applied_weight=0.,effective_weight=0.,actual_weighted_contribution=_support(),
                     exclusion_reason="Model 1 trained rejection determined the final verdict; feature measurements retained.")
    return sync_inspection_evidence(result)
