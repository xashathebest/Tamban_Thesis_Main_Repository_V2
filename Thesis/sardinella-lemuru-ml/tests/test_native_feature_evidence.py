"""Pixel/measurement/grade provenance regressions, without model checkpoints."""
import base64
from copy import deepcopy
import json

import cv2
import numpy as np
import pytest

from src.api.export import inspection_row
from src.features.damage import analyze_surface_damage
from src.inference.body_feature_measurements import measure_body_window
from src.inference.body_visualization import publish_body_visualizations
from src.inference.feature_pixels import mask_runs
from src.inference.preprocessing import CropBounds


def decode(runs, shape, dx=0, dy=0):
    result = np.zeros(shape, bool)
    for y, left, right in runs:
        result[y-dy, left-dx:right-dx] = True
    return result


def sample():
    image = np.full((100, 200, 3), (80, 110, 140), np.uint8)
    mask = np.zeros(image.shape[:2], bool)
    mask[20:80, 20:180] = True
    mask[25:35, 30:40] = False
    mask[50, 100] = False
    return image, mask


def test_native_runs_roundtrip_holes_and_pixel_sized_components():
    _, mask = sample()
    mask[2, 2] = True
    assert np.array_equal(decode(mask_runs(mask, 100, 200), mask.shape, 100, 200), mask)


def test_published_hsv_support_and_proxy_regions_match_actual_calculated_pixels():
    image, mask = sample()
    metadata = {'parent_track_id': 7, 'feature_pixels_reliable': True, 'native_pixels_modified': False,
        'body_window_complete': True, 'body_window_clipped': False}
    body = measure_body_window(image, mask, metadata)
    before = deepcopy(body)
    output = publish_body_visualizations(body, CropBounds(100, 200, 300, 300), 'native', 7,
        image_bgr=image, body_mask=mask)
    assert body == before
    record = output['body_window_overlay']
    assert np.array_equal(decode(record['support_runs'], mask.shape, 100, 200), mask)
    raw = body['features']['color']['raw_measurements']
    for name, field in [('yellow_proxy', 'yellow_ratio_proxy'), ('brown_proxy', 'brown_ratio_proxy'),
                        ('dark_proxy', 'dark_patch_ratio_proxy'), ('discoloration_proxy', 'discoloration_coverage_proxy')]:
        region = record['color_regions'][name]
        pixels = decode(region['support_runs'], mask.shape, 100, 200)
        assert not pixels[~mask].any()
        assert pixels.sum()/mask.sum() == pytest.approx(raw[field])


def test_candidate_runs_are_exact_rgb_support_not_filled_bounding_boxes():
    image = np.full((100, 200, 3), 180, np.uint8)
    mask = np.zeros(image.shape[:2], bool); mask[10:90, 10:190] = True
    cv2.line(image, (40, 40), (150, 60), (20, 20, 20), 3)
    result = analyze_surface_damage(image, mask)
    assert result['status'] == 'suspected'
    combined = np.zeros(mask.shape, bool)
    for candidate in result['locations']:
        pixels = decode(candidate['support_runs'], mask.shape)
        assert pixels.sum() == candidate['area_px']
        assert not pixels[~mask].any()
        combined |= pixels
    assert np.array_equal(combined, result['overlay_mask'] > 0)


def test_fragmented_window_never_publishes_an_unmeasured_hsv_sample():
    image, mask = sample()
    mask[:, 80:90] = False
    metadata = {'parent_track_id':7, 'feature_pixels_reliable':True, 'native_pixels_modified':False,
        'body_window_complete':True, 'body_window_clipped':False}
    body = measure_body_window(image, mask, metadata)
    assert not body['features']['color']['measurement_reliable']
    output = publish_body_visualizations(body, CropBounds(0,0,200,100), 'native', 7, image_bgr=image, body_mask=mask)
    assert 'body_window_overlay' not in output


def test_export_prefers_the_same_body_surface_producer_as_the_viewer():
    legacy = {'status':'not_detected', 'locations':[], 'estimated_length_px':None}
    native = {'status':'suspected', 'locations':[{'x':4,'y':5,'width':10,'height':2}],
        'estimated_length_px':10., 'validation_status':'unvalidated', 'mask_validated_for_cracks':False}
    row = inspection_row({'id':1, 'analysis':{'surface_damage':legacy, 'body_surface_damage':native}})
    assert row['surface_damage_status'] == 'suspected'
    assert row['surface_damage_length_px'] == 10.
    assert json.loads(row['surface_damage_locations']) == native['locations']
    assert row['surface_damage_validation_status'] == 'unvalidated'


def test_original_model2_contribution_is_reported_when_no_supporting_mixture_applies():
    from test_supporting_feature_fusion import scene, apply
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    original, damage, metadata = scene()
    final = apply(original, damage, metadata, cfg=SupportingFusionConfig(enabled=True))
    report = final.analysis['supporting_feature_fusion']
    assert not report['contribution_applied']
    assert report['reason'] == 'model_only_all_supporting_features_excluded'
    decision = report['original_model2_decision']
    assert decision['used'] and decision['applied_weight'] == 1.
    assert final.quality == original.quality
    row = inspection_row({'id':final.track_id,'quality':final.quality,'analysis':final.analysis})
    assert json.loads(row['overall_applied_weights'])['model2'] == 1.
    assert json.loads(row['overall_actual_contributions'])['model2'] == decision['actual_weighted_contribution']
    assert all(weight == 0. for name,weight in json.loads(row['overall_applied_weights']).items() if name != 'model2')


def test_body_diagnostics_do_not_depend_on_enabled_weighted_scoring(monkeypatch):
    from test_feature_mask_integration import scene, model, PARENTS
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    frame, masks = scene(monkeypatch)
    quality = model()
    quality._grading_engine.supporting_fusion_config = SupportingFusionConfig(enabled=False)
    rows = quality.predict_full_frame(frame, PARENTS, stabilize=False, frame_id='owned-colors', mask_context=masks)
    for observation, _ in rows.values():
        assert 'body_feature_measurements' in observation.analysis
        report = observation.analysis.get('supporting_feature_fusion', {})
        assert report.get('schema_version') != 'supporting_feature_fusion_v1'
        assert not report.get('contribution_applied', False)


def test_missing_head_does_not_invalidate_owned_body_measurements(monkeypatch):
    from test_feature_mask_integration import scene, PARENTS
    from test_experimental_segmentation_pipeline import parts
    from src.inference.association import associate_parts_to_parents
    frame, masks = scene(monkeypatch)
    body_parts = [part for part in parts() if part.region == 'Body']
    assigned = associate_parts_to_parents(body_parts, PARENTS)
    masks.prepare_instances(PARENTS, body_parts, assigned)
    bounds = CropBounds(0, 0, frame.shape[1], frame.shape[0])
    body_mask, metadata = masks.experimental_body_mask(1, bounds)
    assert body_mask is not None, metadata
    result = measure_body_window(frame, body_mask, metadata)
    assert result['features']['size']['measurement_reliable']
    assert result['features']['color']['measurement_reliable']
    assert not metadata['ownership_validated']


def test_optional_body_failure_preserves_anatomical_verdict_and_withholds_features(monkeypatch):
    from test_feature_mask_integration import scene, model, PARENTS
    frame, masks = scene(monkeypatch)
    quality = model()
    original = quality.predict_full_frame(frame, PARENTS, stabilize=False, frame_id='owned-colors', mask_context=masks)
    def fail(*args, **kwargs):
        raise RuntimeError('synthetic Body extraction failure')
    monkeypatch.setattr('src.inference.body_feature_measurements.measure_body_window', fail)
    current = quality.predict_full_frame(frame, PARENTS, stabilize=False, frame_id='owned-colors', mask_context=masks)
    for identity in original:
        assert current[identity][0].quality == original[identity][0].quality
        body = current[identity][0].analysis['body_feature_measurements']
        assert body['error']['type'] == 'RuntimeError'
        assert not any(f['measurement_reliable'] for f in body['features'].values())
        assert 'body_window_overlay' not in current[identity][0].analysis


@pytest.mark.parametrize('angle', [0, 30, 60, 90, 135])
def test_body_geometry_has_rotation_independent_anatomical_dimensions(angle):
    image = np.full((400, 400, 3), 160, np.uint8)
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.ellipse(mask, (200, 200), (150, 35), angle, 0, 360, 1, -1)
    result = measure_body_window(image, mask.astype(bool), {'feature_pixels_reliable':True})
    size = result['features']['size']
    assert size['measurement_reliable']
    raw = size['raw_measurements']
    assert raw['body_region_length_px'] == pytest.approx(301, rel=.03)
    assert raw['body_region_max_width_px'] == pytest.approx(71, rel=.03)
    assert raw['body_height_to_width_ratio']*raw['body_width_to_length_ratio'] == pytest.approx(1.)


def test_preview_preserves_original_rgb_pixels_above_former_resize_limit(monkeypatch):
    from src.api.segmentation_preview import generate_mask_preview
    from src.inference.experimental_segmentation import ExperimentalFrameSegmentation
    # Empty detector result still publishes a lossless, full-size source.
    frame = np.random.default_rng(9).integers(0, 256, (40, 1400, 3), dtype=np.uint8)
    provider = ExperimentalFrameSegmentation(frame, 'preview', service=type('Service', (), {'status':lambda self: {}})())
    provider.prepare = lambda *a, **kw: None
    provider.diagnostics = lambda: {}
    context = type('Context', (), {'_experimental':provider, 'is_for_frame':lambda self, f: f is frame})()
    result = generate_mask_preview(frame, [], image_sha256='a'*64, mask_context=context)
    encoded = base64.b64decode(result['preview_image'].split(',', 1)[1])
    restored = cv2.imdecode(np.frombuffer(encoded, np.uint8), cv2.IMREAD_COLOR)
    assert np.array_equal(restored, frame)
