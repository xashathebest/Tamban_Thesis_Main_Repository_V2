from copy import deepcopy
import cv2
import numpy as np
import pytest
from src.inference.body_feature_measurements import measure_body_window
from src.inference.body_visualization import publish_body_visualizations
from src.inference.preprocessing import CropBounds


def observed():
    image = np.full((80, 150, 3), 180, np.uint8)
    mask = np.zeros(image.shape[:2], bool); mask[15:66, 15:136] = True
    cv2.line(image, (35, 40), (110, 40), (20, 20, 20), 3)
    metadata = {'parent_track_id': 7, 'feature_pixels_reliable': True, 'native_pixels_modified': False,
        'body_window_complete': True, 'body_window_clipped': False}
    return image, mask, measure_body_window(image, mask, metadata)


def test_visualizations_use_the_same_native_candidates_and_owned_pixels():
    _, mask, body = observed()
    before = deepcopy(body)
    output = publish_body_visualizations(body, CropBounds(100, 200, 250, 280), 'source-1', 7)
    assert body == before
    assert set(output) == {'body_surface_damage', 'body_geometry_overlay', 'body_window_overlay'}
    surface = output['body_surface_damage']
    assert surface['status'] == 'suspected'
    assert len(surface['locations']) == body['features']['crack']['raw_measurements']['candidate_count'] == 1
    location = surface['locations'][0]
    assert location['x'] >= 130 and location['y'] >= 235
    for contour in location['contours']:
        for x, y in contour:
            assert mask[int(y)-200, int(x)-100]
    assert surface['coordinate_space'] == 'original_frame' and surface['frame_id'] == 'source-1'
    assert surface['parent_track_id'] == 7 and not surface['mask_validated_for_cracks']
    assert 'overlay_mask' not in surface
    geometry = output['body_geometry_overlay']
    assert geometry['length_px'] == body['features']['size']['raw_measurements']['body_region_length_px']
    assert geometry['scope'] == 'assigned_body_observation_window'


@pytest.mark.parametrize('change', [{'parent_track_id': 8}, {'stale_source_frame': True},
    {'body_window_complete': False}, {'body_window_clipped': True}, {'feature_pixels_reliable': False},
    {'feature_mask_blockers': ['shared_pixels']}, {'context_reliability_reasons': ['wrong_source']}])
def test_uncertain_or_foreign_masks_never_publish_display_support(change):
    _, _, body = observed(); body['mask_metadata'].update(change)
    assert publish_body_visualizations(body, CropBounds(100, 200, 250, 280), 'source-1', 7) == {}
