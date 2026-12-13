"""Audit fish pixel ownership, measurements, exports and overlays after inference.

Reads retained inference output; never changes labels, history or model state.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from src.inference.feature_display import _support,draw_current_features
from src.inference.supporting_feature_fusion import WEIGHTS
from src.inference.whole_fish_normalization import CALIBRATION_METHODS
from src.api.feature_export import feature_export_values
from src.api.export import inspection_row


def verify(directory,stem='csv21'):
    result=json.loads((directory/(stem+'_after.json')).read_text(encoding='utf-8'))
    frame=cv2.imread(str(directory/(stem+'_source.png')))
    assert frame is not None,'Retained source image is unavailable'
    overlay=frame.copy();occupied=np.zeros(frame.shape[:2],bool);rows=[];clipping_comparisons=0
    assert len(result['fish'])==result['fish_detected']
    for fish in result['fish']:
        analysis=fish['analysis'];whole=analysis['whole_fish_feature_measurements']
        record=analysis.get('whole_fish_mask_overlay')
        assert set(whole['features'])=={'size','crack','color','texture'}
        assert all(value.get('measurement_reason') for value in whole['features'].values())
        fusion=analysis['supporting_feature_fusion']
        assert fusion['configuration']['weights']==WEIGHTS
        clipping=whole.get('anatomical_clipping') or {}
        integrity_clipping=(analysis.get('head_integrity') or {}).get('clipping_checks') or {}
        if record and integrity_clipping.get('crop_foreground_retained_fraction')==1.:
            for key in ('whole_fish_frame_contact','head_side_frame_contact','tail_side_frame_contact'):
                assert clipping.get(key)==integrity_clipping.get(key),'Complete crop and native clipping disagree'
            clipping_comparisons+=1
        reasons={name:value.get('measurement_reason') for name,value in whole['features'].items()}
        exported=feature_export_values(analysis)
        size=whole['features']['size']
        if size['measurement_reliable']:
            assert exported['feature_size_width_px']==size['raw_measurements']['max_perpendicular_width_px']
            assert exported['feature_size_length_px']==size['raw_measurements']['fish_length_px']
        full_export=inspection_row(fish)
        surface=analysis.get('whole_fish_surface_damage') or {}
        assert json.loads(full_export['surface_damage_locations'])==surface.get('locations',[])
        if record:
            sample=_support(record,frame.shape)>0
            assert sample.sum()==whole['sample_pixel_count']==record['sample_pixel_count']
            assert not np.any(sample&occupied),'Owned pixels overlap between fish'
            occupied|=sample
            assert whole['mask_metadata']['parent_track_id']==fish['id']
            assert whole['mask_metadata']['frame_pixels_sha256']==hashlib.sha256(frame.tobytes()).hexdigest()
            pixels=frame[sample].astype(float)/255.
            raw=whole['features']['color']['raw_measurements']
            assert np.isclose(raw['mean_value'],pixels.max(axis=1).mean(),rtol=0,atol=1e-12)
            chromatic=pixels[:,::-1]/np.maximum(pixels.sum(axis=1,keepdims=True),1e-6)
            normalized=whole['calibration_features']['color']
            if normalized['measurement_reliable']:
                values=normalized['raw_measurements']
                expected=np.median(np.log((chromatic[:,0]+.01)/(chromatic[:,1]+.01)))
                assert np.isclose(values['chromatic_red_green_log_ratio'],expected,rtol=0,atol=1e-12)
                assert np.isclose(whole['normalization']['exposure_reference_v90'],np.quantile(pixels.max(axis=1),.9))
            for candidate in (analysis.get('whole_fish_surface_damage') or {}).get('locations',[]):
                support=_support(candidate,frame.shape)>0
                assert support.any() and not np.any(support&~sample),'Crack candidate escapes its owner'
            for name,entry in fusion['components'].items():
                if name=='model2':continue
                assert entry['measurement_method']==CALIBRATION_METHODS[name]
                assert entry['calibration_protocol_matches']
                assert entry['measurement_reliable']==whole['calibration_features'][name]['measurement_reliable']
            individual=frame.copy()
            draw_current_features(frame,individual,analysis,record['frame_id'],record['parent_track_id'],
                {'fish_brightness':True,'fish_measurements':True,'damage_overlays':True})
            assert not np.any(individual[~sample]!=frame[~sample]),'Feature overlay escapes sampled fish pixels'
            draw_current_features(frame,overlay,analysis,record['frame_id'],record['parent_track_id'],
                {'fish_measurements':True,'damage_overlays':True})
        rows.append({'fish_id':fish['id'],'grade':fish['quality'],'owned_pixels':whole.get('sample_pixel_count',0),
            'native_features':{name:value['measurement_reliable'] for name,value in whole['features'].items()},
            'measurement_reasons':reasons,
            'calibration_exclusions':{name:value['reason'] for name,value in fusion['components'].items() if name!='model2'},
            'grade_reasons':analysis.get('reason_codes'),'grade_explanation':analysis.get('verdict_reason_text'),
            'clipping':whole.get('anatomical_clipping'),'crop_recovery':fish['association'].get('crop_recovery')})
    cv2.imwrite(str(directory/(stem+'_whole_fish_candidates.png')),overlay)
    script="const fs=require('fs'),m=require('./frontend/feature-monitor.js');const fish=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify(fish.flatMap(f=>m.stateForFish(f).warnings)));"
    monitor=json.loads(subprocess.run(['node','-e',script],cwd=Path(__file__).resolve().parents[2],
        input=json.dumps(result['fish']),capture_output=True,text=True,check=True).stdout)
    assert not monitor,monitor
    report={'source':stem+'_source.png','detected':result['fish_detected'],'feature_records':len(rows),
        'comparable_clipping_records':clipping_comparisons,
        'checks':{'independent_owned_pixels':True,'exact_whole_pixel_brightness':True,
            'exact_normalized_chromaticity':True,'candidate_containment':True,'overlay_containment':True,
            'all_fish_have_reasons':True,'configured_weights_preserved':True,'calibration_protocols_match':True,
            'complete_crop_and_native_clipping_agree':True,'csv_matches_primary_measurements':True,
            'monitor_has_no_evidence_contradictions':True},
        'fish':rows,'limits':'Pixel/provenance QA; no new grade, mask or crack-cause ground truth is inferred.'}
    (directory/(stem+'_pixel_qa.json')).write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,required=True)
    parser.add_argument('--stem',default='csv21')
    args=parser.parse_args();report=verify(args.directory,args.stem)
    print(json.dumps({'detected':report['detected'],'feature_records':report['feature_records'],'checks':report['checks']}))


if __name__=='__main__':main()
