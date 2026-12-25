"""Pixel and decision contracts. These fixtures test shapes, not biological diagnoses."""
from copy import deepcopy
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.features.damage import analyze_surface_damage
from src.features.fish_surface import analyze_owned_surface
from src.features.masked_damage import analyze_masked_damage
from src.inference.inspection_runtime import decode_runs
from src.inference.crack_screen import screen_native_surface
from src.inference.experimental_support_policy import crack_hypothesis
from src.inference.grading_policy import GradingPolicy
from src.inference.supporting_feature_fusion import SupportingFusionConfig, apply_supporting_fusion, profile_settings
from src.inference.scoped_body_geometry import VISIBLE_TORSO_METHOD
from test_assisted_feature_grading import evidence


def pattern(kind, degrees=0, contrast=90):
    y, x = np.indices((256, 256)) - 128
    mask = x*x+y*y <= 118**2
    theta = np.radians(degrees)
    u = x*np.cos(theta) + y*np.sin(theta)
    v = -x*np.sin(theta) + y*np.cos(theta)
    image = np.full((256, 256, 3), 180, np.uint8)
    target = np.zeros_like(mask)
    if kind == "shadow":
        image[:] = np.rint(180-contrast*np.exp(-.5*(v/4)**2))[..., None]
    elif kind == "ring":
        cv2.ellipse(image, (128, 128), (55, 16), degrees, 0, 360, (180-contrast,)*3, 2)
    else:
        half_width = 5-4*np.abs(u)/80 if kind == "split" else 2
        target = (np.abs(u) <= 80) & (np.abs(v) <= half_width)
        image[target] = 180-contrast
    return image, mask, target


@pytest.mark.parametrize("degrees", [0, 15, 25, 45, 65, 90])
@pytest.mark.parametrize("contrast", [45, 100])
def test_split_and_lookalikes_across_orientation_and_contrast(degrees, contrast):
    for kind, finding in (("split", "split_like"), ("uniform", "line_only"), ("shadow", "diffuse_band")):
        image, mask, target = pattern(kind, degrees, contrast)
        result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 1})
        proof = [c["crack_structure"] for c in result["candidates"] if "crack_structure" in c]
        assert finding in {p["finding"] for p in proof}
        assert all(p["damage_cause_verified"] is False for p in proof)
        assert result["confirmed_count"] == 0
        predicted = result["overlay_mask"] > 0
        assert not (predicted & ~target).any()
        if kind == "shadow":
            assert not result["locations"] and result["crack_area_px"] == 0
        else:
            assert (predicted & target).sum() >= .90*target.sum()
            assert result["structure_counts"][finding] == 1


def test_elongated_closed_outline_is_not_an_open_split():
    image, mask, _ = pattern("ring")
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 1})
    assert result["status"] == "not_detected"
    assert any(c["candidate_type"] == "closed_surface_mark" for c in result["candidates"])


def test_weak_network_touching_a_split_does_not_hide_or_enlarge_it():
    image, mask, target = pattern("split", contrast=150)
    for y in range(98, 159, 15):
        cv2.line(image, (50, y), (206, y), (115,)*3, 1)
    for x in range(58, 205, 14):
        cv2.line(image, (x, 95), (x, 160), (115,)*3, 1)
    image[target] = 30
    result = analyze_owned_surface(image, mask, metadata={"parent_track_id": 1})
    assert np.array_equal(result["overlay_mask"] > 0, target)
    candidate, = result["locations"]
    assert candidate["stream"].endswith("_separated")
    assert candidate["crack_structure"]["finding"] == "split_like"


@pytest.mark.parametrize("kind,finding", [("shadow","diffuse_band"), ("ring","closed_contour"),
                                          ("split","split_like"), ("uniform","line_only")])
def test_masked_inspection_distinguishes_linear_subset_from_original_damage(kind, finding):
    image, mask, target = pattern(kind, 25, 100)
    damage = analyze_masked_damage(image, mask, body_mask=mask)
    assert damage["accepted_candidate_count"] == 1
    assert damage["structure_counts"][finding] == 1
    assert np.array_equal(decode_runs(damage["binary_mask"]), damage["overlay_mask"] > 0)
    lines = decode_runs(damage["linear_crack_mask"])
    assert damage["accepted_crack_candidate_count"] == int(kind in ("uniform", "split"))
    assert not np.any(lines & ~target)
    assert damage["confirmed_count"] == 0


def belly_scene(kind):
    y, x = np.indices((140, 300))
    mask = (x >= 10) & (x < 290) & (y >= 20) & (y < 120)
    head = mask & (x < 65)
    image = np.full((*mask.shape, 3), 190, np.uint8)
    image[~mask] = 4
    patch = ((x-135)/27)**2 + ((y-101)/12)**2 <= 1
    if kind == "head":
        patch = head & (((x-40)/15)**2 + ((y-64)/12)**2 <= 1)
    if kind == "rim":
        patch = mask & (y >= 115) & (x > 110) & (x < 170)
    if kind == "scales":
        patch = (x % 12 < 3) & (y % 12 < 3)
    if kind == "back":
        patch = mask & (y < 42)
    if kind == "shadow":
        image[mask] = np.rint(190 - 155*np.exp(-.5*(((x-135)/24)**2 + ((y-96)/14)**2)))[mask, None]
    else:
        image[patch] = 25
    return image, mask, head, patch


@pytest.mark.parametrize("turns", range(4))
def test_large_dark_body_mark_is_visible_without_assuming_belly_direction(turns):
    image, mask, head, patch = (np.rot90(a, turns) for a in belly_scene("opening"))
    damage = analyze_masked_damage(image, mask, body_mask=mask, head_mask=head)
    openings = damage["body_openings"]
    candidate, = openings["candidates"]
    assert candidate["near_body_margin"] and openings["status"] == "review_required"
    assert openings["used_for_grading"] is openings["damage_cause_verified"] is openings["belly_side_verified"] is False
    predicted = decode_runs(openings["binary_mask"])
    assert not (predicted & ~patch).any() and predicted.sum() >= .95*patch.sum()
    assert predicted.sum() == candidate["area_px"]


@pytest.mark.parametrize("kind", ["head", "scales", "rim", "shadow", "back"])
def test_dark_body_review_suppresses_lookalikes(kind):
    image, mask, head, _ = belly_scene(kind)
    openings = analyze_masked_damage(image, mask, body_mask=mask, head_mask=head)["body_openings"]
    assert openings["status"] == "not_detected" and not decode_runs(openings["binary_mask"]).any()


def test_no_credit_for_excluded_unowned_stale_or_missing_body_pixels():
    image, mask, head, patch = belly_scene("opening")
    for options in (dict(body_mask=mask & ~patch), dict(body_mask=mask, excluded_anatomy_mask=patch),
                    dict(body_mask=mask, metadata={"stale_source_frame":True}), dict(body_mask=None)):
        openings = analyze_masked_damage(image, mask, head_mask=head, **options)["body_openings"]
        assert openings["status"] != "review_required"
        assert not decode_runs(openings["binary_mask"]).any()
    assert not analyze_masked_damage(image, mask, body_mask=mask, metadata={"ownership_ambiguous":True})["calculated"]


@pytest.mark.parametrize("fault", [None, "owner", "ambiguous", "frame", "key", "mask", "dimensions",
                                   "unowned", "duplicate_body", "bad_pixels", "cv_error"])
def test_live_worker_uses_only_current_owned_body_and_keeps_original_evidence(monkeypatch, fault):
    from src.api import live_quality
    from src.api.live_audit import live_record
    from src.features import masked_damage
    from src.features.fish_surface import pixel_runs
    from src.inference.preprocessing import CropBounds
    image, mask, _, patch = belly_scene("opening")
    if fault == "unowned":
        mask[patch] = False
    owner = mask[20:120, 10:290]
    source = dict(parent_track_id=7, frame_id=13, frame_key="source", frame_width_px=300,
                  frame_height_px=140, crop_bounds=[10,20,290,120], coordinate_space="crop_local_native_pixels")
    brightness = dict(**source, status="measured", mask_metadata=dict(**source, surface_eligible=True),
                      brightness_pixel_count=int(owner.sum()), owned_mask={"shape":[100,280],"runs":pixel_runs(owner)})
    damage = dict(**source, status="not_detected", brightness=brightness, used_for_grading=False,
                  binary_mask={"shape":[100,280],"runs":[]}, locations=[])
    body = SimpleNamespace(region="Body", confidence=.95, bbox=[60,10,284,109])
    result = SimpleNamespace(track_id=7, parts=[body])
    association = dict(frame_id=13, ambiguous=fault == "ambiguous")
    if fault == "owner":
        result.track_id = 9
    if fault == "frame":
        association["frame_id"] = 12
    if fault == "key":
        brightness["frame_key"] = "other"
    if fault == "mask":
        brightness["mask_metadata"]["ownership_ambiguous"] = True
    if fault == "dimensions":
        damage["frame_height_px"] += 1
    if fault == "duplicate_body":
        result.parts.append(body)
    if fault == "bad_pixels":
        brightness["brightness_pixel_count"] -= 1
    if fault == "cv_error":
        def fail(*args):
            raise cv2.error("test")
        monkeypatch.setattr(masked_damage, "body_openings", fail)
    monkeypatch.setattr(live_quality, "parent_damage", lambda *args, **kwargs: deepcopy(damage))
    detection = SimpleNamespace(track_id=7, bbox=(10,20,290,120))
    batch = live_quality.QualityBatch(1, 13, 0., image, None, (), (detection,), {}, {7:{}}, None, defer_surface=True)
    analysis = {"fish_id":7, "quality_inference":{"association":association}}
    updates, _ = batch.supplementary([(detection, result, CropBounds(5,10,295,125), analysis)],
                                    SimpleNamespace(record_latency=lambda *args: None))[7]
    surface = updates["surface_damage"]
    assert updates["brightness"] == brightness and surface["binary_mask"] == damage["binary_mask"]
    assert not surface["used_for_grading"]
    openings = surface.get("body_openings") or {}
    if fault:
        assert not openings.get("candidates")
        if fault == "cv_error":
            assert openings["status"] == "unavailable"
        return
    selected = decode_runs(openings["binary_mask"])
    target = patch[20:120,10:290]
    assert (selected & target).sum() >= .95*target.sum() and not (selected & ~target).any()
    compact = live_record({"analysis":updates})["analysis"]["surface_damage"]
    assert compact["frame_id"] == 13 and compact["parent_track_id"] == 7
    assert "binary_mask" not in compact["body_openings"]
    assert compact["body_openings"]["candidates"][0]["x"] == openings["candidates"][0]["x"]


def test_preview_zip_preserves_exact_separate_masks_without_changing_verdict():
    import io
    import json
    import zipfile
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.inspection_preview import router
    from src.inference.inspection_runtime import measure_inspection
    image, mask, head, _ = belly_scene("opening")
    record = measure_inspection(image, mask, head=head, body=mask)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        result = client.post("/api/inspection/export", json={"token":record["preview_token"]})
    assert result.status_code == 200
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        preview = json.loads(archive.read("pixel_inspection.json"))
        assert preview["models_rerun"] is preview["grade_modified"] is False
        for name, expected in (("body_opening_mask",record["crack"]["body_openings"]["binary_mask"]),
                               ("linear_crack_mask",record["crack"]["linear_crack_mask"])):
            exported = cv2.imdecode(np.frombuffer(archive.read(name+".png"),np.uint8),0)
            assert np.array_equal(exported, 255*decode_runs(expected))


def native(kind):
    image, mask, _ = pattern(kind)
    surface = analyze_surface_damage(image, mask, minimum_candidate_length_px=12.)
    obs, damage, metadata, source = evidence(baseline="Class A", body="Class A",
        scores=(.96, .01, .01, .01), frame=1)
    a = obs.analysis
    a["feature_fusion"]["primary_anatomical"].update(grade="Class A", support=obs.quality_confidence)
    a["temporal_stability"] = {"ready": True}
    a["head_integrity"] = {"state": "PRESENT"}
    a["scoped_body_geometry"] = {
        "source": "central_exclusive_visible_fish_pixels", "measurement_method": VISIBLE_TORSO_METHOD,
        "measurement_scope": "exclusive_visible_torso", "measurement_reliable": True,
        "measurement_reason": "fixture", "raw_measurements": {"visible_torso_width_p85_px": 120.}}
    whole = a["whole_fish_feature_measurements"]
    whole["features"]["crack"]["raw_measurements"] = {"candidate_count": len(surface["locations"])}
    whole.update(sample_pixel_count=int(mask.sum()), offset_to_frame=[6, 4], surface_evidence=surface)
    whole["mask_metadata"].update(parent_isolation_reliable=True, clipped=False)
    locations = deepcopy(surface["locations"])
    for row in locations:
        row["x"] += 6
        row["y"] += 4
    a["whole_fish_surface_damage"] = dict(frame_id=1, parent_track_id=1, locations=locations)
    frame = np.pad(image[:, :, ::-1], ((4, 0), (6, 0), (0, 0)))
    owned = np.pad(mask, ((4, 0), (6, 0)))
    return obs, damage, metadata, source, frame, owned


def grade(inputs, strict):
    obs, damage, metadata, source, frame, owned = inputs
    screen_native_surface(obs.analysis, frame, owned, 1, 1)
    config = SupportingFusionConfig(enabled=True, mode="assisted", comparison_features=("crack",),
                                     require_crack_structure=strict, **profile_settings("60_40"))
    return apply_supporting_fusion(obs, damage, metadata, config, GradingPolicy(), source_context=source)


@pytest.mark.parametrize("kind,expected", [("shadow", "diffuse_band"), ("uniform", "line_only"),
                                            ("split", "split_like")])
def test_native_screen_binds_translated_overlay_and_optional_grade_rule(kind, expected):
    inputs = native(kind)
    original = grade(inputs, False)
    assert original.quality == "Class B"
    assert original.analysis["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
    obs = inputs[0]
    screen = obs.analysis["whole_fish_feature_measurements"]["surface_evidence"]["locations"][0]["crack_structure"]
    assert screen["finding"] == expected and screen["damage_cause_verified"] is False
    assert obs.analysis["whole_fish_surface_damage"]["locations"][0]["crack_structure"] == screen
    revised = grade(native(kind), True)
    component = revised.analysis["supporting_feature_fusion"]["components"]["crack"]
    if kind == "split":
        assert revised.quality == "Class B"
        assert component["crack_hypothesis"]["crack_structure"]["finding"] == "split_like"
    else:
        assert revised.quality == "Class A"
        assert not component["eligible"] and not component.get("crack_hypothesis")


@pytest.mark.parametrize("fault", ["owner", "frame", "digest", "gap", "stale", "clip", "dark", "corrupt"])
def test_missing_or_mismatched_support_cannot_supply_a_strict_vote(fault):
    obs, _, _, _, frame, mask = native("split")
    group = obs.analysis["whole_fish_feature_measurements"]
    meta = group["mask_metadata"]
    row = group["surface_evidence"]["locations"][0]
    if fault == "clip":
        meta["clipped"] = True
    if fault == "dark":
        meta["source_frame_quality"] = {"usable": False}
    if fault == "stale":
        meta["stale_source_frame"] = True
    if fault == "gap":
        mask[132, 134] = False
    if fault == "corrupt":
        row["support_runs"].append([-1, 0, 10])
    screen_native_surface(obs.analysis, frame, mask, 1, 1)
    for name, key in (("owner", "parent_track_id"), ("frame", "frame_id"), ("digest", "frame_pixels_sha256")):
        if fault == name:
            row["crack_structure"][key] = "other"
    assert crack_hypothesis(obs.analysis, "whole_fish_exclusive_native_mask",
                            int(mask.sum()), (.12, .85), require_structure=True) is None


def test_config_requires_explicit_boolean():
    with pytest.raises(ValueError, match="require_crack_structure"):
        SupportingFusionConfig(require_crack_structure="false")
