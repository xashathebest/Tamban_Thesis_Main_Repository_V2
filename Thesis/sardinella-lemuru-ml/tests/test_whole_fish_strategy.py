"""Normalization, label provenance, independent splits and true crop recovery."""
from copy import deepcopy
from dataclasses import replace

import cv2
import numpy as np
import pytest

from src.inference.whole_fish_measurements import measure_whole_fish
from src.inference.whole_fish_normalization import CALIBRATION_METHODS,NORMALIZATION_ID
from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256
from src.inference.model2_crop_recovery import recover_missing_parts
from src.inference.anatomical_clipping import anatomical_clipping
from src.inference.association import ParentAnchor,PartAssociation
from src.inference.part_types import PartDetection
from src.inference.preprocessing import RuntimeMaskContext
from test_experimental_segmentation_pipeline import Service,PARENTS,model,parts


def patterned_fish():
    mask=np.zeros((150,340),np.uint8);cv2.ellipse(mask,(170,75),(140,35),0,0,360,1,-1)
    yy,xx=np.indices(mask.shape);value=(80+((xx//4+yy//4)%2)*60).astype(np.uint8)
    image=np.stack((value//2,value,value),axis=2)
    return image,mask.astype(bool)


def normalized(image,mask,**meta):
    return measure_whole_fish(image,mask,{'feature_pixels_reliable':True,**meta})


def test_chromaticity_and_texture_normalization_remove_scalar_exposure_and_keep_native_readouts():
    image,mask=patterned_fish()
    before=normalized(image,mask);after=normalized(image//2,mask)
    assert before['features']['color']['raw_measurements']['mean_value']>after['features']['color']['raw_measurements']['mean_value']
    for name in ('color','texture','crack'):
        assert before['calibration_features'][name]['measurement_reliable']
        a,b=before['calibration_features'][name]['raw_measurements'],after['calibration_features'][name]['raw_measurements']
        for key in a:
            if key.startswith(('chromatic_','normalized_','relative_','hue_')):
                assert a[key]==pytest.approx(b[key],abs=.015),key
    assert before['normalization']['protocol']==NORMALIZATION_ID
    assert before['features']['color']['measurement_method']!=CALIBRATION_METHODS['color']


def test_normalized_texture_is_comparable_after_native_resolution_change():
    image,mask=patterned_fish();first=normalized(image,mask)
    second=normalized(cv2.resize(image,None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST),
        cv2.resize(mask.astype(np.uint8),None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST).astype(bool))
    a,b=first['calibration_features']['texture']['raw_measurements'],second['calibration_features']['texture']['raw_measurements']
    assert a['normalized_glcm_homogeneity']==pytest.approx(b['normalized_glcm_homogeneity'],abs=.06)
    assert first['normalization']['canonical_length_px']==second['normalization']['canonical_length_px']==128
    assert not first['normalization']['upsampling'] and not second['normalization']['upsampling']


def test_partial_extent_and_bad_exposure_have_independent_normalization_reasons():
    image,mask=patterned_fish();partial=normalized(image,mask,clipped=True)
    assert not partial['calibration_features']['size']['measurement_reliable']
    assert partial['calibration_features']['color']['measurement_reliable']
    dark=normalized(np.zeros_like(image),mask)
    assert dark['features']['color']['measurement_reliable']
    assert all(not dark['calibration_features'][name]['measurement_reliable'] for name in ('color','texture','crack'))
    assert 'exposure' in dark['calibration_features']['color']['measurement_reason']


def crop_scene(monkeypatch):
    monkeypatch.setattr('src.inference.mobilesam_backend.get_mobilesam_service',lambda:Service())
    image=np.full((120,640,3),160,np.uint8)
    context=RuntimeMaskContext(image,frame_id='crop-recovery',backend='mobilesam_experimental')
    initial=[p for p in parts() if p.region=='Body']
    associations=[PartAssociation(part,'ASSIGNED',1 if part.center[0]<320 else 2,.9,1.,()) for part in initial]
    context.prepare_instances(PARENTS,initial,associations)
    return image,context,initial,associations


def test_retry_translates_real_parts_preserves_confidence_and_does_not_replace_existing_body(monkeypatch):
    image,context,initial,associations=crop_scene(monkeypatch)
    seen=[]
    def infer(crop):
        seen.append(crop.copy())
        # Native fish starts at (30,38), a 29px context margin is retained,
        # then synthetic padding adds another 29px: origin=(-28,-20).
        head=PartDetection.from_source_class(1,.81,(68,74,93,86))
        body=PartDetection.from_source_class(6,.99,(110,72,220,88))
        return [head,body],[head,body]
    recovered,assigned,_,report=recover_missing_parts(image,PARENTS,initial,associations,context,infer,selected_ids={1})
    assert len(seen)==1 and len(recovered)==len(initial)+1
    assert recovered[:len(initial)]==initial
    assert recovered[-1].region=='Head' and recovered[-1].confidence==.81
    assert 35<recovered[-1].bbox[0]<50
    assert assigned[-1].track_id==1 and report[1]['status']=='recovered'
    assert report[1]['checkpoint_changed'] is False
    original=context._experimental.candidates[1]['mask']
    context.prepare_instances(PARENTS,recovered,assigned,ownership_only=True,additional_parts=True)
    assert context._experimental.candidates[1]['mask'] is original


def test_retry_ignores_weak_head_and_excludes_synthetic_pixels_from_raw_evidence(monkeypatch):
    image, context, initial, associations = crop_scene(monkeypatch)
    weak = PartDetection.from_source_class(1, .20, (40, 54, 65, 66))
    associations.append(PartAssociation(weak, 'ASSIGNED', 1, .9, 1., ()))
    accepted = PartDetection.from_source_class(1, .81, (68, 74, 93, 86))
    padding = PartDetection.from_source_class(1, .99, (17, 72, 26, 83))
    recovered, assigned, raw, reports = recover_missing_parts(image, PARENTS, [*initial, weak], associations,
        context, lambda _: ([accepted, padding], [accepted, padding]), threshold=.25, selected_ids={1})
    assert reports[1]['missing_before'] == ['Head']
    assert reports[1]['status'] == 'recovered'
    assert reports[1]['rejected'] == [{'region': 'Head', 'reason': 'part_extends_into_synthetic_padding'}]
    assert raw == [recovered[-1]] and assigned[-1].part == recovered[-1]
    assert recovered[-1].confidence == .81


def test_retry_cannot_submit_a_body_at_the_same_center_as_an_existing_head(monkeypatch):
    image, context, initial, _ = crop_scene(monkeypatch)
    body = initial[0]
    head = PartDetection.from_source_class(1, .90, body.bbox)
    existing = PartAssociation(head, 'ASSIGNED', 1, .9, 1., ())
    # The crop-scene fixture pads the native source with origin (-28, -20).
    retry = replace(body, bbox=tuple(value + (28, 20)[index % 2] for index, value in enumerate(body.bbox)))
    recovered, assigned, _, reports = recover_missing_parts(
        image, PARENTS, [head], [existing], context, lambda _: ([retry], [retry]), selected_ids={1})
    assert recovered == [head] and assigned == [existing]
    assert reports[1]['missing_after'] == ['Body']
    assert reports[1]['rejected'] == [{'region': 'Body', 'reason': 'required_anatomical_group_inconsistent'}]


@pytest.mark.parametrize(
    ("source_id", "stabilize", "override", "should_retry"),
    [
        ("uploaded_photo", False, None, True),
        ("uploaded_photo", False, "0", False),
        ("uploaded_video", False, None, True),
        ("uploaded_video", False, "1", True),
        ("live_camera", True, None, True),
    ],
)
def test_full_frame_retries_missing_head_in_each_mode_unless_disabled(
    monkeypatch, source_id, stabilize, override, should_retry,
):
    image, context, initial, _ = crop_scene(monkeypatch)
    if override is None:
        monkeypatch.delenv("FISH_MODEL2_CROP_RETRY", raising=False)
    else:
        monkeypatch.setenv("FISH_MODEL2_CROP_RETRY", override)
    quality = model()
    head = PartDetection.from_source_class(1, .81, (68, 74, 93, 86))
    calls = []

    def infer(frame, *, image_size=None):
        calls.append(image_size)
        detections = initial if frame.shape == image.shape else [head]
        return detections, detections

    quality._infer_parts = infer
    observation, _ = quality.predict_full_frame(
        image, PARENTS, stabilize=stabilize, frame_id=context.frame_id,
        grade_track_ids={1}, source_context=source_id, mask_context=context,
    )[1]

    assert calls == ([None, max(1024, quality.image_size)] if should_retry else [None])
    recovery = observation.analysis["quality_inference"]["association"]["crop_recovery"]
    assert recovery["status"] == ("recovered" if should_retry else "not_needed")
    assert observation.analysis["final_grade"] == ("Class A" if should_retry and not stabilize else "Ungraded")
    assert {part.region: part.confidence for part in observation.parts} == (
        {"Body": .9, "Head": .81} if should_retry else {"Body": .9}
    )


def test_retry_does_not_accept_padding_or_ambiguous_owned_anatomy(monkeypatch):
    image,context,initial,associations=crop_scene(monkeypatch)
    head=PartDetection.from_source_class(1,.9,(0,0,10,10))
    recovered,_,_,report=recover_missing_parts(image,PARENTS,initial,associations,context,lambda _:([head],[head]),selected_ids={1})
    assert recovered==initial and not report[1]['accepted']
    ambiguous=PartAssociation(head,'AMBIGUOUS',None,None,None,(),ambiguous_track_ids=(1,2))
    def forbidden(_):raise AssertionError('Ambiguous source must not be overwritten')
    recovered,_,_,report=recover_missing_parts(image,PARENTS,initial,[*associations,ambiguous],context,forbidden)
    assert recovered==initial and report[1]['reason']=='existing_required_part_ownership_ambiguous'


def test_retry_rejects_synthetic_padding_even_when_box_is_inside_original_frame(monkeypatch):
    image,context,initial,associations=crop_scene(monkeypatch)
    # The real crop starts at x=1, but synthetic padding maps to x=0, which
    # is still inside the full frame. Most of this box and its center are on
    # the fish, so ownership alone cannot reject the synthetic portion.
    head=PartDetection.from_source_class(1,.9,(28,65,98,90))
    recovered,_,_,report=recover_missing_parts(image,PARENTS,initial,associations,context,
        lambda _:([head],[head]),selected_ids={1})
    assert recovered==initial
    assert report[1]['rejected']==[{'region':'Head','reason':'part_extends_into_synthetic_padding'}]


def test_head_side_is_distinct_from_tail_side_clipping_and_does_not_approve_rejection():
    mask=np.zeros((80,260),bool);mask[20:60,:230]=True
    head=PartDetection.from_source_class(1,.95,(190,25,225,55))
    result=anatomical_clipping(mask,[head],{'native_frame_shape':[80,260]})
    assert result['whole_fish_frame_contact'] and result['tail_side_frame_contact']
    assert result['head_side_frame_contact'] is False and result['headless_rejection_approved'] is False
    unknown=anatomical_clipping(mask,[],{'native_frame_shape':[80,260]})
    assert unknown['head_side_frame_contact'] is None


def test_clipping_polarity_is_identical_in_native_and_offset_crop_coordinates():
    mask=np.zeros((400,600),bool);mask[120:160,350:600]=True
    head=PartDetection.from_source_class(1,.95,(365,125,395,155))
    native=anatomical_clipping(mask,[head],{'native_frame_shape':[400,600]})
    cropped=anatomical_clipping(mask[100:180,330:600],[head],
        {'native_frame_shape':[400,600],'crop_bounds':[330,100,600,180]})
    assert native['tail_side_frame_contact'] and native['head_side_frame_contact'] is False
    assert cropped==native
    local_head=replace(head,bbox=tuple(v-(330 if i%2==0 else 100) for i,v in enumerate(head.bbox)))
    metadata={'native_frame_shape':[400,600],'crop_bounds':[330,100,600,180]}
    local=anatomical_clipping(mask[100:180,330:600],[local_head],metadata,parts_coordinate_space='mask_local')
    assert local==native
    from src.inference.head_integrity import assess_head_integrity
    report=assess_head_integrity(mask[100:180,330:600],[local_head],mask_metadata=metadata)
    assert all(report['clipping_checks'][key]==value for key,value in native.items())


def test_group_or_original_image_leakage_is_rejected_and_test_is_not_reassigned():
    from src.evaluation.build_whole_fish_calibration import split_records
    row={'specimen_id':'synthetic','grade':'Class A','source_split':'train','capture_group':'same',
        'image_sha256':'a'*64,'label_scope':'annotator_verified_whole_fish_grade',
        'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256}
    with pytest.raises(ValueError,match='crosses'):
        split_records([row,{**row,'source_split':'test'}])
    cohorts,_=split_records([{**row,'source_split':'test'}])
    assert not cohorts['reference'] and not cohorts['validation'] and len(cohorts['test'])==1


def test_whole_fish_label_and_measurement_protocol_cannot_be_fabricated_from_body_data():
    from src.evaluation.build_whole_fish_calibration import split_records
    row={'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,'label_scope':'annotator_body_quality'}
    cohorts,excluded=split_records([row])
    assert not any(cohorts.values()) and excluded['whole_fish_label_provenance_missing']==1


@pytest.mark.parametrize('evidence',['independent_headless','rejected_body'])
def test_crop_retry_cannot_defeat_existing_rejection_evidence(monkeypatch,evidence):
    image,context,initial,associations=crop_scene(monkeypatch)
    if evidence=='rejected_body':
        initial=[PartDetection.from_source_class(9,p.confidence,p.bbox) for p in initial]
        associations=[replace(row,part=part) for row,part in zip(associations,initial)]
    else:
        monkeypatch.setattr('src.inference.head_integrity.assess_head_integrity',lambda *a,**kw:{'classification':'confirmed_head_missing','grade_effect':'reject'})
    def forbidden(_):raise AssertionError('Rejected evidence must not be overwritten by a new crop Head')
    recovered,_,_,report=recover_missing_parts(image,PARENTS,initial,associations,context,forbidden)
    assert recovered==initial
    assert all('preserved' in row['reason'] for row in report.values())


def test_active_reference_protocol_matches_and_failed_statistics_cannot_be_enabled():
    from src.inference.supporting_feature_fusion import load_supporting_fusion_config,validate_reference,measurements,calibrated_evidence
    image,mask=patterned_fish();meta={'parent_track_id':1,'frame_id':'synthetic','native_pixels_modified':False,
        'feature_pixels_reliable':True,'frame_pixels_sha256':'a'*64}
    whole=measure_whole_fish(image,mask,meta);cfg=load_supporting_fusion_config()
    observed=measurements({'whole_fish_feature_measurements':whole},{},meta,1,{'frame_pixels_sha256':'a'*64},cfg)
    for name,calibration in cfg.calibrations.items():
        assert calibration['measurement_method']==CALIBRATION_METHODS[name]
        assert not calibration['enabled'] and not calibration['calibration_validated']
        invalid={**deepcopy(calibration),'enabled':True,'calibration_validated':True}
        with pytest.raises(ValueError,match='holdout validation did not pass'):validate_reference(name,invalid)
    result=calibrated_evidence('color',observed['color'],cfg,{'source_id':'uploaded_photo'})
    assert result['calibration_protocol_matches']
    assert result['reason']=='class_calibration_failed_acquisition_holdout_validation'


def test_reference_class_weights_do_not_count_augmentation_or_large_classes_as_more_evidence():
    from src.inference.supporting_feature_fusion import balanced_reference_weights
    rows=[{'grade':'Class A','capture_group':'A'}]*20+[{'grade':'Class B','capture_group':'B'}]+[
        {'grade':'Class C','capture_group':'C1'},{'grade':'Class C','capture_group':'C2'}]
    weights=balanced_reference_weights(rows)
    totals={grade:sum(w for r,w in zip(rows,weights) if r['grade']==grade) for grade in ('Class A','Class B','Class C')}
    assert totals['Class A']==pytest.approx(totals['Class B'])==pytest.approx(totals['Class C'])


def test_validation_weights_each_source_within_class_independently_of_other_class_counts():
    from src.evaluation.build_whole_fish_calibration import balanced_loss
    rows=[{'grade':'Class A','capture_group':'mixed'}, {'grade':'Class A','capture_group':'clean'},
          {'grade':'Class B','capture_group':'mixed'}, {'grade':'Class C','capture_group':'other'}]
    predicted=np.array([[0.,1.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]])
    repeated=rows+[rows[2]]*20
    scores=np.concatenate((predicted,np.tile(predicted[2],(20,1))))
    # Only one of the two A source groups is wrong; B and C are correct.
    assert balanced_loss(rows,predicted)==pytest.approx(1/3)
    assert balanced_loss(repeated,scores)==pytest.approx(balanced_loss(rows,predicted))


def density_fixture():
    from src.inference.whole_fish_distributions import fit_density
    from src.evaluation.build_whole_fish_calibration import validate_model
    grades=('Class A','Class B','Class C');key='chromatic_red_green_log_ratio'
    def row(grade,index,value):
        import hashlib
        return {'specimen_id':f'synthetic:{grade}:{index}','grade':grade,'capture_group':f'{grade}:{index}',
            'image_sha256':hashlib.sha256(f'{grade}:{index}'.encode()).hexdigest(),
            'annotation_reference':'synthetic software fixture; not real annotations','reviewer':'software-fixture',
            'annotation_verified':True,'measurement_validated':True,'ownership_validated':True,'metrics':{key:value}}
    reference=[row(g,i,.1+.4*j) for j,g in enumerate(grades) for i in range(4)]
    held=[row(g,i,.1+.4*j) for j,g in enumerate(grades) for i in range(10,13)]
    model=fit_density(reference,[key]);checked=validate_model(model,held,bootstrap=30)
    cfg={'enabled':True,'calibration_validated':True,'measurement_method':CALIBRATION_METHODS['color'],
        'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,'normalization_protocol':NORMALIZATION_ID,
        'label_scope':'annotator_verified_whole_fish_grade','calibration_id':'synthetic-density-only','source_id':'fixture-camera',
        'supported_visibility_scopes':['complete'],'evidence_model':model,'class_balanced':True,'source_balanced':True,
        'prior_strength':1.,'class_prior':{g:1/3 for g in grades},'bins':[{'ranges':{key:[.09,.91]}}],
        'reference_records':reference,'validation_records':held,'validation_metrics':checked,
        'review_provenance':{'reviewer':'software-fixture','review_reference':'synthetic','validation_report':'software arithmetic only'}}
    return cfg


def test_verified_density_can_resolve_borderline_support_without_changing_weights_or_headless_gates():
    from src.inference.supporting_feature_fusion import SupportingFusionConfig,apply_supporting_fusion,WEIGHTS
    from src.inference.grading_policy import GradingPolicy
    from test_development_feature_support import inputs
    cfg=SupportingFusionConfig(enabled=True,calibrations={'color':density_fixture()})
    original,damage,metadata=inputs(.51)
    metadata.update(frame_id='synthetic',frame_pixels_sha256='a'*64)
    original.analysis['whole_fish_feature_measurements']={'mask_metadata':metadata,
        'calibration_features':{'color':{'measurement_reliable':True,'measurement_method':CALIBRATION_METHODS['color'],'raw_measurements':{'chromatic_red_green_log_ratio':.9},
            'measurement_reason':'synthetic_separable_reference_density'}},
        'normalization':{'protocol':NORMALIZATION_ID,'visibility_scope':'complete'}}
    source={'source_id':'fixture-camera','frame_pixels_sha256':'a'*64}
    result=apply_supporting_fusion(original,damage,metadata,cfg,GradingPolicy(),source_context=source)
    assert result.quality=='Class C'
    report=result.analysis['supporting_feature_fusion']
    assert report['configuration']['weights']==WEIGHTS
    assert report['components']['color']['eligible'] and report['contribution_applied']
    protected=replace(original,quality='Rejected')
    assert apply_supporting_fusion(protected,damage,metadata,cfg,GradingPolicy(),source_context=source).quality=='Rejected'
    wrong=apply_supporting_fusion(original,damage,metadata,cfg,GradingPolicy(),source_context={**source,'frame_pixels_sha256':'b'*64})
    assert wrong.quality==original.quality


def test_density_rejects_nonfinite_parameters_and_unrepresented_measurements():
    from src.inference.whole_fish_distributions import density_prediction,validate_density
    cfg=density_fixture();model=cfg['evidence_model']
    probability,covered=density_prediction(model,{'chromatic_red_green_log_ratio':1000})
    assert not covered and np.allclose(probability,[1/3]*3)
    bad={**model,'temperature':float('nan')}
    with pytest.raises(ValueError):validate_density(bad,{'chromatic_red_green_log_ratio'})


def test_monitor_presents_actual_whole_fish_class_distributions():
    from test_viewer_feature_controls import node
    ranges={'Class A':{'records':10,'capture_groups':5,'metrics':{'normalized_glcm_entropy':{
        'available':True,'q05':1.,'median':2.,'q95':3.,'records':10,'capture_groups':5}}}}
    script="const fs=require('fs'),m=require('./frontend/feature-monitor.js');console.log(JSON.stringify(m.referenceDistributionRows(JSON.parse(fs.readFileSync(0,'utf8')))));"
    assert node(script,ranges)==[['Class A','normalized glcm entropy',1,2,3,10,5]]


def test_evaluation_never_counts_one_prediction_as_two_verified_fish():
    from src.evaluation.evaluate_whole_fish_strategy import match_instances
    parents=[ParentAnchor(1,(10,10,100,100),1.),ParentAnchor(2,(12,12,102,102),1.)]
    result={'fish':[{'id':1,'bbox':[10,10,100,100],'quality':'Class A'}]}
    assert match_instances(parents,result)=={}
