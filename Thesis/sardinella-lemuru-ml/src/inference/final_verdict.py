"""Publication boundary for a new inspection. Reading a record never regrades it."""
from dataclasses import replace
from math import isfinite

from src.inference.grading_policy import GRADE_NAMES

SCHEMA = "inspection_verdict_v1"


def publish(analysis, grade, support):
    """Commit one grade, retaining stage predictions for diagnostics only."""
    grade = grade if grade in GRADE_NAMES else "Ungraded"
    if (grade == "Ungraded" or type(support) not in (int, float)
            or not isfinite(support) or not 0 <= support <= 1):
        support = None
    status = "NEEDS_REVIEW" if grade == "Ungraded" else "AUTO_GRADED"
    code = analysis.get("verdict_reason_code")
    mixture = analysis.get("supporting_feature_fusion") or {}
    fusion = analysis.get("feature_fusion") or {}
    override = analysis.get("override") or {}
    if grade == "Ungraded":
        authority = "evidence_hold"
    elif analysis.get("model1_direct_rejection"):
        authority = "model1_direct_rejection"
    elif override.get("applied"):
        authority = override.get("source") or "independent_rule"
    elif mixture.get("contribution_applied"):
        authority = analysis.get("grading_evidence_mode") or "supporting_fusion"
    elif fusion.get("contributions_applied"):
        authority = "reviewed_feature_rule"
    else:
        authority = "anatomical_grading"
    return project(analysis, dict(schema=SCHEMA, grade=grade, support=support, status=status,
                                  reason_code=code, authority=authority))


def project(analysis, verdict):
    """Copy a committed decision, even if a compact record omits the deciding stage."""
    grade, support = verdict["grade"], verdict.get("support")
    authority = verdict.get("authority")
    analysis.update(final_grade=grade, ai_final_grade=grade, final_support=support,
                    final_score=support, verdict_status=verdict["status"],
                    verdict_reason_code=verdict.get("reason_code"), final_verdict=dict(verdict))
    for name in ("feature_fusion", "supporting_feature_fusion", "inspection_evidence"):
        stage = analysis.get(name)
        if not isinstance(stage, dict):
            continue
        stage = analysis[name] = dict(stage)
        if stage.get("final_grade") not in (None, grade):
            stage.setdefault("stage_prediction", {"grade": stage.get("final_grade"),
                                                  "support": stage.get("final_support")})
        stage.update(final_grade=grade, final_support=support)
        if name == "supporting_feature_fusion" and grade != "Ungraded":
            stage.pop("review_recommendation", None)
        decision = stage.get("decision_fusion")
        if isinstance(decision, dict):
            updated = dict(decision)
            if decision.get("final_fused_prediction") != grade or decision.get("decision_confidence") != support:
                updated.setdefault("pre_override_prediction", dict(grade=decision.get("final_fused_prediction"),
                                                                    support=decision.get("decision_confidence")))
                updated.update(final_decision_authority=authority, final_reason_codes=analysis.get("reason_codes", []))
            updated.update(final_fused_prediction=grade, decision_confidence=support,
                           review_required=grade == "Ungraded")
            stage["decision_fusion"] = updated
    return analysis


def finalize_observation(observation, policy, *, source):
    """Adjudicate the independently verified physical rule after score fusion."""
    from src.inference.anatomical_resolution import apply_physical_rejection
    from src.inference.inspection_evidence import sync_inspection_evidence

    if observation.analysis.get("verdict_reason_code") != "UG_ANATOMICAL_REJECTION_PENDING":
        observation = apply_physical_rejection(observation, policy, source=source)
    a = publish(dict(observation.analysis), observation.quality, observation.quality_confidence)
    return replace(observation, quality_confidence=a["final_support"], analysis=sync_inspection_evidence(a))
