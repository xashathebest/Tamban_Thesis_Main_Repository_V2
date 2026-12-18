"""Replay the original photo with isolated history. Run from the application directory."""
import argparse, cProfile, hashlib, io, json, os, pstats, subprocess, sys, threading
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

AUDIT = Path(__file__).resolve().parents[1]
PROJECT = AUDIT.parent / 'Thesis/sardinella-lemuru-ml'
sys.path.insert(0, str(PROJECT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--profiles', nargs='+', default=['quick','full']*4)
    ap.add_argument('--exports', nargs='*', default=[])
    ap.add_argument('--profile', action='store_true')
    ap.add_argument('--extend', action='store_true')
    ap.add_argument('--source', type=Path)
    ap.add_argument('--baseline', action='store_true')
    ap.add_argument('--clip', type=Path, help='Replay a short local clip in place of the photo')
    ap.add_argument('--static-video', action='store_true', help='Repeat the audit photo for a controlled stability test')
    args = ap.parse_args()
    path = AUDIT / '03_performance' / args.name
    with TemporaryDirectory() as d:
        if args.baseline:
            # Read baseline sources without checking out over the working tree.
            import shutil
            base = Path(d)/'baseline'
            base.mkdir()
            code=subprocess.check_output(['git','archive','--format=zip','ceff90b48c017d5ae71323444b26b67342b35d9f','src','frontend'],cwd=PROJECT)
            with ZipFile(io.BytesIO(code)) as archive:
                archive.extractall(base)
            for folder in ['configs','models']:
                shutil.copytree(PROJECT/folder,base/folder)
            sys.path.insert(0,str(base))
        os.environ['FISH_INSPECTION_DB_PATH'] = str(Path(d)/'inspection.db')
        import cv2, torch, psutil, numpy as np
        from fastapi.testclient import TestClient
        imported=perf_counter()
        from src.api import app as api
        startup_ms=(perf_counter()-imported)*1000
        if args.baseline:
            assert Path(api.__file__).is_relative_to(base)
        from src.api.learning_store import LearningStore
        store = LearningStore(Path(d)/'evidence.db', Path(d)/'learning_media')
        api.get_learning_store = lambda: store
        from types import SimpleNamespace
        api.inspection_database = SimpleNamespace(path=store.path)
        cv2.setNumThreads(1)
        torch.set_num_threads(6)
        client = TestClient(api.app)
        if args.static_video:
            source = args.source or next((Path.home()/'Downloads').glob('fish-research-dataset_20261217_071233*.zip'))
            with ZipFile(source) as z:
                member, = [k for k in z.namelist() if k.startswith('images/original/')]
                frame = cv2.imdecode(np.frombuffer(z.read(member),np.uint8),cv2.IMREAD_COLOR)
            h,w = frame.shape[:2]
            size = (960, 2*round(480*h/w))
            frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            args.clip = Path(d)/'static.avi'
            writer = cv2.VideoWriter(str(args.clip),cv2.VideoWriter_fourcc(*'MJPG'),10,size)
            assert writer.isOpened()
            for _ in range(12):
                writer.write(frame)
            writer.release()
        if args.clip:
            image = args.clip.read_bytes()
        else:
            source = args.source or next((Path.home()/'Downloads').glob('fish-research-dataset_20261217_071233*.zip'))
            with ZipFile(source) as z:
                member, = [k for k in z.namelist() if k.startswith('images/original/')]
                image = z.read(member)
        report = dict(startup_with_model2_ms=startup_ms, python=sys.version,torch=torch.__version__,numpy=np.__version__,opencv=cv2.__version__,
                      source_sha256=hashlib.sha256(image).hexdigest(),runs=[],exports=[],threads=torch.get_num_threads())
        for name,model in [('model1',api.model),('model2',api.quality_model)]:
            loaded=model.model is not None
            start=perf_counter()
            if not model.load():
                raise RuntimeError(model.error)
            report[name] = dict(already_loaded=loaded, load_call_ms=(perf_counter()-start)*1000,device=str(model.device),
                                 checkpoint=getattr(model,'checkpoint_sha256_full',None))
        print(report,flush=True)
        if args.profile:
            original = api.image_analyzer.analyze
            def profile(*a,**kw):
                profiler = cProfile.Profile()
                result=profiler.runcall(original,*a,**kw)
                with open(str(path)+'_'+kw['analysis_profile']+'.txt','w',encoding='utf8') as f:
                    pstats.Stats(profiler,stream=f).strip_dirs().sort_stats('cumulative').print_stats(110)
                return result
            api.image_analyzer.analyze=profile
        proc = psutil.Process()
        samples=[]
        def sample():
            for line in monitor.stdout:
                try:
                    samples.append(list(map(int,line.strip().split(','))))
                except ValueError:
                    pass
        monitor=subprocess.Popen(['nvidia-smi','--query-gpu=utilization.gpu,memory.used','--format=csv,noheader,nounits','-lms','250'],
                                 stdout=subprocess.PIPE,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        threading.Thread(target=sample,daemon=True).start()
        token=None
        def save():
            path.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf8')
        try:
            if args.clip:
                from src.api.image_analysis import VideoUploadAnalyzer
                from time import monotonic
                capture = cv2.VideoCapture(str(args.clip))
                assert capture.isOpened()
                fps = capture.get(cv2.CAP_PROP_FPS)
                origin = monotonic() - capture.get(cv2.CAP_PROP_FRAME_COUNT)/fps
                timings, observations = [], []
                original_record = api.service._record_quality_observation
                def record(detection, result, *a, **kw):
                    observations.append([len(timings), int(detection.track_id), result.quality])
                    return original_record(detection, result, *a, **kw)
                api.service._record_quality_observation = record
                try:
                    while True:
                        ok, frame = capture.read()
                        if not ok:
                            break
                        torch.cuda.synchronize()
                        start = perf_counter()
                        api.service.process_frame(frame, cv2, captured_at=origin+len(timings)/fps)
                        torch.cuda.synchronize()
                        timings.append(round(1000*(perf_counter()-start),3))
                        assert api.state.segmenter_status != "error", api.state.segmenter_message
                finally:
                    capture.release()
                    api.service._record_quality_observation = original_record
                snap = api.state.snapshot()
                report["camera_replay"] = dict(frame_ms=timings, observations=observations,
                    counters=snap["counters"], quality=snap["quality_counters"], interval=api.FISH_QUALITY_INTERVAL,
                    median_ms=float(np.median(timings)), p95_ms=float(np.percentile(timings,95)),
                    processing_fps=len(timings)*1000/sum(timings))
                save()
                print(report["camera_replay"],flush=True)
                api.quality_model.reset_tracks()
                api.model.reset_tracker()
                for profile in args.profiles:
                    result = VideoUploadAnalyzer(api.image_analyzer).analyze(args.clip, lambda *a, **kw: None,
                                                                             analysis_profile=profile)
                    run = {k:result[k] for k in ("frames_processed","quality_counters","performance","counting","frame_detection_counts")}
                    run["tracks"] = [[f["id"], f["quality"], f["analysis"]["video_tracking"]] for f in result["fish"]]
                    report["runs"].append(run)
                    print(run,flush=True)
                    save()
                return
            for idx,profile in enumerate(args.profiles):
                headers={'X-Analysis-Profile':profile,'X-Filename':Path(member).name}
                if args.extend and token and profile=='full':
                    headers['X-Inspection-Token']=token
                if torch.cuda.is_available():
                    torch.cuda.synchronize()
                    torch.cuda.reset_peak_memory_stats()
                first=len(samples)
                start=perf_counter()
                proc.cpu_percent()
                response=client.post('/api/analyze-image',content=image,headers=headers)
                if torch.cuda.is_available():
                    torch.cuda.synchronize()
                elapsed=(perf_counter()-start)*1000
                cpu=proc.cpu_percent()/psutil.cpu_count()
                gpu=samples[first:]
                response.raise_for_status()
                r=response.json()
                token=r.get('inspection_token')
                fish=[]
                for f in r['fish']:
                    a=f['analysis']
                    w=a.get('whole_fish_feature_measurements',{})
                    comp=a.get('supporting_feature_fusion',{}).get('components',{})
                    fish.append(dict(id=f['id'],grade=f['quality'],support=f['quality_confidence'],reasons=a['reason_codes'],
                        brightness=w.get('features',{}).get('color',{}).get('raw_measurements',{}).get('mean_value'),
                        execution=a.get('measurement_execution'),mask=a.get('segmentation',{}).get('reasons'),
                        geometry=a.get('geometry_summary'), provenance=a.get('execution_provenance'),
                        mask_checks=a.get('segmentation',{}).get('engineering_checks_passed'),
                        damage_status=a.get('damage_summary',{}).get('status'),
                        weights={k:v.get('applied_weight') for k,v in comp.items()},timing=a.get('performance')))
                run=dict(profile=profile,api_ms=elapsed,bytes=len(response.content),cpu_pct=cpu,
                         gpu_pct=np.mean([x[0] for x in gpu]).item() if gpu else None,
                         gpu_samples=len(gpu),peak_device_mib=max((x[1] for x in gpu),default=None),
                         peak_torch_mib=torch.cuda.max_memory_allocated()/1048576 if torch.cuda.is_available() else None,
                         fish=fish,performance=r['performance'],server_timing=response.headers.get('Server-Timing'),
                         n_masks=sum(bool(f['analysis'].get("whole_fish_mask_overlay")) for f in r["fish"]),
                         post=[sorted(f['analysis'].get('post_inspection_research',{})) for f in r['fish']],
                         brightness_api=[f['analysis'].get("brightness",{}).get("mean_brightness") for f in r["fish"]])
                print(idx,profile,round(elapsed),r['quality_counters'],[v['support'] for v in fish],flush=True)
                report['runs'].append(run)
                save()
                if idx==0:
                    ids=[f['learning']['observation_id'] for f in r['fish']]
            for detail in args.exports:
                start=perf_counter()
                response=client.post('/api/export/research',json={'detail':detail,'observation_ids':ids})
                elapsed=(perf_counter()-start)*1000
                response.raise_for_status()
                with ZipFile(io.BytesIO(response.content)) as z:
                    assert z.testzip() is None
                    if detail!='summary':
                        assert any(n.startswith('images/original/') for n in z.namelist())
                    if detail=='full':
                        assert any(n.endswith('.npz') for n in z.namelist())
                    inventory = json.loads(z.read('artifact_manifest.json'))['artifacts']
                    derived = [n for n in z.namelist() if n.endswith('/export_measurements.json')]
                    if detail == 'full' and not args.baseline:
                        for n in z.namelist():
                            if n.endswith('/derived_geometry.json'):
                                geometry = json.loads(z.read(n))
                                if geometry['status'] == 'derived':
                                    assert geometry['matches_recorded_dimensions'], n
                    for n in derived:
                        extra = json.loads(z.read(n))
                        assert extra['native_texture'] and 'normalized_crack' in extra
                        assert extra['origin']=='complete_export' and not extra['used_for_grading']
                    for item in inventory:
                        if item.get('sha256'):
                            assert hashlib.sha256(z.read(item['path'])).hexdigest()==item['sha256']
                    info=dict(detail=detail,api_ms=elapsed,bytes=len(response.content),members=len(z.namelist()),
                              pixel_tables=sum(n.endswith('.npz') for n in z.namelist()),
                              sampling_masks=sum(n.endswith('/exclusive_feature_sample.png') for n in z.namelist()),
                              derived_visualizations=sum(n.endswith('/export_visualizations.json') for n in z.namelist()),
                              derived_measurements=len(derived),
                              integrity='passed',timings=json.loads(z.read('provenance/export_execution.json')) if 'provenance/export_execution.json' in z.namelist() else None)
                    print(info,flush=True)
                    report['exports'].append(info)
                    save()
        finally:
            monitor.terminate()
            monitor.wait()

if __name__=='__main__':
    main()
