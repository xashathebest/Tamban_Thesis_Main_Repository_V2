"""Native metrology, background isolation and local clipping safeguards."""
from copy import deepcopy

import cv2
import numpy as np
import pytest

from src.inference.body_feature_measurements import measure_body_window
from src.inference.supporting_feature_fusion import body_window_owned


def sample():
    mask = np.zeros((240, 420), np.uint8)
    cv2.ellipse(mask, (210, 120), (155, 40), 0, 0, 360, 1, -1)
    image = np.full((*mask.shape, 3), 200, np.uint8)
    yy, xx = np.indices(mask.shape)
    image[mask > 0] = np.column_stack([80+(xx[mask > 0] % 13), 110+(yy[mask > 0] % 17), 145+(xx[mask > 0] % 19)])
    return image, mask.astype(bool)


def test_rotation_preserves_native_anatomical_lengths_and_reciprocal_ratios():
    image, mask = sample()
    results = [measure_body_window(im, ma, {'feature_pixels_reliable': True})
               for im, ma in [(image, mask), (np.rot90(image), np.rot90(mask))]]
    for result in results:
        assert all(f['measurement_reliable'] for f in result['features'].values())
        raw = result['features']['size']['raw_measurements']
        assert raw['body_region_length_px'] == pytest.approx(311, abs=3)
        assert raw['body_region_max_width_px'] == pytest.approx(81, abs=3)
        assert raw['body_width_to_length_ratio']*raw['body_height_to_width_ratio'] == pytest.approx(1)
    for metric in ('body_region_length_px', 'body_region_max_width_px'):
        assert results[0]['features']['size']['raw_measurements'][metric] == pytest.approx(results[1]['features']['size']['raw_measurements'][metric], rel=.02)


def test_background_and_neighbor_pixels_do_not_change_any_body_measurement():
    image, mask = sample()
    altered = image.copy()
    altered[~mask] = np.random.default_rng(12).integers(0, 256, (int((~mask).sum()), 3), dtype=np.uint8)
    original_mask = mask.copy()
    first = measure_body_window(image, mask, {'feature_pixels_reliable': True})
    second = measure_body_window(altered, mask, {'feature_pixels_reliable': True})
    assert first == second
    assert np.array_equal(mask, original_mask)
    assert first['canonical_sampling']['premultiplied_alpha']
    assert not first['canonical_sampling']['upsampling']
    assert not first['damage_cause_validated']


@pytest.mark.parametrize('metadata', [{}, {'feature_pixels_reliable': True, 'stale_source_frame': True},
                                    {'feature_pixels_reliable': True, 'feature_mask_blockers': ['ambiguous_body']}])
def test_uncertain_ownership_never_produces_reliable_features(metadata):
    image, mask = sample()
    result = measure_body_window(image, mask, metadata)
    assert not any(f['measurement_reliable'] for f in result['features'].values())


def test_small_native_body_is_not_upsampled_into_texture_evidence():
    image, mask = sample()
    result = measure_body_window(image[::4, ::4], mask[::4, ::4], {'feature_pixels_reliable': True})
    assert result['features']['color']['measurement_reliable']
    assert not result['features']['texture']['measurement_reliable']
    # Native surface analysis no longer depends on the texture sampling size.
    assert result['features']['crack']['native_pixels_only']


def test_skewed_body_roi_corners_do_not_turn_width_into_a_length_measurement():
    mask = np.zeros((180, 110), np.uint8)
    cv2.fillPoly(mask, [np.array([[33, 20], [80, 20], [67, 148], [20, 148]])], 1)
    image = np.full((*mask.shape, 3), 160, np.uint8)
    feature = measure_body_window(image, mask.astype(bool), {'feature_pixels_reliable': True})['features']['size']
    raw = feature['raw_measurements']
    assert feature['measurement_reliable']
    expected_length = np.hypot(128, 13)+1
    expected_width = 47*128/np.hypot(128, 13)+1
    assert raw['body_region_length_px'] == pytest.approx(expected_length, abs=3)
    assert raw['body_region_max_width_px'] == pytest.approx(expected_width, abs=3)
    assert raw['body_region_max_width_px'] < 55


def test_native_surface_line_survives_without_texture_upsampling():
    mask = np.zeros((60, 110), bool); mask[15:46, 15:96] = True
    image = np.full((*mask.shape, 3), 180, np.uint8)
    cv2.line(image, (30, 30), (80, 30), (25, 25, 25), 3)
    result = measure_body_window(image, mask, {'feature_pixels_reliable': True})
    surface = result['features']['crack']
    assert surface['measurement_reliable'] and surface['surface_status'] == 'suspected'
    assert surface['raw_measurements']['candidate_count'] == 1
    assert surface['native_pixels_only'] and not surface['damage_cause_validated']
    assert not result['features']['texture']['measurement_reliable']


def test_centerline_does_not_bridge_missing_foreground_to_manufacture_size():
    image, mask = sample()
    mask[118:123, 208:213] = False
    feature = measure_body_window(image, mask, {'feature_pixels_reliable': True})['features']['size']
    assert not feature['measurement_reliable']
    assert feature['measurement_reason'] == 'native_body_axis_crosses_missing_pixels'


def test_complete_body_window_does_not_claim_complete_fish_or_waive_conflicts():
    metadata = {'parent_track_id': 2, 'source': 'mobilesam_exclusive_body_roi_pixels',
        'feature_pixels_reliable': True, 'body_window_complete': True, 'body_window_clipped': False,
        'native_pixels_modified': False, 'clipped': True, 'full_fish_measurements_allowed': False,
        'frame_pixels_sha256': 'a'*64, 'frame_id': 'body-window-frame'}
    source = {'frame_pixels_sha256': 'a'*64}
    assert body_window_owned(metadata, 2, source)
    for change in ({'body_window_complete': False}, {'body_window_clipped': True},
                   {'feature_mask_blockers': ['ambiguous_body']}, {'frame_pixels_sha256': 'b'*64},
                   {'parent_track_id': 1}, {'native_pixels_modified': True}, {'frame_pixels_sha256': None}, {'frame_id': None}):
        assert not body_window_owned({**deepcopy(metadata), **change}, 2, source)
    assert not body_window_owned(metadata, 2, {**source, 'frame_id': 'other-frame'})
