"""Lifecycle grade stability across live state, persistence, and exports."""

import csv
from dataclasses import replace
from io import BytesIO, StringIO
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from openpyxl import load_workbook

from src.api.camera import CameraInspectionService
from src.api.database import InspectionDatabase, InspectionSessionContext
from src.api.domain import Detection, FishLifecycle, InspectionState, QualitySummary, TrackState, TrackingConfig, TrackingManager
from src.api.export import make_csv, make_xlsx
from src.api.grade_sources import grade_sources
from src.api.saved_analytics import final_grade
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.body_width import BodyWidthConfig
from src.inference.inspection_results import normalize_inspection_result
from src.inference.part_types import PartDetection
from src.inference.yolo_quality_model import YoloQualityModel
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES


GRADES = ("Class A", "Class B", "Class C", "Rejected")
FRAME_SIZE = (100, 60)


def fish(track_id=1, x=30):
    return Detection(0, "Fish", .95, (x - 10, 10, x + 10, 40), track_id)


def summary(grade, track_id=1, confidence=.9):
    valid = grade in GRADES
    return QualitySummary(track_id, grade, confidence if valid else None,
        quality_votes={grade: confidence} if valid else {}, analysis={
            "final_grade": grade or "Ungraded", "final_score": confidence if valid else None,
            "verdict_status": "AUTO_GRADED" if valid else "NEEDS_REVIEW",
            "feature_fusion": {"schema_version": "feature_fusion_v1", "final_grade": grade or "Ungraded"},
        })


def update(tracker, grade, *, x=30, when=0, track_id=1):
    return tracker.update([fish(track_id, x)], FRAME_SIZE, timestamp=when,
                          grades={track_id: summary(grade, track_id)})


@pytest.mark.parametrize("grade", GRADES)
@pytest.mark.parametrize("delayed", [False, True])
def test_confirmed_verdict_creates_one_record_without_motion(tmp_path, grade, delayed):
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    database = InspectionDatabase(tmp_path / "upstream.sqlite3")
    sessions = InspectionSessionContext(database)
    sid = sessions.start({})
    changes = []
    tracker.add_event_listener(sessions.record_event)
    tracker.add_event_listener(lambda action, row: changes.append(action))
    item = replace(fish(), lifecycle=FishLifecycle.CONFIRMED)
    verdict = summary(grade)
    verdict.analysis["temporal_stability"] = {"ready": False}
    assert not tracker.update([item], FRAME_SIZE, timestamp=0, grades={1: verdict})
    assert not tracker.accept_evidence(verdict)
    assert not tracker.history() and not database.events(session_id=sid)
    verdict.analysis["temporal_stability"] = {"ready": True}
    if delayed:
        assert tracker.accept_evidence(verdict, decision_timestamp=.1)
    else:
        assert len(tracker.update([item], FRAME_SIZE, timestamp=.1, grades={1: verdict})) == 1
    saved, = database.events(session_id=sid)
    assert saved["analysis"]["inspection_trigger"] == "final_verdict"
    assert saved["quality"] == grade and saved["fish_number"] == 1
    assert not tracker.accept_evidence(verdict)
    for i, x in enumerate((30, 40, 60, 70), 2):
        assert not tracker.update([fish(x=x)], FRAME_SIZE, timestamp=i / 10, grades={1: verdict})
    active, = tracker.active_tracks()
    assert active["current_center"][0] == 70 and active["lifecycle"] == "Finalized"
    assert active["fish_label"] == "Fish #1" and active["grade_locked"]
    assert changes == ["created"] and database.events(session_id=sid) == [saved]
    assert tracker.counters()["total"] == tracker.quality_counters()[grade] == 1


@pytest.mark.parametrize("initial", GRADES)
@pytest.mark.parametrize("later", (*GRADES, "Ungraded", None))
def test_first_valid_grade_and_its_confidence_evidence_are_permanent(initial, later):
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    update(tracker, initial)
    update(tracker, later, x=60, when=.1)
    update(tracker, later, x=70, when=.2)
    active = tracker.active_tracks()[0]
    event = tracker.history()[0]
    assert active["grade_locked"] and tracker.is_grade_locked(1)
    for row in (active, event):
        assert row["quality"] == row["analysis"]["final_grade"] == initial
        assert row["quality_confidence"] == .9
        assert grade_sources(row)["display_grade"] == final_grade(row) == initial
    assert tracker.counters()["total"] == tracker.quality_counters()[initial] == 1
    assert sum(tracker.quality_counters().values()) == 1


@pytest.mark.parametrize("grade", GRADES)
def test_ungraded_count_promotes_once_without_duplicate_records(grade):
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    changes = []
    tracker.add_event_listener(lambda action, event: changes.append((action, event)))
    update(tracker, None)
    update(tracker, "Ungraded", x=60, when=.1)
    update(tracker, "Ungraded", x=65, when=.2)
    assert not tracker.is_grade_locked(1)
    assert tracker.quality_counters()["Ungraded"] == 1
    original = tracker.history()[0]
    update(tracker, grade, x=70, when=.3)
    notifications_at_lock = len(changes)
    for index, candidate in enumerate((*GRADES, None, "Ungraded"), 4):
        update(tracker, candidate, x=60, when=index / 10)
    assert len(changes) == notifications_at_lock
    assert [action for action, _ in changes].count("created") == 1
    assert tracker.counters()["total"] == tracker.quality_counters()[grade] == 1
    assert tracker.quality_counters()["Ungraded"] == 0
    assert len(tracker.history()) == len(tracker.archive_history()) == 1
    assert tracker.history()[0]["timestamp"] == original["timestamp"]
    assert tracker.history()[0]["analysis"]["conveyor_timing"] == original["analysis"]["conveyor_timing"]


@pytest.mark.parametrize("counted", [False, True])
@pytest.mark.parametrize("reset_active", [False, True])
def test_lock_survives_live_expiry_and_reassociation(counted, reset_active):
    tracker = TrackingManager(TrackingConfig(line_position=.5, track_timeout=1))
    update(tracker, "Class B")
    if counted:
        update(tracker, "Class C", x=60, when=.1)
    if reset_active:
        tracker.reset_active_tracks()
    else:
        tracker.update([], FRAME_SIZE, timestamp=2)
    assert tracker.active_tracks() == []
    update(tracker, "Rejected", x=30, when=2.1)
    assert tracker.active_tracks()[0]["quality"] == "Class B"
    update(tracker, "Class A", x=60, when=2.2)
    assert tracker.counters()["total"] == tracker.quality_counters()["Class B"] == 1


def test_different_ids_lock_independently_and_new_session_clears_locks():
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    for identity, grade in enumerate(GRADES, 1):
        update(tracker, grade, track_id=identity)
        update(tracker, "Ungraded", track_id=identity, x=60, when=.1)
    assert tracker.counters()["total"] == 4
    assert all(tracker.quality_counters()[grade] == 1 for grade in GRADES)
    tracker.reset_session()
    assert all(not tracker.is_grade_locked(identity) for identity in range(1, 5))
    update(tracker, "Rejected")
    update(tracker, "Class A", x=60, when=.1)
    assert tracker.counters()["total"] == tracker.quality_counters()["Rejected"] == 1


@pytest.mark.parametrize("bad", [
    summary("Class A", confidence=float("nan")),
    summary("Class A", confidence=float("inf")),
    summary("Class A", confidence=-.1), summary("Class A", confidence=1.1),
    summary("Class A", confidence=None), summary("Class A", confidence=True),
    replace(summary("Class A"), analysis={"verdict_status": "NEEDS_REVIEW"}),
    replace(summary("Class A"), analysis={"final_grade": "Ungraded"}),
    replace(summary("Class A", confidence=.4), analysis={"grading_config": {"final_verdict_threshold": .5}}),
])
def test_invalid_or_provisional_predictions_cannot_lock(bad):
    track = TrackState.from_detection(fish(), 0)
    track.set_grade(bad)
    assert not track.grade_locked
    assert track.quality is None
    track.set_grade(summary("Class C"))
    assert track.grade_locked and track.quality == "Class C"


def test_grade_from_another_id_is_rejected_even_after_lock():
    track = TrackState.from_detection(fish(), 0, summary("Class A"))
    with pytest.raises(ValueError, match="same Model 1 track ID"):
        track.set_grade(summary("Rejected", track_id=2))
    assert track.quality == "Class A"


def test_lock_uses_supplied_confidence_threshold_without_inventing_a_stricter_one():
    track = TrackState.from_detection(fish(), 0)
    candidate = summary("Class B", confidence=.4)
    candidate.analysis["grading_config"] = {"final_verdict_threshold": .3}
    track.set_grade(candidate)
    assert track.grade_locked and track.quality == "Class B"


def test_lock_owns_a_snapshot_of_nested_model_evidence():
    original = summary("Class A")
    tracker = TrackingManager()
    tracker.update([fish()], FRAME_SIZE, timestamp=0, grades={1: original})
    original.analysis["feature_fusion"]["final_grade"] = "Rejected"
    tracker.update([], FRAME_SIZE, timestamp=3)
    update(tracker, "Class B", when=3.1)
    assert final_grade(tracker.active_tracks()[0]) == "Class A"


def test_duplicate_detections_and_repeated_crossings_count_once():
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    for frame, x in enumerate((30, 60, 30, 60, 30, 60)):
        tracker.update([fish(x=x), replace(fish(x=x), confidence=.6)], FRAME_SIZE,
            timestamp=frame / 10, grades={1: summary("Class A" if frame == 0 else "Rejected")})
    assert tracker.counters()["total"] == tracker.quality_counters()["Class A"] == 1
    assert len(tracker.archive_history()) == 1


def test_late_completion_preserves_manual_review_and_saved_count_metadata():
    tracker = TrackingManager(TrackingConfig(line_position=.5))
    update(tracker, "Ungraded")
    update(tracker, "Ungraded", x=60, when=.1)
    tracker.apply_manual_review(1, "Class B", reviewer="operator")
    tracker.update_event_analysis(1, {"best_frame": {"frame_id": 12}, "structural_evidence": {"reviewed": True}})
    update(tracker, "Class A", x=70, when=.2)
    update(tracker, "Rejected", x=70, when=.3)
    event = tracker.archive_history()[0]
    assert event["quality"] == "Class A" and event["manual_grade"] == "Class B"
    assert event["manual_override"] and event["reviewer"] == "operator"
    assert event["analysis"]["best_frame"] == {"frame_id": 12}
    assert event["analysis"]["structural_evidence"] == {"reviewed": True}
    assert tracker.counters()["total"] == tracker.quality_counters()["Class A"] == 1


def test_existing_support_margin_and_part_gates_run_before_lock(monkeypatch):
    monkeypatch.setenv("FISH_WEIGHTED_SUPPORT", "0")
    engine = WeightedGradingEngine(GradingConfig(final_verdict_threshold=.8,
        minimum_grade_margin=.1, image_diagnostics_enabled=False))
    track = TrackState.from_detection(fish(), 0)
    crop = np.full((40, 64, 3), 100, np.uint8)
    boxes = ((18, 6, 46, 33), (2, 8, 18, 30), (46, 9, 60, 28))
    def parts(start, confidence):
        return [PartDetection.from_source_class(start + index, confidence, box)
                for index, box in enumerate(boxes)]
    for candidates in (parts(0, .6), parts(0, .9) + parts(3, .85), parts(0, .95)[1:]):
        verdict = engine.evaluate(1, crop, candidates, stabilize=False)
        assert verdict.final_grade is None
        track.set_grade(QualitySummary(1, verdict.final_grade, verdict.final_score, analysis=verdict.to_dict()))
        assert not track.grade_locked
    verdict = engine.evaluate(1, crop, parts(0, .95), stabilize=False)
    track.set_grade(QualitySummary(1, verdict.final_grade, verdict.final_score, analysis=verdict.to_dict()))
    assert track.grade_locked and track.quality == "Class A"


def test_export_measurement_repair_cannot_reopen_locked_decision(monkeypatch):
    monkeypatch.setenv("FISH_WEIGHTED_SUPPORT", "0")
    config = BodyWidthConfig(scoring_enabled=True, calibration_validated=True,
        calibration_id="synthetic-lock-regression", validation_sample_count=30,
        normal_reference_min=.1, normal_reference_max=.2, extreme_reference=.4)
    boxes = ((60, 24, 160, 96), (25, 40, 45, 80), (180, 40, 210, 80))
    parts = [PartDetection.from_source_class(start + index, confidence, box)
        for start, confidence in ((3, .54), (6, .46)) for index, box in enumerate(boxes)]
    analysis = {
        "final_grade": "Class B", "final_score": .54,
        "grade_lock": {"locked": True, "track_id": 1, "grade": "Class B"},
        "weighted_scores": {"Class A": 0, "Class B": .54, "Class C": .46, "Rejected": 0},
        "quality_inference": {"mode": "crop"},
        "part_results": {region: {"present": True, "grade_evidence": {"Class B": .54, "Class C": .46}}
                         for region in ("Body", "Head", "Tail")},
    }
    event = {"track_id": 1, "bbox": [20, 10, 220, 110], "quality": "Class B", "detector_confidence": .95,
             "quality_confidence": .54, "parts": [{**part.to_dict(), "coordinate_space": "original_frame"} for part in parts],
             "analysis": analysis}
    normalized = normalize_inspection_result(event, frame_shape=(120, 240), body_width_config=config)
    assert normalized["quality"] == normalized["analysis"]["final_grade"] == "Class B"
    assert normalized["analysis"]["geometric_support"]["final_grade"] == "Class B"
    assert not normalized["analysis"]["geometric_support"]["contribution_applied"]
    unlocked = {**event, "analysis": {key: value for key, value in analysis.items() if key != "grade_lock"}}
    assert normalize_inspection_result(unlocked, frame_shape=(120, 240), body_width_config=config)["quality"] == "Class C"


def test_evicted_ungraded_event_still_completes_same_persisted_identity(tmp_path, monkeypatch):
    monkeypatch.setattr("src.api.domain.SESSION_ARCHIVE_LIMIT", 1)
    tracker = TrackingManager(TrackingConfig(line_position=.5, history_limit=1))
    database = InspectionDatabase(tmp_path / "locking.sqlite3")
    sessions = InspectionSessionContext(database)
    sessions.start({})
    tracker.add_event_listener(sessions.record_event)
    for identity in (1, 2):
        update(tracker, "Ungraded", track_id=identity)
        update(tracker, "Ungraded", track_id=identity, x=60, when=.1)
    assert [event["track_id"] for event in tracker.archive_history()] == [2]
    tracker.update([], FRAME_SIZE, timestamp=3)
    update(tracker, "Class C", when=3.1)
    update(tracker, "Class A", x=60, when=3.2)
    assert tracker.counters()["total"] == 2
    assert tracker.quality_counters()["Class C"] == tracker.quality_counters()["Ungraded"] == 1
    saved = database.events()
    assert len(saved) == 2
    assert next(row for row in saved if row["track_id"] == 1)["quality"] == "Class C"


@pytest.mark.parametrize("grade", GRADES)
def test_dashboard_saved_history_csv_and_excel_share_locked_grade(tmp_path, grade):
    state = InspectionState(TrackingConfig(line_position=.5))
    database = InspectionDatabase(tmp_path / "history.sqlite3")
    sessions = InspectionSessionContext(database)
    sessions.start({})
    state.tracking.add_event_listener(sessions.record_event)
    update(state.tracking, grade)
    update(state.tracking, "Rejected" if grade != "Rejected" else "Class A", x=60, when=.1)
    update(state.tracking, "Ungraded", x=70, when=.2)
    snapshot = state.snapshot()
    assert snapshot["current_detection"]["quality"] == snapshot["latest_event"]["quality"] == grade
    assert snapshot["quality_counters"][grade] == 1
    rows = database.events()
    assert len(rows) == 1 and rows[0]["quality"] == grade
    analytics = database.analytics_sync(granularity="day", timezone_name="UTC")
    assert analytics["total_inspected"] == 1
    assert analytics["latest_inspections"][0]["final_grade"] == grade
    fields = ("fish_id", "grade")
    exported = list(csv.DictReader(StringIO(make_csv(rows, fields).decode("utf-8-sig"))))
    assert len(exported) == 1 and exported[0]["AI Final Grade"] == grade
    workbook = load_workbook(BytesIO(make_xlsx(rows, fields, {"Total Fish": 1})), data_only=True)
    sheet = workbook["Fish Inspections"]
    assert sheet.max_row == 2 and sheet.cell(2, 2).value == grade


def test_live_overlay_reads_locked_grade_instead_of_latest_prediction(tmp_path, monkeypatch):
    state = InspectionState()
    update(state.tracking, "Class A")
    update(state.tracking, "Rejected", when=.1)
    service = CameraInspectionService(state, SimpleNamespace(weights_path=None),
        camera_profile_path=tmp_path / "camera.yaml")
    service._track_grades[1] = summary("Rejected")
    labels = []
    monkeypatch.setattr("src.api.camera._draw_readable_label",
        lambda image, text, x, y, color, cv, occupied=None: labels.append(text))
    service._annotate(np.zeros((60, 100, 3), np.uint8), [fish()], cv2)
    assert any("Fish #1" in text and "Class A" in text for text in labels)
    assert all("Analyzing" not in text for text in labels)
    assert all("Rejected" not in text for text in labels)


@pytest.mark.parametrize("mode", ["crop", "full_frame"])
def test_live_yolo_ungraded_at_count_line_keeps_evaluating_until_valid(tmp_path, mode, monkeypatch):
    monkeypatch.setenv("LEMURU_DEBUG_INFERENCE", "false")
    monkeypatch.setenv("LEMURU_RUNTIME_DIAGNOSTICS", "false")

    class Backend:
        calls = 0
        names = dict(SOURCE_CLASSES)
        task = "detect"

        def predict(self, **kwargs):
            self.calls += 1
            # Missing Head fails validation for the first two observations.
            left = 20 if mode == "full_frame" else 0
            top = 10 if mode == "full_frame" else 0
            boxes = [SimpleNamespace(cls=np.array([0]), conf=np.array([.9]),
                                     xyxy=np.array([[left + 5, top + 2, left + 15, top + 25]]))]
            if self.calls >= 3:
                boxes.append(SimpleNamespace(cls=np.array([1]), conf=np.array([.9]),
                    xyxy=np.array([[left, top + 3, left + 5, top + 23]])))
            return [SimpleNamespace(names=self.names, boxes=boxes)]

    backend = Backend()
    path = tmp_path / "fake.pt"
    path.touch()
    engine = WeightedGradingEngine(GradingConfig(grading_mode="tail_optional_v1",
        minimum_track_observations=2, image_diagnostics_enabled=False))
    quality = YoloQualityModel(path, device="cpu", model_factory=lambda _: backend, grading_engine=engine)
    assert quality.load(), quality.error
    state = InspectionState(TrackingConfig(line_position=.5))
    detector = SimpleNamespace(model=object(), weights_path=None, predict=lambda _: [fish()])
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
        quality_inference_mode=mode, camera_profile_path=tmp_path / "camera.yaml")
    frame = np.full((60, 100, 3), 100, np.uint8)
    service.process_frame(frame, cv2)
    # Count the still-Ungraded identity, then return it before the line. It
    # must remain eligible on subsequent scheduled real Model 2 observations.
    state.tracking.update([fish(x=60)], FRAME_SIZE)
    assert state.tracking.is_counted(1) and not state.tracking.is_grade_locked(1)
    for _ in range(4):
        service.process_frame(frame, cv2)
    assert backend.calls == 4
    assert state.tracking.is_grade_locked(1)
    assert state.tracking.history()[0]["quality"] == "Class A"
    assert state.tracking.counters()["total"] == state.tracking.quality_counters()["Class A"] == 1
    assert len(state.tracking.archive_history()) == 1
    service.process_frame(frame, cv2)
    assert backend.calls == 4  # counted and locked now closes Model 2 work

