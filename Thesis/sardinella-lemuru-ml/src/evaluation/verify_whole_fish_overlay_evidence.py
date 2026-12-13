"""Verify visual masks and unchanged grading against retained real API evidence."""
import argparse
import json
from pathlib import Path

import numpy as np

from src.inference.feature_display import _support
from src.inference.supporting_feature_fusion import load_supporting_fusion_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('results/qa/whole_fish_overlays_20261116'))
    parser.add_argument('--baseline', type=Path, default=Path('results/qa/csv20_live_20261116/actual_api_after_review_match.json'))
    args = parser.parse_args()
    current = json.loads((args.output/'actual_api.json').read_text(encoding='utf-8'))
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    assert current['grade_source_summary'] == baseline['grade_source_summary']
    source = current['inspection_source']; shape = (source['frame_height_px'], source['frame_width_px'])
    def iou(a,b):
        area = max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
        return area/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area)
    masks, checks, matched = [], [], set()
    for fish in current['fish']:
        matches = sorted(((iou(fish['bbox'], old['bbox']),old) for old in baseline['fish']), key=lambda row:row[0], reverse=True)
        overlap, old = matches[0]
        assert overlap >= .99 and matches[1][0] < .5 and old['id'] not in matched
        matched.add(old['id'])
        analysis = fish['analysis']; overlay = analysis['segmentation']['mask_overlay']
        assert overlay['display_only'] and overlay['visual_pixels_exclusive']
        assert overlay['scope'] == 'whole_fish_sam_visual_context'
        assert overlay['parent_track_id'] == fish['id'] and overlay['frame_id'] == source['frame_id']
        mask = _support(overlay, shape) > 0
        assert int(mask.sum()) == overlay['visual_pixel_count']
        assert all(not np.any(mask & neighbor) for neighbor in masks)
        masks.append(mask)
        body = analysis.get('body_window_overlay') or {}
        body_mask = _support(body,shape) if body.get('support_runs') else None
        if body_mask is not None:
            assert not np.any((body_mask > 0) & ~mask)
            assert int(mask.sum()) > int((body_mask > 0).sum())
        for candidate in (analysis.get('body_surface_damage') or {}).get('locations',[]):
            pixels = _support(candidate,shape) > 0
            assert not np.any(pixels & ~mask)
            assert body_mask is not None and not np.any(pixels & (body_mask == 0))
        assert fish['quality'] == old['quality']
        assert analysis['body_feature_measurements']['features'] == old['analysis']['body_feature_measurements']['features']
        checks.append({'fish_id':fish['id'],'baseline_fish_id':old['id'],'bbox_iou':overlap,
            'whole_visual_pixels':int(mask.sum()),'body_sample_pixels':int((body_mask > 0).sum()) if body_mask is not None else None,
            'feature_measurements_identical':True,'cracks_confined_to_fish_and_recorded_body':True})
    config = load_supporting_fusion_config()
    flags = {name:bool(c.get('enabled') and c.get('calibration_validated')) for name,c in config.calibrations.items()}
    assert flags == {'size':False,'color':True,'texture':True,'crack':False}
    report = {'fish':len(checks),'grade_sources_unchanged':True,'all_feature_measurements_identical':True,
        'whole_visual_masks_have_no_shared_pixels':True,'calibration_flags_unchanged':flags,
        'scope':'Whole-fish display context is separate from unchanged Body sampling and grading evidence.', 'fish_checks':checks}
    (args.output/'overlay_measurement_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
