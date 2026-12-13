import numpy as np
import pytest
from src.inference.feature_display import draw_current_features


def records():
    from src.inference.feature_pixels import mask_runs
    common={'frame_id':20,'parent_track_id':3,'coordinate_space':'original_frame','feature_pixels_reliable':True}
    whole=np.zeros((40,50),bool);whole[2:37,2:46]=True;whole[12:23,15:26]=False
    return {'segmentation':{'mask_overlay':{**common,'frame_width_px':50,'frame_height_px':40,
            'visual_pixels_exclusive':True,'display_only':True,'scope':'whole_fish_sam_visual_context','support_runs':mask_runs(whole)}},
        'body_window_overlay':{**common,'contours':[[[5,5],[35,5],[35,30],[5,30]],[[15,12],[25,12],[25,22],[15,22]]]},
        'body_geometry_overlay':{**common,'centerline':[[5,17],[20,17],[35,17]],'width_axis':[[20,5],[20,30]],'length_px':31.,'width_px':26.},
        'body_surface_damage':{**common,'status':'suspected','locations':[{'contours':[[[8,15],[13,15],[13,18],[8,18]]]}]}}


def test_brightness_shows_subtle_sample_support_and_preserves_holes_background_and_input():
    source=np.zeros((40,50,3),np.uint8);source[:]=(50,200,100);before=source.copy();target=source.copy()
    used=draw_current_features(source,target,records(),20,3,{'fish_brightness':True})
    assert used['brightness'] and not used['cracks']
    assert np.array_equal(source,before)
    assert np.array_equal(target[8,8],(.88*source[8,8]+.12*np.array((180,214,39))).astype(np.uint8))
    assert not np.array_equal(target[3,40],source[3,40])  # Full silhouette beyond the Body window.
    assert len(set(target[8,8])) > 1  # original texture/color is not replaced by grayscale
    assert np.array_equal(target[17,20],source[17,20])
    assert np.array_equal(target[1,1],source[1,1])


def test_current_native_surface_mask_and_geometry_render_without_inference():
    source=np.full((40,50,3),120,np.uint8);target=source.copy()
    used=draw_current_features(source,target,records(),20,3,{'damage_overlays':True,'fish_measurements':True})
    assert used['cracks'] and used['measurements']
    assert not np.array_equal(target,source)
    assert target[15,10,2]>target[15,10,0]
    assert np.array_equal(target[16,10],source[16,10])  # Thin localized markings, not a filled crack box.


@pytest.mark.parametrize('frame,parent',[(21,3),(20,4),(None,3)])
def test_old_frame_or_other_fish_never_receives_current_layers(frame,parent):
    source=np.full((40,50,3),120,np.uint8);target=source.copy()
    used=draw_current_features(source,target,records(),frame,parent,{'damage_overlays':True,'fish_measurements':True,'fish_brightness':True})
    assert not any(used.values()) and np.array_equal(target,source)


def test_settings_off_preserve_pixels_and_out_of_bounds_polygons_are_not_drawn():
    source=np.full((40,50,3),120,np.uint8);target=source.copy()
    assert not any(draw_current_features(source,target,records(),20,3,{}).values())
    data=records();data['segmentation']['mask_overlay']['support_runs'][0]=[2,-100,50]
    assert not draw_current_features(source,target,data,20,3,{'fish_brightness':True})['brightness']
    assert np.array_equal(source,target)
