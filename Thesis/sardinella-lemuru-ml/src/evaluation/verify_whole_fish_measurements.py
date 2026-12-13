"""Audit actual local checkpoints on retained isolated and crowded photographs.

Writes standalone JSON, CSV and overlays. Does not write inspection history,
change calibration, or infer crack accuracy from unannotated photographs.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    import torch
    from src.api.image_analysis import StillImageAnalyzer
    from src.api.feature_export import feature_export_values
    from src.inference.feature_display import _support, draw_current_features
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    from src.inference.supporting_feature_fusion import WEIGHTS
    root = Path(__file__).resolve().parents[2]
    cv2.setNumThreads(1); torch.set_num_threads(1)
    device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
    registry = ModelRegistry(root)
    model2 = registry.get_persisted_model2_id()
    detector = YoloFishDetector(registry.resolve_checkpoint_path('fish_parent_detector'),
        confidence_threshold=.5, image_size=768, device=device)
    quality = YoloQualityModel(registry.resolve_checkpoint_path(model2), model_id=model2,
        confidence_threshold=.25, image_size=registry.get_model(model2).input_size,
        quality_inference_mode='full_frame', device=device)
    assert detector.load(), detector.error
    assert quality.load(), quality.error
    analyzer = StillImageAnalyzer(detector, quality)
    sources = []
    for name in ('annotated_photo', 'crowded_photo'):
        baseline = json.loads((root/'results/qa/size_surface_calibration_20261112/live_api'/(name+'.response.json')).read_text(encoding='utf-8'))
        digest = baseline['segmentation_preview']['source']['image_sha256']
        data = (root/'results/learning_media'/(digest+'.source')).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        sources.append((name, cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)))
    sources.append(('isolated_photo_crop',sources[0][1][150:500,0:210].copy()))
    summaries, rows = [], []
    for name, frame in sources:
        result = analyzer.analyze(frame, segmentation_backend='mobilesam_experimental')
        document = {k:v for k,v in result.items() if k not in {'annotated_image','segmentation_preview'}}
        (args.output/(name+'.json')).write_text(json.dumps(document,indent=2,allow_nan=False),encoding='utf-8')
        cv2.imwrite(str(args.output/(name+'.original.png')),frame)
        overlay = frame.copy()
        checks, masks = [], []
        for fish in result['fish']:
            analysis = fish['analysis']
            whole = analysis['whole_fish_feature_measurements']
            features = whole['features']
            support_record = analysis.get('whole_fish_mask_overlay')
            sample = _support(support_record,frame.shape)>0 if support_record else None
            if sample is not None:
                assert sample.sum() == whole['sample_pixel_count'] == support_record['sample_pixel_count']
                assert not any(np.any(sample & other) for other in masks)
                masks.append(sample)
                assert features['color']['raw_measurements']['mean_value'] == np.mean(frame.max(axis=2)[sample]/255.)
                for candidate in (analysis.get('whole_fish_surface_damage') or {}).get('locations',[]):
                    candidate_mask = _support(candidate,frame.shape)>0
                    assert not np.any(candidate_mask & ~sample)
                visual = analysis.get('whole_fish_geometry_overlay')
                if visual:
                    for key in ('centerline','width_axis'):
                        points = np.rint(visual[key]).astype(int)
                        assert sample[points[:,1],points[:,0]].all()
                drawn = frame.copy()
                draw_current_features(frame,drawn,analysis,support_record['frame_id'],support_record['parent_track_id'],
                    {'fish_brightness':True,'fish_measurements':True,'damage_overlays':True})
                assert not np.any(drawn[~sample] != frame[~sample])
            for feature in features.values():
                assert feature.get('measurement_reason')
            body = analysis.get('body_window_overlay') or {}
            checks.append({'fish_id':fish['id'],'grade':fish['quality'],
                'whole_sample_pixels':int(sample.sum()) if sample is not None else 0,
                'supplementary_body_pixels':body.get('sample_pixel_count',0),
                'features':{key:{'available':entry['measurement_reliable'],'reason':entry['measurement_reason'],
                    'grading_exclusion':(analysis.get('supporting_feature_fusion',{}).get('components',{}).get(key) or {}).get('reason')}
                    for key,entry in features.items()}})
            rows.append({'scene':name,'fish_id':fish['id'],'grade':fish['quality'],**feature_export_values(analysis)})
            draw_current_features(frame,overlay,analysis,whole['mask_metadata']['frame_id'],whole['mask_metadata']['parent_track_id'],
                {'fish_measurements':True,'damage_overlays':True})
        cv2.imwrite(str(args.output/(name+'.measurements.png')),overlay)
        summary = {'scene':name,'detected':result['fish_detected'],'feature_records':len(checks),'fish':checks}
        assert len(checks) == result['fish_detected']
        summaries.append(summary)
        print(json.dumps(summary),flush=True)
    with (args.output/'features.csv').open('w',newline='',encoding='utf-8-sig') as target:
        writer = csv.DictWriter(target,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    report = {'scenes':summaries,'model2':model2,'device':device,'weights':WEIGHTS,
        'assertions':'All detections have independent feature records; exact native HSV sampling, exclusive ownership, candidate containment, endpoint support, export provenance and overlay containment checked.',
        'limits':'Measurements are descriptive estimates. Crack candidates have no verified damage labels. Body calibrations do not validate the new whole-fish methods.'}
    (args.output/'verification.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')


if __name__ == '__main__':
    main()
