"""Whole-fish visual context never changes the graded Body sample."""
from copy import deepcopy
import json

import cv2
import numpy as np
import pytest

from src.api.export import inspection_row
from src.inference.association import ParentAnchor
from src.inference.experimental_segmentation import ExperimentalFrameSegmentation
from src.inference.feature_pixels import whole_fish_visual_pixels
from test_viewer_feature_controls import node


def scene():
    first = np.zeros((100, 240), bool); first[15:85, 10:160] = True; first[30:35, 30:35] = False
    second = np.zeros_like(first); second[10:90, 140:225] = True
    parents = [ParentAnchor(1, (10,15,160,85), .99), ParentAnchor(2, (140,10,225,90), .98)]
    return first, second, parents


def test_full_native_context_preserves_holes_excludes_neighbors_and_never_alters_candidates():
    first, second, parents = scene(); original = first.copy()
    visible, record = whole_fish_visual_pixels(first, parents, {1:{'mask':first},2:{'mask':second}}, 1)
    decoded = np.zeros_like(first)
    for y,left,right in record['support_runs']: decoded[y,left:right] = True
    assert np.array_equal(visible, first & ~second) and np.array_equal(decoded, visible)
    assert np.array_equal(first, original)
    assert not decoded[second].any() and not decoded[30:35,30:35].any()
    assert decoded[16,11] and decoded[84,139]  # Complete silhouette, not an interior Body window.
    assert record['display_only'] and record['ownership_manually_verified'] is False
    assert record['ambiguous_or_neighbor_pixels_excluded'] == int((first & second).sum())


def test_missing_neighbor_mask_withholds_its_box_instead_of_spilling_into_it():
    first, _, parents = scene()
    visible, _ = whole_fish_visual_pixels(first, parents, {1:{'mask':first}}, 1)
    assert not visible[:,140:].any() and visible[16,11]


def report():
    first, second, parents = scene()
    provider = ExperimentalFrameSegmentation(np.zeros((*first.shape,3),np.uint8),'native-fish')
    provider.is_current = lambda: True
    provider.parents = parents
    provider.candidates = {1:{'mask':first,'status':'candidate'},2:{'mask':second,'status':'candidate'}}
    return provider.report(1)


def test_report_and_csv_keep_whole_visual_region_separate_from_body_grading_evidence():
    from test_feature_exports import specimen
    event = specimen(); before = deepcopy(event['analysis']['body_feature_measurements'])
    event['analysis']['segmentation'] = report()
    row = inspection_row(event)
    exported = json.loads(row['segmentation_candidate_evidence'])
    assert exported['mask_overlay']['scope'] == 'whole_fish_sam_visual_context'
    assert exported['overlay_presentation']['cracks'] == 'localized_red_only'
    assert exported['mask_overlay']['display_only']
    assert event['analysis']['body_feature_measurements'] == before
    assert row['feature_color_mean_value'] == .6
    assert row['feature_color_scope'] == 'assigned_body_observation_window'


@pytest.mark.parametrize('change', [{'frame_id':'old'}, {'parent_track_id':2}, {'frame_width_px':241},
    {'visual_pixels_exclusive':False}, {'display_only':False}, {'support_runs':[[10,-1,240]]}])
def test_whole_context_rejects_other_frames_owners_sizes_and_unsafe_support(change):
    overlay = report()['mask_overlay']
    script = "const fs=require('fs'),m=require('./frontend/viewer-features.js'),r=JSON.parse(fs.readFileSync(0,'utf8'));const entry={id:1,sourceParentId:1,segmentation:{mask_overlay:r}};console.log(JSON.stringify(Boolean(m.fishRegion(entry,{frameId:'native-fish',width:240,height:100}))));"
    assert node(script, overlay)
    assert not node(script, {**overlay, **change})


def test_default_context_is_full_fish_and_raw_measurements_remain_untouched():
    overlay = report()['mask_overlay']
    script = "const fs=require('fs'),m=require('./frontend/viewer-features.js'),r=JSON.parse(fs.readFileSync(0,'utf8'));const before=JSON.stringify(r);const context={save(){},restore(){},beginPath(){},rect(){},fill(){},clip(){},moveTo(){},lineTo(){},closePath(){},stroke(){},setLineDash(){}};const shown=m.wholeMask(context,{id:1,segmentation:{mask_overlay:r}},{frameId:'native-fish',width:240,height:100});console.log(JSON.stringify({shown,defaultRegion:m.get('upload').colorMode,unchanged:before===JSON.stringify(r)}));"
    assert node(script, overlay) == {'shown':True, 'defaultRegion':'fish', 'unchanged':True}


def test_fish_selection_uses_full_native_support_and_preserves_holes_and_neighbor_exclusions():
    script="const fs=require('fs'),m=require('./frontend/viewer-features.js'),r=JSON.parse(fs.readFileSync(0,'utf8')),e={id:1,segmentation:{mask_overlay:r}},s={frameId:'native-fish',width:240,height:100};console.log(JSON.stringify([[11,16],[32,32],[150,50]].map(([x,y])=>m.containsFish(e,s,x,y))));"
    assert node(script, report()['mask_overlay']) == [True,False,False]
