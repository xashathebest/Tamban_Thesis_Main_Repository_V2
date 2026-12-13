"""Label-blind inference, with explicit Body-label versus whole-fish scope.

The original COCO test split is never used to fit or select feature bins.
Part labels are not claimed to be independent whole-fish reference verdicts.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from src.evaluation.evaluate_weighted_grading import compact, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cohort', choices=['development', 'test'], required=True)
    args = parser.parse_args()
    import cv2
    import torch
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.development_feature_support import DevelopmentFeatureConfig
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    cv2.setNumThreads(1); torch.set_num_threads(1)
    root = Path(__file__).resolve().parents[2]
    artifact = json.loads(args.calibration.read_text(encoding='utf-8'))
    cfg = SupportingFusionConfig(enabled=True, calibrations=artifact['features'],
        calibration_sha256=hashlib.sha256(args.calibration.read_bytes()).hexdigest())
    registry = ModelRegistry(root)
    selected = json.loads((root/'configs/active_model.json').read_text())['selected_model2']
    detector = YoloFishDetector(registry.resolve_checkpoint_path('fish_parent_detector'), confidence_threshold=.5, image_size=768, device='cuda:0')
    quality = YoloQualityModel(registry.resolve_checkpoint_path(selected), model_id=selected,
        confidence_threshold=.25, image_size=768, quality_inference_mode='full_frame', device='cuda:0')
    assert detector.load(), detector.error
    assert quality.load(), quality.error
    quality._grading_engine.supporting_fusion_config = cfg
    analyzer = StillImageAnalyzer(detector, quality, development_feature_config=DevelopmentFeatureConfig(enabled=False))
    split = 'test' if args.cohort == 'test' else 'train'
    directory = root/'Dried Fish Quality Grading.v7i.coco-segmentation'/split
    document = json.loads((directory/'_annotations.coco.json').read_text(encoding='utf-8'))
    categories = {c['id']: c['name'] for c in document['categories']}
    images = {}
    for image in sorted(document['images'], key=lambda i: i['file_name']):
        name = image.get('extra', {}).get('name', image['file_name'].split('.rf.')[0])
        if args.cohort == 'development' and name.startswith('WIN'): continue
        images.setdefault(name, image)
    args.output.mkdir(parents=True, exist_ok=True)
    rows, feature_rows = [], []
    for name, image in sorted(images.items()):
        result = analyzer.analyze(cv2.imread(str(directory/image['file_name'])), segmentation_backend='mobilesam_experimental')
        (args.output/(str(image['id'])+'.prediction.json')).write_text(json.dumps(compact(result), indent=2, allow_nan=False), encoding='utf-8')
        for fish in result['fish']:
            report = (fish.get('analysis') or {}).get('supporting_feature_fusion') or {}
            for feature, component in report.get('components', {}).items():
                feature_rows.append({'source': name, 'fish_id': fish['id'], 'feature': feature,
                    'before_grade': report.get('original_grade'), 'after_grade': fish.get('quality') or 'Ungraded',
                    'applied': report.get('contribution_applied', False),
                    **{key: component.get(key) for key in ('raw_measurements', 'measurement_reliable', 'reason', 'effective_weight', 'weighted_contribution', 'actual_influence')}})
        annotations = [a for a in document['annotations'] if a['image_id'] == image['id'] and categories[a['category_id']].endswith('_Body')]
        for annotation in annotations:
            x, y, w, h = annotation['bbox']
            # Match by annotation Body containment only; labels never participate.
            candidates = []
            for fish in result['fish']:
                a, b, c, d = fish['bbox']
                coverage = max(0, min(c, x+w)-max(a, x))*max(0, min(d, y+h)-max(b, y))/(w*h)
                if coverage >= .9: candidates.append(fish)
            fish = candidates[0] if len(candidates) == 1 else None
            report = ((fish or {}).get('analysis') or {}).get('supporting_feature_fusion') or {}
            label = categories[annotation['category_id']].rsplit('_', 1)[0].replace('Grade_', 'Class ')
            rows.append({'source': name, 'annotation_id': annotation['id'], 'true_grade': label,
                'predicted_grade': (fish.get('quality') or 'Ungraded') if fish else 'Undetected',
                'before_grade': report.get('original_grade', (fish.get('quality') or 'Ungraded') if fish else 'Undetected'),
                'match_status': 'unique_body_containment' if fish else 'unresolved_instance',
                'feature_contribution_applied': report.get('contribution_applied', False)})
        print(json.dumps({'source': name, 'fish': len(result['fish']), 'contributions_applied': sum(bool((f.get('analysis', {}).get('supporting_feature_fusion') or {}).get('contribution_applied')) for f in result['fish'])}), flush=True)
    for filename, data in [('before_after.csv', rows), ('feature_contributions.csv', feature_rows)]:
        with (args.output/filename).open('w', newline='', encoding='utf-8-sig') as stream:
            writer = csv.DictWriter(stream, fieldnames=sorted({k for row in data for k in row})); writer.writeheader(); writer.writerows(data)
    summary = {'scope': 'COCO Body-quality label comparison; not independently verified whole-fish verdict accuracy',
        'cohort': args.cohort, 'images': len(images), 'labels_used_during_inference': False,
        'model2_previously_trained_on_this_split': split == 'train', 'calibration_sha256': cfg.calibration_sha256,
        'before': metrics([{**r, 'predicted_grade': r['before_grade']} for r in rows]), 'after': metrics(rows),
        'fish_with_actual_feature_contributions': len({(r['source'], r['fish_id']) for r in feature_rows if r['applied']}),
        'effective_weight_observations': {feature: sorted({r['effective_weight'] for r in feature_rows if r['feature'] == feature and r['effective_weight'] is not None}) for feature in cfg.weights}}
    (args.output/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__': main()
