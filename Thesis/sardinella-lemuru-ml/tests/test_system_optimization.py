from dataclasses import replace

import cv2
import numpy as np
import pytest

from src.api.domain import (ANATOMICAL_REJECTION, Detection, FishLifecycle, InspectionState,
                            QualitySummary, TrackingConfig, is_lockable_verdict)
from src.api.grade_sources import grade_sources
from src.inference.head_integrity import apply_head_integrity
from src.inference.grading_engine import WeightedGradingEngine
from src.inference.model2_crop_recovery import recover_missing_parts
from src.inference.part_types import PartDetection
from src.inference.yolo_quality_model import YoloQualityModel
from test_experimental_segmentation_pipeline import PARENTS
from test_whole_fish_strategy import crop_scene


def head_observation():
    record = {
        'classification': 'confirmed_absent', 'grade_effect': 'reject', 'reliable_ownership': True,
        'mask_eligibility': {'eligible': True}, 'failed_rejection_gates': [],
        'summary': 'Owned native geometry indicates a severed anterior end.',
        'evidence': ['severed_end_confirmed'],
    }
    analysis = {'final_grade': 'Ungraded', 'feature_fusion': {'schema_version': 'feature_fusion_v1'}}
    return apply_head_integrity(analysis, None, record), analysis


def test_live_anatomical_rejection_counts_and_locks_without_a_fabricated_score():
    model = YoloQualityModel(None, device='cpu')
    state = InspectionState(TrackingConfig(line_position=.5))
    first = Detection(0, 'Fish', .92, (12., 15., 34., 34.), track_id=1, lifecycle=FishLifecycle.CONFIRMED)
    second = replace(first, bbox=(42., 15., 64., 34.))
    grade, analysis = head_observation()
    assert model._gate_live_anatomical_rejection(1, 1, 'a'*64, grade, analysis) is None
    assert analysis['verdict_reason_code'] == 'UG_ANATOMICAL_REJECTION_PENDING'
    assert grade_sources({'analysis': analysis})['original_ai_grade'] == 'Ungraded'
    state.process_detections([first], (100, 60), timestamp=1.)
    grade, analysis = head_observation()
    assert model._gate_live_anatomical_rejection(1, 2, 'a'*64, grade, analysis) is None
    grade, analysis = head_observation()
    assert model._gate_live_anatomical_rejection(1, 3, 'b'*64, grade, analysis) == 'Rejected'
    summary = QualitySummary(1, 'Rejected', None, analysis=analysis)
    assert is_lockable_verdict(summary, require_temporal_evidence=True)
    state.process_detections([second], (100, 60), timestamp=1.2, grades={1: summary})
    saved, = state.tracking.archive_history()
    assert saved['quality'] == 'Rejected' and saved['quality_confidence'] is None
    assert state.tracking.is_grade_locked(1)
    assert grade_sources(saved)['verdict_source'] == ANATOMICAL_REJECTION
    invalid = {**analysis, 'head_integrity': {**analysis['head_integrity'], 'reliable_ownership': False}}
    assert not is_lockable_verdict(replace(summary, analysis=invalid), require_temporal_evidence=True)


def test_positive_head_evidence_resets_pending_physical_rejection():
    model = YoloQualityModel(None, device='cpu')
    grade, analysis = head_observation()
    assert model._gate_live_anatomical_rejection(6, 1, 'a'*64, grade, analysis) is None
    assert model._gate_live_anatomical_rejection(
        6, 2, 'b'*64, 'Class A', {'head_integrity': {'classification': 'present'}}) == 'Class A'
    grade, analysis = head_observation()
    assert model._gate_live_anatomical_rejection(6, 3, 'c'*64, grade, analysis) is None


def test_native_crop_retry_budgets_repeat_attempts_without_suppressing_another_fish(monkeypatch):
    image, context, initial, associations = crop_scene(monkeypatch)
    context.frame_id = 20
    calls = []

    def infer(crop):
        calls.append(crop.shape)
        return [], []

    attempted = {1: 15}
    _, _, _, reports = recover_missing_parts(image, PARENTS, initial, associations, context, infer,
        recent_attempts=attempted, minimum_retry_gap=12, maximum_crops=1)
    assert reports[1]['reason'] == 'track_retry_cooldown'
    assert reports[2]['status'] == 'no_new_reliable_parts'
    assert len(calls) == 1 and attempted == {1: 15, 2: 20}


def test_retry_rejects_a_polygon_largely_outside_the_owned_fish(monkeypatch):
    image, context, initial, associations = crop_scene(monkeypatch)
    cv2.setNumThreads(1)

    def infer(_crop):
        # Native parent 1 is centered at y=60. Its crop includes 32 pixels of
        # synthetic padding, so this outline is above most owned fish pixels.
        candidate = PartDetection(0, 'Head_A', 'Head', 'Class A', .91, (45., 35., 105., 105.),
            ((46., 38.), (102., 39.), (101., 60.), (46., 60.)))
        return [candidate], [candidate]

    recovered, _, _, reports = recover_missing_parts(image, PARENTS, initial, associations, context, infer,
        selected_ids={1})
    assert recovered == initial
    assert reports[1]['rejected'][0]['reason'] == 'native_part_ownership_not_resolved'


def test_live_optional_measurement_deferral_preserves_anatomical_support():
    engine = WeightedGradingEngine()
    fish = np.full((110, 220, 3), 140, np.uint8)
    parts = [PartDetection.from_source_class(0, .84, (52, 24, 190, 89)),
             PartDetection.from_source_class(1, .87, (12, 21, 52, 78))]
    detailed = engine.evaluate(5, fish, parts, stabilize=False)
    sparse = engine.evaluate(5, fish, parts, stabilize=False, frame_quality={'optional_measurements_deferred': True})
    assert sparse.weighted_scores == detailed.weighted_scores
    assert sparse.final_grade == detailed.final_grade
    assert engine.last_feature_timings['color_processing_seconds'] == 0.
    assert engine.last_feature_timings['texture_processing_seconds'] == 0.
