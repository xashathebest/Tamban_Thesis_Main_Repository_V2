"""Isolated local API replay. Recorded AI decisions are never accuracy labels."""
from pathlib import Path
import csv, io, os, sys, json, tempfile, zipfile, hashlib, time, statistics
from types import SimpleNamespace
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path[:0] = [str(ROOT / "Thesis/sardinella-lemuru-ml"), str(ROOT / "global_detection_grading_performance_repair")]
from read_research_record import resolve

def inputs():
    for label in ("20261219_104439", "20261217_071233", "20261217_071541", "20261218_035717", "20261218_184137"):
        files = sorted(p for base in [Path.home()/"Downloads", ROOT] for p in base.glob("fish-research-dataset_"+label+"*.zip"))
        if not files:
            continue
        with zipfile.ZipFile(files[0]) as z:
            image = z.read(next(k for k in z.namelist() if k.startswith("images/original/")))
            yield label, image, z

def project(f):
    a=f['analysis']
    s=a.get("supporting_feature_fusion") or {}
    h=a.get("head_integrity") or {}
    return dict(id=f.get("id",f.get("track_id")),bbox=f["bbox"],grade=f["quality"],
        **{k:a.get(k) for k in ("provisional_grade","provisional_score","final_support","verdict_reason_code",
        "reason_codes","verdict_reason_text","weighted_scores","effective_weights","original_weight_coverage",
        "observed_regions","grade_margin","decision_audit","traceability")},
        head={k:h.get(k) for k in ("state","candidate_review","decision_reason","orientation_reliable")},
        anatomy={k:v.get('state') for k,v in (a.get('anatomical_verification') or {}).get('parts',{}).items()},
        components={k:{i:v.get(i) for i in ('measurement_method','measurement_reliability','eligible','scoring_basis',
            'calibration_exclusion_reason','configured_weight','effective_weight','applied_weight','reason','exclusion_reason',
            'weighted_contribution','actual_weighted_contribution','class_evidence')} for k,v in s.get("components",{}).items()},
        crack=(s.get("components",{}).get("crack") or {}).get("crack_hypothesis"), candidate=s.get('combined_scores'),gate=s.get("reason"))

class Monitor:
    """Host-wide samples, with PyTorch allocated peak collected separately."""
    def __init__(self):
        import threading, psutil
        self.stop = threading.Event()
        self.samples = []
        self.gpu = None
        try:
            import pynvml as nv
            nv.nvmlInit()
            self.gpu = nv.nvmlDeviceGetHandleByIndex(0)
        except Exception as exc:
            print("NVML unavailable",type(exc).__name__)
        def collect():
            psutil.cpu_percent()
            while not self.stop.wait(.25):
                sample = dict(cpu=psutil.cpu_percent())
                if self.gpu is not None:
                    try:
                        sample.update(gpu=nv.nvmlDeviceGetUtilizationRates(self.gpu).gpu,
                                      vram_mib=nv.nvmlDeviceGetMemoryInfo(self.gpu).used/2**20)
                    except nv.NVMLError:
                        self.gpu = None
                self.samples.append(sample)
        self.thread = threading.Thread(target=collect,daemon=True)
        self.thread.start()

    def finish(self):
        self.stop.set()
        self.thread.join()
        metrics = {"sample_count":len(self.samples)}
        for key in ("cpu","gpu","vram_mib"):
            values = [s[key] for s in self.samples if key in s]
            metrics[key] = (max(values) if key=="vram_mib" else statistics.mean(values)) if values else None
        return metrics


def main(stage):
    import torch, cv2
    from fastapi.testclient import TestClient
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    with tempfile.TemporaryDirectory() as d:
        os.environ["FISH_INSPECTION_DB_PATH"]=str(Path(d)/"temp.db")
        from src.api import app as api
        from src.api.learning_store import LearningStore
        from src.api.export import inspection_row
        from src.api.research_export import build_research_zip
        store=LearningStore(Path(d)/"record.db",Path(d)/"media")
        api.get_learning_store=lambda:store
        api.inspection_database=SimpleNamespace(path=store.path)
        assert api.model.load() and api.quality_model.load()
        client=TestClient(api.app)
        result=[]
        seen=set()
        for label,image,z in inputs():
            digest=hashlib.sha256(image).hexdigest()
            if stage=="before":
                events=[resolve(z,json.loads(z.read(m))) for m in z.namelist() if m.endswith('/recorded_ai_event.json')]
                (OUT/(label+".json")).write_text(json.dumps(dict(sha256=digest,fish=[project(f) for f in events]),indent=2))
            if digest in seen:
                continue
            seen.add(digest)
            for mode in (["quick","full","quick","quick"] if len(seen)==1 else ["quick"]):
                monitor = Monitor()
                if torch.cuda.is_available():
                    torch.cuda.reset_peak_memory_stats()
                start=time.perf_counter()
                response=client.post("/api/analyze-image",content=image,headers={"X-Analysis-Profile":mode,"X-Filename":"qa.jpg"})
                elapsed=time.perf_counter()-start
                metrics = monitor.finish()
                if torch.cuda.is_available():
                    metrics["torch_peak_allocated_mib"] = torch.cuda.max_memory_allocated()/2**20
                response.raise_for_status()
                data=response.json()
                fish=data['fish']
                rows=[project(f) for f in fish]
                print(label,mode,round(elapsed,3),len(fish),[f["quality"] for f in fish],flush=True)
                assert all(inspection_row(f)["grade"]==f["quality"] for f in fish)
                if stage!="before" and mode=="full":
                    export_start = time.perf_counter()
                    with build_research_zip(fish,root=Path(d),database=store.path,media_root=store.media_root, detail="summary") as stream,zipfile.ZipFile(stream) as zz:
                        metrics["summary_export_seconds"] = time.perf_counter()-export_start
                        metrics["summary_bytes"] = stream.seek(0,2)
                        assert not zz.testzip()
                        table=list(csv.DictReader(io.StringIO(zz.read("summary/fish.csv").decode("utf-8-sig"))))
                        assert len(table)==len(fish)
                        assert sorted(r["original_ai_grade"] for r in table)==sorted(f["quality"] for f in fish)
                        if any(r["decision_audit"] for r in rows):
                            assert all(json.loads(r["decision_audit"])["final_grade"]==r["original_ai_grade"] for r in table)
                perf = (fish[0]["analysis"].get("frame_performance") or data.get("performance") or {}) if fish else {}
                stages = {k:v for k,v in perf.items() if k.endswith(("_ms","_execution")) or k in
                          ("startup_ms_outside_frame","first_call_includes_lazy_warmup","core_cache_hit")}
                result.append(dict(label=label,source=digest,mode=mode,seconds=elapsed,fish=rows,metrics=metrics,stages=stages,
                    origin=fish[0]['analysis'].get('execution_provenance') if fish else None))
                (OUT/(stage+".json")).write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":
    if sys.argv[1] not in ("before", "after", "final"):
        raise SystemExit("Use before, after or final")
    if sys.argv[1] == "before" and (OUT/"before.json").exists():
        raise SystemExit("The original before.json is frozen.")
    main(sys.argv[1])
