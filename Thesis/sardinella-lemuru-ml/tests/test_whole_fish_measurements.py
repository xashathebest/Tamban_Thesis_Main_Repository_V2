"""Whole-silhouette sampling, independent fish, and source/grade safeguards."""
import hashlib
import json

import cv2
import numpy as np
import pytest

from src.api.feature_export import feature_export_values
from src.inference.preprocessing import CropBounds, RuntimeMaskContext
from src.inference.whole_fish_measurements import measure_whole_fish, publish_whole_fish_visualizations, WHOLE_METHODS
from src.inference.feature_display import _support, draw_current_features
from src.inference.supporting_feature_fusion import measurements, load_supporting_fusion_config, calibrated_evidence, WEIGHTS
from test_experimental_segmentation_pipeline import Service, model, PARENTS, parts
from test_viewer_feature_controls import node
from src.inference.whole_fish_measurements import analyze_whole_fish_context


def specimen(angle=0):
    image = np.full((280, 360, 3), (0, 0, 255), np.uint8)
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.ellipse(mask, (180, 140), (120, 24), angle, 0, 360, 1, -1)
    mask = mask.astype(bool)
    image[mask] = (50, 180, 50)
    metadata = {'frame_id':'whole', 'parent_track_id':1, 'feature_pixels_reliable':True,
        'native_pixels_modified':False, 'feature_mask_blockers':[], 'native_frame_shape':list(mask.shape),
        'frame_pixels_sha256':hashlib.sha256(image.tobytes()).hexdigest()}
    return image, mask, metadata


@pytest.mark.parametrize('angle', [0, 30, 60, 90, 135, 180])
def test_full_dimensions_are_rotation_independent_and_perpendicular(angle):
    image, mask, meta = specimen(angle)
    observed = measure_whole_fish(image, mask, meta)
    size = observed['features']['size']
    assert size['measurement_reliable'], size
    raw = size['raw_measurements']
    assert raw['fish_length_px'] == pytest.approx(241, rel=.035)
    assert raw['max_perpendicular_width_px'] == pytest.approx(49, rel=.05)
    assert raw['anatomical_height_to_width_ratio'] == pytest.approx(241/49, rel=.07)
    assert raw['anatomical_height_to_width_ratio']*raw['anatomical_width_to_length_ratio'] == pytest.approx(1.)
    visual = observed['geometry_visualization']
    path, width = np.array(visual['centerline']), np.array(visual['width_axis'])
    midpoint = width.mean(axis=0)
    index = np.argmin(np.linalg.norm(path-midpoint, axis=1))
    tangent = np.gradient(path, axis=0)[index]
    assert abs(float(tangent @ (width[1]-width[0]))) < 1e-6


def test_hsv_texture_and_cracks_include_pixels_outside_body_and_exclude_background_and_holes():
    image, mask, meta = specimen()
    # A line well beyond the Body detector's central observation window.
    cv2.line(image, (90,135), (135,145), (10,10,10), 3)
    mask[135:139,190:194] = False
    original = mask.copy()
    observed = measure_whole_fish(image, mask, meta)
    raw = observed['features']['color']['raw_measurements']
    assert raw['mean_value'] == pytest.approx((image.max(axis=2)[mask]/255.).mean())
    assert observed['sample_pixel_count'] == int(mask.sum())
    assert observed['features']['texture']['measurement_reliable']
    assert observed['features']['crack']['surface_status'] == 'suspected'
    bounds = CropBounds(0,0,image.shape[1],image.shape[0])
    overlays = publish_whole_fish_visualizations(observed,bounds,'whole',1,image_bgr=image,fish_mask=mask)
    assert np.array_equal(_support(overlays['whole_fish_mask_overlay'],mask.shape)>0, mask)
    for candidate in overlays['whole_fish_surface_damage']['locations']:
        support = _support(candidate,mask.shape)>0
        assert support.any() and not support[~mask].any()
        assert candidate['x'] < 140
    assert np.array_equal(mask, original)
    target = image.copy()
    analysis = {'whole_fish_feature_measurements':observed, **overlays}
    used = draw_current_features(image,target,analysis,'whole',1,{'damage_overlays':True})
    assert used['cracks'] and not np.any(target[~mask] != image[~mask])
    assert np.count_nonzero(np.any(target != image,axis=2)) < mask.sum()*.1


@pytest.mark.parametrize('limitation', ['clipped','shared_pixels_excluded','feature_mask_partial_crop'])
def test_partial_extent_withholds_size_but_retains_owned_surface_measurements(limitation):
    image, mask, meta = specimen()
    meta[limitation] = True if limitation != 'shared_pixels_excluded' else 20
    measured = measure_whole_fish(image, mask, meta)
    assert not measured['features']['size']['measurement_reliable']
    assert 'complete_anatomical_extent_unavailable' in measured['features']['size']['measurement_reason']
    for name in ('color','texture','crack'): assert measured['features'][name]['measurement_reliable']


@pytest.mark.parametrize('blocker', ['candidate_frame_identity_mismatch','overlapping_mask_ownership_conflict','candidate_contains_neighbor_anatomical_evidence'])
def test_ownership_failures_withhold_features_and_overlays(blocker):
    image, mask, meta = specimen()
    meta['feature_mask_blockers'] = [blocker]
    measured = measure_whole_fish(image, mask, meta)
    assert all(not v['measurement_reliable'] and blocker in v['measurement_reason'] for v in measured['features'].values())
    assert not publish_whole_fish_visualizations(measured,CropBounds(0,0,360,280),'whole',1,image_bgr=image,fish_mask=mask)


@pytest.mark.parametrize('part_mode', ['all','body_missing','head_missing','no_parts','rejected'])
def test_every_runtime_parent_gets_full_features_without_required_parts_or_grade(monkeypatch, part_mode):
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service', lambda: Service())
    quality = model()
    selected = parts()
    if part_mode == 'body_missing': selected = [p for p in selected if p.region != 'Body']
    if part_mode == 'head_missing': selected = [p for p in selected if p.region != 'Head']
    if part_mode == 'no_parts': selected = []
    if part_mode == 'rejected':
        from src.inference.part_types import PartDetection
        selected = [PartDetection.from_source_class(9 if p.region=='Body' else 10,.99,p.bbox) for p in selected]
    quality._infer_parts = lambda _: (selected,selected)
    frame = np.random.default_rng(2).integers(50,220,(120,640,3),dtype=np.uint8)
    masks = RuntimeMaskContext(frame,frame_id='each-fish',backend='mobilesam_experimental')
    result = quality.predict_full_frame(frame,PARENTS,stabilize=False,frame_id='each-fish',mask_context=masks)
    assert set(result) == {1,2}
    for identity, (fish, _) in result.items():
        whole = fish.analysis['whole_fish_feature_measurements']
        assert whole['mask_metadata']['parent_track_id'] == identity
        assert all(v['measurement_reliable'] for v in whole['features'].values()), whole
        assert whole['features']['size']['raw_measurements']['fish_length_px'] == pytest.approx(241,abs=2)
        assert 'whole_fish_geometry_overlay' in fish.analysis
        if part_mode == 'no_parts': assert fish.quality is None
        if part_mode == 'rejected': assert fish.quality == 'Rejected'
        body = fish.analysis['body_feature_measurements']['features']['size']
        if part_mode in {'body_missing','no_parts'}: assert not body['measurement_reliable']
        elif body['measurement_reliable']:
            assert whole['features']['size']['raw_measurements']['fish_length_px'] > body['raw_measurements']['body_region_length_px']*1.5
        json.dumps(fish.analysis,allow_nan=False)


def test_exports_viewer_and_scoring_use_whole_protocol_and_reject_body_calibration():
    image, mask, meta = specimen()
    whole = measure_whole_fish(image,mask,meta)
    analysis = {'whole_fish_feature_measurements':whole,'body_feature_measurements':{'features':{'color':{'raw_measurements':{'mean_value':.01}}}}}
    fields = feature_export_values(analysis)
    assert fields['feature_color_mean_value'] == pytest.approx(180/255)
    assert fields['feature_color_scope'] == 'whole_fish_exclusive_native_mask'
    assert fields['feature_size_length_px'] == pytest.approx(241,abs=2)
    source = {'frame_pixels_sha256':meta['frame_pixels_sha256']}
    from dataclasses import replace
    config = replace(load_supporting_fusion_config(), mode='validated')
    observed = measurements(analysis,{},meta,1,source,config)
    assert all(value['measurement_reliable'] for value in observed.values())
    from src.inference.whole_fish_normalization import CALIBRATION_METHODS
    assert all(observed[name]['measurement_method'] == CALIBRATION_METHODS[name] for name in observed)
    assert not calibrated_evidence('color',observed['color'],config,source)['eligible']
    assert WEIGHTS == {'model2':.70,'size':.15,'crack':.05,'color':.05,'texture':.05}
    assert config.weights == {'model2':.60,'size':.04,'crack':.06,'color':.18,'texture':.12}
    script = "const fs=require('fs'),m=require('./frontend/viewer-features.js');console.log(JSON.stringify(m.values(JSON.parse(fs.readFileSync(0,'utf8')))));"
    values = node(script,{'id':1,'analysis':analysis})
    assert values['whole'] and values['length'] == fields['feature_size_length_px']
    assert values['brightness'] == fields['feature_color_mean_value']


def test_maximum_width_is_searched_beyond_the_central_body_region():
    image, mask, metadata = specimen()
    mask[:] = False
    mask[115:166,60:301] = True
    mask[90:191,70:110] = True
    measured = measure_whole_fish(image,mask,metadata)
    size = measured['features']['size']
    assert size['measurement_reliable']
    assert size['raw_measurements']['fish_length_px'] == pytest.approx(241,abs=2)
    assert size['raw_measurements']['max_perpendicular_width_px'] == pytest.approx(101,abs=2)
    assert np.mean(measured['geometry_visualization']['width_axis'],axis=0)[0] < 112  # Outside a central Body ROI.


def test_frame_clipping_preserves_visible_pixels_without_approving_native_ownership(monkeypatch):
    from src.inference.association import ParentAnchor
    class ClippedService(Service):
        def predict(self,parent,box,**options):
            result = super().predict(parent,box,**options)
            native = np.zeros(self.frame.shape[:2],np.uint8)
            cv2.ellipse(native,(80,60),(120,22),0,0,360,1,-1)
            result['mask'] = native.astype(bool)
            return result
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:ClippedService())
    frame = np.full((120,640,3),150,np.uint8)
    context = RuntimeMaskContext(frame,frame_id='clipped',backend='mobilesam_experimental')
    context.prepare_instances([ParentAnchor(1,(0,30,260,90),.99)])
    before = json.dumps(context._experimental.ownership,sort_keys=True)
    assert context.experimental_fish_mask(1,CropBounds(0,0,640,120))[0] is None
    analysis = analyze_whole_fish_context(frame,context,1)
    features = analysis['whole_fish_feature_measurements']['features']
    assert not features['size']['measurement_reliable']
    assert all(features[name]['measurement_reliable'] for name in ('color','texture','crack'))
    assert analysis['whole_fish_mask_overlay']['sample_pixel_count'] > 0
    assert before == json.dumps(context._experimental.ownership,sort_keys=True)
    assert not context._experimental.ownership[1]['ownership_validated']


def test_model2_unavailable_and_detector_only_paths_still_analyze_every_fish(monkeypatch):
    from types import SimpleNamespace
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.yolo_fish_detector import FishDetection
    monkeypatch.setattr(Service,'status',lambda self:{'status':'synthetic'},raising=False)
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:Service())
    frame = np.random.default_rng(17).integers(50,220,(120,640,3),dtype=np.uint8)
    detector = SimpleNamespace(model=object(),detect=lambda _:[FishDetection(p.bbox,p.confidence) for p in PARENTS])
    unavailable = model(); unavailable.model = None
    for quality in (None,unavailable):
        result = StillImageAnalyzer(detector,quality).analyze(frame,segmentation_backend='mobilesam_experimental')
        assert len(result['fish']) == 2
        for fish in result['fish']:
            assert fish['quality'] == 'Ungraded'
            assert all(entry['measurement_reliable'] for entry in fish['analysis']['whole_fish_feature_measurements']['features'].values())


def test_context_cannot_measure_other_frame_pixels_and_optional_failure_preserves_reasons(monkeypatch):
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:Service())
    frame = np.full((120,640,3),150,np.uint8)
    context = RuntimeMaskContext(frame,frame_id='identity',backend='mobilesam_experimental')
    context.prepare_instances(PARENTS)
    wrong = analyze_whole_fish_context(frame.copy(),context,1)
    assert all(not v['measurement_reliable'] and 'source_mask_context_frame_mismatch' in v['measurement_reason']
        for v in wrong['whole_fish_feature_measurements']['features'].values())
    def failure(*args): raise RuntimeError('synthetic optional failure')
    monkeypatch.setattr(context,'whole_fish_feature_mask',failure)
    failed = analyze_whole_fish_context(frame,context,1)
    assert all(not v['measurement_reliable'] and 'whole_fish_mask_processing_failed' in v['measurement_reason']
        for v in failed['whole_fish_feature_measurements']['features'].values())


def test_local_cracks_do_not_require_five_percent_of_the_complete_fish_length():
    image = np.full((140,1100,3),180,np.uint8)
    mask = np.zeros(image.shape[:2],bool); mask[20:120,20:1080] = True
    cv2.line(image,(70,55),(95,65),(20,20,20),3)
    measured = measure_whole_fish(image,mask,{'feature_pixels_reliable':True})
    assert measured['features']['crack']['surface_status'] == 'suspected'
    assert measured['surface_evidence']['minimum_candidate_length_px'] < 26
    assert all(c['estimated_length_px'] < 50 for c in measured['surface_evidence']['locations'])


def test_natural_silhouette_and_hole_boundaries_are_not_rendered_as_cracks():
    image, mask, metadata = specimen()
    image[mask] = 180
    edge = mask & ~cv2.erode(mask.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
    image[edge] = 10
    mask[130:150,175:185] = False
    measured = measure_whole_fish(image,mask,metadata)
    assert measured['features']['crack']['surface_status'] == 'not_detected'
    assert measured['surface_evidence']['boundary_exclusion_px'] > 0
    assert not measured['surface_evidence']['locations']


def test_perpendicular_width_spans_both_owned_sides_of_a_small_internal_hole():
    image, mask, metadata = specimen()
    # Hole on the widest transect, off the centerline. Sampling must preserve
    # the hole, while width remains the external dorsal-to-ventral span.
    mask[122:126,178:182] = False
    measured = measure_whole_fish(image,mask,metadata)
    assert measured['features']['size']['measurement_reliable']
    assert measured['features']['size']['raw_measurements']['max_perpendicular_width_px'] == pytest.approx(49,abs=2)
    assert measured['sample_pixel_count'] == int(mask.sum())


def test_failed_neighbor_prompt_does_not_suppress_a_separate_fish(monkeypatch):
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:Service('failed_first'))
    frame = np.full((120,640,3),150,np.uint8)
    context = RuntimeMaskContext(frame,frame_id='independent',backend='mobilesam_experimental')
    context.prepare_instances(PARENTS)
    failed = analyze_whole_fish_context(frame,context,1)['whole_fish_feature_measurements']
    independent = analyze_whole_fish_context(frame,context,2)['whole_fish_feature_measurements']
    assert all(not v['measurement_reliable'] for v in failed['features'].values())
    assert all(v['measurement_reliable'] for v in independent['features'].values())
    assert independent['mask_metadata']['neighbor_box_pixels_excluded'] == 0


def test_unresolved_neighbor_box_pixels_are_excluded_without_discarding_the_visible_surface(monkeypatch):
    from src.inference.association import ParentAnchor
    class MissingSecond(Service):
        def predict(self,parent,box,**options):
            if parent == 2: return {'status':'unavailable','mask':None,'reason':'synthetic missing prompt'}
            return super().predict(parent,box,**options)
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:MissingSecond())
    frame = np.full((120,640,3),150,np.uint8)
    context = RuntimeMaskContext(frame,frame_id='unknown-neighbor',backend='mobilesam_experimental')
    context.prepare_instances([PARENTS[0],ParentAnchor(2,(260,30,600,90),.99)])
    bounds = CropBounds(0,0,640,120)
    assert context.experimental_fish_mask(1,bounds)[0] is None
    mask, meta = context.whole_fish_feature_mask(1,bounds)
    assert mask is not None and meta['neighbor_box_pixels_excluded'] > 0
    assert not mask[30:90,260:600].any()
    analysis = analyze_whole_fish_context(frame,context,1)
    features = analysis['whole_fish_feature_measurements']['features']
    assert not features['size']['measurement_reliable']
    assert all(features[name]['measurement_reliable'] for name in ('color','texture','crack'))
