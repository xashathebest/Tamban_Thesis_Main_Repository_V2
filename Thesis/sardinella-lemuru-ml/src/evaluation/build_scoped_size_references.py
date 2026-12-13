"""Build provisional, protocol-separated size references from verified train labels.

Held-out rows and quarantined acquisition groups never fit this artifact. Labels
verify fish grades, not mask accuracy or a biological wide-body threshold.
"""
import argparse
from collections import defaultdict, Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from src.evaluation.replay_supporting_features import read_archive
from src.evaluation.validate_supporting_features import eligible_references
from src.inference.association import ParentAnchor
from src.inference.preprocessing import RuntimeMaskContext, CropBounds
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD, measure_visible_torso
from src.inference.yolo_quality_model import YoloQualityModel, resolve_yolo_quality_model_path
from src.inference.whole_fish_normalization import CALIBRATION_METHODS

METRICS = {CALIBRATION_METHODS['size']: 'median_width_to_length_ratio',
           ANATOMICAL_BODY_METHOD: 'robust_body_width_to_length_ratio',
           VISIBLE_TORSO_METHOD: 'visible_torso_width_to_length_ratio'}


def build(archive, output, groups_per_class=12):
    import torch
    cv2.setNumThreads(1); torch.set_num_threads(1)
    root = Path(__file__).resolve().parents[2]
    _, _, records = read_archive(archive)
    allowed = list(eligible_references(records)['calibration_reference'].values())
    # Deterministic acquisition selection is independent of measured geometry.
    selected, used = [], set()
    for grade in ('Class A', 'Class B', 'Class C'):
        groups = defaultdict(list)
        for row in allowed:
            if row['grade'] == grade and Path(row.get('image_path', '')).is_file():
                groups[row['capture_group']].append(row)
        ordered = sorted(groups, key=lambda k: hashlib.sha256(k.encode()).hexdigest())
        for group in ordered[:groups_per_class]:
            if group not in used:
                selected.extend(r for r in allowed if r['capture_group'] == group)
                used.add(group)
    by_image = defaultdict(list)
    for row in selected:
        by_image[row['image_path']].append(row)
    model = YoloQualityModel(resolve_yolo_quality_model_path(root), device='cuda:0', image_size=768,
                             quality_inference_mode='full_frame')
    assert model.load(), model.error
    model._grading_engine.supporting_fusion_config = replace(model._grading_engine.supporting_fusion_config,
        enabled=True, mode='experimental', measurement_profile='realtime', comparison_features=('size',))
    result = []
    for path, rows in by_image.items():
        frame = cv2.imread(path)
        frame = np.frombuffer(frame.tobytes(), dtype=frame.dtype).reshape(frame.shape)
        context = RuntimeMaskContext(frame, frame_id='reference:'+rows[0]['image_sha256'], backend='mobilesam_experimental')
        parents = [ParentAnchor(i, tuple(row['parent_bbox']), 1.) for i, row in enumerate(rows, 1)]
        predictions = model.predict_full_frame(frame, parents, stabilize=False, frame_id=context.frame_id,
            mask_context=context, source_context={'source_id':'reference_collection'})
        for i, row in enumerate(rows, 1):
            pair = predictions.get(i)
            if pair is None:
                continue
            a = pair[0].analysis
            scope = a.get('scoped_body_geometry') or {}
            whole = (a.get('whole_fish_feature_measurements') or {}).get('calibration_features', {}).get('size') or {}
            bounds = CropBounds(0, 0, frame.shape[1], frame.shape[0])
            mask, metadata = context.whole_fish_feature_mask(i, bounds)
            torso = measure_visible_torso(mask, metadata, bounds)
            for measured in (whole, scope, torso):
                method = measured.get('measurement_method')
                if method not in METRICS or not measured.get('measurement_reliable'):
                    continue
                if method == VISIBLE_TORSO_METHOD and measured is not torso:
                    continue
                value = measured['raw_measurements'].get(METRICS[method])
                if value is None or not np.isfinite(value) or value <= 0:
                    continue
                result.append({'method':method, 'metric':METRICS[method], 'value':float(value),
                    'capture_group':row['capture_group'], 'image_sha256':row['image_sha256'],
                    'instance_reference_id':row['instance_reference_id'], 'grade':row['grade'],
                    'annotation_reference':row['annotation_reference'],
                    'physical_specimen_id':row.get('physical_specimen_id'),
                    'physical_specimen_identity_verified':row.get('physical_specimen_identity_verified',False),
                    'sampling_scope':'central_20_80_percent_visible_axis' if measured is torso else measured.get('measurement_scope'),
                    'mask_manually_verified':False})
        print('size references',len(result),'images',len({r['image_sha256'] for r in result}),flush=True)
    methods = {}
    for method, metric in METRICS.items():
        local = [r for r in result if r['method'] == method]
        groups = defaultdict(list)
        for row in local: groups[row['capture_group']].append(row['value'])
        # Equal acquisition weight. Do not let a tray containing more fish dominate.
        values = [float(np.median(v)) for v in groups.values()]
        methods[method] = {'metric':metric, 'independent_acquisition_groups':len(groups), 'records':len(local),
            'class_counts':dict(Counter(r['grade'] for r in local)),
            'q25':float(np.quantile(values,.25)) if values else None,
            'q75':float(np.quantile(values,.75)) if values else None,
            'observed_range':[min(values),max(values)] if values else [],
            'class_reference_ranges':{g: np.quantile([r['value'] for r in local if r['grade']==g],[.1,.5,.9]).tolist()
                for g in ('Class A','Class B','Class C') if any(r['grade']==g for r in local)},
            'sampling_scope':'central_20_80_percent_visible_axis' if method == VISIBLE_TORSO_METHOD else None}
    artifact = {'schema_version':'scoped_size_references_v1', 'reference_id':'verified_training_acquisitions_scoped_v1',
        'calibration_validated':False, 'policy_interpretation':'Provisional acquisition-relative broadness, not a validated biological cutoff.',
        'label_scope':'annotator_verified_whole_fish_grade', 'physical_specimen_independence_established':False,
        'fit_role':'calibration_reference', 'diagnostic_images_used_for_fitting':False,
        'methods':methods, 'records':result}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(artifact,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(methods,indent=2))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--groups-per-class',type=int,default=12);args=p.parse_args()
    build(args.archive,args.output,args.groups_per_class)
