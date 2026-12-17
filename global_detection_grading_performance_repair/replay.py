"""Replay a retained photo through the upload API using an isolated research database."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile


PROJECT = Path(__file__).resolve().parents[1] / 'Thesis' / 'sardinella-lemuru-ml'


def read_image(path):
    if path.suffix.lower() != '.zip':
        return path.name, path.read_bytes()
    with ZipFile(path) as archive:
        images = [name for name in archive.namelist() if name.startswith('images/original/') and not name.endswith('/')]
        if len(images) != 1:
            raise ValueError('Supply a photo or a ZIP with exactly one retained original.')
        return Path(images[0]).name, archive.read(images[0])


def signature(result):
    return [{'id': fish['id'], 'bbox': fish['bbox'], 'grade': fish['quality'],
             'support': fish['quality_confidence'], 'reason_codes': fish['analysis'].get('reason_codes'),
             'verdict_source': fish['analysis'].get('verdict_source')}
            for fish in result['fish']]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--threads', type=int, default=6)
    parser.add_argument('--profiles', nargs='+', choices=('quick', 'full'), default=('quick', 'full', 'quick'))
    parser.add_argument('--analysis-only', action='store_true')
    args = parser.parse_args()

    sys.path.insert(0, str(PROJECT))
    import cv2
    import torch
    from fastapi.testclient import TestClient
    from src.api import app as runtime
    from src.api.learning_store import LearningStore

    cv2.setNumThreads(1)
    torch.set_num_threads(args.threads)
    filename, image = read_image(args.source)
    init_started = perf_counter()
    if not runtime.model.load() or not runtime.quality_model.load():
        raise RuntimeError((runtime.model.error, runtime.quality_model.error))
    from hashlib import sha256
    from types import SimpleNamespace

    report = {'source_name': filename, 'source_sha256': sha256(image).hexdigest(),
              'model1': runtime.model.weights_path.name, 'model2': runtime.quality_model.active_model_id,
              'model_loading_ms': (perf_counter() - init_started) * 1000, 'torch_threads': args.threads,
              'device': str(runtime.model.device), 'analysis_runs': [], 'exports': []}
    with TemporaryDirectory() as temp:
        temp = Path(temp)
        store = LearningStore(temp / 'inspection.db', temp / 'learning_media')
        runtime.get_learning_store = lambda: store
        runtime.inspection_database = SimpleNamespace(path=store.path)
        client = TestClient(runtime.app)
        results = {}
        for profile in args.profiles:
            print(f'Analyzing {profile}', flush=True)
            start = perf_counter()
            response = client.post('/api/analyze-image', content=image,
                                   headers={'X-Analysis-Profile': profile, 'X-Filename': filename})
            elapsed = (perf_counter() - start) * 1000
            response.raise_for_status()
            start = perf_counter()
            result = response.json()
            json_parse_ms = (perf_counter() - start) * 1000
            results[profile] = result
            report['analysis_runs'].append({'profile': profile, 'api_wall_ms': elapsed, 'response_bytes': len(response.content),
                'json_parse_ms': json_parse_ms, 'counts': result['quality_counters'], 'fish': signature(result),
                'performance': result['performance']})
            print(profile, round(elapsed), len(response.content), result['quality_counters'], flush=True)
        report['verdict_parity'] = all(run['fish'] == report['analysis_runs'][0]['fish'] for run in report['analysis_runs'])
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        export_result = results.get('full', results.get('quick'))
        ids = [fish['learning']['observation_id'] for fish in export_result['fish']]
        for detail in (() if args.analysis_only or not ids else ('recorded', 'full')):
            print(f'Exporting {detail}', flush=True)
            start = perf_counter()
            response = client.post('/api/export/research', json={'detail': detail, 'observation_ids': ids})
            elapsed = (perf_counter() - start) * 1000
            response.raise_for_status()
            with ZipFile(BytesIO(response.content)) as archive:
                assert archive.testzip() is None
                report['exports'].append({'detail': detail, 'api_wall_ms': elapsed, 'bytes': len(response.content),
                    'uncompressed_bytes': sum(file.file_size for file in archive.infolist()), 'files': len(archive.infolist()),
                    'shared_files': sum(file.filename.startswith('shared/evidence/') for file in archive.infolist())})
                print(detail, round(elapsed), len(response.content), flush=True)
            args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    if not report['verdict_parity']:
        raise SystemExit('Profile verdicts differed. See the recorded per-fish trace.')


if __name__ == '__main__':
    main()
