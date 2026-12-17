"""Behavioral pixel, scope, evidence, preview and live regression tests."""
from copy import deepcopy
from dataclasses import asdict
import json

import cv2
import numpy as np
import pytest

from src.features.masked_damage import DamageSettings, analyze_masked_damage
from src.features.scoped_geometry import measure_visible_geometry, VERSION
from src.inference.inspection_runtime import measure_inspection, preview_inspection, TrackMeasurements, InspectionPreviewCache, decode_runs
from src.inference.inspection_policy import apply_inspection_policy
from src.inference.inspection_evidence import sync_inspection_evidence, utilization_totals


def fixture(angle=0):
    mask=np.zeros((240,420),np.uint8)
    cv2.ellipse(mask,(210,120),(180,48),angle,0,360,1,-1)
    image=np.full((*mask.shape,3),180,np.uint8)
    return image,mask.astype(bool)


@pytest.mark.parametrize("clipped",["head","tail","both","ownership_cut"])
def test_partial_visible_measurements_survive_incomplete_anatomy(clipped):
    _,mask=fixture()
    if clipped in {"head","both"}:mask[:,:100]=False
    if clipped in {"tail","both"}:mask[:,320:]=False
    if clipped=="ownership_cut":mask[100:110,120:170]=False
    g=measure_visible_geometry(mask,body_mask=mask,metadata={"clipped":True})
    assert g["calculated"] and g["partial"]
    assert g["values"]["visible_body_length_px"]>0
    assert g["values"]["complete_fish_length_px"] is None
    assert g["label"]=="Partial body measurements available"
    assert g["values"]["anatomical_body_area_px"]==int(mask.sum())


def test_complete_whole_and_complete_body_are_distinct_protocols():
    _,mask=fixture()
    complete=measure_visible_geometry(mask,body_mask=mask,metadata={"whole_fish_complete":True,"body_complete":True})
    body=measure_visible_geometry(mask,body_mask=mask,metadata={"clipped":True,"body_complete":True})
    assert complete["measurement_scope"]=="complete_whole_fish"
    assert body["measurement_scope"]=="complete_anatomical_body"
    assert body["values"]["complete_fish_length_px"] is None


@pytest.mark.parametrize("angle",[0,25,55,90,135])
def test_rotated_geometry_is_anatomical_not_bounding_box(angle):
    mask=np.zeros((440,440),np.uint8)
    cv2.ellipse(mask,(220,220),(180,48),angle,0,360,1,-1)
    g=measure_visible_geometry(mask,body_mask=mask,metadata={"body_complete":True})
    assert g["values"]["length_px"]==pytest.approx(361,rel=.025)
    assert g["values"]["max_width_px"]==pytest.approx(97,rel=.06)
    assert g["values"]["height_to_width_ratio"]*g["values"]["width_to_height_ratio"]==pytest.approx(1)


def test_curved_centerline_has_longer_arc_and_native_width_lines():
    mask=np.zeros((220,400),np.uint8)
    points=np.array([[x,70+int(.0025*(x-190)**2)] for x in range(40,350)],np.int32)
    cv2.polylines(mask,[points],False,1,35)
    g=measure_visible_geometry(mask,body_mask=mask)
    assert g["calculated"]
    assert g["values"]["centerline_arc_to_chord_ratio"]>1.02
    for ends in g["visualization"]["transects"]:
        for x,y in ends:
            assert mask[round(y),round(x)]


def test_unresolved_ownership_does_not_assign_measurements():
    _,mask=fixture()
    assert not measure_visible_geometry(mask,metadata={"ownership_ambiguous":True})["calculated"]


def test_dark_background_and_neighbor_pixels_do_not_change_candidates():
    image,mask=fixture()
    cv2.line(image,(130,100),(270,110),(35,35,35),3)
    first=analyze_masked_damage(image,mask)
    changed=image.copy();changed[~mask]=0
    second=analyze_masked_damage(changed,mask)
    assert np.array_equal(first["overlay_mask"],second["overlay_mask"])
    assert first["accepted_crack_candidate_count"]>=1
    assert not np.any(first["overlay_mask"][~mask])
    assert first["crack_coverage_percent"]==pytest.approx(100*first["total_crack_pixel_area"]/int(mask.sum()))


def test_irregular_body_and_edge_damage_are_retained():
    image,mask=fixture()
    patch=np.array([[170,120],[190,118],[184,132],[205,136],[185,145],[170,139],[164,127]],np.int32)
    cv2.fillPoly(image,[patch],(35,35,35))
    result=analyze_masked_damage(image,mask,body_mask=mask)
    assert any(c["accepted"] and c["candidate_type"] in {"suspected_dark_structural_damage","suspected_linear_crack"} for c in result["candidates"])
    image[150:169,180:210]=30
    edge=analyze_masked_damage(image,mask,body_mask=mask)
    assert any(c["accepted"] and c["boundary_fraction"]>0 for c in edge["candidates"])
    assert edge["confirmed_count"]==0


def test_eye_gill_context_and_repeated_scales_are_uncertain():
    image,mask=fixture();head=np.zeros_like(mask);head[:,:120]=mask[:,:120]
    cv2.circle(image,(85,120),8,(20,20,20),-1)
    for y in (95,115,135):cv2.line(image,(155,y),(230,y),(50,50,50),2)
    result=analyze_masked_damage(image,mask,head_mask=head)
    assert all(not c["accepted"] for c in result["candidates"] if c["head_fraction"]>.5)
    assert any(c["candidate_type"]=="natural_dark_anatomical_region" for c in result["candidates"])


def test_gradual_shadow_is_not_confirmed_or_forced_to_be_a_crack():
    image,mask=fixture()
    image[:]=np.linspace(60,180,image.shape[1])[None,:,None].astype(np.uint8)
    result=analyze_masked_damage(image,mask)
    assert result["confirmed_count"]==0
    assert result["accepted_crack_candidate_count"]==0


def test_sensitivity_changes_actual_pixels_without_inference():
    image,mask=fixture();cv2.line(image,(130,100),(270,110),(155,155,155),3)
    low=analyze_masked_damage(image,mask,settings=DamageSettings(sensitivity=.25))
    high=analyze_masked_damage(image,mask,settings=DamageSettings(sensitivity=2.))
    assert np.count_nonzero(high["overlay_mask"])>np.count_nonzero(low["overlay_mask"])
    assert high["settings_validated"] is False


@pytest.mark.parametrize("settings",[{"sensitivity":float("nan")},{"window_size":12},{"minimum_area":0},{"morphology":10}])
def test_invalid_preview_settings_rejected(settings):
    with pytest.raises(ValueError):DamageSettings(**settings)


def test_cached_preview_contours_and_red_mask_share_candidate_pixels():
    image,mask=fixture();cv2.line(image,(130,100),(270,110),(35,35,35),3)
    record=measure_inspection(image,mask,body=mask,metadata={"clipped":True})
    preview=preview_inspection(record["preview_token"])
    pixels=decode_runs(preview["damage"]["binary_mask"])
    assert preview["models_rerun"] is False and preview["grade_modified"] is False
    assert preview["grayscale_image"].startswith("data:image/png;base64,")
    for c in preview["damage"]["candidates"]:
        if c["accepted"]:
            for contour in c["contours"]:
                assert all(pixels[y,x] for x,y in contour)


def test_cache_is_bounded_and_expired_token_cannot_reuse_another_fish():
    image,mask=fixture();cache=InspectionPreviewCache(maximum_bytes=image.nbytes+mask.nbytes)
    first=cache.put(image,mask,None,None,{"parent_track_id":1})
    second=cache.put(image,mask,None,None,{"parent_track_id":2})
    with pytest.raises(KeyError):cache.get(first)
    assert cache.get(second)[1]["parent_track_id"]==2
    assert cache.bytes<=cache.maximum_bytes


def analysis_fixture(grade="Class A"):
    scores={g:0. for g in ("Class A","Class B","Class C","Rejected")};scores[grade]=.9
    return {"final_grade":grade,"weighted_scores":scores,"reason_codes":[],
        "grading_config":{"final_verdict_threshold":.5},
        "part_results":{r:{"present":True,"grade_evidence":dict(scores)} for r in ("Head","Body")},
        "inspection_evidence":{"schema_version":"inspection_evidence_v1",
            "geometry":{"calculated":True,"partial":True,"measurement_protocol":VERSION+":partial_visible_body","values":{"length_px":100,"robust_width_to_length_ratio":.3}},
            "crack":{"calculated":True,"assessment_reliable":True,"accepted_candidate_count":1,"measurement_reliability":.8,"dark_damage_coverage_percent":2},
            "color":{"calculated":True,"measurement_reliability":.8,"values":{"yellow_coverage_percent":0}},
            "texture":{"calculated":True,"values":{"glcm_contrast":3}}}}


def test_suspected_damage_prompts_review_without_vetoing_supported_class_a():
    a=analysis_fixture();result=apply_inspection_policy(a)
    assert result["final_grade"]=="Class A"
    assert "UG_CLASS_A_CONFLICTING_DEFECT_EVIDENCE" in result["supporting_feature_fusion"]["experimental_review_reasons"]
    usage=result["inspection_evidence"]["utilization"]
    assert usage["crack"]["calculated"] and not usage["crack"]["applied"] and usage["crack"]["effective_weight"] == 0
    assert usage["size"]["calculated"] and usage["size"]["partial"] and not usage["size"]["applied"]
    assert result["supporting_feature_fusion"]["final_grade"]==result["final_grade"]


def test_experimental_class_c_checks_cannot_veto_existing_model_supported_class_c():
    a=analysis_fixture("Class C")
    assert apply_inspection_policy(a)["final_grade"]=="Class C"
    g=a["inspection_evidence"]["geometry"]
    g.update(partial=False,measurement_protocol=VERSION+":complete_anatomical_body",measurement_reliability=.9)
    a["inspection_evidence"]["color"]["values"]["yellow_coverage_percent"]=20
    refs={g["measurement_protocol"]:{"fit_role":"calibration_reference","independent_groups":8,"q25":.1,"q75":.2,"approved_class_c_width_criterion":True}}
    assert apply_inspection_policy(a,size_references=refs)["final_grade"]=="Class C"
    g["partial"]=True
    result = apply_inspection_policy(a,size_references=refs)
    assert result["final_grade"]=="Class C"
    assert not result["inspection_evidence"]["utilization"]["size"]["applied"]


def test_existing_rejection_and_unresolved_ownership_survive_fusion():
    a=analysis_fixture("Rejected")
    assert apply_inspection_policy(a)["final_grade"]=="Rejected"
    a=analysis_fixture("Class B");a["reason_codes"]=["UG_ASSOCIATION_AMBIGUOUS"]
    result=apply_inspection_policy(a)
    assert result["final_grade"]=="Ungraded"
    assert not result["inspection_evidence"]["utilization"]["crack"]["applied"]


def test_clean_body_does_not_cancel_head_defect():
    a=analysis_fixture();a["inspection_evidence"]["crack"]["accepted_candidate_count"]=0
    a["part_results"]["Head"]["grade_evidence"]={"Class A":0,"Class B":.9}
    assert apply_inspection_policy(a)["final_grade"]=="Ungraded"


def test_telemetry_and_export_have_same_scoped_values():
    from src.api.export import inspection_row
    a=apply_inspection_policy(analysis_fixture())
    event={"id":1,"analysis":a,"quality":a["final_grade"]}
    row=inspection_row(event,_normalized=True)
    assert json.loads(row["feature_utilization"])==a["inspection_evidence"]["utilization"]
    totals=utilization_totals([event])
    assert totals["size"]["partial"]==1 and totals["size"]["unavailable"]==0
    assert totals["crack"]["calculated"]==1 and totals["crack"]["applied"]==0


def test_historical_scoped_body_wins_over_legacy_unavailable_without_regrading():
    a={"final_grade":"Class B","fish_geometry":{"status":"unavailable"},"scoped_body_geometry":{
        "measurement_scope":"exclusive_visible_torso","measurement_method":"torso_v1", "complete_anatomical_extent":False,
        "raw_measurements":{"visible_torso_length_px":120,"visible_torso_width_p85_px":40}}}
    sync_inspection_evidence(a)
    assert a["inspection_evidence"]["geometry"]["calculated"]
    assert a["inspection_evidence"]["geometry"]["values"]["height_to_width_ratio"]==3
    assert a["final_grade"]=="Class B"


def test_live_first_clipped_observation_recovers_and_finalized_measurements_lock():
    cache=TrackMeasurements();a={"source":{"frame_id":1},"geometry":{"measurement_scope":"partial_visible_body","measurement_reliability":.7}}
    b={"source":{"frame_id":2},"geometry":{"measurement_scope":"complete_whole_fish","measurement_reliability":.9}}
    assert cache.observe(7,a)["source"]["frame_id"]==1
    assert cache.observe(7,b)["source"]["frame_id"]==2
    cache.finalize(7)
    b["source"]["frame_id"]=3
    # Callers retain immutable serialized snapshots; a new observation cannot replace a lock.
    assert cache.observe(7,a)["track_measurements"]["finalized"]
    assert cache.observe(7,a)["source"]["frame_id"]==2


def test_cpu_and_cuda_masks_produce_identical_pixel_results():
    torch=pytest.importorskip("torch")
    _,mask=fixture();cpu=measure_visible_geometry(mask)
    if not torch.cuda.is_available():pytest.skip("CUDA unavailable; CPU result verified")
    transferred=torch.from_numpy(mask).to("cuda").to("cpu").numpy()
    gpu=measure_visible_geometry(transferred)
    assert cpu==gpu


def test_budgeted_positive_assessment_does_not_claim_complete_negative():
    image,mask=fixture()
    cv2.line(image,(130,100),(280,110),(15,15,15),4)
    cv2.circle(image,(170,145),3,(20,20,20),-1)
    result=analyze_masked_damage(image,mask,body_mask=mask,settings=DamageSettings(max_candidates=1))
    assert result["assessment_reliable"] and result["positive_evidence_reliable"]
    assert not result["assessment_complete"] and result["coverage_is_lower_bound"]
    assert result["candidates_omitted"]>0 and not result["absence_of_damage_established"]


def test_unapproved_size_quantiles_cannot_authorize_class_c():
    a=analysis_fixture("Class C");g=a["inspection_evidence"]["geometry"]
    g.update(partial=False,measurement_reliability=.9)
    a["inspection_evidence"]["color"]["values"]["yellow_coverage_percent"]=30
    refs={g["measurement_protocol"]:{"fit_role":"calibration_reference","independent_groups":100,"q25":.1,"q75":.2}}
    result = apply_inspection_policy(a,size_references=refs)
    assert result["final_grade"]=="Class C"
    assert not result["inspection_evidence"]["utilization"]["size"]["applied"]


def test_whole_fish_protocol_uses_whole_length_and_anatomical_width():
    _,mask=fixture();body=mask.copy();body[:,:100]=False;body[:,300:]=False
    g=measure_visible_geometry(mask,body_mask=body,metadata={"whole_fish_complete":True,"body_complete":True})
    assert g["measurement_scope"]=="complete_whole_fish"
    assert g["values"]["length_px"]==g["values"]["complete_fish_length_px"]
    assert g["values"]["length_px"]>g["values"]["visible_body_length_px"]


def test_later_damage_survives_selection_of_earlier_complete_geometry():
    cache=TrackMeasurements()
    first={"source":{"frame_id":1},"geometry":{"measurement_scope":"complete_whole_fish"},"crack":{"accepted_candidate_count":0}}
    second={"source":{"frame_id":2},"geometry":{"measurement_scope":"partial_visible_body"},
            "crack":{"frame_id":2,"accepted_candidate_count":1,"assessment_reliable":True,"measurement_reliability":.8}}
    cache.observe(1,first);selected=cache.observe(1,second)
    assert selected["source"]["frame_id"]==1
    assert selected["positive_damage_observation"]["source"]["frame_id"]==2
    a=analysis_fixture();a["inspection_evidence"].update(selected)
    result=apply_inspection_policy(a)
    assert result["final_grade"]=="Class A"
    assert not result["inspection_evidence"]["utilization"]["crack"]["applied"]
    assert result["inspection_evidence"]["utilization"]["crack"]["evidence_frame_id"]==2


def test_independent_model1_rejection_propagates_without_fake_feature_use():
    from types import SimpleNamespace
    from src.inference.yolo_fish_detector import YoloFishDetector,validate_yolo_fish_detector_class_mapping
    from src.inference.inspection_policy import apply_model1_rejection
    names=validate_yolo_fish_detector_class_mapping({0:"Fish",1:"Rejected"})
    box=SimpleNamespace(cls=np.float32(1),conf=np.float32(.9),xyxy=[np.asarray([3,4,30,40])])
    detections=YoloFishDetector._raw_detections(SimpleNamespace(boxes=[box]),100,100,.5,names)
    assert detections[0].rejected_evidence
    result=apply_model1_rejection(apply_inspection_policy(analysis_fixture()),confidence=.9)
    assert result["final_grade"]==result["feature_fusion"]["final_grade"]=="Rejected"
    assert result["final_support"] is None
    assert not any(u["applied"] for u in result["inspection_evidence"]["utilization"].values())


def test_reviewed_head_presence_does_not_require_head_quality():
    a=analysis_fixture("Class B")
    a["part_results"]["Head"]={"present":False}
    a["reason_codes"]=["UG_MISSING_PART_EVIDENCE","UG_INSUFFICIENT_REGIONS"]
    a["feature_fusion"]={"anatomical_verification":{"parts":{"Head":{"state":"PRESENT","source":"reviewed_anatomy"}}}}
    result=apply_inspection_policy(a)
    assert result["final_grade"]=="Class B"
    assert result["supporting_feature_fusion"]["anatomical_presence"]["Head"]["state"]=="visible_unclassified"


def test_conflicting_ownership_withholds_all_supporting_features():
    image,mask=fixture();result=measure_inspection(image,mask,metadata={"ownership_ambiguous":True})
    assert not any(result[k]["calculated"] for k in ("geometry","crack","color","texture"))
    assert result["crack"]["valid_fish_pixel_count"]==0


def test_immutable_pixel_coordinates_survive_cache_without_deep_copy():
    from src.features.pixel_records import FrozenSequence
    from src.inference.preprocessing import RuntimeMaskContext
    runs=FrozenSequence([[1,2,3]])
    assert deepcopy(runs) is runs
    assert RuntimeMaskContext._read(RuntimeMaskContext._freeze(runs)) is runs
    assert json.loads(json.dumps(runs))==[[1,2,3]]
    with pytest.raises(TypeError):runs[0][0]=9


def test_preview_api_exports_native_candidate_pixels_and_rejects_bad_settings():
    import io,zipfile
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.inspection_preview import router
    image,mask=fixture();cv2.line(image,(130,100),(270,110),(35,35,35),3)
    record=measure_inspection(image,mask,body=mask)
    app=FastAPI();app.include_router(router);client=TestClient(app)
    request={"token":record["preview_token"],"include_images":False}
    preview=client.post("/api/inspection/preview",json=request)
    assert preview.status_code==200
    assert "grayscale_image" not in preview.json()
    assert client.post("/api/inspection/preview",json={**request,"settings":{"window_size":10}}).status_code==422
    exported=client.post("/api/inspection/export",json=request)
    assert exported.status_code==200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        data=json.loads(archive.read("pixel_inspection.json"))
        candidate=cv2.imdecode(np.frombuffer(archive.read("accepted_damage_mask.png"),np.uint8),0)>0
        assert np.array_equal(candidate,decode_runs(data["damage"]["binary_mask"]))
        assert not candidate[~mask].any()
        assert data["grade_modified"] is False


def test_research_ablation_excludes_quarantine_calibration_and_manual_decisions():
    from src.evaluation.visible_inspection_ablation import evaluate
    row={"role":"independent_test","specimen_id":"test-1","verified_ground_truth":{"grade":"Class B","reviewer":"review-1"},
         "automatic_model2_only_grade":"Class B","analysis":analysis_fixture("Class B")}
    report=evaluate([row,{**row,"specimen_id":"train-1"},{**row,"specimen_id":"quarantine","quarantined":True},
                     {**row,"specimen_id":"manual","manual_correction":True}],calibration_specimens={"train-1"})
    assert report["results"]["all"]["count"]==1
    assert report["excluded"]=={"calibration_overlap":1,"quarantined_or_conflicting_split":1,"original_automatic_snapshot_missing":1}
    assert evaluate([{"analysis":analysis_fixture()}])["results"]["all"]["accuracy"] is None


def test_existing_texture_reference_support_is_bounded_and_not_double_counted():
    a=analysis_fixture("Class B")
    a["inspection_evidence"]["crack"]["accepted_candidate_count"]=0
    a["feature_fusion"]={"experimental_body_features":{"features":{"texture":{"used_for_grading":True,
        "class_support":{"Class A":.1,"Class B":.8,"Class C":.05,"Rejected":.05}}}}}
    result=apply_inspection_policy(a)
    use=result["inspection_evidence"]["utilization"]["texture"]
    assert use["applied"] and 0<use["effective_weight"]<=.05
    a["inspection_evidence"]["crack"]["accepted_candidate_count"]=1
    assert not apply_inspection_policy(a)["inspection_evidence"]["utilization"]["texture"]["applied"]


def test_retained_calibrated_policy_reports_actual_model2_contribution():
    from src.inference.inspection_policy import retain_recorded_policy
    a=analysis_fixture("Class B")
    contribution={"Class A":.1,"Class B":.5,"Class C":.05,"Rejected":.05}
    a["feature_fusion"]={"decision_fusion":{"effective_weights":{"model2":.7},
        "per_source_class_contributions":{"model2":contribution}}}
    result=retain_recorded_policy(a,a["inspection_evidence"],"calibrated_fusion")
    assert result["inspection_evidence"]["utilization"]["model2"]["actual_weighted_contribution"]==contribution


def test_chunked_native_sharpness_preserves_values_without_float_bgr_copy():
    from src.inference.frame_quality import _gray_for_sharpness
    rng=np.random.default_rng(7)
    crop=rng.integers(0,256,(517,319,4),dtype=np.uint8)
    original=crop.copy()
    bgr=crop[...,:3].astype(np.float64)
    expected=.114*bgr[...,0]+.587*bgr[...,1]+.299*bgr[...,2]
    np.testing.assert_array_equal(_gray_for_sharpness(crop),expected)
    np.testing.assert_array_equal(crop,original)


def test_explicit_comparison_policy_attributes_its_own_measurement_protocol():
    a=analysis_fixture("Class B")
    a["supporting_feature_fusion"]={"schema_version":"supporting_feature_fusion_v1","feature_observation_frame_id":12,
        "components":{"size":{"eligible":True,"used_in_final_decision":True,"calculation_status":"measured",
        "applied_weight":.15,"raw_measurements":{"legacy_body_ratio":.4},"actual_weighted_contribution":{"Class B":.1}}}}
    result=sync_inspection_evidence(a)["inspection_evidence"]
    assert result["utilization"]["size"]["applied"]
    assert result["utilization"]["size"]["measurements"]=={"legacy_body_ratio":.4}
    assert result["utilization"]["size"]["evidence_frame_id"]==12
    assert result["geometry"]["applied"] is False
