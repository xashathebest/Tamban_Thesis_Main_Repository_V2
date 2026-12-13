"""Read-only repository discovery. All outputs stay in THESIS_MODEL_ANALYSIS."""
from __future__ import annotations
import csv
import hashlib
import json
import os
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'THESIS_MODEL_ANALYSIS'
RAW = OUT / '12_Raw_Evaluation_Data'
SKIP = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache',
        '.capture-private', '.private', 'THESIS_MODEL_ANALYSIS'}
FOLDERS = ['01_Model_1_Comparison/V1', '01_Model_1_Comparison/V2',
 '01_Model_1_Comparison/V3', '01_Model_1_Comparison/Comparative_Graphs',
 '02_Model_2_Comparison/EfficientNet', '02_Model_2_Comparison/RCNN',
 '02_Model_2_Comparison/YOLO', '02_Model_2_Comparison/Comparative_Graphs',
 '03_Training_Analysis', '04_Feature_Analysis/Anatomical_Features',
 '04_Feature_Analysis/Morphological_Features', '04_Feature_Analysis/Color_Features',
 '04_Feature_Analysis/Defect_Features', '04_Feature_Analysis/Feature_Correlation',
 '05_Dataset_Analysis', '06_Final_Grading_Evaluation', '07_Ablation_Study',
 '08_Error_Analysis', '09_Computational_Performance', '10_Summary_Tables',
 '11_Thesis_Ready_Figures', '12_Raw_Evaluation_Data', '13_Reproducible_Scripts']

def rel(path):
    return Path(path).relative_to(ROOT).as_posix()

def write_csv(path, rows, fields=None):
    rows = list(rows)
    if fields is None:
        fields = list(dict.fromkeys(k for row in rows for k in row))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

def main():
    for folder in FOLDERS:
        (OUT / folder).mkdir(parents=True, exist_ok=True)
    files = []
    for parent, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(names):
            path = Path(parent) / name
            stat = path.stat()
            files.append({'path': rel(path), 'suffix': path.suffix.lower(),
                          'bytes': stat.st_size, 'mtime_ns': stat.st_mtime_ns})
    write_csv(RAW / 'repository_inventory.csv', files)
    structured, csvs, notebooks, archives = [], [], [], []
    for item in files:
        path = ROOT / item['path']
        try:
            if path.suffix.lower() == '.csv':
                with path.open(encoding='utf-8-sig', newline='') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                csvs.append({'path': item['path'], 'rows': len(rows),
                             'columns': reader.fieldnames, 'sample': rows[:2]})
            elif path.suffix.lower() == '.json' and item['bytes'] < 10_000_000:
                if any(s in path.parts for s in ['hard_negatives', 'learning_media']):
                    continue
                obj = json.loads(path.read_text(encoding='utf-8-sig'))
                if isinstance(obj, dict) and 'images' in obj and 'annotations' in obj:
                    structured.append({'path': item['path'], 'kind': 'COCO',
                        'images': len(obj['images']), 'annotations': len(obj['annotations']),
                        'categories': obj.get('categories', [])})
                elif item['bytes'] < 200_000:
                    structured.append({'path': item['path'], 'kind': 'JSON', 'data': obj})
            elif path.suffix.lower() == '.ipynb':
                obj = json.loads(path.read_text(encoding='utf-8-sig'))
                cells = []
                for i, cell in enumerate(obj.get('cells', [])):
                    outputs = []
                    for output in cell.get('outputs', []):
                        if 'text' in output:
                            outputs.append(''.join(output['text']))
                        elif 'text/plain' in output.get('data', {}):
                            outputs.append(''.join(output['data']['text/plain']))
                    cells.append({'cell': i, 'type': cell.get('cell_type'),
                        'source': ''.join(cell.get('source', [])),
                        'execution_count': cell.get('execution_count'), 'outputs': outputs})
                notebooks.append({'path': item['path'], 'cells': cells})
            elif path.suffix.lower() == '.zip':
                with zipfile.ZipFile(path) as z:
                    members = z.infolist()
                    archives.append({'path': item['path'], 'members': len(members),
                        'uncompressed_bytes': sum(m.file_size for m in members),
                        'annotation_members': [m.filename for m in members
                            if m.filename.endswith('.json') or m.filename.endswith('.yaml')],
                        'sample': [m.filename for m in members[:6]]})
        except Exception as exc:
            structured.append({'path': item['path'], 'error': str(exc)})
    for name, data in [('structured_records', structured), ('csv_catalog', csvs),
                       ('notebook_evidence', notebooks), ('archive_catalog', archives)]:
        (RAW / f'{name}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'files': len(files), 'bytes': sum(x['bytes'] for x in files),
                     'csv_files': len(csvs), 'notebooks': len(notebooks), 'archives': len(archives)}, indent=2))

if __name__ == '__main__':
    main()
