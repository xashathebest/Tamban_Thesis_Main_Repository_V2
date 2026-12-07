"""Shape hypotheses, dark pixel semantics, and conservative capture grouping."""
import hashlib

import cv2
import numpy as np
import pytest

from src.features.body_evidence import body_profile, measure_body_evidence
from src.features.body_shape_dark import dark_region_candidates, profile_shape_descriptors


def shape(bulge=False):
    mask=np.zeros((160,240),bool)
    for x in range(20,220):
        t=(x-20)/199
        half=15+round(20*np.exp(-((t-.5)/.18)**2)) if bulge else 15
        mask[80-half:81+half,x]=True
    return mask


def test_middle_to_shoulders_distinguishes_bulge_from_large_straight_body():
    straight=body_profile(shape())["values"]
    bulged=body_profile(shape(True))["values"]
    enlarged=body_profile(np.repeat(np.repeat(shape(),2,axis=0),2,axis=1))["values"]
    assert straight["body_central_to_shoulders_ratio"]==pytest.approx(1)
    assert bulged["body_central_to_shoulders_ratio"]>1.8
    assert bulged["body_positive_bulge_area_fraction"]>.2
    assert straight["body_positive_bulge_area_fraction"]==pytest.approx(0)
    assert enlarged["body_central_to_shoulders_ratio"]==pytest.approx(1)


def test_profile_is_orientation_independent_without_guessing_belly_side():
    mask=shape(True);profile=body_profile(mask)
    for changed in (np.rot90(mask),np.fliplr(mask),np.flipud(mask)):
        current=body_profile(changed)
        for key in ("body_central_to_shoulders_ratio","body_positive_bulge_area_fraction",
                    "body_max_side_bulge_to_shoulder_width","body_side_straightness_residual"):
            assert current["values"][key]==pytest.approx(profile["values"][key],abs=.015)
        assert current["shape_profile"]["anatomical_belly_side"]=="unknown"


def test_shoulder_and_middle_lines_expose_observed_measurements():
    geometry=body_profile(shape(True))
    sections=geometry["shape_measurement_axes"]
    assert [s["region"] for s in sections]==["first_shoulder","central","second_shoulder"]
    for section in sections:
        assert np.linalg.norm(np.diff(section["axis"],axis=0))+1==pytest.approx(section["observed_width_px"])
    expected=sections[1]["region_median_width_px"]/np.mean([sections[0]["region_median_width_px"],sections[2]["region_median_width_px"]])
    assert geometry["values"]["body_central_to_shoulders_ratio"]==pytest.approx(expected)


def test_unobserved_shoulders_cannot_be_invented():
    values,details=profile_shape_descriptors([.4,.5,.6],[20,25,20],[0,0,0],[19,24,19])
    assert values=={} and details["status"]=="unavailable"


def test_dark_hole_like_pixels_are_measured_without_confirming_cause():
    image=np.full((90,150,3),180,np.uint8);mask=np.zeros((90,150),bool);mask[10:80,10:140]=True
    image[35:55,65:85]=20
    result=dark_region_candidates(image,mask)
    assert result["values"]["dark_fraction"]==pytest.approx(400/mask.sum())
    assert result["values"]["dark_component_count"]==1
    assert result["confirmed_defect_count"] is None
    assert result["used_for_grading"] is False
    assert result["candidates"][0]["confirmed_defect"] is False
    assert result["binary_mask"]["runs"]


def test_dark_background_and_neighbors_cannot_change_otsu_partition():
    image=np.full((40,80,3),180,np.uint8);mask=np.zeros((40,80),bool);mask[5:35,5:75]=True
    image[14:20,20:25]=20
    first=dark_region_candidates(image,mask)
    image[~mask]=0
    assert dark_region_candidates(image,mask)==first


def test_uniform_dark_surface_is_unavailable_not_zero_defects():
    image=np.zeros((20,30,3),np.uint8)
    result=dark_region_candidates(image,np.ones((20,30),bool))
    assert result["status"]=="unavailable" and result["values"]=={}
    assert result["confirmed_defect_count"] is None


def test_pixel_candidates_do_not_change_grading_eligibility():
    mask=shape(True);image=np.full((*mask.shape,3),190,np.uint8);image[70:90,90:115]=10
    result=measure_body_evidence(image,mask,np.ones_like(mask))
    assert result["values"]["body_central_to_shoulders_ratio"]>1
    assert result["values"]["dark.dark_fraction"]>0
    assert not result["used_for_grading"] and not result["calibration_validated"]


def test_duplicate_groups_exclude_cross_role_copies(tmp_path):
    from src.evaluation.body_shape_dark_study import group_sources
    image=np.random.default_rng(8).integers(0,256,(70,90,3),np.uint8)
    records=[]
    for index,role in enumerate(("calibration_reference","validation")):
        path=tmp_path/f"image{index}.png";cv2.imwrite(str(path),image)
        records.append({"source_path":path,"key":f"body{index}","role":role,"source_group":f"capture{index}",
            "record":{"image_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"capture_group":f"capture{index}"}})
    kept=group_sources(records,tmp_path,tmp_path)
    assert kept==[]
    import json
    audit=json.loads((tmp_path/"duplicate_audit.json").read_text())
    assert audit["excluded_records"]==2 and not audit["test_images_opened"]


def test_same_role_duplicates_are_kept_in_one_fold_group(tmp_path):
    from src.evaluation.body_shape_dark_study import group_sources
    image=np.random.default_rng(9).integers(0,256,(70,90,3),np.uint8)
    records=[]
    for index in range(2):
        path=tmp_path/f"image{index}.png";cv2.imwrite(str(path),image)
        records.append({"source_path":path,"key":f"body{index}","role":"calibration_reference","source_group":f"capture{index}",
            "record":{"image_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"capture_group":f"capture{index}"}})
    kept=group_sources(records,tmp_path,tmp_path)
    assert len(kept)==2 and kept[0]["source_group"]==kept[1]["source_group"]
