"""Build and independently audit a research ZIP for all seven CSV #23 fish."""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np
from src.api.research_export import build_research_zip


def main():
    output = ROOT/'results/qa/research_export_20261117'; output.mkdir(parents=True, exist_ok=True)
    database = ROOT/'results/inspection_history.sqlite3'
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    document = json.loads((ROOT/'results/qa/inspection_clarity_20261117/evaluation/csv23_after.json').read_text())
    stream = build_research_zip(document['fish'], root=ROOT, database=database, media_root=ROOT/'results/learning_media')
    target = output/'csv23_research_dataset.zip'
    with stream, target.open('wb') as file:
        while block := stream.read(1024*1024):
            file.write(block)
    counts = Counter()
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['fish_count'] == len(document['fish']) == 7
        rows = list(csv.DictReader(io.StringIO(archive.read('summary/fish.csv').decode('utf-8-sig'))))
        assert len(rows) == 7
        assert len({r['fish_id'] for r in rows}) == 7
        entries = json.loads(archive.read('artifact_manifest.json'))['artifacts']
        for entry in entries:
            if entry['status'] == 'available':
                assert hashlib.sha256(archive.read(entry['path'])).hexdigest() == entry['sha256']
                counts['verified_artifact_hashes'] += 1
            else:
                assert entry['reason']
                counts['missing_'+entry['artifact']] += 1
        actual_by_id = {f.get('id', f.get('track_id')): f for f in document['fish']}
        for row in rows:
            base = 'fish/'+row['fish_id']
            event = json.loads(archive.read(base+'/recorded_ai_event.json'))
            assert event == actual_by_id[event['id']]
            counts['unchanged_ai_events'] += 1
            identity = json.loads(archive.read(base+'/identity.json'))
            assert identity['physical_specimen_id'] is None
            distribution_path = base+'/pixel_distributions.json'
            if distribution_path in archive.namelist():
                details = json.loads(archive.read(distribution_path))
                pixels = np.load(io.BytesIO(archive.read(base+'/pixel_values.npz')), allow_pickle=False)
                source = cv2.imdecode(np.frombuffer(archive.read('images/decoded/'+identity['image_sha256']+'.png'), np.uint8), cv2.IMREAD_COLOR)
                assert np.array_equal(source[pixels['y'], pixels['x'], ::-1], pixels['rgb'])
                assert len(pixels['x']) == details['sample_pixel_count']
                for histogram in details['histograms'].values():
                    assert sum(histogram['counts']) == len(pixels['x'])
                counts['exact_owned_pixel_tables'] += 1
                counts['owned_pixels_verified'] += len(pixels['x'])
            geometry_path = base+'/derived_geometry.json'
            if geometry_path in archive.namelist():
                geometry = json.loads(archive.read(geometry_path))
                assert geometry['matches_recorded_dimensions'], geometry['recorded_dimensions']
                for transect in geometry['transects']:
                    tangent, normal = np.array(transect['tangent_unit']), np.array(transect['normal_unit'])
                    assert abs(np.dot(tangent, normal)) < 1e-9
                    span = np.linalg.norm(np.array(transect['endpoints'][1])-transect['endpoints'][0])+1
                    assert abs(span-transect['width_px']) < 1e-7
                    counts['perpendicular_transects_verified'] += 1
                counts['recorded_geometry_reproduced'] += 1
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
    report = {'archive': str(target.relative_to(ROOT)), 'archive_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
        'archive_bytes': target.stat().st_size, 'fish_count': 7, 'counts': dict(counts),
        'database_unchanged': True, 'ai_grades_unchanged': True, 'no_inference_or_training': True,
        'split_conflicts_quarantined': manifest['split_conflict_count'],
        'limitations': ['Historical raw SAM masks and expert anatomical pixel masks were not retained.',
            'Unavailable measurements remain absent with explicit per-fish reasons.',
            'This is artifact/pixel/math verification, not a new grading-accuracy validation.']}
    (output/'real_dataset_verification.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
