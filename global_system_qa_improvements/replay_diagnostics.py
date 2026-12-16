"""Run a read-only, unlabelled grading replay with the selected local checkpoints."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "Thesis/sardinella-lemuru-ml"
ARCHIVE = ROOT / "fish-research-dataset_20261206_095544.zip"
BACKENDS = ("geometry_only", "mobilesam_experimental")


def inputs():
    with ZipFile(ARCHIVE) as archive:
        files = [name for name in archive.namelist() if name.startswith("images/original/") and not name.endswith("/")]
        for index, name in enumerate(files, 1):
            yield f"research-archive-original-{index}", name, archive.read(name)
    for name in ("_trace_fish_1.jpg", "_trace_fish_2.jpg"):
        yield name, name, (PROJECT / name).read_bytes()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--profiles", action="store_true", help="Apply current Quick and Full measurement profiles.")
    options = parser.parse_args()
    if options.repeats < 1:
        parser.error("--repeats must be positive")

    sys.path.insert(0, str(PROJECT))
    import cv2
    import torch
    from src.api import app as runtime
    from src.api.image_analysis import decode_uploaded_image

    cv2.setNumThreads(1)
    torch.set_num_threads(8)
    if not runtime.model.load():
        raise RuntimeError(runtime.model.error)
    if not runtime.quality_model.load():
        raise RuntimeError(runtime.quality_model.error)

    frames = [(label, sha256(data).hexdigest(), decode_uploaded_image(
        data, name, max_bytes=runtime.FISH_UPLOAD_MAX_BYTES,
        max_dimension=runtime.FISH_UPLOAD_MAX_DIMENSION, max_pixels=runtime.FISH_UPLOAD_MAX_PIXELS,
    )) for label, name, data in inputs()]
    rows = []
    for backend in BACKENDS:
        kwargs = {"segmentation_backend": backend}
        if options.profiles:
            kwargs["analysis_profile"] = "quick" if backend == "geometry_only" else "full"
        runtime.image_analyzer.analyze(frames[1][2], **kwargs)
        for label, digest, frame in frames:
            for repeat in range(1, options.repeats + 1):
                start = perf_counter()
                result = runtime.image_analyzer.analyze(frame, **kwargs)
                elapsed_ms = round((perf_counter() - start) * 1000, 3)
                analyses = [fish["analysis"] for fish in result["fish"]]
                rows.append({
                    "source": label, "image_sha256": digest, "backend": backend, "repeat": repeat,
                    "elapsed_ms": elapsed_ms, "shape": list(frame.shape),
                    "counts": result["quality_counters"],
                    "reason_counts": dict(Counter(code for item in analyses for code in (item.get("reason_codes") or []))),
                    "verdict_sources": dict(Counter(item.get("verdict_source") or "model2_or_policy" for item in analyses)),
                    "provisional_counts": dict(Counter(item.get("provisional_grade") or "unavailable" for item in analyses)),
                    "stage_ms": {key: value for key, value in result["performance"].items() if key.endswith("_ms")},
                })
                print(backend, label, repeat, elapsed_ms, flush=True)
    payload = {
        "variant": options.variant, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "model1": runtime.model.weights_path.name, "model1_device": str(runtime.model.device),
        "model1_integrity": runtime.model.checkpoint_integrity, "model2": runtime.quality_model.active_model_id,
        "model2_device": str(runtime.quality_model.device), "model2_integrity": runtime.quality_model.checkpoint_integrity,
        "torch": torch.__version__, "torch_threads": torch.get_num_threads(),
        "opencv": cv2.__version__, "opencv_threads": cv2.getNumThreads(), "samples": rows,
    }
    options.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
