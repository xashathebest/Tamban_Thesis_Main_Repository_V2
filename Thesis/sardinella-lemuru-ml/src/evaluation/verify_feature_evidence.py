"""Reproducible real-checkpoint evidence audit; never changes history or calibration.

Run with --output results/qa/features1_20261115/real. Uses the exact, hash-named
source files retained with the existing Nov 12 annotated and crowded results,
plus an isolated crop. Existing annotations are provenance, not crack truth.
"""
import argparse
import base64
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    import torch
    from src.api.export import DEFAULT_EXPORT_FIELDS, make_csv, inspection_row
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.feature_display import draw_current_features, _support
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    from src.inference.supporting_feature_fusion import load_supporting_fusion_config
    root = Path(__file__).resolve().parents[2]
    previous = root/'results/qa/size_surface_calibration_20261112/live_api'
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
    quality._grading_engine.supporting_fusion_config = load_supporting_fusion_config()
    analyzer = StillImageAnalyzer(detector, quality)
    sources = []
    for name in ('annotated_photo', 'crowded_photo'):
        baseline = json.loads((previous/(name+'.response.json')).read_text(encoding='utf-8'))
        digest = baseline['segmentation_preview']['source']['image_sha256']
        path = root/'results/learning_media'/(digest+'.source')
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        sources.append((name, frame, baseline))
    # A genuine photograph of a single fish, cropped from a retained parent.
    name, frame, baseline = sources[0]
    # The leftmost diagonal fish is spatially separate from the central pile.
    # The retained original-frame crop bounds are [0, 150, 210, 500].
    # Retain natural background around this fish. Tight detector-box crops
    # remove context needed by Model 1; no resize or invented padding is used.
    sources.append(('isolated_photo_crop', frame[150:500,0:210].copy(), None))
    summaries, rows = [], []
    for name, frame, baseline in sources:
        result = analyzer.analyze(frame, segmentation_backend='mobilesam_experimental')
        # No data URI images in JSON evidence; PNGs are standalone artifacts.
        document = {k:v for k,v in result.items() if k not in {'annotated_image','segmentation_preview'}}
        (args.output/(name+'.json')).write_text(json.dumps(document, indent=2, allow_nan=False), encoding='utf-8')
        cv2.imwrite(str(args.output/(name+'.original.png')), frame)
        overlay = frame.copy()
        source_matched = 0
        for fish in result['fish']:
            analysis = fish['analysis']
            report = analysis.get('supporting_feature_fusion') or {}
            body = analysis.get('body_window_overlay') or {}
            shape = analysis.get('body_feature_measurements') or {}
            if body.get('support_runs'):
                support = _support(body, frame.shape) > 0
                assert int(support.sum()) == body['sample_pixel_count']
                for key, metric in [('yellow_proxy','yellow_ratio_proxy'),('brown_proxy','brown_ratio_proxy'),
                                     ('dark_proxy','dark_patch_ratio_proxy')]:
                    count = int((_support(body['color_regions'][key], frame.shape) > 0).sum())
                    assert np.isclose(count/support.sum(), shape['features']['color']['raw_measurements'][metric])
                source_matched += 1
                for candidate in (analysis.get('body_surface_damage') or {}).get('locations', []):
                    pixels = _support(candidate, frame.shape) > 0
                    assert not pixels[~support].any()
                    assert int(pixels.sum()) == candidate['area_px']
            if report.get('contribution_applied'):
                for grade, score in report['combined_scores'].items():
                    assert np.isclose(score, sum(c['actual_weighted_contribution'].get(grade, 0) for c in report['components'].values()))
            for feature, component in report.get('components', {}).items():
                if feature in {'size','crack'}:
                    assert not component['eligible'] and not component.get('used_in_final_decision')
                rows.append({'scene':name,'fish_id':fish['id'],'feature':feature,
                    'grade':fish.get('quality'),'calculation_status':component.get('calculation_status'),
                    'validation_status':component.get('validation_status'),'raw':json.dumps(component.get('raw_measurements')),
                    'configured_weight':component.get('configured_weight'),'effective_weight':component.get('effective_weight'),
                    'applied_weight':component.get('applied_weight'), 'contribution':json.dumps(component.get('actual_weighted_contribution')),
                    'reason':component.get('reason')})
            exported = inspection_row(fish)
            surface = analysis.get('body_surface_damage') or analysis.get('surface_damage') or {}
            assert exported['surface_damage_status'] == surface.get('status','')
            assert json.loads(exported['surface_damage_locations']) == surface.get('locations', [])
            draw_current_features(frame, overlay, analysis, 'still-full-frame', fish['id'],
                {'fish_measurements':True,'fish_brightness':True,'damage_overlays':True})
        cv2.imwrite(str(args.output/(name+'.overlays.png')), overlay)
        (args.output/(name+'.csv')).write_bytes(make_csv(result['fish'], DEFAULT_EXPORT_FIELDS))
        compared = baseline is not None and baseline.get('model2_id') == model2
        preserved = compared and len(result['fish']) == len(baseline['fish']) and all(
            f.get('quality') == old.get('quality')
            for f, old in zip(result['fish'], baseline['fish']))
        summary = {'scene':name, 'fish':len(result['fish']), 'grades':dict(Counter(f.get('quality') or 'Ungraded' for f in result['fish'])),
            'pixel_evidence_regions':source_matched, 'supporting_mixtures_applied':sum(bool(f['analysis'].get('supporting_feature_fusion',{}).get('contribution_applied')) for f in result['fish']),
            'prior_same_model_compared':compared, 'prior_grades_preserved':preserved if compared else None,
            'maximum_prior_support_delta':max((abs((f.get('quality_confidence') or 0)-(old.get('quality_confidence') or 0))
                for f,old in zip(result['fish'],baseline['fish'])), default=0) if compared else None}
        if baseline is not None:
            encoded = base64.b64decode(baseline['segmentation_preview']['preview_image'].split(',',1)[1])
            old_preview = cv2.imdecode(np.frombuffer(encoded,np.uint8),cv2.IMREAD_COLOR)
            summary['prior_preview_dimensions'] = list(old_preview.shape[:2])
            summary['source_dimensions'] = list(frame.shape[:2])
            summary['prior_preview_changed_pixels'] = int(np.any(old_preview != frame,axis=2).sum()) if old_preview.shape == frame.shape else None
            summary['new_preview_png_is_pixel_exact'] = bool(np.array_equal(cv2.imread(str(args.output/(name+'.original.png'))), frame))
        summaries.append(summary)
        print(json.dumps(summary), flush=True)
    with (args.output/'feature_evidence.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    events = [f for name, _, _ in sources for f in json.loads((args.output/(name+'.json')).read_text())['fish']]
    script = "const fs=require('fs'),m=require('./frontend/feature-monitor.js');const e=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify({overview:m.overview(e),warnings:e.flatMap(f=>m.stateForFish(f).warnings)}));"
    monitor = json.loads(subprocess.run(['node','-e',script], cwd=root, input=json.dumps(events), text=True, capture_output=True, check=True).stdout)
    report = {'device':device, 'model2':model2, 'scenes':summaries, 'monitor':monitor,
        'native_pixel_ownership_checks_passed':True, 'color_sample_checks_passed':True,
        'export_consistency_checks_passed':True, 'mixture_arithmetic_checks_passed':True,
        'calibration_changed':False, 'accuracy_or_crack_severity_validated':False,
        'scope':'Real checkpoint regression and pixel/evidence checks on retained development photographs; not independent accuracy or crack ground truth.'}
    (args.output/'audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    assert not monitor['warnings'], monitor['warnings']


if __name__ == '__main__':
    main()
