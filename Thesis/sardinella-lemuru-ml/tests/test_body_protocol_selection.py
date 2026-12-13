from types import SimpleNamespace

from src.inference.body_feature_measurements import BODY_METHODS
from src.inference.supporting_feature_fusion import measurements


def test_body_calibration_selects_current_body_even_when_whole_fish_is_unavailable():
    digest = 'a' * 64
    metadata = {'parent_track_id': 7, 'source': 'mobilesam_exclusive_body_roi_pixels',
                'feature_pixels_reliable': True, 'body_window_complete': True,
                'body_window_clipped': False, 'native_pixels_modified': False,
                'frame_pixels_sha256': digest, 'frame_id': 'frame'}
    color = {'measurement_method': BODY_METHODS['color'], 'measurement_reliable': True,
             'measurement_reason': 'native_exclusive_body_color', 'raw_measurements': {'mean_value': .5}}
    analysis = {'whole_fish_feature_measurements': {'features': {}, 'mask_metadata': {}},
                'body_feature_measurements': {'mask_metadata': metadata, 'features': {'color': color}}}
    config = SimpleNamespace(calibrations={'color': {'measurement_method': BODY_METHODS['color']}})
    source = {'frame_pixels_sha256': digest, 'frame_id': 'frame'}
    result = measurements(analysis, {}, {}, 7, source, config)
    assert result['color']['measurement_reliable']
    assert result['color']['raw_measurements']['mean_value'] == .5
    assert not result['size']['measurement_reliable']

    color['measurement_method'] = 'retired_protocol'
    result = measurements(analysis, {}, {}, 7, source, config)
    assert not result['color']['measurement_reliable']
    assert result['color']['measurement_reason'] == 'measurement_producer_protocol_missing_or_mismatched'

    color['measurement_method'] = BODY_METHODS['color']
    assert not measurements(analysis, {}, {}, 7, {**source, 'frame_id': 'other'}, config)['color']['measurement_reliable']
