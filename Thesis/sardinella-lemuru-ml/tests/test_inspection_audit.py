"""Protocol tests use generated pixels only. They do not assert real fish quality."""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace
from zipfile import ZipFile

import cv2
import numpy as np
import pytest

from src.api.image_analysis import StillImageAnalyzer
from src.api.research_export import build_research_zip
from src.inference.feature_pixels import mask_runs
from src.inference.measurement_contract import damage_summary, geometry_summary, project_brightness
from src.inference.whole_fish_measurements import measure_whole_fish
from src.inference.yolo_fish_detector import FishDetection
from src.features.morphology import zhang_suen_skeleton
from test_assisted_feature_grading import pipeline, PARENTS
from test_research_export import setup_case


def analyzer_for(pipeline):
    frame, quality, _ = pipeline
    detector = SimpleNamespace(model=object(), checkpoint_sha256_full="a"*64,
                               detect=lambda _: [FishDetection(PARENTS[0].bbox, .99)])
    quality.checkpoint_sha256_full = "b"*64
    return StillImageAnalyzer(detector, quality), frame


def run(analyzer, frame, mode, token=None, session="session"):
    return analyzer.analyze(frame, segmentation_backend="mobilesam_experimental", analysis_profile=mode,
                            upload_scope=(session,), inspection_token=token)


def test_extension_runs_no_models_and_cannot_rewrite_quick(pipeline):
    analyzer, frame = analyzer_for(pipeline)
    quick = run(analyzer, frame, "quick")
    stored = deepcopy(quick["fish"])
    def forbidden(*args, **kwargs):
        pytest.fail("An exact extension must not call the detector or grader")
    analyzer.detector.detect = forbidden
    analyzer.quality_model.predict_full_frame = forbidden
    full = run(analyzer, frame.copy(), "full", quick["inspection_token"])
    assert full["performance"]["core_cache_hit"]
    assert full["performance"]["model2_inference_ms"] == 0
    assert full["performance"]["model2_execution"] == "cached_core"
    assert quick["fish"] == stored
    before, after = (r["fish"][0]["analysis"] for r in (quick, full))
    assert before["measurement_execution"]["optional_measurements_deferred"]
    assert not before["measurement_execution"]["diagnostic_overlays"]
    assert "post_inspection_research" not in before
    assert after["post_inspection_research"]["used_for_grading"] is False
    for field in ("final_grade", "final_support", "reason_codes", "supporting_feature_fusion", "whole_fish_feature_measurements"):
        assert before[field] == after[field]
    assert before["brightness"]["mean_brightness"] == pytest.approx(after["brightness"]["mean_brightness"])
    for result in (quick, full):
        stages = result["performance"]["stage_profile"]["stages"]
        assert sum(v["exclusive_ms"] for v in stages.values()) == pytest.approx(stages["frame"]["inclusive_ms"], abs=.04)


@pytest.mark.parametrize("change", ["pixel","checkpoint","threshold","roi","session","token","mask","calibration","model","quality_config","protocol"])
def test_extension_invalidates(pipeline, change, monkeypatch):
    analyzer, frame = analyzer_for(pipeline)
    quick = run(analyzer, frame, "quick")
    token = quick["inspection_token"]
    session = "session"
    if change == "pixel":
        frame[0,0,0] += 1
    elif change == "checkpoint":
        analyzer.quality_model.checkpoint_sha256_full = "c"*64
    elif change == "threshold":
        analyzer.quality_model.confidence_threshold += .01
    elif change == "roi":
        analyzer.roi_padding += 1
    elif change == "session":
        session = "new"
    elif change == "token":
        token += "x"
    elif change == "mask":
        ctx = analyzer.photo_extension.entry[4]
        candidate = ctx._experimental.candidates[1]
        candidate["mask"] = np.logical_not(candidate["mask"])
    elif change == "quality_config":
        from src.api.photo_evidence import photo_key
        original = analyzer.quality_model._frame_quality_config
        key = analyzer.photo_extension.entry[2]
        analyzer.quality_model._frame_quality_config = None
        assert photo_key(analyzer, frame, analyzer.photo_extension.entry[4].frame_id,
                         "mobilesam_experimental", (session,)) != key
        analyzer.quality_model._frame_quality_config = original
        return
    elif change == "protocol":
        monkeypatch.setattr("src.api.photo_evidence.PROTOCOL", "different_version")
    elif change == "calibration":
        analyzer.quality_model._physical_calibration = None if analyzer.quality_model._physical_calibration else {}
    else:
        analyzer.detector.model = object()
    full = run(analyzer, frame, "full", token, session)
    assert full["performance"]["extension_status"] == "miss"


def test_brightness_uses_only_owned_pixels_and_geometry_is_independent():
    mask = np.zeros((46,120), bool)
    mask[4:40,15:100] = True
    image = np.full((46,120,3), 255, np.uint8)
    image[mask] = (25,70,110)
    meta = dict(frame_id=4, parent_track_id=7, feature_pixels_reliable=True,
                clipped=True, native_frame_shape=list(mask.shape))
    whole = measure_whole_fish(image,mask,meta)
    a = dict(fish_id=7,whole_fish_feature_measurements=whole)
    project_brightness(a)
    assert a["brightness"]["mean_brightness"] == pytest.approx(11000/255)
    assert a["brightness"]["brightness_pixel_count"] == mask.sum()
    a["brightness"] = {"status": "measured", "median_brightness": 52, "brightness_pixel_count": 3}
    project_brightness(a)
    assert a["surface_brightness"]["median_brightness"] == 52
    assert "median_brightness" not in a["brightness"]
    for source in ({"frame_id": 5}, {"frame_width_px": 42}):
        mismatch = dict(a, inspection_source=source)
        mismatch.pop("brightness")
        project_brightness(mismatch)
        assert "brightness" not in mismatch
    assert not geometry_summary(a)["whole_fish_reliable"]
    a.pop("brightness")
    whole["mask_metadata"]["stale_source_frame"] = True
    project_brightness(a)
    assert "brightness" not in a


@pytest.mark.parametrize("yellow_columns", [6,75])
def test_local_and_extensive_yellow_and_reflections_are_descriptive(yellow_columns):
    from src.inference.owned_color_profile import measure_owned_color
    from src.inference.measurement_contract import color_summary
    frame = np.full((50,150,3), (0,0,255), np.uint8)
    mask = np.zeros(frame.shape[:2], bool)
    mask[:,20:120] = True
    frame[mask] = (92,95,98)
    frame[:,20:20+yellow_columns] = (15,155,185)
    frame[:,110:120] = (255,255,255)
    metadata = dict(feature_pixels_reliable=True, frame_id=1, parent_track_id=9)
    profile = measure_owned_color(frame,mask,metadata)
    a = {"fish_id":9,"whole_fish_feature_measurements":{
        "mask_metadata":metadata, "experimental_color_profile":profile}}
    result = color_summary(a)
    assert result["specular_fraction"] == pytest.approx(.1)
    assert result["diffuse_yellow_fraction"] == pytest.approx(yellow_columns/90)
    assert not result["cause_verified"] and "final_grade" not in a
    frame[~mask] = (255,255,255)
    assert profile == measure_owned_color(frame,mask,metadata)
    metadata["feature_mask_blockers"] = ["overlap"]
    assert color_summary(a)["status"] == "unavailable"


def test_headless_visible_length_is_never_complete_length():
    size = {"measurement_reliable": True, "raw_measurements": {"fish_length_px":10,"max_perpendicular_width_px":3}}
    a = {"observed_regions":["Body","Tail"],"reason_codes":["RJ_CONFIRMED_HEAD_ABSENCE"],
         "whole_fish_feature_measurements":{"features":{"size":size}}}
    g = geometry_summary(a)
    assert g["visible_length_px"] == 10 and g["whole_fish_length_px"] is None
    assert g["visible_geometry_reliable"] and not g["grading_geometry_used"]


@pytest.mark.parametrize("status,reason", [("not_detected","inspected_no_candidates"),
    ("suspected","uncertain_candidates"), ("error","extraction_failed"), ("blocked","insufficient_mask")])
def test_damage_states_do_not_assert_defects(status, reason):
    a = {"whole_fish_feature_measurements":{"mask_metadata":{"feature_pixels_reliable":status!="blocked"},
         "surface_evidence":{"status":status},"features":{"crack":{"measurement_reliable":True,
         "error":{"type":"Error"} if status=="error" else None}}}}
    assert damage_summary(a)["status"] == reason
    assert not damage_summary(a)["cause_validated"]


@pytest.mark.parametrize("detail", ["summary","standard","full"])
def test_export_levels_and_immutable_evidence(tmp_path,detail):
    root,store,source,_,frame,mask,fish = setup_case(tmp_path,grade="Class B")
    a = fish["analysis"]
    a["whole_fish_mask_overlay"].pop("color_regions")
    a.pop("whole_fish_geometry_overlay", None)
    a["inspection_source"] = {"analysis_profile":"quick"}
    a["measurement_execution"] = {"optional_measurements_deferred": True}
    original = deepcopy(fish)
    obs = store.observe(source["source_id"],fish,pipeline={"fixture":"quick"})
    record = store.observation(obs["observation_id"])["original"]
    with build_research_zip([],root=root,database=store.path,media_root=store.media_root,
            observation_ids=[obs["observation_id"]],detail=detail) as stream, ZipFile(stream) as z:
        assert z.testzip() is None
        files=z.namelist()
        assert any(k.endswith("/exclusive_feature_sample.png") for k in files) == (detail!="summary")
        assert any(k.endswith(".npz") for k in files) == (detail=="full")
        if detail=="summary":
            assert not any(k.startswith(("images/","masks/","learning/","calibration/")) for k in files)
            assert json.loads(z.read("summary/fish.json"))[0]["original_ai_grade"] == "Class B"
        else:
            saved=json.loads(z.read(next(k for k in files if k.endswith("/recorded_ai_event.json"))))
            assert saved == record
            assert any(k.endswith("export_visualizations.json") for k in files) == (detail=="full")
            derived = [k for k in files if k.endswith("/export_measurements.json")]
            assert len(derived) == int(detail == "full")
            if derived:
                extra = json.loads(z.read(derived[0]))
                assert extra["origin"] == "complete_export" and not extra["used_for_grading"]
                assert extra["native_texture"] and "normalized_crack" in extra
                assert extra["sample_pixel_count"] == int(mask.sum())
                geometry = json.loads(z.read(next(k for k in files if k.endswith("/derived_geometry.json"))))
                assert geometry["matches_recorded_dimensions"]
                assert geometry["dimension_scope"] == "visible_specimen"
        for row in json.loads(z.read("artifact_manifest.json"))["artifacts"]:
            if "sha256" in row:
                assert hashlib.sha256(z.read(row["path"])).hexdigest() == row["sha256"]
    assert fish == original
    assert store.observation(obs["observation_id"])["original"] == record


def test_identity_shared_across_all_export_details(tmp_path):
    import csv, io
    root, store, _, obs, *_ = setup_case(tmp_path, grade="Class C")
    ids = []
    for detail in ("summary","recorded","full"):
        with build_research_zip([], root=root, database=store.path, media_root=store.media_root,
                observation_ids=[obs["observation_id"]], detail=detail) as stream, ZipFile(stream) as z:
            row, = list(csv.DictReader(io.StringIO(z.read("summary/fish.csv").decode("utf-8-sig"))))
            assert row["original_ai_grade"] == "Class C"
            ids.append(row["fish_id"])
    assert len(set(ids)) == 1


@pytest.mark.parametrize("detail", ["standard", "full"])
@pytest.mark.parametrize("conflict", ["hash", "count"])
def test_conflicting_mask_cannot_generate_export_measurements(tmp_path, detail, conflict):
    root, store, source, _, _, _, fish = setup_case(tmp_path)
    a = fish["analysis"]
    a["measurement_execution"] = {"optional_measurements_deferred": True}
    record = a["whole_fish_mask_overlay"]
    record.pop("color_regions")
    if conflict == "hash":
        record["frame_pixels_sha256"] = "0"*64
    else:
        a["whole_fish_feature_measurements"]["sample_pixel_count"] += 1
    obs = store.observe(source["source_id"], fish, pipeline={"fixture": conflict})
    with build_research_zip([], root=root, database=store.path, media_root=store.media_root,
                            observation_ids=[obs["observation_id"]], detail=detail) as stream, ZipFile(stream) as z:
        assert not any(n.endswith(("exclusive_feature_sample.png","pixel_values.npz","export_measurements.json",
                                   "export_visualizations.json")) for n in z.namelist())


def test_video_source_detection_is_distinct_from_durable_track():
    from src.api.research_export import _mask_parent
    event = {"id": 22, "source_detection_id": 3}
    a = {"inspection_source":{"type":"uploaded_video","video_track_id":22,"source_detection_id":3}}
    assert _mask_parent(event,a) == 3
    a["inspection_source"]["source_detection_id"] = 5
    assert _mask_parent(event,a) == 22


def test_native_runs_and_thinning_match_reference():
    from src.features.morphology import _THINNING_NEIGHBORS, _THINNING_TABLES
    rng=np.random.default_rng(13)
    for _ in range(30):
        original=rng.random((30,46))>.32
        restored=np.zeros_like(original)
        for y,x,end in mask_runs(original):
            restored[y,x:end]=True
        assert np.array_equal(restored,original)
        reference=original.copy()
        for iteration in range(1,50):
            previous=reference.copy()
            for lut in _THINNING_TABLES:
                code=sum(np.roll(reference,(-dy,-dx),axis=(0,1)).astype(np.uint8)<<bit
                         for bit,(dy,dx) in enumerate(_THINNING_NEIGHBORS))
                reference[1:-1,1:-1] &= ~lut[code[1:-1,1:-1]]
            if np.array_equal(reference,previous):
                break
        actual,converged,n=zhang_suen_skeleton(original,49)
        assert converged and iteration == n and np.array_equal(actual,reference)
