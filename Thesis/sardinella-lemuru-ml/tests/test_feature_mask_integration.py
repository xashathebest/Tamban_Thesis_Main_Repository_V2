"""Software controls for owned pixels and calibrated support, not fish accuracy."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from src.inference.color_support import ColorSupportConfig, integrate_color_support, load_color_support_config
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.grading_policy import FishGradingInput, GradingPolicy, grade_fish
from src.inference.preprocessing import RuntimeMaskContext
from src.inference.preprocessing import CropBounds
from src.inference.association import ParentAnchor

from test_experimental_segmentation_pipeline import BOUNDS, PARENTS, Service, model, parts
from test_fish_geometry import ellipse_case
from src.inference.fish_geometry import measure_fish_geometry


def scene(monkeypatch, foreground=(0, 180, 0)):
    frame = np.full((120, 640, 3), (0, 0, 255), np.uint8)
    for x in (150, 470):
        cv2.ellipse(frame, (x, 60), (120, 22), 0, 0, 360, foreground, -1)
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service', lambda: Service())
    masks = RuntimeMaskContext(frame, frame_id='owned-colors', backend='mobilesam_experimental')
    return frame, masks


@pytest.mark.parametrize('foreground,expected_hue', [((0, 180, 0), 120.), ((180, 0, 0), 240.), ((0, 0, 180), 0.)])
def test_whole_and_region_hsv_exclude_background_and_preserve_bgr_channels(monkeypatch, foreground, expected_hue):
    frame, masks = scene(monkeypatch, foreground)
    quality = model()
    quality._grading_engine = WeightedGradingEngine(GradingConfig(grading_mode='tail_optional_v1'))
    rows = quality.predict_full_frame(frame, PARENTS, stabilize=False, frame_id='owned-colors', mask_context=masks)
    for identity in (1, 2):
        analysis = rows[identity][0].analysis
        for region in ('Whole Fish', 'Body', 'Head'):
            reading = analysis['color'][region]
            assert reading['status'] == 'measured', reading
            assert reading['mean_hue_deg'] == pytest.approx(expected_hue, abs=1e-8)
            assert reading['foreground_only'] is True
            assert reading['foreground_pixel_count'] > 0
            assert reading['measurement_validated'] is False
        assert analysis['feature_fusion']['color']['contribution_reason'] == 'not_calibrated'
        assert analysis['feature_fusion']['color']['score_shift'] == 0


def test_existing_diagnostic_mask_methods_are_implemented_readonly_and_source_bound(monkeypatch):
    frame, masks = scene(monkeypatch)
    quality = model()
    quality.predict_full_frame(frame, PARENTS, stabilize=False, frame_id='owned-colors', mask_context=masks)
    native = {key: value['mask'].copy() for key, value in masks._experimental.candidates.items()}
    whole, metadata = masks.experimental_fish_mask(1, BOUNDS)
    body, body_metadata = masks.experimental_body_mask(1, BOUNDS)
    assert whole is not None and body is not None
    assert np.all(~body | whole)
    assert not metadata['measurement_validated'] and not body_metadata['validated']
    assert metadata['native_pixels_modified'] is False
    assert all(np.array_equal(native[key], value['mask']) for key, value in masks._experimental.candidates.items())
    frame[0, 0] = (90, 90, 90)
    assert masks.experimental_fish_mask(1, BOUNDS)[0] is None


def test_shared_native_pixels_are_removed_only_from_derived_feature_support(monkeypatch):
    class TouchingService(Service):
        def predict(self, parent, box, **options):
            result = super().predict(parent, box, **options)
            mask = np.zeros(self.frame.shape[:2], np.uint8)
            cv2.ellipse(mask, (150 if parent == 1 else 390, 60), (120, 22), 0, 0, 360, 1, -1)
            result['mask'] = mask.astype(bool)
            return result
    frame = np.full((120, 640, 3), 150, np.uint8)
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service', lambda: TouchingService())
    masks = RuntimeMaskContext(frame, frame_id='touching', backend='mobilesam_experimental')
    parents = [ParentAnchor(1, (20, 30, 280, 90), .99), ParentAnchor(2, (260, 30, 520, 90), .99)]
    masks.prepare_instances(parents)
    native = {key: value['mask'].copy() for key, value in masks._experimental.candidates.items()}
    shared = native[1] & native[2]
    assert shared.any()
    for identity in (1, 2):
        derived, metadata = masks.experimental_fish_mask(identity, CropBounds(0, 0, 640, 120))
        assert derived is not None, metadata
        assert not derived[shared].any()
        assert metadata['shared_pixels_excluded'] == int(shared.sum())
        assert np.array_equal(native[identity], masks._experimental.candidates[identity]['mask'])


def test_local_surface_crop_is_usable_without_claiming_complete_anatomy(monkeypatch):
    from src.inference.frame_diagnostics import parent_damage
    frame, masks = scene(monkeypatch)
    masks.prepare_instances(PARENTS, parts())
    local = CropBounds(90, 40, 210, 80)
    support, metadata = masks.experimental_fish_mask(1, local)
    assert support is not None and metadata['feature_mask_partial_crop']
    damage = parent_damage(frame, local, 1, mask_context=masks, parent_context={'overlapping': True})
    assert damage['status'] in {'not_detected', 'suspected'}
    assert not damage['used_for_grading'] and not damage['mask_validated_for_cracks']


@pytest.mark.parametrize('line_owner', ['own_fish', 'neighbor', 'background'])
def test_surface_pipeline_localizes_lines_to_the_correct_fish(monkeypatch, line_owner):
    from src.inference.frame_diagnostics import parent_damage
    frame = np.full((120, 640, 3), 150, np.uint8)
    endpoints = {'own_fish': ((105, 50), (200, 70)),
                 'neighbor': ((425, 50), (520, 70)),
                 'background': ((105, 15), (200, 20))}
    cv2.line(frame, *endpoints[line_owner], (20, 20, 20), 3)
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service', lambda: Service())
    masks = RuntimeMaskContext(frame, frame_id='surface-ownership', backend='mobilesam_experimental')
    masks.prepare_instances(PARENTS, parts())
    damage = parent_damage(frame, BOUNDS, 1, mask_context=masks)
    assert damage['status'] == ('suspected' if line_owner == 'own_fish' else 'not_detected'), damage
    assert not damage['used_for_grading'] and not damage['mask_validated_for_cracks']
    for location in damage['locations']:
        assert 90 <= location['frame_bbox'][0] < location['frame_bbox'][2] <= 215


@pytest.mark.parametrize('angle', [0, 30, 60, 90, 135, 180])
def test_anatomical_ratio_definitions_are_rotation_independent_and_reciprocal(angle):
    mask, parts, arguments = ellipse_case(angle)
    result = measure_fish_geometry(mask, parts, **arguments)
    assert result['status'] == 'measured'
    assert result['anatomical_width_to_length_ratio'] == result['relative_width_ratio']
    assert result['anatomical_height_to_width_ratio'] * result['anatomical_width_to_length_ratio'] == pytest.approx(1, abs=1e-5)
    assert result['anatomical_height_to_width_ratio'] == pytest.approx(161 / 51, rel=.08)


def test_hue_aggregation_is_circular_at_red_wrap():
    result = WeightedGradingEngine._aggregate_color([{'status': 'measured', 'mean_hue_deg': 359.}, {'status': 'measured', 'mean_hue_deg': 1.}])
    assert min(result['mean_hue_deg'], 360 - result['mean_hue_deg']) < 1e-6


@pytest.mark.parametrize('mismatch', ['unreviewed', 'ownership', 'foreground', 'part', 'source', 'pixels'])
def test_temporal_color_cannot_inherit_approval_only_from_the_latest_frame(mismatch):
    first, latest = reading(), reading()
    if mismatch in {'source', 'pixels'}:
        first['mask_metadata'] = {**first['mask_metadata'],
            'source_id' if mismatch == 'source' else 'frame_pixels_sha256': 'different-source-pixels'}
    else:
        key = {'unreviewed': 'measurement_validated', 'ownership': 'ownership_validated',
               'foreground': 'foreground_only', 'part': 'part_region_validated'}[mismatch]
        first[key] = False
    combined = WeightedGradingEngine._aggregate_color([first, latest])
    original = baseline()
    final, report = integrate_color_support(original, {'Body': combined}, fixture_policy(), GradingPolicy(),
        source_context={'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}, adjustment_enabled=True)
    assert final is original and not report['contribution_applied']


def test_temporal_color_retains_approval_for_repeated_identical_reviewed_pixels():
    combined = WeightedGradingEngine._aggregate_color([reading(), reading()])
    final, report = integrate_color_support(baseline(), {'Body': combined}, fixture_policy(), GradingPolicy(),
        source_context={'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}, adjustment_enabled=True)
    assert report['contribution_applied'] and final.final_grade == 'Class C'


def fixture_policy():
    return ColorSupportConfig(enabled=True, calibration_validated=True, policy_id='synthetic-color-policy',
        reference_set_id='synthetic-only', reference_source_id='synthetic-camera',
        normal_reference_max=.2, extreme_reference=.6, maximum_contribution=.1,
        validation_sample_count=2, reference_distribution=(.1, .6), reference_sample_ids=('synthetic-a', 'synthetic-b'),
        review_provenance={'reviewer': 'software-test', 'review_id': 'synthetic-only', 'reference_set_id': 'synthetic-only'})


def baseline(**changes):
    values = dict(part_scores={region: {'Class A': .55, 'Class C': .45} for region in ('Head', 'Body', 'Tail')},
        presence_confidence={region: .9 for region in ('Head', 'Body', 'Tail')})
    return grade_fish(FishGradingInput(**{**values, **changes}), GradingPolicy())


def reading(**changes):
    source = {'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}
    return {**dict(status='measured', foreground_only=True, measurement_validated=True, ownership_validated=True,
        part_region_validated=True,
        validation_provenance={'review_id': 'synthetic-only'}, discoloration_coverage_proxy=.6, mask_metadata=source), **changes}


def test_reviewed_color_support_can_contribute_without_changing_anatomical_weights():
    original = baseline()
    final, report = integrate_color_support(original, {'Body': reading()}, fixture_policy(), GradingPolicy(),
        source_context={'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}, adjustment_enabled=True)
    assert report['contribution_applied'] and report['score_shift'] == pytest.approx(.1)
    assert final.final_grade == 'Class C' and original.final_grade == 'Class A'
    assert final.effective_weights == original.effective_weights
    assert final.contributions == original.contributions
    assert sum(final.weighted_scores.values()) == pytest.approx(1)


@pytest.mark.parametrize('reason', ['uncalibrated', 'missing_mask', 'unreviewed_body_roi', 'source', 'pixels', 'ungraded', 'rejected'])
def test_color_support_cannot_bypass_validation_source_or_existing_verdict_gates(reason):
    config, observed, original = fixture_policy(), reading(), baseline()
    source = {'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}
    if reason == 'uncalibrated': config = load_color_support_config()
    if reason == 'missing_mask': observed['foreground_only'] = False
    if reason == 'unreviewed_body_roi': observed['part_region_validated'] = False
    if reason == 'source': source['source_id'] = 'different-camera'
    if reason == 'pixels': source['frame_pixels_sha256'] = 'b' * 64
    if reason == 'ungraded': original = baseline(parent_usable=False)
    if reason == 'rejected': original = replace(original, final_grade='Rejected')
    final, report = integrate_color_support(original, {'Body': observed}, config, GradingPolicy(),
        source_context=source, adjustment_enabled=True)
    assert final is original and not report['contribution_applied']


def test_color_policy_rejects_unreviewed_or_arbitrary_calibration():
    with pytest.raises(ValueError):
        ColorSupportConfig(calibration_validated=True)
    with pytest.raises(ValueError):
        replace(fixture_policy(), maximum_contribution=.5)


def test_color_policy_is_connected_to_the_actual_weighted_engine():
    from src.inference.part_types import PartDetection
    image = np.full((60, 100, 3), 10, np.uint8)
    detections = [PartDetection.from_source_class(offset + index, support, (5+25*index, 10, 25+25*index, 40))
                  for offset, support in ((0, .55), (6, .45)) for index in range(3)]
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    # This exercises the optional legacy color stage. The overall weighted
    # policy deliberately prevents this stage from stacking another transfer.
    engine = WeightedGradingEngine(GradingConfig(color_adjustments_enabled=True), color_config=fixture_policy(),
        supporting_fusion_config=SupportingFusionConfig(enabled=False))
    report = engine.evaluate(1, image, detections, stabilize=False, fish_mask=np.ones(image.shape[:2], bool),
        color_region_masks={'Body': np.ones(image.shape[:2], bool)},
        texture_mask_metadata={'color_mask_required': True, 'color_mask_metadata': {
            'measurement_validated': True, 'ownership_validated': True, 'body_region_validated': True, 'validation_provenance': {'review_id': 'synthetic'},
            'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}},
        source_context={'source_id': 'synthetic-camera', 'frame_pixels_sha256': 'a' * 64}).to_dict()
    assert report['feature_fusion']['color']['contribution_applied'] is True
    assert 'reviewed_color_support' in report['feature_fusion']['contributions_applied']
    assert report['supporting_image_measurements']['used_for_final_grade'] is True
    assert report['final_grade'] == 'Class C'
    assert report['feature_fusion']['primary_anatomical']['grade'] == 'Class A'
    assert report['color']['Body']['grade_adjustment'] == pytest.approx(.1)
    assert report['color']['Body']['grade_adjustment_reason'] == 'reviewed_color_support_applied'
    assert not any('no validated HSV grading adjustment was applied' in text for text in report['explanation'])
    assert 'Reviewed fish-owned color evidence' in report['verdict_reason_text']


def test_approved_catalog_body_mask_flag_reaches_runtime_region_validation(tmp_path, monkeypatch):
    import hashlib
    import json
    from src.inference.reviewed_features import load_reviewed_instances
    frame = np.full((80, 200, 3), 150, np.uint8)
    whole = np.zeros(frame.shape[:2], np.uint8); whole[10:70, 10:190] = 255
    body = np.zeros_like(whole); body[20:60, 50:150] = 255
    cv2.imwrite(str(tmp_path / 'whole.png'), whole)
    cv2.imwrite(str(tmp_path / 'body.png'), body)
    record = {'fish_id': 1, 'source_id': 'synthetic-camera', 'frame_pixels_sha256': hashlib.sha256(frame.tobytes()).hexdigest(),
        'reviewed': True, 'ownership_validated': True, 'measurement_validated': True, 'body_mask_validated': True,
        'clipped': False, 'overlapping': False, 'ownership_ambiguous': False, 'partial_silhouette': False,
        'validation_provenance': {'reviewer': 'software-test-only', 'review_id': 'synthetic', 'reference_set_id': 'synthetic'},
        'whole_mask_path': 'whole.png', 'body_mask_path': 'body.png'}
    path = tmp_path / 'catalog.json'
    path.write_text(json.dumps({'schema_version': 'reviewed_feature_records_v1', 'records': [record]}))
    monkeypatch.setenv('FISH_REVIEWED_FEATURES_PATH', str(path))
    accepted, _ = load_reviewed_instances(frame, [ParentAnchor(1, (5, 5, 195, 75), .99)], {'source_id': 'synthetic-camera'})
    assert accepted[1]['body_region_validated'] is True
    record['body_region_validated'] = False
    path.write_text(json.dumps({'schema_version': 'reviewed_feature_records_v1', 'records': [record]}))
    assert load_reviewed_instances(frame, [ParentAnchor(1, (5, 5, 195, 75), .99)], {'source_id': 'synthetic-camera'})[0] == {}
