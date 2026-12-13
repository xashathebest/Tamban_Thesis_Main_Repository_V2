"""Build a read-only optimization audit from archived evidence and measured runs."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from xml.etree import ElementTree
from zipfile import ZipFile

from src.api.research_provenance import learning_snapshot, split_audit
from src.evaluation.dataset_independence import audit_dataset_independence


GRADES = ('Class A', 'Class B', 'Class C', 'Rejected', 'Ungraded')
FEATURES = ('model2', 'size', 'crack', 'color', 'texture')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_export(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        load = lambda name: json.loads(archive.read(name))
        groups = {name.split('/')[1]: load(name) for name in names if name.endswith('/reference_records.json')}
        diagnostic = [load(name) for name in names if name.endswith('/recorded_ai_event.json')]
        learning = load('learning/bank_snapshot.json')
        original_manifest = load('manifest.json')
    return groups, diagnostic, learning, original_manifest


def screen_appearance(images, initial_pairs):
    """Add a spatial-frequency and RGB screen to uniform-lightbox hash matches."""
    import cv2
    import numpy as np

    signatures = {}
    for row in images:
        path = Path(row['image_path'])
        if not path.is_file():
            continue
        frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            continue
        thumb = cv2.resize(frame, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)/255.
        frequencies = cv2.dct(cv2.cvtColor(thumb, cv2.COLOR_BGR2GRAY))[:8, :8].ravel()[1:]
        if float(frequencies.std()) < .001:
            continue
        bits = frequencies >= np.median(frequencies)
        signatures[row['sample_id']] = (thumb, bits)
    accepted = []
    compared = 0
    for pair in initial_pairs:
        first = signatures.get(pair['left'].removeprefix('study:'))
        second = signatures.get(pair['right'].removeprefix('study:'))
        if first is None or second is None:
            continue
        compared += 1
        hamming = int((first[1] != second[1]).sum())
        if hamming > 6:
            continue
        rms = float(np.sqrt(np.mean((first[0]-second[0])**2)))
        if rms <= .035:
            accepted.append({'first': pair['left'], 'second': pair['right'],
                             'dct_hamming_distance': hamming, 'rgb_thumbnail_rmse': round(rms, 5)})
    return {'algorithm': 'DCT 63-bit pHash and native RGB thumbnail RMSE; heuristic review candidates only',
            'usable_signatures': len(signatures), 'comparison_count': compared,
            'max_dct_hamming': 6, 'max_rgb_rmse': .035, 'candidate_count': len(accepted), 'candidates': accepted}


def audit_sources(project, archive, groups, *, database=None):
    distribution, records, images = [], [], {}
    canonical = {'calibration_reference': 'train', 'validation': 'validation', 'held_out_test': 'test'}
    for role, rows in groups.items():
        classes = Counter(r.get('grade') for r in rows)
        groups_by_class = defaultdict(set)
        for row in rows:
            group = row.get('capture_group')
            if group:
                groups_by_class[row.get('grade')].add(group)
        distribution.append({'split': role, 'fish_records': len(rows), 'unique_images': len({
                r['image_sha256'] for r in rows if r.get('image_sha256')}),
            'capture_groups': len({r['capture_group'] for r in rows if r.get('capture_group')}),
            'verified_specimens': len({r['physical_specimen_id'] for r in rows
                                    if r.get('physical_specimen_id') and r.get('physical_specimen_identity_verified') is True}),
            **{grade: classes[grade] for grade in GRADES},
            'quarantined': sum(bool((r.get('split_guard') or {}).get('quarantined')) for r in rows),
            'acquisition_families': json.dumps(dict(Counter(r.get('acquisition_family') or 'unknown' for r in rows))),
            'class_source_groups': json.dumps({grade: len(groups_by_class[grade]) for grade in GRADES}),
            'lighting_labels': sum(bool(r.get('lighting_conditions')) for r in rows),
            'orientation_labels': sum(bool(r.get('verified_orientation')) for r in rows),
            'overlap_labels': sum(bool(r.get('verified_overlap')) for r in rows),
            'clipping_labels': sum(bool(r.get('verified_clipping')) for r in rows),
            'defect_labels': sum(bool(r.get('verified_attributes')) for r in rows)})
        if role not in canonical:
            continue
        for row in rows:
            records.append(row)
            digest = row.get('image_sha256')
            if not digest:
                continue
            image = Path(row.get('image_path') or '')
            local = project.joinpath(*image.parts[-3:])
            images[(role, digest)] = {
                'sample_id': f'{role}:{digest}', 'image_sha256': digest, 'pixel_sha256': row.get('pixel_sha256'),
                'source_group_id': row.get('capture_group'), 'split': canonical[role], 'image_path': str(local)}

    exact = split_audit(records)
    near = audit_dataset_independence(images.values(), near_duplicates=True)
    average_hash = near['duplicates']['near_duplicates']
    appearance = screen_appearance(images.values(), average_hash['candidates'])
    # The generic aHash returns dense matches on uniform conveyor backgrounds.
    # Summarize it without duplicating every weak link in the connected graph.
    near_summary = {
        'sample_count': near['counts']['study_samples'],
        'exact_file_hash_scan': near['duplicates']['exact_file_hash_scan'],
        'identical_file_contents_across_splits': near['duplicates']['identical_file_contents_across_splits'],
        'average_hash_screen': {key: value for key, value in average_hash.items() if key not in {'candidates', 'unavailable_samples'}},
        'average_hash_candidates': len(average_hash['candidates']),
        'appearance_screen': appearance,
        'independence_established': False,
    }
    lineage_files = [
        project.parents[1]/'Other Files/data/training_manifest.csv',
        project/'notebooks/Tamban_Training/tamban_v3_corrected_26d6bcfa/reports/splits/split_manifest.csv',
        project/'notebooks/Tamban_Training/tamban_v3_corrected_26d6bcfa/reports/splits/training_repeat_manifest.csv',
    ]
    inventory = []
    for manifest in lineage_files:
        if manifest.is_file():
            with manifest.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            historical_hashes = {r.get('original_sha256') for r in rows if r.get('original_sha256')}
            inventory.append({'file': str(manifest.relative_to(project.parents[1])),
                'sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(), 'rows': len(rows),
                'declared_splits': dict(Counter(r.get('split') or 'unspecified' for r in rows)),
                'archived_reference_hash_overlap': dict(Counter(role for role, digest in images if digest in historical_hashes)),
                'certified_checkpoint_training_lineage': False})
    bank = {}
    if database:
        snapshot = learning_snapshot(database)
        cases = list(snapshot['cases'].values())
        policy = json.loads(snapshot['bank']['policy_json']) if snapshot['bank'] else {}
        ready = [case for case in cases if case['ready'] and not case['excluded'] and not case['deleted']]
        bank = {'source_count': len(snapshot['sources']), 'case_count': len(cases), 'ready_cases': len(ready),
                'ready_cases_by_grade': dict(Counter(c['review'].get('grade') for c in ready)),
                'source_splits': dict(Counter(s['split'] for s in snapshot['sources'].values())),
                'automatic_decisions_enabled': policy.get('automatic_decisions_enabled'), 'policy_schema': policy.get('schema')}
    return distribution, {'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'original_manifest_preserved': True, 'archived_split_conflicts': exact['conflicts'],
        'near_duplicate_audit': near_summary, 'training_manifest_inventory': inventory, 'current_bank_read_only': bank,
        'scope': 'Archived reference splits, available historical manifests and the local learning bank. Checkpoint-bound training provenance and physical specimen identities are incomplete.'}


def diagnostics(rows):
    result = {}
    for row in rows:
        analysis = row['analysis']
        h = analysis.get('head_integrity') or {}
        assoc = (analysis.get('quality_inference') or {}).get('association') or {}
        debug = analysis.get('model2_debug') or {}
        box = row['bbox']
        heads = []
        candidates = debug.get('raw_detections', ()) if debug.get('coordinate_space') == 'original_frame' else ()
        for part in candidates:
            if part.get('region') != 'Head':
                continue
            x1, y1, x2, y2 = part['bbox']
            overlap = max(0., min(x2, box[2])-max(x1, box[0]))*max(0., min(y2, box[3])-max(y1, box[1]))
            if overlap > .5*(x2-x1)*(y2-y1):
                heads.append(part.get('confidence'))
        result[row['id']] = {'head_integrity': h.get('classification'), 'head_candidates_inside_parent': heads,
            'retained_raw_confidence_floor': debug.get('raw_confidence_floor'),
            'association': assoc.get('status'), 'association_regions': analysis.get('observed_regions'),
            'rejection_gate_failures': [gate['reason'] for gate in h.get('failed_rejection_gates', ())]}
    return result


def junit(path):
    root = ElementTree.parse(path).getroot()
    suites = root.findall('testsuite') if root.tag == 'testsuites' else [root]
    counters = {key: sum(int(node.get(key, 0)) for node in suites) for key in ('tests', 'errors', 'failures', 'skipped')}
    failures = [{'suite': case.get('classname'), 'test': case.get('name'),
                 'message': issue.get('message', '')[:1000]}
                for case in root.iter('testcase') for issue in (*case.findall('failure'), *case.findall('error'))]
    return {**counters, 'passed': counters['tests']-counters['errors']-counters['failures']-counters['skipped'],
            'counts_include_reported_subtests': True,
            'failure_details': failures, 'environment': 'isolated source copy without trained checkpoints'}


def grading_rows(replay, archive_diagnostics):
    rows = []
    for entry in replay['fish']:
        before = entry['before']
        variants = entry['variants']
        after = variants['model2_plus_all']
        debug = archive_diagnostics[entry['fish_id']]
        rows.append({'fish_id': entry['fish_id'], 'match_iou': entry['match_iou'],
            'archive_grade': before['grade'], 'model2_baseline_grade': variants['model2_only']['grade'],
            'experimental_grade': after['grade'], 'validated_mode_grade': variants['validated']['grade'],
            'model2_proposed_support': variants['model2_only']['proposed_support'],
            'experimental_proposed_support': after['proposed_support'],
            'model2_scores': json.dumps(after['model2_scores']), 'combined_scores': json.dumps(after['combined_scores']),
            'archive_observed_parts': ', '.join(before['observed_regions']), 'current_observed_parts': ', '.join(after['observed_regions']),
            'archive_head_candidate_scores_in_box': json.dumps(debug['head_candidates_inside_parent']),
            'archive_head_integrity': debug['head_integrity'], 'current_head_integrity': after.get('head_integrity'),
            'current_crop_retry': json.dumps((after.get('association') or {}).get('crop_recovery')),
            'current_whole_geometry': after['geometry']['whole_fish_available'], 'current_body_scope': after['geometry']['scoped_geometry'],
            'original_reason_codes': ', '.join(before['reason_codes']), 'current_reason_codes': ', '.join(after['reason_codes'])})
    return rows


def profile_io(project, path, diagnostic):
    """Measure database and export operations using a disposable evidence store."""
    import cv2
    import numpy as np

    from src.api.database import InspectionDatabase
    from src.api.learning_store import LearningStore
    from src.api.research_export import build_research_zip

    with ZipFile(path) as archive:
        name, = [entry for entry in archive.namelist() if entry.startswith('images/original/')]
        original = archive.read(name)
    started = perf_counter()
    frame = cv2.imdecode(np.frombuffer(original, np.uint8), cv2.IMREAD_COLOR)
    decode_ms = (perf_counter()-started)*1000
    if frame is None:
        raise ValueError('Diagnostic image could not be decoded.')
    with TemporaryDirectory(prefix='tamban-io-profile-') as directory:
        temp = Path(directory)
        database = InspectionDatabase(temp/'events.sqlite3')
        session = database.create_session({})
        media = temp/'media'
        source = LearningStore(database.path, media).register_source(frame, original_bytes=original, name=Path(name).name)
        started = perf_counter()
        for fish in diagnostic:
            event = {**fish, 'track_id': fish['id'], 'learning': {'source_id': source['source_id']}}
            database.upsert_event(session, event)
        write_ms = (perf_counter()-started)*1000
        started = perf_counter()
        events = list(database.iter_events_chronological(
            session_id=session, range_name='current_session', start_date=None, end_date=None
        ))
        read_ms = (perf_counter()-started)*1000
        started = perf_counter()
        payload = json.dumps(events, ensure_ascii=False, separators=(',', ':')).encode()
        serialization_ms = (perf_counter()-started)*1000
        started = perf_counter()
        with build_research_zip(events, root=project, database=database.path, media_root=media) as package:
            export_ms = (perf_counter()-started)*1000
            package_size = package.seek(0, 2)
    return {'scope': 'one disposable database with archived fish; response serialization excludes browser and network',
            'fish_saved': len(events), 'decode_ms': decode_ms, 'sqlite_upserts_ms': write_ms,
            'sqlite_history_read_ms': read_ms, 'json_serialization_ms': serialization_ms,
            'json_bytes': len(payload), 'research_export_ms': export_ms, 'research_export_bytes': package_size}


def performance_rows(before, after, live, live_before=None):
    rows = [{'scope': 'seven-fish same source under cProfile', 'metric': 'total_image_latency',
             'unit': 'ms', 'before': before['frame_latency_ms']['current'], 'after': after['frame_latency_ms']['current']}]
    for key, value in after['current_stage_latency_ms'].items():
        if key == 'total_processing_ms' or not isinstance(value, (int, float)):
            continue
        rows.append({'scope': 'host stages may overlap', 'metric': key, 'unit': 'ms',
                     'before': before['current_stage_latency_ms'].get(key), 'after': value})
    captions = {'published_fps': 'frames/s', 'drop_fraction': 'fraction', 'captured_frames': 'frames',
                'processed_frames': 'frames', 'dropped_frames': 'frames'}
    realtime, research = [live['profiles'][name] for name in ('realtime', 'research')]
    profile_comparison = 'loaded playback profiles (realtime vs research)'
    for name, unit in captions.items():
        rows.append({'scope': profile_comparison, 'metric': name, 'unit': unit,
                    'before': realtime[name], 'after': research[name]})
    for name in ('processing_ms', 'decode_ms', 'jpeg_ms', 'capture_to_jpeg_ms', 'queue_wait_ms'):
        for p in ('p50', 'p95'):
            rows.append({'scope': profile_comparison, 'metric': f'{name}_{p}',
                         'unit': 'ms', 'before': realtime[name][p], 'after': research[name][p]})
    if live_before:
        for profile, current in live['profiles'].items():
            earlier = live_before['profiles'][profile]
            for name, unit in captions.items():
                rows.append({'scope': f'{profile} loaded playback before and after optional work deferral',
                             'metric': name, 'unit': unit, 'before': earlier[name], 'after': current[name]})
            rows.append({'scope': f'{profile} loaded playback before and after optional work deferral',
                         'metric': 'capture_to_jpeg_ms_p95', 'unit': 'ms',
                         'before': earlier['capture_to_jpeg_ms']['p95'], 'after': current['capture_to_jpeg_ms']['p95']})
    return rows


def make_graphs(destination, before, after, live, distribution, grading, live_before=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np

    destination.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})

    def grouped(filename, title, labels, series, ylabel):
        figure, axis = plt.subplots(figsize=(max(7., len(labels)*1.02), 4.3))
        positions = np.arange(len(labels))
        width = .78/max(1, len(series))
        palette = ('#537693', '#00766b', '#d7842a', '#644e85')
        for i, (name, values) in enumerate(series.items()):
            axis.bar(positions+(i-(len(series)-1)/2)*width, values, width, label=name, color=palette[i])
        axis.set(title=title, ylabel=ylabel, xticks=positions, xticklabels=labels)
        axis.tick_params(axis='x', rotation=22 if len(labels)>4 else 0)
        axis.grid(axis='y', alpha=.18)
        axis.set_axisbelow(True)
        if len(series) > 1:
            axis.legend(frameon=False)
        figure.tight_layout()
        figure.savefig(destination/f'{filename}.png', dpi=180)
        plt.close(figure)

    fish_count = len(grading)
    grouped('feature_utilization', 'Supporting evidence applied in the diagnostic image', FEATURES,
        {'Archived': [after['recorded_before_used_counts'][k] for k in FEATURES],
         'Experimental': [after['used_counts'][k] for k in FEATURES]}, 'Fish')
    distribution_lookup = {row['split']: row for row in distribution}
    grouped('class_distribution', 'Verified reference grade counts by archive split', GRADES[:4],
            {role: [distribution_lookup[role][grade] for grade in GRADES[:4]]
             for role in ('calibration_reference', 'validation', 'held_out_test', 'quarantine')}, 'Fish records')
    grouped('grading_coverage', 'Diagnostic automatic grading coverage', ['Automatic grade', 'Ungraded'],
        {'Archived': [fish_count-after['recorded_before_counts'].get('Ungraded', 0), after['recorded_before_counts'].get('Ungraded', 0)],
         'Experimental': [fish_count-after['replay_grade_counts']['model2_plus_all'].get('Ungraded', 0),
                          after['replay_grade_counts']['model2_plus_all'].get('Ungraded', 0)]}, 'Fish')
    grouped('ungraded_reasons', 'Primary reasons for abstention', ['Missing Head', 'Low class support'],
        {'Archived': [sum('UG_MISSING_PART' in row['original_reason_codes'] for row in grading),
                      sum('UG_LOW_GRADE_SUPPORT' in row['original_reason_codes'] and 'UG_MISSING_PART' not in row['original_reason_codes']
                          and row['archive_grade'] == 'Ungraded' for row in grading)],
         'Experimental': [sum('UG_MISSING_PART' in row['current_reason_codes'] for row in grading),
                          sum('UG_WEIGHTED_SUPPORT' in row['current_reason_codes'] for row in grading)]}, 'Ungraded fish')
    grouped('anatomical_availability', 'Accepted Model 2 regions', ['Head', 'Body', 'Tail'],
        {'Archived': [sum(region in row['archive_observed_parts'].split(', ') for row in grading) for region in ('Head','Body','Tail')],
         'Current': [sum(region in row['current_observed_parts'].split(', ') for row in grading) for region in ('Head','Body','Tail')]}, 'Fish')
    grouped('association_and_rejection', 'Recorded scene outcomes', ['Missing required parts', 'Physical Head absence', 'Owned Head'],
        {'Experimental': [sum('UG_MISSING_PART' in row['current_reason_codes'] for row in grading),
                          sum(row['current_head_integrity']=='confirmed_absent' for row in grading),
                          sum('Head' in row['current_observed_parts'].split(', ') for row in grading)]}, 'Fish')
    selected = ('total_processing_ms', 'supporting_measurement_ms', 'supporting_fusion_ms', 'model2_inference_ms')
    grouped('processing_latency', 'Profiled upload latency and selected overlapping stages',
        ['End to end', 'Supporting measurements', 'Fusion', 'Model 2 inference'],
        {name: [(source['current_stage_latency_ms'].get(key) or 0)/1000 for key in selected]
         for name, source in (('Before', before), ('After', after))}, 'Seconds')
    profiles = live['profiles']
    throughput_profiles = profiles
    if live_before:
        throughput_profiles = {
            'Realtime before': live_before['profiles']['realtime'],
            'Realtime after': profiles['realtime'],
            'Research after': profiles['research'],
        }
    grouped('fps_and_drops', 'Fish-bearing playback through a single-frame queue', list(throughput_profiles),
        {'Published FPS': [v['published_fps'] for v in throughput_profiles.values()],
         'Dropped frames/s': [v['dropped_frames']/v['wall_seconds'] for v in throughput_profiles.values()]}, 'Frames per second')
    if all('torch_peak_reserved_mib' in v['memory'] for v in profiles.values()):
        grouped('memory_utilization', 'Fish-bearing playback memory', list(profiles),
            {'Torch peak allocated': [v['memory']['torch_peak_allocated_mib'] for v in profiles.values()],
             'Torch peak reserved': [v['memory']['torch_peak_reserved_mib'] for v in profiles.values()]}, 'MiB')
    names = ['model2_only', *(f'model2_plus_{x}' for x in FEATURES[1:]), 'model2_plus_all']
    proposed = [sum(row['variants'][name]['proposed_support'] is not None
                    and row['variants'][name]['grade'] == 'Ungraded' for row in after['fish']) for name in names]
    grouped('feature_ablation', 'Six scoring policies on one diagnostic image',
            ['Model 2', '+ Size', '+ Crack', '+ HSV', '+ Texture', '+ All'],
            {'Automatic grades': [fish_count-after['replay_grade_counts'][name].get('Ungraded', 0) for name in names],
             'Ungraded with proposed score': proposed}, 'Fish')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archive', 'before', 'after', 'live', 'junit', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--database', type=Path)
    parser.add_argument('--live-before', type=Path)
    parser.add_argument('--idle-playback', type=Path)
    parser.add_argument('--additional-smoke', type=Path)
    parser.add_argument('--profile-io', action='store_true')
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[2]
    evidence, source_rows, bank, manifest = read_export(args.archive)
    distribution, audit = audit_sources(project, args.archive, evidence, database=args.database)
    audit.update(archive_manifest=manifest, archived_bank_policy=bank, diagnostic_anatomy=diagnostics(source_rows))
    before, after, live = read(args.before), read(args.after), read(args.live)
    live_before = read(args.live_before) if args.live_before else None
    io = profile_io(project, args.archive, source_rows) if args.profile_io else None
    grading = grading_rows(after, audit['diagnostic_anatomy'])
    args.output.mkdir(parents=True, exist_ok=True)
    write_json(args.output/'dataset_integrity_report.json', audit)
    write_json(args.output/'regression_test_results.json', junit(args.junit))
    write_json(args.output/'measured_replay.json', {'before': before, 'after': after, 'playback': live,
        'playback_before_deferral': live_before, 'idle_annotated_playback': read(args.idle_playback) if args.idle_playback else None,
        'additional_cpu_smoke': read(args.additional_smoke) if args.additional_smoke else None, 'archived_io_profile': io})
    write_csv(args.output/'dataset_distribution.csv', distribution)
    write_csv(args.output/'grading_before_after.csv', grading)
    timings = performance_rows(before, after, live, live_before)
    if io:
        timings.extend({'scope': 'disposable archived evidence store', 'metric': key, 'unit': 'ms',
                        'before': None, 'after': value} for key, value in io.items() if key.endswith('_ms'))
    write_csv(args.output/'performance_before_after.csv', timings)
    write_csv(args.output/'feature_utilization_report.csv', [
        {'component': name, 'archive_applied_fish': after['recorded_before_used_counts'][name],
         'experimental_applied_fish': after['used_counts'][name],
         'experimental_eligible_fish': sum(row['variants']['model2_plus_all']['features'].get(name, {}).get('eligible', False)
                                          for row in after['fish']), 'fish': len(grading)}
        for name in FEATURES])
    make_graphs(args.output/'graphs', before, after, live, distribution, grading, live_before)


if __name__ == '__main__':
    main()
