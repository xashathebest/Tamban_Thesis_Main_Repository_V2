"""Geometry, ownership, opening semantics and owner-approved operating policy."""
from dataclasses import replace
import json

import cv2
import numpy as np
import pytest

from src.features.body_evidence import body_profile, measure_body_evidence, measure_associated_body, opening_candidates
from src.inference.grading_engine import WeightedGradingEngine, load_grading_config
from src.inference.part_types import PartDetection


def sample():
    mask = np.zeros((100, 200), np.uint8)
    cv2.ellipse(mask, (100, 50), (75, 25), 0, 0, 360, 1, -1)
    image = np.full((100, 200, 3), (150, 140, 120), np.uint8)
    return image, mask.astype(bool)


def part(region, grade, confidence=.9):
    ids = {("Body", "Class C"):6, ("Body", "Class A"):0,
           ("Head", "Class A"):1, ("Tail", "Class A"):2}
    return PartDetection.from_source_class(ids[(region,grade)], confidence, (20, 20, 180, 80))


def test_body_ratio_is_rotation_and_scale_stable_and_uses_mask():
    _, mask = sample()
    original = body_profile(mask)["values"]
    rotated = body_profile(np.rot90(mask))["values"]
    enlarged = body_profile(np.repeat(np.repeat(mask, 2, axis=0), 2, axis=1))["values"]
    for key in ("body_max_width_to_extent", "body_median_width_to_extent", "body_p90_width_to_extent"):
        assert rotated[key] == pytest.approx(original[key], abs=.01)
        assert enlarged[key] == pytest.approx(original[key], abs=.01)
    # Enlarging the canvas/bounding box must not change a mask measurement.
    assert body_profile(np.pad(mask, 70))["values"] == pytest.approx(original)


def test_belly_opening_is_unconfirmed_and_requires_location():
    _,mask=sample();mask[43:53,90:100]=False
    result=opening_candidates(mask)
    assert result["candidate_count"]==1
    assert result["candidate_area_px"]==100
    assert result["confirmed_defect_count"] is None
    assert result["candidates"][0]["belly_localization"]=="unverified"
    belly=np.zeros_like(mask);belly[40:60,80:120]=True
    assert opening_candidates(mask,belly_region=belly)["candidates"][0]["belly_localization"]=="inside_supplied_belly_region"
    assert result["used_for_grading"] is False


def test_neighbor_exclusion_cannot_create_belly_hole():
    image,mask=sample();neighbor=np.zeros_like(mask);neighbor[43:53,90:100]=True
    result=measure_body_evidence(image,mask,np.ones_like(mask),excluded_mask=neighbor)
    assert result["belly_openings"]["candidate_count"]==0
    assert result["belly_openings"]["ownership_voids_withheld"]==1
    assert result["body_pixel_count"]==int((mask & ~neighbor).sum())


def test_missing_exclusion_map_withholds_opening_interpretation():
    image,mask=sample();mask[43:53,90:100]=False
    result=measure_body_evidence(image,mask,np.ones_like(mask),metadata={"shared_pixels_excluded":100})
    assert result["belly_openings"]["candidate_count"] is None
    assert result["belly_openings"]["status"]=="unavailable"


def test_dark_lines_shine_and_texture_do_not_confirm_damage_or_grade():
    image,mask=sample();image[45:49,40:160]=0;image[53:56,40:160]=255
    result=measure_body_evidence(image,mask,np.ones_like(mask))
    assert result["belly_openings"]["candidate_count"]==0
    assert result["belly_openings"]["absence_of_defect_established"] is False
    assert result["values"]["color.specular_ratio_proxy"]>0
    assert result["values"]["texture.glcm_contrast"]>0
    assert result["used_for_grading"] is False
    assert result["calibration_validated"] is False
    json.dumps(result,allow_nan=False)


def test_open_boundary_is_not_enclosed_hole_or_proof_of_intact_belly():
    _,mask=sample();mask[48:53,0:110]=False
    result=opening_candidates(mask)
    assert result["candidate_count"]==0
    assert result["absence_of_defect_established"] is False


def test_body_values_do_not_change_with_background_or_neighbor_pixels():
    image,mask=sample();region=np.ones_like(mask)
    before=measure_body_evidence(image,mask,region)
    image[~mask]=255
    after=measure_body_evidence(image,mask,region)
    assert before["values"]==after["values"]
    assert before["color_masks"]==after["color_masks"]


def test_missing_body_mask_is_unavailable_not_zero_defects():
    image,mask=sample()
    for owned,body in ((None,mask),(mask,None),(np.zeros_like(mask),mask)):
        result=measure_body_evidence(image,owned,body)
        assert result["status"]=="unavailable"
        assert result["values"]=={}
        assert "belly_openings" not in result


def test_outside_body_box_cannot_wrap_negative_indices():
    image,mask=sample()
    detection=replace(part("Body","Class A"),bbox=(-100,-100,-10,-10))
    assert measure_associated_body(image,mask,detection)["status"]=="unavailable"


def test_active_policy_body50_head25_tail25_withholds_conflicting_vote():
    config=load_grading_config()
    assert (config.body_weight,config.head_weight,config.tail_weight)==(.50,.25,.25)
    assert config.config_version=="4.3"
    image,mask=sample()
    evidence=[part("Body","Class C"),part("Head","Class A"),part("Tail","Class A")]
    result=WeightedGradingEngine(config).evaluate(1,image,evidence,stabilize=False,frame_id=1,fish_mask=mask)
    assert result.final_grade is None
    assert result.weighted_scores["Class C"]==pytest.approx(.45)
    assert result.weighted_scores["Class A"]==pytest.approx(.45)
    old=replace(config,config_version="4.2",body_weight=.60,head_weight=.25,tail_weight=.15)
    assert WeightedGradingEngine(old).evaluate(1,image,evidence,stabilize=False,frame_id=1).final_grade == "Class C"
    body=result.to_dict()["frame_quality"]["latest"]["body_feature_evidence"]
    assert body["status"]=="estimated_measurements"
    assert body["used_for_grading"] is False


def test_active_policy_optional_tail_and_required_head():
    config=load_grading_config();image,_=sample()
    engine=WeightedGradingEngine(config)
    verdict=engine.evaluate(1,image,[part("Body","Class A"),part("Head","Class A")],stabilize=False)
    assert verdict.final_grade=="Class A"
    assert verdict.effective_weights["Body"]==pytest.approx(2/3)
    assert verdict.effective_weights["Head"]==pytest.approx(1/3)
    missing=engine.evaluate(2,image,[part("Body","Class A")],stabilize=False)
    assert missing.final_grade is None


def test_ambiguous_body_association_withholds_diagnostics():
    image,mask=sample();engine=WeightedGradingEngine(load_grading_config())
    result=engine.evaluate(1,image,[part("Body","Class A"),part("Head","Class A")],stabilize=False,
                           association_status="ambiguous",fish_mask=mask)
    assert result.to_dict()["frame_quality"]["latest"]["body_feature_evidence"]["status"]=="unavailable"
    assert result.final_grade is None


def test_study_uses_independent_body_label_and_never_opens_test_sources(tmp_path):
    from src.evaluation.body_feature_study import load_body_records
    from types import SimpleNamespace
    folder=tmp_path/"Dried Fish Quality Grading.v7i.coco-segmentation"/"train"
    folder.mkdir(parents=True)
    data={"images":[{"id":1,"file_name":"example.jpg"}],
          "annotations":[{"id":1,"image_id":1,"category_id":1},{"id":2,"image_id":1,"category_id":2}],
          "categories":[{"id":1,"name":"Grade_C_Body"},{"id":2,"name":"Grade_A_Head"}]}
    (folder/"_annotations.coco.json").write_text(json.dumps(data))
    reference={"annotation_reference":"/train/_annotations.coco.json#annotations=1,2","grade":"Class A",
               "capture_group":"capture1","image_sha256":"same-image","pixel_sha256":"same-pixels"}
    test_reference={**reference,"annotation_reference":"/test/_annotations.coco.json#annotations=1,2"}
    archive=SimpleNamespace(records=lambda role:([reference,test_reference] if role=="calibration_reference" else [],[]))
    records,skipped=load_body_records(archive,tmp_path)
    assert len(records)==1 and records[0]["grade"]=="Class C"
    assert skipped["test_source_not_opened"]==1
    # A linked capture crossing roles removes both sides, not just one row.
    conflict=SimpleNamespace(records=lambda role:([reference],[]))
    records,skipped=load_body_records(conflict,tmp_path)
    assert records==[] and skipped["cross_role_source_identity"]==2
