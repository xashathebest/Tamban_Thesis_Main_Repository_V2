"""Numerical and source-identity invariants for the fast analysis path."""
from unittest.mock import patch

import numpy as np
import pytest

from src.features.morphology import zhang_suen_skeleton
from src.inference.experimental_segmentation import ExperimentalFrameSegmentation


def scalar_skeleton(mask, maximum):
    """Slow, independent per-pixel definition of the Zhang-Suen conditions."""
    image = mask.astype(bool).copy()
    if min(image.shape) < 3:
        return image, True, 0
    for iteration in range(1, maximum+1):
        removed = False
        for first in (True, False):
            points = []
            for y, x in np.argwhere(image[1:-1, 1:-1])+1:
                p = [bool(image[y+dy, x+dx]) for dy, dx in
                     [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]]
                transitions = sum(not p[i] and p[(i+1) % 8] for i in range(8))
                groups = ((0, 2, 4), (2, 4, 6)) if first else ((0, 2, 6), (0, 4, 6))
                if 2 <= sum(p) <= 6 and transitions == 1 and all(not all(p[i] for i in group) for group in groups):
                    points.append((y, x))
            for point in points:
                image[point] = False
            removed |= bool(points)
        if not removed:
            return image, True, iteration
    return image, False, maximum


@pytest.mark.parametrize('seed',range(12))
def test_fast_thinning_matches_scalar_rule_pixels_iterations_and_convergence(seed):
    rng = np.random.default_rng(seed)
    mask = rng.random((15, 19)) > (.25 if seed % 2 else .6)
    for maximum in (1, 2, 20):
        actual = zhang_suen_skeleton(mask, maximum)
        expected = scalar_skeleton(mask, maximum)
        assert np.array_equal(actual[0], expected[0])
        assert actual[1:] == expected[1:]


def test_readonly_view_with_mutable_backing_keeps_full_mutation_check():
    frame = np.zeros((30, 40, 3), np.uint8)
    view = frame.view()
    view.flags.writeable = False
    context = ExperimentalFrameSegmentation(view, 'test')
    context._generation_key = (context._pixel_digest(),)
    assert context.is_current()
    frame[-1, -1] = 255
    assert not context.is_current()


def test_owned_immutable_bytes_reuse_digest_but_replacement_is_checked():
    frame = np.zeros((30, 40, 3), np.uint8)
    frozen = np.frombuffer(frame.tobytes(), dtype=np.uint8).reshape(frame.shape)
    context = ExperimentalFrameSegmentation(frozen, 'test')
    context._generation_key = (context._pixel_digest(),)
    with pytest.raises(ValueError):
        frozen.flags.writeable = True
    with patch('src.inference.experimental_segmentation.hashlib.blake2b', side_effect=AssertionError('Unexpected rehash')):
        assert context.is_current() and context.is_current()
    context.frame = np.full_like(frame, 255)
    assert not context.is_current()
