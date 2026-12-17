"""Replay a local image through the upload API with isolated observation storage."""

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from zipfile import ZipFile


def read_image(path):
    if path.suffix.lower() != ".zip":
        return path.name, path.read_bytes()
    with ZipFile(path) as archive:
        originals = [item for item in archive.namelist()
                     if item.startswith("images/original/") and not item.endswith("/")]
        if len(originals) != 1:
            raise ValueError("Supply an image or a research ZIP containing one original.")
        return Path(originals[0]).name, archive.read(originals[0])


def verdict_trace(fish):
    analysis = fish["analysis"]
    fusion = analysis.get("supporting_feature_fusion") or {}
    components = fusion.get("components") or {}
    body = (analysis.get("part_results") or {}).get("Body") or {}
    color = components.get("color") or {}
    return {
        "fish_id": fish["id"], "bbox": fish["bbox"], "grade": fish["quality"],
        "support": fish["quality_confidence"], "reason_codes": analysis.get("reason_codes"),
        "verdict_reason": analysis.get("verdict_reason_text"), "verdict_source": analysis.get("verdict_source"),
        "observed_regions": analysis.get("observed_regions"),
        "body_grade_evidence": body.get("grade_evidence"),
        "body_highlight_measurements": (analysis.get("body_feature_measurements") or {}).get("body_highlights"),
        "body_highlights_corroborate_class_c": (color.get("provisional_attributes") or {}).get(
            "body_highlights_corroborate_class_c"),
        "model2_grade": fusion.get("original_grade"), "model2_support": fusion.get("original_support"),
        "regional_weights": analysis.get("effective_weights"),
        "features": {name: {key: component.get(key) for key in (
            "eligible", "used_in_final_decision", "applied_weight", "actual_weighted_contribution",
            "actual_influence", "exclusion_reason", "decision_rule")}
            for name, component in components.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-id", help="Use the named local Model 2 for this process.")
    parser.add_argument("--cpu-threads", type=int, default=6)
    parser.add_argument("--profiles", nargs="+", choices=("quick", "full"), default=("quick", "full", "quick"))
    args = parser.parse_args()
    if args.cpu_threads < 1:
        parser.error("--cpu-threads must be positive")

    import cv2
    import torch
    from fastapi.testclient import TestClient

    from src.api import app as runtime
    from src.api.learning_store import LearningStore
    from src.inference.model_registry import get_model_registry

    cv2.setNumThreads(1)
    torch.set_num_threads(args.cpu_threads)
    filename, image = read_image(args.source)
    if not runtime.model.load():
        raise RuntimeError(runtime.model.error)
    if args.model_id:
        # This comparison uses the normal switch path without saving a new app default.
        with patch.object(get_model_registry(), "persist_model2_selection"):
            runtime.quality_model.switch_model(args.model_id)
    elif not runtime.quality_model.load():
        raise RuntimeError(runtime.quality_model.error)
    engine = runtime.quality_model._grading_engine
    report = {
        "source_sha256": hashlib.sha256(image).hexdigest(), "source": filename,
        "model1_sha256": runtime.model.checkpoint_sha256_full,
        "model2": runtime.quality_model.active_model_id, "model2_sha256": runtime.quality_model.checkpoint_sha256_full,
        "device": str(runtime.quality_model.device), "torch_threads": torch.get_num_threads(),
        "opencv_threads": cv2.getNumThreads(), "grading_policy": asdict(engine.config.to_policy()),
        "supporting_features": engine.supporting_fusion_config.snapshot(),
        "timing_scope": "Local API request elapsed time, excluding browser rendering and network transfer",
        "analysis_runs": [],
    }
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        store = LearningStore(root / "inspection.sqlite3", root / "learning_media")
        client = TestClient(runtime.app)
        with patch.object(runtime, "get_learning_store", return_value=store):
            for profile in args.profiles:
                started = perf_counter()
                response = client.post("/api/analyze-image", content=image,
                                       headers={"X-Analysis-Profile": profile, "X-Filename": filename})
                elapsed = (perf_counter() - started) * 1000
                response.raise_for_status()
                analysis = response.json()
                fish_count = len(analysis["fish"])
                report["analysis_runs"].append({
                    "profile": profile, "api_wall_ms": elapsed, "detected_fish": fish_count,
                    "amortized_ms_per_detected_fish": elapsed / fish_count if fish_count else None,
                    "response_bytes": len(response.content), "counts": analysis["quality_counters"],
                    "performance": analysis["performance"], "fish": [verdict_trace(row) for row in analysis["fish"]],
                })
                print(f"{profile}: {elapsed / 1000:.2f}s, {analysis['quality_counters']}", flush=True)
    runs = report["analysis_runs"]
    report["verdict_parity"] = all(run["fish"] == runs[0]["fish"] for run in runs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not report["verdict_parity"]:
        raise SystemExit("Repeated profiles differed; see the recorded per-fish evidence.")


if __name__ == "__main__":
    main()
