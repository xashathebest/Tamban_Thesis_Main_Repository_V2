"""Evaluate existing Model 2 checkpoints on the same local development export.

This is NOT an independent fish-level grading study. No training, downloads,
production settings changes, or writes outside the analysis folder are made.
"""
from __future__ import annotations
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'THESIS_MODEL_ANALYSIS'
RAW = OUT / '12_Raw_Evaluation_Data'
PROJECT = ROOT / 'Thesis/sardinella-lemuru-ml'
os.environ['YOLO_CONFIG_DIR'] = str(OUT / '13_Reproducible_Scripts/runtime_settings')
os.environ['YOLO_OFFLINE'] = 'true'
os.environ['MPLCONFIGDIR'] = str(OUT / '13_Reproducible_Scripts/runtime_settings/matplotlib')
sys.path.insert(0, str(PROJECT))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str, allow_nan=False), encoding='utf-8')

def checkpoint_metadata(path):
    import torch
    d = torch.load(path, map_location='cpu', weights_only=False)
    result = {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha(path),
              'size_bytes': path.stat().st_size, 'keys': list(d) if isinstance(d, dict) else []}
    if isinstance(d, dict):
        for key, value in d.items():
            if key in {'model', 'ema', 'optimizer', 'state_dict', 'model_state_dict', 'model_state', 'scaler'}:
                continue
            if isinstance(value, (str, int, float, bool, list, dict, tuple)) or value is None:
                try:
                    encoded = json.dumps(value, allow_nan=False)
                    if len(encoded) < 500000:
                        result[key] = value
                except (TypeError, ValueError):
                    pass
        model = d.get('ema') if d.get('ema') is not None else d.get('model')
        if isinstance(model, torch.nn.Module):
            result['parameter_count'] = sum(p.numel() for p in model.parameters())
            result['names'] = getattr(model, 'names', None)
            result['yaml'] = getattr(model, 'yaml', None)
    del d
    gc.collect()
    return result

def main():
    import cv2
    import numpy as np
    import torch
    from src.inference.model_registry import ModelRegistry
    from src.inference.model_adapters import create_part_adapter
    from src.evaluation.comparison_protocol import evaluate_boxes
    torch.set_num_threads(4)
    registry = ModelRegistry(repo_root=PROJECT)
    selected = ['effnetv2m_retinanet', 'fasterrcnn_r50fpn_v2', 'yolo26m_partdet']
    paths = [PROJECT / 'models/fish_detector/weights' / n for n in
             ['model1_v1_backup.pt', 'model1_v2_yolo26s_best.pt', 'model1_v3_finetuned_best.pt']]
    paths += [registry.resolve_checkpoint_path(registry.get_model(mid)) for mid in selected]
    metadata = []
    for path in paths:
        print('Inspecting', path.name, flush=True)
        try:
            metadata.append(checkpoint_metadata(path))
        except Exception as exc:
            metadata.append({'path': path.relative_to(ROOT).as_posix(), 'error': str(exc), 'sha256': sha(path)})
        save(RAW / 'checkpoint_metadata.json', metadata)
    dataset = PROJECT / 'Dried Fish Quality Grading.v7i.coco-segmentation'
    cohorts = {}
    for split in ['valid', 'test']:
        source = dataset / split / '_annotations.coco.json'
        coco = json.loads(source.read_text())
        category_ids = {c['id']: c['name'] for c in coco['categories']}
        names = {v: int(k) for k,v in registry.get_model(selected[0]).class_names.items()}
        truth = []
        for im in coco['images']:
            anns = [a for a in coco['annotations'] if a['image_id'] == im['id']]
            boxes, labels = [], []
            for ann in anns:
                x,y,w,h = ann['bbox']
                boxes.append([x,y,x+w,y+h])
                labels.append(names[category_ids[ann['category_id']]])
            truth.append({'image': im['file_name'], 'boxes': boxes, 'labels': labels,
                          'image_sha256': sha(dataset/split/im['file_name'])})
        cohorts[split] = truth
        save(RAW / f'common_model2_truth_{split}.json', truth)
    protocol = {'scope': 'development part bounding-box detection only',
        'independent_test': False, 'fish_level_grading': False,
        'splits': ['valid', 'test'], 'confidence': 0.25, 'prediction_floor': 0.001,
        'matching_iou': 0.5, 'ap_iou': '0.50:0.05:0.95', 'ap_interpolation_points': 101,
        'max_detections_for_metrics': 100, 'image_size_requested': 768,
        'device': 'cpu', 'precision': 'FP32', 'torch_threads': 4,
        'warmup_images': 3, 'timing': 'adapter predict wall time, includes preprocessing, forward and box conversion; excludes image decode/load, metrics and grading',
        'native_postprocessing': 'production adapters retain architecture-specific internal NMS/top-k; common metric truncation is 100',
        'hardware': {'platform': platform.platform(), 'processor': platform.processor(),
                     'torch': torch.__version__, 'cuda_available': torch.cuda.is_available()},
        'limitations': ['Historical training exposure exists in the v7 export.',
            'Test has no Grade A annotations and four Grade B annotations.',
            'Part labels do not establish whole-fish identity, grade or overlap severity.',
            'Three warmups and one traversal do not establish deployment/video FPS.']}
    save(RAW / 'common_model2_protocol.json', protocol)
    results = []
    first = cv2.imread(str(dataset/'valid'/cohorts['valid'][0]['image']))
    for mid in selected:
        entry = registry.get_model(mid)
        path = registry.resolve_checkpoint_path(entry)
        output = {'model_id': mid, 'entry': entry.to_dict(), 'checkpoint_sha256': sha(path), 'splits': {}}
        try:
            adapter = create_part_adapter(entry, path)
            print('Loading', mid, flush=True)
            if not adapter.load(device='cpu', fp16=False):
                raise RuntimeError(adapter.error)
            network = adapter.model
            if hasattr(network, 'model') and not isinstance(network, torch.nn.Module):
                network = network.model
            output['parameter_count'] = sum(p.numel() for p in network.parameters())
            for _ in range(3):
                adapter.predict(first, 0.25, 768, debug_raw=True)
            for split, truth in cohorts.items():
                predictions = []
                for i,row in enumerate(truth):
                    img = cv2.imread(str(dataset/split/row['image']))
                    if img is None:
                        raise ValueError('Unreadable image: '+row['image'])
                    started = time.perf_counter()
                    selected_parts, raw = adapter.predict(img, 0.25, 768, debug_raw=True)
                    elapsed = (time.perf_counter()-started)*1000
                    predictions.append({'image': row['image'], 'boxes': [list(p.bbox) for p in raw],
                        'labels': [int(p.source_class_id) for p in raw], 'scores': [float(p.confidence) for p in raw],
                        'adapter_wall_ms': elapsed})
                    print(mid,split,f'{i+1}/{len(truth)}',f'{elapsed:.1f} ms',flush=True)
                save(RAW / f'common_model2_predictions_{mid}_{split}.json', predictions)
                metrics = evaluate_boxes(truth, predictions, confidence=0.25)
                times = [p['adapter_wall_ms'] for p in predictions]
                output['splits'][split] = {'metrics': metrics, 'images': len(truth),
                    'mean_adapter_ms': float(np.mean(times)), 'median_adapter_ms': float(np.median(times)),
                    'p95_adapter_ms': float(np.percentile(times,95)), 'adapter_fps': 1000/float(np.mean(times))}
            output['status'] = 'completed_development_evaluation'
            adapter.unload()
        except Exception as exc:
            output['status'] = 'unavailable'
            output['error'] = str(exc)
            print('Evaluation unavailable:', mid, str(exc), flush=True)
        output['checkpoint_unchanged'] = sha(path) == output['checkpoint_sha256']
        results.append(output)
        save(RAW / 'common_model2_results.json', results)
        gc.collect()
    print('Completed common development evaluation', flush=True)

if __name__ == '__main__':
    main()
