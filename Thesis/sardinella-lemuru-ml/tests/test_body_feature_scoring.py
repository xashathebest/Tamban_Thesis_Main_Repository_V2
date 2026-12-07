"""Real point arithmetic and fail-closed experimental scoring controls."""
from copy import deepcopy
from dataclasses import replace
import numpy as np
import pytest

from src.inference.body_feature_scoring import apply_body_features,load_artifact,FAMILY_KEYS,validate_artifact
from src.inference.grading_policy import FishGradingInput,GradingPolicy,GRADE_NAMES,grade_fish


def fixture():
    artifact,_,error=load_artifact();assert error is None
    artifact=deepcopy(artifact)
    artifact["body_feature_weights"]={"size":0.,"color":.3,"texture":0.,"cracks":0.}
    for model in artifact["families"].values():
        model["coefficients"]=np.zeros((4,len(model["keys"]))).tolist()
        model["intercept"]=[-20.,20.,-20.,-20.]
    values={k:float(v) for model in artifact["families"].values() for k,v in zip(model["keys"],model["mean"])}
    values["body_axial_extent_px"]=sum(artifact["texture_native_extent_range"])/2
    measures={"extractor_version":"owned_body_measurements_v2","status":"estimated_measurements",
        "body_pixel_count":1000,"largest_body_component_fraction":1.,"values":values,
        "metadata":{"fish_id":7,"frame_id":"frame","backend":"mobilesam_experimental","parent_isolation_reliable":True}}
    scores={"Body":{"Class A":.9,"Class B":.8},"Head":{"Class A":.3,"Class B":.35},"Tail":{"Class A":.3,"Class B":.35}}
    input=FishGradingInput(part_scores=scores,presence_confidence={"Body":.9,"Head":.35,"Tail":.35})
    policy=GradingPolicy(body_weight=.6,head_weight=.25,tail_weight=.15,grading_mode="tail_optional_v1")
    return artifact,measures,input,policy


def run(artifact,measures,input,policy,**options):
    baseline=grade_fish(input,policy)
    return baseline,apply_body_features(baseline,input,policy,measures,artifact,fish_id=7,frame_id="frame",enabled=True,**options)


def test_feature_points_change_classification_and_sum_to_final_scores():
    artifact,measures,input,policy=fixture();before,(after,report)=run(artifact,measures,input,policy)
    assert before.final_grade=="Class A" and after.final_grade=="Class B"
    assert report["classification_changed"] and report["used_for_grading"]
    assert not report["accuracy_improvement_validated"]
    assert report["effective_whole_fish_weights"]["color"]==pytest.approx(.18)
    assert report["effective_whole_fish_weights"]["model2"]==pytest.approx(.82)
    for grade in GRADE_NAMES:
        total=report["model2_remaining_contributions"][grade]+sum(f["weighted_class_contributions"][grade] for f in report["features"].values())
        assert total==pytest.approx(after.weighted_scores[grade])
        assert after.weighted_scores[grade]-before.weighted_scores[grade]==pytest.approx(sum(f["class_score_change"][grade] for f in report["features"].values()))
    assert after.contributions["Head"]==before.contributions["Head"]


@pytest.mark.parametrize("change",["missing_head","association","rejected","stale","wrong_fish","wrong_frame","fragmented","no_mask","out_of_range","other_scoring"])
def test_invalid_evidence_cannot_change_scores(change):
    artifact,measures,input,policy=fixture();options={}
    if change=="missing_head":input=replace(input,presence_confidence={"Body":.9,"Tail":.35})
    if change=="association":input=replace(input,association_status="ambiguous")
    if change=="rejected":input=replace(input,part_scores={p:{"Rejected":.99} for p in ("Body","Head","Tail")})
    if change=="stale":measures["metadata"]["stale_source_frame"]=True
    if change=="wrong_fish":measures["metadata"]["fish_id"]=9
    if change=="wrong_frame":measures["metadata"]["frame_id"]="other"
    if change=="fragmented":measures["largest_body_component_fraction"]=.5
    if change=="no_mask":measures["metadata"]["parent_isolation_reliable"]=False
    if change=="out_of_range":measures["values"]["color.mean_value"]=999
    if change=="other_scoring":options["prior_scoring_applied"]=True
    before,(after,report)=run(artifact,measures,input,policy,**options)
    assert before==after and not report["used_for_grading"]
    assert report["effective_whole_fish_weights"]["model2"]==1


def test_missing_optional_tail_renormalizes_body_feature_points():
    artifact,measures,input,policy=fixture();input=replace(input,presence_confidence={"Body":.9,"Head":.35})
    _,(after,report)=run(artifact,measures,input,policy)
    assert after.final_grade=="Class B"
    assert report["effective_whole_fish_weights"]["color"]==pytest.approx(.30*.6/.85)


def test_confirmed_missing_anatomy_cannot_be_overridden():
    artifact,measures,input,policy=fixture()
    before,(after,report)=run(artifact,measures,input,policy,anatomy={"automatic_rejection":True,"parts":{"Head":{"state":"MISSING"}}})
    assert after==before and not report["used_for_grading"]


def test_reviewed_grade_restriction_cannot_be_overridden():
    artifact,measures,input,policy=fixture()
    before,(after,report)=run(artifact,measures,input,policy,restricted_grades=["Class B"])
    assert after==before and not report["used_for_grading"]
    assert all(not f["used_for_grading"] for f in report["features"].values())


def test_artifact_rejects_false_validation_and_malformed_weights():
    artifact,*_=fixture();artifact["accuracy_improvement_validated"]=True
    with pytest.raises(ValueError):validate_artifact(artifact)
    artifact["accuracy_improvement_validated"]=False;artifact["body_feature_weights"]["color"]=float('nan')
    with pytest.raises(ValueError):validate_artifact(artifact)


def test_engine_and_frozen_replay_apply_points_once(monkeypatch):
    from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
    from src.inference.part_types import PartDetection
    from src.evaluation.fish_level_validation import EvaluationRules, recompute_final_verdict, FishLevelValidationError
    artifact, measures, input, policy = fixture()
    monkeypatch.setattr("src.inference.grading_engine.measure_associated_body",lambda *args,**kwargs:deepcopy(measures))
    engine=WeightedGradingEngine(GradingConfig(body_weight=.6,head_weight=.25,tail_weight=.15,grading_mode="tail_optional_v1"),
                                body_feature_enabled=True,body_feature_artifact=artifact)
    parts=[PartDetection.from_source_class(i,confidence,(10,10,30,30)) for i,confidence in
           [(0,.9),(3,.8),(1,.3),(4,.35),(2,.3),(5,.35)]]
    verdict=engine.evaluate(7,np.full((40,40,3),120,dtype=np.uint8),parts,stabilize=False,frame_id="frame")
    assert verdict.final_grade=="Class B"
    record={"track_id":7,"analysis":verdict.to_dict()}
    immutable=deepcopy(record)
    snapshot=engine.configuration_snapshot()
    replay=recompute_final_verdict(record,EvaluationRules.from_mapping(snapshot))
    assert replay["experimental_body_features"]["used_for_grading"]
    assert replay["weighted_scores"]==pytest.approx(verdict.weighted_scores)
    assert record==immutable
    assert recompute_final_verdict(record,EvaluationRules.from_mapping(snapshot))["weighted_scores"]==replay["weighted_scores"]
    snapshot["experimental_body_features"]["enabled"]=False
    assert recompute_final_verdict(record,EvaluationRules.from_mapping(snapshot))["final_grade"]=="Class A"
    snapshot["experimental_body_features"]["enabled"]=True
    snapshot["experimental_body_features"]["artifact"]["families"]["color"]["intercept"][0]+=1
    with pytest.raises(FishLevelValidationError,match="fingerprint"):
        EvaluationRules.from_mapping(snapshot)
    measures["metadata"]["fish_id"]=8
    excluded=engine.evaluate(7,np.full((40,40,3),120,dtype=np.uint8),parts,stabilize=False,frame_id="frame").to_dict()
    details=excluded["feature_fusion"]["decision_fusion"]
    assert excluded["final_grade"]=="Class A"
    assert details["configured_weights"]["model2"]==pytest.approx(.82)
    assert details["effective_weights"]["model2"]==1.
    assert details["features"]["color"]["extracted"]
    assert not details["features"]["color"]["used_for_grading"]
    assert "body_measurement_identity_mismatch" in details["features"]["color"]["reasons"]


def test_overlapping_or_excluded_pixels_never_share_points():
    for key in ("shared_pixels_excluded","neighbor_box_pixels_excluded","ownership_ambiguous"):
        artifact,measures,input,policy=fixture();measures["metadata"][key]=1
        before,(after,report)=run(artifact,measures,input,policy)
        assert before==after and not report["used_for_grading"]


def test_feature_points_can_resolve_score_margin_hold_with_anatomy_present():
    artifact,measures,input,policy=fixture();policy=replace(policy,minimum_grade_margin=.05)
    before,(after,report)=run(artifact,measures,input,policy)
    assert before.final_grade is None and "UG_LOW_MARGIN" in before.reason_codes
    assert after.final_grade=="Class B" and report["classification_changed"]
