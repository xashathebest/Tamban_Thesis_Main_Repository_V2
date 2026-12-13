"""Audit metrology and UI reasons on retained real analyses without new labels."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from src.inference.measurement_readiness import size_issues
from src.inference.supporting_feature_fusion import load_supporting_fusion_config,measurements,calibrated_evidence,NORMALIZED_IMPLEMENTATION_SHA256


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    cfg=load_supporting_fusion_config();rows=[];events=[]
    assert all(c['measurement_implementation_sha256']==NORMALIZED_IMPLEMENTATION_SHA256 for c in cfg.calibrations.values())
    inputs=[(name,args.output/'evaluation'/(name+'_after.json')) for name in ('csv23','csv21')]
    inputs += [(name,Path('results/qa/features1_execution_20261117/evaluation')/(name+'_after.json'))
        for name in ('annotated_photo','crowded_photo','isolated_photo_crop')]
    for scene,path in inputs:
        result=json.loads(path.read_text(encoding='utf-8'))
        for fish in result['fish']:
            a=fish['analysis'];whole=a['whole_fish_feature_measurements'];meta=whole['mask_metadata']
            source={'source_id':meta.get('source_id') or 'uploaded_photo','frame_id':meta.get('frame_id'),
                'frame_pixels_sha256':meta.get('frame_pixels_sha256')}
            observed=measurements(a,{},meta,fish['id'],source,cfg)
            for name,value in observed.items():
                expected=(whole.get('calibration_features') or {}).get(name,{})
                assert bool(expected.get('measurement_reliable'))==value['measurement_reliable'],(scene,fish['id'],name,value)
            size=whole['features']['size'];geometry=a.get('whole_fish_geometry_overlay')
            issues=size_issues(size['raw_measurements'],size['measurement_method'],geometry) if size['measurement_reliable'] else []
            assert not issues,(scene,fish['id'],issues)
            evidence={name:calibrated_evidence(name,value,cfg,source) for name,value in observed.items()}
            assert all(not value['eligible'] for value in evidence.values())
            rows.append({'scene':scene,'fish_id':fish['id'],'grade':fish['quality'],
                'whole_pixels':whole.get('sample_pixel_count',0),'size_available':size['measurement_reliable'],
                'length_px':size['raw_measurements'].get('fish_length_px'),'width_px':size['raw_measurements'].get('max_perpendicular_width_px'),
                'exclusions':{name:value['reason'] for name,value in evidence.items()},
                'grade_mixture_applied':a['supporting_feature_fusion']['contribution_applied']})
            events.append({'id':fish['id'],'analysis':{'whole_fish_feature_measurements':whole,
                'whole_fish_geometry_overlay':geometry}})
    script="const fs=require('fs'),m=require('./frontend/viewer-features.js');console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(m.measurementAvailability)));"
    ui=json.loads(subprocess.run(['node','-e',script],input=json.dumps(events),text=True,capture_output=True,check=True).stdout)
    for row,state in zip(rows,ui):
        assert bool(state['available'])==row['size_available'],(row,state)
        assert state['available'] or state['message']
        row['measurement_ui_reason']=state['message']
    report={'schema':'inspection_readiness_audit_v1','rows':rows,'fish_records':len(rows),
        'available_complete_sizes':sum(row['size_available'] for row in rows),
        'per_scene':dict(Counter(row['scene'] for row in rows)),
        'checks':{'active_calibration_protocol_matches':True,'valid_geometry_passes_consistency_checks':True,
            'native_and_normalized_reliability_agree':True,'unavailable_sizes_have_explicit_ui_reasons':True,
            'failed_calibrations_remain_excluded':True},
        'limits':'Software/readiness checks on source-bound retained fish; not new crack or grade correctness labels.'}
    (args.output/'readiness_audit.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
