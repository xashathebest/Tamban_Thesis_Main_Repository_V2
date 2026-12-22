from dataclasses import replace
from io import BytesIO, StringIO
from types import SimpleNamespace
import csv
import json
from zipfile import ZipFile

import cv2
import numpy as np
from openpyxl import load_workbook
import pytest

from src.api.camera import CameraInspectionService
from src.api.database import InspectionDatabase
from src.api.domain import FishLifecycle, InspectionState, MODEL1_DIRECT_REJECTION, MODEL2_FEATURE_GRADING
from src.api.export import make_csv, make_xlsx
from src.api.image_analysis import StillImageAnalyzer, VideoUploadAnalyzer
from src.api.research_export import build_research_zip
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.part_types import PartDetection
from src.inference.preprocessing import crop_fish
from src.inference.yolo_fish_detector import FishDetection, YoloFishDetector
from src.inference.yolo_quality_model import YoloQualityModel
from test_candidate_verification import CONVEYOR, SIZE, observation, fish


def detector_fixture(monkeypatch, inputs, *, verify_by_mask=False, reject_confidence=.85, reject_observations=3):
    config = CandidateVerificationConfig(reject_confidence=reject_confidence, reject_observations=reject_observations)
    detector = YoloFishDetector(None, device="cpu", candidate_config=config, conveyor=CONVEYOR)
    detector.class_names = ("Fish", "Rejected")
    raw = iter(inputs)
    monkeypatch.setattr(detector, "_detect", lambda frame, threshold: [
        FishDetection(item.bbox, item.confidence, source_class_id=int(item.model1_label == "Rejected")) for item in next(raw)
    ])
    detector._tracker = SimpleNamespace(update=lambda batch, _frame: [
        [*bbox, index + 100, float(batch.conf[index]), 0, index] for index, bbox in enumerate(batch.xyxy)
    ])
    if verify_by_mask:
        verifier = detector.candidate_verification
        observe = verifier.observe

        def observe_with_reviewed_mask(*args, **kwargs):
            detections = observe(*args, **kwargs)
            for item in detections:
                verifier.corroborate(item.track_id, reviewed_mask=True)
            return detections

        monkeypatch.setattr(verifier, "observe", observe_with_reviewed_mask)
    return detector


def labeled(x, label="Rejected", confidence=.91):
    return replace(fish(x), confidence=confidence, model1_label=label)


def run_frame(service, when, image=None):
    if image is None:
        image = np.zeros((SIZE[1], SIZE[0], 3), dtype=np.uint8)
    service.process_frame(image, cv2, captured_at=when)


def test_verified_rejection_counts_once_and_locks_without_model2(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(x)] for x in (42, 53, 64)] +
                                [[labeled(x, "Fish")] for x in (74, 63, 83)],
                                verify_by_mask=True)
    state = InspectionState(CONVEYOR)
    service = CameraInspectionService(state, detector, camera_profile_path=tmp_path / "camera.yaml",
                                      segmentation_backend="geometry_only")
    run_frame(service, 0)
    run_frame(service, .1)
    assert not state.tracking.is_grade_locked(1)
    run_frame(service, .2)
    assert state.tracking.is_grade_locked(1)
    assert state.tracking.counters()["total"] == 1
    assert state.tracking.latest_event()["analysis"]["inspection_trigger"] == "final_verdict"
    for timestamp in (.3, .4, .5):
        run_frame(service, timestamp)
    assert state.tracking.counters()["total"] == state.tracking.quality_counters()["Rejected"] == 1
    assert state.tracking.is_grade_locked(1)
    event, = state.tracking.archive_history()
    assert event["quality"] == "Rejected"
    assert event["parts"] == []
    assert event["analysis"]["verdict_source"] == MODEL1_DIRECT_REJECTION
    assert event["analysis"]["model1_direct_rejection"]["observations"] == 3
    assert "weighted_scores" not in event["analysis"]
    fields = ["grade", "verdict_source", "feature_model2_used"]
    csv_row, = csv.DictReader(StringIO(make_csv([event], fields).decode("utf-8-sig")))
    assert csv_row == {"AI Final Grade": "Rejected", "Final Verdict Source": MODEL1_DIRECT_REJECTION,
                       "Model 2: Used for grading": "No"}
    workbook = load_workbook(BytesIO(make_xlsx([event], fields, {})))
    assert any(MODEL1_DIRECT_REJECTION in row for sheet in workbook for row in sheet.values)
    with build_research_zip([event], root=tmp_path, database=tmp_path / "uncreated.sqlite3",
                            media_root=tmp_path / "media") as stream, ZipFile(stream) as archive:
        decision_path, = [name for name in archive.namelist() if name.endswith("/grading_decision.json")]
        decision = json.loads(archive.read(decision_path))
        assert decision["verdict_source"] == MODEL1_DIRECT_REJECTION
        assert decision["model1_direct_rejection"]["threshold"] == .85
        summary, = csv.DictReader(StringIO(archive.read("summary/fish.csv").decode("utf-8-sig")))
        assert summary["verdict_source"] == MODEL1_DIRECT_REJECTION


def test_high_confidence_rejected_false_positive_never_enters_history(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(x)] for x in (42, 56, 75)] + [[]])
    state = InspectionState(CONVEYOR)
    service = CameraInspectionService(state, detector, camera_profile_path=tmp_path / "camera.yaml",
                                      segmentation_backend="geometry_only")
    labels = []
    monkeypatch.setattr("src.api.camera._draw_readable_label", lambda _, text, *args: labels.append(text))
    for timestamp in (0, .1, .2, 2.):
        run_frame(service, timestamp)
    assert "Rejected (verifying fish)" in labels
    assert state.tracking.archive_history() == []
    assert state.tracking.quality_counters()["Rejected"] == 0
    assert detector.candidate_verification.diagnostics()["suppressed_transient_detections"] == 1


def test_one_model1_rejected_detection_locks_live_fish_without_calling_model2(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(42, confidence=.63)],
                                              [labeled(56, "Fish")], [labeled(75, "Fish")]],
                                reject_confidence=0, reject_observations=1)
    state = InspectionState(CONVEYOR)
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    calls = []
    monkeypatch.setattr(quality, "predict", lambda *_args, **kwargs: calls.append(kwargs))
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
                                      quality_inference_mode="crop", segmentation_backend="geometry_only",
                                      camera_profile_path=tmp_path / "camera.yaml")
    image = np.full((SIZE[1], SIZE[0], 3), 25, dtype=np.uint8)
    cv2.ellipse(image, (42, 35), (12, 5), 0, 0, 360, (130, 170, 215), cv2.FILLED)
    run_frame(service, 0, image)
    assert state.tracking.locked_grade(1) == "Rejected"
    run_frame(service, .1)
    run_frame(service, .2)
    assert not calls
    row, = state.tracking.archive_history()
    assert row["quality"] == "Rejected"
    evidence = row["analysis"]["model1_direct_rejection"]
    assert evidence["observations"] == 1 and evidence["threshold"] == .5


def test_rejection_with_isolated_foreground_and_no_part_model(tmp_path, monkeypatch):
    positions = (42, 56, 75)
    detector = detector_fixture(monkeypatch, [[labeled(x)] for x in positions])
    state = InspectionState(CONVEYOR)
    service = CameraInspectionService(state, detector, camera_profile_path=tmp_path / "camera.yaml",
                                      segmentation_backend="geometry_only")
    for index, x in enumerate(positions):
        image = np.full((SIZE[1], SIZE[0], 3), 25, dtype=np.uint8)
        cv2.ellipse(image, (x, 35), (12, 5), 0, 0, 360, (130, 170, 215), cv2.FILLED)
        run_frame(service, index * .1, image)
    row, = state.tracking.archive_history()
    assert row["quality"] == "Rejected" and row["parts"] == []
    assert row["analysis"]["model1_direct_rejection"]["foreground_verification"]["frame_id"] == 3


@pytest.mark.parametrize(("threshold", "observations"), [(None, 1), (.95, 1), (.85, 4)])
def test_tentative_model1_rejection_keeps_model2_grade(tmp_path, monkeypatch, threshold, observations):
    detector = detector_fixture(monkeypatch, [[labeled(x)] for x in (42, 56, 75)],
                                reject_confidence=threshold, reject_observations=observations)
    state = InspectionState(CONVEYOR)
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    monkeypatch.setattr(quality, "predict", lambda _crop, track_id, **_kwargs:
                        observation(track_id, "Class B", ready=True))
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
                                      segmentation_backend="geometry_only",
                                      camera_profile_path=tmp_path / "camera.yaml")
    for when in (0., .1, .2):
        run_frame(service, when)

    row, = state.tracking.archive_history()
    assert row["quality"] == "Class B"
    assert row["analysis"]["verdict_source"] == MODEL2_FEATURE_GRADING
    assert row["analysis"]["model1_detection"]["predicted_label"] == "Rejected"


def test_model2_can_corroborate_model1_rejection_after_foreground_fails(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(x)] for x in (42, 56, 75)], reject_observations=1)
    state = InspectionState(CONVEYOR)
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    monkeypatch.setattr("src.api.camera.rejection_foreground", lambda *_args, **_kwargs: None)
    part = PartDetection(4, "Body_C", "Body", "Class C", .94, (7, 7, 23, 23))
    monkeypatch.setattr(quality, "predict", lambda _crop, track_id, **_kwargs: observation(track_id, parts=(part,)))
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
                                      segmentation_backend="geometry_only",
                                      camera_profile_path=tmp_path / "camera.yaml")
    for when in (0., .1, .2):
        run_frame(service, when)

    row, = state.tracking.archive_history()
    assert row["quality"] == "Rejected"
    assert row["parts"] == []
    assert row["analysis"]["verdict_source"] == MODEL1_DIRECT_REJECTION


def test_one_owned_part_can_corroborate_rejection_without_a_model2_grade(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(42, "Fish")]] + [[labeled(x)] for x in (53, 64, 75)])
    state = InspectionState(CONVEYOR)
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    part = PartDetection(4, "Body_C", "Body", "Class C", .94, (7, 7, 23, 23))
    calls = []

    def predict(_crop, track_id, **kw):
        calls.append(kw["frame_id"])
        return observation(track_id, parts=(part,) if kw["frame_id"] == 1 else ())

    monkeypatch.setattr(quality, "predict", predict)
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
                                      segmentation_backend="geometry_only", camera_profile_path=tmp_path / "camera.yaml")
    for when in (0., .1, .2, .3):
        run_frame(service, when)
    assert calls == [1, 2, 3]
    row, = state.tracking.archive_history()
    assert row["quality"] == "Rejected"
    assert row["analysis"]["model1_direct_rejection"]["fish_verification_reason"] == "model1_rejected_with_corroborating_fish_evidence"


@pytest.mark.parametrize("prior_grade", ["Ungraded", "Class C", "Rejected"])
def test_late_rejection_upgrades_only_ungraded_in_overlay_counters_and_sqlite(tmp_path, monkeypatch, prior_grade):
    detector = detector_fixture(monkeypatch, [[labeled(x, "Fish")] for x in (42, 75)] +
                                [[labeled(x)] for x in (78, 81, 84)] + [[labeled(88, "Fish")]],
                                verify_by_mask=True)
    state = InspectionState(CONVEYOR)
    state.set_display_settings({"features": True, "part_overlays": True})
    database = InspectionDatabase(tmp_path / "events.sqlite3")
    session = database.create_session({})
    state.tracking.add_event_listener(lambda _action, event: database.upsert_event(session, event))
    quality = YoloQualityModel(None, device="cpu")
    quality.model = object()
    part = PartDetection(4, "Body_C", "Body", "Class C", .94, (7, 7, 23, 23))
    prior_fusion = {"schema_version": "feature_fusion_v1", "final_grade": prior_grade, "final_support": .9}
    monkeypatch.setattr(quality, "predict", lambda _crop, track_id, **kw:
                        observation(track_id, prior_grade if prior_grade != "Ungraded" else None,
                                    ready=True, parts=(part,), feature_fusion=prior_fusion))
    labels = []
    monkeypatch.setattr("src.api.camera._draw_readable_label", lambda _, text, *args: labels.append(text))
    service = CameraInspectionService(state, detector, quality_model=quality, quality_interval=1,
                                      segmentation_backend="geometry_only", camera_profile_path=tmp_path / "camera.yaml")
    for when in (0., .1):
        run_frame(service, when)
    assert state.tracking.quality_counters()[prior_grade] == 1
    assert "Body" in labels and "Body C" not in labels
    labels.clear()
    for when in (.2, .3, .4):
        run_frame(service, when)
    if prior_grade != "Ungraded":
        assert "Rejected (verifying fish)" not in labels
        assert any(label.startswith("Fish #") and prior_grade in label for label in labels)
    labels.clear()
    run_frame(service, .5)
    fish_label, = [label for label in labels if label.startswith("Fish #")]
    if prior_grade != "Ungraded":
        assert prior_grade in fish_label
        row, = state.tracking.archive_history()
        stored, = database.events(session_id=session)
        assert row["quality"] == stored["quality"] == prior_grade
        assert row["analysis"]["feature_fusion"] == prior_fusion
        assert state.tracking.counters()["total"] == state.tracking.quality_counters()[prior_grade] == 1
        return
    assert "Rejected" in fish_label and "Ungraded" not in fish_label and "Class C" not in fish_label
    assert state.snapshot()["current_detection"]["quality"] == "Rejected"
    row, = state.tracking.archive_history()
    assert "feature_fusion" not in row["analysis"]
    assert row["analysis"]["verdict_source"] == MODEL1_DIRECT_REJECTION
    assert state.tracking.counters()["total"] == state.tracking.quality_counters()["Rejected"] == 1
    if prior_grade != "Rejected":
        assert state.tracking.quality_counters()[prior_grade] == 0
    with database._connection() as connection:
        stored_grade, stored_event = connection.execute("SELECT final_grade, event_json FROM fish_inspections").fetchone()
        assert connection.execute("SELECT count(*) FROM fish_inspections").fetchone()[0] == 1
    assert stored_grade == "Rejected"
    assert json.loads(stored_event)["analysis"]["grade_lock"]["grade"] == "Rejected"


def test_weak_fluctuating_and_occluded_predictions_cannot_lock_rejection():
    from src.inference.candidate_verification import CandidateFishIdentities

    verifier = CandidateFishIdentities(CandidateVerificationConfig(reject_confidence=.85), CONVEYOR)
    frames = [[labeled(50)], [labeled(51, confidence=.84)], [labeled(52)], [labeled(53, "Fish")],
              [labeled(54)], [], [labeled(55)], [labeled(56)], [labeled(57)]]
    for index, frame in enumerate(frames):
        detections = verifier.observe(frame, SIZE, minimum_confidence=.5, timestamp=index * .1)
        if index == 0:
            verifier.corroborate(detections[0].track_id, reviewed_mask=True)
        verifier.publish(detections)
        if index < len(frames) - 1:
            assert verifier.direct_rejection(1) is None
    assert verifier.direct_rejection(1)["observations"] == 3


def test_overlapping_fish_do_not_share_reject_evidence():
    from src.inference.candidate_verification import CandidateFishIdentities

    verifier = CandidateFishIdentities(CandidateVerificationConfig(reject_confidence=.85), CONVEYOR)
    for index in range(6):
        current = [labeled(50 + index)]
        if index < 3:
            current.append(replace(labeled(60 + index, "Fish"), track_id=2))
        detections = verifier.observe(current, SIZE, minimum_confidence=.5, timestamp=index * .1)
        for item in detections:
            verifier.corroborate(item.track_id, reviewed_mask=True)
        verifier.publish(detections)
        if index < 5:
            assert verifier.direct_rejection(1) is None
    assert verifier.direct_rejection(1)["observations"] == 3
    assert verifier.direct_rejection(2) is None


def test_normal_model1_fish_can_lock_model2_rejection(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(x, "Fish")] for x in (48, 58, 74)])
    state = InspectionState(CONVEYOR)
    model2 = YoloQualityModel(None, device="cpu")
    model2.model = object()
    monkeypatch.setattr(model2, "predict", lambda _crop, track_id, **kw: observation(track_id, "Rejected", ready=True))
    service = CameraInspectionService(state, detector, camera_profile_path=tmp_path / "camera.yaml",
                                      quality_model=model2, quality_inference_mode="crop", segmentation_backend="geometry_only")
    for frame in range(3):
        run_frame(service, frame * .1)
    row, = state.tracking.archive_history()
    assert row["quality"] == "Rejected"
    assert row["analysis"]["verdict_source"] == MODEL2_FEATURE_GRADING
    assert row["analysis"]["model1_detection"]["predicted_label"] == "Fish"
    assert state.tracking.active_tracks()[0]["lifecycle"] == FishLifecycle.FINALIZED


def test_uploaded_image_grades_only_normal_fish_in_full_frame(monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(42, confidence=.65), labeled(100, "Fish")]],
                                reject_confidence=0, reject_observations=1)
    detector.model = object()
    quality = YoloQualityModel(None, device="cpu", quality_inference_mode="full_frame")
    quality.model = object()

    def predict(frame, parents, *, grade_track_ids, **_kwargs):
        assert [parent.track_id for parent in parents] == [1, 2]
        assert grade_track_ids == {2}
        _, bounds = crop_fish(frame, parents[1].bbox, padding=0)
        return {2: (observation(2, "Class B"), bounds)}

    monkeypatch.setattr(quality, "predict_full_frame", predict)
    frame = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    result = StillImageAnalyzer(detector, quality).analyze(frame, segmentation_backend="geometry_only")
    rejected, normal = result["fish"]
    assert rejected["quality"] == "Rejected" and rejected["parts"] == []
    assert rejected["analysis"]["verdict_source"] == MODEL1_DIRECT_REJECTION
    assert rejected["analysis"]["model1_detection"]["predicted_label"] == "Rejected"
    assert normal["quality"] == "Class B"


@pytest.mark.parametrize("rejection_threshold", [None, .95])
def test_uploaded_rejected_label_respects_configured_direct_rejection_threshold(rejection_threshold):
    detector = SimpleNamespace(
        model=object(),
        class_names=("Fish", "Rejected"),
        rejection_threshold=rejection_threshold,
        detect=lambda _: [FishDetection(
            (10, 10, 50, 50), .9, source_class_name="Rejected",
            rejected_evidence=True, source_class_id=1,
        )],
    )
    frame = np.zeros((80, 80, 3), np.uint8)
    fish, = StillImageAnalyzer(detector, None).analyze(frame, segmentation_backend="geometry_only")["fish"]
    assert fish["quality"] == "Ungraded"
    assert fish["analysis"].get("verdict_source") != MODEL1_DIRECT_REJECTION


def test_uploaded_video_keeps_direct_rejection_after_higher_confidence_normal_detection(tmp_path, monkeypatch):
    detector = detector_fixture(monkeypatch, [[labeled(42, "Fish", .9)], [labeled(42, confidence=.65)],
                                              [labeled(42, "Fish", .99)]],
                                reject_confidence=0, reject_observations=1)
    detector.model = object()
    quality = YoloQualityModel(None, device="cpu", quality_inference_mode="crop")
    quality.model = object()
    graded_frames = []

    def predict(_crop, index, *, frame_id, **_kwargs):
        graded_frames.append((frame_id, index))
        return observation(index, "Class A")

    monkeypatch.setattr(quality, "predict", predict)
    frame = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    frames = iter([frame] * 3)

    def read():
        current = next(frames, None)
        return (current is not None, current)

    monkeypatch.setattr(cv2, "VideoCapture", lambda _path: SimpleNamespace(
        isOpened=lambda: True, get=lambda _property: 3, read=read, release=lambda: None))
    analyzer = VideoUploadAnalyzer(StillImageAnalyzer(detector, quality))
    result = analyzer.analyze(tmp_path / "video.mp4", lambda *_: None, segmentation_backend="geometry_only")
    assert graded_frames == [("video-0", 1), ("video-2", 1)]
    row, = result["fish"]
    assert row["quality"] == "Rejected"
    assert row["analysis"]["verdict_source"] == MODEL1_DIRECT_REJECTION
    assert result["quality_counters"]["Rejected"] == 1
