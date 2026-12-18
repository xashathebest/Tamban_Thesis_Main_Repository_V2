"""Resolve primary, independently reviewed and native Head evidence for publication."""


def presence_summary(state, classified):
    """Project a verified part state and the separate quality flag for display."""
    present = state == "PRESENT"
    absent = state in {"MISSING", "CONFIRMED_ABSENT"}
    detail = ("visible_classified" if present and classified else "visible_unclassified" if present
              else "physically_absent" if absent else "clipped_or_occluded_or_unverified")
    return dict(quality_classified=classified, physically_present=present, physically_absent=absent, state=detail)


def protect_presence(analysis, report):
    """Neither grade nor geometry can erase accepted or reviewed presence."""
    anatomy = analysis.get("anatomical_verification") or {}
    head = (anatomy.get("parts") or {}).get("Head") or {}
    if (head.get("state") in {"PRESENT", "OCCLUDED_OR_OUT_OF_FRAME"}
            and report.get("grade_effect") == "reject"):
        failure = dict(gate="no_verified_head", passed=False,
                       reason="independent_head_presence" if head["state"] == "PRESENT" else "head_not_visible")
        report["rejection_gates"].append(failure)
        report["failed_rejection_gates"].append(failure)
        report["clipping_checks"]["headless_rejection_approved"] = False
        report["measurements"]["used_for_grading"] = False
        report["mathematical_geometry"].update(used_for_grading=False,
                                               grading_blockers=report["failed_rejection_gates"])
        report["measurements"]["head_to_body_size_ratio"] = None
        report["measurements"].pop("head_to_body_size_ratio_basis", None)
    if head.get("state") == "OCCLUDED_OR_OUT_OF_FRAME":
        report.update(state=head["state"], classification="ungraded_occluded", grade_effect="none",
                      used_for_grading=False, decision_reason="head_not_visible", summary=head["reason"])
    elif head.get("state") == "PRESENT" and report.get("state") != "PRESENT":
        report.update(state="PRESENT", classification="present", grade_effect="none", used_for_grading=False,
                      decision_reason="verified_head_presence", summary=head["reason"])
    elif head.get("state") in {"MISSING", "CONFIRMED_ABSENT"} and head.get("source") == "reviewed_anatomy" and anatomy.get("automatic_rejection"):
        report.update(state="CONFIRMED_ABSENT", classification="confirmed_absent",
                      decision_reason="reviewed_head_absence", summary=head["reason"],
                      grade_effect="none", used_for_grading=False)


def publish_head_state(analysis):
    """Run after live confirmation. Keep prior measurement results as evidence."""
    integrity = analysis.get("head_integrity") or {}
    anatomy = analysis.get("anatomical_verification") or {}
    parts = anatomy.get("parts") or {}
    if "Head" not in parts or "state" not in integrity:
        return
    head = dict(parts["Head"])
    pending = analysis.get("verdict_reason_code") == "UG_ANATOMICAL_REJECTION_PENDING"
    if pending:
        integrity.update(frame_classification=integrity["classification"], classification="pending_confirmation",
                         state="UNCERTAIN", grade_effect="none", summary=analysis["verdict_reason_text"],
                         decision_reason="additional_live_frame_required")
        integrity["clipping_checks"]["headless_rejection_approved"] = False
        integrity["frame_summary"] = analysis["explanation"][-1] if analysis.get("explanation") else None
        if analysis.get("explanation"):
            analysis["explanation"] = [*analysis["explanation"][:-1], integrity["summary"]]
        anatomy.update(review_reason=integrity["summary"], uncertainty_causes=["additional_live_frame_required"])
        for name in ("measurements", "mathematical_geometry"):
            integrity[name]["used_for_grading"] = False
    state = integrity["state"]
    if state == "CONFIRMED_ABSENT":
        if head["source"] != "reviewed_anatomy":
            head.update(source="head_integrity_v2", confidence=None)
        head.update(presence_detail="physically_missing", reason=integrity["summary"])
        anatomy.update(status="MISSING", activated=True, missing_regions=list(dict.fromkeys(
            ["Head", *anatomy.get("missing_regions", [])])), automatic_rejection=True,
            rejection_reason=analysis["verdict_reason_text"], reason=analysis["verdict_reason_text"],
            review_reason=None, uncertainty_causes=[])
    elif state == "PRESENT" and head["state"] != "PRESENT":
        # A mask cannot undo a primary association veto.
        state = integrity["state"] = "UNCERTAIN"
        integrity.update(classification="unverified_ownership", decision_reason="head_association_unverified",
                         summary=head["reason"])
    elif state != "PRESENT":
        if state == "OCCLUDED_OR_OUT_OF_FRAME":
            head.update(presence_detail="occluded_or_out_of_frame")
        head.update(reason=integrity["summary"], confidence=None)
        if not anatomy.get("automatic_rejection") and anatomy.get("status") != "UNAVAILABLE":
            anatomy.update(status="UNCERTAIN", review_reason=" ".join(dict.fromkeys(filter(None, (anatomy.get("review_reason"), integrity["summary"])))),
                           reason=integrity["summary"])
    head.update(state=state)
    anatomy["parts"] = {**parts, "Head": head}
    anatomy["head_state"] = state
    result = (analysis.get("part_results") or {}).get("Head")
    if isinstance(result, dict):
        result.update(anatomical_state=state, anatomical_presence_detail=head["presence_detail"],
                      physical_missing={"CONFIRMED_ABSENT": True, "PRESENT": False}.get(state))
    # The support panel can be built before integrity and live confirmation.
    # Synchronize the display copy without inventing a quality classification.
    supporting = analysis.get("supporting_feature_fusion") or {}
    presence = supporting.get("anatomical_presence") or {}
    if "Head" in presence:
        classified = presence["Head"].get("quality_classified") is True
        supporting["anatomical_presence"] = {**presence, "Head": {
            **presence["Head"], **presence_summary(state, classified)}}
    fusion = analysis.get("feature_fusion") or {}
    fusion["anatomical_verification"] = anatomy
    decision = fusion.get("decision_fusion") or {}
    if "anatomical_verification" in decision:
        decision["anatomical_verification"] = anatomy
    if state == "CONFIRMED_ABSENT":
        decision.update(decision_state="ANATOMY_REJECTED", review_required=False,
                        automatic_status="AUTOMATIC", review_reasons=[])

