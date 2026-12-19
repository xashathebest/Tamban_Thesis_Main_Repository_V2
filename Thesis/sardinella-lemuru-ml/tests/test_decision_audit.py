"""Software regression signals only. No fixture is a human reference."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from src.inference.anatomy_segmenter import _landmark_checks
from src.inference.decision_audit import decision_audit
from src.inference.experimental_support_policy import crack_hypothesis
from src.inference.feature_fusion import integrate_structural_support
from src.inference.grading_policy import FishGradingInput, GRADE_NAMES, GradingPolicy, grade_fish
from src.inference.head_integrity import apply_head_integrity
from src.inference.inspection_evidence import sync_inspection_evidence

POLICY = GradingPolicy(head_weight=.25, tail_weight=.25, grading_mode="tail_optional_v1", final_verdict_threshold=.5)


def observation(votes):
    scores = {name: {label: value} for name, (label, value) in votes.items()}
    decision = grade_fish(FishGradingInput(scores, {k:max(s.values()) for k,s in scores.items()}), POLICY)
    return decision, dict(final_grade=decision.final_grade or "Ungraded", weighted_scores=decision.weighted_scores,
        grading_config=POLICY.to_dict(), reason_codes=list(decision.reason_codes), provisional_score=decision.top_support,
        part_results={k:dict(present=True, original_weight=POLICY.weight(k), effective_weight=decision.effective_weights[k],
            grade_evidence=scores[k], grade=g, presence_confidence=v) for k,(g,v) in votes.items()})


@pytest.mark.parametrize("label", GRADE_NAMES)
@pytest.mark.parametrize("tail", [True,False])
def test_required_only_and_complete_agreement(label,tail):
    d, a = observation({k:(label,.83) for k in (["Head","Body","Tail"] if tail else ["Head","Body"])})
    original = deepcopy(a)
    report = decision_audit(a)
    assert d.final_grade == label and report["required_completeness"] == 1
    assert report["available_region_support"][label] == pytest.approx(.83)
    assert report["raw_region_support"][label] == pytest.approx(.83*(1 if tail else .75))
    assert a == original


def test_normalizing_cannot_invent_missing_anatomy_or_rejection():
    d, a = observation({"Body":("Rejected",.988)})
    sync_inspection_evidence(a)
    report = a["decision_audit"]
    assert d.final_grade is None and report["required_completeness"] == .5
    assert report["regions"]["Head"]["state"] == "undetected"
    assert report["available_region_support"]["Rejected"] == pytest.approx(.988)
    assert report["raw_region_support"]["Rejected"] == pytest.approx(.494)
    assert report["normalized_is_diagnostic"] and a["final_grade"] == "Ungraded"


def test_close_scores_are_not_rounded_up_or_treated_as_probabilities():
    d, a = observation({"Body":("Class A",.9976),"Head":("Class B",.90),"Tail":("Class B",.895)})
    report = decision_audit(a)
    assert d.final_grade is None and report["score_only_hold"]
    assert report["threshold_gap"] == pytest.approx(.0012)
    assert report["recorded_ranking"]["margin"] == pytest.approx(.05005)
    a["part_results"]["Head"]["excluded_from_final_grade"] = True
    updated = decision_audit(a)
    assert updated["eligible_weight"] == .75 and updated["required_completeness"] == .5
    assert updated["regions"]["Head"]["state"] == "identity_uncertain"


@pytest.mark.parametrize("region,owned,expected", [("Body",True,"Rejected"),("Head",True,"Ungraded"),("Body",False,"Ungraded")])
def test_only_authorized_body_rejection_survives_head_dispute(region,owned,expected):
    votes = {k: {"Rejected" if k == region else "Class A": .93} for k in ("Head","Body")}
    d = grade_fish(FishGradingInput(votes,dict.fromkeys(votes,.93)),replace(POLICY,rejected_override_threshold=.90))
    a = dict(final_grade=d.final_grade, override=d.override,part_results={"Body":{"present":True}},
             anatomical_verification={"parts":{"Body":{"state":"PRESENT"}}})
    report = dict(grade_effect="withhold",classification="unverified_head_identity",
                  candidate_review={"decision":"unverified"},summary="disputed",reliable_ownership=owned)
    assert apply_head_integrity(a,d.final_grade,report) == expected


def test_owned_endpoint_axis_contact_and_same_end_conflict():
    head = SimpleNamespace(mask=((1,0),(3,0),(3,2),(1,2)))
    body = SimpleNamespace(region="Body",confidence=.95,mask=((3,0),(15,0),(15,2),(3,2)))
    tail = SimpleNamespace(region="Tail",confidence=.9,bbox=(16,0,20,2))
    def checks():
        return _landmark_checks([body,tail],head,np.array([[10,5],[30,5]]),0,np.array([10,4]),.5)
    assert checks()["body_contact"] and checks()["opposite_tail"]
    tail.bbox = (1,0,3,2)
    assert checks()["opposite_tail"] is False
    tail.confidence = .1
    assert checks()["opposite_tail"] is None


def test_head_review_can_resolve_a_background_tie_only_with_owned_corroboration(monkeypatch):
    from src.inference import anatomy_segmenter as segmenter
    context = SimpleNamespace(candidates={1:{"mask":np.ones((20,100),bool)}})
    head = SimpleNamespace(region="Head",confidence=.85,bbox=(1,2,10,11),mask=((1,2),(10,2),(10,11),(1,11)))
    body = SimpleNamespace(region="Body",confidence=.87,mask=((10,2),(80,2),(80,11),(10,11)))
    tail = SimpleNamespace(region="Tail",confidence=.91,bbox=(80,0,98,15))
    report = dict(orientation_reliable=True,reliable_ownership=True,mask_eligibility={"eligible":True},
        measurements={"head_to_body_size_ratio":.2},endpoint_review={"parent_id":1,"native_mask_matches":True,
            "ends":[dict(xy=[1,6],axis="low",frame_contact=False),dict(xy=[99,6],axis="high",frame_contact=False)]})
    monkeypatch.setattr(segmenter,"shape_vector",lambda contour:[0.])
    monkeypatch.setattr(segmenter,"endpoint_model",lambda:dict(mean=np.zeros(1),scale=np.ones(1),coef=np.ones(1),intercept=-1.))
    monkeypatch.setattr(segmenter,"_labels_at",lambda ctx,y,x:np.arange(len(x))%2)
    def check():
        return segmenter.review_head(context,head,report,[0,0,100,20],.5,(body,tail))
    assert check()["reason"] == "owned_head_contour_and_opposite_tail"
    report["reliable_ownership"] = False
    assert check()["decision"] == "unverified"
    report["reliable_ownership"] = True
    tail.bbox = (1,2,12,12)
    assert check()["decision"] == "unverified"
    tail.bbox = (80,0,98,15)
    monkeypatch.setattr(segmenter,"_labels_at",lambda ctx,y,x:np.full(len(x),3))
    assert check()["decision"] == "unverified"


def test_native_candidates_keep_source_index_and_do_not_double_count_pixels():
    from test_crack_hypothesis import line
    item = line(x=3,y=7,width=31,height=4)
    rows = [dict(item,parent_track_id=9), dict(item,shadow=True),dict(item,ownership_ambiguous=True),
            dict(item,anatomical_boundary=True),item,deepcopy(item)]
    a = {"fish_id":8,"whole_fish_feature_measurements":{"surface_evidence":{"status":"suspected","locations":rows}}}
    record = crack_hypothesis(a,"whole_fish_exclusive_native_mask",10000,(.12,.85),
        size={"measurement_reliable":True,"raw_measurements":{"body_width_p85_px":100}})
    assert record["candidate_count"] == 1 and record["largest_candidate_number"] == 5
    assert record["meets_class_b_size"] and not record["damage_cause_verified"]
    assert record["relative_line_width"] == pytest.approx(80/60/100)


@pytest.mark.parametrize("kind", ["discoloration", "split", "tear", "deformity"])
def test_source_bound_validated_severity_independent_of_missing_head(kind):
    from test_structural_feature_fusion import calibrated, evidence, SOURCE, PROVENANCE
    d, _ = observation({"Body":("Class B",.96)})
    assert d.final_grade is None
    rule = dict(grade="Rejected",validated=True,reference_set_id=PROVENANCE["reference_set_id"],
                validation_reference="test-only",measurement_protocol="synthetic",metric="test_ratio",minimum_ratio=.6)
    cfg = calibrated(defect_rejection_rules={kind:rule})
    context = dict(SOURCE,frame_width_px=150,frame_height_px=80,body_mask_sha256="c"*64)
    rec = evidence(defect_kind=kind,measurement_protocol="synthetic",measurements={"test_ratio":.65},
                   evidence_source="validated_automatic_measurement",body_mask_sha256="c"*64)
    def run(record, config=cfg):
        return integrate_structural_support(d,record,config,POLICY,fish_id=7,frame_id="frame-1",source_context=context)[0]
    assert run(rec).final_grade == "Rejected" and run(rec).final_support is None
    assert run(rec,calibrated()) == d
    for bad in [dict(measurements={"test_ratio":.59}), dict(measurement_protocol="unreviewed"),
                dict(frame_id="another"),dict(body_mask_sha256="d"*64),dict(parent_track_id=8),
                dict(evidence_source="human"),dict(ownership_ambiguous=True),dict(body_mask_validated=False)]:
        assert run({**rec,**bad}) == d


def test_validated_recovery_still_requires_anatomy_and_independent_support():
    from test_fusion_profiles import setup_policy, CHECKPOINT
    from test_supporting_feature_fusion import scene, SOURCE, apply
    observation, damage, metadata = scene(.49)
    observation = replace(observation,quality=None,quality_confidence=None)
    a = observation.analysis
    a.update(final_grade="Ungraded",reason_codes=["UG_LOW_GRADE_SUPPORT"],
             part_results={"Body":{"grade_evidence":{"Class A":.98}},"Head":{"grade_evidence":{"Class B":.9}}})
    cfg = setup_policy(outcomes={"color":"Class A","texture":"Class A"})
    def resolve():
        return apply(observation,damage,metadata,cfg=cfg,source={**SOURCE,"model2_checkpoint_sha256":CHECKPOINT})
    result = resolve()
    assert result.quality == "Class A" and result.analysis["supporting_feature_fusion"]["validated_score_recovery"]
    a["reason_codes"].append("UG_HEAD_IDENTITY_UNCERTAIN")
    assert resolve().quality is None
    a["reason_codes"].pop()
    a["part_results"]["Head"]["grade_evidence"] = {"Rejected":.9}
    assert resolve().quality is None


def test_videos_preserve_one_observation_and_count_stable_regions(monkeypatch):
    from test_video_counting import observation, analyze_sequence
    samples = []
    for i,names in enumerate((["Body"],["Head","Body"])):
        fish = observation("Ungraded",.99-i*.1,"frame-"+str(i),4+i)
        fish["analysis"].update(provisional_grade=("Class A","Class B")[i],provisional_score=.49,
             decision_audit=dict(required_completeness=len(names)/2,regions={n:{"eligible":True} for n in names}))
        samples.append([fish])
    result = analyze_sequence(monkeypatch,samples)
    a = result["fish"][0]["analysis"]
    assert result["quality_counters"]["Ungraded"] == 1
    assert a["provisional_grade"] == "Class B"
    assert a["video_tracking"]["unambiguous_region_observations"] == {"Head":1,"Body":2}


def test_native_dispute_survives_geometry_only_but_allows_fresh_review(monkeypatch):
    from test_video_counting import observation, analyze_sequence
    from src.api.domain import deferred_head_review
    from src.inference.head_state import withhold_deferred_head
    held = observation("Ungraded",.7,"first",4)
    held["analysis"].update(final_grade="Ungraded",provisional_grade="Class B",provisional_score=.63,
        head_integrity={"candidate_review":{"decision":"unverified","owned_pixels":200}})
    weaker = observation("Class A",.9,"second",5)
    weaker["analysis"].update(final_grade="Class A",provisional_grade="Class A",provisional_score=.82,
                               part_results={"Head":{"present":True}})
    reviewed = observation("Class C",.7,"third",6)
    reviewed["analysis"].update(final_grade="Class C",head_integrity={"candidate_review":{"decision":"corroborated"}})
    backends = ["mobilesam_experimental","geometry_only","mobilesam_experimental"]
    result = analyze_sequence(monkeypatch,[[held],[weaker]],backends=backends)
    assert result["fish"][0]["quality"] == "Ungraded"
    assert result["fish"][0]["analysis"]["video_tracking"]["deferred_head_reviews"] == 1
    result = analyze_sequence(monkeypatch,[[held],[weaker],[reviewed]],backends=backends)
    assert result["fish"][0]["quality"] == "Class C"
    a = withhold_deferred_head(weaker["analysis"],held["analysis"])
    assert a["final_grade"] == "Ungraded" and a["provisional_grade"] == "Class A"
    assert a["head_integrity"]["dispute_frame_id"] == "first"
    assert deferred_head_review(a,weaker["analysis"],native_deferred=True)
    assert not deferred_head_review(a,reviewed["analysis"],native_deferred=False)
    assert weaker["analysis"]["final_grade"] == "Class A"


def test_verified_training_identity_and_ai_label_guards():
    from src.evaluation.calibrate_decision_fusion import training_guard,validate_records
    from test_decision_fusion import verified_fixture_records
    records = verified_fixture_records()
    training = deepcopy(records[0])
    with pytest.raises(ValueError,match="Training partition leakage"):
        training_guard(records,[training])
    from src.evaluation.calibrate_decision_fusion import fit_calibration, evaluate_calibration
    from test_decision_fusion import CONFIG
    manifest = [{"specimen_id":"independent-training","image_sha256":"a"*64,"capture_group_id":"other",
                 "duplicate_group_id":"other","source":{"frame_pixels_sha256":"b"*64}}]
    artifact = fit_calibration(records, CONFIG, training=manifest)
    assert artifact["provenance"]["training_audit"]["status"] == "disjoint"
    with pytest.raises(ValueError,match="Training inventory"):
        evaluate_calibration(records,artifact,CONFIG,candidate=True,training=None)
    records[0]["label_source"] = "ai_provisional"
    with pytest.raises(ValueError,match="provisional"):
        validate_records(records)
