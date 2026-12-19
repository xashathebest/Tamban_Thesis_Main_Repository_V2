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


def withhold_deferred_head(current, previous):
    """Keep the current observation and scores, without reusing an older mask."""
    from copy import deepcopy
    from src.inference.head_integrity import apply_head_integrity
    from src.inference.inspection_evidence import sync_inspection_evidence
    a = deepcopy(current)
    prior = previous.get("head_integrity") or {}
    report = a.get("head_integrity") or {}
    prior_frame = prior.get("dispute_frame_id", (previous.get("inspection_source") or {}).get("frame_id"))
    report.update(state="UNCERTAIN", grade_effect="withhold", classification="unverified_head_identity",
                  decision_reason="native_head_review_deferred", dispute_frame_id=prior_frame,
                  summary="Head identity was disputed on this track. Waiting for a fresh native mask check.",
                  candidate_review={"decision":"unverified", "reason":"native_head_review_deferred"})
    part = (a.get("part_results") or {}).get("Head")
    if part is not None:
        part.update(anatomical_identity_verified=False, excluded_from_final_grade=True)
    anatomy = a.get("anatomical_verification") or {}
    head = (anatomy.get("parts") or {}).get("Head")
    if head is not None:
        head.update(source="pending_native_review", presence_detail="unverified_head_identity")
    apply_head_integrity(a, a.get("final_grade"), report)
    publish_head_state(a)
    sync_inspection_evidence(a)
    return a


def challenge_head(analysis, report, context, heads, bounds, threshold, *, landmarks=()):
    """Retain raw Model 2 evidence but withdraw a disputed anatomical assignment."""
    anatomy = analysis.get("anatomical_verification") or {}
    head = (anatomy.get("parts") or {}).get("Head") or {}
    if (head.get("source") != "model2" or head.get("state") != "PRESENT"
            or len(heads) != 1 or anatomy.get("automatic_rejection")):
        return
    from src.inference.anatomy_segmenter import review_head
    check = review_head(context, heads[0], report, bounds, threshold, landmarks)
    report["candidate_review"] = check
    if check["decision"] not in {"tail_conflict", "unverified"}:
        return
    view = report["endpoint_review"]
    conflict = check["decision"] == "tail_conflict"
    if conflict:
        view.update(model2_anterior=view.get("anterior"), anterior=check["opposite_axis"],
                    tail_contact=view.get("head_contact"), head_contact=check["opposite_contact"],
                    orientation_source="semantic_tail_conflict", verified_posterior_contact_only=False)
    else:
        view.update(model2_anterior=view.get("anterior"), anterior=None, head_contact=None,
                    tail_contact=None, orientation_source="unverified", verified_posterior_contact_only=False)
    blocked = bool(view.get("head_contact") or view.get("middle_contact") or
                   any(g["reason"] in {"overlapping_fish", "partial_occlusion", "analysis_crop_truncates_silhouette",
                                       "foreign_head_overlap", "anterior_margin_underexposed"}
                       for g in report["failed_rejection_gates"]))
    state = "OCCLUDED_OR_OUT_OF_FRAME" if blocked else "UNCERTAIN"
    reason = ("The proposed Head has Tail appearance at the endpoint." if conflict else
              "Independent appearance and endpoint checks could not verify the proposed Head.")
    reason += (" The opposite endpoint touches the image boundary." if conflict and view["head_contact"]
               else " Visibility is obstructed." if blocked else " Physical absence is unconfirmed.")
    gate = dict(gate="head_candidate_identity", passed=False, reason=check["reason"])
    for key in ("failed_rejection_gates", "rejection_gates"):
        report[key].append(gate)
    report["mathematical_geometry"].update(grading_blockers=report["failed_rejection_gates"], used_for_grading=False)
    report["measurements"]["used_for_grading"] = False
    report["clipping_checks"].update(headless_rejection_approved=False, posterior_contact_only_verified=False,
                                     reason=check["reason"],
                                     head_side_frame_contact=view.get("head_contact"),
                                     polarity_source=view.get("orientation_source", "unverified"))
    report.update(state=state, classification="ungraded_occluded" if blocked else "unverified_head_identity",
                  grade_effect="withhold", used_for_grading=False, decision_reason=check["reason"], summary=reason)
    report["model2_candidate_evidence"] = list(report["evidence"])
    report["evidence"] = [check["reason"]]
    head.update(source="independent_endpoint_review", state=state, confidence=None, reason=reason,
                presence_detail="occluded_or_out_of_frame" if blocked else "unverified_head_identity")
    anatomy.update(activated=True, automatic_rejection=False, uncertainty_causes=[check["reason"]],
                   status="UNCERTAIN", review_reason=reason, reason=reason)
    part = (analysis.get("part_results") or {}).get("Head")
    if part is not None:
        part.update(anatomical_identity_verified=False, excluded_from_final_grade=True)
