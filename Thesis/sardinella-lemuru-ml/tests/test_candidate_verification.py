"""Identical labeled detector traces for the legacy and live verification paths."""

from statistics import median, quantiles
from time import perf_counter_ns
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.api.camera import CameraInspectionService
from src.api.domain import Detection, FishLifecycle, InspectionState, TrackingConfig, TrackingManager
from src.inference.candidate_verification import CandidateFishIdentities, CandidateVerificationConfig, candidate_evidence
from src.inference.part_types import PartDetection
from src.inference.preprocessing import CropBounds, crop_fish
from src.inference.track_identity import ConfirmedFishIdentities
from src.inference.yolo_fish_detector import FishDetection, YoloFishDetector
from src.inference.yolo_quality_model import FishQualityObservation, YoloQualityModel


SIZE = (140, 120)
CONVEYOR = TrackingConfig(line_position=.5)


def fish(x, native=1, y=20):
    return Detection(0, "Fish", .95, (x - 15, y, x + 15, y + 30), native)


def observation(track_id, quality=None, *, ready=False, parts=(), **metadata):
    return FishQualityObservation(track_id, quality, .9 if quality else None, parts, {}, {
        "model2_available": True,
        "verdict_status": "AUTO_GRADED" if quality else "NEEDS_REVIEW",
        "final_grade": quality or "Ungraded",
        "temporal_stability": {"ready": ready},
        "grading_config": {"final_verdict_threshold": .6},
        **metadata,
    })


class Replay:
    def __init__(self, *, baseline=False, config=CandidateVerificationConfig()):
        self.verifier = ConfirmedFishIdentities() if baseline else CandidateFishIdentities(config, CONVEYOR)
        self.counter = TrackingManager(CONVEYOR)

    def frame(self, timestamp, rows=()):
        detections = [row[0] for row in rows]
        grades = {}
        if isinstance(self.verifier, ConfirmedFishIdentities):
            view = self.verifier.update(detections, timestamp=timestamp)
            retained = None
        else:
            view = self.verifier.observe(detections, SIZE, minimum_confidence=.5, timestamp=timestamp)
            evidence = {detection.bbox: (parts, grade) for detection, parts, grade in rows}
            for item in view:
                parts, grade = evidence[item.bbox]
                self.verifier.corroborate(item.track_id, anatomical_regions=parts, verdict=bool(grade))
            view = self.verifier.publish(view)
            retained = self.verifier.retained_ids()
        evidence = {detection.bbox: grade for detection, _, grade in rows}
        for item in view:
            grade = evidence[item.bbox]
            if item.track_id is not None and grade:
                grades[item.track_id] = observation(item.track_id, grade, ready=True).summary()
        events = self.counter.update(view, SIZE, timestamp=timestamp, grades=grades, retained_track_ids=retained)
        return view, events


# Ground truth is declared per scripted physical object. One repeated native
# ID sequence belongs to the same fish and duplicate boxes share a specimen.
SCENARIOS = {
    "transient_non_fish": (0, [(0, [(fish(45), 0, None)]), (.1, [(fish(72), 0, None)]), (2.1, [])]),
    "persistent_non_fish": (0, [(i * .2, [(fish(42 + 4*i), 0, None)]) for i in range(18)] + [(5.2, [])]),
    "fast_fish": (1, [(0, [(fish(49), 2, None)]), (.05, [(fish(75), 2, None)]), (2, [])]),
    "damaged_fish": (1, [(i * .1, [(fish(x), 1, None)]) for i, x in enumerate((42, 72, 79))]),
    "rejected_fish": (1, [(0, [(fish(55), 0, None)]), (.1, [(fish(75), 0, "Rejected")])]),
    "occlusion_and_recross": (1, [(0, [(fish(54), 2, None)]), (.1, [(fish(79), 2, None)]),
                                  (.2, []), (.3, [(fish(79, 4), 2, None)]),
                                  (.4, [(fish(66, 4), 2, None)]), (.5, [(fish(78, 4), 2, None)])]),
    "duplicate_boxes": (1, [(i * .1, [(fish(x), 2, None), (fish(x + .3, 4), 2, None)])
                            for i, x in enumerate((48, 62, 78))]),
    "overlapping_fish": (2, [(i * .1, [(fish(x), 2, None), (fish(x - 7, 4, y=28), 2, None)])
                              for i, x in enumerate((50, 66, 83))]),
}


def compare_replay(baseline, repeats=1):
    samples = []
    counts = dict(false_positives=0, true_fish=0, duplicates=0, ungraded=0)
    for _ in range(repeats):
        for truth, timeline in SCENARIOS.values():
            replay = Replay(baseline=baseline)
            for timestamp, rows in timeline:
                started = perf_counter_ns()
                replay.frame(timestamp, rows)
                samples.append((perf_counter_ns() - started) / 1_000)
            events = replay.counter.archive_history()
            if truth == 0:
                counts["false_positives"] += len(events)
            else:
                # The two adjacent specimens have different top edges in the
                # fixture even when their rectangular detections overlap.
                matched = {event["bbox"][1] if truth == 2 else 0 for event in events}
                counts["true_fish"] += len(matched)
                counts["duplicates"] += len(events) - len(matched)
            counts["ungraded"] += replay.counter.quality_counters()["Ungraded"]
    return {name: value // repeats for name, value in counts.items()}, (
        round(median(samples), 2), round(quantiles(samples, n=100)[94], 2))


def test_identical_detection_trace_accuracy_and_tracking_time():
    prior, prior_us = compare_replay(True, repeats=60)
    current, current_us = compare_replay(False, repeats=60)
    print(f"Legacy {prior}, p50/p95 us {prior_us}; verification {current}, p50/p95 us {current_us}")
    assert prior == dict(false_positives=2, true_fish=7, duplicates=2, ungraded=10)
    assert current == dict(false_positives=0, true_fish=7, duplicates=0, ungraded=6)


def test_loss_states_and_discard_logs_remain_separate():
    replay = Replay()
    candidates, _ = replay.frame(0, [(fish(48), 0, None)])
    assert candidates[0].lifecycle == FishLifecycle.CANDIDATE
    assert candidates[0].to_dict()["track_id"] is None
    assert replay.counter.active_tracks() == []
    replay.frame(.1, [(fish(77), 0, None)])
    replay.frame(2, [])
    assert replay.verifier.diagnostics()["suppressed_transient_detections"] == 1
    replay.frame(2.1, [(fish(52, 2), 2, None)])
    _, events = replay.frame(2.2, [(fish(77, 2), 0, None)])
    assert len(events) == 1
    replay.frame(2.3, [])
    assert replay.counter.active_tracks()[0]["lifecycle"] == FishLifecycle.TEMPORARILY_LOST
    replay.frame(4, [])
    assert replay.counter.quality_counters()["Ungraded"] == 1
    assert len(replay.counter.archive_history()) == 1
    assert [row["lifecycle"] for row in replay.verifier.diagnostics()["recent_terminal_states"]] == [
        FishLifecycle.DISCARDED, FishLifecycle.FINALIZED,
    ]


def test_directional_roi_exit_can_promote_incomplete_fish():
    replay = Replay(config=CandidateVerificationConfig(roi=(.2, .1, .65, .9)))
    replay.frame(0, [(fish(12), 2, None)])
    replay.frame(.1, [(fish(55), 1, None)])
    _, events = replay.frame(.18, [(fish(95), 0, None)])
    assert len(events) == 1
    assert events[0].analysis["track_stability"]["confirmation_reason"] == "observed_downstream_exit_with_fish_evidence"


def test_forward_motion_into_frame_edge_can_complete_verification_before_disappearance():
    replay = Replay(config=CandidateVerificationConfig(evidence_frames=2))
    replay.frame(0, [(fish(92), 1, None)])
    _, events = replay.frame(.04, [(fish(125), 0, None)])
    assert replay.counter.active_tracks()[0]["lifecycle"] == FishLifecycle.CONFIRMED
    assert events == []  # This trajectory started downstream of the count line.


@pytest.mark.parametrize("grade", ["Class A", "Class B", "Class C", "Rejected"])
def test_early_verdict_requires_canonical_temporal_and_grade_gates(grade):
    item = fish(40)
    bounds = CropBounds(0, 0, 100, 100)
    result = observation(1, grade)
    kwargs = dict(overlapping=False, minimum_part_confidence=.65)
    assert not candidate_evidence(item, result, bounds, 1, **kwargs).get("verdict")
    assert not candidate_evidence(item, observation(1, grade, ready=True, verdict_status="NEEDS_REVIEW"),
                                  bounds, 1, **kwargs).get("verdict")
    assert candidate_evidence(item, observation(1, grade, ready=True), bounds, 1, **kwargs)["verdict"]


@pytest.mark.parametrize("inference_mode", ["crop", "full_frame"])
def test_live_pipeline_withholds_candidate_then_counts_and_updates_ungraded_fish(tmp_path, monkeypatch, inference_mode):
    verifier_config = CandidateVerificationConfig()
    state = InspectionState(CONVEYOR)
    detector = YoloFishDetector(None, device="cpu", candidate_config=verifier_config, conveyor=CONVEYOR)
    frames = iter([(0, fish(66)), (.1, fish(74)), (2, None),
                   (2.1, fish(51, 2)), (2.2, fish(59, 2)), (2.3, fish(72, 2)), (2.4, fish(83, 2))])
    clock = []

    def detect(_frame, _threshold):
        when, detection = next(frames)
        clock[:] = [when]
        if detection is None:
            return []
        return [FishDetection(detection.bbox, detection.confidence)]

    monkeypatch.setattr(detector, "_detect", detect)
    detector._tracker = SimpleNamespace(update=lambda _data, _frame: [])
    # The first native association may be missing. Current raw boxes still
    # need to enter verification and gather early Model 2 evidence.
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    body = PartDetection(4, "Body_B", "Body", "Class B", .95, (7, 8, 22, 21))
    sampled = []

    def predict_parts(_crop, track_id, **kwargs):
        sampled.append((track_id, kwargs["frame_id"]))
        return (observation(track_id, "Class B", ready=True) if clock[0] == 2.4 else
                observation(track_id, parts=(body,) if clock[0] >= 2.1 else ()))

    monkeypatch.setattr(quality, "predict", predict_parts)
    def predict_full(frame, parents, *, frame_id, grade_track_ids, **kwargs):
        results = {}
        for parent in parents:
            if parent.track_id in grade_track_ids:
                crop, bounds = crop_fish(frame, parent.bbox, padding=0)
                results[parent.track_id] = predict_parts(crop, parent.track_id, frame_id=frame_id), bounds
        return results

    monkeypatch.setattr(quality, "predict_full_frame", predict_full)
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1, quality_roi_padding=0,
                                      quality_inference_mode=inference_mode, segmentation_backend="geometry_only",
                                      camera_profile_path=tmp_path / "camera.yaml")
    changes = []
    state.tracking.add_event_listener(lambda action, event: changes.append((action, event)))
    image = np.zeros((SIZE[1], SIZE[0], 3), dtype=np.uint8)
    for when in (0, .1, 2, 2.1, 2.2):
        service.process_frame(image, cv2, captured_at=when)
    assert changes == []
    assert state.snapshot()["active_tracks"] == []
    assert service.runtime_diagnostics()["fish_verification"]["suppressed_transient_detections"] == 1
    service.process_frame(image, cv2, captured_at=2.3)
    assert state.tracking.quality_counters()["Ungraded"] == 1
    service.process_frame(image, cv2, captured_at=2.4)
    assert state.tracking.quality_counters()["Class B"] == 1
    assert state.tracking.quality_counters()["Ungraded"] == 0
    assert [action for action, _ in changes].count("created") == 1
    assert {identity for identity, _ in sampled} == {1, 2}
    assert state.tracking.is_grade_locked(2)


def test_segmentation_verification_requires_current_unambiguous_owned_pixels():
    bounds = CropBounds(0, 0, 100, 100)
    item = fish(40)
    metadata = {"frame_id": 10, "parent_track_id": 1, "feature_pixels_reliable": True,
                "native_pixels_modified": False, "ownership_validated": True,
                "validation_provenance": {"review": "fixture"}}
    kwargs = dict(overlapping=False, minimum_part_confidence=.65)
    result = observation(1, whole_fish_feature_measurements={"mask_metadata": metadata})
    assert candidate_evidence(item, result, bounds, 10, **kwargs)["reviewed_mask"]
    assert not candidate_evidence(item, result, bounds, 11, **kwargs)["owned_mask"]
    metadata["shared_pixels_excluded"] = 25
    assert not candidate_evidence(item, result, bounds, 10, **kwargs)["reviewed_mask"]
