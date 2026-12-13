"""Compare V4 with archived V1-V3 predictions on the original validation set."""
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
RAW = ROOT / 'THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data'
DATA = ROOT / 'Thesis/sardinella-lemuru-ml/notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/dataset/images/val'
sys.path.insert(0, str(ROOT / 'THESIS_MODEL_ANALYSIS/13_Reproducible_Scripts'))
os.environ['YOLO_CONFIG_DIR'] = str(OUT / 'runtime')
os.environ['YOLO_OFFLINE'] = 'true'
os.environ['MPLCONFIGDIR'] = str(OUT / 'runtime/matplotlib')
from analysis_metrics import evaluate
import cv2
import numpy as np
import torch
from ultralytics import YOLO

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def main():
    torch.set_num_threads(4)
    truth = json.loads((RAW / 'common_model1_truth.json').read_text(encoding='utf-8'))
    for row in truth:
        path = DATA / row['image']
        if not path.is_file() or sha(path) != row['image_sha256']:
            raise ValueError(f'Missing or changed validation image: {path}')
    checkpoint = ROOT / 'YOLO26 Model 1 Version 4.pt'
    model = YOLO(str(checkpoint))
    if model.names != {0: 'Fish', 1: 'Rejected'}:
        raise ValueError(f'Unexpected V4 classes: {model.names}')
    options = dict(imgsz=768, conf=.001, iou=.7, max_det=132, device='cpu',
                   verbose=False, save=False, agnostic_nms=True)
    first = cv2.imread(str(DATA / truth[0]['image']))
    for _ in range(3):
        model.predict(first, **options)
    predictions = []
    for i, row in enumerate(truth):
        im = cv2.imread(str(DATA / row['image']))
        if im is None:
            raise ValueError(f'Cannot decode {row["image"]}')
        start = time.perf_counter()
        boxes = model.predict(im, **options)[0].boxes
        elapsed = (time.perf_counter() - start) * 1000
        predictions.append(dict(image=row['image'], boxes=boxes.xyxy.cpu().tolist(),
                                scores=boxes.conf.cpu().tolist(), labels=[0] * len(boxes),
                                adapter_wall_ms=elapsed))
        if (i + 1) % 25 == 0:
            print(f'V4 {i + 1}/{len(truth)}', flush=True)
    metrics = evaluate(truth, predictions, ['Fish'], confidence=.7, max_det=132)
    result = dict(version='V4', checkpoint_sha256=sha(checkpoint), classes=model.names,
                  class_mapping='Fish and Rejected mapped to whole fish; class-agnostic NMS',
                  metrics=metrics, mean_adapter_ms=float(np.mean([p['adapter_wall_ms'] for p in predictions])))
    (OUT / 'v4_predictions.json').write_text(json.dumps(predictions, indent=2, allow_nan=False), encoding='utf-8')
    (OUT / 'v4_results.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    archived = json.loads((RAW / 'common_model1_results.json').read_text(encoding='utf-8'))
    columns = ['version', 'precision', 'recall', 'f1', 'map50', 'map50_95', 'mean_adapter_ms', 'checkpoint_sha256']
    with (OUT / 'comparison.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=columns); writer.writeheader()
        for item in archived + [result]:
            m = item['metrics']['overall']
            writer.writerow(dict(version=item['version'], precision=m['Precision'], recall=m['Recall'],
                                 f1=m['F1'], map50=m['mAP50'], map50_95=m['mAP50_95'],
                                 mean_adapter_ms=item['mean_adapter_ms'], checkpoint_sha256=item['checkpoint_sha256']))
    print('Comparison completed.', flush=True)

if __name__ == '__main__':
    main()
