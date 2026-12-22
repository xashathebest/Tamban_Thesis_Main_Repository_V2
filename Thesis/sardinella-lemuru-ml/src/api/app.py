"""FastAPI application for the local inspection dashboard."""

from __future__ import annotations

import os
import sqlite3
import asyncio
import json
import hashlib
import logging
import math
import tempfile
import uuid
from collections import deque
from copy import deepcopy
from pathlib import Path
import subprocess
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime
from time import monotonic, perf_counter, sleep
from threading import Event, RLock, Thread

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from src.api.research_jobs import ResearchExportJobs

from src.api.camera import CameraInspectionService
from src.api.live_audit import LiveAudit, WriteReceipts, compact_status, live_record
from src.inference import batch_options
from starlette.concurrency import run_in_threadpool
from src.api import lan_security, operator_camera, operator_api
from src.api.camera_controls import CAMERA_PROPERTIES, CameraControlError
from src.api.database import InspectionDatabase, InspectionSessionContext, grading_config_hash
from src.api.inspection_time import DEFAULT_TIMEZONE, local_time, operator_zone
from src.api.saved_analytics import final_grade as original_grade
from src.api.event_persistence import OrderedPersistenceDispatcher
from src.api.image_analysis import ALLOWED_VIDEO_SUFFIXES, ImageUploadError, PartPreviewImageAnalyzer, RESULTS_SCHEMA_VERSION, StillImageAnalyzer, VideoUploadAnalyzer, VideoUploadError, complete_inspection_payload, decode_uploaded_image
from src.api.segmentation_preview import PreviewSnapshotCache, PreviewSnapshotError, generate_mask_preview
from src.inference.body_width import BodyWidthConfig
from src.inference.experimental_segmentation import inspection_segmentation_backend
from src.inference.inspection_results import normalize_inspection_results
from src.api.domain import QUALITY_COUNTER_NAMES, InspectionState, TrackingConfig
from src.api.export import DEFAULT_EXPORT_FIELDS, EXPORT_FIELDS, make_csv, make_xlsx, make_surface_csv
from src.features.coverage import feature_counters, update_feature_counters
from src.api.expert_library import router as expert_library_router
from src.api.annotation_library import router as annotation_library_router
from src.api.annotation_workspace import router as annotation_workspace_router, set_automation as set_annotation_automation
from src.api.annotation_automation import generate_annotations
from src.api.annotation_review import (
    router as annotation_review_router, annotation_quality_model, apply_learning_context,
    start_learning_maintenance, stop_learning_maintenance,
)
from src.annotation.store import get_annotation_store
from src.api.runtime import (
    PART_PREVIEW_MODE,
    resolve_part_weights_path,
    resolve_quality_inference_mode,
    resolve_runtime_mode,
)
from src.inference.yolo_fish_detector import YoloFishDetector, resolve_yolo_fish_detector_model_path
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.yolo_quality_model import YoloQualityModel, resolve_yolo_quality_model_path
from src.inference.model_registry import ModelEntry, ModelRegistryError, get_model_registry
from src.inference.structural_evidence import StructuralEvidence, summarize_structural_evidence, requires_human_review
from src.inference.part_model import YoloPartModel
from src.inference.compute import resolve_compute
from src.preprocessing.dataset_utils import load_yaml_file, project_root


REPO_ROOT = project_root()
FRONTEND_DIR = REPO_ROOT / "frontend"
LOGGER = logging.getLogger(__name__)


def _optional_positive_float_setting(name: str) -> float | None:
    """Read an optional operator-supplied timing limit without inventing one."""

    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number of seconds when set.") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number of seconds when set.")
    return value


def _positive_int_setting(name: str, default: int) -> int:
    """Read one bounded-queue capacity without accepting an unsafe zero value."""

    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer when set.") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer when set.")
    return value
# Serialize inspection start with changes to the shared model or grading policy.
_model_change_lock = RLock()
PART_CONFIG = load_yaml_file(REPO_ROOT / "configs" / "yolov8.yaml")
# Prefer the first CUDA device for live inference. ``resolve_compute`` keeps
# startup reliable by falling back to CPU when CUDA is not available.
FISH_DETECTOR_DEVICE = os.getenv("FISH_DETECTOR_DEVICE", "cuda:0")
def _workspace_override(value):
    """Reject a stale sibling checkout, while allowing independent external storage."""
    if value:
        target = Path(value).expanduser().resolve()
        for parent in target.parents:
            if (parent.name.casefold() in {"tamban_thesis_main_repository", "tamban_thesis_main_repository_v2"}
                    and not REPO_ROOT.is_relative_to(parent)):
                raise ValueError(f"Refusing cross-repository configuration: {target}. Check FISH_* path settings.")
    return value


_DETECTOR_PATH_OVERRIDE = _workspace_override(os.getenv("FISH_DETECTOR_MODEL_PATH"))
_QUALITY_PATH_OVERRIDE = _workspace_override(os.getenv("FISH_QUALITY_MODEL_PATH", os.getenv("FISH_SEGMENTER_MODEL_PATH")))
_model_registry = get_model_registry()


def _initial_detector_path() -> Path | None:
    if not _DETECTOR_PATH_OVERRIDE:
        for model_id in dict.fromkeys((_model_registry.get_persisted_model1_id(), _model_registry.get_default_model1_id())):
            try:
                return _model_registry.resolve_checkpoint_path(model_id)
            except (OSError, ModelRegistryError) as exc:
                LOGGER.warning("Cannot load configured detector %s: %s", model_id, exc)
                continue
    return resolve_yolo_fish_detector_model_path(REPO_ROOT, _DETECTOR_PATH_OVERRIDE)


FISH_DETECTOR_PATH = _initial_detector_path()
# Runtime input size is a registry choice and may differ from the training size.
_active_model1_entry = _model_registry.find_model_by_checkpoint_path(FISH_DETECTOR_PATH, role="model1_fish_detector")
_default_detector_confidence = _active_model1_entry.default_conf if _active_model1_entry is not None else None
FISH_DETECTION_CONFIDENCE = float(os.getenv(
    "FISH_DETECTION_CONFIDENCE", str(_default_detector_confidence if _default_detector_confidence is not None else 0.50),
))
_default_detector_image_size = _active_model1_entry.input_size if _active_model1_entry is not None else 640
FISH_DETECTOR_IMAGE_SIZE = int(os.getenv("FISH_DETECTOR_IMAGE_SIZE", str(_default_detector_image_size)))
FISH_DETECTOR_IOU = float(os.getenv("FISH_DETECTOR_IOU", "0.70"))
FISH_DETECTOR_MAX_DETECTIONS = int(os.getenv("FISH_DETECTOR_MAX_DETECTIONS", "132"))
FISH_COUNTING_CONFIDENCE = float(os.getenv("FISH_COUNTING_CONFIDENCE", "0.70"))
FISH_QUALITY_CONFIDENCE = float(os.getenv("FISH_QUALITY_CONFIDENCE", os.getenv("FISH_SEGMENTATION_CONFIDENCE", "0.25")))
FISH_QUALITY_DEVICE = os.getenv("FISH_QUALITY_DEVICE", os.getenv("FISH_SEGMENTER_DEVICE", FISH_DETECTOR_DEVICE))
FISH_QUALITY_PATH = resolve_yolo_quality_model_path(REPO_ROOT, _QUALITY_PATH_OVERRIDE)
_active_model_entry = (
    _model_registry.find_model_by_checkpoint_path(FISH_QUALITY_PATH, role="model2_part_quality")
    or _model_registry.get_model(_model_registry.get_persisted_model2_id())
)
_default_quality_image_size = _active_model_entry.input_size if _active_model_entry is not None else 640
FISH_QUALITY_IMAGE_SIZE = int(os.getenv("FISH_QUALITY_IMAGE_SIZE", str(_default_quality_image_size)))
FISH_QUALITY_INTERVAL = int(os.getenv("FISH_QUALITY_INTERVAL", os.getenv("FISH_SEGMENTATION_INTERVAL", "3")))
FISH_QUALITY_ROI_PADDING = int(os.getenv("FISH_QUALITY_ROI_PADDING", os.getenv("FISH_SEGMENTATION_ROI_PADDING", "0")))
_REQUESTED_FISH_QUALITY_INFERENCE_MODE = os.getenv("FISH_QUALITY_INFERENCE_MODE", "full_frame").strip().lower()
FISH_UPLOAD_MAX_BYTES = int(os.getenv("FISH_UPLOAD_MAX_BYTES", str(10 * 1024 * 1024)))
FISH_VIDEO_MAX_BYTES = int(os.getenv("FISH_VIDEO_MAX_BYTES", str(100 * 1024 * 1024)))
FISH_UPLOAD_MAX_DIMENSION = int(os.getenv("FISH_UPLOAD_MAX_DIMENSION", "4096"))
FISH_UPLOAD_MAX_PIXELS = int(os.getenv("FISH_UPLOAD_MAX_PIXELS", str(16 * 1024 * 1024)))
PART_CONFIDENCE = float(os.getenv("LEMURU_PART_CONFIDENCE", os.getenv("LEMURU_CONFIDENCE", "0.25")))
PART_IMAGE_SIZE = int(PART_CONFIG.get("imgsz", 640))
CAMERA_DEFAULT_PATH = REPO_ROOT / "configs" / "active_camera.json"


def _persisted_camera_index() -> int:
    """Read the camera index remembered from the last explicit selection."""

    try:
        data = json.loads(CAMERA_DEFAULT_PATH.read_text(encoding="utf-8"))
        index = data.get("device_index") if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return 0
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        return 0
    return index


def _persist_camera_index(device_index: int) -> None:
    """Atomically remember the selected camera index as the startup default."""

    temporary_path: Path | None = None
    try:
        CAMERA_DEFAULT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CAMERA_DEFAULT_PATH.parent,
                                         prefix=".active_camera_", suffix=".tmp", delete=False) as handle:
            temporary_path = Path(handle.name)
            json.dump({"device_index": device_index}, handle, indent=2)
        os.replace(temporary_path, CAMERA_DEFAULT_PATH)
    except OSError as exc:
        LOGGER.warning("Could not persist camera default index: %s", exc)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


CAMERA_INDEX = int(os.getenv("LEMURU_CAMERA_INDEX", str(_persisted_camera_index())))
RUNTIME_MODE = resolve_runtime_mode(os.getenv("LEMURU_MODE"))
FISH_QUALITY_INFERENCE_MODE = resolve_quality_inference_mode(
    _REQUESTED_FISH_QUALITY_INFERENCE_MODE,
    RUNTIME_MODE,
)
if FISH_QUALITY_INFERENCE_MODE != _REQUESTED_FISH_QUALITY_INFERENCE_MODE:
    LOGGER.warning(
        "FISH_QUALITY_INFERENCE_MODE=%s is unsafe for whole-fish live grading; using full_frame association.",
        _REQUESTED_FISH_QUALITY_INFERENCE_MODE,
    )
PART_WEIGHTS_PATH = resolve_part_weights_path(REPO_ROOT, os.getenv("LEMURU_PART_WEIGHTS"))
UPLOAD_TEST_WEIGHTS_PATH = (REPO_ROOT / "models" / "yolo_parts" / "yolo26n_seg_exp4" / "weights" / "exp-4.pt").resolve()
UPLOAD_TEST_CONFIDENCE = float(os.getenv("LEMURU_UPLOAD_TEST_CONFIDENCE", str(PART_CONFIDENCE)))
TRACKING_CONFIG = TrackingConfig(
    tracker=os.getenv("LEMURU_TRACKER", "bytetrack.yaml"),
    line_orientation=os.getenv("LEMURU_LINE_ORIENTATION", "vertical").lower(),
    line_position=float(os.getenv("LEMURU_LINE_POSITION", "0.65")),
    line_hysteresis=float(os.getenv("LEMURU_LINE_HYSTERESIS", "0.008")),
    conveyor_direction=os.getenv("LEMURU_CONVEYOR_DIRECTION", "left_to_right").lower(),
    track_timeout=float(os.getenv("LEMURU_TRACK_TIMEOUT", "1.5")),
    history_limit=int(os.getenv("LEMURU_HISTORY_LIMIT", "25")),
    counting_confidence_threshold=FISH_COUNTING_CONFIDENCE,
    decision_deadline_seconds=_optional_positive_float_setting("LEMURU_DECISION_DEADLINE_SECONDS"),
)
EVENT_PERSISTENCE_QUEUE_CAPACITY = _positive_int_setting("FISH_EVENT_PERSISTENCE_QUEUE_CAPACITY", 256)
EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS = 3.0

def _make_fish_detector(path: Path | None, entry: ModelEntry | None, confidence: float) -> YoloFishDetector:
    image_size = int(os.getenv("FISH_DETECTOR_IMAGE_SIZE", str(entry.input_size if entry else FISH_DETECTOR_IMAGE_SIZE)))
    return YoloFishDetector(
        path,
        confidence_threshold=confidence,
        iou_threshold=FISH_DETECTOR_IOU,
        max_detections=FISH_DETECTOR_MAX_DETECTIONS,
        device=FISH_DETECTOR_DEVICE,
        image_size=image_size,
        tracker_config=TRACKING_CONFIG.tracker,
        require_bytetrack=os.getenv("FISH_REQUIRE_BYTETRACK", "0").strip().lower() in {"1", "true", "yes", "on"},
        conveyor=TRACKING_CONFIG,
        model_id=entry.id if entry else None,
        expected_sha256=entry.sha256 if entry else None,
        candidate_config=CandidateVerificationConfig(
            minimum_observations=_positive_int_setting("FISH_CONFIRM_MIN_OBSERVATIONS", 3),
            observation_window_seconds=float(os.getenv("FISH_CONFIRM_WINDOW_SECONDS", "2")),
            minimum_duration_seconds=float(os.getenv("FISH_CONFIRM_MIN_SECONDS", "0.08")),
            recovery_seconds=float(os.getenv("FISH_LOST_RECOVERY_SECONDS", str(TRACKING_CONFIG.track_timeout))),
            evidence_frames=_positive_int_setting("FISH_CONFIRM_EVIDENCE_FRAMES", 2),
            part_confidence=float(os.getenv("FISH_CONFIRM_PART_CONFIDENCE", "0.65")),
            roi=tuple(float(value) for value in os.getenv("FISH_INSPECTION_ROI", "0,0,1,1").split(",")),
            reject_confidence=(float(os.getenv("FISH_MODEL1_REJECT_CONFIDENCE", "0.50"))
                               if os.getenv("FISH_MODEL1_DIRECT_REJECTION", "1") == "1" else None),
            reject_observations=_positive_int_setting("FISH_MODEL1_REJECT_OBSERVATIONS", 1),
        ),
    )


state = InspectionState(TRACKING_CONFIG, runtime_mode=RUNTIME_MODE)
quality_model: YoloQualityModel | None = None
if RUNTIME_MODE == PART_PREVIEW_MODE:
    state.confidence_threshold = PART_CONFIDENCE
    model = YoloPartModel(PART_WEIGHTS_PATH, confidence=PART_CONFIDENCE, imgsz=PART_IMAGE_SIZE)
else:
    state.confidence_threshold = FISH_DETECTION_CONFIDENCE
    state.set_quality_confidence_threshold(FISH_QUALITY_CONFIDENCE)
    model = _make_fish_detector(FISH_DETECTOR_PATH, _active_model1_entry, FISH_DETECTION_CONFIDENCE)
    quality_model = YoloQualityModel(
        FISH_QUALITY_PATH,
        confidence_threshold=FISH_QUALITY_CONFIDENCE,
        device=FISH_QUALITY_DEVICE,
        image_size=FISH_QUALITY_IMAGE_SIZE,
        quality_inference_mode=FISH_QUALITY_INFERENCE_MODE,
        roi_padding=FISH_QUALITY_ROI_PADDING,
    )
    if quality_model.load():
        state.set_segmenter("ready", quality_model.name, str(quality_model.weights_path), f"Quality Model ready on {quality_model.device}.")
    else:
        state.set_segmenter("unavailable", None, str(quality_model.weights_path) if quality_model.weights_path else None, quality_model.error or "Quality Model is unavailable.")
service = CameraInspectionService(
    state, model, camera_index=CAMERA_INDEX, runtime_mode=RUNTIME_MODE,
    quality_model=quality_model, quality_interval=FISH_QUALITY_INTERVAL,
    quality_roi_padding=FISH_QUALITY_ROI_PADDING,
    quality_inference_mode=FISH_QUALITY_INFERENCE_MODE,
    camera_profile_path=REPO_ROOT / "configs" / "camera_settings.yaml",
    segmentation_backend=inspection_segmentation_backend(),
)
image_analyzer = StillImageAnalyzer(model, quality_model, roi_padding=FISH_QUALITY_ROI_PADDING) if RUNTIME_MODE != PART_PREVIEW_MODE else None
upload_test_model = YoloPartModel(UPLOAD_TEST_WEIGHTS_PATH, confidence=UPLOAD_TEST_CONFIDENCE, imgsz=PART_IMAGE_SIZE) if RUNTIME_MODE == PART_PREVIEW_MODE else None
upload_test_analyzer = PartPreviewImageAnalyzer(upload_test_model) if upload_test_model is not None else None
video_jobs: dict[str, dict[str, object]] = {}
video_jobs_lock = RLock()
mask_preview_snapshots = PreviewSnapshotCache()
# Limits apply per API process. Reserve before buffering so queued uploads and
# their worker-thread arguments cannot retain an unbounded number of bodies.
VIDEO_JOB_MAX_ACTIVE = _positive_int_setting("FISH_VIDEO_MAX_ACTIVE_JOBS", 2)
VIDEO_JOB_MAX_COMPLETED = _positive_int_setting("FISH_VIDEO_MAX_COMPLETED_JOBS", 4)
VIDEO_JOB_TTL_SECONDS = _optional_positive_float_setting("FISH_VIDEO_JOB_TTL_SECONDS") or 1800.0
_VIDEO_ACTIVE_STATES = frozenset({"receiving", "queued", "running"})
_VIDEO_TERMINAL_STATES = frozenset({"complete", "error"})
_database_setting = _workspace_override(os.getenv("FISH_INSPECTION_DB_PATH"))
_consolidated_database = REPO_ROOT / "data" / "consolidated" / "inspection_history.sqlite3"
_default_database = (_consolidated_database if _consolidated_database.is_file()
                     else REPO_ROOT / "results" / "inspection_history.sqlite3")
INSPECTION_DATABASE_PATH = (Path(_database_setting) if _database_setting else _default_database).resolve()
inspection_database = InspectionDatabase(INSPECTION_DATABASE_PATH)
inspection_sessions = InspectionSessionContext(inspection_database)
live_audit = LiveAudit(INSPECTION_DATABASE_PATH.parent / "live_diagnostics")
service.audit = live_audit
_session_version = 0
_prepared_session = None


def _close_worker_session() -> None:
    """Finalize the durable session only after its camera worker has exited."""

    # ``stop_inspection`` may still own the model-change lock while waiting for
    # this finalizer.  The worker is already gone; the frame barrier alone is
    # sufficient and avoids delaying the truthful final stop state.
    _close_durable_session("camera worker finalization", timeout=None, acquire_model_lock=False)


service.on_worker_exit = _close_worker_session


def _checkpoint_sha256(path: object, fallback: object = None) -> str | None:
    """Calculate a full checkpoint fingerprint once per session when possible."""

    try:
        checkpoint = Path(path) if path is not None else None
        if checkpoint is None or not checkpoint.is_file():
            return str(fallback) if fallback else None
        digest = hashlib.sha256()
        with checkpoint.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return str(fallback) if fallback else None


def _git_commit() -> str | None:
    """Best-effort source revision without requiring Git for ordinary startup."""

    try:
        result = subprocess.run(
            ["git", "-c", f"safe.directory={REPO_ROOT}", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            check=False,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def _camera_settings_snapshot() -> dict[str, object]:
    """Capture accepted camera values only; unavailable hardware remains explicit."""

    try:
        status = service.camera_status()
    except Exception as exc:  # pragma: no cover - hardware boundary
        return {"available": False, "reason": f"Camera settings unavailable: {exc}"}
    return {
        "available": bool(status.get("available")),
        "orientation": getattr(service, "orientation", 0),
        "mode": getattr(service, "capture_mode", None),
        "actual": status.get("actual", {}),
        "requested_automatic": status.get("requested_automatic", {}),
        "startup": status.get("startup", {}),
        "camera": status.get("camera", {}),
        "locked": status.get("locked"),
        "exposure": status.get("exposure", {}),
        "profile": status.get("profile", {}),
    }


def _grading_snapshot() -> dict[str, object]:
    if quality_model is None:
        return {}
    try:
        diagnostics = quality_model.diagnostics()
    except Exception:
        return {}
    config = diagnostics.get("grading_config") if isinstance(diagnostics, dict) else None
    return dict(config) if isinstance(config, dict) else {}


def _device_report() -> dict[str, object]:
    """Report requested versus actually available compute without installing anything."""

    try:
        import torch

        model1_compute = getattr(model, "compute", None) or resolve_compute(FISH_DETECTOR_DEVICE)
        model2_compute = (getattr(quality_model, "compute", None) or resolve_compute(FISH_QUALITY_DEVICE)) if quality_model is not None else None
        return {
            "pytorch_cuda_available": bool(torch.cuda.is_available()),
            "pytorch_cuda_version": torch.version.cuda,
            "cuda_device_count": int(torch.cuda.device_count()) if torch.cuda.is_available() else 0,
            "requested_model1_device": FISH_DETECTOR_DEVICE,
            "requested_model2_device": FISH_QUALITY_DEVICE,
            "model1_device": getattr(model, "device", "unresolved"),
            "model2_device": getattr(quality_model, "device", "unresolved"),
            "model1_compute": model1_compute.to_dict(),
            "model2_compute": model2_compute.to_dict() if model2_compute is not None else None,
        }
    except Exception as exc:
        return {
            "pytorch_cuda_available": False,
            "pytorch_cuda_version": None,
            "cuda_device_count": 0,
            "requested_model1_device": FISH_DETECTOR_DEVICE,
            "requested_model2_device": FISH_QUALITY_DEVICE,
            "model1_device": getattr(model, "device", "unresolved"),
            "model2_device": getattr(quality_model, "device", "unresolved"),
            "model1_compute": resolve_compute(FISH_DETECTOR_DEVICE).to_dict(),
            "model2_compute": resolve_compute(FISH_QUALITY_DEVICE).to_dict() if quality_model is not None else None,
            "device_probe_error": str(exc),
        }


def _session_metadata() -> dict[str, object]:
    """Create one JSON-safe reproducibility snapshot for a durable session."""

    model1_path = getattr(model, "weights_path", None)
    model2_path = getattr(quality_model, "weights_path", None) if quality_model is not None else None
    grading_config = _grading_snapshot()
    return {
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "model1_path": str(model1_path) if model1_path else None,
        "model1_sha256": getattr(model, "checkpoint_sha256_full", None) or _checkpoint_sha256(model1_path, getattr(model, "checkpoint_sha256", None)),
        "model2_path": str(model2_path) if model2_path else None,
        "model2_sha256": getattr(quality_model, "checkpoint_sha256_full", None) or _checkpoint_sha256(model2_path, getattr(quality_model, "checkpoint_sha256", None)),
        "model2_id": getattr(quality_model, "active_model_id", None),
        "model2_name": getattr(quality_model, "active_model_name", None),
        "tracker_backend": getattr(model, "tracker_backend", None),
        "grading_config": grading_config,
        "grading_config_hash": grading_config_hash(grading_config),
        "camera_settings": _camera_settings_snapshot(),
        "runtime_settings": {
            "runtime_mode": RUNTIME_MODE,
            "quality_inference_mode": (
                getattr(service, "quality_inference_mode", FISH_QUALITY_INFERENCE_MODE)
                if RUNTIME_MODE != PART_PREVIEW_MODE
                else "not_applicable"
            ),
            "camera_index": getattr(service, "camera_index", CAMERA_INDEX),
            "sampling": "adaptive_full_frame" if getattr(service, "quality_inference_mode", "") == "full_frame" else "crop",
            "live_evidence_policy": vars(service._sampling_policy) if hasattr(service, "_sampling_policy") else None,
            "experimental_batch_options": sorted(batch_options.ENABLED),
            "trace_clock": "monotonic seconds within this process. Shared stages use generation and frame ID.",
            "tracker_warning": getattr(model, "tracker_warning", None),
            "feature_policy": _feature_settings_snapshot(),
            "verification": vars(model.candidate_verification.config) if getattr(model, "candidate_verification", None) else None,
            "model1": {
                "model_id": getattr(model, "active_model_id", None),
                "image_size": getattr(model, "image_size", FISH_DETECTOR_IMAGE_SIZE),
                "checkpoint_integrity": getattr(model, "checkpoint_integrity", "unavailable"),
                "device": getattr(model, "device", FISH_DETECTOR_DEVICE),
                "detector_confidence_threshold": getattr(model, "confidence_threshold", state.confidence_threshold),
                "counting_confidence_threshold": FISH_COUNTING_CONFIDENCE,
                "nms_iou_threshold": getattr(model, "iou_threshold", FISH_DETECTOR_IOU),
                "max_detections": getattr(model, "max_detections", FISH_DETECTOR_MAX_DETECTIONS),
                "class_names": list(getattr(model, "class_names", ())),
            },
            "model2": {
                "model_id": getattr(quality_model, "active_model_id", None),
                "model_name": getattr(quality_model, "active_model_name", None),
                "loaded": getattr(quality_model, "model", None) is not None,
                "checkpoint_integrity": getattr(quality_model, "checkpoint_integrity", "unavailable"),
                "image_size": getattr(quality_model, "image_size", FISH_QUALITY_IMAGE_SIZE) if quality_model is not None else None,
                "device": getattr(quality_model, "device", FISH_QUALITY_DEVICE) if quality_model is not None else None,
                "detector_confidence_threshold": getattr(quality_model, "confidence_threshold", None) if quality_model is not None else None,
                "class_names": list(getattr(quality_model, "class_names", {}).values()) if quality_model is not None else [],
                "quality_interval": service.quality_interval,
                "roi_padding": service.quality_roi_padding,
            },
            "tracking": state.tracking.config.to_dict(),
            "preprocessing": {"automatic_image_adjustments": False},
            "device_report": _device_report(),
        },
    }


_write_receipts = WriteReceipts()


def _audit_persistence(session_id, action, event, status):
    """Logging must never turn a successful commit into a failed FIFO delivery."""
    try:
        analysis = event.get("analysis") or {}
        if session_id:
            durations = _write_receipts.note(session_id, event.get("track_id"), status,
                grade=event.get("quality"), trace=analysis.get("quality_trace"))
            metrics = getattr(service, "_runtime_metrics", None)
            if metrics:
                for name, seconds in durations.items():
                    metrics.record_latency(name, seconds)
        live_audit.emit(session_id, "inspection_persistence", identity=event.get("track_id"),
            trace=analysis.get("quality_trace"),
            fish_number=event.get("fish_number"), action=action, persistence_status=status,
            grade=event.get("quality"), verdict_status=analysis.get("verdict_status"),
            trigger=analysis.get("inspection_trigger"))
    except Exception:
        LOGGER.exception("Could not log persistence for track %s", event.get("track_id"))


def _persist_tracking_event(
    action: str,
    event: dict[str, object],
    *,
    session_id: str | None = None,
    raise_on_failure: bool = False,
) -> None:
    """Write one immutable event snapshot to its captured durable session.

    Direct callers retain the historical best-effort behavior. The background
    dispatcher asks for failures to be raised so the FIFO head is retained.
    """

    persistence_started = monotonic()
    try:
        for attempt in range(3):
            try:
                persisted_session_id = (
                    inspection_sessions.record_event_for(session_id, action, event)
                    if session_id is not None
                    else inspection_sessions.record_event(action, event)
                )
                break
            except sqlite3.OperationalError as exc:
                code = getattr(exc, "sqlite_errorcode", 0) & 255
                if not raise_on_failure or attempt == 2 or code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                live_audit.emit(session_id, "persistence_retry", identity=event.get("track_id"),
                                attempt=attempt+1, sqlite_code=code)
                sleep(.025 * 2**attempt)
        if persisted_session_id is None:
            message = f"Ignoring {action} for track {event.get('track_id')} without an eligible session"
            if raise_on_failure:
                raise RuntimeError(message)
            _audit_persistence(session_id, action, event, "no_eligible_session")
            LOGGER.warning(message)
            return
        _audit_persistence(persisted_session_id, action, event, "committed")
        # Camera configuration is recorded at session start and close. Keeping
        # camera-control I/O out of this worker preserves the frame-path split.
    except Exception as exc:
        _audit_persistence(session_id, action, event, "failed")
        live_audit.emit(session_id, "database_failure", action=action, identity=event.get("track_id"), reason=str(exc))
        LOGGER.exception("Could not persist %s for track %s: %s", action, event.get("track_id"), exc)
        if raise_on_failure:
            raise
    finally:
        try:
            service.record_event_persistence(max(0.0, monotonic() - persistence_started))
        except Exception:  # pragma: no cover - diagnostics must not affect persistence
            LOGGER.exception("Could not record event-persistence timing")


def _persist_queued_tracking_event(record: dict[str, object]) -> None:
    """Dispatcher callback; an exception keeps the current FIFO head visible."""

    session_id = record.get("session_id")
    action = record.get("action")
    event = record.get("event")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("Queued event persistence requires a captured session ID.")
    if not isinstance(action, str) or not isinstance(event, dict):
        raise ValueError("Queued event persistence record is malformed.")
    # Enrich an existing later delivery, never acknowledge a commit before it succeeds
    # and never generate a new write just for telemetry.
    analysis = event.get("analysis") or {}
    if action == "updated" and analysis.get("quality_trace"):
        milestones = _write_receipts.milestones(session_id, event.get("track_id"))
        event = {**event, "analysis": {**analysis, "quality_trace": {**analysis["quality_trace"], **milestones}}}
    _persist_tracking_event(action, event, session_id=session_id, raise_on_failure=True)
    if session_id == inspection_sessions.session_id:
        state.tracking.acknowledge_retirement(event)


_event_persistence_dispatcher_lock = RLock()


def _new_event_persistence_dispatcher() -> OrderedPersistenceDispatcher[dict[str, object]]:
    return OrderedPersistenceDispatcher(
        _persist_queued_tracking_event,
        capacity=EVENT_PERSISTENCE_QUEUE_CAPACITY,
        thread_name="inspection-event-persistence",
    )


event_persistence_dispatcher = _new_event_persistence_dispatcher()


def _event_persistence_snapshot() -> dict[str, object]:
    with _event_persistence_dispatcher_lock:
        return dict(event_persistence_dispatcher.snapshot())


def _event_persistence_dispatcher_for_submit() -> OrderedPersistenceDispatcher[dict[str, object]]:
    """Recreate only a cleanly shut-down worker, never one with retained data."""

    global event_persistence_dispatcher
    with _event_persistence_dispatcher_lock:
        snapshot = event_persistence_dispatcher.snapshot()
        if snapshot["failed"] or (snapshot["worker_alive"] and snapshot["stopping"]):
            return event_persistence_dispatcher
        if snapshot["accepting"] and snapshot["worker_alive"]:
            return event_persistence_dispatcher
        if snapshot["pending"] or snapshot["in_flight"]:
            return event_persistence_dispatcher
        event_persistence_dispatcher = _new_event_persistence_dispatcher()
        return event_persistence_dispatcher


def _event_persistence_problem(context: str, snapshot: dict[str, object]) -> str:
    failure = snapshot.get("failure")
    if isinstance(failure, dict):
        detail = f"{failure.get('exception_type', 'Persistence error')}: {failure.get('message', 'unknown error')}"
        return f"Durable event persistence failed during {context}; the session remains open. {detail}"
    if snapshot.get("pending") or snapshot.get("in_flight"):
        return f"Durable event persistence is still flushing during {context}; the session remains open."
    return f"Durable event persistence is unavailable during {context}; the session remains open."


def _mark_event_persistence_failed(context: str, snapshot: dict[str, object]) -> None:
    """Expose an unrecoverable durable-write failure and stop future counting."""

    message = _event_persistence_problem(context, snapshot)
    LOGGER.error("%s queue=%s", message, snapshot)
    try:
        request_stop = getattr(service, "request_stop_after_current_frame", None)
        if callable(request_stop):
            request_stop(message)
        else:
            state.mark_error(message)
    except Exception:  # pragma: no cover - status handling cannot hide the stored failure
        LOGGER.exception("Could not mark durable event persistence failure")


def _drain_event_persistence(context: str, *, timeout: float | None) -> bool:
    """Flush FIFO work before a session identity or direct durable write changes."""

    with _event_persistence_dispatcher_lock:
        dispatcher = event_persistence_dispatcher
    if dispatcher.drain(timeout=timeout):
        return True
    snapshot = dict(dispatcher.snapshot())
    LOGGER.error("%s queue=%s", _event_persistence_problem(context, snapshot), snapshot)
    if snapshot.get("failed"):
        _mark_event_persistence_failed(context, snapshot)
    return False


def _require_drained_event_persistence(context: str) -> None:
    if _drain_event_persistence(context, timeout=EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS):
        return
    snapshot = _event_persistence_snapshot()
    status_code = 503 if snapshot.get("failed") else 409
    raise HTTPException(status_code=status_code, detail=_event_persistence_problem(context, snapshot))


def _processing_guard():
    """Use the real frame barrier, with a harmless fallback for narrow unit fakes."""

    lock = getattr(service, "_processing_lock", None)
    return lock if lock is not None else nullcontext()


def _close_durable_session_locked(context: str, *, timeout: float | None) -> bool:
    """Flush then close exactly one session without re-entering camera control."""

    if not _drain_event_persistence(context, timeout=timeout):
        return False
    if not inspection_sessions.active:
        return True
    try:
        # Session metadata is captured at start and whenever a camera policy
        # rotates the session. Do not query a possibly blocked camera-control
        # lock during finalization; durable events are already flushed above.
        interrupted = getattr(state, "inspection_status", None) == "errored"
        inspection_sessions.close(status="interrupted" if interrupted else "completed")
        return True
    except Exception as exc:
        LOGGER.exception("Could not close durable inspection session after %s: %s", context, exc)
        _mark_event_persistence_failed(context, {**_event_persistence_snapshot(), "failure": {
            "exception_type": type(exc).__name__, "message": str(exc),
        }})
        return False


def _close_durable_session(
    context: str,
    *,
    timeout: float | None,
    acquire_model_lock: bool = True,
) -> bool:
    """Close only after queued writes and frame callbacks can no longer race it."""

    model_guard = _model_change_lock if acquire_model_lock else nullcontext()
    with model_guard, _processing_guard():
        return _close_durable_session_locked(context, timeout=timeout)


def _enqueue_tracking_event(action: str, event: dict[str, object]) -> None:
    """Capture durable identity first, then hand an immutable copy to the worker."""

    try:
        session_id = inspection_sessions.capture_event_target(action, event)
    except Exception as exc:
        _audit_persistence(None, action, event, "target_capture_failed")
        LOGGER.exception("Could not capture durable target for %s / track %s: %s", action, event.get("track_id"), exc)
        _mark_event_persistence_failed("event target capture", {"failed": True, "failure": {
            "exception_type": type(exc).__name__, "message": str(exc),
        }})
        return
    if session_id is None:
        _audit_persistence(None, action, event, "no_eligible_session")
        LOGGER.warning("Ignoring %s for track %s without an eligible session", action, event.get("track_id"))
        return
    try:
        dispatcher = _event_persistence_dispatcher_for_submit()
        # Healthy submissions return immediately. Saturation applies FIFO
        # producer backpressure instead of an unsafe direct write around older
        # records.
        _audit_persistence(session_id, action, event, "submitting")
        accepted = dispatcher.submit({"session_id": session_id, "action": action, "event": event})
        snapshot = dict(dispatcher.snapshot())
    except Exception as exc:
        _audit_persistence(session_id, action, event, "enqueue_failed")
        LOGGER.exception("Could not enqueue durable event %s / track %s: %s", action, event.get("track_id"), exc)
        _mark_event_persistence_failed("event enqueue", {"failed": True, "failure": {
            "exception_type": type(exc).__name__, "message": str(exc),
        }})
        return
    if accepted:
        return
    _audit_persistence(session_id, action, event, "enqueue_failed")
    _mark_event_persistence_failed("event enqueue", snapshot)


def _rotate_durable_session_locked() -> str:
    _require_drained_event_persistence("durable session rotation")
    return inspection_sessions.rotate(_session_metadata())


def rotate_durable_session() -> str:
    """Start a new durable policy version only after the prior FIFO drains."""

    with _model_change_lock, _processing_guard():
        return _rotate_durable_session_locked()


def _durable_events(
    *,
    range_name: str = "current_session",
    start_date: str | None = None,
    end_date: str | None = None,
    session_id: str | None = None,
    timezone_name: str | None = None,
    track_ids: list[int] | None = None,
) -> list[dict[str, object]]:
    """Read the durable source, with a small legacy fallback before a session starts."""

    requested_session = session_id or (inspection_sessions.session_id if range_name == "current_session" else None)
    events = inspection_database.events(
        session_id=requested_session,
        range_name=range_name,
        start_date=start_date,
        end_date=end_date,
        timezone_name=timezone_name,
        **({"track_ids": track_ids} if track_ids is not None else {}),
    )
    if not events and range_name == "current_session" and requested_session is None:
        # Unit callers and a stopped app before its first durable session retain
        # the historical in-memory behavior, but live completed events always
        # arrive here through the tracking listener below.
        return state.tracking.archive_history()
    return events


state.tracking.add_event_listener(_enqueue_tracking_event)


def _session_activity_monitor(stop: Event) -> None:
    """Checkpoint real capture activity even with no fish or connected browser."""
    last_capture_count = None
    last_capture_at = float("-inf")
    while not stop.wait(1.0):
        try:
            now = monotonic()
            queue = getattr(service, "_latest_frames", None)
            count = queue.snapshot().get("captured_frames") if queue is not None else None
            if isinstance(count, int) and count > 0 and count != last_capture_count:
                last_capture_count, last_capture_at = count, now
            running = (RUNTIME_MODE != PART_PREVIEW_MODE
                       and getattr(state, "inspection_status", None) == "running"
                       and getattr(state, "camera_status", None) == "connected"
                       and not service.calibration_mode()
                       and not getattr(service, "debug_paused", False)
                       and not getattr(service, "operator_paused", False)
                       and service.has_live_worker() and now - last_capture_at <= 2.0)
            inspection_sessions.observe_activity(running, now=now)
        except Exception:
            LOGGER.exception("Could not checkpoint inspection session activity")


@asynccontextmanager
async def lifespan(_: FastAPI):
    inspection_database.initialize()
    if not inspection_sessions.active:
        inspection_database.recover_interrupted_sessions()
    if model.load():
        mode_message = "Raw part preview ready; fish counting is disabled. " if RUNTIME_MODE == PART_PREVIEW_MODE else ""
        state.set_model("ready", model.name, str(model.weights_path), f"{mode_message}Model ready on {model.device}.")
        state.mark_tracker_ready()
    else:
        state.set_model("unavailable", None, None, model.error or "Model is unavailable.")
    if quality_model is None:
        state.set_segmenter("disabled", None, None, "Part-preview mode does not run the Model 2 quality pipeline.")
    elif quality_model.load():
        state.set_segmenter("ready", quality_model.name, str(quality_model.weights_path), f"Quality Model ready on {quality_model.device}.")
    else:
        state.set_segmenter("unavailable", None, str(quality_model.weights_path) if quality_model.weights_path else None, quality_model.error or "Quality Model is unavailable.")
    if upload_test_model is not None:
        # This preview-only model never participates in the production pipeline.
        upload_test_model.load()
    LOGGER.info("[RUNTIME] device_report=%s", _device_report())
    start_learning_maintenance()
    activity_stop = Event()
    activity_worker = Thread(target=_session_activity_monitor, args=(activity_stop,),
                             name="inspection-session-checkpoint", daemon=True)
    activity_worker.start()
    try:
        yield
    finally:
        camera_test.stop.set()
        research_export_jobs.close()
        activity_stop.set()
        activity_worker.join(timeout=2)
        stop_learning_maintenance()
        # API stop requests remain bounded; process shutdown waits for the
        # worker/finalizer so accepted durable writes cannot be abandoned.
        service.stop(timeout=None)
        if service.has_live_worker():
            LOGGER.error("Camera worker is still running at shutdown; its durable session remains open.")
        else:
            # Graceful shutdown never abandons an accepted FIFO record. A
            # blocked write keeps shutdown pending; a recorded worker failure
            # returns promptly and leaves the durable session open.
            closed = _close_durable_session("application shutdown", timeout=None)
            if closed:
                with _event_persistence_dispatcher_lock:
                    dispatcher = event_persistence_dispatcher
                if not dispatcher.shutdown(timeout=None):
                    LOGGER.critical("Event persistence dispatcher did not shut down cleanly: %s", dispatcher.snapshot())
            else:
                LOGGER.critical("Durable session remains open because event persistence did not flush before shutdown.")
        live_audit.close()


def _annotation_candidates(document, frame, classes):
    """Reuse the live models under their existing inference/change guards."""
    with _model_change_lock, service._processing_lock:
        if RUNTIME_MODE == PART_PREVIEW_MODE or getattr(model, "model", None) is None:
            raise HTTPException(503, "Whole-fish annotation requires the existing Model 1 detector to be ready.")
        strict = os.getenv("FISH_STRICT_MODEL_INTEGRITY", "0").strip().lower() in {"1", "true", "yes", "on"}
        if strict and (getattr(model, "checkpoint_integrity", None) != "verified"
                       or getattr(quality_model, "checkpoint_integrity", None) != "verified"):
            raise HTTPException(503, "Strict model integrity requires both existing checkpoints to be verified.")
        try:
            workspace = get_annotation_store()
            registry = workspace.datasets()
            selected = next((d for d in registry["datasets"] if d["id"] == registry.get("primary_dataset_id")), None)
            if selected and selected.get("status") != "ready":
                raise HTTPException(503, "The selected manual baseline is still being indexed. Annotation will be available when its source checks finish.")
            try:
                annotation_model = annotation_quality_model(workspace) or quality_model
            except (RuntimeError, ValueError, ImportError, OSError):
                LOGGER.exception("Annotation candidate unavailable; using existing model.")
                annotation_model = quality_model
            reference_path = workspace.root / selected["reference_profile_path"] if selected and selected.get("reference_profile_path") else None
            if selected and reference_path is None:
                raise HTTPException(503, "The selected manual baseline has no verified reference descriptor. Complete its import before Auto-Annotate.")
            output = generate_annotations(document, frame, classes, detector=model, quality_model=annotation_model,
                                          reference_root=reference_path)
            output.setdefault("automation", {})["prediction_model_version"] = getattr(annotation_model, "version", "existing-detectors")
            output["automation"]["annotation_input_size"] = getattr(annotation_model, "image_size", None)
        except (RuntimeError, ImportError, OSError) as error:
            raise HTTPException(503, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    # Reference retrieval is CPU work over saved labels; release live inference
    # locks once the existing annotation engine has completed its model passes.
    try:
        return apply_learning_context(workspace, document, output)
    except Exception:
        LOGGER.exception("Annotation references unavailable; predictions still require human review.")
        output.setdefault("automation", {}).setdefault("errors", []).append("Verified reference context is temporarily unavailable.")
        return output


set_annotation_automation(_annotation_candidates)
app = FastAPI(title="Sardinella Lemuru Fish Detection API", version="3.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")
app.include_router(expert_library_router)
app.include_router(annotation_library_router)
app.include_router(annotation_workspace_router)
app.include_router(annotation_review_router)
app.include_router(lan_security.router)
from src.api.inspection_preview import router as inspection_preview_router
app.include_router(inspection_preview_router)

# Case learning stores separate evidence and outcomes; autonomous grades and
# model/tracker policy are never replaced by this service.
from src.api.learning_store import LearningStore
from src.api.learning_router import create_learning_router
_learning_stores = {}
_learning_stores_lock = RLock()


def get_learning_store():
    key = str(inspection_database.path)
    with _learning_stores_lock:
        if key not in _learning_stores:
            _learning_stores[key] = LearningStore(inspection_database.path, inspection_database.path.parent / "learning_media")
        return _learning_stores[key]


def _learning_pipeline(fish=None):
    from src.inference.case_learning import SCHEMA
    # Include actual source bytes: a dirty working tree is not identified by
    # the last git commit alone. This fingerprint stays local to the bank.
    paths = [REPO_ROOT / "src/inference" / name for name in (
        "case_learning.py", "mathematical_head_geometry.py", "head_integrity.py", "mask_ownership.py")]
    source_hash = hashlib.sha256(b"".join(p.read_bytes() for p in paths)).hexdigest()
    pipeline = {"feature_schema": SCHEMA, "pipeline_source_sha256": source_hash,
        "model1_sha256": getattr(model, "checkpoint_sha256_full", None) or getattr(model, "checkpoint_sha256", None),
        "model2_sha256": getattr(quality_model, "checkpoint_sha256_full", None) or getattr(quality_model, "checkpoint_sha256", None),
        "model2_id": getattr(quality_model, "active_model_id", None),
        "model1_threshold": getattr(model, "confidence_threshold", None),
        "model2_threshold": getattr(quality_model, "confidence_threshold", None),
        "grading_policy_hash": grading_config_hash(_grading_snapshot()),
        "mobilesam_sha256": ((fish or {}).get("analysis") or {}).get("segmentation", {}).get("checkpoint_sha256")}
    development = ((fish or {}).get("analysis") or {}).get("feature_fusion", {}).get("development_support", {})
    if development.get("contribution_applied"):
        # UG review cases keep their identity: development cannot promote UG.
        # Changed graded observations must not reuse an immutable old verdict.
        pipeline["development_feature_policy_hash"] = hashlib.sha256(json.dumps(
            development.get("threshold_configuration"), sort_keys=True).encode()).hexdigest()
        pipeline["development_feature_source_sha256"] = hashlib.sha256((REPO_ROOT /
            "src/inference/development_feature_support.py").read_bytes()).hexdigest()
    weighted = ((fish or {}).get("analysis") or {}).get("supporting_feature_fusion", {})
    if weighted.get("contribution_applied") or weighted.get("changed_classification"):
        pipeline["supporting_fusion_configuration"] = weighted.get("configuration")
        pipeline["supporting_fusion_source_sha256"] = hashlib.sha256((REPO_ROOT /
            "src/inference/supporting_feature_fusion.py").read_bytes()).hexdigest()
        measurement_paths = ["src/inference/fish_geometry.py", "src/inference/grading_engine.py",
                             "src/inference/experimental_support_policy.py",
                             "src/features/color.py", "src/features/damage.py", "src/features/texture.py", "src/features/runtime.py"]
        pipeline["supporting_measurement_source_sha256"] = hashlib.sha256(b"".join(
            (REPO_ROOT / name).read_bytes() for name in measurement_paths)).hexdigest()
    return pipeline


app.include_router(create_learning_router(lambda: get_learning_store()))

# Additive, independently owned collection API; the inspection camera is never
# opened or borrowed by this service. Hardware remains gated in the main app.
from src.api.dataset_capture.router import CaptureContext, create_router as create_capture_router
capture_context = CaptureContext(hardware_enabled=False)
app.include_router(create_capture_router(capture_context))

# Annotation documents and workers are independent from inspection state/cameras.
from src.api.annotation_router import AnnotationWorkspace, create_router as create_annotation_router
dataset_annotation_workspace = AnnotationWorkspace(REPO_ROOT / "data/annotation_workspace", REPO_ROOT, autodiscover=True)
app.include_router(create_annotation_router(dataset_annotation_workspace))


@app.middleware("http")
async def protect_lan_requests(request: Request, call_next):
    denied = await lan_security.guard(request)
    if denied is not None:
        return denied
    context = lan_security.request_role.set(getattr(request.state, "lan_role", None))
    try:
        response = await call_next(request)
    finally:
        lan_security.request_role.reset(context)
    if lan_security.enabled() and request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _feature_counters(events: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    """Compatibility wrapper for shared dashboard/export feature accounting."""
    return feature_counters(events)

class _RunningValues:
    """Keep the sum and count used by dashboard averages without retaining samples."""
    def __init__(self) -> None:
        self.total = 0.0
        self.count = 0

    def append(self, value: float) -> None:
        self.total += value
        self.count += 1

    def __len__(self) -> int:
        return self.count

    def __iter__(self):
        yield self.total


_ANALYTICS_TREND_LIMIT = 500
_analytics_cache_lock = RLock()
_analytics_cache: dict[str, object] = {}


def _analytics(events, snapshot: dict[str, object], *, chronological_input: bool = False,
               previous: dict[str, object] | None = None, return_state: bool = False):
    """Build dashboard analytics from current or historical durable events."""

    quality_counters = {name: 0 for name in QUALITY_COUNTER_NAMES}
    chronological = events if chronological_input else reversed(events)
    throughput = deque(maxlen=_ANALYTICS_TREND_LIMIT)
    confidence_over_time = deque(maxlen=_ANALYTICS_TREND_LIMIT)
    grade_confidences = _RunningValues()
    detection_confidences = _RunningValues()
    processing_times = _RunningValues()
    decision_latency_values = _RunningValues()
    deadline_status_counts = {"not_configured": 0, "met": 0, "missed": 0}
    part_quality = {"Head": _RunningValues(), "Body": _RunningValues(), "Tail": _RunningValues()}
    color_trend = deque(maxlen=_ANALYTICS_TREND_LIMIT)
    hue_values = _RunningValues()
    coverage_values = _RunningValues()
    observed_region_counts = _RunningValues()
    model2_observation_counts = _RunningValues()
    feature_counts = _feature_counters([])
    utilization = dict.fromkeys(("model2", "size", "crack", "color", "texture", "mobilesam"), 0)
    utilization_records = 0
    ungraded_reasons: dict[str, int] = {}
    event_count = 0
    automatic_count = 0
    needs_review_count = 0
    manual_review_count = 0
    review_queue_count = 0
    body_only_count = 0
    two_region_count = 0
    complete_region_count = 0
    final_supports = _RunningValues()
    best_supports = _RunningValues()
    performance_values = {key: _RunningValues() for key in (
        "model1_inference_ms", "model2_inference_ms", "grading_engine_ms",
        "hsv_processing_ms", "tracking_ms", "total_processing_ms",
    )}
    if previous is not None:
        saved = deepcopy(previous)
        quality_counters = saved["quality_counters"]
        throughput, confidence_over_time = saved["throughput"], saved["confidence_over_time"]
        grade_confidences, detection_confidences, processing_times = saved["grade_confidences"], saved["detection_confidences"], saved["processing_times"]
        decision_latency_values = saved.get("decision_latency_values", decision_latency_values)
        deadline_status_counts = saved.get("deadline_status_counts", deadline_status_counts)
        part_quality, color_trend, hue_values = saved["part_quality"], saved["color_trend"], saved["hue_values"]
        coverage_values, observed_region_counts, model2_observation_counts = saved["coverage_values"], saved["observed_region_counts"], saved["model2_observation_counts"]
        feature_counts, event_count = saved["feature_counts"], saved["event_count"]
        utilization, utilization_records = saved.get("utilization", utilization), saved.get("utilization_records", 0)
        ungraded_reasons = saved["ungraded_reasons"]
        automatic_count, needs_review_count, manual_review_count = saved["automatic_count"], saved["needs_review_count"], saved["manual_review_count"]
        review_queue_count = saved["review_queue_count"]
        body_only_count, two_region_count, complete_region_count = saved["body_only_count"], saved["two_region_count"], saved["complete_region_count"]
        final_supports, best_supports, performance_values = saved["final_supports"], saved["best_supports"], saved["performance_values"]
    for event in chronological:
        event_count += 1
        quality = original_grade(event)
        if quality not in quality_counters:
            event_analysis = event.get("analysis")
            quality = event_analysis.get("final_grade") if isinstance(event_analysis, dict) else None
        quality_bucket = quality if quality in quality_counters else "Ungraded"
        quality_counters[quality_bucket] += 1
        if event.get("quality_confidence") is not None:
            confidence = float(event["quality_confidence"]) * 100
            grade_confidences.append(confidence)
            confidence_over_time.append({"timestamp": event.get("timestamp"), "confidence": round(confidence, 1)})
        if event.get("final_confidence") is not None:
            detection_confidences.append(float(event["final_confidence"]) * 100)
        if event.get("processing_time_ms") is not None:
            processing_times.append(float(event["processing_time_ms"]))
        throughput.append({
            "timestamp": event.get("timestamp"), "total": event_count, "grade": quality_bucket,
            "processing_ms": event.get("processing_time_ms"),
        })
        analysis = event.get("analysis")
        conveyor_timing = analysis.get("conveyor_timing") if isinstance(analysis, dict) and isinstance(analysis.get("conveyor_timing"), dict) else {}
        latency_ms = conveyor_timing.get("first_detection_to_decision_ms") if isinstance(conveyor_timing, dict) else None
        if latency_ms is not None:
            try:
                parsed_latency = float(latency_ms)
                if math.isfinite(parsed_latency) and parsed_latency >= 0:
                    decision_latency_values.append(parsed_latency)
            except (TypeError, ValueError):
                pass
        deadline_status = conveyor_timing.get("deadline_status") if isinstance(conveyor_timing, dict) else None
        if deadline_status in deadline_status_counts:
            deadline_status_counts[str(deadline_status)] += 1
        if quality_bucket == "Ungraded":
            reasons = analysis.get("reason_codes") if isinstance(analysis, dict) else None
            codes = {code for code in reasons if isinstance(code, str) and code.strip()} if isinstance(reasons, (list, tuple)) else set()
            if not codes and isinstance(analysis, dict):
                reason = analysis.get("verdict_reason_code")
                if isinstance(reason, str) and reason.strip():
                    codes.add(reason)
            for code in codes or {"Not recorded"}:
                ungraded_reasons[code] = ungraded_reasons.get(code, 0) + 1
        part_results = analysis.get("part_results") if isinstance(analysis, dict) and isinstance(analysis.get("part_results"), dict) else {}
        update_feature_counters(feature_counts, event)
        colors = analysis.get("color") if isinstance(analysis, dict) and isinstance(analysis.get("color"), dict) else {}
        if isinstance(analysis, dict):
            inspection = analysis.get("inspection_evidence")
            usage = inspection.get("utilization") if isinstance(inspection, dict) else None
            if isinstance(usage, dict) and usage:
                utilization_records += 1
                for feature in utilization:
                    entry = usage.get(feature)
                    utilization[feature] += int(isinstance(entry, dict) and entry.get("applied") is True)
            status = "NEEDS_REVIEW" if requires_human_review(analysis) else analysis.get("verdict_status")
            automatic_count += int(status == "AUTO_GRADED")
            needs_review_count += int(status == "NEEDS_REVIEW")
            review_queue_count += int(status == "NEEDS_REVIEW" and not event.get("manual_override"))
            coverage = analysis.get("original_weight_coverage")
            if coverage is not None:
                try:
                    coverage_values.append(float(coverage) * 100)
                except (TypeError, ValueError):
                    pass
            regions = analysis.get("observed_regions")
            if not isinstance(regions, list):
                regions = [region for region in ("Body", "Head", "Tail")
                           if isinstance(part_results.get(region), dict) and part_results[region].get("present") is True]
            region_count = len(regions)
            observed_region_counts.append(region_count)
            body_only_count += int(region_count == 1 and "Body" in regions)
            two_region_count += int(region_count == 2)
            complete_region_count += int(region_count == 3)
            observations = analysis.get("observation_count")
            if observations is not None:
                try:
                    model2_observation_counts.append(int(observations))
                except (TypeError, ValueError):
                    pass
            final_score = analysis.get("final_score")
            if final_score is not None:
                try:
                    final_supports.append(float(final_score) * 100)
                except (TypeError, ValueError):
                    pass
            best_score = analysis.get("provisional_score", analysis.get("best_evidence_score"))
            if best_score is not None:
                try:
                    best_supports.append(float(best_score) * 100)
                except (TypeError, ValueError):
                    pass
            performance = analysis.get("performance")
            if isinstance(performance, dict):
                for key, values in performance_values.items():
                    value = performance.get(key)
                    if value is not None:
                        try:
                            values.append(float(value))
                        except (TypeError, ValueError):
                            pass
        manual_review_count += int(bool(event.get("manual_override")))
        for region in part_quality:
            result = part_results.get(region) if isinstance(part_results, dict) else None
            confidence = result.get("grade_confidence") if isinstance(result, dict) else None
            if confidence is not None:
                part_quality[region].append(float(confidence) * 100)
        whole = colors.get("Whole Fish") if isinstance(colors, dict) else None
        if isinstance(whole, dict) and whole.get("mean_hue_deg") is not None:
            hue_values.append(round(float(whole["mean_hue_deg"]), 2))
            color_trend.append({
                "timestamp": event.get("timestamp"),
                "mean_hue_deg": round(float(whole["mean_hue_deg"]), 2),
                "yellow_ratio_proxy": round(float(whole.get("yellow_ratio_proxy") or 0) * 100, 2),
            })
    result = {
        "has_data": bool(event_count),
        "grade_distribution": {name: int(value) for name, value in quality_counters.items()},
        "grade_distribution_basis": "original_ai_verdict",
        "ungraded_reasons": ungraded_reasons,
        "accuracy_available": False,
        "manual_reviewed_basis": "operator_reviewed_outcomes",
        "feature_counts": feature_counts,
        "feature_utilization": {"applied": utilization, "recorded_fish": utilization_records},
        "throughput": list(throughput),
        "confidence_over_time": list(confidence_over_time),
        "trend_points_limit": _ANALYTICS_TREND_LIMIT,
        "trend_events_total": event_count,
        "average_grade_confidence": round(sum(grade_confidences) / len(grade_confidences), 1) if grade_confidences else None,
        "average_detection_confidence": round(sum(detection_confidences) / len(detection_confidences), 1) if detection_confidences else None,
        "average_processing_time_ms": round(sum(processing_times) / len(processing_times), 1) if processing_times else None,
        "average_first_detection_to_decision_ms": round(sum(decision_latency_values) / len(decision_latency_values), 1) if decision_latency_values else None,
        "decision_deadline_status_counts": dict(deadline_status_counts),
        "decision_timing_scope": "Elapsed time from first persistent Model 1 detection to virtual count-line decision; not physical entry or actuator confirmation.",
        "average_part_quality_scores": {
            region: round(sum(values) / len(values), 1) if values else None
            for region, values in part_quality.items()
        },
        "color_trend": list(color_trend),
        "average_whole_fish_hue": round(sum(hue_values) / len(hue_values), 2) if hue_values else None,
        "automatically_graded": automatic_count,
        "needs_review": needs_review_count,
        "manual_reviewed": manual_review_count,
        "review_queue_count": review_queue_count,
        "body_only_count": body_only_count,
        "two_region_count": two_region_count,
        "complete_region_count": complete_region_count,
        "average_evidence_coverage": round(sum(coverage_values) / len(coverage_values), 1) if coverage_values else None,
        "average_observed_regions": round(sum(observed_region_counts) / len(observed_region_counts), 2) if observed_region_counts else None,
        "average_model2_observations": round(sum(model2_observation_counts) / len(model2_observation_counts), 2) if model2_observation_counts else None,
        "average_final_support": round(sum(final_supports) / len(final_supports), 1) if final_supports else None,
        "average_best_evidence_support": round(sum(best_supports) / len(best_supports), 1) if best_supports else None,
        "performance": {
            key: round(sum(values) / len(values), 2) if values else None
            for key, values in performance_values.items()
        },
    }
    result.update(
        total_inspected=event_count,
        graded_count=event_count - quality_counters["Ungraded"],
        ungraded_count=quality_counters["Ungraded"],
        graded_rate_percent=round((event_count - quality_counters["Ungraded"]) / event_count * 100, 1) if event_count else None,
        ungraded_rate_percent=round(quality_counters["Ungraded"] / event_count * 100, 1) if event_count else None,
        anatomical_evidence={region: {**counter, "total": event_count,
                                      "rate_percent": round(counter["count"] / event_count * 100, 1) if event_count else None}
                             for region, counter in feature_counts.items()},
        model_support={"model1_detection_percent": result["average_detection_confidence"],
                       "final_weighted_percent": result["average_final_support"],
                       "best_evidence_percent": result["average_best_evidence_support"]},
    )
    if not return_state:
        return result
    saved = {name: value for name, value in locals().items() if name in {
        "quality_counters", "throughput", "confidence_over_time", "grade_confidences", "detection_confidences",
        "processing_times", "decision_latency_values", "deadline_status_counts", "part_quality", "color_trend", "hue_values", "coverage_values", "observed_region_counts",
        "model2_observation_counts", "feature_counts", "utilization", "utilization_records", "ungraded_reasons", "event_count", "automatic_count", "needs_review_count",
        "manual_review_count", "review_queue_count", "body_only_count", "two_region_count", "complete_region_count", "final_supports",
        "best_supports", "performance_values",
    }}
    return result, saved


def _durable_analytics(range_name: str, session_id: str | None, start_date: str | None,
                       end_date: str | None, snapshot: dict[str, object]) -> tuple[dict[str, object], int | None]:
    """Cache a current-session summary until its transactional revision changes."""
    if range_name == "current_session" and session_id is None:
        return _analytics(state.tracking.archive_history(), snapshot), None
    with _analytics_cache_lock:
        revision = inspection_database.event_revision(session_id) if range_name == "current_session" else None
        key = (inspection_database, session_id, revision)
        if range_name == "current_session" and _analytics_cache.get("key") == key:
            return deepcopy(_analytics_cache["value"]), revision
        previous = None
        events = None
        reviews = None
        old_key = _analytics_cache.get("key")
        if range_name == "current_session" and old_key and old_key[:2] == key[:2] and revision > old_key[2]:
            delta = inspection_database.analytics_insertions_since(session_id, _analytics_cache["marker"], _analytics_cache["last_key"])
            if delta is not None and len(delta) == revision - old_key[2]:
                events = delta
                previous = _analytics_cache["state"]
            else:
                changes = inspection_database.analytics_reviews_since(session_id, _analytics_cache["marker"])
                if changes is not None and len(changes) == revision - old_key[2]:
                    reviews = changes
        if reviews is not None:
            result = deepcopy(_analytics_cache["value"])
            summary_state = deepcopy(_analytics_cache["state"])
            summary_state["manual_review_count"] += sum(int(new) - int(old) for old, new, _ in reviews)
            summary_state["review_queue_count"] += sum(
                int(needs_review) * (int(old) - int(new)) for old, new, needs_review in reviews
            )
            result["manual_reviewed"] = summary_state["manual_review_count"]
            result["review_queue_count"] = summary_state["review_queue_count"]
        else:
            if events is None:
                events = inspection_database.iter_events_chronological(
                    session_id=session_id, range_name=range_name, start_date=start_date, end_date=end_date,
                )
            result, summary_state = _analytics(events, snapshot, chronological_input=True, previous=previous, return_state=True)
        if range_name == "current_session" and inspection_database.event_revision(session_id) == revision:
            marker, last_key = inspection_database.analytics_change_marker(session_id)
            if inspection_database.event_revision(session_id) != revision:
                return result, revision
            _analytics_cache.clear()
            _analytics_cache.update(key=key, value=deepcopy(result), state=summary_state, marker=marker, last_key=last_key)
        return result, revision


def _runtime_diagnostics_payload() -> dict[str, object]:
    """Combine camera metrics with bounded, non-sensitive queue health."""

    diagnostics = service.runtime_diagnostics()
    persistence_queue = _event_persistence_snapshot()
    diagnostics["event_persistence_queue"] = persistence_queue
    diagnostics["event_persistence_drained"] = not bool(
        persistence_queue.get("pending") or persistence_queue.get("in_flight") or persistence_queue.get("failed")
    )
    return diagnostics


def _status_payload(*, include_analytics: bool = True) -> dict[str, object]:
    session_before = inspection_sessions.session_id
    version = _session_version
    snapshot = state.snapshot()
    _write_receipts.attach(session_before, snapshot)
    snapshot['supporting_features'] = _feature_settings_snapshot()
    snapshot["surface_damage_evidence"] = service.surface_damage_evidence() if include_analytics else {}
    snapshot["raw_preview_available"] = bool(getattr(getattr(service, "raw_preview", None), "enabled", False))
    snapshot["live_frame_status"] = service.live_frame_status()
    snapshot["operator_paused"] = bool(getattr(service, "operator_paused", False) and snapshot.get("inspection_status") == "running")
    snapshot["camera_configuration"] = {"index": getattr(service, "camera_index", None),
        "name": _selected_camera_name, "mode": getattr(service, "capture_mode", None),
        "orientation": getattr(service, "orientation", 0)}
    snapshot["tracker_backend"] = getattr(model, "tracker_backend", None)
    snapshot["tracker_warning"] = getattr(model, "tracker_warning", None)
    detector_threshold = getattr(model, "confidence_threshold", getattr(model, "confidence", state.confidence_threshold))
    snapshot["detection_confidence_threshold"] = state.confidence_threshold
    snapshot["default_confidence_threshold"] = PART_CONFIDENCE if RUNTIME_MODE == PART_PREVIEW_MODE else FISH_DETECTION_CONFIDENCE
    snapshot["default_quality_confidence_threshold"] = FISH_QUALITY_CONFIDENCE
    if include_analytics:
        current_analytics, _ = _durable_analytics("current_session", inspection_sessions.session_id, None, None, snapshot)
        snapshot["feature_counters"] = current_analytics["feature_counts"]
    snapshot["upload_analysis_available"] = bool((image_analyzer is not None and model.model is not None) or (upload_test_model is not None and upload_test_model.model is not None))
    snapshot["upload_analysis_mode"] = "whole_fish" if image_analyzer is not None and model.model is not None else "part_preview"
    snapshot["upload_analysis_label"] = (
        "Whole-fish image analysis" if image_analyzer is not None and model.model is not None else "Raw part-segmentation test"
    )
    active_model1_id = getattr(model, "active_model_id", None) if getattr(model, "model", None) is not None else None
    snapshot["selected_model1_id"] = _model_registry.get_persisted_model1_id()
    snapshot["active_model1_id"] = active_model1_id
    snapshot["active_model1_name"] = getattr(model, "name", None) if active_model1_id else None
    snapshot["model_info"] = {
        "detector": {
            "name": getattr(model, "name", None) or "Model 1 Fish Detector",
            "checkpoint_sha256_full": getattr(model, "checkpoint_sha256_full", None),
            "model_id": active_model1_id,
            "is_loaded": getattr(model, "model", None) is not None,
            "checkpoint": getattr(model, "weights_path", None).name if getattr(model, "weights_path", None) else None,
            "status": state.model_status,
            "checkpoint_resolved": bool(getattr(model, "weights_path", None)),
            "device": getattr(model, "device", "unresolved"),
            "image_size": getattr(model, "image_size", None),
            "confidence_threshold": detector_threshold,
        },
        "quality": {
            "name": state.segmenter_name or "Quality Model",
            "status": state.segmenter_status,
            "checkpoint_resolved": bool(getattr(quality_model, "weights_path", None)),
            "checkpoint_sha256_full": getattr(quality_model, "checkpoint_sha256_full", None),
            "device": getattr(quality_model, "device", "unresolved"),
            "image_size": getattr(quality_model, "image_size", None),
            "confidence_threshold": getattr(quality_model, "confidence_threshold", None),
            "class_names": list(getattr(quality_model, "class_names", {}).values()),
            "supports_masks": bool(getattr(quality_model, "supports_masks", False)),
            "diagnostics": quality_model.diagnostics() if quality_model is not None else {},
        },
    }
    snapshot["model_info"]["detector"].update({
        "class_names": list(getattr(model, "class_names", ())),
        "supports_masks": bool(getattr(model, "supports_masks", False)),
        "diagnostics": model.diagnostics() if hasattr(model, "diagnostics") else {},
    })
    snapshot["model_info"]["quality"].update({
        "quality_interval": service.quality_interval,
        "roi_padding": service.quality_roi_padding,
        "quality_inference_mode": service.quality_inference_mode,
    })
    if include_analytics:
        snapshot["device_report"] = _device_report()
    if lan_security.diagnostics_allowed():
        snapshot["runtime_diagnostics"] = _runtime_diagnostics_payload()
    else:
        snapshot["runtime_diagnostics"] = {"enabled": False}
    # Retain the old response member for clients on a prior dashboard build.
    snapshot["model_info"]["segmenter"] = snapshot["model_info"]["quality"]
    quality_diagnostics = snapshot["model_info"]["quality"].get("diagnostics", {})
    snapshot["grading_rules"] = quality_diagnostics.get("grading_config", {}) if isinstance(quality_diagnostics, dict) else {}
    overall = getattr(getattr(quality_model, "_grading_engine", None), "supporting_fusion_config", None)
    snapshot["overall_grading_policy"] = overall.snapshot() if overall is not None else None
    snapshot["supporting_calibration_available"] = ({name: bool(record.get("enabled") and record.get("calibration_validated"))
        for name, record in overall.calibrations.items()} if overall is not None else {})
    from src.inference.model_registry import get_model_registry
    registry = get_model_registry()
    loaded_quality = getattr(quality_model, "model", None) is not None
    snapshot["selected_model2_id"] = registry.get_persisted_model2_id()
    active_m2_id = getattr(quality_model, "active_model_id", None) if loaded_quality else None
    active_m2_entry = registry.get_model(active_m2_id)
    snapshot["active_model2_id"] = active_m2_id
    snapshot["active_model2_name"] = ((getattr(quality_model, "active_model_name", None)
        or (active_m2_entry.display_name if active_m2_entry else getattr(quality_model, "name", None)))
        if loaded_quality else None)
    if include_analytics:
        snapshot["available_models"] = [m.to_dict() for m in registry.list_model2_candidates()]
    snapshot["model_info"]["quality"]["model_id"] = active_m2_id
    snapshot["model_info"]["quality"]["model_name"] = snapshot["active_model2_name"]
    snapshot["model_info"]["quality"]["is_loaded"] = bool(
        (getattr(quality_model, "adapter", None) and quality_model.adapter.is_loaded)
        or getattr(quality_model, "model", None) is not None
    )
    snapshot["model_info"]["quality"]["model_error"] = getattr(quality_model, "error", None)
    if include_analytics:
        snapshot["analytics"] = current_analytics
    persistence_queue = _event_persistence_snapshot()
    snapshot["durable_session"] = {
        "session_id": inspection_sessions.session_id,
        "active": inspection_sessions.active,
        "database_ready": True,
        "event_persistence_drained": not bool(
            persistence_queue.get("pending") or persistence_queue.get("in_flight") or persistence_queue.get("failed")
        ),
        "event_persistence_failed": bool(persistence_queue.get("failed")),
        **(inspection_sessions.activity_snapshot() if callable(getattr(inspection_sessions, "activity_snapshot", None)) else {}),
    }
    if not include_analytics:
        # Keep full diagnostics available on demand without retransmitting
        # the same retired identity history on every heartbeat.
        live_runtime = snapshot.get("runtime_diagnostics", {})
        verifier = live_runtime.get("fish_verification")
        if verifier and "recent_terminal_states" in verifier:
            live_runtime["fish_verification"] = {**verifier,
                "recent_terminal_states": verifier["recent_terminal_states"][-3:]}
        snapshot["event_revision"] = inspection_database.event_revision(snapshot["durable_session"]["session_id"])
        compact_status(snapshot)
        # The complete executed configuration is already top-level in
        # grading_rules. Do not ship it three times in the live heartbeat.
        if isinstance(quality_diagnostics, dict):
            snapshot["model_info"]["quality"]["diagnostics"] = {
                k: v for k, v in quality_diagnostics.items() if k != "grading_config"
            }
        if version != _session_version or version % 2 or session_before != inspection_sessions.session_id:
            raise HTTPException(409, "Session is changing. Refresh live status.")
    frame_queue = snapshot.get("runtime_diagnostics", {}).get("frame_queue", {})
    if "dropped_frames" in frame_queue:
        snapshot["system_performance"].update(
            dropped_frames=frame_queue["dropped_frames"],
            dropped_frames_note="Captured frames replaced by newer frames before inference. USB driver losses are unknown.")
    snapshot["session_version"] = version
    return snapshot


app.include_router(operator_api.routes(inspection_database, service))


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


def _integrated_workspace_page(filename: str, current_path: str) -> HTMLResponse:
    destinations = (
        ("/", "Live Inspection"),
        ("/annotations", "Dataset Annotation"),
        ("/capture", "Camera Capture"),
        ("/annotation-workspace", "Research Annotation"),
    )
    links = "".join(f'<a href="{path}">{label}</a>' for path, label in destinations if path != current_path)
    navigation = f'<nav class="workspace-links" aria-label="Other workspaces">{links}</nav>'
    page = (FRONTEND_DIR / filename).read_text(encoding="utf-8")
    return HTMLResponse(page.replace("<!-- integrated-workspace-links -->", navigation, 1),
                        headers={"Cache-Control": "no-store"})


@app.get("/annotations", include_in_schema=False)
def annotation_workspace() -> HTMLResponse:
    return _integrated_workspace_page("annotations.html", "/annotations")


@app.get("/capture", include_in_schema=False)
def capture_page() -> HTMLResponse:
    return _integrated_workspace_page("capture-only.html", "/capture")


@app.get("/annotation-workspace", include_in_schema=False)
def dataset_annotation_page() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "annotation-workspace.html", headers={"Cache-Control": "no-store"})


@app.post("/api/status/displayed")
def displayed_verdict(session_id: str, track_id: int, grade: str):
    if (session_id == inspection_sessions.session_id and state.tracking.is_counted(track_id)
            and _write_receipts.displayed(session_id, track_id, grade)):
        live_audit.emit(session_id, "display_acknowledged", identity=track_id, grade=grade)
    return Response(status_code=204)


@app.get("/api/status")
def get_status() -> dict[str, object]:
    return _status_payload()


@app.get("/api/status/live")
def live_status_response() -> Response:
    from fastapi.responses import JSONResponse
    payload = get_live_status()
    started = monotonic()
    response = JSONResponse(payload, headers={"Cache-Control": "no-store"})
    if isinstance(service, CameraInspectionService):
        service._runtime_metrics.record_latency("api_serialization", monotonic() - started)
    return response


def get_live_status() -> dict[str, object]:
    """Small polling response; durable analytics is fetched separately."""
    return _status_payload(include_analytics=False)


@app.get("/api/debug/live.json")
def diagnostic_export():
    if not lan_security.diagnostics_allowed():
        raise HTTPException(403, "Diagnostics are restricted.")
    status = _status_payload(include_analytics=False)
    session = status["durable_session"]["session_id"]
    models = {role: {key: status["model_info"][role].get(key)
                     for key in ("name", "status", "image_size", "device", "checkpoint_sha256_full")}
              for role in ("detector", "quality")}
    return Response(json.dumps({"session_id": session, "tracker": status["tracker_backend"],
        "warning": status["tracker_warning"], "runtime": status["runtime_diagnostics"],
        "models": models, **{key: status.get(key) for key in ("session_version", "inspection_status",
        "camera_status", "counters", "quality_counters", "active_fish_count", "system_performance")},
        **live_audit.snapshot(session)}, default=str), media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=live-diagnostics.json", "Cache-Control": "no-store"})


@app.get("/api/models")
def list_available_models() -> dict[str, object]:
    """Return all models in the central registry with their verified tasks and availability."""
    from src.inference.model_registry import get_model_registry

    registry = get_model_registry()
    active_m1_id = getattr(model, "active_model_id", None) if getattr(model, "model", None) is not None else None
    active_m2_id = getattr(quality_model, "active_model_id", None) if getattr(quality_model, "model", None) is not None else None
    models_list = []
    allowed_model2_ids = {entry.id for entry in registry.list_model2_candidates()}
    for entry in registry.list_models():
        if entry.role == "model2_part_quality" and entry.id not in allowed_model2_ids:
            continue
        if entry.role == "part_preview":
            continue
        item = entry.to_dict()
        is_detector = entry.role == "model1_fish_detector"
        selection_error = _model_selection_lock_reason(is_detector)
        compatible, reason = registry.validate_compatibility(
            entry.id, "model1_whole_fish_detection" if is_detector else "model2_grading",
        )
        if not compatible or entry.availability != "available":
            selection_error = reason or entry.incompatibility_reason or "Checkpoint is unavailable for this workflow."
        else:
            try:
                checkpoint = registry.resolve_checkpoint_path(entry)
                if entry.size_bytes and checkpoint.stat().st_size != entry.size_bytes:
                    raise ValueError("Checkpoint size differs from the registry.")
            except (OSError, ValueError):
                item["availability"] = "unavailable"
                selection_error = "The registered checkpoint is missing or incomplete."
        item["selectable"] = selection_error is None
        item["selection_error"] = selection_error
        item["is_active"] = bool(
            (is_detector and entry.id == active_m1_id)
            or (entry.role in {"model2_part_quality", "part_preview"} and entry.id == active_m2_id)
        )
        item["is_loaded"] = bool(
            item["is_active"]
            and (
                (entry.role == "model1_fish_detector" and getattr(model, "model", None) is not None)
                or (
                    entry.role in {"model2_part_quality", "part_preview"}
                    and quality_model is not None
                    and (
                        (getattr(quality_model, "adapter", None) and quality_model.adapter.is_loaded)
                        or getattr(quality_model, "model", None) is not None
                    )
                )
            )
        )
        models_list.append(item)
    return {
        "models": models_list,
        "selected_model1_id": registry.get_persisted_model1_id(),
        "selected_model2_id": registry.get_persisted_model2_id(),
        "active_model1_id": active_m1_id,
        "default_model1_id": registry.get_default_model1_id(),
        "active_model2_id": active_m2_id,
        "default_model2_id": registry.get_default_model2_id(),
    }


def _model_selection_lock_reason(is_detector: bool) -> str | None:
    if RUNTIME_MODE == PART_PREVIEW_MODE:
        return "Inspection checkpoint selection is unavailable in part-preview mode."
    if is_detector and _DETECTOR_PATH_OVERRIDE:
        return "Model 1 is set by FISH_DETECTOR_MODEL_PATH."
    if not is_detector and _QUALITY_PATH_OVERRIDE:
        return "Model 2 is set by the quality model path environment override."
    return None


@app.post("/api/models/select")
async def select_model(request: Request) -> dict[str, object]:
    """Switch one inspection stage to a compatible registered checkpoint."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body.")

    model_id = body.get("model_id") if isinstance(body, dict) else None
    if not model_id or not isinstance(model_id, str):
        raise HTTPException(status_code=400, detail="'model_id' string is required.")

    from src.inference.model_registry import get_model_registry

    registry = get_model_registry()
    entry = registry.get_model(model_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Model ID '{model_id}' was not found in the registry.")
    is_detector = getattr(entry, "role", None) == "model1_fish_detector"
    if not is_detector and not registry.is_allowed_model2(model_id):
        raise HTTPException(status_code=403, detail="Only the approved Model 2 checkpoints may be selected.")

    compatible, reason = registry.validate_compatibility(
        model_id, "model1_whole_fish_detection" if is_detector else "model2_grading",
    )
    if not compatible:
        raise HTTPException(
            status_code=400,
            detail=reason or f"Model '{model_id}' cannot be used for this inspection stage.",
        )

    if lock_reason := _model_selection_lock_reason(is_detector):
        raise HTTPException(status_code=409, detail=lock_reason)
    if not is_detector and quality_model is None:
        raise HTTPException(status_code=500, detail="Model 2 quality model service is not initialized.")

    with _model_change_lock:
        _require_inspection_stopped_for_model_change()
        if is_detector:
            return _select_model1_locked(entry, registry)
        return _select_model_locked(model_id)


def _select_model1_locked(entry: ModelEntry, registry) -> dict[str, object]:
    global model

    if getattr(model, "active_model_id", None) == entry.id and model.model is not None:
        return {"success": True, "checkpoint": str(model.weights_path), **_status_payload()}
    if inspection_sessions.active:
        raise HTTPException(status_code=409, detail="Stop and close the current session before changing the model.")
    with _processing_guard():
        try:
            path = registry.resolve_checkpoint_path(entry)
            if not entry.sha256:
                raise ModelRegistryError("A SHA-256 is required to select a Model 1 checkpoint.")
            replacement = _make_fish_detector(path, entry, state.confidence_threshold)
            if not replacement.load():
                raise ModelRegistryError(replacement.error or "Unable to load Model 1.")
            registry.persist_model1_selection(entry.id)
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Model 1 switch failed: {exc}") from exc
        model = replacement
        service.model = replacement
        image_analyzer.detector = replacement
        state.set_model("ready", model.name, str(path), f"Model ready on {model.device}.")
        state.mark_tracker_ready()
    return {"success": True, "checkpoint": str(path), **_status_payload()}


def _select_model_locked(model_id: str) -> dict[str, object]:
    if quality_model.active_model_id == model_id and quality_model.model is not None:
        return {
            "success": True,
            "active_model2_id": quality_model.active_model_id,
            "active_model2_name": quality_model.name,
            "checkpoint": str(quality_model.weights_path),
            **_status_payload(),
        }
    if inspection_sessions.active:
        raise HTTPException(status_code=409, detail="Stop and close the current session before changing the model.")
    try:
        with _processing_guard():
            quality_model.switch_model(model_id)
            state.set_segmenter(
                "ready",
                quality_model.name,
                str(quality_model.weights_path),
                f"Quality Model '{quality_model.name}' ready on {quality_model.device}.",
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Model switch failed: {exc}") from exc

    return {
        "success": True,
        "active_model2_id": quality_model.active_model_id,
        "active_model2_name": quality_model.name,
        "checkpoint": str(quality_model.weights_path),
        **_status_payload(),
    }


def _require_inspection_stopped_for_model_change() -> None:
    if state.snapshot()["inspection_status"] in {"starting", "running", "stopping"} or service.has_live_worker():
        raise HTTPException(
            status_code=409,
            detail="Stop inspection before switching the active model; active fish must not mix models.",
        )


@app.post("/api/inspection/start")
def start_inspection(details: operator_api.SessionDetails | None = None) -> dict[str, object]:
    global _session_version, _prepared_session
    with _model_change_lock:
        if service.has_live_worker():
            return {"started": False, **get_live_status()}
        persistence = _event_persistence_dispatcher_for_submit().snapshot()
        if persistence["failed"]:
            raise HTTPException(status_code=503, detail=_event_persistence_problem("inspection start", dict(persistence)))
        if not persistence["accepting"] or not persistence["worker_alive"]:
            raise HTTPException(status_code=409, detail=_event_persistence_problem("inspection start", dict(persistence)))
        # A worker that exited unexpectedly can leave its session open.
        prepared = inspection_sessions.active and _prepared_session == inspection_sessions.session_id
        if inspection_sessions.active and not prepared:
            if not _close_durable_session("inspection restart", timeout=EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS):
                raise HTTPException(
                    status_code=503,
                    detail=_event_persistence_problem("inspection restart", _event_persistence_snapshot()),
                )
        _release_test()
        _check_camera()
        if not service.prepare_models():
            return {"started": False, **get_live_status()}
        _session_version += 1
        try:
            metadata = _session_metadata()
            service.session_id = inspection_sessions.start(metadata)
            if details is not None:
                inspection_database.save_operator(service.session_id, details.model_dump())
            if prepared:
                inspection_database.activate_empty_session(service.session_id, metadata)
            elif isinstance(service, CameraInspectionService):
                service.reset_session()
            _prepared_session = None
        finally:
            _session_version += 1
        try:
            started = service.start()
            if started:
                live_audit.emit(service.session_id, "start", tracker=getattr(model, "tracker_backend", None),
                                model2=getattr(quality_model, "active_model_id", None))
        except Exception:
            if service.has_live_worker():
                try:
                    service.stop()
                except Exception:
                    LOGGER.exception("Could not stop worker after inspection startup failed")
            if not service.has_live_worker():
                _close_durable_session("failed inspection startup", timeout=EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS)
            raise
        if not started and not service.has_live_worker():
            _close_durable_session("cancelled inspection startup", timeout=EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS)
        return {"started": started, **get_live_status()}


@app.post("/api/inspection/stop")
def stop_inspection() -> dict[str, object]:
    with _model_change_lock:
        service.stop()
        if inspection_sessions.active and not service.has_live_worker():
            _close_durable_session("inspection stop", timeout=EVENT_PERSISTENCE_DRAIN_TIMEOUT_SECONDS)
        persistence = _event_persistence_snapshot()
        stopped = not service.has_live_worker() and not inspection_sessions.active and not bool(
            persistence.get("pending") or persistence.get("in_flight") or persistence.get("failed")
        )
        return {"stopped": stopped, **get_live_status()}


@app.get("/api/camera/settings")
def get_camera_settings() -> dict[str, object]:
    """Return physical-camera readbacks from the shared capture owner."""

    return service.camera_status()


@app.get("/api/camera/capabilities")
def get_camera_capabilities() -> dict[str, object]:
    status = service.camera_status()
    capabilities = status.get("capabilities")
    return capabilities if isinstance(capabilities, dict) else {"available": False, "reason": "Camera capabilities are unavailable.", "properties": {}}


camera_test = operator_camera.CameraTest()
_camera_catalog = {}
_selected_camera_name = None


def _release_test():
    try:
        camera_test.close()
    except TimeoutError as exc:
        raise HTTPException(409, str(exc)) from None


@app.get("/api/camera/devices")
def get_camera_devices() -> dict[str, object]:
    global _camera_catalog
    with _model_change_lock:
        if service.has_live_worker() or camera_test.active:
            if _camera_catalog:
                return {**_camera_catalog, "active": True, "configured_camera_index": service.camera_index}
        _camera_catalog = operator_camera.discover(service, modes=not service.has_live_worker())
        return _camera_catalog


def _check_camera():
    if not _selected_camera_name or not service.named_backend:
        return
    devices = operator_camera.discover(service, modes=False)["devices"]
    if not any(d["index"] == service.camera_index and d["name"] == _selected_camera_name for d in devices):
        raise HTTPException(409, "Camera list changed. Refresh and select the camera again.")


@app.post("/api/camera/select")
async def select_camera_device(request: Request) -> dict[str, object]:
    return await run_in_threadpool(_select_camera, await _camera_payload(request))


def _select_camera(payload):
    global _selected_camera_name
    if set(payload) - {"device_index", "mode", "orientation", "name"}:
        raise HTTPException(422, "Unexpected camera setting.")
    index = payload.get("device_index")
    angle = payload.get("orientation", 0)
    mode = payload.get("mode")
    if type(index) is not int or type(angle) is not int or angle not in (0, 90, 180, 270):
        raise HTTPException(422, "Choose a camera and a supported orientation.")
    with _model_change_lock:
        if service.has_live_worker():
            raise HTTPException(409, "Stop the current inspection before switching cameras or capture settings.")
        _release_test()
        catalog = _camera_catalog or get_camera_devices()
        device = next((d for d in catalog["devices"] if d["index"] == index), None)
        if not device or payload.get("name", device["name"]) != device["name"]:
            raise HTTPException(409, "Camera unavailable. Refresh the camera list.")
        if mode is not None and mode not in device.get("modes", []):
            raise HTTPException(422, "Unsupported resolution or frame rate.")
        changed = (service.camera_index, service.capture_mode, service.orientation) != (index, mode, angle)
        service.set_camera_index(index)
        service.capture_mode = mode
        service.orientation = angle
        service.named_backend = catalog.get("backend")
        _selected_camera_name = device["name"]
        _persist_camera_index(index)
        return {"success": True, "changed": changed, "device_index": index, "restarted": False,
                "camera": service.camera_status()}


@app.post("/api/camera/test")
def test_camera_preview():
    with _model_change_lock:
        if service.has_live_worker():
            raise HTTPException(409, "Stop inspection before starting a camera test.")
        _release_test()
        _check_camera()
        camera_test.start(service)
        return {"testing": True}


@app.get("/api/camera/test/frame")
def camera_test_frame():
    if camera_test.error:
        raise HTTPException(409, camera_test.error)
    if not camera_test.active:
        raise HTTPException(409, "Preview ended. Reconnect to test again.")
    camera_test.touched = monotonic()
    frame = camera_test.frame
    return Response(frame, status_code=200 if frame else 204, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.post("/api/camera/test/stop")
def stop_camera_preview():
    with _model_change_lock:
        _release_test()
    return {"testing": False}


@app.post("/api/inspection/pause")
def pause_inspection():
    return _pause_or_resume("pause")


@app.post("/api/inspection/resume")
def resume_inspection():
    return _pause_or_resume("resume")


def _pause_or_resume(action: str):
    with _model_change_lock, service._processing_lock:
        if state.inspection_status != "running" or not service.has_live_worker():
            raise HTTPException(409, "Start inspection first.")
        paused = action == "pause"
        if service.operator_paused != paused:
            service.operator_paused = paused
            # Preserve the tracker and its counted identities. Drop queued and
            # already-dequeued frames from the suspended interval on resume.
            service._latest_frames.clear()
            if not paused:
                service.resume_after = monotonic()
            inspection_sessions.observe_activity(not paused, force=True)
            live_audit.emit(service.session_id, action)
    return get_live_status()



async def _camera_payload(request: Request) -> dict[str, object]:
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Camera settings must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Camera settings must be a JSON object.")
    return payload


def _record_camera_policy_change(result: dict[str, object]) -> str | None:
    """Prevent one fish from spanning physical-camera acquisition settings."""

    entries = result.get("results")
    changed = bool(result["changed"]) if "changed" in result else bool(result.get("success")) or (
        isinstance(entries, dict)
        and any(isinstance(value, dict) and value.get("success") is True for value in entries.values())
    )
    if not changed:
        return None
    # One lock boundary prevents a just-finished frame from enqueueing an old
    # policy record between clearing transient evidence and rotating sessions.
    with _model_change_lock, _processing_guard():
        try:
            service.reset_active_policy_evidence()
            if not inspection_sessions.active:
                return None
            session = _rotate_durable_session_locked()
            if isinstance(service, CameraInspectionService):
                service.session_id = session
            return session
        except Exception as exc:
            # The physical setting has already changed. Continuing to process
            # with the old session metadata would mix acquisition policies, so
            # stop safely and leave the durable session open for recovery.
            detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
            message = f"Camera policy changed but durable session rotation did not complete: {detail}"
            LOGGER.error(message)
            request_stop = getattr(service, "request_stop_after_current_frame", None)
            if callable(request_stop):
                request_stop(message)
            else:
                state.mark_error(message)
            raise


@app.post("/api/camera/settings")
async def update_camera_settings(request: Request) -> dict[str, object]:
    """Apply only supported hardware settings and return their actual readback."""

    payload = await _camera_payload(request)
    try:
        allowed_keys = {item.key for item in CAMERA_PROPERTIES} | {"calibration_mode"}
        unknown_keys = sorted(str(key) for key in set(payload) - allowed_keys)
        if unknown_keys:
            raise HTTPException(status_code=422, detail=f"Unsupported camera setting(s): {', '.join(unknown_keys)}.")
        calibration_supplied = "calibration_mode" in payload
        calibration = payload.pop("calibration_mode", None)
        values = {item.key: payload[item.key] for item in CAMERA_PROPERTIES if item.key in payload}
        if calibration_supplied and not isinstance(calibration, bool):
            raise HTTPException(status_code=422, detail="calibration_mode must be true or false.")
        if calibration_supplied and values:
            raise HTTPException(status_code=422, detail="Change calibration mode separately from physical camera controls.")
        if calibration is not None:
            service.set_calibration_mode(calibration)
        if not values:
            status = service.camera_status()
            return {"success": True, "requested": {}, "actual": status.get("actual", {}), "camera": status}
        # Freeze frame callbacks across both the physical adjustment and its
        # durable policy boundary; no fish can straddle the two configurations.
        with _model_change_lock, _processing_guard():
            result = service.update_camera_settings(values)
            session_id = _record_camera_policy_change(result)
        return {**result, "policy_session_id": session_id, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/exposure")
async def update_camera_exposure(request: Request) -> dict[str, object]:
    """Set live EV without restarting capture or enhancing grading inputs."""

    payload = await _camera_payload(request)
    unknown = sorted(str(key) for key in set(payload) - {"mode", "ev", "reset"})
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unsupported exposure setting(s): {', '.join(unknown)}.")
    if not payload:
        raise HTTPException(status_code=422, detail="Provide an exposure mode, EV, or reset request.")
    if "reset" in payload and (payload["reset"] is not True or len(payload) != 1):
        raise HTTPException(status_code=422, detail="Send reset: true separately from mode and EV.")
    if "mode" in payload and payload["mode"] not in ("auto", "manual"):
        raise HTTPException(status_code=422, detail="Exposure mode must be 'auto' or 'manual'.")
    if "ev" in payload:
        ev = payload["ev"]
        if isinstance(ev, bool) or not isinstance(ev, (int, float)) or not -2.0 <= ev <= 2.0:
            raise HTTPException(status_code=422, detail="EV must be a finite number between -2.0 and +2.0.")
    try:
        with _model_change_lock, _processing_guard():
            result = service.update_camera_exposure(payload)
            session_id = _record_camera_policy_change(result) if result.get("changed") else None
        return {**result, "policy_session_id": session_id, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/reset")
def reset_camera_settings() -> dict[str, object]:
    try:
        with _model_change_lock, _processing_guard():
            result = service.reset_camera_settings()
            session_id = _record_camera_policy_change(result)
        return {**result, "policy_session_id": session_id, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/profile/save")
def save_camera_profile() -> dict[str, object]:
    try:
        result = service.save_camera_profile()
        return {**result, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/reference")
async def record_camera_reference(request: Request) -> dict[str, object]:
    """Record calibration-only reference-scene statistics for a future study."""

    payload = await _camera_payload(request)
    unknown_keys = sorted(str(key) for key in set(payload) - {"scene_type", "note"})
    if unknown_keys:
        raise HTTPException(status_code=422, detail=f"Unsupported reference field(s): {', '.join(unknown_keys)}.")
    try:
        result = service.record_camera_reference(payload.get("scene_type"), payload.get("note"))
        return {**result, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/profile/confirm")
async def confirm_camera_profile(request: Request) -> dict[str, object]:
    """Persist operator confirmation and physical setup metadata explicitly."""

    payload = await _camera_payload(request)
    allowed = {"operator_confirmed", "operator_name", "installation"}
    unknown_keys = sorted(str(key) for key in set(payload) - allowed)
    if unknown_keys:
        raise HTTPException(status_code=422, detail=f"Unsupported profile-confirmation field(s): {', '.join(unknown_keys)}.")
    installation = payload.get("installation")
    if installation is not None and not isinstance(installation, dict):
        raise HTTPException(status_code=422, detail="installation must be a JSON object.")
    try:
        result = service.confirm_camera_profile(
            operator_confirmed=payload.get("operator_confirmed"),
            operator_name=payload.get("operator_name"),
            installation=installation,
        )
        return {**result, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/profile/load")
def load_camera_profile() -> dict[str, object]:
    try:
        with _model_change_lock, _processing_guard():
            result = service.load_camera_profile()
            session_id = _record_camera_policy_change(result)
        return {**result, "policy_session_id": session_id, "camera": service.camera_status()}
    except CameraControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@app.post("/api/camera/lock")
async def lock_camera_settings(request: Request) -> dict[str, object]:
    payload = await _camera_payload(request)
    try:
        status = service.lock_camera_settings(payload.get("locked"))
        return {"success": True, "locked": status.get("locked"), "camera": status}
    except CameraControlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.post("/api/session/reset")
def reset_session() -> dict[str, object]:
    global _session_version, _prepared_session
    with _model_change_lock, service._processing_lock:
        if state.inspection_status == "stopping":
            raise HTTPException(409, "Wait for the camera to finish stopping.")
        _session_version += 1
        try:
            if isinstance(service, CameraInspectionService):
                service.drain_session_evidence()
            service.session_id = _rotate_durable_session_locked()
            service.reset_session()
            _prepared_session = service.session_id if state.inspection_status in {"stopped", "errored"} else None
            live_audit.emit(service.session_id, "reset")
        finally:
            _session_version += 1
    return {"reset": True, **get_live_status()}


@app.get("/api/history")
def get_history(
    page: int = 1,
    page_size: int = 25,
    range_name: str = "current_session",
    session_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    search: str | None = None,
    grade: str | None = None,
    feature: str | None = None,
    min_confidence: float | None = None,
    verdict: str | None = None,
    track_id: int | None = None,
    reason_code: str | None = None,
    evidence_region: str | None = None,
    timezone: str | None = None,
    compact: bool = False,
    model_pair: str | None = None, source: str | None = None, defect: str | None = None,
    review: str | None = None, oldest: bool = False, records_only: bool = False,
) -> dict[str, object]:
    """Paginate durable inspection records, optionally scoped to one session."""

    if page < 1 or not 1 <= page_size <= 100:
        raise HTTPException(status_code=422, detail="page must be positive and page_size must be between 1 and 100.")
    if min_confidence is not None and not 0 <= min_confidence <= 100:
        raise HTTPException(status_code=422, detail="min_confidence must be between 0 and 100.")
    requested_session = session_id or (inspection_sessions.session_id if range_name == "current_session" else None)
    if range_name != "current_session" or requested_session is not None:
        try:
            items, total = inspection_database.events_page(
                session_id=requested_session, range_name=range_name, start_date=start_date, end_date=end_date,
                page=page, page_size=page_size, search=search, grade=grade, feature=feature,
                min_confidence=min_confidence,
                verdict=verdict, track_id=track_id, reason_code=reason_code, evidence_region=evidence_region,
                timezone_name=timezone, model_pair=model_pair, source=source, defect=defect, review=review, oldest=oldest,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if compact or records_only:
            return {"items": [live_record(row) for row in items] if compact else items, "total": total, "page": page,
                    "session_id": requested_session, "total_pages": max(1, (total + page_size - 1) // page_size)}
        snapshot = state.snapshot()
        return {
            "items": items, "total": total, "page": page, "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
            "latest_event": snapshot["latest_event"], "recent_history": snapshot["recent_history"],
            "range": range_name, "session_id": requested_session, "sessions": inspection_database.sessions(),
        }
    try:
        events = _durable_events(
            range_name=range_name,
            session_id=session_id,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if search:
        needle = search.casefold().replace("fish", "").replace("#", "").strip()
        events = [event for event in events if needle in str(event.get("fish_number") or "").casefold()]
    if track_id is not None:
        events = [event for event in events if event.get("track_id") == track_id]
    if verdict and verdict.casefold() != "all":
        events = [event for event in events if str((event.get("analysis") or {}).get("verdict_status") or "UNAVAILABLE").upper() == verdict.upper()]
    if reason_code:
        def matches_reason(event):
            analysis = event.get("analysis") or {}
            codes = analysis.get("reason_codes") or []
            return (not codes and not analysis.get("verdict_reason_code")) if reason_code == "Not recorded" else (reason_code in codes or reason_code == analysis.get("verdict_reason_code"))
        events = [event for event in events if matches_reason(event)]
    if grade and grade.casefold() not in {"all", ""}:
        events = [event for event in events if ((event.get("quality") in {"Class A", "Class B", "Class C", "Rejected"})
                  if grade.casefold() == "graded" else (event.get("quality") in {"Class A", "Class B", "Class C"})
                  if grade.casefold() == "accepted" else (event.get("quality") or "Ungraded").casefold() == grade.casefold())]
    if evidence_region:
        events = [event for event in events if any(region.casefold() == evidence_region.casefold()
                  and isinstance(part, dict) and part.get("present") is True
                  for region, part in ((event.get("analysis") or {}).get("part_results") or {}).items())]
    if feature and feature.casefold() not in {"all", ""}:
        events = [
            event for event in events
            if any(isinstance(part, dict) and str(part.get("region", "")).casefold() == feature.casefold() for part in (event.get("parts") or []))
        ]
    if min_confidence is not None:
        if not 0 <= min_confidence <= 100:
            raise HTTPException(status_code=422, detail="min_confidence must be between 0 and 100.")
        def weighted_support(event: dict[str, object]) -> float:
            analysis = event.get("analysis")
            if isinstance(analysis, dict):
                for key in ("final_score", "provisional_score", "best_evidence_score"):
                    try:
                        value = analysis.get(key)
                        if value is not None:
                            return float(value)
                    except (TypeError, ValueError):
                        continue
            try:
                return float(event.get("quality_confidence") or 0)
            except (TypeError, ValueError):
                return 0.0
        events = [
            event
            for event in events
            if weighted_support(event) * 100 >= min_confidence
        ]
    total = len(events)
    start = (page - 1) * page_size
    snapshot = state.snapshot()
    return {
        "items": events[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "latest_event": snapshot["latest_event"],
        "recent_history": snapshot["recent_history"],
        "range": range_name,
        "session_id": session_id or (inspection_sessions.session_id if range_name == "current_session" else None),
        "sessions": inspection_database.sessions(),
    }


@app.get("/api/sessions")
def get_sessions(limit: int = 100, page: int = 1, page_size: int | None = None,
                 search: str | None = None, start_date: str | None = None,
                 end_date: str | None = None, session_id: str | None = None,
                 timezone: str | None = None, include_fish_counts: bool = False) -> dict[str, object]:
    """Expose durable session snapshots for history and export selectors."""

    if not 1 <= limit <= 1000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 1000.")
    size = page_size if page_size is not None else limit
    if page < 1 or not 1 <= size <= 1000:
        raise HTTPException(status_code=422, detail="page must be positive and page_size must be between 1 and 1000.")
    try:
        items, total = inspection_database.sessions_page(page=page, page_size=size, search=search,
                                                         start_date=start_date, end_date=end_date, session_id=session_id,
                                                         timezone_name=timezone, include_fish_counts=include_fish_counts)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return {
        "items": items, "total": total, "page": page, "page_size": size,
        "total_pages": max(1, (total + size - 1) // size),
        "accumulated_active_seconds": inspection_database.accumulated_active_seconds(),
        "current_session_id": inspection_sessions.session_id,
        "active": inspection_sessions.active,
    }


def _canonical_manual_grade(value: object) -> str | None:
    """Accept compact operator choices while persisting the canonical labels."""

    if value is None:
        return None
    text = str(value).strip()
    aliases = {
        "a": "Class A", "class a": "Class A",
        "b": "Class B", "class b": "Class B",
        "c": "Class C", "class c": "Class C",
        "rejected": "Rejected",
    }
    if text.casefold() not in aliases:
        raise ValueError("manual_grade must be A, B, C, Rejected, or null to clear the review.")
    return aliases[text.casefold()]


@app.get("/api/reviews")
def get_review_queue(include_reviewed: bool = False, session_id: str | None = None) -> dict[str, object]:
    """List durable AI results that remain Ungraded / Needs Review."""

    if session_id is not None and (not session_id.strip() or inspection_database.session(session_id) is None):
        raise HTTPException(status_code=404, detail="Inspection session not found.")
    items = []
    for event in _durable_events(session_id=session_id):
        analysis = event.get("analysis")
        needs_review = requires_human_review(analysis)
        if needs_review and (include_reviewed or not event.get("manual_override")):
            items.append(event)
    return {"items": items, "total": len(items), "include_reviewed": include_reviewed,
            "session_id": session_id or inspection_sessions.session_id}


@app.post("/api/reviews/{track_id}")
async def review_fish(track_id: int, request: Request) -> dict[str, object]:
    """Record a manual final grade while retaining the original AI evidence."""

    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Review settings must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Review settings must be a JSON object.")
    if "manual_grade" not in payload:
        raise HTTPException(status_code=422, detail="manual_grade is required; use null to clear a review.")
    requested_session = payload.get("session_id")
    if "session_id" in payload and (not isinstance(requested_session, str) or not requested_session.strip()):
        raise HTTPException(status_code=422, detail="session_id must be a non-empty string when supplied.")
    reviewer = payload.get("reviewer")
    if reviewer is not None and (not isinstance(reviewer, str) or len(reviewer.strip()) > 120):
        raise HTTPException(status_code=422, detail="reviewer must be a string of at most 120 characters.")
    reviewer = reviewer.strip() or None if isinstance(reviewer, str) else None
    # SQLite writes and the queue refresh can wait on large evidence records.
    # Keep the ASGI loop available for health and camera requests.
    return await run_in_threadpool(_save_operator_review, track_id, requested_session, payload["manual_grade"], reviewer)


def _save_operator_review(track_id: int, requested_session: str | None, value: object,
                          reviewer: str | None) -> dict[str, object]:
    try:
        manual_grade = _canonical_manual_grade(value)
        with _model_change_lock, service._processing_lock:
            _require_drained_event_persistence("manual review")
            current_session = inspection_sessions.session_id
            session_id = requested_session or current_session
            if session_id is not None:
                if inspection_database.session(session_id) is None:
                    raise HTTPException(status_code=404, detail="Inspection session not found.")
                item = inspection_database.apply_manual_review(session_id, track_id, manual_grade, reviewer=reviewer)
                if item is None:
                    raise KeyError(track_id)
                if session_id == current_session:
                    try:
                        state.tracking.apply_manual_review(track_id, manual_grade, reviewer=reviewer,
                                                           review_timestamp=item.get("review_timestamp"), notify=False)
                    except KeyError:
                        pass
            else:
                item = state.tracking.apply_manual_review(track_id, manual_grade, reviewer=reviewer)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Track {track_id} is not in the selected session.") from None
    review_queue_count = len(get_review_queue(session_id=session_id).get("items", []))
    return {"updated": True, "item": item, "review_queue_count": review_queue_count}


@app.get("/api/sessions/{session_id}/reviews/{track_id}/audit")
def get_review_audit(session_id: str, track_id: int) -> dict[str, object]:
    if inspection_database.session(session_id) is None or not inspection_database.event_exists(session_id, track_id):
        raise HTTPException(status_code=404, detail="Inspection session or fish not found.")
    items = inspection_database.review_audit(session_id, track_id)
    return {"session_id": session_id, "track_id": track_id, "items": items}


def _structural_review_event(track_id: int) -> dict[str, object]:
    for event in _durable_events():
        if event.get("track_id") == track_id:
            return event
    raise HTTPException(status_code=404, detail=f"Track {track_id} is not in the current durable session.")


@app.get("/api/reviews/{track_id}/structure")
def get_structural_review(track_id: int) -> dict[str, object]:
    event = _structural_review_event(track_id)
    analysis = event.get("analysis") if isinstance(event.get("analysis"), dict) else {}
    return {"track_id": track_id, "structural_evidence": analysis.get("structural_evidence", summarize_structural_evidence([]))}


@app.post("/api/reviews/{track_id}/structure")
async def add_structural_review(track_id: int, request: Request) -> dict[str, object]:
    """Append a reported observation without changing the AI or manual grade."""
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Structural review must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Structural review must be a JSON object.")
    try:
        source = payload.get("source", "unverified")
        if not isinstance(source, str) or source not in {"expert_review", "unverified"}:
            raise ValueError("Manual review cannot certify a verified-detector source.")
        value = dict(payload)
        if value.get("observed_at") is None:
            value["observed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        observation = StructuralEvidence.from_mapping(value)
        # Serialize the read-modify-write with live event persistence, manual
        # review and session rotation. Otherwise an old event snapshot can
        # overwrite a newer verdict or the structural record can disappear.
        with _model_change_lock, service._processing_lock:
            _require_drained_event_persistence("structural review")
            event = _structural_review_event(track_id)
            analysis = dict(event.get("analysis")) if isinstance(event.get("analysis"), dict) else {}
            existing = analysis.get("structural_evidence")
            old_records = existing.get("records", []) if isinstance(existing, dict) else []
            if not isinstance(old_records, list) or not all(isinstance(item, dict) for item in old_records):
                raise ValueError("Stored structural evidence is invalid; manual review is required.")
            records = [StructuralEvidence.from_mapping(item) for item in old_records]
            summary = summarize_structural_evidence([*records, observation])
            analysis["structural_evidence"] = summary
            updated = {**event, "analysis": analysis}
            session_id = inspection_sessions.session_id
            if session_id:
                inspection_database.upsert_event(session_id, updated)
            state.tracking.update_event_analysis(track_id, {"structural_evidence": summary})
        return {"updated": True, "track_id": track_id, "structural_evidence": summary}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/analytics/sync")
def get_analytics_sync(cursor: str | None = None, range_name: str = "all", session_id: str | None = None,
                       start_date: str | None = None, end_date: str | None = None,
                       grade: str | None = None, granularity: str = "live", timezone: str = DEFAULT_TIMEZONE,
                       latest_limit: int = 15, model_pair: str | None = None, source: str | None = None) -> dict[str, object]:
    """Only committed, finalized records; unchanged polls never enumerate history."""
    current = inspection_sessions.session_id
    requested = session_id or (current if range_name == "current_session" else None)
    snapshot = None
    def legacy_builder(events, previous):
        nonlocal snapshot
        if snapshot is None:
            snapshot = state.snapshot()
        return _analytics(events, snapshot, chronological_input=True, previous=previous, return_state=True)
    try:
        result = inspection_database.analytics_sync(
            cursor=cursor, range_name=range_name, session_id=requested, start_date=start_date,
            end_date=end_date, grade=grade, granularity=granularity, timezone_name=timezone,
            current_session_id=current, latest_limit=latest_limit, legacy_builder=legacy_builder, model_pair=model_pair, source=source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result["session_active"] = inspection_sessions.active
    return result


@app.get("/api/analytics")
def get_analytics(
    range_name: str = "current_session",
    session_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    granularity: str = "day",
) -> dict[str, object]:
    snapshot = state.snapshot()
    requested_session = session_id or (inspection_sessions.session_id if range_name == "current_session" else None)
    try:
        dashboard = inspection_database.dashboard_analytics(
            range_name=range_name, session_id=requested_session, start_date=start_date,
            end_date=end_date, granularity=granularity,
        )
        requested_session = dashboard["scope"]["session_id"]
        analytics, revision = _durable_analytics("all" if range_name == "latest" else range_name, requested_session, start_date, end_date, snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if range_name == "current_session" and session_id is None and inspection_sessions.session_id != requested_session:
        raise HTTPException(status_code=409, detail="Session changed while analytics was being collected; retry.")
    activity_start = start_date if range_name == "custom" else datetime.now().astimezone().date().isoformat() if range_name == "today" else None
    activity_end = end_date if range_name == "custom" else activity_start
    session_activity, session_total = inspection_database.sessions_page(
        page_size=1000, start_date=activity_start, end_date=activity_end, session_id=requested_session,
    ) if range_name != "current_session" or requested_session else ([], 0)
    return {
        **analytics,
        "analytics_v2": dashboard,
        "range": range_name,
        "session_id": requested_session,
        "event_revision": revision,
        "session_activity": session_activity,
        "session_activity_total": session_total,
        "session_activity_limit": 1000,
        "session_activity_date_basis": "session_started_at",
    }


@app.get("/api/settings")
def get_settings() -> dict[str, object]:
    return {
        "detection_confidence_threshold": state.confidence_threshold,
        "quality_confidence_threshold": state.quality_confidence_threshold,
        "display_settings": state.current_display_settings(),
        "policy_settings_locked": state.snapshot()["inspection_status"] in {"starting", "running", "stopping"},
        "policy_settings_lock_reason": "Stop inspection before changing a detector or grading policy setting.",
        "advanced_thresholds_supported": True,
        "supporting_features": _feature_settings_snapshot(),
    }


def _feature_settings_snapshot():
    engine = getattr(quality_model, '_grading_engine', None)
    config = getattr(engine, 'supporting_fusion_config', None)
    if config is None:
        return {"available": False}
    snapshot = config.snapshot()
    if isinstance(service, CameraInspectionService):
        source_id = f"camera:{service.camera_index}"
        references = [*config.calibrations.items(),
                      *(('size', ref) for ref in config.geometry_calibrations.values())]
        snapshot['live'] = {
            'source_id': source_id, 'measurement_profile': service.performance_profile,
            'segmentation_backend': service.segmentation_backend,
            'source_matched_calibrations': sorted({name for name, ref in references
                if name in config.scoring_families and ref.get('source_id') == source_id
                and ref.get('enabled') and ref.get('calibration_validated')}),
        }
    return snapshot


def _update_feature_settings(payload):
    """Commit one stopped-inspection policy and its restart settings atomically."""
    from dataclasses import replace
    from src.inference.supporting_feature_fusion import MODES, profile_settings
    if set(payload) - {'feature_fusion_mode', 'feature_measurement_profile', 'feature_weight_profile'}:
        raise HTTPException(status_code=422, detail='Submit feature settings in a separate settings request.')
    if state.snapshot()['inspection_status'] in {'starting', 'running', 'stopping'} or service.has_live_worker():
        raise HTTPException(status_code=409, detail='Stop inspection before changing feature policy.')
    engine = getattr(quality_model, '_grading_engine', None)
    previous = getattr(engine, 'supporting_fusion_config', None)
    if previous is None:
        raise HTTPException(status_code=503, detail='Supporting-feature grading is unavailable.')
    mode = payload.get('feature_fusion_mode', previous.snapshot()['mode'])
    profile = payload.get('feature_measurement_profile', previous.measurement_profile)
    if not isinstance(mode, str) or mode not in MODES or not isinstance(profile, str) or profile not in {'realtime', 'research'}:
        raise HTTPException(status_code=422, detail='Choose assisted, baseline, validated or experimental and realtime or research.')
    if os.getenv('FISH_FEATURE_FUSION_MODE') not in {None, mode} or os.getenv('FISH_WEIGHTED_SUPPORT') == '0' and mode != 'baseline':
        raise HTTPException(status_code=409, detail='A startup environment override locks the feature mode; remove that override before changing it here.')
    selected = payload.get('feature_weight_profile', previous.weight_profile)
    if mode == 'baseline':
        selected, mode = '100_0', 'assisted'
    try:
        changes = profile_settings(selected)
        if previous.calibration_sha256 and selected != previous.weight_profile:
            from src.inference.supporting_feature_fusion import load_supporting_fusion_config
            # Recheck the unfiltered artifact for this profile, just like a restart.
            loaded = load_supporting_fusion_config(weight_profile=selected)
            changes.update(calibrations=loaded.calibrations, geometry_calibrations=loaded.geometry_calibrations,
                           calibration_sha256=loaded.calibration_sha256)
        updated = replace(previous, enabled=True, mode=mode, measurement_profile=profile, **changes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    target = REPO_ROOT/'configs/feature_runtime.json'
    old_content = target.read_bytes() if target.exists() else None
    temporary = None
    with getattr(service, '_processing_lock', nullcontext()):
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent,
                                              prefix='.feature_runtime_', suffix='.tmp', delete=False) as handle:
                temporary = Path(handle.name)
                json.dump({'mode': mode, 'measurement_profile': profile, 'weight_profile': selected}, handle, indent=2)
            os.replace(temporary, target)
            engine.supporting_fusion_config = updated
            if inspection_sessions.active:
                rotate_durable_session()
        except Exception as exc:
            engine.supporting_fusion_config = previous
            if old_content is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(old_content)
            raise HTTPException(status_code=500, detail=f'Feature settings were rolled back: {exc}') from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if isinstance(service, CameraInspectionService) and service.quality_model is quality_model:
            service.reset_active_policy_evidence()
        else:
            quality_model.reset_tracks()
    try:
        status = _status_payload()
    except Exception:
        LOGGER.exception('Feature settings committed; optional status unavailable')
        status = get_settings()
    return {'updated': True, **status, 'supporting_features': _feature_settings_snapshot()}


@app.get("/api/debug/runtime")
def get_runtime_diagnostics() -> dict[str, object]:
    """Developer-only bounded runtime telemetry and artifact locations."""

    return _runtime_diagnostics_payload()


@app.post("/api/debug/runtime")
async def update_runtime_diagnostics(request: Request) -> dict[str, object]:
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Runtime diagnostics must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Runtime diagnostics must be a JSON object.")
    try:
        service.set_runtime_diagnostics(payload)
    except CameraControlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"updated": True, **_status_payload()}


@app.post("/api/debug/frontend-metrics")
async def record_frontend_metrics(request: Request) -> dict[str, object]:
    """Receive a browser render duration; unavailable clients simply omit it."""

    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Frontend metrics must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Frontend metrics must be a JSON object.")
    try:
        milliseconds = float(payload.get("render_ms"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="render_ms must be a number.") from None
    service.record_frontend_render(milliseconds)
    return {"recorded": True}


@app.post("/api/debug/hard-negatives/{capture_id}/not-fish")
def mark_hard_negative_not_fish(capture_id: str) -> dict[str, object]:
    """Apply an operator research label; never feed it into live inference."""

    try:
        record = service.mark_hard_negative(capture_id)
    except CameraControlError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"updated": True, "record": record, "runtime_diagnostics": _runtime_diagnostics_payload()}


@app.post("/api/settings")
async def update_settings(request: Request) -> dict[str, object]:
    """Apply independent Model 1/Model 2 thresholds and live overlays."""

    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Settings must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Settings must be a JSON object.")
    with _model_change_lock:
        return _update_settings_locked(payload)


def _update_settings_locked(payload: dict) -> dict[str, object]:
    if {'feature_fusion_mode', 'feature_measurement_profile', 'feature_weight_profile'} & payload.keys():
        return _update_feature_settings(payload)
    allowed = {"confidence_threshold", "detection_confidence_threshold", "quality_confidence_threshold", "display_settings", "model2_id", "selected_model2"}
    unknown = set(payload) - allowed
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unsupported setting(s): {', '.join(sorted(unknown))}.")
    if {"confidence_threshold", "detection_confidence_threshold"} <= payload.keys() or {"model2_id", "selected_model2"} <= payload.keys():
        raise HTTPException(status_code=422, detail="Use only one name for each setting.")

    detector_key = "detection_confidence_threshold" if "detection_confidence_threshold" in payload else "confidence_threshold"
    model_key = "model2_id" if "model2_id" in payload else "selected_model2"
    policy_requested = detector_key in payload or "quality_confidence_threshold" in payload
    model_requested = model_key in payload
    if model_requested:
        _require_inspection_stopped_for_model_change()
        if lock_reason := _model_selection_lock_reason(False):
            raise HTTPException(status_code=409, detail=lock_reason)
    if policy_requested and (state.snapshot()["inspection_status"] in {"starting", "running", "stopping"} or service.has_live_worker()):
        raise HTTPException(status_code=409, detail="Stop inspection before changing detector or grading-policy settings; active fish must not mix policies.")

    def threshold_for(key: str) -> float | None:
        if key not in payload:
            return None
        value = payload[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise HTTPException(status_code=422, detail=f"{key} must be a number between 0 and 1.")
        return float(value)

    detector_threshold = threshold_for(detector_key)
    quality_threshold = threshold_for("quality_confidence_threshold")
    display = None
    if "display_settings" in payload:
        if not isinstance(payload["display_settings"], dict):
            raise HTTPException(status_code=422, detail="display_settings must be an object.")
        try:
            display = state.validate_display_settings(payload["display_settings"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    model2_request = payload.get(model_key) if model_requested else None
    switching = False
    if model_requested:
        if not isinstance(model2_request, str) or not model2_request:
            raise HTTPException(status_code=422, detail="model2_id must be a non-empty string.")
        from src.inference.model_registry import get_model_registry
        registry = get_model_registry()
        entry = registry.get_model(model2_request)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"Model ID '{model2_request}' was not found in the registry.")
        compatible, reason = registry.validate_compatibility(model2_request, "model2_grading")
        if not compatible:
            raise HTTPException(status_code=400, detail=reason or f"Model '{model2_request}' cannot be used for Model 2 quality inspection.")
        if quality_model is None:
            raise HTTPException(status_code=500, detail="Model 2 quality model service is not initialized.")
        switching = quality_model.active_model_id != model2_request or quality_model.model is None
        if switching:
            if inspection_sessions.active:
                raise HTTPException(status_code=409, detail="Stop and close the current session before changing the model.")
            checkpoint = registry.resolve_checkpoint_path(entry)
            if not checkpoint.is_file():
                raise HTTPException(status_code=422, detail=f"Model checkpoint not found: {checkpoint}")

    detector_attr = "confidence_threshold" if hasattr(model, "confidence_threshold") else "confidence" if hasattr(model, "confidence") else None
    previous_detector = getattr(model, detector_attr) if detector_attr else None
    previous_quality = getattr(quality_model, "confidence_threshold", None) if quality_model is not None else None
    previous_state = (state.confidence_threshold, state.quality_confidence_threshold, state.current_display_settings(),
                      state.segmenter_status, state.segmenter_name, state.segmenter_weights_path, state.segmenter_message)
    try:
        if detector_threshold is not None:
            state.set_confidence_threshold(detector_threshold)
            if detector_attr:
                setattr(model, detector_attr, detector_threshold)
        if quality_threshold is not None:
            state.set_quality_confidence_threshold(quality_threshold)
            if quality_model is not None:
                quality_model.confidence_threshold = quality_threshold
        if display is not None:
            state.set_display_settings(display)
        if switching:
            with _processing_guard():
                state.set_segmenter("ready", entry.display_name, str(checkpoint), f"Quality Model '{entry.display_name}' ready on {quality_model.device}.")
                # switch_model preserves the old loaded model and persisted selection on load/write failures.
                quality_model.switch_model(model2_request)
        elif policy_requested and inspection_sessions.active:
            rotate_durable_session()
    except HTTPException:
        with state._lock:
            (state.confidence_threshold, state.quality_confidence_threshold, state.display_settings,
             state.segmenter_status, state.segmenter_name, state.segmenter_weights_path, state.segmenter_message) = previous_state
        if detector_attr:
            setattr(model, detector_attr, previous_detector)
        if quality_model is not None:
            quality_model.confidence_threshold = previous_quality
        raise
    except Exception as exc:
        with state._lock:
            (state.confidence_threshold, state.quality_confidence_threshold, state.display_settings,
             state.segmenter_status, state.segmenter_name, state.segmenter_weights_path, state.segmenter_message) = previous_state
        if detector_attr:
            setattr(model, detector_attr, previous_detector)
        if quality_model is not None:
            quality_model.confidence_threshold = previous_quality
        raise HTTPException(status_code=500, detail=f"Settings could not be applied: {exc}") from exc
    try:
        status = _status_payload()
    except Exception:
        # The settings have committed. Do not report a failed update solely
        # because unrelated optional status details could not be assembled.
        LOGGER.exception("Settings applied, but full status could not be assembled")
        status = {
            "detection_confidence_threshold": state.confidence_threshold,
            "quality_confidence_threshold": state.quality_confidence_threshold,
            "display_settings": state.current_display_settings(),
            "active_model2_id": getattr(quality_model, "active_model_id", None),
            "status_detail": "Full status is temporarily unavailable.",
        }
    return {"updated": True, **status}


def _selected_exports(payload):
    """Pin the UI selection to exact durable IDs before reading any events."""
    selected = payload.get("session_ids")
    if payload.get("range") == "latest_completed":
        if selected is not None or payload.get("session_id"):
            raise HTTPException(422, "Select either latest completed or specific sessions.")
        latest = inspection_database.latest_completed_id()
        if not latest:
            raise HTTPException(404, "There is no completed session.")
        payload.update(range="current_session", session_id=latest)
    if selected is None:
        return []
    if (not isinstance(selected, list) or not 1 <= len(selected) <= 1000
            or any(not isinstance(key, str) or not key or len(key)>200 for key in selected)
            or payload.get("session_id") or payload.get("track_ids")
            or payload.get("range", "current_session") != "current_session"):
        raise HTTPException(422, "Choose one or more session IDs without other selectors.")
    return list(dict.fromkeys(selected))


def _export_records(payload, ids, session_id):
    # Hold the frame barrier only through the persistence fence. Archive
    # reads, JSON decoding, workbook generation and ZIP compression run off it.
    with _model_change_lock, _processing_guard():
        _require_drained_event_persistence("export")
        selected = ids or [session_id or (inspection_sessions.session_id
                               if payload.get("range", "current_session") == "current_session" else None)]
    events = []
    keys = payload.get("records")
    if keys is not None:
        if (not isinstance(keys, list) or not 1 <= len(keys) <= 1000 or ids or session_id
                or set(payload).intersection({"track_ids","filters","start_date","end_date"})
                or any(not isinstance(key, list) or len(key) != 2 or not isinstance(key[0], str)
                       or not 0 < len(key[0]) <= 200 or type(key[1]) is not int for key in keys)):
            raise HTTPException(422, "Select up to 1000 saved fish by session and track.")
        grouped = {}
        for identifier, track in keys:
            grouped.setdefault(identifier, set()).add(track)
        for identifier, tracks in grouped.items():
            matches = _durable_events(session_id=identifier, track_ids=list(tracks))
            if {event.get("track_id") for event in matches} != tracks:
                raise HTTPException(404, "Some selected fish are no longer available. Refresh and retry.")
            events.extend(matches)
        return events
    filters = payload.get("filters")
    if filters is not None:
        allowed = {"grade", "source", "model_pair", "defect", "reason_code", "evidence_region", "search", "feature", "verdict", "review", "track_id", "min_confidence"}
        if (not isinstance(filters, dict) or set(filters) - allowed or ids or payload.get("track_ids")
                or any(not isinstance(v, str) or len(v) > 512 for v in filters.values())):
            raise HTTPException(422, "Invalid saved-record filters.")
        if "min_confidence" in filters:
            filters["min_confidence"] = float(filters["min_confidence"])
        if "track_id" in filters:
            filters["track_id"] = int(filters["track_id"])
        events, _ = inspection_database.events_page(
            session_id=selected[0], range_name=payload.get("range", "current_session"),
            start_date=payload.get("start_date"), end_date=payload.get("end_date"), timezone_name=payload.get("timezone"),
            page=1, page_size=-1, **{"search": None, "grade": None, "feature": None, "min_confidence": None, **filters})
        if not events:
            raise HTTPException(422, "No saved fish match these filters.")
        return events
    for key in selected:
        if key and inspection_database.session(key) is None:
            raise HTTPException(404, "Inspection session not found.")
        events.extend(_durable_events(range_name=payload.get("range", "current_session"),
                        session_id=key, start_date=payload.get("start_date"), end_date=payload.get("end_date"),
                        timezone_name=payload.get("timezone"), track_ids=payload.get("track_ids")))
    if not events and payload.get("track_ids"):
        raise HTTPException(404, "One or more selected fish are unavailable in this session.")
    if not events:
        raise HTTPException(422, "No completed inspections in this selection. Choose a run with saved fish.")
    return events


@app.get("/api/export/sessions")
def export_sessions():
    return {"items": inspection_database.export_choices(),
            "current_session_id": inspection_sessions.session_id,
            "latest_completed_id": inspection_database.latest_completed_id()}


@app.post("/api/export")
async def export_history(request: Request) -> Response:
    """Generate a current-session CSV or XLSX file without a fake export flow."""

    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Export settings must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Export settings must be a JSON object.")
    return await run_in_threadpool(_export_history_sync, payload)


def _export_history_sync(payload):
    selected = _selected_exports(payload)
    export_format = str(payload.get("format", "csv")).lower()
    if export_format not in {"csv", "xlsx", "surface_csv"}:
        raise HTTPException(status_code=422, detail="format must be csv, xlsx or surface_csv.")
    full_evidence = payload.get("complete_analysis", False)
    if not isinstance(full_evidence, bool):
        raise HTTPException(status_code=422, detail="complete_analysis must be true or false.")
    selected_fields = payload.get("fields", [])
    if not isinstance(selected_fields, list) or not all(isinstance(field, str) for field in selected_fields):
        raise HTTPException(status_code=422, detail="fields must be a list of field names.")
    if full_evidence or export_format == "surface_csv":
        fields = DEFAULT_EXPORT_FIELDS
    else:
        if not selected_fields:
            raise HTTPException(status_code=422, detail="Choose at least one export field.")
        fields = tuple(selected_fields)
        if len(set(fields)) != len(fields):
            raise HTTPException(status_code=422, detail="Export fields must not contain duplicates.")
    if any(field not in EXPORT_FIELDS for field in fields):
        raise HTTPException(status_code=422, detail="One or more export fields are unsupported.")
    range_name = str(payload.get("range", "current_session"))
    requested_session = payload.get("session_id")
    if requested_session is not None and (not isinstance(requested_session, str) or not requested_session):
        raise HTTPException(status_code=422, detail="session_id must be a non-empty string when supplied.")
    track_ids = payload.get("track_ids")
    if track_ids is not None:
        if (not isinstance(track_ids, list) or not track_ids or len(track_ids) > 10000
                or any(isinstance(item, bool) or not isinstance(item, int) for item in track_ids)):
            raise HTTPException(status_code=422, detail="track_ids must be a non-empty list of at most 10000 integer Fish IDs.")
        if requested_session is None:
            raise HTTPException(status_code=422, detail="A session_id is required when exporting selected Fish IDs.")
    try:
        events = _export_records(payload, selected, requested_session)
        requested_metadata = inspection_database.session(requested_session) if requested_session else None
        requested_grade = payload.get("grade")
        if requested_grade:
            if requested_grade not in QUALITY_COUNTER_NAMES:
                raise ValueError("Choose a valid final grade for export")
            events = [event for event in events if original_grade(event) == requested_grade]
        if payload.get("timezone"):
            operator_zone(payload["timezone"])
            for event in events:
                stamp = local_time(event.get("finalized_at") or event.get("timestamp"), payload["timezone"])
                if stamp:
                    event["timestamp"] = stamp.isoformat()
        if track_ids is not None:
            wanted = set(track_ids)
            events = [event for event in events if event.get("track_id") in wanted]
            if {event.get("track_id") for event in events} != wanted:
                raise HTTPException(status_code=404, detail="One or more selected fish are unavailable in the selected session and date range.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not events:
        raise HTTPException(422, "No completed inspections match the export filters.")
    session_ids = list(dict.fromkeys(event.get("session_id") for event in events))
    multiple_sessions = len(session_ids) > 1
    if export_format == "csv" and multiple_sessions and (selected or payload.get("filters") is not None or payload.get("records")):
        fields = tuple(dict.fromkeys(("session_id", "fish_id", "physical_id", "model1_sha256", "model2_sha256", "policy_hash", *fields)))
    elif export_format in {"csv", "surface_csv"} and multiple_sessions:
        raise HTTPException(status_code=422, detail="Use Excel for a multi-session export so each session's grading rules can be included.")
    snapshot = state.snapshot()
    analytics = _analytics(events, snapshot)
    quality = analytics["grade_distribution"]
    assert isinstance(quality, dict)
    decision_deadline_counts = analytics["decision_deadline_status_counts"]
    assert isinstance(decision_deadline_counts, dict)
    summary = {
        "Total Fish": len(events),
        "Average Final Support": f"{analytics['average_grade_confidence']:.1f}%" if analytics["average_grade_confidence"] is not None else "",
        "Average Detection Confidence": f"{analytics['average_detection_confidence']:.1f}%" if analytics["average_detection_confidence"] is not None else "",
        "Automatically Graded": analytics["automatically_graded"],
        "Needs Review": analytics["needs_review"],
        "Manual Reviewed": analytics["manual_reviewed"],
        "Average Evidence Coverage": f"{analytics['average_evidence_coverage']:.1f}%" if analytics["average_evidence_coverage"] is not None else "",
        "Average Observed Regions": analytics["average_observed_regions"] if analytics["average_observed_regions"] is not None else "",
        "Average Model 2 Observations": analytics["average_model2_observations"] if analytics["average_model2_observations"] is not None else "",
        "Body-only Fish": analytics["body_only_count"],
        "Two-region Fish": analytics["two_region_count"],
        "Complete Three-region Fish": analytics["complete_region_count"],
        "Average Processing Time (ms)": analytics["average_processing_time_ms"] or "",
        "Average First Detection to Decision (ms)": (
            analytics["average_first_detection_to_decision_ms"]
            if analytics["average_first_detection_to_decision_ms"] is not None
            else ""
        ),
        "Decision Deadline Met": decision_deadline_counts.get("met", 0),
        "Decision Deadline Missed": decision_deadline_counts.get("missed", 0),
        "Decision Deadline Not Configured": decision_deadline_counts.get("not_configured", 0),
        "Decision Timing Scope": analytics["decision_timing_scope"],
        "Average Whole-Fish Hue (deg)": analytics["average_whole_fish_hue"] if analytics["average_whole_fish_hue"] is not None else "",
    }
    part_averages = analytics["average_part_quality_scores"]
    assert isinstance(part_averages, dict)
    summary.update({f"Average {region} Evidence": value if value is not None else "" for region, value in part_averages.items()})
    summary.update({f"AI {name} Count": value for name, value in quality.items()})
    summary.update({f"{name} Observed": detail["count"] for name, detail in _feature_counters(events).items()})
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if set(fields).intersection({"model1_sha256", "model2_sha256", "policy_hash", "execution_identity"}):
        snapshots = {sid: inspection_database.session(sid) or {} for sid in session_ids if sid}
        events = [{**row, "executed_session": snapshots.get(row.get("session_id"), {})} for row in events]
    if export_format in {"csv", "surface_csv"}:
        body = make_surface_csv(events) if export_format == "surface_csv" else make_csv(events, fields)
        media_type, extension = "text/csv; charset=utf-8", "surface.csv" if export_format == "surface_csv" else "csv"
    else:
        try:
            session_metadata = requested_metadata
            if session_metadata is None and len(session_ids) == 1 and session_ids[0]:
                session_metadata = inspection_database.session(str(session_ids[0]))
            elif session_metadata is None and not session_ids and range_name == "current_session" and inspection_sessions.session_id:
                session_metadata = inspection_database.session(inspection_sessions.session_id)
            configurations = None
            if multiple_sessions:
                configurations = [
                    (inspection_database.session(str(identifier)) if identifier else None) or {"session_id": identifier}
                    for identifier in session_ids
                ]
                session_metadata = None
            rules = session_metadata.get("grading_config") if session_metadata is not None else None
            body = make_xlsx(
                events,
                fields,
                summary,
                rules if isinstance(rules, dict) else None,
                session_configuration=session_metadata,
                session_configurations=configurations,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        media_type, extension = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="sardinella_inspection_{timestamp}.{extension}"'},
    )


research_export_jobs = ResearchExportJobs()


@app.post("/api/export/research")
async def export_research_dataset(request: Request, background: bool = False):
    """Export trusted saved observations or a drained durable history snapshot."""
    from starlette.concurrency import run_in_threadpool
    from src.api.research_export import EXPORT_DETAILS, build_research_zip
    try:
        payload = json.loads(await _read_bounded_upload(request, 128*1024))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, detail="Research export settings must be valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(422, detail="Research export settings must be an object.")
    selected = await run_in_threadpool(_selected_exports, payload)
    detail = payload.pop("detail", "full")
    if detail not in EXPORT_DETAILS:
        raise HTTPException(422, detail="Choose summary, standard (recorded), or full research detail.")
    if set(payload) - {"observation_ids", "source_id", "session_id", "session_ids", "track_ids", "range", "start_date", "end_date", "video_job_id", "fish_ids", "filters", "timezone", "records"}:
        raise HTTPException(422, detail="Use saved fish or image identifiers or history selectors.")
    if any(payload.get(name) is not None and not isinstance(payload[name], str) for name in ("start_date", "end_date")):
        raise HTTPException(422, detail="Export dates must be YYYY-MM-DD strings.")
    if payload.get("range", "current_session") not in {"current_session", "today", "custom", "all"}:
        raise HTTPException(422, detail="Unsupported research export range.")
    identifiers = payload.get("observation_ids")
    source_id = payload.get("source_id")
    events, sessions = [], []
    if "source_id" in payload:
        if set(payload) != {"source_id"} or not isinstance(source_id, str) or not source_id or len(source_id) > 100:
            raise HTTPException(422, detail="Source export requires one saved image source_id.")
    elif "video_job_id" in payload:
        job_id, fish_ids = payload.get('video_job_id'), payload.get('fish_ids')
        if (set(payload) != {'video_job_id', 'fish_ids'} or not isinstance(job_id, str) or not job_id or len(job_id) > 100
                or not isinstance(fish_ids, list) or not fish_ids or len(fish_ids) > 1000
                or any(isinstance(v, bool) or not isinstance(v, int) for v in fish_ids)):
            raise HTTPException(422, detail='Video export requires a saved video_job_id and 1 to 1000 integer fish_ids.')
        with video_jobs_lock:
            _prune_video_jobs_locked()
            job = video_jobs.get(job_id)
            if not job or job.get('status') != 'complete' or not isinstance(job.get('result'), dict):
                raise HTTPException(404, detail='Video analysis is unavailable or expired. Analyze the video again before exporting.')
            result = job['result']
            selected_fish_ids = set(fish_ids)
            events = deepcopy([fish for fish in result.get('fish', []) if fish.get('id', fish.get('track_id')) in selected_fish_ids])
            if {fish.get('id', fish.get('track_id')) for fish in events} != selected_fish_ids:
                raise HTTPException(404, detail='One or more selected video fish are unavailable.')
            sessions = [{'analysis_job_id': job_id, 'source_kind': 'uploaded_video',
                'source_metadata': deepcopy(result.get('source_metadata')),
                'performance': deepcopy(result.get('performance')), 'original_frame_retention': 'not_guaranteed; see artifact manifest'}]
    elif identifiers is not None:
        if (not isinstance(identifiers, list) or not identifiers or len(identifiers) > 1000
                or any(not isinstance(v, str) or not v or len(v) > 100 for v in identifiers)):
            raise HTTPException(422, detail="Choose between 1 and 1000 saved observation IDs.")
        if set(payload) != {"observation_ids"}:
            raise HTTPException(422, detail="Observation selection cannot be combined with history selectors.")
    else:
        if 'fish_ids' in payload:
            raise HTTPException(422, detail='fish_ids requires a video_job_id.')
        requested_session = payload.get("session_id")
        if requested_session is not None and (not isinstance(requested_session, str) or not requested_session or len(requested_session) > 200):
            raise HTTPException(422, detail="session_id must be a non-empty saved session ID.")
        track_ids = payload.get("track_ids")
        if track_ids is not None and (not requested_session or not isinstance(track_ids, list) or not track_ids
                or len(track_ids) > 1000 or any(isinstance(v, bool) or not isinstance(v, int) for v in track_ids)):
            raise HTTPException(422, detail="Selected Fish IDs require a session_id and 1 to 1000 integer track_ids.")
        try:
            events = await run_in_threadpool(_export_records, payload, selected, requested_session)
            if track_ids is not None:
                wanted = set(track_ids)
                events = [event for event in events if event.get("track_id") in wanted]
                if {event.get("track_id") for event in events} != wanted:
                    raise HTTPException(404, detail="One or more selected fish are unavailable in this session.")
            session_ids = list(dict.fromkeys(event.get("session_id") for event in events if event.get("session_id")))
            sessions = await run_in_threadpool(lambda: [inspection_database.session(identifier) for identifier in session_ids])
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
    database_path = inspection_database.path

    def build(progress=None):
        return build_research_zip(events, root=REPO_ROOT, database=database_path,
            media_root=database_path.parent/"learning_media", sessions=sessions, observation_ids=identifiers or (),
            source_id=source_id, detail=detail, progress=progress)

    if background:
        job_id = research_export_jobs.start(build)
        if job_id is None:
            raise HTTPException(429, detail="A research export is already being prepared.")
        return {"job_id": job_id, "status": "running"}
    try:
        stream = await run_in_threadpool(build)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return _research_zip_response(stream)


@app.get("/api/export/research/{job_id}")
def research_export_status(job_id: str):
    try:
        return research_export_jobs.status(job_id)
    except KeyError:
        raise HTTPException(404, detail="Research export expired or unavailable.") from None


@app.delete("/api/export/research/{job_id}")
def cancel_research_export(job_id: str):
    try:
        return research_export_jobs.cancel(job_id)
    except KeyError:
        raise HTTPException(404, detail="Research export expired or unavailable.") from None


@app.get("/api/export/research/{job_id}/download")
def download_research_export(job_id: str):
    try:
        stream = research_export_jobs.take(job_id)
    except KeyError:
        raise HTTPException(404, detail="Research export expired or unavailable.") from None
    if stream is None:
        raise HTTPException(409, detail="Research export is unavailable for download.")
    return _research_zip_response(stream)


def _research_zip_response(stream):
    from starlette.background import BackgroundTask

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    def chunks():
        try:
            while block := stream.read(1024*1024):
                yield block
        finally:
            stream.close()
    return StreamingResponse(chunks(), media_type="application/zip", background=BackgroundTask(stream.close),
        headers={"Content-Disposition": f'attachment; filename="fish-research-dataset_{timestamp}.zip"', "Cache-Control": "private,no-store"})


async def _read_bounded_upload(request: Request, max_bytes: int) -> bytes:
    """Stop consuming the ASGI stream as soon as the byte limit is exceeded."""
    body = bytearray()
    stream = request.stream()
    try:
        async for chunk in stream:
            if len(chunk) > max_bytes - len(body):
                raise HTTPException(status_code=413, detail=f"The uploaded image exceeds the {max_bytes} byte limit.")
            body.extend(chunk)
    finally:
        await stream.aclose()
    return bytes(body)


@app.post("/api/inspection-results/normalize")
async def normalize_inspection_results_api(request: Request) -> dict[str, object]:
    """Enrich captured structured results without inference or history writes."""
    try:
        def reject_nonfinite(value):
            raise ValueError("Non-finite JSON numbers are not supported.")
        payload = json.loads(await _read_bounded_upload(request, FISH_UPLOAD_MAX_BYTES), parse_constant=reject_nonfinite)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="A valid JSON results object is required.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("fish"), list):
        raise HTTPException(status_code=422, detail="fish must be an array of structured fish records.")
    fish = payload["fish"]
    metadata = payload.get("source_metadata", {})
    if len(fish) > 1000 or any(not isinstance(item, dict) for item in fish):
        raise HTTPException(status_code=422, detail="Provide at most 1000 fish objects per normalization request.")
    if not isinstance(metadata, dict):
        raise HTTPException(status_code=422, detail="source_metadata must be an object.")
    engine = getattr(quality_model, "_grading_engine", None)
    width_config = getattr(engine, "body_width_config", None)
    try:
        normalized = normalize_inspection_results(
            fish, source_metadata=metadata,
            body_width_config=width_config if isinstance(width_config, BodyWidthConfig) else None,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid inspection results: {exc}") from exc
    return {"fish": normalized, "source_metadata": metadata, "results_schema_version": RESULTS_SCHEMA_VERSION}


@app.get("/api/segmentation/status")
def experimental_segmentation_status():
    from src.inference.mobilesam_backend import get_mobilesam_service
    from src.inference.experimental_segmentation import segmentation_backend
    return {"default_backend": inspection_segmentation_backend(), "automatic_inspection": True,
            "mobilesam": get_mobilesam_service().status(),
            "ownership_validation": "Not validated", "used_for_grading": False}


@app.post("/api/analyze-image")
async def analyze_image(request: Request) -> dict[str, object]:
    """Analyze one image using the active model without changing its selection."""
    from starlette.concurrency import run_in_threadpool

    filename = request.headers.get("x-filename", "")
    if not filename:
        raise HTTPException(status_code=400, detail="An uploaded image filename is required.")
    declared_length = request.headers.get("content-length")
    if declared_length and declared_length.isdigit() and int(declared_length) > FISH_UPLOAD_MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"The uploaded image exceeds the {FISH_UPLOAD_MAX_BYTES} byte limit.")

    analysis_profile = request.headers.get("x-analysis-profile")
    if analysis_profile not in {None, "quick", "full"}:
        raise HTTPException(status_code=422, detail="Image analysis profile must be quick or full.")
    requested_segmentation = request.headers.get("x-segmentation-backend")
    if requested_segmentation is not None:
        from src.inference.experimental_segmentation import segmentation_backend
        try:
            requested_segmentation = segmentation_backend(requested_segmentation)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    try:
        image_bytes = await _read_bounded_upload(request, FISH_UPLOAD_MAX_BYTES)
        result = await run_in_threadpool(
            _analyze_uploaded_image, image_bytes, filename, requested_segmentation,
            request.headers.get("x-model-id") or request.query_params.get("model_id"),
            request.headers.get("x-dataset-split"),
            request.headers.get("x-capture-group") or None,
            perf_counter(),
            analysis_profile, request.headers.get("x-inspection-token"),
        )
        if analysis_profile is None:
            return result

        def serialize():
            from fastapi.responses import JSONResponse
            start = perf_counter()
            try:
                response = JSONResponse(result)
            except TypeError:
                from fastapi.encoders import jsonable_encoder
                response = JSONResponse(jsonable_encoder(result))
            # Serialization finishes after the body is fixed. Avoid a second
            # serialization pass merely to include its duration in the body.
            response.headers["Server-Timing"] = f"serialization;dur={(perf_counter()-start)*1000:.3f}"
            return response
        return await run_in_threadpool(serialize)
    except ImageUploadError as exc:
        status = 413 if "byte limit" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _analyze_uploaded_image(image_bytes, filename, requested_segmentation, model_override, split, capture_group, submitted_at,
                            analysis_profile=None, inspection_token=None):
    """Keep image decoding, inference and research storage off the ASGI loop."""
    decode_started = perf_counter()
    frame = decode_uploaded_image(
        image_bytes,
        filename,
        max_bytes=FISH_UPLOAD_MAX_BYTES,
        max_dimension=FISH_UPLOAD_MAX_DIMENSION,
        max_pixels=FISH_UPLOAD_MAX_PIXELS,
    )
    decode_ms = round((perf_counter() - decode_started) * 1000, 3)
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    lock_started = perf_counter()
    with _model_change_lock:
        if model_override:
            if quality_model is None:
                raise HTTPException(status_code=400, detail="A Model 2 override is unavailable in this analysis mode.")
            if getattr(quality_model, "active_model_id", None) != model_override:
                registry = get_model_registry()
                compatible, reason = registry.validate_compatibility(model_override, "model2_grading")
                if not compatible:
                    raise HTTPException(status_code=400, detail=reason or f"Model '{model_override}' is not compatible for image analysis.")
                raise HTTPException(status_code=409, detail="Upload analysis uses the active Model 2. Select another model explicitly before uploading.")

        # The live pipeline shares these models and their per-frame diagnostics.
        with service._processing_lock:
            lock_ms = round((perf_counter() - lock_started) * 1000, 3)
            strict_integrity = os.getenv("FISH_STRICT_MODEL_INTEGRITY", "0").strip().lower() in {"1", "true", "yes", "on"}
            if strict_integrity and image_analyzer is not None and (
                getattr(model, "checkpoint_integrity", None) != "verified"
                or getattr(quality_model, "checkpoint_integrity", None) != "verified"
                or getattr(quality_model, "model", None) is None
            ):
                raise HTTPException(status_code=503, detail="Strict model integrity requires both registered checkpoints to be verified before image analysis.")
            if image_analyzer is None or model.model is None:
                if upload_test_model is not None and upload_test_model.model is not None and upload_test_analyzer is not None:
                    return upload_test_analyzer.analyze(frame)
                detail = (upload_test_model.error if upload_test_model is not None else None) or model.error or "No local upload-analysis model is available."
                raise HTTPException(status_code=503, detail=detail)

            options = {}
            if isinstance(image_analyzer, StillImageAnalyzer) and isinstance(quality_model, YoloQualityModel):
                if requested_segmentation is None:
                    requested_segmentation = inspection_segmentation_backend()
                if analysis_profile is not None:
                    options["analysis_profile"] = analysis_profile
                    options["inspection_token"] = inspection_token
                    options["upload_scope"] = (inspection_sessions.session_id, split, capture_group, image_sha256)
            if requested_segmentation is not None:
                options["segmentation_backend"] = requested_segmentation
            result = image_analyzer.analyze(frame, **options)
            engine = getattr(quality_model, "_grading_engine", None)
            completed = complete_inspection_payload(
                result, source_metadata={"source_name": filename}, frame_shape=frame.shape,
                body_width_config=getattr(engine, "body_width_config", None),
            )
            performance = completed.setdefault("performance", {})
            performance.update(
                upload_decode_ms=decode_ms,
                upload_model_wait_ms=lock_ms,
                upload_timing_scope="server processing after receiving the file through research retention; excludes response serialization and network",
            )
            fish_records = completed.get("fish", [])
            token = mask_preview_snapshots.remember(image_sha256, frame.shape, fish_records, model)
            if token:
                completed["preview_analysis_token"] = token
            if isinstance(completed.get("segmentation_preview"), dict):
                completed["segmentation_preview"]["source"]["image_sha256"] = image_sha256

        # Capture model provenance while the model selection is stable. Media
        # and database writes can then finish without occupying the inference lock.
        try:
            learning_store = get_learning_store()
            pipelines = [_learning_pipeline(fish) for fish in fish_records]
            if analysis_profile is not None:
                for pipeline in pipelines:
                    pipeline["upload_analysis_profile"] = analysis_profile
                    from src.api.photo_evidence import PROTOCOL
                    pipeline["measurement_protocol"] = PROTOCOL
                    pipeline["core_origin"] = "cached_quick" if performance.get("core_cache_hit") else "inspection"
            if requested_segmentation in {"geometry_only", "grabcut"}:
                for pipeline in pipelines:
                    pipeline["segmentation_backend"] = requested_segmentation
        except Exception:
            LOGGER.exception("Case-learning provenance unavailable; original image grades preserved")
            completed["case_learning_status"] = {"status": "unavailable", "reason": "Evidence could not be retained; analysis provenance unavailable"}
            performance["upload_processing_ms"] = round((perf_counter() - submitted_at) * 1000, 3)
            return completed

    retention_started = perf_counter()
    try:
        source = learning_store.register_source(frame, original_bytes=image_bytes, name=filename,
            split=split, group_id=capture_group, provenance={"type": "uploaded_photo", "filename": filename})
        completed["learning_source"] = {"source_id": source["source_id"], "split": source["split"], "group_id": source["group_id"]}
        for fish, pipeline in zip(fish_records, pipelines):
            learning_store.attach(source["source_id"], fish, pipeline=pipeline)
        from src.api.learning_store import render_remembered_grades
        render_remembered_grades(frame, completed)
    except ValueError as error:
        completed["case_learning_status"] = {"status": "withheld", "reason": str(error)}
    except Exception:
        LOGGER.exception("Case-learning persistence unavailable; original image grades preserved")
        completed["case_learning_status"] = {"status": "unavailable", "reason": "Evidence could not be retained; no learning-assisted decision applied"}
    performance.update(
        upload_research_retention_ms=round((perf_counter() - retention_started) * 1000, 3),
        upload_processing_ms=round((perf_counter() - submitted_at) * 1000, 3),
    )
    return completed


@app.post("/api/segmentation/preview")
async def segmentation_preview(request: Request) -> dict[str, object]:
    """Generate opt-in pixel masks without Model 2, GrabCut, or grading calls."""
    filename = request.headers.get("x-filename", "")
    if not filename:
        raise HTTPException(status_code=400, detail="An uploaded image filename is required.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > FISH_UPLOAD_MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"The uploaded image exceeds the {FISH_UPLOAD_MAX_BYTES} byte limit.")
    try:
        image_bytes = await _read_bounded_upload(request, FISH_UPLOAD_MAX_BYTES)
        frame = decode_uploaded_image(image_bytes, filename, max_bytes=FISH_UPLOAD_MAX_BYTES,
                                      max_dimension=FISH_UPLOAD_MAX_DIMENSION, max_pixels=FISH_UPLOAD_MAX_PIXELS)
    except ImageUploadError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    token = request.headers.get("x-preview-analysis-token")

    def calculate():
        from time import perf_counter
        with _model_change_lock, service._processing_lock:
            if image_analyzer is None or getattr(model, "model", None) is None:
                raise HTTPException(status_code=503, detail="Model 1 whole-fish detection is unavailable; a part-only model cannot supply fish mask prompts.")
            strict_integrity = os.getenv("FISH_STRICT_MODEL_INTEGRITY", "0").strip().lower() in {"1", "true", "yes", "on"}
            if strict_integrity and getattr(model, "checkpoint_integrity", None) != "verified":
                raise HTTPException(status_code=503, detail="Strict model integrity requires a verified Model 1 checkpoint before generating fish prompts.")
            model1_ms = 0.
            if token:
                try:
                    fish = mask_preview_snapshots.resolve(token, image_sha256, frame.shape, model)
                except PreviewSnapshotError as error:
                    raise HTTPException(status_code=409, detail=str(error)) from error
            else:
                started = perf_counter()
                detections = model.detect(frame)
                model1_ms = (perf_counter() - started) * 1000
                fish = [{"id": index, "bbox": list(detection.bbox), "parts": [],
                         "detector_confidence": detection.confidence} for index, detection in enumerate(detections, 1)]
            return generate_mask_preview(frame, fish, image_sha256=image_sha256, model1_inference_ms=model1_ms, reused=bool(token))
    try:
        return await asyncio.to_thread(calculate)
    except (RuntimeError, ValueError, ImportError, OSError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def _prune_video_jobs_locked() -> None:
    """Expire or evict terminal results only; active uploads keep their slots."""

    now = monotonic()
    terminal = []
    for job_id, job in list(video_jobs.items()):
        if job.get("status") not in _VIDEO_TERMINAL_STATES:
            continue
        finished = float(job.get("_finished_monotonic", now))
        if now - finished >= VIDEO_JOB_TTL_SECONDS:
            video_jobs.pop(job_id, None)
        else:
            terminal.append((finished, job.get("_completion_order",0), job_id))
    for _, _, job_id in sorted(terminal)[:max(0, len(terminal) - VIDEO_JOB_MAX_COMPLETED)]:
        video_jobs.pop(job_id, None)


def _finish_video_job(job_id: str, result: dict[str, object]) -> None:
    with video_jobs_lock:
        job = video_jobs.get(job_id)
        if job is not None:
            now = datetime.now().astimezone()
            job.update(result)
            job.update({
                "updated_at": now.isoformat(), "finished_at": now.isoformat(),
                "expires_at": datetime.fromtimestamp(now.timestamp() + VIDEO_JOB_TTL_SECONDS, tz=now.tzinfo).isoformat(),
                "_finished_monotonic": monotonic(),
                "_completion_order": max((item.get("_completion_order",0) for item in video_jobs.values()),default=0)+1,
            })
        _prune_video_jobs_locked()


def _run_video_job(job_id: str, body: bytes, filename: str, segmentation_backend=None, analysis_profile=None) -> None:
    suffix = Path(filename).suffix.lower()
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix="tamban-upload-", suffix=suffix, delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(body)
        with _model_change_lock:
            with video_jobs_lock:
                job = video_jobs.get(job_id)
                if job is None:
                    return
                now = datetime.now().astimezone().isoformat()
                job.update({"status": "running", "started_at": now, "updated_at": now})
            if image_analyzer is None or model.model is None:
                raise RuntimeError(model.error or "No local upload-analysis model is available.")
            # Hold the selected checkpoints across the job. Release the shared
            # frame lock during video decode, association and progress updates.
            analyzer = VideoUploadAnalyzer(image_analyzer, frame_guard=service._processing_lock)

            def update_progress(processed: int, total: int) -> None:
                with video_jobs_lock:
                    job = video_jobs.get(job_id)
                    if job is not None:
                        job["processed_frames"] = processed
                        job["total_frames"] = total
                        job["progress"] = min(99, round(processed / total * 100)) if total else 0
                        job["updated_at"] = datetime.now().astimezone().isoformat()

            if segmentation_backend is None and isinstance(image_analyzer, StillImageAnalyzer) and isinstance(quality_model, YoloQualityModel):
                segmentation_backend = inspection_segmentation_backend()
            options = {}
            if segmentation_backend is not None:
                options["segmentation_backend"] = segmentation_backend
            if analysis_profile is not None:
                options["analysis_profile"] = analysis_profile
            result = analyzer.analyze(temporary_path, update_progress, **options)
        _finish_video_job(job_id, {"status": "complete", "progress": 100, "result": result})
    except (RuntimeError, VideoUploadError) as exc:
        _finish_video_job(job_id, {"status": "error", "error": str(exc)})
    except Exception as exc:
        LOGGER.exception("Unexpected video analysis failure for job %s", job_id)
        _finish_video_job(job_id, {"status": "error", "error": f"Video analysis failed unexpectedly ({type(exc).__name__})."})
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                LOGGER.warning("Could not remove temporary video for job %s", job_id, exc_info=True)


@app.post("/api/analyze-video")
async def analyze_video(request: Request) -> dict[str, object]:
    """Queue an uploaded video for non-blocking sequential frame analysis."""

    analysis_profile = request.headers.get("x-analysis-profile")
    if analysis_profile not in {None, "quick", "full"}:
        raise HTTPException(status_code=422, detail="Video analysis profile must be quick or full.")
    requested_segmentation = request.headers.get("x-segmentation-backend")
    if requested_segmentation is not None:
        from src.inference.experimental_segmentation import segmentation_backend
        try:
            requested_segmentation = segmentation_backend(requested_segmentation)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    filename = request.headers.get("x-filename", "")
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_VIDEO_SUFFIXES:
        raise HTTPException(status_code=400, detail="Unsupported video format. Use MP4, MOV, or WebM.")
    declared_length = request.headers.get("content-length")
    if declared_length and declared_length.isdigit() and int(declared_length) > FISH_VIDEO_MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"The uploaded video exceeds the {FISH_VIDEO_MAX_BYTES} byte limit.")
    job_id = uuid.uuid4().hex
    with video_jobs_lock:
        _prune_video_jobs_locked()
        if sum(job.get("status") in _VIDEO_ACTIVE_STATES for job in video_jobs.values()) >= VIDEO_JOB_MAX_ACTIVE:
            raise HTTPException(status_code=429, detail="Video analysis is at capacity. Wait for an active upload to finish, then try again.")
        now = datetime.now().astimezone().isoformat()
        video_jobs[job_id] = {"status": "receiving", "progress": 0, "processed_frames": 0, "total_frames": 0,
                              "created_at": now, "updated_at": now}
    try:
        body = await _read_bounded_upload(request, FISH_VIDEO_MAX_BYTES)
        if not body:
            raise HTTPException(status_code=400, detail="The uploaded video is empty.")
        with video_jobs_lock:
            video_jobs[job_id].update({"status": "queued", "updated_at": datetime.now().astimezone().isoformat()})
        arguments = (job_id, body, filename)
        if analysis_profile is not None:
            arguments += (requested_segmentation, analysis_profile)
        elif requested_segmentation is not None:
            arguments += (requested_segmentation,)
        Thread(target=_run_video_job, args=arguments, daemon=True).start()
    except BaseException:
        # Includes request cancellation/disconnect while receiving. No worker
        # owns the reservation until Thread.start has returned successfully.
        with video_jobs_lock:
            video_jobs.pop(job_id, None)
        raise
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/analyze-video/{job_id}")
def analyze_video_status(job_id: str) -> dict[str, object]:
    with video_jobs_lock:
        _prune_video_jobs_locked()
        job = video_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Video analysis job was not found or has expired.")
        return {key: value for key, value in job.items() if not key.startswith("_")}


async def _mjpeg_frames(request: Request):
    try:
        async for frame in _annotated_frames(request):
            yield frame
    finally:
        live_audit.emit(inspection_sessions.session_id, "stream_closed", stream="annotated",
                        reason="authorization ended" if not lan_security.stream_authorized(request) else "consumer closed or cancelled")


async def _annotated_frames(request: Request):
    last_version = -1
    while True:
        if not lan_security.stream_authorized(request):
            break
        frame, version = state.frame()
        if frame is not None and version != last_version:
            last_version = version
            dispatch_started = monotonic()
            yield b"--frame\r\nContent-Type: image/jpeg\r\nCache-Control: no-cache\r\n\r\n" + frame + b"\r\n"
            # This is stream-consumer pacing (the API uses MJPEG, not a
            # WebSocket), not a claim of end-to-end browser paint time.
            service.record_stream_dispatch(max(0.0, monotonic() - dispatch_started))
        # Waiting asynchronously lets a disconnected client or server shutdown
        # cancel the stream even when there are no new camera frames.
        await asyncio.sleep(0.025 if state.inspection_status == "running" else 0.2)


@app.get("/api/video-feed")
def video_feed(request: Request) -> StreamingResponse:
    return StreamingResponse(_mjpeg_frames(request), media_type="multipart/x-mixed-replace; boundary=frame")


async def _raw_mjpeg_frames(request: Request):
    preview = service.raw_preview
    preview.subscribe()
    try:
        last_version = -1
        while lan_security.stream_authorized(request):
            frame, version = preview.frame()
            if frame is not None and version != last_version:
                last_version = version
                yield b"--frame\r\nContent-Type: image/jpeg\r\nCache-Control: no-cache\r\n\r\n" + frame + b"\r\n"
            await asyncio.sleep(0.025 if state.inspection_status == "running" else 0.2)
    finally:
        preview.unsubscribe()
        live_audit.emit(inspection_sessions.session_id, "stream_closed", stream="raw",
                        reason="consumer closed or cancelled" if lan_security.stream_authorized(request) else "authorization ended")


@app.get("/api/video-feed/raw")
def raw_video_feed(request: Request) -> StreamingResponse:
    if not service.raw_preview.enabled:
        raise HTTPException(status_code=404, detail="Raw preview is disabled.")
    return StreamingResponse(_raw_mjpeg_frames(request), media_type="multipart/x-mixed-replace; boundary=frame")
