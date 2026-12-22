"""Software controls only. The test labels are never calibration data."""
from collections import Counter
import csv
import json
import sqlite3

import cv2
import numpy as np
import pytest

from src.evaluation import blind_grade_review as blind
from src.evaluation.build_whole_fish_calibration import split_records, feature_rows
from src.evaluation.cohort_identity import check_partition
from src.evaluation.collect_whole_fish_references import sampling_mask, deployment_observation
from src.evaluation.coverage_study import compare, metrics, replay, study
from src.inference.grading_engine import load_grading_config
from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256
from src.inference.whole_fish_normalization import NORMALIZATION_ID, CALIBRATION_METHODS

POLICY = load_grading_config().to_policy()
U = "Ungraded"


def example(body=.96, head=1., tail=.97):
    return dict(pre_fusion_grade=U, original_ai_grade=U, grade="Class B",
                decision_audit=dict(score_only_hold=True, regions={
                    k: dict(eligible=bool(p), presence_confidence=p)
                    for k,p in zip(("Body","Head","Tail"), (body,head,tail))}),
                region_scores={"Body":{"Class A":body},"Head":{"Class B":head},"Tail":{"Rejected":tail}},
                pipeline_analysis={"reason_codes":["UG_LOW_GRADE_SUPPORT"]})


def test_profiles_and_margin_sweep_are_offline_and_matched():
    rows = [example(.999, .999, .80), example(.96), example(.60)]
    before = json.dumps(rows)
    results = compare(rows, POLICY, labelled=False)
    assert json.dumps(rows) == before
    assert len(results["profiles"]) == 16
    assert results["published"]["automatic"] == 0
    for name, count in (("50/25/25 @ 0.5",0),("50/25/25 @ 0.49",1),("50/25/25 @ 0.475",2),
                        ("adaptive @ 0.5",1),("60/25/15 @ 0.5",2),("70/20/10 @ 0.5",2)):
        arm = results["profiles"][name]
        assert arm["fallback"]["automatic"] == count
        assert arm["fallback"]["incorrect_acceptance"] is None
        assert arm["model"]["n"] == 3
    assert POLICY.body_weight == POLICY.final_verdict_threshold == .5


def test_no_threshold_relaxation_for_close_races_missing_tail_or_required_rejection():
    close = example()
    close["region_scores"]["Tail"] = {"Class B": .83}
    assert replay(close, POLICY, "50/25/25", .45)["grade"] == U
    missing = example(.72, .94, 0)
    assert replay(missing, POLICY, "50/25/25", .45)["grade"] == U
    assert replay(missing, POLICY, "60/25/15", .50)["grade"] == "Class A"
    blocked = example()
    blocked["region_scores"]["Head"] = {"Rejected": .99}
    blocked["region_scores"]["Tail"] = {"Class C": .94}
    assert replay(blocked, POLICY, "70/20/10", .45)["grade"] == U


@pytest.mark.parametrize("code", ["UG_ASSOCIATION_AMBIGUOUS","UG_FRAME_QUALITY","UG_TEMPORAL_EVIDENCE",
                                  "UG_ANATOMY_UNCERTAIN","UG_MODEL2_UNAVAILABLE"])
def test_replay_never_clears_non_score_gates(code):
    row = example()
    row["pipeline_analysis"]["reason_codes"].append(code)
    assert replay(row, POLICY, "70/20/10", .45)["grade"] == U


def test_physical_decisions_and_published_adjustments_remain_assigned():
    reject, crack = example(), example()
    reject["decision_audit"]["physical_assessment"] = "validated_severe_damage"
    reject["original_ai_grade"] = "Rejected"
    crack.update(original_ai_grade="Class B", pre_fusion_grade="Class A")
    for arm in compare([reject,crack], POLICY, labelled=True)["profiles"].values():
        assert arm["fallback"]["predictions"] == {"Rejected":1,"Class B":1}
        assert arm["fallback"]["incorrect_rejection"] == 1


def test_harm_denominators_include_abstentions_and_missing_data_stays_unknown():
    result = metrics(["Class A","Rejected","Class B",U],["Rejected","Class A","Class B","Rejected"])
    assert result["accuracy_graded"] == 1/3
    assert result["correct_per_fish"] == result["ungraded_rate"] == .25
    assert result["false_accept_rate"] == result["false_reject_rate"] == .5
    assert metrics([],[])["coverage"] is None
    assert metrics([U],["Class B"])["accuracy_graded"] is None
    assert metrics(["Class A"])["false_accept_rate"] is None


def source(**kwargs):
    return dict(dict(capture_group="original", specimen_id="r1", source_split="learning_train",
                     image_sha256="a"*64, pixel_sha256="b"*64, physical_specimen_id="tag",
                     derivative_family="series", acquisition_family="phone_gallery", grade="Class A",
                     label_scope="annotator_verified_whole_fish_grade",
                     measurement_implementation_sha256=NORMALIZED_IMPLEMENTATION_SHA256), **kwargs)


@pytest.mark.parametrize("key", ["capture_group","physical_specimen_id","derivative_family",
                                 "specimen_id","image_sha256","pixel_sha256"])
def test_even_excluded_links_block_cross_role_leakage(key):
    first = source()
    second = source(capture_group="other", physical_specimen_id="other", derivative_family="other",
                    image_sha256="c"*64, pixel_sha256="d"*64, specimen_id="r2", source_split="held_out_test",
                    ai_generated=True)
    second[key] = first[key]
    with pytest.raises(ValueError, match="crosses"):
        split_records([first, second])


def test_immutable_training_roles_near_duplicates_and_grouped_cv():
    first = source(fingerprints=["0000000000000000"])
    cohorts,_ = split_records([first])
    assert cohorts["reference"] == [first] and not cohorts["validation"]
    second = dict(capture_group="group2", source_split="validation", image_sha256="f"*64,
                  fingerprints=["000000000000000f"])
    with pytest.raises(ValueError, match="near duplicate"):
        check_partition([first, second])
    with pytest.raises(ValueError, match="capture groups"):
        check_partition([first, dict(second,source_split="train")], require_grouping=True)
    with pytest.raises(ValueError, match="Duplicate"):
        split_records([first,first])
    assert not any(split_records([source(instance_reference_id="coco:train:1:4")])[0].values())
    assert not any(split_records([source(source_split="validation",source_kind="verified_learning_review")])[0].values())


def test_calibration_requires_independent_mask_review_and_current_frame():
    row = source(source_kind="blind_whole_fish_review", annotation_verified=True,
                 reviewer="control", annotation_reference="test", mask_manually_verified=False,
                 mask_metadata=dict(frame_pixels_sha256="b"*64, feature_pixels_reliable=True,
                                    native_pixels_modified=False),
                 normalization=dict(protocol=NORMALIZATION_ID),
                 features=dict(crack=dict(measurement_method=CALIBRATION_METHODS["crack"],
                                          measurement_reliable=True,raw_measurements={})))
    assert not feature_rows([row],"crack")
    row["mask_manually_verified"] = True
    assert feature_rows([row],"crack")
    row["pixel_sha256"] = "wrong"
    assert not feature_rows([row],"crack")


def test_lossless_mask_remeasurement_rejects_wrong_parent_or_frame():
    frame = np.full((100,240,3), 120, np.uint8)
    mask = dict(frame_id="bound", parent_track_id=3, frame_pixels_sha256=blind.digest(frame.tobytes()),
                native_pixels_modified=False, feature_pixels_reliable=True, feature_foreground_pixels=10000)
    overlay = dict(frame_id="bound",parent_track_id=3, coordinate_space="original_frame",
                   frame_height_px=100,frame_width_px=240,sample_pixel_count=10000,
                   support_runs=[[i,10,210] for i in range(20,70)])
    a = dict(whole_fish_mask_overlay=overlay,whole_fish_feature_measurements=dict(mask_metadata=mask))
    result = deployment_observation(dict(quality=U,bbox=[10,20,210,70],analysis=a), frame)
    assert result["original_ai_grade"] == U
    assert "crack" in result["normalization"]["requested_families"]
    assert "grade" not in result
    with pytest.raises(ValueError, match="mismatch"):
        sampling_mask(a, frame+1, mask)
    with pytest.raises(ValueError, match="mismatch"):
        sampling_mask(a, frame, dict(mask, parent_track_id=4))
    overlay["support_runs"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        sampling_mask(a, frame, mask)


class Analyzer:
    def analyze(self, frame, **kwargs):
        assert kwargs == {"analysis_profile":"full","segmentation_backend":"mobilesam_experimental"}
        return {"fish":[dict(bbox=[2,3,18,19], quality="Rejected",
                             analysis={"frame_quality":{"latest":{"fusion_checkpoint_sha256":"1"*64}},
                                       "decision_audit":{"physical_assessment":"validated_severe_damage"}})]}


@pytest.fixture
def intake(tmp_path,monkeypatch):
    database = tmp_path/"bank.db"
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE learning_sources(group_id,split,content_sha256,pixel_sha256,fingerprints_json)")
    rng = np.random.default_rng(42)
    manifest = tmp_path/"manifest.csv"
    with manifest.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["image","capture_group","derivative_family","source_split","training_exposure","acquisition_reference"])
        for i, role in enumerate(["calibration_reference","validation","held_out_test"]):
            name = f"secret-{i}.png"
            cv2.imwrite(str(tmp_path/name),rng.integers(0,255,(40,40,3),dtype=np.uint8))
            writer.writerow([name,f"group{i}",f"family{i}",role,"unseen",f"log{i}"])
    monkeypatch.setattr(blind,"existing_part_images",lambda: [])
    dest = tmp_path/"pack"
    key = blind.prepare(manifest,dest,Analyzer(),database)
    packet = dest/"packet.json"
    rows = json.loads(packet.read_bytes())["observations"]
    answers = dict(packet_sha256=key,reviewer="fixture",annotation_reference="control", independent=True,
                   fish=[dict(id=row["specimen_id"],physical_specimen_id=f"fish{i}",grade="Class C",
                              mask="unchecked",integrity="unsure",crack="unsure",notes="") for i,row in enumerate(rows)])
    return packet,answers,tmp_path/"answers.json",tmp_path/"admitted",database


def test_blinded_packet_independent_review_and_sealed_test(intake):
    packet,answers,path,output,db = intake
    html = (packet.parent/"review/index.html").read_text(encoding="utf-8")
    assert all(t not in html for t in ("original_ai_grade","secret-","severe_damage","source_split","learning_train"))
    path.write_text(json.dumps(answers))
    rows = blind.assemble(packet,path,output,db)
    assert Counter(r["grade"] for r in rows) == {"Class C":3}
    assert all(r["original_ai_grade"] == "Rejected" for r in rows)
    assert all(len(json.loads((output/(role+".json")).read_bytes())) == 1 for role in ("reference","validation","test"))
    assert study(rows)["cohorts"]["validation"]["published"]["incorrect_rejection"] == 1
    assert "test" not in study(rows)["cohorts"]


@pytest.mark.parametrize("issue", ["extra","duplicate","missing","mask","leak","attestation","foreign","pixels"])
def test_collection_refuses_unverified_or_contaminated_reviews(intake,issue):
    packet,answers,path,output,db = intake
    if issue == "extra": answers["fish"][0]["ai_grade"] = "Class B"
    if issue == "duplicate": answers["fish"].append(answers["fish"][0])
    if issue == "missing": answers["fish"].pop()
    if issue == "mask": answers["fish"][0]["mask"] = "verified"
    if issue == "leak": answers["fish"][1]["physical_specimen_id"] = "FISH0"
    if issue == "attestation": answers["independent"] = False
    if issue == "foreign": answers["packet_sha256"] = "different"
    if issue == "pixels": (path.parent/"secret-0.png").write_bytes(b"changed")
    path.write_text(json.dumps(answers))
    with pytest.raises(ValueError):
        blind.assemble(packet,path,output,db)
    assert not output.exists()


def test_abstention_does_not_assign_an_ai_label(intake):
    packet,answers,path,output,db = intake
    answers["fish"][0].update(grade="Unsure",physical_specimen_id="")
    path.write_text(json.dumps(answers))
    rows = blind.assemble(packet,path,output,db)
    assert len(rows) == 2 and len(json.loads((output/"withheld.json").read_bytes())) == 1
    assert not json.loads((output/"reference.json").read_bytes())


def test_prior_registry_checks_are_label_blind_and_precede_inference(intake):
    packet,answers,path,output,db = intake
    path.write_text(json.dumps(answers))
    blind.assemble(packet,path,output,db)
    registry = output/"registry.json"
    assert all("grade" not in row for row in json.loads(registry.read_bytes()))
    with pytest.raises(ValueError,match="earlier batch"):
        blind.prepare(path.parent/"manifest.csv", path.parent/"repeat", None, db, [registry])


def test_validation_cannot_use_a_known_segmentation_image(intake,monkeypatch):
    packet,_,_,output,db = intake
    captured = json.loads(packet.read_bytes())["captures"][1]
    monkeypatch.setattr(blind, "existing_part_images", lambda: [dict(captured,source_split="train")])
    with pytest.raises(ValueError,match="crosses"):
        blind.prepare(output.parent/"manifest.csv",output,None,db)
