"""Replay research-export pixels and compare feature policies on shared inference."""

import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from src.api.image_analysis import StillImageAnalyzer
from src.evaluation.evaluate_weighted_grading import iou
from src.inference.supporting_feature_fusion import METHODS, apply_supporting_fusion
from src.inference.yolo_fish_detector import YoloFishDetector, resolve_yolo_fish_detector_model_path
from src.inference.yolo_quality_model import YoloQualityModel, resolve_yolo_quality_model_path


VARIANTS = {'model2_only': (), **{f'model2_plus_{name}': (name,) for name in METHODS},
            'model2_plus_all': tuple(METHODS)}
ROLES = ('calibration_reference', 'validation', 'held_out_test')
ATTRIBUTES = ('wide_body', 'yellowing', 'crack_presence', 'crack_severity', 'surface_condition')


class ReplayQualityModel(YoloQualityModel):
    def _fuse_supporting_evidence(self, observation, damage, metadata, source, *, stabilize):
        self.frozen_inputs[observation.track_id] = (observation, damage, metadata, source)
        return super()._fuse_supporting_evidence(observation, damage, metadata, source, stabilize=stabilize)

    def compare(self, fish_id, full):
        frozen = self.frozen_inputs.get(fish_id)
        if frozen is None:
            direct = summarize(full['quality'], full['analysis'], full['quality_confidence'])
            return {name: direct for name in (*VARIANTS, 'validated')}
        observation, damage, metadata, source = frozen
        config = self._grading_engine.supporting_fusion_config
        policy = self._grading_engine.config.to_policy()
        observations = {'model2_plus_all': summarize(full['quality'], full['analysis'], full['quality_confidence'])}
        for name, features in VARIANTS.items():
            if name == 'model2_plus_all':
                continue
            selected = replace(config, enabled=True, mode='experimental' if features else 'baseline',
                               comparison_features=features)
            result = apply_supporting_fusion(observation, damage, metadata, selected, policy, source_context=source)
            observations[name] = summarize(result.quality, result.analysis, result.quality_confidence)
        validated = apply_supporting_fusion(
            observation, damage, metadata, replace(config, enabled=True, mode='validated'), policy, source_context=source)
        observations['validated'] = summarize(validated.quality, validated.analysis, validated.quality_confidence)
        return observations


def summarize(quality, analysis, confidence):
    report = analysis.get('supporting_feature_fusion') or {}
    components = report.get('components') or {}
    full = ((analysis.get('whole_fish_feature_measurements') or {}).get('features') or {}).get('size') or {}
    body = ((analysis.get('body_feature_measurements') or {}).get('features') or {}).get('size') or {}
    scoped = analysis.get('scoped_body_geometry') or {}
    association = (analysis.get('quality_inference') or {}).get('association') or {}
    head = analysis.get('head_integrity') or {}
    summary = {
        'grade': quality or 'Ungraded', 'support': confidence,
        'model2_scores': (components.get('model2') or {}).get('class_evidence'),
        'combined_scores': report.get('combined_scores'),
        'proposed_grade': analysis.get('provisional_grade'), 'proposed_support': analysis.get('provisional_score'),
        'reason_codes': analysis.get('reason_codes', []), 'decision_reason': report.get('reason'),
        'observed_regions': analysis.get('observed_regions', []), 'verdict_source': analysis.get('verdict_source'),
        'head_integrity': head.get('classification'), 'head_detection': head.get('head_detection_status'),
        'association': {key: association.get(key) for key in
                        ('status', 'ambiguous', 'required_regions_ambiguous', 'crop_recovery')},
        'experimental': report.get('experimental', False),
        'geometry': {'whole_fish_available': full.get('measurement_reliable', False),
                     'body_window_available': body.get('measurement_reliable', False),
                     'scoped_geometry_available': scoped.get('measurement_reliable', False),
                     'scoped_geometry': scoped.get('measurement_scope')},
        'features': {name: {key: value for key, value in component.items() if key in {
            'calculation_status', 'measurement_reliable', 'measurement_reliability', 'measurement_method', 'measurement_scope',
            'eligible', 'calibration_validated', 'configured_weight', 'effective_weight', 'applied_weight',
            'used_in_final_decision', 'class_evidence', 'weighted_contribution', 'actual_weighted_contribution',
            'actual_influence', 'reason', 'exclusion_reason', 'provisional_attributes', 'experimental_color_profile'}}
            for name, component in components.items()},
    }
    original_model2 = report.get('original_model2_decision') or {}
    if original_model2.get('used') is True and 'model2' in summary['features']:
        summary['features']['model2'].update(
            applied_weight=original_model2['applied_weight'], used_in_final_decision=True,
            actual_weighted_contribution=original_model2['actual_weighted_contribution'])
    return summary


def reference_audit(records):
    audit = {}
    for role, rows in records.items():
        labels = Counter(row.get('label_scope') for row in rows)
        attributes = {key: sum(key in (row.get('verified_attributes') or {}) for row in rows) for key in ATTRIBUTES}
        audit[role] = {
            'records': len(rows), 'label_scopes': dict(labels), 'verified_attribute_counts': attributes,
            'capture_groups': len({row['capture_group'] for row in rows if row.get('capture_group')}),
            'images': len({row['image_sha256'] for row in rows if row.get('image_sha256')}),
            'verified_physical_specimens': len({row['physical_specimen_id'] for row in rows
                                               if row.get('physical_specimen_identity_verified') and row.get('physical_specimen_id')}),
            'embedded_model2_scores': sum(bool(row.get('model2_scores')) for row in rows),
        }
    collisions = {}
    for index, first in enumerate(ROLES):
        for second in ROLES[index+1:]:
            fields = ('capture_group', 'image_sha256', 'pixel_sha256', 'physical_specimen_id')
            shared = {}
            for field in fields:
                values = [{r[field] for r in records[role] if r.get(field)} for role in (first, second)]
                shared[field] = len(values[0] & values[1])
            collisions[f'{first}__{second}'] = shared
    return {'splits': audit, 'cross_split_collisions': collisions,
            'paired_validation': 'requires separately frozen Model 2 and feature-variant predictions for the verified reference fish',
            'diagnostic_fish_excluded_from_validation': True}


def read_archive(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        source_paths = [name for name in names if name.startswith('images/original/') and not name.endswith('/')]
        if len(source_paths) != 1:
            raise ValueError('Replay expects a single original source image.')
        content = archive.read(source_paths[0])
        if hashlib.sha256(content).hexdigest() != Path(source_paths[0]).stem:
            raise ValueError('Archive source bytes do not match the recorded digest.')
        frame = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError('Original source is not a readable image.')
        originals = [json.loads(archive.read(name)) for name in names if name.endswith('/recorded_ai_event.json')]
        records = {role: json.loads(archive.read(f'ground_truth/{role}/reference_records.json')) for role in ROLES}
    return frame, originals, records


def replay(path, device):
    import torch
    cv2.setNumThreads(1)
    torch.set_num_threads(1)
    root = Path(__file__).resolve().parents[2]
    frame, before, references = read_archive(path)
    trace = before[0]['analysis']['traceability']
    detector = YoloFishDetector(resolve_yolo_fish_detector_model_path(root), device=device, image_size=768)
    quality = ReplayQualityModel(resolve_yolo_quality_model_path(root), device=device, image_size=768,
        confidence_threshold=trace.get('model2_detector_threshold', .25), quality_inference_mode='full_frame')
    quality.frozen_inputs = {}
    if not detector.load() or not quality.load():
        raise RuntimeError(detector.error or quality.error)
    if (detector.weights_path.name != trace['model1_checkpoint']
            or quality.weights_path.name != trace['model2_checkpoint']):
        raise RuntimeError('Active checkpoint names differ from the archived inference.')
    config = quality._grading_engine.supporting_fusion_config
    quality._grading_engine.supporting_fusion_config = replace(config, enabled=True, mode='experimental')
    run = StillImageAnalyzer(detector, quality).analyze(frame, segmentation_backend='mobilesam_experimental')
    if len(before) != len(run['fish']):
        raise ValueError('The number of archived fish differs from native replay detections.')
    overlaps = np.array([[iou(a['bbox'], b['bbox']) for b in run['fish']] for a in before])
    indices, matches = linear_sum_assignment(1.-overlaps)
    rows = []
    for i, j in zip(indices, matches):
        old, current = before[i], run['fish'][j]
        if overlaps[i, j] < .80:
            raise ValueError(f"Fish #{old['id']} has no reliable replay match.")
        variants = quality.compare(current['id'], current)
        rows.append({'fish_id': old['id'], 'match_iou': float(overlaps[i, j]), 'before': summarize(
            old['quality'], old['analysis'], old['quality_confidence']), 'variants': variants})
    before_ms = before[0]['analysis']['performance']['total_processing_ms']
    after_ms = run['performance']['total_processing_ms']
    counts = {name: dict(Counter(row['variants'][name]['grade'] for row in rows)) for name in (*VARIANTS, 'validated')}
    after = [row['variants']['model2_plus_all'] for row in rows]
    return {
        'scope': 'one archived diagnostic image; paired policies share native inference; no accuracy claim',
        'archive': path.name, 'device': quality.compute.device,
        'checkpoints': {'model1': detector.weights_path.name, 'model2': quality.weights_path.name},
        'recorded_before_counts': dict(Counter(row['before']['grade'] for row in rows)), 'replay_grade_counts': counts,
        'recorded_before_used_counts': {
            key: sum(row['before']['features'].get(key, {}).get('used_in_final_decision', False) for row in rows)
            for key in ('model2', *METHODS)},
        'used_counts': {key: sum(row['features'].get(key, {}).get('used_in_final_decision', False) for row in after)
                        for key in ('model2', *METHODS)},
        'geometry_availability': {key: sum(bool(row['geometry'].get(key)) for row in after) for key in
                                  ('whole_fish_available', 'body_window_available', 'scoped_geometry_available')},
        'recovered_classifications': sum(row['before']['grade'] == 'Ungraded'
                                         and row['variants']['model2_plus_all']['grade'] != 'Ungraded' for row in rows),
        'frame_latency_ms': {'archived': before_ms, 'current': after_ms},
        'current_stage_latency_ms': {k: v for k, v in run['performance'].items() if k.endswith('_ms')},
        'single_image_fps_equivalent': {'archived': 1000/before_ms, 'current': 1000/after_ms},
        'latency_scope': 'Archived upload and current native replay on separate runs; current timing excludes offline policy comparisons.',
        'reference_audit': reference_audit(references), 'fish': rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--device', default='auto')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = replay(args.archive, args.device)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps({name: value for name, value in output.items() if name not in {'fish', 'reference_audit'}}, indent=2))


if __name__ == '__main__':
    main()
