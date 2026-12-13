"""Reproduce the CSV #20 source without changing saved reviews or inspection history."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sqlite3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=Path.home()/'Downloads/fish-inspection-upload-all (20).csv')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--infer', action='store_true')
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(2**31-1)
    with args.csv.open(encoding='utf-8-sig', newline='') as stream:
        exported = list(csv.DictReader(stream))
    before = [json.loads(row['Complete fish event']) for row in exported]
    root = Path(__file__).resolve().parents[2]
    db = sqlite3.connect(f'file:{(root/"results/inspection_history.sqlite3").as_posix()}?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    source = dict(db.execute('SELECT * FROM learning_sources WHERE source_id=?', (before[0]['learning']['source_id'],)).fetchone())
    db.close()
    report = {'source_csv': str(args.csv), 'csv_sha256': hashlib.sha256(args.csv.read_bytes()).hexdigest(),
        'fish': len(before), 'original_ai_counts': dict(Counter(f['quality'] for f in before)),
        'displayed_counts': dict(Counter(row['Final classification'] for row in exported)),
        'human_verified_counts': dict(Counter(f['learning']['human_verified_grade'] for f in before if f['learning'].get('human_verified_grade'))),
        'automatic_accuracy': None, 'manual_reviews_are_automatic_classifications': False,
        'source_content_sha256': source['content_sha256'], 'source_pixel_sha256': source['pixel_sha256']}
    (args.output/'csv20_audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    if not args.infer:
        print(json.dumps(report, indent=2)); return
    import cv2
    import numpy as np
    import torch
    from copy import deepcopy
    from src.api.grade_sources import grade_sources, grade_source_summary
    from src.inference.feature_display import draw_current_features, _support
    from src.api.image_analysis import StillImageAnalyzer
    from src.api.export import make_csv, make_xlsx, DEFAULT_EXPORT_FIELDS
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    cv2.setNumThreads(1); torch.set_num_threads(1)
    path = root/'results/learning_media'/(source['content_sha256']+'.source')
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source['content_sha256']
    frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    assert hashlib.sha256(frame.tobytes()).hexdigest() == source['pixel_sha256']
    registry = ModelRegistry(root); selected = before[0]['analysis']['model2_evidence']['model_id']
    device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
    detector = YoloFishDetector(registry.resolve_checkpoint_path('fish_parent_detector'), confidence_threshold=.5, image_size=768, device=device)
    quality = YoloQualityModel(registry.resolve_checkpoint_path(selected), model_id=selected,
        confidence_threshold=.25, image_size=768, quality_inference_mode='full_frame', device=device)
    assert detector.load(), detector.error
    assert quality.load(), quality.error
    result = StillImageAnalyzer(detector, quality).analyze(frame, segmentation_backend='mobilesam_experimental')
    # Match retained reviews by exact source and unique box overlap, never by
    # detector rank. Detector order can change slightly between Torch versions.
    def iou(a, b):
        overlap = max(0., min(a[2], b[2])-max(a[0], b[0]))*max(0., min(a[3], b[3])-max(a[1], b[1]))
        return overlap/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-overlap)
    matched = set(); checks = []; overlay = frame.copy()
    cv2.imwrite(str(args.output/'source.png'), frame)
    for fish in result['fish']:
        candidates = sorted(((iou(fish['bbox'], old['bbox']), old) for old in before), key=lambda row: row[0], reverse=True)
        score, old = candidates[0]
        assert score >= .99 and candidates[1][0] < .5 and old['id'] not in matched
        matched.add(old['id'])
        # Retained labels are display/export evidence only. They never enter
        # inference, calibration, weight selection or the computed verdict.
        fish['learning'] = deepcopy(old.get('learning') or {})
        fish['grade_sources'] = grade_sources(fish)
        fish['learning']['display_grade'] = fish['grade_sources']['original_ai_grade']
        fish['learning']['display_grade_source'] = 'Original AI Grade'
        a = fish['analysis']; body = a['body_feature_measurements']
        window = a.get('body_window_overlay') or {}; support = _support(window, frame.shape)
        geometry = a.get('body_geometry_overlay') or {}
        if body['features']['size']['measurement_reliable']:
            assert geometry.get('frame_id') == a['inspection_source']['frame_id']
            assert geometry.get('parent_track_id') == fish['id']
            assert support is not None
            for key in ('centerline', 'width_axis'):
                for point in geometry[key]:
                    x, y = np.rint(point).astype(int)
                    assert support[y, x] > 0, (fish['id'], key, point)
        for location in (a.get('body_surface_damage') or {}).get('locations', []):
            pixels = _support(location, frame.shape)
            assert support is not None and pixels is not None and not np.any((pixels > 0) & (support == 0))
        draw_current_features(frame, overlay, a, a['inspection_source']['frame_id'], fish['id'],
            {'fish_brightness': False, 'fish_measurements': True, 'damage_overlays': True})
        components = a['supporting_feature_fusion']['components']
        for name in ('size', 'crack'):
            assert components[name]['used_in_final_decision'] is False
        checks.append({'fish_id': fish['id'], 'csv20_fish_id': old['id'], 'source_bbox_iou': score,
            **fish['grade_sources'], 'size_reliable': body['features']['size']['measurement_reliable'],
            'size_measurement_reason': body['features']['size']['measurement_reason'],
            'crack_normalization_geometry_validated': body['features']['crack'].get('normalization_geometry_validated', False),
            'applied_features': [k for k,v in components.items() if v.get('used_in_final_decision')],
            'locations_checked_against_native_body_pixels': True})
    result['grade_source_summary'] = grade_source_summary(result['fish'])
    cv2.imwrite(str(args.output/'measurements.png'), overlay)
    document = {k:v for k,v in result.items() if k not in {'annotated_image','segmentation_preview'}}
    (args.output/'fresh_inference.json').write_text(json.dumps(document, allow_nan=False), encoding='utf-8')
    (args.output/'fresh_original_ai.csv').write_bytes(make_csv(result['fish'], DEFAULT_EXPORT_FIELDS))
    (args.output/'fresh_features.xlsx').write_bytes(make_xlsx(result['fish'], DEFAULT_EXPORT_FIELDS, {}))
    (args.output/'verification.json').write_text(json.dumps({'before': grade_source_summary(before),
        'after': result['grade_source_summary'], 'fish_checks': checks,
        'independent_mask_pixel_truth_available': False, 'crack_cause_truth_available': False,
        'calibration_source': 'Existing COCO Body-quality annotations, not the six CSV20 reviews'}, indent=2), encoding='utf-8')
    def display_copy(value):
        if isinstance(value, dict):
            return {k: display_copy(v) for k,v in value.items() if not str(k).endswith('_image') and not str(k).endswith('_preview_image')}
        if isinstance(value, list): return [display_copy(v) for v in value]
        return value
    fixture = {'fish': display_copy(result['fish']), 'source': result['inspection_source'],
        'grade_source_summary': result['grade_source_summary']}
    fixture['source_image_url'] = '/qa-source.png'
    (args.output/'browser_fixture.json').write_text(json.dumps(fixture, allow_nan=False), encoding='utf-8')
    print(json.dumps({'fish':len(result['fish']), 'device':device, 'grades':result['quality_counters'],
        'size_reliable':sum(f['analysis'].get('body_feature_measurements',{}).get('features',{}).get('size',{}).get('measurement_reliable',False) for f in result['fish'])}), flush=True)


if __name__ == '__main__':
    main()
