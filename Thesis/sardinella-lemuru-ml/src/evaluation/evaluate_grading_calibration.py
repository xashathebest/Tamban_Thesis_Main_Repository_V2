"""Replay archived grade references using identical pixels and paired grading policies."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.api.domain import MODEL1_DIRECT_REJECTION

from src.inference.reference_scope import part_only_reference
from src.evaluation.evaluate_weighted_grading import iou, metrics
from src.evaluation.replay_upload_grading import verdict_trace
from src.inference.anatomical_resolution import apply_physical_rejection
from src.inference.grading_policy import GRADE_NAMES
from src.inference.supporting_feature_fusion import apply_supporting_fusion


MODELS = ('efficientnet_maskrcnn_v3', 'yolo26_v3_seg')
ROLES = ('validation', 'held_out_test')
METHODS = ('size', 'color', 'crack', 'texture')


def read_cases(archive, dataset):
    groups = defaultdict(list)
    with ZipFile(archive) as bundle:
        for role in ROLES:
            rows = json.loads(bundle.read(f'ground_truth/{role}/reference_records.json'))
            for row in rows:
                if (part_only_reference(row)
                        or not row['annotation_eligibility']['verified_whole_fish_grade_eligible']):
                    continue
                if row['split_guard']['quarantined'] or row['grade'] not in GRADE_NAMES:
                    continue
                image = dataset / row['source_split'] / PureWindowsPath(row['image_path']).name
                groups[role, row['capture_group'], image].append(row)
    if {key[0] for key in groups} != set(ROLES):
        raise ValueError('The reference archive needs eligible validation and test records.')
    for (role, _, path), rows in groups.items():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if {row['image_sha256'] for row in rows} != {digest}:
            raise ValueError(f'{role} image does not match the archived label reference: {path}')
    sources = {role: {group for split, group, _ in groups if split == role} for role in ROLES}
    if sources['validation'] & sources['held_out_test']:
        raise ValueError('A source capture appears in both comparison splits.')
    return groups


def validation_sample(cases, limit):
    """Use labels only to choose images that cover rare grades before inference."""
    remaining = sorted((key for key in cases if key[0] == 'validation'), key=lambda key: key[1:])
    selected, seen = [], Counter()
    while remaining and len(selected) < limit:
        def diversity(key):
            counts = Counter(row['grade'] for row in cases[key])
            return sum(1. / (1 + seen[grade]) for grade in counts), len(cases[key])
        key = max(remaining, key=diversity)
        remaining.remove(key)
        selected.append(key)
        seen.update(row['grade'] for row in cases[key])
    return selected


def fusion_variants(config):
    limits = config.provisional_thresholds
    return {
        'without_body_cue': replace(config, provisional_thresholds={**limits, 'body_highlight_contrast': (.99, 1.)}),
        'stricter_body_cue': replace(config, provisional_thresholds={**limits, 'body_highlight_contrast': (.26, .29),
                                                                    'body_highlight_yellow_fraction': (.40, .51)}),
        **{f'without_{name}': replace(config, comparison_features=tuple(f for f in METHODS if f != name))
           for name in METHODS},
    }


def compact_observation(observation):
    report = observation.analysis.get('supporting_feature_fusion') or {}
    return {'grade': observation.quality or 'Ungraded', 'support': observation.quality_confidence,
            'reason': report.get('reason'), 'reason_codes': observation.analysis.get('reason_codes') or []}


def match_references(references, fish, threshold):
    """Associate references to parents by geometry alone, maximizing valid matches first."""
    if not fish:
        return {}
    overlaps = np.array([[iou(row['parent_bbox'], found['bbox']) for found in fish] for row in references])
    cost = np.where(overlaps >= threshold, -1. - overlaps / (1 + len(references)), 0.)
    left, right = linear_sum_assignment(cost)
    return {int(i): (fish[j]['fish_id'], float(overlaps[i, j])) for i, j in zip(left, right)
            if overlaps[i, j] >= threshold}


def replay_case(client, model, key, references):
    role, capture, image = key
    original_fuse = model._fuse_supporting_evidence
    engine = model._grading_engine
    policy = engine.config.to_policy()
    alternatives = fusion_variants(engine.supporting_fusion_config)
    frozen = {}
    scoring_seconds = 0.

    def capture_variants(observation, damage, metadata, source, *, stabilize):
        nonlocal scoring_seconds
        started = perf_counter()
        variants = {'model2_with_integrity': compact_observation(apply_physical_rejection(observation, policy, source=source))}
        for name, config in alternatives.items():
            result = apply_supporting_fusion(observation, damage, metadata, config, policy, source_context=source)
            variants[name] = compact_observation(apply_physical_rejection(result, policy, source=source))
        frozen[observation.track_id] = variants
        scoring_seconds += perf_counter() - started
        return original_fuse(observation, damage, metadata, source, stabilize=stabilize)

    with patch.object(model, '_fuse_supporting_evidence', side_effect=capture_variants):
        started = perf_counter()
        response = client.post('/api/analyze-image', content=image.read_bytes(),
                               headers={'X-Filename': image.name, 'X-Analysis-Profile': 'quick'})
        elapsed = perf_counter() - started
    response.raise_for_status()
    result = response.json()
    fish = [verdict_trace(row) for row in result['fish']]
    for row in fish:
        current = {'grade': row['grade'] or 'Ungraded', 'support': row['support'], 'reason_codes': row['reason_codes']}
        variants = frozen.get(row['fish_id'])
        if variants is None and row['verdict_source'] != MODEL1_DIRECT_REJECTION:
            raise RuntimeError(f'No paired feature trace for {image.name}, fish {row["fish_id"]}.')
        row['variants'] = {'current': current, **(variants or {
            name: current for name in ('model2_with_integrity', *alternatives)})}
    return {'model': model.active_model_id, 'checkpoint_sha256': model.checkpoint_sha256_full,
            'detector_cutoff': model.confidence_threshold, 'fusion_config': engine.supporting_fusion_config.snapshot(),
            'grading_policy': asdict(policy), 'role': role, 'capture_group': capture, 'source': image.name,
            'source_sha256': references[0]['image_sha256'], 'api_seconds_including_ablation': elapsed,
            'ablation_seconds': scoring_seconds, 'performance': result['performance'], 'fish': fish,
            'reference': [{'id': row['instance_reference_id'], 'grade': row['grade'], 'bbox': row['parent_bbox']}
                          for row in references],
            'geometry_matches': {str(value): match_references(references, fish, value) for value in (.30, .50, .65)}}


def summarize_replays(replays):
    cohorts = defaultdict(list)
    for row in replays:
        cohorts[row['model'], row['role']].append(row)
    results = defaultdict(dict)
    details = []
    for (model, role), images in cohorts.items():
        for field in ('checkpoint_sha256', 'detector_cutoff', 'grading_policy', 'fusion_config'):
            if any(image.get(field) != images[0].get(field) for image in images):
                raise ValueError(f'Inconsistent {field} in {model} / {role} replay records.')
        variants = sorted({name for image in images for fish in image['fish'] for name in fish['variants']})
        if not variants:
            variants = ('current', 'model2_with_integrity', 'without_body_cue', 'stricter_body_cue',
                        *(f'without_{name}' for name in METHODS))
        matched = {}
        for threshold in ('0.3', '0.5', '0.65'):
            samples = []
            extra = 0
            for image in images:
                mapping = image['geometry_matches'][threshold]
                fish = {row['fish_id']: row for row in image['fish']}
                extra += len(fish) - len(mapping)
                for index, reference in enumerate(image['reference']):
                    fish_id, overlap = mapping.get(str(index), (None, None))
                    found = fish.get(fish_id)
                    grades = {name: found['variants'][name]['grade'] if found else 'Undetected' for name in variants}
                    samples.append({'model': model, 'role': role, 'capture': image['capture_group'],
                                    'reference_id': reference['id'], 'true_grade': reference['grade'],
                                    'fish_id': fish_id, 'matching_iou': overlap, **grades})
            matched[threshold] = {'extra_predictions_unscored': extra, 'scores': {
                name: metrics([{**row, 'predicted_grade': row[name]} for row in samples]) for name in variants}}
            if threshold == '0.5':
                details.extend(samples)
                comparisons = {name: dict(Counter(
                    'changed_to_correct' if row['current'] == row['true_grade'] else
                    'changed_from_correct' if row[name] == row['true_grade'] else 'changed_both_incorrect'
                    for row in samples if row['current'] != row[name])) for name in variants if name != 'current'}
        feature_use = Counter()
        for image in images:
            for fish in image['fish']:
                for name in METHODS:
                    feature = fish['features'].get(name) or {}
                    if feature.get('used_in_final_decision'):
                        feature_use[name] += 1
                if fish['body_highlights_corroborate_class_c']:
                    feature_use['body_highlights_corroborated'] += 1
        results[model][role] = {'images': len(images), 'fish_detections': sum(len(image['fish']) for image in images),
            'truth_counts': dict(Counter(row['grade'] for image in images for row in image['reference'])),
            'application_per_feature': dict(feature_use), 'paired_changes_to_current': comparisons,
            'by_geometry_iou': matched,
            'median_quick_api_seconds_excluding_ablation': float(np.median([
                row['api_seconds_including_ablation'] - row['ablation_seconds'] for row in images]))}
    return {'scope': 'Development replay of annotation-derived fish references, matched by geometry. '
                     'Physical-specimen independence, direct whole-fish review, and prior training exposure are unverified.',
            'results': results, 'per_reference_at_iou_050': details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('output', type=Path, help='JSONL file, appended after each completed source and checkpoint.')
    parser.add_argument('--models', nargs='+', choices=MODELS, default=MODELS)
    parser.add_argument('--cpu-threads', type=int, default=6)
    parser.add_argument('--validation-images', type=int, default=4)
    parser.add_argument('--validation-only', action='store_true')
    parser.add_argument('--detector-cutoff', type=float)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.cpu_threads < 1 or args.validation_images < 0:
        parser.error('Thread count must be positive and validation image limit must be non-negative.')
    if args.detector_cutoff is not None and not 0 <= args.detector_cutoff <= 1:
        parser.error('Detector cutoff must be between 0 and 1.')

    import cv2
    import torch
    from fastapi.testclient import TestClient
    from src.api import app as runtime
    from src.api.learning_store import LearningStore
    from src.inference.model_registry import get_model_registry

    cv2.setNumThreads(1)
    torch.set_num_threads(args.cpu_threads)
    cases = read_cases(args.archive, args.dataset)
    keys = validation_sample(cases, args.validation_images)
    if not args.validation_only:
        keys += sorted(key for key in cases if key[0] == 'held_out_test')
    cutoff = args.detector_cutoff if args.detector_cutoff is not None else runtime.quality_model.confidence_threshold
    visited = set()
    if args.resume and args.output.exists():
        for row in map(json.loads, args.output.read_text(encoding='utf-8').splitlines()):
            if row['detector_cutoff'] != cutoff:
                parser.error('Resuming requires the same detector cutoff. Use a separate output for another cutoff.')
            visited.add((row['model'], row['role'], row['source_sha256']))
    runtime.quality_model.confidence_threshold = cutoff
    runtime.state.set_quality_confidence_threshold(cutoff)
    if not runtime.model.load():
        raise RuntimeError(runtime.model.error)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory, args.output.open('a' if args.resume else 'x', encoding='utf-8') as output:
        root = Path(directory)
        store = LearningStore(root / 'inspection.sqlite3', root / 'learning_media')
        client = TestClient(runtime.app)
        with patch.object(runtime, 'get_learning_store', return_value=store), patch.object(get_model_registry(), 'persist_model2_selection'):
            for model_id in args.models:
                if model_id != runtime.quality_model.active_model_id or runtime.quality_model.model is None:
                    runtime.quality_model.switch_model(model_id)
                for key in keys:
                    if (model_id, key[0], cases[key][0]['image_sha256']) in visited:
                        continue
                    row = replay_case(client, runtime.quality_model, key, cases[key])
                    output.write(json.dumps(row, allow_nan=False, separators=(',', ':')) + '\n')
                    output.flush()
                    print(model_id, key[0], key[1], len(row['geometry_matches']['0.5']),
                          f"{row['api_seconds_including_ablation']:.1f}s", flush=True)
    report = summarize_replays(list(map(json.loads, args.output.read_text(encoding='utf-8').splitlines())))
    args.output.with_suffix('.summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n',
                                                       encoding='utf-8')


if __name__ == '__main__':
    main()
