from collections import deque
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.api.camera import CameraInspectionService
from src.api.domain import Detection, InspectionState
from src.api.feature_export import feature_export_values
from src.api.image_analysis import StillImageAnalyzer, VideoUploadAnalyzer
from src.inference.anatomical_resolution import apply_physical_rejection
from src.inference.class_c_appearance import ClassCAppearancePolicy, RULE
from src.inference.grading_engine import GradingConfig, WeightedGradingEngine
from src.inference.grading_policy import GradingPolicy, UG_LOW_GRADE_SUPPORT
from src.inference.inspection_evidence import sync_inspection_evidence
from src.inference.model_registry import get_model_registry
from src.inference.owned_color_profile import measure_owned_body_highlights
from src.inference.part_types import PartDetection
from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule
from src.inference.supporting_feature_fusion import SupportingFusionConfig, apply_supporting_fusion
from src.inference.whole_fish_measurements import WHOLE_METHODS
from src.inference.yolo_fish_detector import FishDetection
from test_experimental_segmentation_pipeline import PARENTS, Service, model
from test_experimental_supporting_features import fixture


def evidence(*, yellow=.29, baseline=None, scores=(.31, .49, .10, 0.), frame=1, body='Class B', head='Class A'):
    observation, damage, metadata, source = fixture(yellow=yellow, baseline=baseline, scores=scores, frame=frame)
    observation.analysis['part_results'] = {
        'Body': {'grade_evidence': {body: .82}}, 'Head': {'grade_evidence': {head: .90}}}
    return observation, damage, metadata, source


def score(inputs, names=('color',), *, window=None, size_references=None, promote_class_c=False):
    observation, damage, metadata, source = inputs
    config = SupportingFusionConfig(enabled=True, mode='assisted', comparison_features=names,
                                    size_references=size_references or {},
                                    class_c_appearance=ClassCAppearancePolicy(enabled=promote_class_c))
    return apply_supporting_fusion(observation, damage, metadata, config, GradingPolicy(),
                                   source_context=source, feature_window=window, retention_limit=3)


def assert_applied(result, name):
    report = result.analysis['supporting_feature_fusion']
    feature = report['components'][name]
    assert feature['applied_weight'] > 0
    assert feature['used_in_final_decision']
    assert feature['calibration_validated'] is False
    assert feature['actual_influence']['final_class_support_delta'] != 0
    assert sum(row['applied_weight'] for row in report['components'].values()) == pytest.approx(1.)
    assert sum(row['actual_weighted_contribution'][result.quality] for row in report['components'].values()) == pytest.approx(result.quality_confidence)
    assert feature_export_values(result.analysis)[f'feature_{name}_used'] == 'Yes'
    return feature


def test_owned_color_can_resolve_a_score_hold_but_cannot_replace_an_accepted_grade():
    resolved = score(evidence())
    assert resolved.quality == 'Class B'
    assert assert_applied(resolved, 'color')['actual_influence']['grade_without_feature'] == 'Ungraded'
    assert score(evidence(yellow=.02)).quality is None
    assert score(evidence(body='Class A')).quality is None
    protected = score(evidence(baseline='Class A', scores=(.51, .50, .12, 0.)))
    assert protected.quality == 'Class A'
    assert protected.analysis['supporting_feature_fusion']['components']['color']['applied_weight'] == 0.


@pytest.mark.parametrize('blocker', ['missing_head', 'wrong_owner', 'low_temporal_support', 'independent_rejection'])
def test_owned_features_preserve_independent_review_gates(blocker):
    inputs = evidence()
    observation = inputs[0]
    if blocker == 'missing_head':
        observation.analysis['observed_regions'] = ['Body']
    elif blocker == 'wrong_owner':
        observation.analysis['whole_fish_feature_measurements']['mask_metadata']['parent_track_id'] = 999
    elif blocker == 'low_temporal_support':
        observation.analysis['reason_codes'] = [UG_LOW_GRADE_SUPPORT, 'UG_TEMPORAL_EVIDENCE']
    else:
        observation.analysis['head_integrity'] = {'grade_effect': 'reject'}
        inputs = (replace(observation, quality='Rejected', quality_confidence=.88), *inputs[1:])
    result = score(inputs)
    assert result.quality == ('Rejected' if blocker == 'independent_rejection' else None)
    assert result.analysis['supporting_feature_fusion']['components']['color']['applied_weight'] == 0.


def test_native_crack_changes_the_score_hold_and_correlated_texture_is_excluded():
    inputs = evidence()
    whole = inputs[0].analysis['whole_fish_feature_measurements']
    whole['surface_evidence'] = {'locations': [{
        'estimated_length_px': 63, 'skeleton_length_px': 64, 'area_px': 170, 'elongation': 10,
        'original_rgb_support_fraction': .90, 'original_rgb_contrast_255': 29,
    }]}
    assert score(inputs, ('texture',)).quality is None
    result = score(inputs, ('crack', 'texture'))
    assert result.quality == 'Class B'
    assert assert_applied(result, 'crack')['actual_influence']['changed_classification']
    report = result.analysis['supporting_feature_fusion']
    assert report['components']['texture']['applied_weight'] == 0.


def test_complete_owned_size_and_yellowing_jointly_resolve_class_c_score_hold():
    inputs = evidence(scores=(.27, .28, .47, 0.), body='Class C')
    whole = inputs[0].analysis['whole_fish_feature_measurements']
    whole['mask_metadata']['clipped'] = False
    method = WHOLE_METHODS['size']
    whole['features']['size'].update(measurement_reliable=True, raw_measurements={
        'fish_length_px': 100., 'max_body_width_px': 25., 'anatomical_width_to_length_ratio': .25,
        'anatomical_height_to_width_ratio': 4.,
    })
    references = {'methods': {method: {'metric': 'anatomical_width_to_length_ratio',
        'q25': .12, 'q75': .22, 'independent_acquisition_groups': 10}}}
    result = score(inputs, ('size', 'color'), size_references=references)
    assert result.quality == 'Class C'
    assert assert_applied(result, 'size')['actual_influence']['changed_classification']
    assert assert_applied(result, 'color')['actual_influence']['changed_classification']
    assert score(inputs, ('size',), size_references=references).quality is None
    assert score(inputs, ('color',), size_references=references).quality is None


@pytest.mark.parametrize(('fraction', 'clipped', 'body_grade', 'expected'), [
    (.10, False, 'Class C', 'Class C'),
    (.04, False, 'Class C', None),
    (.10, True, 'Class C', None),
    (.10, False, 'Class A', None),
    (.35, False, 'Class C', None),
])
def test_whole_fish_shine_can_corroborate_class_c_without_broadness(fraction, clipped, body_grade, expected):
    inputs = evidence(yellow=.02, scores=(.27, .28, .48, 0.), body=body_grade)
    whole = inputs[0].analysis['whole_fish_feature_measurements']
    whole['mask_metadata']['clipped'] = clipped
    whole['calibration_features']['color']['raw_measurements']['specular_ratio_proxy'] = fraction
    result = score(inputs, ('color',))
    assert result.quality == expected
    if expected:
        feature = assert_applied(result, 'color')
        assert feature['provisional_attributes']['shine_corroborates_class_c'] is True
        assert feature['actual_influence']['grade_without_feature'] == 'Ungraded'


@pytest.mark.parametrize('model_id', ('efficientnet_maskrcnn_v3', 'yolo26_v3_seg', 'resnet50_maskrcnn_v3'))
@pytest.mark.parametrize(('change', 'expected'), [
    (None, 'Class C'), ('clipped', None), ('stale', None), ('missing_head', None),
    ('weak_yellow', None), ('weak_contrast', None), ('too_dark', None), ('ambiguous_vote', None),
    ('accepted_b', 'Class B'),
])
def test_body_highlights_corroborate_only_complete_owned_model2_c_body(model_id, change, expected):
    accepted = change == 'accepted_b'
    inputs = evidence(yellow=.10, scores=(.27, .54 if accepted else .28, .49, 0.), body='Class C',
                      baseline='Class B' if accepted else None)
    observation, _, _, source = inputs
    source['model2_id'] = model_id
    source['model2_checkpoint_sha256'] = get_model_registry().get_model(model_id).sha256
    metadata = {**source, 'source': 'mobilesam_exclusive_body_roi_pixels', 'parent_track_id': observation.track_id,
                'feature_pixels_reliable': True, 'native_pixels_modified': False,
                'body_window_complete': True, 'body_window_clipped': change == 'clipped'}
    measurements = {'body_highlight_contrast': .20 if change == 'weak_contrast' else .28,
                    'body_highlight_yellow_fraction': .33 if change == 'weak_yellow' else .49,
                    'body_highlight_exposure_v90': .29 if change == 'too_dark' else .48}
    observation.analysis['body_feature_measurements'] = {'mask_metadata': metadata, 'body_highlights': measurements}
    if change == 'stale':
        metadata['frame_pixels_sha256'] = '0' * 64
    if change == 'missing_head':
        observation.analysis['observed_regions'] = ['Body']
    if change == 'ambiguous_vote':
        observation.analysis['part_results']['Body']['grade_evidence']['Class B'] = .82
    result = score(inputs)
    assert result.quality == expected
    if expected == 'Class C':
        feature = assert_applied(result, 'color')
        assert feature['reason'] == 'owned_body_highlight_contrast_and_yellow_support_class_c'
        assert feature['actual_influence']['grade_without_feature'] == 'Ungraded'
        assert feature_export_values(result.analysis)['feature_color_body_highlight_contrast'] == .28


def test_body_highlight_contrast_ignores_neighbor_and_boundary_pixels():
    frame = np.full((120, 140, 3), 255, np.uint8)
    body_contour = ((10, 10), (119, 10), (119, 109), (10, 109))
    part = PartDetection.from_source_class(7, .90, (10, 10, 120, 110), body_contour)
    exclusive = np.zeros(frame.shape[:2], bool)
    exclusive[10:110, 10:120] = True
    frame[10:110, 10:120] = (48, 110, 127)
    frame[40:60, 40:60] = (73, 140, 165)
    frame[10:12, 10:120] = (130, 160, 200)
    metadata = {'feature_pixels_reliable': True, 'body_window_complete': True, 'body_window_clipped': False}
    result = measure_owned_body_highlights(frame, exclusive, metadata, part)
    assert result['body_highlight_contrast'] == pytest.approx(165/127 - 1)
    assert result['body_highlight_yellow_fraction'] > .97
    assert result['body_highlight_diffuse_warmth'] == pytest.approx((127-48)/(127+110+48))
    assert result['body_highlight_specular_fraction'] == 0.
    # Box-only adapters can use a reviewed Body mask under the same quality gates.
    box_only = replace(part, mask=None)
    assert measure_owned_body_highlights(frame, exclusive, metadata, box_only) == {}
    reviewed = measure_owned_body_highlights(frame, exclusive, {**metadata, 'body_region_validated': True}, box_only)
    assert reviewed == {**result, 'source': 'reviewed_body_contour'}
    exclusive[:, 65:] = False
    assert measure_owned_body_highlights(frame, exclusive, metadata, part) == {}


@pytest.mark.parametrize(('blocker', 'grade'), [
    (None, 'Class C'), ('disabled', 'Class B'), ('warmth', 'Class B'), ('contrast', 'Class B'),
    ('yellow', 'Class B'), ('exposure', 'Class B'), ('clipped', 'Class B'), ('stale_body', 'Class B'),
    ('missing_head', 'Class B'), ('head_rejects', 'Class B'), ('video', 'Class B'),
    ('accepted_a', 'Class A'), ('already_rejected', 'Rejected'), ('ungraded', None),
])
def test_strong_owned_appearance_changes_only_an_eligible_photo_b_verdict(blocker, grade):
    original = {'accepted_a': 'Class A', 'already_rejected': 'Rejected', 'ungraded': None}.get(blocker, 'Class B')
    scores = {None: (.21, .30, .05, 0.), 'Class A': (.62, .20, .10, 0.)}.get(original, (.21, .74, .05, 0.))
    inputs = evidence(baseline=original, scores=scores, frame='photo-frame')
    observation, _, _, source = inputs
    source['source_id'] = 'uploaded_video' if blocker == 'video' else 'uploaded_photo'
    analysis = observation.analysis
    whole = analysis['whole_fish_feature_measurements']['mask_metadata']
    whole.update(source_id=source['source_id'], clipped=blocker == 'clipped')
    if blocker == 'missing_head':
        analysis['observed_regions'] = ['Body']
    if blocker == 'head_rejects':
        analysis['part_results']['Head']['grade_evidence'] = {'Rejected': .90}
    metadata = {**source, 'source': 'mobilesam_exclusive_body_roi_pixels', 'parent_track_id': observation.track_id,
                'feature_pixels_reliable': True, 'native_pixels_modified': False, 'body_window_complete': True,
                'body_window_clipped': False}
    if blocker == 'stale_body':
        metadata['frame_id'] = 'previous-frame'
    raw = {'body_highlight_contrast': .24 if blocker == 'contrast' else .28,
           'body_highlight_yellow_fraction': .36 if blocker == 'yellow' else .45,
           'body_highlight_diffuse_warmth': .05 if blocker == 'warmth' else .09,
           'body_highlight_exposure_v90': .62 if blocker == 'exposure' else .45}
    analysis['body_feature_measurements'] = {'mask_metadata': metadata, 'body_highlights': raw}
    result = score(inputs, promote_class_c=blocker != 'disabled')
    assert result.quality == grade
    if grade == 'Class C':
        assert result.quality_confidence is None
        assert result.analysis['class_c_appearance_promotion']['applied'] is True
        report = result.analysis['supporting_feature_fusion']
        assert report['original_grade'] == 'Class B' and report['final_grade'] == 'Class C'
        assert report['components']['model2']['class_evidence']['Class B'] == .74
        assert report['components']['color']['decision_rule'] == RULE
        assert report['applied_weight_total'] == 0.
        assert feature_export_values(result.analysis)['feature_color_used'] == 'Yes'
        assert sync_inspection_evidence(result.analysis)['inspection_evidence']['utilization']['color']['applied'] is True


def test_texture_contributes_to_the_published_score_without_creating_a_verdict_by_itself():
    result = score(evidence(baseline='Class A', scores=(.77, .28, .12, 0.)), ('texture',))
    assert result.quality == 'Class A'
    assert_applied(result, 'texture')
    assert feature_export_values(result.analysis)['feature_texture_glcm_homogeneity'] == .62
    assert score(evidence(), ('texture',)).quality is None


def test_color_used_as_rejection_rule_is_exported_without_weight_points():
    inputs = evidence(scores=(.31, .15, .10, .48), body='Rejected', head='Rejected')
    whole = inputs[0].analysis['whole_fish_feature_measurements']
    whole['mask_metadata']['clipped'] = False
    whole['calibration_features']['color']['raw_measurements']['brown_ratio_proxy'] = .65
    prior = score(inputs)
    assert prior.quality is None
    outcome = apply_physical_rejection(prior, GradingPolicy(), source=inputs[-1])
    assert outcome.quality == 'Rejected'
    assert outcome.analysis['verdict_reason_code'] == 'RJ_CORROBORATED_COLOR_THRESHOLD'
    exports = feature_export_values(outcome.analysis)
    assert exports['feature_color_used'] == 'Yes' and exports['feature_color_applied_weight'] == 0.
    usage = sync_inspection_evidence(outcome.analysis)['inspection_evidence']['utilization']['color']
    assert usage['applied'] and usage['decision_rule'] == 'corroborated_provisional_color_rejection'
    already_rejected = apply_physical_rejection(replace(prior, quality='Rejected'), GradingPolicy(), source=inputs[-1])
    assert already_rejected.quality == 'Rejected'
    assert feature_export_values(already_rejected.analysis)['feature_color_used'] == 'No'
    whole['mask_metadata']['clipped'] = True
    assert apply_physical_rejection(score(inputs), GradingPolicy(), source=inputs[-1]).quality is None


def test_assisted_live_reuses_only_a_recent_measurement_during_stable_geometry_deferral():
    window = deque(maxlen=4)
    first = evidence(frame=1)
    assert score(first, window=window).quality == 'Class B'

    def deferred(frame, *, stable=True):
        inputs = evidence(frame=frame)
        analysis = inputs[0].analysis
        analysis.pop('whole_fish_feature_measurements')
        analysis['frame_quality'] = {'latest': {'adaptive_segmentation': {
            'backend': 'geometry_only' if stable else 'mobilesam_experimental',
            'last_reason': 'stable_geometry_waiting_for_refresh' if stable else 'periodic_refresh',
        }}}
        return score(inputs, window=window)

    retained = deferred(2)
    assert retained.quality == 'Class B'
    assert retained.analysis['supporting_feature_fusion']['feature_observation_frame_id'] == 1
    assert deferred(5).quality is None and not window
    assert score(evidence(frame=6), window=window).quality == 'Class B'
    assert deferred(7, stable=False).quality is None and not window
    assert deferred(8).quality is None


@pytest.fixture
def pipeline(monkeypatch):
    decoder = Service()
    decoder.status = lambda: {'status': 'available'}
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service', lambda: decoder)
    quality = model()
    quality._grading_engine = WeightedGradingEngine(
        GradingConfig(grading_mode='tail_optional_v1', body_weight=.60, head_weight=.25, tail_weight=.15,
                      image_diagnostics_enabled=False),
        supporting_fusion_config=SupportingFusionConfig(enabled=True, mode='assisted',
            comparison_features=('color',), measurement_profile='realtime'),
    )
    parts = [PartDetection.from_source_class(class_id, confidence, box) for class_id, confidence, box in (
        (3, .82, (90, 38, 215, 82)), (1, .90, (30, 47, 75, 73)), (2, .60, (230, 50, 260, 70)),
    )]
    quality._infer_parts = lambda _: (parts, parts)
    frame = np.full((120, 320, 3), (65, 168, 190), np.uint8)
    return frame, quality, decoder


def test_quick_and_full_uploaded_photo_use_the_same_measurement_and_change_verdict(pipeline):
    frame, quality, _ = pipeline
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(PARENTS[0].bbox, .99)])
    analyzer = StillImageAnalyzer(detector, quality)
    results = [analyzer.analyze(frame, frame_id='same-photo', segmentation_backend='mobilesam_experimental',
                                analysis_profile=profile)['fish'][0] for profile in ('quick', 'full')]
    for result in results:
        assert result['quality'] == 'Class B'
        report = result['analysis']['supporting_feature_fusion']
        assert report['configuration']['enabled'] is True and report['configuration']['mode'] == 'assisted'
        assert result['analysis']['grading_config']['experimental_body_features']['enabled'] is False
        assert report['original_grade'] == 'Ungraded'
        assert report['reason'] == 'score_hold_resolved_by_corroborating_features'
        exported = feature_export_values(result['analysis'])
        assert exported['feature_color_used'] == 'Yes'
        assert exported['feature_color_yellow_ratio_proxy'] == pytest.approx(1.)
    assert results[0]['quality_confidence'] == results[1]['quality_confidence']
    assert results[0]['analysis']['supporting_feature_fusion'] == results[1]['analysis']['supporting_feature_fusion']


def test_photo_appearance_pilot_promotes_class_b_in_quick_and_full_profiles(pipeline):
    frame, quality, _ = pipeline
    frame[:, :] = (48, 110, 127)
    frame[49:62, 120:138] = (73, 140, 166)
    parts = [PartDetection.from_source_class(3, .88, (90, 43, 215, 77),
                                            ((91, 45), (213, 45), (213, 75), (91, 75))),
             PartDetection.from_source_class(4, .90, (30, 47, 75, 73))]
    quality._infer_parts = lambda _: (parts, parts)
    engine = quality._grading_engine
    engine.supporting_fusion_config = replace(engine.supporting_fusion_config,
                                               class_c_appearance=ClassCAppearancePolicy(enabled=True))
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(PARENTS[0].bbox, .99)])
    analyzer = StillImageAnalyzer(detector, quality)

    for profile in ('quick', 'full'):
        result, = analyzer.analyze(frame, frame_id='appearance-photo', segmentation_backend='mobilesam_experimental',
                                  analysis_profile=profile)['fish']
        assert result['quality'] == 'Class C'
        assert result['quality_confidence'] is None
        assert result['analysis']['class_c_appearance_promotion']['applied'] is True
        assert result['analysis']['supporting_feature_fusion']['original_grade'] == 'Class B'

    frame[:, :] = (48, 110, 127)
    result, = analyzer.analyze(frame, frame_id='matte-photo', segmentation_backend='mobilesam_experimental',
                              analysis_profile='quick')['fish']
    assert result['quality'] == 'Class B'
    assert result['analysis']['class_c_appearance_promotion']['thresholds_passed']['body_highlight_contrast'] is False


def test_repeated_photo_reuses_only_matching_checkpoint_inference(pipeline):
    frame, quality, _ = pipeline
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(PARENTS[0].bbox, .99)])
    analyzer = StillImageAnalyzer(detector, quality)
    quality.adapter = object()
    quality.checkpoint_sha256_full = 'a' * 64
    source_infer = quality._infer_parts
    calls = []
    def infer(image, *, image_size=None):
        calls.append(image_size)
        return source_infer(image)
    quality._infer_parts = infer

    def analyze(image, profile):
        return analyzer.analyze(image, segmentation_backend='mobilesam_experimental', analysis_profile=profile)

    quick = analyze(frame, 'quick')
    full = analyze(frame.copy(), 'full')
    assert calls == [None]
    assert quick['performance']['model2_photo_part_cache_hits'] == 0
    assert full['performance']['model2_photo_part_cache_hits'] == 1
    assert quick['fish'][0]['quality'] == full['fish'][0]['quality'] == 'Class B'
    assert quick['fish'][0]['quality_confidence'] == full['fish'][0]['quality_confidence']

    changed = frame.copy()
    changed[0, 0, 0] += 1
    assert analyze(changed, 'quick')['performance']['model2_photo_part_cache_hits'] == 0
    quality.checkpoint_sha256_full = 'b' * 64
    assert analyze(changed, 'quick')['performance']['model2_photo_part_cache_hits'] == 0
    assert calls == [None, None, None]


def test_live_inspection_applies_the_owned_feature_after_independent_frames(pipeline, tmp_path, monkeypatch):
    frame, quality, decoder = pipeline
    detector = SimpleNamespace(model=object(), weights_path=None,
                               predict=lambda _: [Detection(0, 'Fish', .99, PARENTS[0].bbox, 1)])
    camera = CameraInspectionService(InspectionState(), detector, quality_model=quality,
        quality_inference_mode='full_frame', quality_interval=1, segmentation_backend='mobilesam_experimental',
        camera_profile_path=tmp_path / 'camera.yaml')
    camera._sam_schedule = AdaptiveSegmentationSchedule(minimum_frame_interval=1,
        minimum_seconds=0., refresh_frame_interval=10, latency_aware=False)
    processed_at = [100.0]
    monkeypatch.setattr('src.api.camera.monotonic', lambda: processed_at[0])
    camera.process_frame(frame, cv2, captured_at=100.0)
    assert camera._track_grades[1].quality is None
    second = frame.copy()
    second[60, 150, 0] += 1
    processed_at[0] += 10.
    camera.process_frame(second, cv2, captured_at=100.1)
    verdict = camera._track_grades[1]
    assert verdict.quality == 'Class B'
    assert len(decoder.frames) == 1
    report = verdict.analysis['supporting_feature_fusion']
    assert report['feature_observation_frame_id'] < report['current_observation_frame_id']
    assert report['original_grade'] == 'Ungraded'
    assert_applied(verdict, 'color')


def test_uploaded_video_retains_the_observation_that_used_features(pipeline, monkeypatch):
    frame, quality, _ = pipeline
    second = frame.copy()
    second[0, 0, 0] += 1

    class FixtureCapture:
        def __init__(self):
            self.frames = iter((frame, second))

        def isOpened(self):
            return True

        def get(self, prop):
            return 2 if prop == cv2.CAP_PROP_FRAME_COUNT else 10

        def read(self):
            image = next(self.frames, None)
            return image is not None, image

        def release(self):
            pass

    monkeypatch.setattr(cv2, 'VideoCapture', lambda _: FixtureCapture())
    first_parts, _ = quality._infer_parts(frame)
    stronger = [replace(part, confidence=.95) if part.region == 'Body' else part for part in first_parts]
    quality._infer_parts = lambda image: (first_parts, first_parts) if image[0, 0, 0] == frame[0, 0, 0] else (stronger, stronger)
    detector = SimpleNamespace(model=object(), detect=lambda _: [FishDetection(PARENTS[0].bbox, .99)])
    analyzer = VideoUploadAnalyzer(StillImageAnalyzer(detector, quality))
    results = [analyzer.analyze(Path('fixture.mp4'), lambda *_: None,
               segmentation_backend='mobilesam_experimental', analysis_profile=profile) for profile in ('quick', 'full')]
    for result in results:
        fish, = result['fish']
        assert fish['quality'] == 'Class B'
        assert fish['analysis']['video_tracking']['selected_evidence_frame'] == 0
        report = fish['analysis']['supporting_feature_fusion']
        assert report['original_grade'] == 'Ungraded' and report['contribution_applied']
        assert feature_export_values(fish['analysis'])['feature_color_used'] == 'Yes'
    assert results[0]['fish'][0]['quality_confidence'] == results[1]['fish'][0]['quality_confidence']
