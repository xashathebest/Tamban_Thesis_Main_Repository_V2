"""Checkpoint-backed operational benchmark; no ground-truth accuracy claims."""
from __future__ import annotations
import argparse
import cProfile
import io
import json
from hashlib import sha256
from pathlib import Path
import pstats
from time import perf_counter
import zipfile
import cv2
import numpy as np

from src.api.image_analysis import StillImageAnalyzer
from src.inference.model_registry import ModelRegistry
from src.inference.yolo_fish_detector import YoloFishDetector
from src.inference.yolo_quality_model import YoloQualityModel
from src.inference.inspection_evidence import utilization_totals


def run(archive,output,device="auto",profile=False,baseline=False,baseline_ref="8f647b0"):
    root=Path(__file__).resolve().parents[2]
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    registry=ModelRegistry(root)
    first=registry.get_default_model1_id();second=registry.get_default_model2_id()
    detector=YoloFishDetector(registry.resolve_checkpoint_path(first),confidence_threshold=.5,device=device,image_size=768)
    quality_class=YoloQualityModel
    if baseline:
        import subprocess,sys,types
        for name in ("surface_evidence","yolo_quality_model"):
            module_name=f"src.inference._benchmark_original_{name}"
            module=types.ModuleType(module_name);module.__file__=str(root/"src/inference"/(name+".py"));sys.modules[module_name]=module
            source=subprocess.check_output(["git","show",f"{baseline_ref}:Thesis/sardinella-lemuru-ml/src/inference/{name}.py"],cwd=root).decode("utf-8")
            exec(compile(source,module.__file__,"exec"),module.__dict__)
            if name=="surface_evidence":
                import src.inference.surface_evidence as active_surface
                active_surface.measure_owned_surface=module.measure_owned_surface
            else:quality_class=module.YoloQualityModel
    quality=quality_class(registry.resolve_checkpoint_path(second),model_id=second,confidence_threshold=.25,
        device=device,image_size=registry.get_model(second).input_size,quality_inference_mode="full_frame")
    if not detector.load():raise RuntimeError(detector.error)
    if not quality.load():raise RuntimeError(quality.error)
    with zipfile.ZipFile(archive) as z:
        name=next(n for n in z.namelist() if n.startswith("images/decoded/"))
        frame=cv2.imdecode(np.frombuffer(z.read(name),np.uint8),cv2.IMREAD_COLOR)
    analyzer=StillImageAnalyzer(detector,quality)
    samples=[]
    for repeat in range(2):
        profiler=cProfile.Profile();start=perf_counter()
        if profile:profiler.enable()
        result=analyzer.analyze(frame,frame_id=f"operational-qa-{repeat}",segmentation_backend="mobilesam_experimental")
        if profile:profiler.disable()
        elapsed=(perf_counter()-start)*1000
        serialized_started=perf_counter()
        encoded=json.dumps(result,separators=(",",":"),allow_nan=False).encode("utf-8")
        serialization_ms=(perf_counter()-serialized_started)*1000
        rows=result.get("fish",[])
        samples.append({"repeat":repeat,"latency_ms":elapsed,"fish_count":len(rows),"model1_id":first,"model2_id":second,
            "requested_device":device,"profiler_enabled":profile,"baseline_quality_and_surface_ref":baseline_ref if baseline else None,
            "source_pixel_sha256":sha256(frame.tobytes()).hexdigest(),"image_shape":list(frame.shape),
            "model1_checkpoint_sha256":detector.checkpoint_sha256,"model2_checkpoint_sha256":quality.checkpoint_sha256_full,
            "json_serialization_ms":serialization_ms,"response_bytes":len(encoded),
            "latency_scope":"Decoded frame through inference, pixels, overlays and normalized payload; excludes HTTP, browser and database writes.",
            "performance":result.get("performance"),"utilization":utilization_totals(rows),
            "fish":[{"id":e["id"],"grade":e.get("quality"),"scope":e.get("analysis",{}).get("inspection_evidence",{}).get("geometry",{}).get("measurement_scope"),
                     "inspection_error":e.get("analysis",{}).get("inspection_evidence_error"),"segmentation":{k:v for k,v in e.get("analysis",{}).get("segmentation",{}).items() if k in {"provenance","timings","status"}}} for e in rows]})
        if profile:
            stream=io.StringIO();pstats.Stats(profiler,stream=stream).strip_dirs().sort_stats("cumtime").print_stats(65)
            (output/f"profile_{repeat}.txt").write_text(stream.getvalue(),encoding="utf-8")
        (output/"runtime.json").write_text(json.dumps(samples,indent=2,allow_nan=False),encoding="utf-8")
        print(json.dumps({"repeat":repeat,"latency_ms":elapsed,"fish_count":len(rows),"errors":[e["inspection_error"] for e in samples[-1]["fish"] if e["inspection_error"]]}),flush=True)
    return samples


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("archive");parser.add_argument("output");parser.add_argument("--device",default="auto");parser.add_argument("--profile",action="store_true")
    parser.add_argument("--baseline",action="store_true")
    parser.add_argument("--baseline-ref",default="8f647b0")
    args=parser.parse_args();run(args.archive,args.output,args.device,args.profile,args.baseline,args.baseline_ref)
