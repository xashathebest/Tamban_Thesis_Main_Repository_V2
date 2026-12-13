"""Measure SAM Body windows with independent COCO Body-quality labels.

Annotations supply instance boxes and quality labels, not invented pixel truth.
Rectangular COCO segmentations are explicitly excluded from mask-IoU validation.
One deterministic image variant per original source prevents augmentation counts
being misrepresented as independent specimens. No model/annotation is modified.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from src.inference.body_feature_measurements import measure_body_window
from src.inference.body_axis import parent_axis_evidence
from src.inference.mobilesam_backend import get_mobilesam_service


def collect(dataset, output, limit=None):
    output.mkdir(parents=True, exist_ok=True)
    records, audit = [], {'images': 0, 'body_candidates': 0, 'accepted_body_windows': 0,
        'excluded': Counter(), 'polygon_validation': [], 'one_variant_per_original': True}
    cv2.setNumThreads(1)
    service = get_mobilesam_service()
    cache_root = output.parent/'sam_body_mask_cache'
    cache_root.mkdir(parents=True, exist_ok=True)
    from src.inference.supporting_feature_fusion import BODY_IMPLEMENTATION_SHA256
    audit['measurement_implementation_sha256'] = BODY_IMPLEMENTATION_SHA256
    for split in ('train', 'valid', 'test'):
        path = dataset/split/'_annotations.coco.json'
        document = json.loads(path.read_text(encoding='utf-8'))
        names = {c['id']: c['name'] for c in document['categories']}
        bodies = defaultdict(list)
        for annotation in document['annotations']:
            if names[annotation['category_id']].endswith('_Body'):
                bodies[annotation['image_id']].append(annotation)
        groups = defaultdict(list)
        for image in document['images']:
            groups[image.get('extra', {}).get('name', image['file_name'].split('.rf.')[0])].append(image)
        selected = [min(values, key=lambda v: v['file_name']) for _, values in sorted(groups.items())]
        if limit: selected = selected[:limit]
        for image in selected:
            image_path = dataset/split/image['file_name']
            image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
            frame = cv2.imread(str(image_path))
            if frame is None: raise ValueError(image_path)
            frame_id = 'coco-reference:'+image_hash
            annotations = bodies[image['id']]
            started = perf_counter()
            candidates = {}
            signature = hashlib.sha256(json.dumps([(a['id'], a['bbox']) for a in annotations]).encode()).hexdigest()
            cache = cache_root/(image_hash+'_'+signature[:12]+'.npz')
            if cache.exists():
                with np.load(cache) as stored:
                    candidates = {a['id']: {'mask': stored[str(a['id'])].copy()} for a in annotations if str(a['id']) in stored}
            else:
                with service.open_frame(frame, frame_id) as session:
                    for annotation in annotations:
                        x, y, w, h = annotation['bbox']
                        candidates[annotation['id']] = session.predict(annotation['id'], (x, y, x+w, y+h), detection_version=image_hash)
                np.savez_compressed(cache, **{str(k): v['mask'] for k, v in candidates.items() if isinstance(v.get('mask'), np.ndarray)})
            for annotation in annotations:
                audit['body_candidates'] += 1
                mask = candidates[annotation['id']].get('mask')
                if not isinstance(mask, np.ndarray) or mask.shape != frame.shape[:2]:
                    audit['excluded']['sam_unavailable'] += 1; continue
                x, y, w, h = annotation['bbox']
                left, top, right, bottom = max(0, int(np.floor(x))), max(0, int(np.floor(y))), min(frame.shape[1], int(np.ceil(x+w))), min(frame.shape[0], int(np.ceil(y+h)))
                support = np.zeros(mask.shape, bool); support[top:bottom, left:right] = mask[top:bottom, left:right]
                original_area = int(support.sum())
                # Regions shared by different annotated Body instances are never
                # counted as known pixels of either reference fish.
                parent_native = mask.astype(bool).copy()
                for other in annotations:
                    if other['id'] == annotation['id']: continue
                    other_mask = candidates[other['id']].get('mask')
                    if isinstance(other_mask, np.ndarray):
                        support &= ~other_mask
                        parent_native &= ~other_mask
                shared_fraction = 1-int(support.sum())/max(1, original_area)
                occupancy = int(support.sum())/max(1, (right-left)*(bottom-top))
                if shared_fraction > .10 or occupancy < .05 or support.sum() < 128:
                    audit['excluded']['shared_or_insufficient_body_foreground'] += 1; continue
                clipped = left <= 0 or top <= 0 or right >= frame.shape[1] or bottom >= frame.shape[0]
                if clipped:
                    audit['excluded']['source_body_roi_frame_clipped'] += 1; continue
                meta = {'source': 'coco_body_instance_sam_exclusive_pixels', 'feature_pixels_reliable': True,
                    'frame_id': frame_id, 'body_longitudinal_axis': parent_axis_evidence(parent_native, annotation['id'], frame_id),
                    'feature_mask_blockers': [], 'native_pixels_modified': False, 'parent_track_id': annotation['id'],
                    'annotation_bbox_reference': str(path)+'#annotation='+str(annotation['id']),
                    'body_region_validated': False, 'pixel_tissue_annotation_used': False}
                measured = measure_body_window(frame[top:bottom, left:right], support[top:bottom, left:right], meta)
                category = names[annotation['category_id']]
                grade = {'Grade_A_Body': 'Class A', 'Grade_B_Body': 'Class B', 'Grade_C_Body': 'Class C', 'Rejected_Body': 'Rejected'}[category]
                original_name = image.get('extra', {}).get('name', image['file_name'])
                record = {'specimen_id': f'coco:{split}:{image["id"]}:{annotation["id"]}', 'source_split': split,
                    'capture_group': original_name, 'image_sha256': image_hash, 'image_path': str(image_path.resolve()),
                    'annotation_reference': str(path.resolve())+'#annotation='+str(annotation['id']),
                    'annotation_id': annotation['id'], 'image_id': image['id'], 'grade': grade,
                    'measurement_implementation_sha256': audit['measurement_implementation_sha256'],
                    'label_scope': 'annotator_body_quality_not_independent_whole_fish_grade',
                    'ownership_basis': 'annotated_body_instance_box_and_exclusive_sam_pixels',
                    'mask_manually_verified': False, 'shared_fraction': shared_fraction,
                    'features': measured['features'], 'sampling': measured.get('canonical_sampling')}
                polygons = annotation['segmentation']
                genuine = isinstance(polygons, list) and sum(len(p)//2 for p in polygons) > 5
                if genuine:
                    truth = np.zeros(mask.shape, np.uint8)
                    cv2.fillPoly(truth, [np.rint(np.asarray(p).reshape(-1, 2)).astype(np.int32) for p in polygons], 1)
                    union = np.count_nonzero(support | truth.astype(bool))
                    iou = np.count_nonzero(support & truth.astype(bool))/max(1, union)
                    record['genuine_body_polygon_iou'] = iou
                    audit['polygon_validation'].append({'split': split, 'grade': grade, 'group': original_name, 'iou': iou})
                else:
                    record['annotation_mask_is_box_proxy'] = True
                records.append(record); audit['accepted_body_windows'] += 1
            audit['images'] += 1
            if audit['images'] % 10 == 0:
                print(json.dumps({'images': audit['images'], 'records': len(records), 'split': split, 'last_seconds': round(perf_counter()-started, 2)}), flush=True)
                (output/'body_reference_records.json').write_text(json.dumps(records, indent=2, allow_nan=False), encoding='utf-8')
            (output/'collection_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    (output/'body_reference_records.json').write_text(json.dumps(records, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({'records': len(records), 'images': audit['images'], 'excluded': audit['excluded'], 'sam': service.status()}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path('Dried Fish Quality Grading.v7i.coco-segmentation'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit-per-split', type=int)
    args = parser.parse_args()
    collect(args.dataset, args.output, args.limit_per_split)


if __name__ == '__main__': main()
