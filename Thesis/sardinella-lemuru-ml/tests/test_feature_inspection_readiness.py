"""Grading provenance, geometry consistency and honest display availability."""
from copy import deepcopy
import pytest

from src.inference.measurement_readiness import size_issues
from test_viewer_feature_controls import node


def size_record():
    raw={'fish_length_px':100.,'max_perpendicular_width_px':21.,'median_perpendicular_width_px':19.,
         'anatomical_height_to_width_ratio':100/21,'anatomical_width_to_length_ratio':.21}
    geometry={'width_axis':[[50.,30.],[50.,50.]],'width_tangent_unit':[1.,0.]}
    return raw,geometry


def test_geometry_gates_reject_retired_width_ratios_and_longitudinal_transects():
    raw,geometry=size_record()
    assert not size_issues(raw,'whole_fish_native_centerline_normals_v2',geometry)
    assert 'retired' in size_issues(raw,'whole_fish_native_centerline_normals_v1',geometry)[0]
    assert 'ratios' in size_issues({**raw,'anatomical_width_to_length_ratio':.8},'v2',geometry)[0]
    assert 'perpendicular' in size_issues(raw,'v2',{**geometry,'width_tangent_unit':[0.,1.]})[0]
    assert 'transect' in size_issues({**raw,'max_perpendicular_width_px':80.,'anatomical_width_to_length_ratio':.8,
        'anatomical_height_to_width_ratio':1.25},'v2',geometry)[0]


@pytest.mark.parametrize('meta,reason,expected',[
    ({'clipped':True},'complete_anatomical_extent_unavailable_clipped_or_ownership_pixels_excluded','fish is clipped'),
    ({'shared_pixels_excluded':15},'complete_anatomical_extent_unavailable_clipped_or_ownership_pixels_excluded','ownership pixels'),
    ({'feature_mask_blockers':['overlapping_mask_ownership_conflict']},'mask_failed','Overlapping fish'),
    ({'feature_mask_blockers':['native_mask_geometry_checks_failed']},'ownership_failed','ownership validation failed'),
    ({},'per_fish_segmentation_unavailable','segmentation is unavailable'),
    ({},'current_exclusive_whole_fish_source_unavailable','exclusive whole-fish source is unavailable'),
    ({'stale_source_frame':True},'source_frame_mismatch','stale or shared pixels'),
])
def test_measurement_ui_explains_specific_failure_without_inventing_dimensions(meta,reason,expected):
    event={'id':1,'analysis':{'whole_fish_feature_measurements':{'mask_metadata':meta,
        'features':{'size':{'measurement_reliable':False,'measurement_reason':reason,'raw_measurements':{}}}}}}
    result=node("const fs=require('fs'),m=require('./frontend/viewer-features.js');console.log(JSON.stringify(m.measurementAvailability(JSON.parse(fs.readFileSync(0,'utf8')))));",event)
    assert not result['available'] and expected in result['message']
    if meta.get('shared_pixels_excluded'):assert 'fish is clipped' not in result['message']


def test_stale_producer_protocol_is_not_relabelled_as_the_active_calibration():
    from src.inference.supporting_feature_fusion import load_supporting_fusion_config,measurements
    from test_whole_fish_strategy import patterned_fish
    from src.inference.whole_fish_measurements import measure_whole_fish
    image,mask=patterned_fish();meta={'parent_track_id':1,'frame_id':'native','frame_pixels_sha256':'a'*64,
        'native_pixels_modified':False,'feature_pixels_reliable':True}
    whole=measure_whole_fish(image,mask,meta)
    whole['calibration_features']['color']['measurement_method']='retired_color_protocol'
    observed=measurements({'whole_fish_feature_measurements':whole},{},meta,1,
        {'frame_pixels_sha256':'a'*64},load_supporting_fusion_config())
    assert not observed['color']['measurement_reliable']
    assert observed['color']['measurement_method']=='retired_color_protocol'
    assert observed['color']['measurement_reason']=='measurement_producer_protocol_missing_or_mismatched'


def test_bad_width_is_withheld_even_if_a_producer_marks_it_reliable():
    from src.inference.supporting_feature_fusion import load_supporting_fusion_config,measurements
    from test_whole_fish_strategy import patterned_fish
    from src.inference.whole_fish_measurements import measure_whole_fish
    image,mask=patterned_fish();meta={'parent_track_id':1,'frame_id':'native','frame_pixels_sha256':'a'*64,
        'native_pixels_modified':False,'feature_pixels_reliable':True}
    whole=measure_whole_fish(image,mask,meta)
    whole['calibration_features']['size']['raw_measurements']['anatomical_width_to_length_ratio']=100.
    observed=measurements({'whole_fish_feature_measurements':whole},{},meta,1,
        {'frame_pixels_sha256':'a'*64},load_supporting_fusion_config())
    assert not observed['size']['measurement_reliable'] and observed['size']['measurement_issues']


def test_label_placement_uses_background_and_defers_when_no_background_is_clear():
    script=r'''
const m=require('./frontend/viewer-features.js'),source={width:200,height:120,frameId:'one'};
const entry={id:1,bbox:[50,40,100,80],analysis:{whole_fish_mask_overlay:{frame_id:'one',parent_track_id:1,coordinate_space:'original_frame',feature_pixels_reliable:true,
 support_runs:Array.from({length:40},(_,i)=>[40+i,50,100])}}};
const points=[[50,60],[99,60]],neighbor={id:2,bbox:[0,0,50,120]};
const label=m.labelPlacement(points,45,16,source,[entry,neighbor]);
const none=m.labelPlacement(points,45,16,source,[{id:3,bbox:[0,0,200,120]}]);
console.log(JSON.stringify({label,none}));
'''
    result=node(script,{})
    assert result['label']['x']>=100 and result['none'] is None
