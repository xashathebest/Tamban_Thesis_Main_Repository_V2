"""Independent geometric controls for full-silhouette normal measurements."""
import cv2
import numpy as np
import pytest

from src.inference.whole_fish_measurements import silhouette_geometry


@pytest.mark.parametrize('angle',[0,15,30,45,60,90,135])
def test_oblique_rectangular_tips_do_not_turn_width_into_longitudinal_distance(angle):
    mask=np.zeros((900,900),np.uint8)
    cv2.fillPoly(mask,[cv2.boxPoints(((450,450),(700,120),angle)).astype(np.int32)],1)
    ok,raw,visual,reason=silhouette_geometry(mask.astype(bool))
    assert ok,reason
    assert raw['fish_length_px']==pytest.approx(701,rel=.025)
    assert raw['max_perpendicular_width_px']==pytest.approx(121,abs=3)
    tangent=np.array(visual['width_tangent_unit'])
    normal=np.diff(np.array(visual['width_axis']),axis=0)[0]
    assert np.linalg.norm(tangent)==pytest.approx(1.)
    assert abs(tangent@normal)<1e-6
    assert len(visual['width_profile']['widths_px'])==raw['width_section_count']
    assert np.median(visual['width_profile']['widths_px'])==raw['median_perpendicular_width_px']


def test_forked_terminal_support_does_not_rotate_the_anatomical_normal():
    mask=np.zeros((480,900),np.uint8)
    cv2.fillPoly(mask,[np.array([(100,200),(700,200),(760,160),(730,240),
                               (760,320),(700,280),(100,280)])],1)
    ok,raw,visual,reason=silhouette_geometry(mask.astype(bool))
    assert ok,reason
    assert raw['max_perpendicular_width_px']==pytest.approx(161,abs=3)
    assert raw['median_perpendicular_width_px']==pytest.approx(81,abs=3)
    assert raw['silhouette_area_px']==int(mask.sum())
    assert raw['anatomical_height_to_width_ratio']*raw['anatomical_width_to_length_ratio']==pytest.approx(1.)


@pytest.mark.parametrize('angle',[0,30,90])
def test_curved_tube_uses_local_normals_at_every_native_longitudinal_section(angle):
    mask=np.zeros((800,800),np.uint8)
    x=np.linspace(150,650,501);y=320+80*((x-400)/250)**2
    points=np.rint(np.column_stack((x,y))).astype(np.int32)
    cv2.polylines(mask,[points],False,1,50)
    transform=cv2.getRotationMatrix2D((400,400),angle,1.)
    mask=cv2.warpAffine(mask,transform,(800,800),flags=cv2.INTER_NEAREST)
    ok,raw,visual,reason=silhouette_geometry(mask.astype(bool))
    assert ok,reason
    assert raw['max_perpendicular_width_px']==pytest.approx(51,abs=5)
    assert raw['median_perpendicular_width_px']==pytest.approx(51,abs=4)
    assert visual['width_profile']['fraction'][0]==0.
    assert visual['width_profile']['fraction'][-1]==1.


def test_latest_summary_uses_primary_brightness_and_never_falls_back_to_unrelated_cracks():
    from test_viewer_feature_controls import node
    event={'analysis':{'whole_fish_feature_measurements':{'features':{'color':{
        'measurement_reliable':True,'raw_measurements':{'mean_value':.7}}}},
        'color':{'Whole Fish':{'mean_value':.1}},'body_surface_damage':{
            'status':'suspected','locations':[{'x':1,'y':2,'width':3,'height':4}]}}}
    script=r'''
const fs=require('fs'),vm=require('vm'),source=fs.readFileSync('frontend/app.js','utf8');
for(const name of ['titleCase','formatPercent','analysisFor','finiteNumber','asFraction','scoreText','partFor','partStatus','surfaceDamageEvidence','latestFeatureRows']){
 const start=source.indexOf(`function ${name}(`),next=source.slice(start+1).search(/\n(?:async )?function /);
 vm.runInThisContext(source.slice(start,next<0?source.length:start+1+next));
}
const event=JSON.parse(fs.readFileSync(0,'utf8')),brightness=latestFeatureRows(event)[3][1],suspected=surfaceDamageEvidence(event).suspected;
event.analysis.whole_fish_feature_measurements.features.color.measurement_reliable=false;
console.log(JSON.stringify({brightness,suspected,unavailable:latestFeatureRows(event)[3][1]}));
'''
    result=node(script,event)
    assert result['brightness'].startswith('70')
    assert result['suspected'] is False
    assert result['unavailable']=='Not measured'
