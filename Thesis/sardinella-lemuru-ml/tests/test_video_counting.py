"""Video count regressions using decoded frames and known detection sequences."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.api.image_analysis import VideoUploadAnalyzer


def analyze_sequence(monkeypatch, sequence, *, fps=10.0):
    class Capture:
        index = 0
        released = False

        def isOpened(self):
            return True

        def get(self, prop):
            return len(sequence) if prop == cv2.CAP_PROP_FRAME_COUNT else fps

        def read(self):
            if self.index == len(sequence):
                return False, None
            image = np.full((40, 100, 3), self.index, np.uint8)
            self.index += 1
            return True, image

        def release(self):
            self.released = True

    class Analyzer:
        def analyze(self, frame):
            rows = sequence[int(frame[0, 0, 0])]
            return {
                "fish": [
                    {"id": index, "bbox": list(box), "quality": grade,
                     "detector_confidence": .9, "analysis": {}}
                    for index, (box, grade) in enumerate(rows, 1)
                ],
                "annotated_image": "fixture",
            }

    capture = Capture()
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: capture)
    result = VideoUploadAnalyzer(Analyzer()).analyze(Path("fixture.mp4"), lambda *_: None)
    assert capture.released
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
