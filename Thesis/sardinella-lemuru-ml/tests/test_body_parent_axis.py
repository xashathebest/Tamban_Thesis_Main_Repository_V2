"""Short Body windows require an independent, source-bound longitudinal axis."""
import cv2
import numpy as np
import pytest

from src.inference.body_axis import parent_axis_evidence
from src.inference.body_feature_measurements import measure_body_window


def example(angle=0):
    mask = np.zeros((320,320), np.uint8)
    cv2.ellipse(mask,(160,160),(130,28),angle,0,360,1,-1)
    angle=np.deg2rad(angle); axis=np.array([np.cos(angle),np.sin(angle)])
    yy,xx=np.indices(mask.shape); position=(xx-160)*axis[0]+(yy-160)*axis[1]
    body=mask.astype(bool)&(abs(position)<=18)
    meta={'parent_track_id':7,'frame_id':'axis-source','feature_pixels_reliable':True,
        'body_longitudinal_axis':parent_axis_evidence(mask.astype(bool),7,'axis-source')}
    return np.full((*mask.shape,3),160,np.uint8),body,meta


@pytest.mark.parametrize('angle',[0,30,60,90,135])
def test_short_body_window_uses_parent_orientation_without_claiming_whole_fish_length(angle):
    image,body,meta=example(angle)
    observed=measure_body_window(image,body,meta)
    size=observed['features']['size']; raw=size['raw_measurements']
    assert size['measurement_reliable']
    assert raw['body_axis_basis']=='exclusive_parent_axis'
    assert raw['body_region_length_px']==pytest.approx(37,abs=3)
    assert raw['body_region_max_width_px']==pytest.approx(57,abs=3)
    assert raw['body_width_to_length_ratio']>1
    assert raw['body_width_to_length_ratio']*raw['body_height_to_width_ratio']==pytest.approx(1.)
    assert not meta['body_longitudinal_axis']['full_fish_length_established']


@pytest.mark.parametrize('change',[{'parent_track_id':8},{'frame_id':'old'},{'native_pixels_only':False},
    {'principal_axis_ratio':1.2},{'vector':[10.,0.]}])
def test_unowned_or_uncertain_axis_cannot_approve_a_short_window(change):
    image,body,meta=example()
    meta['body_longitudinal_axis'].update(change)
    assert not measure_body_window(image,body,meta)['features']['size']['measurement_reliable']


def test_body_only_window_keeps_its_existing_orientation_safeguards():
    image,body,meta=example(); meta.pop('body_longitudinal_axis')
    assert not measure_body_window(image,body,meta)['features']['size']['measurement_reliable']


def test_color_and_texture_protocols_are_identical_with_and_without_parent_axis():
    image,body,meta=example(); plain={k:v for k,v in meta.items() if k!='body_longitudinal_axis'}
    first=measure_body_window(image,body,meta); second=measure_body_window(image,body,plain)
    for name in ('color','texture'):
        assert first['features'][name]==second['features'][name]
