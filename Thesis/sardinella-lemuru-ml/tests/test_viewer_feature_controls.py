"""Viewer controls present evidence without enabling grading policies."""
import json
from pathlib import Path
import shutil
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]


def node(script, payload):
    executable=shutil.which('node')
    if not executable: pytest.skip('Node required')
    result=subprocess.run([executable,'-e',script],cwd=ROOT,input=json.dumps(payload),text=True,capture_output=True,check=True)
    return json.loads(result.stdout)


def test_readout_requires_owned_body_measurements_and_never_replaces_missing_values():
    event={'id':7,'analysis':{'body_feature_measurements':{'mask_metadata':{'parent_track_id':7,'feature_pixels_reliable':True,'body_window_complete':True,'body_window_clipped':False,'native_pixels_modified':False},
        'features':{'size':{'measurement_reliable':True,'raw_measurements':{'body_region_length_px':200.,'body_region_max_width_px':40.,'body_height_to_width_ratio':5.}},
                    'color':{'measurement_reliable':True,'raw_measurements':{'mean_value':.6}}}}}}
    script="const fs=require('fs'),m=require('./frontend/viewer-features.js'),e=JSON.parse(fs.readFileSync(0,'utf8'));const good=m.values(e);e.analysis.body_feature_measurements.mask_metadata.feature_pixels_reliable=false;console.log(JSON.stringify({good,bad:m.values(e)}));"
    result=node(script,event)
    assert result['good']['length']==200 and result['good']['brightness']==.6
    assert result['bad']['brightness'] is None and 'length' not in result['bad']


@pytest.mark.parametrize('change,reason',[
    ({'parent_track_id':8},'ownership'),
    ({'stale_source_frame':True},'stale'),
    ({'context_reliability_reasons':['neighbor_pixels_uncertain']},'neighbor_pixels_uncertain'),
    ({'body_window_clipped':True},'clipped'),
])
def test_readout_withholds_values_when_owner_or_context_is_unreliable(change,reason):
    metadata={'parent_track_id':7,'feature_pixels_reliable':True,'body_window_complete':True,'body_window_clipped':False,'native_pixels_modified':False}
    event={'id':7,'analysis':{'body_feature_measurements':{'mask_metadata':{**metadata,**change},'features':{
        'size':{'measurement_reliable':True,'raw_measurements':{'body_region_length_px':200}},
        'color':{'measurement_reliable':True,'raw_measurements':{'mean_value':.6}}}}}}
    result=node("const fs=require('fs'),m=require('./frontend/viewer-features.js');console.log(JSON.stringify(m.values(JSON.parse(fs.readFileSync(0,'utf8')))));",event)
    assert 'length' not in result and result['brightness'] is None
    assert reason in result['sizeReason'] and reason in result['brightnessReason']


def test_readout_matches_original_owner_for_renumbered_source_fish():
    event={'id':2,'source_parent_id':17,'analysis':{'body_feature_measurements':{
        'mask_metadata':{'parent_track_id':17,'feature_pixels_reliable':True,'body_window_complete':True,'body_window_clipped':False,'native_pixels_modified':False},
        'features':{'color':{'measurement_reliable':True,'raw_measurements':{'mean_value':.6}}}}}}
    result=node("const fs=require('fs'),m=require('./frontend/viewer-features.js');console.log(JSON.stringify(m.values(JSON.parse(fs.readFileSync(0,'utf8')))));",event)
    assert result['brightness']==.6


@pytest.mark.parametrize('change',[{'frame_id':'other'},{'parent_track_id':8},{'feature_pixels_reliable':False},{'coordinate_space':'crop_local'}])
def test_overlay_rejects_stale_frames_foreign_fish_and_unreliable_support(change):
    record={'frame_id':'one','parent_track_id':7,'feature_pixels_reliable':True,'coordinate_space':'original_frame'}
    script="const fs=require('fs'),m=require('./frontend/viewer-features.js'),d=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify(m.evidence(d,{id:7,sourceParentId:7},{frameId:'one'})));"
    assert node(script,record)
    assert not node(script,{**record,**change})


def test_photo_and_camera_have_visible_feature_controls_and_brightness_is_display_only():
    html=(ROOT/'frontend/index.html').read_text(encoding='utf-8')
    assert 'data-viewer-features="upload"' in html and 'data-viewer-features="live"' in html
    assert 'id="upload-mask-brightness"' in html and 'id="fish-zoom-brightness"' in html
    script=(ROOT/'frontend/viewer-features.js').read_text(encoding='utf-8')
    assert 'Math.max(pixels.data[i],pixels.data[i+1],pixels.data[i+2])' in script
    assert 'context.clip(\'evenodd\')' in script
    assert 'do not change grades or camera exposure' in script


def test_texture_outline_uses_reliable_feature_pixels_instead_of_display_context():
    record={'frame_id':'one','parent_track_id':7,'feature_pixels_reliable':True,
        'coordinate_space':'original_frame','frame_width_px':100,'frame_height_px':80,
        'support_runs':[[10,10,20]],'contours':[[[10,10],[20,10],[20,11],[10,11]]]}
    entry={'id':7,'analysis':{'whole_fish_feature_measurements':{'features':{'texture':{'measurement_reliable':True}}},
        'whole_fish_mask_overlay':record}}
    script="""
const fs=require('fs'),m=require('./frontend/viewer-features.js'),entry=JSON.parse(fs.readFileSync(0,'utf8'));
const calls=[],context=new Proxy({},{get:(_,key)=>(...args)=>calls.push([key,...args]),set:()=>true});
const source={frameId:'one',width:100,height:80};
const valid=m.texture(context,entry,source);
entry.analysis.whole_fish_feature_measurements.features.texture.measurement_reliable=false;
const unavailable=m.texture(context,entry,source);
entry.analysis.whole_fish_feature_measurements.features.texture.measurement_reliable=true;
entry.analysis.whole_fish_mask_overlay.frame_id='stale';
console.log(JSON.stringify({valid,unavailable,stale:m.texture(context,entry,source),rects:calls.filter(c=>c[0]==='rect')}));
"""
    result=node(script,entry)
    assert result=={'valid':True,'unavailable':False,'stale':False,'rects':[['rect',10,10,10,1]]}
