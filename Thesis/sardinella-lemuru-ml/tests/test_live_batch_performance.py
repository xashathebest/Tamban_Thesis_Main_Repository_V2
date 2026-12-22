"""Regression contracts for the live performance pass. No external device needed."""
from concurrent.futures import Future
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from test_live_worker_integration import live
from src.inference import mobilesam_backend as mobile
from src.inference.native_transects import first_exit_radii
from src.inference.mathematical_head_geometry import _inside


@pytest.mark.parametrize("step", [.125, .3, .5, 1.0])
def test_blocked_transects_match_the_original_pixel_walk(step):
    rng = np.random.default_rng(124)
    mask = np.ones((111, 197), dtype=bool)
    mask[12:17, :18] = False
    mask[51:55, 90:100] = False
    mask[30, 65] = False
    centers = np.vstack((rng.uniform([-2., -3.], [198., 112.], (95, 2)),
                         [[.5, .5], [1., 30.], [96., 55.], [162.5, 10.5], [194., 110.], [94., 52.]]))
    normals = rng.normal(size=centers.shape)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    normals[-6:] = [1., 0.]
    for radii in (np.arange(0., 300., step), np.arange(0., 3., step)):
        expected = []
        for center, normal in zip(centers, normals):
            spans = []
            for sign in (-1, 1):
                exits = np.flatnonzero(~_inside(mask, center + radii[:, None] * normal * sign))
                spans.append(radii[max(0, int(exits[0])-1)] if len(exits) else radii[-1])
            expected.append(spans)
        np.testing.assert_array_equal(first_exit_radii(mask, centers, normals, radii), expected)
    assert first_exit_radii(mask, centers[:0], normals[:0], radii).shape == (0, 2)


def test_memory_check_is_live_and_preserves_boundary_and_failure_fallback(monkeypatch):
    values = iter([2300., 410., 1024.5, None])
    handles = []
    closed = []
    def memory(handle):
        handles.append(handle)
        mb = next(values)
        if mb is None:
            raise OSError("driver unavailable")
        return SimpleNamespace(free=int(mb * 2**20), total=4096 * 2**20)
    fake = SimpleNamespace(nvmlInit=lambda: None, nvmlDeviceGetHandleByIndex=lambda index: index,
                           nvmlDeviceGetMemoryInfo=memory, nvmlShutdown=lambda: closed.append(True))
    monkeypatch.setitem(sys.modules, "pynvml", fake)
    cli = []
    monkeypatch.setattr(mobile, "_cli_gpu_free_memory", lambda index: cli.append(index))
    assert mobile._gpu_free_memory(2)["free_mb"] == 2300
    assert mobile._gpu_free_memory(2)["free_mb"] == 410
    assert mobile._gpu_free_memory(2) is None
    assert mobile._gpu_free_memory(2) is None
    assert cli == [2, 2] and handles == [2]*4 and len(closed) == 4


def test_encoder_input_never_survives_an_image_change(monkeypatch):
    monkeypatch.setattr(mobile.batch_options, "SAM_INPUT", True)
    class Predictor:
        def reset_image(self):
            self.im = None

        def set_image(self, image):
            assert self.im is None
            if image is not None:
                self.im = image

        def preprocess(self, images):
            assert images == [None]  # version missing the positional hook
            return "fallback"

    engine = object.__new__(mobile._UltralyticsEngine)
    engine.predictor = Predictor()
    for source in ("frame1", "frame2", None):
        engine.set_image(source)
        assert engine.predictor.im == (source or "fallback")


def test_busy_optional_queue_never_blocks_grade_or_emits_pending(live, monkeypatch):
    import cv2
    from src.api import app
    from src.api.live_quality import QualityBatch
    from concurrent.futures import ThreadPoolExecutor
    from time import monotonic

    camera, sessions, _, pending, release, samples = live
    monkeypatch.setattr(mobile.batch_options, "SURFACE", True)
    sid = camera.session_id = sessions.start({})
    frame = np.zeros((144, 192, 3), np.uint8)
    frame[0, 0, 0] = 76
    # The synthetic detector supplies a real gate-ready grade. Force only the
    # optional scheduling choice, without loading a segmentation checkpoint.
    monkeypatch.setattr("src.api.camera.QualityBatch",
                        lambda *a, **kw: QualityBatch(*a, **{**kw, "defer_surface": True}))
    monkeypatch.setattr(QualityBatch, "surface", lambda *a: pytest.fail("inline diagnostics"))
    delayed = [Future(), Future()]
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            camera._quality_pool = pool
            camera.process_frame(frame, cv2, captured_at=monotonic())
            assert pending.wait(3)
            camera._surface_jobs.extend((SimpleNamespace(generation=camera._quality_generation), f)
                                        for f in delayed)
            release.set()
            camera._finish_quality(wait=True)
            assert camera.state.tracking.is_grade_locked(1)
            assert app.event_persistence_dispatcher.drain(timeout=5)
            row, = sessions.database.events(session_id=sid)
            assert row["quality"] == "Class B" and len(samples) == 1
            damage = row["analysis"]["surface_damage"]
            assert damage["status"] == "unavailable" and damage["reason"] == "supplementary_queue_full"
            assert damage["used_for_grading"] is False
            assert camera._runtime_metrics.snapshot()["counters"]["surface_skipped_busy"] == 1
    finally:
        camera._quality_pool = None
        for f in delayed:
            f.set_result({})
        camera._collect_surfaces(wait=True)
