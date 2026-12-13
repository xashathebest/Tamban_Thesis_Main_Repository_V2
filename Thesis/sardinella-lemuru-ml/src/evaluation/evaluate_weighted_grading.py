"""Label-blind raw-pipeline evaluation of existing verified review cases.

This cohort was selected from originally Ungraded fish and is not a held-out
accuracy estimate. Stored corrections never enter model inference. Database
access is read-only; models, settings, annotations and source media are frozen.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from src.inference.grading_policy import GRADE_NAMES


def verified_cases(database):
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('''SELECT c.case_id,c.review_json,o.original_json,s.content_sha256,s.group_id,s.split,s.metadata_json
            FROM learning_cases c JOIN learning_observations o USING(observation_id)
            JOIN learning_sources s USING(source_id) WHERE c.deleted=0 AND c.excluded=0''').fetchall()
    cases, groups = [], {}
    for row in rows:
        review = json.loads(row['review_json'])
        if (review.get('verification_status') != 'verified' or review.get('matches_external_annotation') is not True
                or review.get('grade') not in GRADE_NAMES):
            continue
        original = json.loads(row['original_json'])
        box = original.get('bbox')
        if not isinstance(box, list) or len(box) != 4:
            continue
        key = (row['content_sha256'], tuple(round(v, 2) for v in box))
        entry = {'case_id': row['case_id'], 'source_sha256': row['content_sha256'], 'capture_group': row['group_id'],
                 'source_name': json.loads(row['metadata_json']).get('name'),
                 'split': row['split'], 'bbox': box, 'true_grade': review['grade'], 'original_grade': original.get('quality') or 'Ungraded'}
        groups.setdefault(key, []).append(entry)
    duplicates, conflicts = 0, 0
    for entries in groups.values():
        if len({r['true_grade'] for r in entries}) != 1:
            conflicts += len(entries)
            continue
        cases.append(entries[0]); duplicates += len(entries)-1
    return cases, {'duplicate_labels_removed': duplicates, 'conflicting_labels_withheld': conflicts}


def iou(first, second):
    overlap = max(0., min(first[2], second[2])-max(first[0], second[0]))*max(0., min(first[3], second[3])-max(first[1], second[1]))
    union = (first[2]-first[0])*(first[3]-first[1])+(second[2]-second[0])*(second[3]-second[1])-overlap
    return overlap/union if union > 0 else 0.


def match_case(case, prediction):
    ranked = sorted(((iou(case['bbox'], fish['bbox']), fish) for fish in prediction.get('fish', [])), key=lambda item: -item[0])
    # Instance-matching tolerances, never grading or calibration thresholds.
    if not ranked or ranked[0][0] < .90 or (len(ranked) > 1 and ranked[0][0]-ranked[1][0] < .05):
        return {**case, 'predicted_grade': 'Undetected', 'match_status': 'unresolved_instance_match', 'match_iou': ranked[0][0] if ranked else 0.}
    score, fish = ranked[0]
    analysis = fish.get('analysis') or {}
    report = analysis.get('supporting_feature_fusion') or {}
    return {**case, 'predicted_grade': fish.get('quality') or 'Ungraded', 'match_status': 'matched_by_source_bbox',
        'match_iou': score, 'display_id': fish.get('id'), 'final_support': fish.get('quality_confidence'),
        'feature_contribution_applied': report.get('contribution_applied', False),
        'decision_reason': analysis.get('verdict_reason_text'),
        'reason_codes': analysis.get('reason_codes'),
        'feature_exclusion_reasons': {k: v.get('reason') for k, v in report.get('components', {}).items() if k != 'model2'},
        'effective_weights': {k: v.get('effective_weight') for k, v in report.get('components', {}).items()}}


def metrics(rows):
    predictions = (*GRADE_NAMES, 'Ungraded', 'Undetected')
    matrix = {truth: {pred: 0 for pred in predictions} for truth in GRADE_NAMES}
    for row in rows:
        matrix[row['true_grade']][row['predicted_grade']] += 1
    total = len(rows)
    accepted = [r for r in rows if r['predicted_grade'] in GRADE_NAMES]
    correct = sum(r['true_grade'] == r['predicted_grade'] for r in rows)
    wrong = sum(r['true_grade'] != r['predicted_grade'] for r in accepted)
    nonrejected = sum(r['true_grade'] != 'Rejected' for r in rows)
    false_rejected = sum(r['predicted_grade'] == 'Rejected' and r['true_grade'] != 'Rejected' for r in rows)
    return {'examples': total, 'automatic_verdicts': len(accepted), 'correct': correct,
        'accuracy_including_abstentions': correct/total if total else None,
        'selective_accuracy_on_automatic_verdicts': (len(accepted)-wrong)/len(accepted) if accepted else None,
        'automatic_coverage': len(accepted)/total if total else None, 'false_classifications': wrong,
        'false_classification_rate_on_automatic_verdicts': wrong/len(accepted) if accepted else None,
        'false_rejections': false_rejected, 'false_rejection_rate_on_nonrejected_labels': false_rejected/nonrejected if nonrejected else None,
        'missed_rejected_labels': sum(r['true_grade'] == 'Rejected' and r['predicted_grade'] != 'Rejected' for r in rows),
        'abstentions': sum(r['predicted_grade'] == 'Ungraded' for r in rows),
        'unresolved_instance_matches': sum(r['predicted_grade'] == 'Undetected' for r in rows), 'confusion_matrix': matrix}


def compact(value):
    if isinstance(value, dict):
        return {k: compact(v) for k, v in value.items() if k not in {'annotated_image', 'segmentation_preview', 'source_preview_image'}}
    if isinstance(value, list): return [compact(v) for v in value]
    if isinstance(value, str) and value.startswith('data:image/'): return '[inline image omitted]'
    return value


def infer_sources(cases, media, output):
    import cv2
    import numpy as np
    import torch
    from src.api.image_analysis import StillImageAnalyzer, decode_uploaded_image
    from src.inference.development_feature_support import DevelopmentFeatureConfig
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    from src.inference.supporting_feature_fusion import load_supporting_fusion_config
    torch.set_num_threads(1); cv2.setNumThreads(1)
    root = Path(__file__).resolve().parents[2]
    selection = root/'configs/active_model.json'
    frozen_selection = selection.read_bytes()
    selected = json.loads(frozen_selection)['selected_model2']
    registry = ModelRegistry(root)
    model1 = YoloFishDetector(registry.resolve_checkpoint_path('fish_parent_detector'), confidence_threshold=.5, image_size=768, device='cuda:0')
    model2 = YoloQualityModel(registry.resolve_checkpoint_path(selected), model_id=selected, confidence_threshold=.25,
        image_size=768, quality_inference_mode='full_frame', device='cuda:0')
    assert model1.load(), model1.error
    assert model2.load(), model2.error
    assert load_supporting_fusion_config().enabled, 'Weighted support must be enabled for this evaluation'
    analyzer = StillImageAnalyzer(model1, model2, development_feature_config=DevelopmentFeatureConfig(enabled=False))
    predictions = {}
    for digest in sorted({row['source_sha256'] for row in cases}):
        content = (Path(media)/(digest+'.source')).read_bytes()
        assert hashlib.sha256(content).hexdigest() == digest
        filename = 'source.png' if content.startswith(b'\x89PNG') else 'source.jpg'
        frame = decode_uploaded_image(content, filename,
            max_bytes=int(os.getenv('FISH_UPLOAD_MAX_BYTES', str(10*1024*1024))),
            max_dimension=int(os.getenv('FISH_UPLOAD_MAX_DIMENSION', '4096')),
            max_pixels=int(os.getenv('FISH_UPLOAD_MAX_PIXELS', str(16*1024*1024))))
        # No label, saved correction, reviewer grade or case-bank retrieval is
        # passed to this raw inference entry point.
        result = analyzer.analyze(frame, segmentation_backend='mobilesam_experimental')
        predictions[digest] = compact(result)
        (output/(digest+'.prediction.json')).write_text(json.dumps(predictions[digest], indent=2, allow_nan=False), encoding='utf-8')
        print(json.dumps({'source': digest, 'fish': result['fish_detected'], 'counters': result['quality_counters']}), flush=True)
    assert selection.read_bytes() == frozen_selection
    (output/'runtime.json').write_text(json.dumps({'model2': selected, 'model1_compute': model1.compute.to_dict(),
        'model2_compute': model2.compute.to_dict(), 'selection_unchanged': True}, indent=2), encoding='utf-8')
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path('results/inspection_history.sqlite3'))
    parser.add_argument('--media-root', type=Path, default=Path('results/learning_media'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reuse-predictions', action='store_true')
    args = parser.parse_args()
    cases, audit = verified_cases(args.database)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.reuse_predictions:
        predictions = {digest: json.loads((args.output/(digest+'.prediction.json')).read_text(encoding='utf-8')) for digest in {r['source_sha256'] for r in cases}}
    else:
        predictions = infer_sources(cases, args.media_root, args.output) if cases else {}
    rows = [match_case(case, predictions[case['source_sha256']]) for case in cases]
    report = {'scope': 'Raw current pipeline on externally verified, selected originally-Ungraded review cases; not independent held-out accuracy',
        'labels_used_during_inference': False, 'case_learning_lookup_used': False, 'calibration_fitted_to_cases': False,
        'source_groups': len({r['capture_group'] for r in cases}), 'source_images': len(predictions),
        'splits': dict(Counter(r['split'] for r in cases)), 'independent_held_out': bool(cases) and all(r['split'] == 'held_out_test' for r in cases),
        **audit, 'metrics': metrics(rows)}
    report['independent_held_out_accuracy'] = report['metrics']['accuracy_including_abstentions'] if report['independent_held_out'] else None
    (args.output/'annotator_comparison.json').write_text(json.dumps({'report': report, 'cases': rows}, indent=2, allow_nan=False), encoding='utf-8')
    with (args.output/'annotator_comparison.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        fields = sorted({k for row in rows for k in row}) or ['No verified cases']
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__': main()
