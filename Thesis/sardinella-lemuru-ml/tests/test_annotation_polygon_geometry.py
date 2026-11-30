import cv2
import numpy as np
import pytest

from src.annotation.polygon_geometry import mask_polygons
from src.annotation.masks import segmentation_to_mask


@pytest.mark.parametrize('hole', [False, True])
@pytest.mark.parametrize('island', [False, True])
def test_instance_polygon_roundtrip_with_holes_and_islands(hole, island):
    mask = np.zeros((80, 100), np.uint8)
    cv2.ellipse(mask, (40, 40), (30, 20), 30, 0, 360, 1, -1)
    if hole:
        cv2.circle(mask, (40, 40), 6, 0, -1)
    if island:
        cv2.circle(mask, (85, 65), 6, 1, -1)
    rings = mask_polygons(mask)
    assert np.array_equal(segmentation_to_mask(rings, 80, 100), mask)
    assert max(len(ring) for ring in rings) > 8


def test_thin_unrepresentable_pixels_are_not_silently_discarded():
    mask = np.zeros((20, 20), np.uint8)
    mask[5:15, 5:15] = 1
    mask[2:5, 7] = 1
    with pytest.raises(ValueError, match='filaments'):
        mask_polygons(mask)


def test_touching_regions_keep_their_shared_pixel_without_self_intersection():
    mask = np.zeros((30, 30), np.uint8)
    mask[3:14, 3:14] = 1
    mask[13:25, 13:25] = 1
    rings = mask_polygons(mask)
    assert np.array_equal(segmentation_to_mask(rings, 30, 30), mask)
