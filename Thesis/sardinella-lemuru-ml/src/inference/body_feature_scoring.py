"""Explicit experimental annotation-trained Body score mixing.

Independent Body labels cannot be promoted to whole-fish truth. Therefore this
stage only replaces a bounded fraction of Body evidence, then invokes the
existing anatomical policy. It never declares candidate pixels confirmed defects.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from collections.abc import Mapping

import numpy as np

from src.inference.grading_policy import GRADE_NAMES, grade_fish

SCHEMA="experimental_body_feature_scoring_v1"
FAMILY_KEYS={
    "size":["body_median_width_to_extent","body_p90_width_to_extent","body_area_to_extent_squared",
            "body_central_to_shoulders_ratio","body_positive_bulge_area_fraction","body_side_straightness_residual"],
    "color":["color.mean_value","color.specular_ratio_proxy","color.yellow_ratio_proxy","color.brown_ratio_proxy","color.mean_saturation"],
    "texture":["texture.glcm_entropy","texture.glcm_homogeneity","texture.glcm_contrast","texture.lbp_nonuniform_ratio","texture.mean_gradient_proxy"],
    "cracks":["dark.dark_fraction","dark.largest_dark_component_fraction","dark.mean_dark_to_body_contrast","dark.dark_light_mean_separation"],
}


def validate_artifact(artifact):
    if not isinstance(artifact,dict) or artifact.get("schema_version")!=SCHEMA:
        raise ValueError("Body scoring artifact unavailable or incompatible")
    if artifact.get("target")!="independent_body_grade" or artifact.get("classes")!=list(GRADE_NAMES):
        raise ValueError("Body scoring target/classes mismatch")
    if artifact.get("extractor_version")!="owned_body_measurements_v2" or artifact.get("mask_backend")!="mobilesam_experimental":
        raise ValueError("Body extractor or segmentation mismatch")
    if artifact.get("deployment_status")!="experimental_user_requested" or artifact.get("accuracy_improvement_validated") is not False:
        raise ValueError("Experimental artifact must not claim validated accuracy")
    if not isinstance(artifact.get("artifact_id"),str) or not artifact["artifact_id"]:
        raise ValueError("Artifact identifier is required")
    extent=np.asarray(artifact.get("texture_native_extent_range"),dtype=float)
    if extent.shape!=(2,) or not np.isfinite(extent).all() or extent[0]<=0 or extent[1]<extent[0]:
        raise ValueError("Invalid native texture scale range")
    weights=artifact.get("body_feature_weights",{})
    if set(weights)!=set(FAMILY_KEYS) or any(not isinstance(v,(int,float)) or isinstance(v,bool) or not np.isfinite(v) or v<0 for v in weights.values()) or not np.isclose(sum(weights.values()),.30):
        raise ValueError("Body feature weights must total the explicit 30% budget")
    for family,keys in FAMILY_KEYS.items():
        model=artifact.get("families",{}).get(family,{})
        if model.get("keys")!=keys:raise ValueError("Feature definition mismatch")
        for key,shape in (("mean",(len(keys),)),("scale",(len(keys),)),("coefficients",(4,len(keys))),
                          ("intercept",(4,)),("minimum",(len(keys),)),("maximum",(len(keys),))):
            array=np.asarray(model.get(key),dtype=float)
            if array.shape!=shape or not np.isfinite(array).all():raise ValueError("Invalid feature parameters")
        if np.any(np.asarray(model["scale"])<=0) or np.any(np.asarray(model["maximum"])<model["minimum"]):raise ValueError("Invalid feature range")
    return artifact


def load_artifact(path=None):
    path=Path(path) if path else Path(__file__).resolve().parents[2]/"configs/body_feature_scoring.json"
    try:
        data=path.read_bytes();artifact=validate_artifact(json.loads(data))
        return artifact,hashlib.sha256(data).hexdigest(),None
    except (OSError,ValueError,TypeError,KeyError) as error:
        return None,None,str(error)


def predict_family(values,model):
    x=np.asarray([values.get(k,np.nan) for k in model["keys"]],float)
    if not np.isfinite(x).all():return None,"feature_measurements_missing"
    if np.any(x<np.asarray(model["minimum"])-1e-9) or np.any(x>np.asarray(model["maximum"])+1e-9):
        return None,"outside_observed_training_range"
    z=(x-model["mean"])/model["scale"]
    logits=np.asarray(model["coefficients"])@z+model["intercept"]
    probabilities=np.exp(logits-logits.max());probabilities/=probabilities.sum()
    return probabilities,None


def resolve_body_feature_observation(latest, observation, *, fish_id, frame_id,
                                     candidate_frame_count, temporal_evidence_limit):
    """Reuse an observed score input during a deliberately unsampled live frame.

    Pixels and masks stay attached to their original frame. Only a same-fish
    observation still inside the active temporal window may supply score input;
    a failed segmentation, moved geometry or an operator-disabled backend cannot.
    The same checks apply when replaying a saved decision.
    """
    current = latest.get("body_feature_evidence", {})
    if not isinstance(observation, Mapping) or not isinstance(current, Mapping):
        return current, frame_id
    sampling = latest.get("adaptive_segmentation", {})
    anatomy = latest.get("anatomical_verification", {})
    source = latest.get("source_context", {})
    previous_source = observation.get("source_context", {})
    measurements = observation.get("measurements", {})
    if not all(isinstance(item, Mapping) for item in
               (sampling, anatomy, source, previous_source, measurements)):
        return current, frame_id
    metadata = measurements.get("metadata", {})
    current_metadata = current.get("metadata", {})
    primary = anatomy.get("primary", {})
    if (not isinstance(metadata, Mapping) or not isinstance(current_metadata, Mapping)
            or not isinstance(primary, Mapping)
            or not all(isinstance(primary.get(part), Mapping) for part in ("Head", "Body"))):
        return current, frame_id
    index = observation.get("source_candidate_index")
    sampling_epoch = latest.get("body_feature_sampling_epoch", 0)
    source_frame_id = observation.get("source_frame_id")
    valid_indices = (type(index) is int and type(candidate_frame_count) is int
                     and 0 < index < candidate_frame_count
                     and candidate_frame_count - index < temporal_evidence_limit
                     and type(sampling_epoch) is int and 0 <= sampling_epoch <= index)
    if (observation.get("schema_version") != "body_feature_observation_v1"
            or observation.get("fish_id") != fish_id
            or observation.get("observation_frame_id") != frame_id
            or not isinstance(source_frame_id, (int, str)) or isinstance(source_frame_id, bool)
            or source_frame_id == frame_id or not valid_indices
            or metadata.get("fish_id") != fish_id or metadata.get("frame_id") != source_frame_id
            or not source.get("source_id") or source.get("source_id") != previous_source.get("source_id")
            or sampling.get("backend") != "geometry_only"
            or sampling.get("last_reason") != "stable_geometry_waiting_for_refresh"
            or current.get("status") != "unavailable" or current_metadata.get("backend") != "geometry_only"
            or latest.get("usable", True) is not True or latest.get("model2_available", True) is not True
            or latest.get("parent_usable", True) is not True
            or any(latest.get(key) for key in ("association_ambiguous", "parent_uncertain", "evidence_identity_mismatch", "source_pixels_mismatch"))
            or str(latest.get("association_status", "")).lower() in {"ambiguous", "association_ambiguous", "unassigned", "rejected"}
            or anatomy.get("status") != "PRESENT"
            or not all(primary[part].get("detected") is True for part in ("Head", "Body"))):
        return current, frame_id
    return measurements, source_frame_id


def apply_body_features(baseline, policy_input, policy, measurements, artifact, *, fish_id, frame_id,
                        enabled=False, prior_scoring_applied=False, restricted_grades=(), anatomy=None):
    """Return verdict and exact point ledger. No missing/rejected gate is relaxed."""
    configured=artifact.get("body_feature_weights",{}) if isinstance(artifact,dict) else {}
    report={"mode":"experimental_body_features","enabled":bool(enabled),"used_for_grading":False,
        "accuracy_improvement_validated":False,"reference_unit":"independent_body_grade",
        "model_only_prediction":baseline.final_grade or "Ungraded","model_only_scores":dict(baseline.weighted_scores),
        "final_grade":baseline.final_grade or "Ungraded","combined_scores":dict(baseline.weighted_scores),
        "classification_changed":False,"configured_body_weights":{"model2":.70,**configured},
        "effective_whole_fish_weights":{"model2":1.,**dict.fromkeys(FAMILY_KEYS,0.)},
        "features":{},"exclusion_reasons":[],"measurement_fish_id":fish_id,"measurement_frame_id":frame_id,
        "observation_retained":False,"interpretation":"Experimental Body support from existing part annotations; not calibrated whole-fish probabilities or verified crack detection."}
    reasons=report["exclusion_reasons"]
    if not enabled:reasons.append("experimental_body_scoring_disabled")
    try:validate_artifact(artifact)
    except (ValueError,TypeError):reasons.append("body_scoring_artifact_invalid_or_unavailable")
    if prior_scoring_applied:reasons.append("another_supporting_score_path_already_applied")
    if baseline.final_grade=="Rejected" or baseline.override:reasons.append("mandatory_rejection_preserved")
    if baseline.final_grade is None:
        reasons.extend(r for r in baseline.reason_codes if r not in {"UG_LOW_GRADE_SUPPORT","UG_LOW_MARGIN"})
        if not baseline.reason_codes:reasons.append("baseline_evidence_unverified")
    if not {"Body","Head"}.issubset(baseline.observed_regions):reasons.append("required_body_head_evidence_unavailable")
    evidence=measurements if isinstance(measurements,dict) else {}
    meta=evidence.get("metadata",{})
    if meta.get("fish_id")!=fish_id or meta.get("frame_id")!=frame_id or frame_id is None:reasons.append("body_measurement_identity_mismatch")
    if evidence.get("extractor_version")!="owned_body_measurements_v2" or evidence.get("status")!="estimated_measurements":reasons.append("body_measurements_unavailable")
    if meta.get("backend")!="mobilesam_experimental" or meta.get("parent_isolation_reliable") is not True:reasons.append("native_body_ownership_checks_unavailable")
    if any(meta.get(k) for k in ("ownership_ambiguous","stale_source_frame","shared_pixels_excluded","neighbor_box_pixels_excluded","analysis_crop_truncated")):
        reasons.append("body_pixels_ambiguous_stale_or_truncated")
    if evidence.get("body_pixel_count",0)<128 or evidence.get("largest_body_component_fraction",0)<.98:reasons.append("body_mask_fragmented_or_insufficient")
    anatomical=anatomy if isinstance(anatomy,dict) else {}
    if anatomical.get("automatic_rejection") or any(p.get("state") in {"MISSING","UNCERTAIN"} for p in anatomical.get("parts",{}).values()):
        reasons.append("essential_anatomy_not_confirmed")
    for family in FAMILY_KEYS:
        report["features"][family]={"configured_body_weight":configured.get(family,0.),"effective_whole_fish_weight":0.,
            "used_for_grading":False,"class_support":None,"weighted_class_contributions":dict.fromkeys(GRADE_NAMES,0.),
            "class_score_change":dict.fromkeys(GRADE_NAMES,0.),"reasons":list(dict.fromkeys(reasons)),
            "measurement_semantics":"dark surface candidates; not confirmed cracks or belly holes" if family=="cracks" else family}
    if reasons:return baseline,report
    scores=deepcopy(dict(policy_input.part_scores));raw=np.array([scores["Body"].get(g,0.) for g in GRADE_NAMES],float)
    # Features redistribute observed Body evidence; they cannot manufacture
    # detection confidence or substitute for missing anatomical observations.
    body_mass=float(raw.max());body_weight=baseline.effective_weights["Body"]
    adjustment=np.zeros(4);active_weight=0.
    for family,model in artifact["families"].items():
        info=report["features"][family];weight=configured[family]
        if weight<=0:info["reasons"].append("zero_weight_selected_by_grouped_training");continue
        if family=="texture":
            length=evidence.get("values",{}).get("body_axial_extent_px",0.)
            low,high=artifact["texture_native_extent_range"]
            if not low<=length<=high:info["reasons"].append("texture_pixel_scale_outside_training_range");continue
        support,error=predict_family(evidence.get("values",{}),model)
        if error:info["reasons"].append(error);continue
        delta=weight*(body_mass*support-raw);adjustment+=delta;active_weight+=weight
        actual=body_weight*weight
        info.update(used_for_grading=True,effective_whole_fish_weight=actual,
            class_support=dict(zip(GRADE_NAMES,support.tolist())),
            weighted_class_contributions=dict(zip(GRADE_NAMES,(actual*body_mass*support).tolist())),
            class_score_change=dict(zip(GRADE_NAMES,(body_weight*delta).tolist())))
        report["effective_whole_fish_weights"][family]=actual
    if active_weight<=0:return baseline,report
    scores["Body"]=dict(zip(GRADE_NAMES,np.clip(raw+adjustment,0,1).tolist()))
    candidate=grade_fish(replace(policy_input,part_scores=scores),policy)
    unvalidated_hold = baseline.final_grade is not None and candidate.final_grade is None
    if unvalidated_hold or candidate.final_grade in restricted_grades:
        report["exclusion_reasons"].append("unvalidated_conflict_retains_supported_grade" if unvalidated_hold
                                            else "candidate_grade_restricted_by_reviewed_anatomy")
        for info in report["features"].values():
            info.update(used_for_grading=False,effective_whole_fish_weight=0.,weighted_class_contributions=dict.fromkeys(GRADE_NAMES,0.),class_score_change=dict.fromkeys(GRADE_NAMES,0.))
        report["effective_whole_fish_weights"]={"model2":1.,**dict.fromkeys(FAMILY_KEYS,0.)}
        return baseline,report
    report.update(used_for_grading=True,final_grade=candidate.final_grade or "Ungraded",combined_scores=candidate.weighted_scores,
        classification_changed=candidate.final_grade!=baseline.final_grade,adjusted_body_scores=scores["Body"],
        original_body_scores=dict(zip(GRADE_NAMES,raw.tolist())),body_evidence_mass=body_mass,
        effective_body_model2_weight=1-active_weight,final_reason_codes=list(candidate.reason_codes),
        artifact_id=artifact["artifact_id"],limitations=artifact.get("limitations",[]))
    report["model2_remaining_contributions"]={g:baseline.weighted_scores[g]-body_weight*active_weight*raw[i] for i,g in enumerate(GRADE_NAMES)}
    report["effective_whole_fish_weights"]["model2"]=1-body_weight*active_weight
    return candidate,report
