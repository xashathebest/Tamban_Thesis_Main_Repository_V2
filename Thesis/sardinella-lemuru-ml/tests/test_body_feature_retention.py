"""Observed feature points survive deliberate live sampling gaps, not failures."""
from copy import deepcopy
import json

import numpy as np
import pytest

from src.evaluation.fish_level_validation import EvaluationRules, recompute_final_verdict
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.part_types import PartDetection
from test_body_feature_scoring import fixture


@pytest.fixture
def live(monkeypatch):
    artifact, measurements, _, _ = fixture()

    def measure(_image, _mask, _part, *, metadata):
        if metadata.get("backend") == "geometry_only":
            return {"status": "unavailable", "metadata": dict(metadata), "values": {}}
        result = deepcopy(measurements)
        result["metadata"].update(metadata)
        return result

    monkeypatch.setattr("src.inference.grading_engine.measure_associated_body", measure)
    config = GradingConfig(body_weight=.6, head_weight=.25, tail_weight=.15,
                           grading_mode="tail_optional_v1", temporal_evidence_limit=4)
    engine = WeightedGradingEngine(config, body_feature_enabled=True, body_feature_artifact=artifact)
    parts = [PartDetection.from_source_class(index, confidence, (10, 10, 30, 30))
             for index, confidence in [(0, .9), (3, .8), (1, .3), (4, .35), (2, .3), (5, .35)]]

    def evaluate(number, *, sampled=False, source="camera:0", reason="stable_geometry_waiting_for_refresh",
                 fish_id=7, selected_parts=None, **options):
        backend = "mobilesam_experimental" if sampled else "geometry_only"
        quality = {"source_context": {"source_id": source},
                   "adaptive_segmentation": {"backend": backend, "last_reason": reason}}
        quality.update(options.pop("quality", {}))
        return engine.evaluate(
            fish_id, np.full((40, 40, 3), 120, np.uint8), parts if selected_parts is None else selected_parts,
            stabilize=True, frame_id=number, texture_mask_metadata={"backend": backend, "parent_isolation_reliable": True},
            frame_quality=quality, **options,
        )

    return engine, evaluate, parts


def scoring(verdict):
    return verdict.feature_fusion["experimental_body_features"]


def test_live_sampling_gap_keeps_original_observation_and_exact_replay(live):
    engine, evaluate, _ = live
    evaluate(1, sampled=True)
    result = evaluate(2)
    assert result.final_grade == "Class B"
    assert scoring(result)["used_for_grading"] and scoring(result)["observation_retained"]
    assert scoring(result)["measurement_frame_id"] == 1
    assert scoring(result)["observation_frame_id"] == 2
    latest = result.frame_quality["latest"]["body_feature_evidence"]
    assert latest["status"] == "unavailable" and latest["metadata"]["frame_id"] == 2
    saved = result.frame_quality["body_feature_scoring_observation"]
    assert saved["measurements"]["metadata"]["frame_id"] == saved["source_frame_id"] == 1
    third = evaluate(3)
    assert third.weighted_scores == pytest.approx(result.weighted_scores)
    assert third.frame_quality["body_feature_scoring_observation"]["source_candidate_index"] == 1
    assert third.temporal_stability["evidence_bearing_frame_count"] == 3
    record = {"track_id": 7, "analysis": third.to_dict()}
    immutable = deepcopy(record)
    replay = recompute_final_verdict(record, EvaluationRules.from_mapping(engine.configuration_snapshot()))
    assert replay["final_grade"] == third.final_grade
    assert replay["weighted_scores"] == pytest.approx(third.weighted_scores)
    assert replay["experimental_body_features"]["measurement_frame_id"] == 1
    assert record == immutable


@pytest.mark.parametrize("change", ["operator_disabled", "moved", "different_source", "different_fish",
                                     "ambiguous", "unavailable", "bad_quality", "missing_head"])
def test_unsafe_or_unscheduled_frames_do_not_reuse_points(live, change):
    _, evaluate, parts = live
    evaluate(1, sampled=True)
    options = {}
    if change == "operator_disabled":
        options["quality"] = {"adaptive_segmentation": {}}
    elif change == "moved":
        options["reason"] = "deferred_for_latency_budget:geometry_moved"
    elif change == "different_source":
        options["source"] = "camera:1"
    elif change == "different_fish":
        options["fish_id"] = 8
    elif change == "ambiguous":
        options["association_status"] = "ambiguous"
    elif change == "unavailable":
        options["model2_available"] = False
    elif change == "bad_quality":
        options["quality"] = {"usable": False}
    elif change == "missing_head":
        options["selected_parts"] = [part for part in parts if part.region != "Head"]
    result = evaluate(2, **options)
    assert not scoring(result)["used_for_grading"]
    assert "body_feature_scoring_observation" not in result.frame_quality


def test_observation_expires_and_new_sample_recovers(live):
    _, evaluate, _ = live
    evaluate(1, sampled=True)
    for number in (2, 3, 4):
        assert scoring(evaluate(number))["used_for_grading"]
    expired = evaluate(5)
    assert not scoring(expired)["used_for_grading"]
    fresh = evaluate(6, sampled=True)
    assert scoring(fresh)["used_for_grading"] and not scoring(fresh)["observation_retained"]
    assert scoring(fresh)["measurement_frame_id"] == 6


def test_uncertainty_clears_retained_measurement_until_fresh_sample(live):
    _, evaluate, _ = live
    evaluate(1, sampled=True)
    assert scoring(evaluate(2))["used_for_grading"]
    evaluate(3, association_status="ambiguous")
    assert not scoring(evaluate(4))["used_for_grading"]
    assert not scoring(evaluate(5))["used_for_grading"]
    assert scoring(evaluate(6, sampled=True))["used_for_grading"]


@pytest.mark.parametrize("field,value", [("source_frame_id", 99), ("observation_frame_id", 99),
                                        ("source_candidate_index", -1), ("fish_id", 9)])
def test_replay_refuses_corrupt_retention_identity(live, field, value):
    engine, evaluate, _ = live
    evaluate(1, sampled=True)
    result = evaluate(2).to_dict()
    result["frame_quality"]["body_feature_scoring_observation"][field] = value
    replay = recompute_final_verdict({"track_id": 7, "analysis": result},
                                     EvaluationRules.from_mapping(engine.configuration_snapshot()))
    assert not replay["experimental_body_features"]["used_for_grading"]
    assert replay["final_grade"] == "Class A"


def test_failed_resample_blocks_older_success(live, monkeypatch):
    _, evaluate, _ = live
    evaluate(1, sampled=True)
    assert scoring(evaluate(2))["used_for_grading"]

    def failed(_image, _mask, _part, *, metadata):
        return {"status": "unavailable", "metadata": dict(metadata), "values": {}}

    monkeypatch.setattr("src.inference.grading_engine.measure_associated_body", failed)
    assert not scoring(evaluate(3, sampled=True))["used_for_grading"]
    assert not scoring(evaluate(4))["used_for_grading"]


def test_resample_without_required_parts_cannot_restore_old_feature_points(live):
    _, evaluate, _ = live
    evaluate(1, sampled=True)
    assert scoring(evaluate(2))["used_for_grading"]
    evaluate(3, sampled=True, selected_parts=[])
    result = evaluate(4)
    assert not scoring(result)["used_for_grading"]
    assert result.frame_quality["latest"]["body_feature_sampling_epoch"] == 3


def test_retained_use_flag_reports_current_decision_when_rejection_blocks_points(live):
    _, evaluate, _ = live
    evaluate(1, sampled=True)
    assert scoring(evaluate(2, sampled=True))["used_for_grading"]
    rejected = [PartDetection.from_source_class(index, .99, (10, 10, 30, 30)) for index in (9, 10, 11)]
    for number in (3, 4, 5):
        verdict = evaluate(number, selected_parts=rejected)
    assert verdict.final_grade == "Rejected"
    assert scoring(verdict)["observation_retained"] and not scoring(verdict)["used_for_grading"]
    retained = verdict.frame_quality["body_feature_scoring_observation"]["measurements"]
    assert retained["used_for_grading"] is False
    assert "scoring_status" not in retained


def test_complete_export_preserves_retained_observation_for_replay(live):
    from src.api.export import inspection_row

    engine, evaluate, _ = live
    evaluate(1, sampled=True)
    verdict = evaluate(2)
    event = {"track_id": 7, "quality": verdict.final_grade, "analysis": verdict.to_dict()}
    original = deepcopy(event)
    exported = json.loads(inspection_row(event)["complete_fish_event"])
    retained = exported["analysis"]["frame_quality"]["body_feature_scoring_observation"]
    assert retained["source_frame_id"] == retained["measurements"]["metadata"]["frame_id"] == 1
    replay = recompute_final_verdict(exported, EvaluationRules.from_mapping(engine.configuration_snapshot()))
    assert replay["weighted_scores"] == pytest.approx(verdict.weighted_scores)
    assert event == original
