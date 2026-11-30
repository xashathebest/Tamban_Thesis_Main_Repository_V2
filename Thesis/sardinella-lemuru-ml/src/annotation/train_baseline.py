"""Fine-tune a separate checkpoint on the immutable primary archive.

Never promotes automatically. Validation metrics and source hashes accompany
the candidate so a poor checkpoint cannot silently replace the working one.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile
import csv
import io

import yaml

from src.annotation.primary_baseline import CATEGORY_ALIASES, _group_metadata
from src.preprocessing.audit_v7_exports import SOURCE_NAME_TO_ID, SOURCE_CLASSES


def prepare(archive_path, destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive_path) as archive:
        source = json.loads(archive.read('clean_segmentation.json'))
        provenance = {p['image']: p for p in json.loads(archive.read('provenance.json'))}
        pairs = list(csv.DictReader(io.StringIO(archive.read('near_duplicate_candidates.csv').decode('utf-8-sig'))))
        groups = _group_metadata(source['images'], list(provenance.values()), pairs, hashlib.sha256(Path(archive_path).read_bytes()).hexdigest())
        mapping = {c['id']: SOURCE_NAME_TO_ID[CATEGORY_ALIASES.get(c['name'], c['name'])] for c in source['categories']}
        annotations = {}
        for ann in source['annotations']:
            annotations.setdefault(ann['image_id'], []).append(ann)
        counts = Counter()
        manifest = []
        for image in source['images']:
            row = provenance[image['file_name']]
            splits = row['original_splits']
            # Keep all related source variants in the most protected split.
            split = groups[image['file_name']]['protected_split']
            if split is None:
                raise ValueError('Missing immutable split provenance')
            lines = []
            for ann in annotations.get(image['id'], []):
                rings = ann['segmentation']
                if not isinstance(rings, list) or len(rings) != 1:
                    raise ValueError('Training source has non-polygon or disconnected segmentation; no conversion performed.')
                ring = rings[0]
                if len(ring) < 6 or len(ring) % 2:
                    raise ValueError('Invalid baseline polygon')
                coordinates = [v / (image['width'] if i % 2 == 0 else image['height']) for i, v in enumerate(ring)]
                if any(not 0 <= v <= 1 for v in coordinates):
                    raise ValueError('Baseline coordinates outside original dimensions')
                lines.append(str(mapping[ann['category_id']]) + ' ' + ' '.join(f'{v:.12g}' for v in coordinates))
            images, labels = destination / split / 'images', destination / split / 'labels'
            images.mkdir(parents=True, exist_ok=True); labels.mkdir(parents=True, exist_ok=True)
            stem = str(image['id'])
            (images / (stem + Path(image['file_name']).suffix)).write_bytes(archive.read(image['file_name']))
            (labels / (stem + '.txt')).write_text('\n'.join(lines), encoding='utf-8')
            counts[split] += 1
            manifest.append({'image_id': image['id'], 'source': image['file_name'], 'split': split, 'provenance': row})
    (destination / 'data.yaml').write_text(yaml.safe_dump({'path': str(destination), 'train': 'train/images', 'val': 'valid/images', 'test': 'test/images', 'names': SOURCE_CLASSES}), encoding='utf-8')
    (destination / 'manifest.json').write_text(json.dumps({'source_sha256': hashlib.sha256(Path(archive_path).read_bytes()).hexdigest(), 'source_categories': source['categories'], 'model_mapping': mapping, 'counts': counts, 'images': manifest}, indent=2), encoding='utf-8')
    return destination / 'data.yaml'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--epochs', type=int, default=30)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    data = prepare(args.archive, output / 'dataset')
    from ultralytics import YOLO
    import torch
    model = YOLO(args.checkpoint)
    if model.task != 'segment' or model.names != SOURCE_CLASSES:
        raise ValueError('Incompatible segmentation checkpoint taxonomy')
    device = 0 if torch.cuda.is_available() else 'cpu'
    print('Training separate baseline candidate:', data, flush=True)
    model.train(data=str(data), epochs=args.epochs, imgsz=640, batch=2, device=device, workers=0,
                project=str(output), name='candidate', exist_ok=False, seed=42, plots=False, amp=True, cache=False)
    best = Path(model.trainer.best)
    results = {}
    for name, checkpoint in [('incumbent', args.checkpoint), ('candidate', best)]:
        metrics = YOLO(str(checkpoint)).val(data=str(data), split='val', imgsz=640, batch=2, device=device, workers=0,
            project=str(output), name=name+'-validation', plots=False)
        results[name] = {'mask_map50':float(metrics.seg.map50), 'mask_map50_95':float(metrics.seg.map),
                         'checkpoint':str(checkpoint)}
    results['promoted'] = False
    results['note'] = 'Candidate requires boundary QA; no model selection was changed. Test split was not evaluated.'
    (output / 'comparison.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results),flush=True)


if __name__ == '__main__':
    main()
