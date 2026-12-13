"""Explicit Model 1 v2 -> v3 fine-tuning; importing this module never trains.

Annotation auditing uses only the standard library. Native ML dependencies are
loaded only by checkpoint inspection, preparation, training and comparison.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import itertools
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen


PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_NDJSON = PROJECT / "notebooks/annotate.ndjson"
DEFAULT_WEIGHTS = PROJECT / "models/fish_detector/weights/model1_v2_yolo26s_best.pt"
DEFAULT_OUTPUT = PROJECT / "notebooks/Tamban_Model1_Retrain/model1_v3"
ACTIVE_DATASET = DEFAULT_OUTPUT / "active_dataset.json"
DEFAULT_EXCLUSIONS = PROJECT / "configs/model1_v3_exclusions.json"
LIMITATION = (
    "Internal development comparison only. Prior checkpoint exposure and physical "
    "specimen independence are unknown. Capture-date grouping reduces scene leakage "
    "but does not establish independent generalization performance."
)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def source_identity(url):
    """Compare references without exposing signed URLs in reports."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


@dataclass
class AnnotationAudit:
    path: Path
    metadata: dict
    records: list
    report: dict

    def require_valid(self):
        if self.report["errors"]:
            raise ValueError("Annotation audit failed; see annotation_audit.json. No records were discarded.")


def inspect_annotations(path=DEFAULT_NDJSON, output=None):
    """Read every record and retain every box; errors prohibit preparation."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Required annotation export: {path}")
    records, errors, warnings = [], [], []
    dataset = None
    files, stems, sources = {}, {}, {}
    boxes_total, rounded_edges, max_edge_excess = 0, 0, 0.0
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            errors.append(f"Line {line_number}: invalid JSON")
            continue
        if not isinstance(record, dict):
            errors.append(f"Line {line_number}: record must be an object")
            continue
        if dataset is None:
            dataset = record
            if record.get("type") != "dataset" or record.get("task") != "detect":
                errors.append("First record must describe an object detection dataset")
            if record.get("class_names") != {"0": "Fish"}:
                errors.append("Required exact class mapping is 0: Fish")
            continue
        if record.get("type") != "image":
            errors.append(f"Line {line_number}: expected image record")
            continue
        records.append(record)
        prefix = f"Line {line_number}"
        filename = record.get("file")
        safe_name = (
            isinstance(filename, str) and filename not in {"", ".", ".."}
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', filename)
            and not filename.endswith((".", " "))
            and Path(filename).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        )
        if not safe_name:
            errors.append(f"{prefix}: invalid or unsafe image filename")
        else:
            key = filename.casefold()
            stem = Path(filename).stem.casefold()
            if key in files or stem in stems:
                errors.append(f"{prefix}: duplicate image filename or label stem")
            files[key], stems[stem] = line_number, line_number
        url = record.get("url")
        if url:
            try:
                parts = urlsplit(url)
                if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
                    raise ValueError
                identity = source_identity(url)
                if identity in sources:
                    errors.append(f"{prefix}: duplicate image URL reference")
                sources[identity] = line_number
            except (ValueError, TypeError, AttributeError):
                errors.append(f"{prefix}: invalid image URL")
        else:
            warnings.append(f"{prefix}: no remote URL; original local image required")
        for dimension in ("width", "height"):
            value = record.get(dimension)
            if type(value) is not int or value <= 0:
                errors.append(f"{prefix}: invalid {dimension}")
        if record.get("split") not in {"train", "val", "test"}:
            errors.append(f"{prefix}: invalid original split")
        annotations = record.get("annotations")
        boxes = annotations.get("boxes") if isinstance(annotations, dict) else None
        if not isinstance(boxes, list):
            errors.append(f"{prefix}: missing boxes array (use [] for verified negatives)")
            continue
        if set(annotations) != {"boxes"}:
            errors.append(f"{prefix}: unsupported annotation fields; refusing to discard them")
        boxes_total += len(boxes)
        seen_boxes = set()
        for box_number, box in enumerate(boxes):
            box_error = f"{prefix}, box {box_number}: invalid normalized Fish box"
            if not isinstance(box, list) or len(box) != 5:
                errors.append(box_error)
                continue
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in box):
                errors.append(box_error)
                continue
            cls, x, y, width, height = box
            if cls != 0 or not (0 <= x <= 1 and 0 <= y <= 1 and 0 < width <= 1 and 0 < height <= 1):
                errors.append(box_error)
            # Current export has subpixel boundary offsets up to 0.00005 (~0.2 px).
            # Retain these exact labels, report the offsets, and reject larger errors.
            else:
                excess = max(0, width/2-x, height/2-y, x+width/2-1, y+height/2-1)
                if excess > 1e-4:
                    errors.append(f"{prefix}, box {box_number}: box extends outside image")
                elif excess > 1e-8:
                    rounded_edges += 1
                    max_edge_excess = max(max_edge_excess, excess)
            if tuple(box) in seen_boxes:
                errors.append(f"{prefix}, box {box_number}: duplicate box would be dropped by the trainer")
            seen_boxes.add(tuple(box))
    if dataset is None or not records:
        errors.append("Dataset metadata and at least one image record are required")
    report = {
        "source": path.name, "source_sha256": sha256(path),
        "images": len(records), "boxes": boxes_total,
        "class_names": (dataset or {}).get("class_names"),
        "original_splits": dict(Counter(str(r.get("split")) for r in records)),
        "reported_image_bytes": (dataset or {}).get("bytes"),
        "errors": errors, "warnings": warnings,
        "subpixel_boundary_boxes_preserved": rounded_edges,
        "max_normalized_boundary_offset": max_edge_excess,
        "annotation_policy": "No annotation removed, clipped, remapped or rewritten in the source export",
    }
    if output:
        save_json(Path(output) / "annotation_audit.json", report)
    return AnnotationAudit(path, dataset or {}, records, report)


def capture_group(record):
    explicit = record.get("metadata") or {}
    for key in ("capture_session", "session_id", "video_id"):
        if isinstance(explicit, dict) and explicit.get(key):
            return f"{key}:{explicit[key]}"
    match = re.search(r"WIN_(\d{8})_\d{2}_\d{2}_\d{2}", record["file"])
    if match:
        return "capture_date:" + match.group(1)
    # Conservative fallback: related/augmented filename variants stay together.
    return "source:" + re.sub(r"(?:[._]rf[._][0-9a-f]+|_aug\d*)$", "", Path(record["file"]).stem)


def apply_exclusions(audit, manifest_path):
    """Apply explicit, source-bound exclusions without editing the source export."""
    audit.require_valid()
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source_sha256") != audit.report["source_sha256"]:
        raise ValueError("Exclusion manifest belongs to a different annotation export")
    rows = manifest.get("excluded_images")
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get("file"), str) for row in rows):
        raise ValueError("Exclusion manifest requires an excluded_images array of filename records")
    excluded = {row["file"] for row in rows}
    if len(excluded) != len(rows):
        raise ValueError("Exclusion manifest repeats an image filename")
    known = {record["file"] for record in audit.records}
    if excluded - known:
        raise ValueError("Exclusion manifest references images absent from the source export")
    for row in rows:
        if row.get("keep") and (row["keep"] not in known or row["keep"] in excluded):
            raise ValueError("An excluded duplicate must reference a retained representative")
    kept = [record for record in audit.records if record["file"] not in excluded]
    if not kept:
        raise ValueError("Exclusion manifest removes the entire dataset")
    rounded, max_offset = 0, 0.0
    for record in kept:
        for _, x, y, width, height in record["annotations"]["boxes"]:
            excess = max(0, width/2-x, height/2-y, x+width/2-1, y+height/2-1)
            if excess > 1e-8:
                rounded += 1
                max_offset = max(max_offset, excess)
    boxes = sum(len(record["annotations"]["boxes"]) for record in kept)
    report = {**audit.report, "original_images": len(audit.records), "original_boxes": audit.report["boxes"],
              "images": len(kept), "boxes": boxes,
              "excluded_images": len(excluded), "excluded_boxes": audit.report["boxes"] - boxes,
              "exclusion_manifest": str(manifest_path), "exclusion_manifest_sha256": sha256(manifest_path),
              "selection_sha256": hashlib.sha256(json.dumps(sorted(record["file"] for record in kept)).encode()).hexdigest(),
              "subpixel_boundary_boxes_preserved": rounded, "max_normalized_boundary_offset": max_offset,
              "annotation_policy": "Explicit user-requested duplicate exclusions; source unchanged; retained labels unchanged"}
    return AnnotationAudit(audit.path, audit.metadata, kept, report)


def load_annotations(path=DEFAULT_NDJSON, output=None, exclusion_manifest=None):
    audit = inspect_annotations(path)
    if exclusion_manifest:
        original_report = audit.report
        audit = apply_exclusions(audit, exclusion_manifest)
        if output:
            save_json(Path(output) / "source_annotation_audit.json", original_report)
    if output:
        save_json(Path(output) / "annotation_audit.json", audit.report)
    return audit


def plan_split(audit, output, seed=42, val_fraction=0.15):
    audit.require_valid()
    if not 0 < val_fraction < 1:
        raise ValueError("val_fraction must be between zero and one")
    groups = defaultdict(list)
    for record in audit.records:
        groups[capture_group(record)].append(record["file"])
    keys = sorted(groups)
    if len(keys) < 2:
        raise ValueError("At least two capture groups are required; supply real session metadata")
    target = len(audit.records) * val_fraction
    # Eight dates in the current export: find the closest whole-date allocation.
    rng = random.Random(seed)
    rng.shuffle(keys)
    if len(keys) <= 18:
        candidates = (c for n in range(1, len(keys)) for c in itertools.combinations(keys, n))
        chosen = min(candidates, key=lambda c: abs(sum(len(groups[k]) for k in c) - target))
    else:
        candidates = []
        for _ in range(256):
            rng.shuffle(keys)
            count, candidate = 0, []
            for key in keys[:-1]:
                if not candidate or abs(count + len(groups[key]) - target) < abs(count - target):
                    candidate.append(key)
                    count += len(groups[key])
            candidates.append(tuple(candidate))
        chosen = min(candidates, key=lambda c: abs(sum(len(groups[k]) for k in c) - target))
    assignments = {r["file"]: ("val" if capture_group(r) in chosen else "train") for r in audit.records}
    report = {
        "source_sha256": audit.report["source_sha256"], "seed": seed,
        "selection_sha256": audit.report.get("selection_sha256"),
        "requested_validation_fraction": val_fraction,
        "counts": dict(Counter(assignments.values())),
        "box_counts": {s: sum(len(r["annotations"]["boxes"]) for r in audit.records if assignments[r["file"]] == s)
                       for s in ("train", "val")},
        "groups": {key: {"images": len(groups[key]), "split": assignments[groups[key][0]]} for key in sorted(groups)},
        "assignments": assignments,
        "existing_dataset": "Older yolo_cleaned has train/val/test; its val was used for v2 selection and is not an unseen test",
        "limitation": LIMITATION,
    }
    path = Path(output) / "split_manifest.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != report:
        raise ValueError("Existing split manifest differs; use a new output directory to preserve reproducibility")
    save_json(path, report)
    return report


def local_index(roots):
    index = defaultdict(list)
    for root in dict.fromkeys(Path(r).resolve() for r in roots):
        if not root.is_dir():
            raise FileNotFoundError(f"Required local image directory: {root}")
        for path in root.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
                index[path.name.casefold()].append(path)
    return index


def check_availability(audit, output, local_roots=(), check_urls=False, workers=12):
    """Check every reference; HEAD probes do not download a multi-GB dataset."""
    audit.require_valid()
    index = local_index(local_roots)

    def check(record):
        name = record["file"]
        matches = index.get(name.casefold(), [])
        if matches:
            return {"file": name, "status": "local", "matches": len(matches)}
        if not check_urls:
            return {"file": name, "status": "not_checked" if record.get("url") else "missing"}
        if not record.get("url"):
            return {"file": name, "status": "missing"}
        for attempt in range(2):
            try:
                with urlopen(Request(record["url"], method="HEAD"), timeout=12) as response:
                    return {"file": name, "status": "remote_available", "http": response.status,
                            "bytes": int(response.headers.get("Content-Length") or 0)}
            except HTTPError as exc:
                if exc.code < 500 and exc.code != 429:
                    return {"file": name, "status": "remote_error", "http": exc.code}
            except Exception:
                pass  # URLs and exception strings may contain credentials; never log them.
        return {"file": name, "status": "remote_error", "http": None}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(check, audit.records))
    report = {"counts": dict(Counter(r["status"] for r in rows)), "images": rows,
              "note": "HTTP availability is not pixel integrity; every image must decode before training"}
    save_json(Path(output) / "image_availability.json", report)
    return report


def inspect_checkpoint(weights=DEFAULT_WEIGHTS, output=None):
    """Strict runtime inspection, including inference; never substitute base weights."""
    weights = Path(weights).resolve()
    report = {"weights": str(weights), "ready": False, "sha256": None, "errors": [],
              "python": sys.version, "executable": sys.executable}
    for package in ("torch", "torchvision", "ultralytics", "numpy"):
        try:
            report[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            report[package] = None
    try:
        if not weights.is_file():
            raise FileNotFoundError(f"Required trained checkpoint: {weights}")
        report["sha256"] = sha256(weights)
        import torch
        import psutil
        import numpy as np
        from ultralytics import YOLO
        report.update(cpu_count=os.cpu_count(), ram_gb=round(psutil.virtual_memory().total / 2**30, 2),
                      cuda=torch.cuda.is_available())
        if report["cuda"]:
            gpu = torch.cuda.get_device_properties(0)
            report.update(gpu=gpu.name, vram_gb=round(gpu.total_memory / 2**30, 2))
        model = YOLO(str(weights))
        config = model.model.yaml
        args = model.ckpt.get("train_args", {})
        architecture = str(config.get("yaml_file", args.get("model", "")))
        report.update(task=model.task, names=model.names, architecture=architecture,
                      scale=config.get("scale"), original_imgsz=args.get("imgsz"),
                      original_lr=args.get("lr0"), original_optimizer=args.get("optimizer"),
                      checkpoint_version=model.ckpt.get("version"), epoch=model.ckpt.get("epoch"),
                      optimizer_saved=model.ckpt.get("optimizer") is not None)
        if model.task != "detect" or model.names != {0: "Fish"}:
            raise ValueError("Checkpoint task/classes differ from detect / {0: Fish}")
        if "yolo26" not in architecture.lower() or config.get("scale") != "s":
            raise ValueError("Checkpoint must identify YOLO26s architecture and scale=s")
        result = model.predict(np.zeros((96, 96, 3), dtype=np.uint8), imgsz=96, device="cpu", verbose=False)
        report["inference_smoke_passed"] = len(result) == 1
        if not report["inference_smoke_passed"]:
            raise ValueError("Checkpoint inference smoke test failed")
        deployment_metadata = weights.parent / "model1_deployment_metadata.json"
        if deployment_metadata.is_file():
            deployment = json.loads(deployment_metadata.read_text(encoding="utf-8-sig"))
            previous_last = Path(deployment.get("v2_source_path", "")).with_name("last.pt")
            if deployment.get("v2_sha256") == report["sha256"] and previous_last.is_file():
                previous = YOLO(str(previous_last))
                report["historical_last"] = {
                    "path": str(previous_last), "epoch": previous.ckpt.get("epoch"),
                    "optimizer_saved": previous.ckpt.get("optimizer") is not None,
                    "note": "Historical run uses the old dataset; v3 intentionally starts a new fine-tune from v2 best.pt",
                }
                del previous
        if not report["cuda"]:
            raise RuntimeError("CUDA GPU required for full fine-tuning; CPU training is disabled")
        # Check the actual CUDA runtime, not merely a reported device name.
        tensor = torch.ones(4, device="cuda")
        report["cuda_smoke_sum"] = float(tensor.sum().item())
        report["ready"] = True
    except Exception as exc:
        report["errors"].append(f"{type(exc).__name__}: {exc}")
    if output:
        save_json(Path(output) / "checkpoint_inspection.json", report)
    return report


def label_rows(record):
    return "".join(" ".join(str(v) for v in box) + "\n" for box in record["annotations"]["boxes"])


def validate_prepared(audit, split, data_yaml, output):
    """Decode all pixels and verify every exported coordinate before training."""
    import yaml
    from PIL import Image
    config = yaml.safe_load(Path(data_yaml).read_text(encoding="utf-8"))
    if config.get("names") != {0: "Fish"}:
        raise ValueError("Prepared dataset mapping changed")
    root = Path(config["path"])
    hashes, failures, manifest = {}, [], []
    for subset in ("train", "val"):
        expected_images = {r["file"] for r in audit.records if split["assignments"][r["file"]] == subset}
        image_directory = root / "images" / subset
        actual_images = {p.name for p in image_directory.rglob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}}
        actual_labels = {p.name for p in (root / "labels" / subset).rglob("*.txt")}
        expected_labels = {Path(name).stem + ".txt" for name in expected_images}
        for name in sorted(actual_images - expected_images):
            failures.append({"file": name, "error": f"Unexpected {subset} image outside the locked manifest"})
        for name in sorted(actual_labels - expected_labels):
            failures.append({"file": name, "error": f"Unexpected {subset} label outside the locked manifest"})
    for record in audit.records:
        name, subset = record["file"], split["assignments"][record["file"]]
        image = root / "images" / subset / name
        label = root / "labels" / subset / (Path(name).stem + ".txt")
        try:
            with Image.open(image) as decoded:
                if decoded.size != (record["width"], record["height"]):
                    raise ValueError("image dimensions differ from annotation record")
                decoded.load()
            actual = [[float(v) for v in line.split()] for line in label.read_text().splitlines() if line.strip()]
            if actual != record["annotations"]["boxes"]:
                raise ValueError("annotation values or count changed")
            digest = sha256(image)
            if digest in hashes and hashes[digest][0] != subset:
                raise ValueError("exact image duplicate crosses train/validation groups")
            hashes[digest] = (subset, name)
            manifest.append({"file": name, "split": subset, "sha256": digest})
        except Exception as exc:
            failures.append({"file": name, "error": f"{type(exc).__name__}: {exc}"})
    report = {"images": len(manifest), "boxes": audit.report["boxes"], "failures": failures,
              "source_sha256": audit.report["source_sha256"],
              "pixel_manifest": manifest, "limitation": LIMITATION}
    save_json(Path(output) / "prepared_validation.json", report)
    if failures:
        raise ValueError("Prepared dataset failed validation; see prepared_validation.json. Nothing was skipped.")
    return report


def _reuse_official_cache(audit, split, output, root):
    """Recover successful indexed assets from an interrupted official conversion."""
    from PIL import Image
    private = output / ".private"
    staging = private / "split.ndjson"
    if not staging.is_file():
        return
    records = [json.loads(line) for line in staging.read_text(encoding="utf-8").splitlines() if line.strip()][1:]
    expected = {r["file"]: r for r in audit.records}
    for i, record in enumerate(records, 1):
        if record["file"] not in expected or record["annotations"] != expected[record["file"]]["annotations"]:
            continue
        destination = root / "images" / split["assignments"][record["file"]] / record["file"]
        if destination.is_file():
            continue
        url_stem = Path(urlsplit(record.get("url", "")).path).stem
        if not re.fullmatch("[0-9a-fA-F]{32}", url_stem):
            continue  # Ambiguous indexed names are never guessed.
        for directory in (private / "official_cache").glob("split-*"):
            cached = directory / "images" / record["split"] / f"{url_stem.lower()}_{i}{Path(record['file']).suffix}"
            if not cached.is_file():
                continue
            try:
                with Image.open(cached) as image:
                    if image.size != (record["width"], record["height"]):
                        continue
                    image.load()
                _link_or_copy(cached, destination)
                break
            except OSError:
                continue


def _download_with_urllib(records, split, root, output):
    """Bounded fallback for networks that time out with the converter's 128 requests."""
    def fetch(record):
        destination = root / "images" / split["assignments"][record["file"]] / record["file"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".part")
        for _ in range(3):
            try:
                with urlopen(record["url"], timeout=90) as response, temporary.open("wb") as stream:
                    shutil.copyfileobj(response, stream)
                from PIL import Image
                with Image.open(temporary) as image:
                    if image.size != (record["width"], record["height"]):
                        raise ValueError("original image dimensions differ")
                    image.load()
                temporary.replace(destination)
                return {"file": record["file"], "ok": True}
            except Exception:
                temporary.unlink(missing_ok=True)
        return {"file": record["file"], "ok": False}

    from concurrent.futures import as_completed
    failures, completed = [], 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, record) for record in records]
        for future in as_completed(futures):
            result = future.result()
            completed += 1
            if not result["ok"]:
                failures.append(result["file"])
            if completed % 50 == 0 or completed == len(records):
                progress = {"completed_requests": completed, "requested": len(records), "failed_files": failures,
                            "backend": "urllib, 8 workers; official 128-request conversion timed out"}
                save_json(output / "download_progress.json", progress)
                print(f"Image recovery: {completed}/{len(records)} requests; {len(failures)} failures", flush=True)
    if failures:
        raise RuntimeError(f"{len(failures)} source images unavailable; see download_progress.json. Training prohibited.")


def prepare_dataset(audit, split, output, local_roots=(), allow_download=False, download_backend="official"):
    """Use official NDJSON conversion for remote assets, preserving source filenames.

    Installed Ultralytics renames exported assets to indexed filenames. A checked
    mapping restores the original filenames via hard links, and original NDJSON
    values are used verbatim for labels. Incomplete downloads cannot train.
    """
    audit.require_valid()
    if split["source_sha256"] != sha256(audit.path):
        raise ValueError("NDJSON changed after split creation")
    import yaml
    output = Path(output).resolve()
    index = local_index(local_roots)
    root = output / "dataset"
    _reuse_official_cache(audit, split, output, root)
    missing = []
    for record in audit.records:
        subset, name = split["assignments"][record["file"]], record["file"]
        destination = root / "images" / subset / name
        if destination.is_file():
            continue
        candidates = index.get(name.casefold(), [])
        if candidates:
            if len(candidates) > 1 and len({sha256(p) for p in candidates}) > 1:
                raise ValueError(f"Ambiguous local originals: {name}")
            _link_or_copy(candidates[0], destination)
        else:
            missing.append(record)
    if missing and not allow_download:
        raise FileNotFoundError(f"{len(missing)} original images missing. Supply local_roots or explicitly allow downloads (export ~2.7 GB).")
    if missing and download_backend == "urllib":
        print("Using bounded fallback recovery after official converter timeouts; original URLs and pixels are unchanged.", flush=True)
        _download_with_urllib(missing, split, root, output)
    elif len(missing) == 1:
        # The official converter requires two images for train/val. Recover the
        # single outstanding asset without re-downloading already cached images.
        record = missing[0]
        destination = root / "images" / split["assignments"][record["file"]] / record["file"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            with urlopen(record["url"], timeout=45) as response, temporary.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            temporary.replace(destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(f"Cannot recover {record['file']}; refresh export or provide original") from None
    elif missing:
        from ultralytics.data.converter import convert_ndjson_to_yolo
        from ultralytics.utils import LOGGER
        private = output / ".private"
        private.mkdir(parents=True, exist_ok=True)
        prepared = private / "split.ndjson"
        # Native source records remain unchanged. Only the private derivative changes splits.
        derivative = [{**r, "split": split["assignments"][r["file"]]} for r in missing]
        # These staging splits only download assets; the manifest controls training.
        if not any(r["split"] == "train" for r in derivative):
            derivative[0]["split"] = "train"
        if not any(r["split"] == "val" for r in derivative):
            derivative[-1]["split"] = "val"
        prepared.write_text("\n".join(json.dumps(r) for r in [audit.metadata, *derivative]) + "\n", encoding="utf-8")
        previous_disabled = LOGGER.disabled
        LOGGER.disabled = True  # Signed URLs must never appear in converter error logs.
        try:
            converted = Path(asyncio.run(convert_ndjson_to_yolo(prepared, output_path=private / "official_cache")))
        except Exception as exc:
            detail = re.sub(r"https?://[^\s'\"<>]+", "[redacted-url]", str(exc))
            raise RuntimeError(f"Official image recovery failed ({type(exc).__name__}): {detail}") from None
        finally:
            LOGGER.disabled = previous_disabled
        converted_cfg = yaml.safe_load(converted.read_text(encoding="utf-8"))
        converted_root = Path(converted_cfg.get("path") or converted.parent)
        for i, record in enumerate(derivative, 1):
            name, staging_subset = record["file"], record["split"]
            subset = split["assignments"][name]
            destination = root / "images" / subset / name
            if destination.is_file():
                continue
            # Version 8.4.197 uses optional 32-character content hash plus record index.
            candidates = [p for p in (converted_root / "images" / staging_subset).glob("*")
                          if re.fullmatch(rf"(?:[0-9a-f]{{32}}_)?{i}", p.stem)]
            if len(candidates) != 1:
                raise FileNotFoundError(f"Official converter did not recover {name}; refresh export or provide local originals")
            _link_or_copy(candidates[0], destination)
    for record in audit.records:
        subset = split["assignments"][record["file"]]
        label = root / "labels" / subset / (Path(record["file"]).stem + ".txt")
        label.parent.mkdir(parents=True, exist_ok=True)
        label.write_text(label_rows(record), encoding="utf-8")
    yaml_path = root / "data.yaml"
    yaml_path.parent.mkdir(parents=True, exist_ok=True)
    yaml_path.write_text(yaml.safe_dump({"path": str(root), "train": "images/train", "val": "images/val",
                                          "nc": 1, "names": {0: "Fish"}}, sort_keys=False), encoding="utf-8")
    validate_prepared(audit, split, yaml_path, output)
    return yaml_path


def _link_or_copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def train_model(audit, split, output, data_yaml, weights=DEFAULT_WEIGHTS, epochs=30, batch=1, resume=None, run_name=None, amp=True):
    """New run from trained v2 weights, or explicit optimizer resume from v3 last.pt."""
    inspection = inspect_checkpoint(weights, output)
    if not inspection["ready"]:
        raise RuntimeError("Fine-tuning blocked: " + "; ".join(inspection["errors"]))
    validate_prepared(audit, split, data_yaml, output)
    import torch
    from ultralytics import YOLO
    original_digest = sha256(weights)
    run_name = run_name or ("model1_v3_finetuned_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    if epochs < 1 or batch < 1:
        raise ValueError("epochs and batch must be positive")
    options = dict(data=str(Path(data_yaml).resolve()), epochs=epochs, imgsz=768, batch=batch,
                   device=0, workers=0, cache=False, optimizer="AdamW", lr0=0.0001, lrf=0.1,
                   cos_lr=True, warmup_epochs=2, warmup_bias_lr=0.0, weight_decay=0.0005,
                   patience=10, seed=42, deterministic=True, pretrained=True,
                   amp=amp, degrees=10, translate=0.06, scale=0.25, fliplr=0.5, flipud=0.0,
                   hsv_h=0.01, hsv_s=0.25, hsv_v=0.25, mosaic=0.15, mixup=0.0,
                   close_mosaic=min(5, epochs), max_det=132, save=True, save_period=5, plots=True,
                   val=True, project=str(Path(output).resolve() / "runs"), name=run_name,
                   exist_ok=False, resume=False)
    if resume:
        resume = Path(resume).resolve()
        if not resume.is_relative_to(Path(output).resolve() / "runs") or resume.name != "last.pt":
            raise ValueError("Resume requires this v3 workflow's runs/.../weights/last.pt")
        model = YOLO(str(resume))
        if model.ckpt.get("optimizer") is None or model.ckpt.get("epoch", -1) < 0:
            raise ValueError("last.pt has no resumable optimizer/epoch; start a new fine-tune from best.pt")
        if Path(model.ckpt["train_args"]["data"]).resolve() != Path(data_yaml).resolve():
            raise ValueError("Resume dataset differs from this v3 dataset")
    else:
        model = YOLO(str(Path(weights).resolve()))
        expected = {key: tensor.detach().cpu().clone() for key, tensor in model.model.state_dict().items()}

        def verify_loaded(trainer):
            actual = trainer.model.state_dict()
            differences = [key for key, value in expected.items()
                           if key not in actual or not torch.equal(value, actual[key].detach().cpu().to(value.dtype))]
            save_json(Path(trainer.save_dir) / "initial_weight_verification.json",
                      {"source_sha256": original_digest, "tensors": len(expected), "different_tensors": differences})
            if differences:
                raise RuntimeError("Checkpoint parameters were not loaded intact; refusing to train")
            expected.clear()

        model.add_callback("on_pretrain_routine_end", verify_loaded)

    def record_progress(trainer):
        save_json(Path(output) / "training_progress.json",
                  {"run": str(trainer.save_dir), "epoch_completed": trainer.epoch + 1,
                   "planned_epochs": trainer.epochs, "last_checkpoint": str(trainer.last),
                   "updated_utc": datetime.now(timezone.utc).isoformat()})

    model.add_callback("on_fit_epoch_end", record_progress)
    if resume:
        model.train(resume=True, device=0, workers=0)
    else:
        model.train(**options)
    run = Path(model.trainer.save_dir)
    if sha256(weights) != original_digest:
        raise RuntimeError("Original checkpoint integrity check failed")
    best = run / "weights/best.pt"
    if not best.is_file():
        raise FileNotFoundError(f"Training incomplete: {best}")
    destination = run / "model1_v3_finetuned_best.pt"
    shutil.copy2(best, destination)
    save_json(run / "finetuning_summary.json", {"original_weights": str(weights), "original_sha256": original_digest,
              "new_weights": str(destination), "new_sha256": sha256(destination), "data": str(data_yaml),
              "effective_args": vars(model.trainer.args), "limitation": LIMITATION, "production_promoted": False})
    save_json(Path(output) / "latest_candidate.json", {"weights": str(destination), "run": str(run), "production_promoted": False})
    return destination


def compare_models(audit, split, output, data_yaml, candidate, weights=DEFAULT_WEIGHTS, confidence=0.7):
    """Same validation data/settings; FP/FN at fixed conf, AP across confidences."""
    import cv2
    import numpy as np
    import yaml
    from ultralytics import YOLO
    from src.inference.yolo_fish_detector import YoloFishDetector
    validate_prepared(audit, split, data_yaml, output)
    report_root = Path(output) / "comparisons" / (Path(candidate).parent.parent.name)
    root = Path(yaml.safe_load(Path(data_yaml).read_text())["path"])
    report_root.mkdir(parents=True, exist_ok=True)
    records = [r for r in audit.records if split["assignments"][r["file"]] == "val"]
    results, examples = {}, defaultdict(list)
    for tag, checkpoint in (("v2", weights), ("v3", candidate)):
        model = YOLO(str(checkpoint))
        if model.task != "detect" or model.names != {0: "Fish"}:
            raise ValueError(f"{tag} checkpoint is incompatible with whole-fish detection")
        metrics = model.val(data=str(data_yaml), split="val", imgsz=768, batch=1, device=0,
                            workers=0, plots=True, max_det=132, iou=0.7, conf=0.001,
                            project=str(report_root), name=tag, exist_ok=False, verbose=False)
        tp = fp = fn = 0
        confidences, milliseconds, rows = [], [], []
        for number, record in enumerate(records):
            image_path = root / "images/val" / record["file"]
            # Warm up both models identically before timing. Ultralytics speed covers inference only.
            if number == 0:
                model.predict(str(image_path), imgsz=768, device=0, conf=confidence, iou=0.7, max_det=132, verbose=False)
            pred = model.predict(str(image_path), imgsz=768, device=0, conf=confidence, iou=0.7, max_det=132, verbose=False)[0]
            boxes = pred.boxes.xyxy.cpu().numpy()
            confidences.extend(pred.boxes.conf.cpu().tolist())
            milliseconds.append(float(pred.speed["inference"]))
            ground_truth = []
            for _, x, y, w, h in record["annotations"]["boxes"]:
                ground_truth.append([(x-w/2)*record["width"], (y-h/2)*record["height"],
                                     (x+w/2)*record["width"], (y+h/2)*record["height"]])
            local_tp, local_fp, local_fn = match_counts(boxes.tolist(), ground_truth)
            tp, fp, fn = tp + local_tp, fp + local_fp, fn + local_fn
            rows.append({"file": record["file"], "tp": local_tp, "fp": local_fp, "fn": local_fn})
            if number < 12:
                examples[record["file"]].append(pred.plot())
        # Exercise the application's existing adapter against each checkpoint; no registry update.
        adapter = YoloFishDetector(Path(checkpoint), device="cpu")
        if not adapter.load():
            raise RuntimeError(f"{tag} application adapter failed: {adapter.error}")
        adapter.detect(np.zeros((96, 96, 3), dtype=np.uint8))
        precision, recall = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        results[tag] = {"checkpoint": str(checkpoint), "sha256": sha256(checkpoint),
                        "precision": precision, "recall": recall,
                        "f1": 2*precision*recall/max(precision+recall, 1e-12), "tp": tp, "fp": fp, "missed_fish": fn,
                        "map50": float(metrics.box.map50), "map50_95": float(metrics.box.map),
                        "inference_ms_mean": float(np.mean(milliseconds)),
                        "confidence_histogram": np.histogram(confidences, bins=np.linspace(0, 1, 11))[0].tolist(),
                        "confidence_bin_edges": np.linspace(0, 1, 11).tolist(),
                        "per_image": rows, "application_adapter_passed": True}
    for name, frames in examples.items():
        if len(frames) == 2:
            for tag, frame in zip(("v2", "v3"), frames):
                cv2.putText(frame, tag, (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 4)
            path = report_root / "side_by_side" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(path), np.concatenate(frames, axis=1))
    payload = {"models": results, "confidence": confidence, "matching_iou": 0.5,
               "limitation": LIMITATION, "production_promoted": False,
               "candidate_map50_95_delta": results["v3"]["map50_95"] - results["v2"]["map50_95"]}
    save_json(report_root / "comparison.json", payload)
    return payload


def match_counts(predictions, ground_truth, iou_threshold=0.5):
    """Confidence-ordered, one-to-one IoU matching at a fixed operating point."""
    used = set()
    matched = 0
    for box in predictions:
        best, best_iou = None, iou_threshold
        for i, target in enumerate(ground_truth):
            if i in used:
                continue
            intersection = max(0, min(box[2], target[2])-max(box[0], target[0])) * max(0, min(box[3], target[3])-max(box[1], target[1]))
            union = (box[2]-box[0])*(box[3]-box[1]) + (target[2]-target[0])*(target[3]-target[1]) - intersection
            overlap = intersection / union if union > 0 else 0
            if overlap >= best_iou:
                best, best_iou = i, overlap
        if best is not None:
            used.add(best)
            matched += 1
    return matched, len(predictions)-matched, len(ground_truth)-matched


def run_workflow(args, audit, split):
    """Persistent recovery -> validation -> native training -> comparison handoff.

    Use a lightweight Python process for transfers and the explicitly selected
    project interpreter for torch. No notebook kernel must stay connected.
    """
    output = args.output.resolve()
    status_path = output / "workflow_status.json"
    def status(phase, **details):
        save_json(status_path, {"phase": phase, "pid": os.getpid(), "updated_utc": datetime.now(timezone.utc).isoformat(),
                                "images": audit.report["images"], "boxes": audit.report["boxes"],
                                "production_promoted": False, **details})
        print("Workflow phase:", phase, flush=True)
    interpreter = Path(args.training_python or sys.executable).resolve()
    if not interpreter.is_file():
        raise FileNotFoundError(f"Native training interpreter required: {interpreter}")
    command = [str(interpreter), "-u", "-m", "src.training.finetune_model1"]
    common = ["--weights", str(args.weights.resolve()), "--ndjson", str(args.ndjson.resolve()), "--output", str(output)]
    if getattr(args, "exclude_manifest", None):
        common += ["--exclude-manifest", str(args.exclude_manifest.resolve())]
    try:
        status("checkpoint_preflight")
        result = subprocess.run(command + ["preflight", *common, "--dry-run"], cwd=PROJECT)
        if result.returncode:
            raise RuntimeError(f"Native checkpoint preflight failed (exit {result.returncode})")
        status("recovering_original_images", download_backend=args.download_backend)
        data = prepare_dataset(audit, split, output, args.local_images, args.allow_download, args.download_backend)
        status("training", data=str(data), epochs=args.epochs, batch=args.batch)
        training = command + ["train", *common, "--epochs", str(args.epochs), "--batch", str(args.batch)]
        if args.run_name:
            training += ["--run-name", args.run_name]
        if args.resume:
            training += ["--resume", str(args.resume.resolve())]
        if args.no_amp:
            training += ["--no-amp"]
        # Keep comparison in the orchestrator so its phase is recorded explicitly.
        result = subprocess.run(training, cwd=PROJECT)
        if result.returncode:
            raise RuntimeError(f"Fine-tuning failed (exit {result.returncode}); original checkpoint retained")
        candidate = json.loads((output / "latest_candidate.json").read_text(encoding="utf-8"))["weights"]
        if args.compare_after:
            status("comparing_v2_v3", candidate=candidate)
            result = subprocess.run(command + ["compare", *common, "--candidate", candidate], cwd=PROJECT)
            if result.returncode:
                raise RuntimeError(f"Candidate saved but comparison failed (exit {result.returncode}); no promotion")
        status("completed", candidate=candidate, compared=args.compare_after)
    except Exception as exc:
        # Full signed source URLs are never written to lifecycle reports.
        detail = re.sub(r"https?://[^\s'\"<>]+", "[redacted-url]", str(exc))
        status("failed", error=f"{type(exc).__name__}: {detail}")
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "preflight", "prepare", "train", "compare", "workflow"))
    parser.add_argument("--ndjson", type=Path, default=DEFAULT_NDJSON)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--exclude-manifest", type=Path, help="Explicit source-bound duplicate exclusion manifest")
    parser.add_argument("--local-images", type=Path, action="append", default=[])
    parser.add_argument("--check-urls", action="store_true")
    parser.add_argument("--allow-download", action="store_true")
    parser.add_argument("--download-backend", choices=("official", "urllib"), default="official")
    parser.add_argument("--dry-run", action="store_true", help="Audit/readiness only; never download or train")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--no-amp", action="store_true", help="Use FP32; avoids Ultralytics' auxiliary model download for its AMP test")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--run-name")
    parser.add_argument("--compare-after", action="store_true", help="Compare both models after successful full training")
    parser.add_argument("--training-python", type=Path, help="Native ML interpreter for the persistent workflow")
    args = parser.parse_args(argv)
    active = json.loads(ACTIVE_DATASET.read_text(encoding="utf-8")) if ACTIVE_DATASET.is_file() else {}
    if active and Path(active["ndjson"]).resolve() == args.ndjson.resolve():
        args.output = args.output or Path(active["output"])
        args.exclude_manifest = args.exclude_manifest or Path(active["exclusion_manifest"])
        if not args.local_images and active.get("local_images") and Path(active["local_images"]).is_dir():
            args.local_images = [Path(active["local_images"])]
    elif args.ndjson.resolve() == DEFAULT_NDJSON.resolve() and DEFAULT_EXCLUSIONS.is_file():
        args.output = args.output or (DEFAULT_OUTPUT / "deduplicated")
        args.exclude_manifest = args.exclude_manifest or DEFAULT_EXCLUSIONS
    args.output = args.output or DEFAULT_OUTPUT
    audit = load_annotations(args.ndjson, args.output, args.exclude_manifest)
    print(f"Annotations: {audit.report['images']} images / {audit.report['boxes']} boxes / {len(audit.report['errors'])} errors")
    if audit.report.get("excluded_images"):
        print(f"Explicit duplicate exclusions: {audit.report['excluded_images']} images / {audit.report['excluded_boxes']} boxes; originals preserved")
    audit.require_valid()
    split = plan_split(audit, args.output)
    print("Capture-group split:", split["counts"])
    print(LIMITATION)
    availability_path = args.output / "image_availability.json"
    if not args.check_urls and not args.local_images and availability_path.is_file():
        availability = json.loads(availability_path.read_text(encoding="utf-8"))
    else:
        availability = check_availability(audit, args.output, args.local_images, args.check_urls)
    print("Image availability:", availability["counts"])
    if args.action == "audit":
        return 0
    if args.action == "workflow" and not args.dry_run:
        run_workflow(args, audit, split)
        return 0
    if args.action == "prepare" and not args.dry_run:
        # Pixel recovery itself does not need torch/CUDA. The notebook separately
        # checks the trained checkpoint before explicitly allowing this download.
        print("Prepared dataset:", prepare_dataset(audit, split, args.output, args.local_images, args.allow_download, args.download_backend))
        return 0
    inspection = inspect_checkpoint(args.weights, args.output)
    print("Checkpoint/CUDA ready:", inspection["ready"])
    for error in inspection["errors"]:
        print(error)
    if not inspection["ready"]:
        return 2
    if args.action == "preflight" or args.dry_run:
        return 0
    data = args.output / "dataset/data.yaml"
    if args.action == "train":
        candidate = train_model(audit, split, args.output, data, args.weights, args.epochs, args.batch, args.resume, args.run_name, amp=not args.no_amp)
        print("Candidate:", candidate)
        if args.compare_after:
            compare_models(audit, split, args.output, data, candidate, args.weights)
            print("Original and candidate comparison completed; production model unchanged.")
    elif args.action == "compare":
        if args.candidate is None:
            parser.error("compare requires --candidate PATH_TO_V3_BEST_PT")
        result = compare_models(audit, split, args.output, data, args.candidate, args.weights)
        print("Comparison:", {key: {k: v for k, v in value.items() if k != "per_image"} for key, value in result["models"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
