"""Video count regressions using decoded frames and known detection sequences."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.api.image_analysis import VideoUploadAnalyzer


def analyze_sequence(monkeypatch, sequence, *, fps=10.0, analysis_profile=None, report_length=True, backends=None):
    from threading import Lock

    frame_guard = Lock()

    class Capture:
        index = 0
        released = False
        reads = 0

        def isOpened(self):
            return True

        def get(self, prop):
            if prop == cv2.CAP_PROP_FRAME_COUNT:
                return len(sequence) if report_length else 0
            return fps

        def read(self):
            if self.index == len(sequence):
                return False, None
            image = np.full((40, 100, 3), self.index, np.uint8)
            self.index += 1
            self.reads += 1
            return True, image

        def grab(self):
            if self.index == len(sequence):
                return False
            self.index += 1
            return True

        def release(self):
            self.released = True

    class Analyzer:
        def analyze(self, frame):
            assert frame_guard.locked()
            rows = sequence[int(frame[0, 0, 0])]
            return {
                "fish": [
                    dict(row) if isinstance(row, dict) else
                    {"id": index, "bbox": list(row[0]), "quality": row[1],
                     "detector_confidence": .9, "analysis": {}}
                    for index, row in enumerate(rows, 1)
                ],
                "annotated_image": "fixture",
                "segmentation_schedule": {"backend": backends[int(frame[0, 0, 0])]} if backends else {},
            }

    capture = Capture()
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: capture)
    progress = []

    def on_progress(*args):
        assert not frame_guard.locked()
        progress.append(args)

    result = VideoUploadAnalyzer(Analyzer(), frame_guard=frame_guard).analyze(
        Path("fixture.mp4"), on_progress, analysis_profile=analysis_profile,
    )
    assert capture.released
    assert capture.reads == result["frames_processed"]
    assert progress[-1][0] == capture.reads
    assert not progress[-1][1] or progress[-1][0] <= progress[-1][1]
    assert sum(result["quality_counters"].values()) == result["fish_detected"]
    return result


BOX = (10, 10, 40, 30)


def test_fish_after_long_absence_cannot_reuse_an_old_fish_at_the_same_location(monkeypatch):
    sequence = [[(BOX, "Class A")]] + [[]] * 20 + [[(BOX, "Class B")]]

    result = analyze_sequence(monkeypatch, sequence)

    assert result["fish_detected"] == 2
    assert [fish["id"] for fish in result["fish"]] == [1, 2]
    assert result["quality_counters"]["Class A"] == 1
    assert result["quality_counters"]["Class B"] == 1


def test_transient_before_confirmed_video_fish_does_not_reserve_a_number(monkeypatch):
    real = observation("Class A", .93, "evidence", 5)
    real["analysis"]["segmentation"] = {"parent_track_id": 5}
    result = analyze_sequence(monkeypatch, [[((60, 5, 85, 20), "Ungraded")], [real], [real]])
    only, = result["fish"]
    assert only["id"] == only["fish_number"] == 1
    assert only["fish_label"] == "Fish #1" and only["source_detection_id"] == 5
    assert only["analysis"]["video_tracking"]["candidate_track_id"] == 2
    assert only["analysis"]["video_segmentation_snapshot"]["parent_track_id"] == 1
    assert result["frame_tracks"][0] == []
    assert result["frame_tracks"][1][0]["track_id"] == 1


def test_short_occlusion_preserves_the_existing_fish_count(monkeypatch):
    sequence = [[(BOX, "Class A")], [], [], [(BOX, "Class A")]]

    result = analyze_sequence(monkeypatch, sequence)

    assert result["fish_detected"] == 1


def test_continuously_observed_fish_does_not_expire_during_a_long_clip(monkeypatch):
    sequence = [[(BOX, "Class A")]] * 40

    result = analyze_sequence(monkeypatch, sequence)

    assert result["fish_detected"] == 1


@pytest.mark.parametrize("fps", [0., float("nan"), float("inf")])
def test_unknown_frame_rate_uses_bounded_sample_age_for_association(monkeypatch, fps):
    sequence = [[(BOX, "Class A")]] + [[]] * 5 + [[(BOX, "Class B")]]

    result = analyze_sequence(monkeypatch, sequence, fps=fps)

    assert result["fish_detected"] == 2


def test_continuous_observations_survive_a_sampling_interval_longer_than_timeout(monkeypatch):
    sequence = [[(BOX, "Class A")]] * 180

    result = analyze_sequence(monkeypatch, sequence, fps=1.)

    assert result["frames_processed"] == 90
    assert result["fish_detected"] == 1


@pytest.mark.parametrize("report_length", [True, False])
def test_video_profiles_use_identical_frames_and_final_verdicts(monkeypatch, report_length):
    sequence = [[(BOX, "Ungraded")]] * 180
    sequence[10] = [(BOX, "Class B")]
    quick = analyze_sequence(monkeypatch, sequence, analysis_profile="quick", report_length=report_length)
    full = analyze_sequence(monkeypatch, sequence, analysis_profile="full", report_length=report_length)

    assert quick["frame_detection_counts"] == full["frame_detection_counts"]
    assert quick["counting"]["sample_limit"] == full["counting"]["sample_limit"] == 90
    assert quick["frames_processed"] == full["frames_processed"] == (90 if report_length else 36)
    assert quick["total_frames"] == full["total_frames"] == 180
    assert quick["fish"] == full["fish"]
    assert quick["quality_counters"]["Class B"] == 1


def test_offline_segmentation_choices_ignore_processing_delays():
    from src.inference.association import ParentAnchor
    from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule

    def selected(scale):
        now = 0.
        schedule = AdaptiveSegmentationSchedule(minimum_frame_interval=2, refresh_frame_interval=4,
                                                clock=lambda: now, latency_aware=False)
        sampled = []
        for frame in range(8):
            now = scale * frame
            if schedule.choose([ParentAnchor(1, BOX, .9)], frame) == 'mobilesam_experimental':
                sampled.append(frame)
                schedule.record(scale * 1500)
        return sampled

    assert selected(.02) == selected(90) == [0, 4]


def test_video_counts_confirmed_ungraded_tracks_and_discards_transient_detections(monkeypatch):
    other = (60, 10, 90, 30)
    result = analyze_sequence(monkeypatch, [[(BOX, "Ungraded"), (BOX, "Ungraded"), (other, "Ungraded")],
                                           [(BOX, "Ungraded")], []])
    assert result["quality_counters"]["Ungraded"] == 1
    assert result["counting"]["unconfirmed_tracks_discarded"] == 1
    assert result["counting"]["duplicate_detections_discarded"] == 1
    assert result["fish"][0]["analysis"]["video_tracking"]["matched_sample_count"] == 2


def observation(grade, confidence, frame_id, detection_id):
    return {
        "id": detection_id, "bbox": list(BOX), "quality": grade,
        "detector_confidence": confidence,
        "analysis": {
            "inspection_source": {"frame_id": frame_id},
            "body_feature_scoring": {"used_for_grading": grade != "Ungraded"},
            "frame_quality": {"latest": {"body_feature_evidence": {"frame_id": frame_id}}},
        },
    }


@pytest.mark.parametrize("grade", ["Class A", "Class B", "Class C", "Rejected"])
def test_later_ungraded_frame_cannot_erase_accepted_video_evidence(monkeypatch, grade):
    accepted = observation(grade, .8, "accepted-frame", 4)
    unavailable = observation("Ungraded", .99, "missing-parts-frame", 8)

    result = analyze_sequence(monkeypatch, [[accepted], [unavailable]])

    selected = result["fish"][0]
    assert result["fish_detected"] == 1
    assert result["quality_counters"][grade] == 1
    assert result["quality_counters"]["Ungraded"] == 0
    assert selected["quality"] == grade
    assert selected["detector_confidence"] == .8
    assert selected["id"] == 1
    assert selected["source_detection_id"] == 4
    assert selected["analysis"]["inspection_source"] == {
        "type": "uploaded_video", "frame_id": "accepted-frame",
        "video_track_id": 1, "source_detection_id": 4,
    }
    assert selected["analysis"]["body_feature_scoring"]["used_for_grading"] is True
    assert selected["analysis"]["frame_quality"]["latest"]["body_feature_evidence"]["frame_id"] == "accepted-frame"


def test_lower_detector_confidence_accepted_frame_recovers_video_grade(monkeypatch):
    result = analyze_sequence(monkeypatch, [
        [observation("Ungraded", .99, "missing-frame", 4)],
        [observation("Class B", .7, "recovered-frame", 8)],
    ])

    selected = result["fish"][0]
    assert selected["quality"] == "Class B"
    assert selected["source_detection_id"] == 8
    assert selected["analysis"]["inspection_source"]["frame_id"] == "recovered-frame"
    assert result["quality_counters"]["Class B"] == 1


@pytest.mark.parametrize("grade", ["Class A", "Ungraded"])
def test_video_confidence_selection_still_applies_to_equally_usable_observations(monkeypatch, grade):
    result = analyze_sequence(monkeypatch, [
        [observation(grade, .7, "first-frame", 4)],
        [observation(grade, .9, "better-detection-frame", 8)],
    ])

    selected = result["fish"][0]
    assert selected["quality"] == grade
    assert selected["detector_confidence"] == .9
    assert selected["source_detection_id"] == 8
    assert selected["analysis"]["inspection_source"]["frame_id"] == "better-detection-frame"
