"""Local Model 2 adapter for the supplied ``last.pt`` quality checkpoint."""

from __future__ import annotations
from src.inference.inspection_timing import timed, model_load, stage

from collections import deque
from dataclasses import dataclass, replace
from functools import wraps
import logging
import re
import hashlib
from copy import deepcopy
import os
from pathlib import Path
from threading import RLock
from time import monotonic, perf_counter
from typing import Any, Callable, Mapping, Sequence

import cv2
import numpy as np

from src.api.domain import QualitySummary, confirmed_head_absence
from src.inference.association import ParentAnchor, associate_parts_to_parents, association_summary, required_pair_geometry
from src.inference.body_width import analyze_body_width, analyze_anatomical_body_width, boxes_overlap
from src.inference.anatomical_verification import inspect_silhouette, load_anatomical_evidence
from src.inference.fish_geometry import load_fish_geometry_config, load_physical_calibration, measure_fish_geometry
from src.inference.fish_geometry_pipeline import analyze_fish_geometry
from src.inference.stage_metrics import TIMING_RELATIONSHIPS, milliseconds
from src.inference.frame_quality import BestFrameSelection, BestFrameSelector, FrameQualityAssessment, FrameQualityConfig, assess_frame_quality
from src.inference.grading_engine import FishVerdict, WeightedGradingEngine
from src.inference.head_integrity import apply_head_integrity, assess_head_integrity
from src.inference.model_traceability import full_sha256
from src.inference.part_types import PartDetection
from src.inference.preprocessing import CropBounds, RuntimeMaskContext, clamp_bbox, crop_assigned_evidence, crop_fish, measurement_crop_bounds, validate_image
from src.inference.compute import resolve_compute, timed_elapsed, timed_start
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES
from src.preprocessing.dataset_utils import project_root


SUPPORTED_CHECKPOINT_SUFFIXES = (".pt", ".pth", ".ckpt")
QUALITY_INFERENCE_MODES = ("crop", "full_frame")
MAX_QUALITY_ROI_PADDING = 4096  # operational bound, not a selected scientific value
LOGGER = logging.getLogger(__name__)


def _locked_model_operation(method):
    """Keep inference and its temporal grading under the model-switch lock."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class YoloQualityModelError(RuntimeError):
    """Base error for Model 2 loading or inference."""


class YoloQualityModelLoadError(YoloQualityModelError):
    """Raised when the supplied Model 2 cannot load safely."""


class YoloQualityModelInferenceError(YoloQualityModelError):
    """Raised when Model 2 cannot inspect a Model 1 crop."""


@dataclass(frozen=True)
class FishQualityObservation:
    """Quality evidence associated with one persistent Model 1 fish ID."""

    track_id: int
    quality: str | None
    quality_confidence: float | None
    parts: tuple[PartDetection, ...]
    quality_votes: dict[str, float]
    analysis: dict[str, object]

    def summary(self) -> QualitySummary:
        return QualitySummary(
            track_id=self.track_id,
            quality=self.quality,
            quality_confidence=self.quality_confidence,
            parts=tuple(part.to_dict() for part in self.parts),
            quality_votes=dict(self.quality_votes),
            analysis=dict(self.analysis),
        )


def resolve_yolo_quality_model_path(repo_root: Path, explicit_path: str | Path | None = None) -> Path | None:
    """Resolve an explicit checkpoint, saved selection, or registry default."""

    if explicit_path:
        candidate = Path(explicit_path).expanduser()
        return (candidate if candidate.is_absolute() else repo_root / candidate).resolve()

    try:
        from src.inference.model_registry import ModelRegistry

        registry = ModelRegistry(repo_root=repo_root)
        active_id = registry.get_persisted_model2_id()
        active_entry = registry.get_model(active_id)
        if active_entry is not None:
            try:
                resolved = registry.resolve_checkpoint_path(active_entry)
                if resolved.is_file():
                    return resolved
            except FileNotFoundError as exc:
                LOGGER.error("Configured Model 2 %s could not be resolved: %s", active_id, exc)
            # Never substitute an unrelated checkpoint for a saved selection.
            return (repo_root / active_entry.path).resolve()
        default_entry = registry.get_model(registry.get_default_model2_id())
        if default_entry is not None:
            try:
                resolved = registry.resolve_checkpoint_path(default_entry)
                if resolved.is_file():
                    return resolved
            except FileNotFoundError as exc:
                LOGGER.error("Registry default Model 2 could not be resolved: %s", exc)
            return (repo_root / default_entry.path).resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        LOGGER.warning("Could not resolve model from registry: %s", exc)
        if (repo_root / "models/MODEL_REGISTRY.json").exists():
            raise

    weights = repo_root / "models" / "fish_quality" / "weights"
    preferred = weights / "last.pt"
    if preferred.is_file():
        return preferred.resolve()
    if not weights.is_dir():
        return None
    candidates = sorted(path.resolve() for path in weights.iterdir() if path.is_file() and path.suffix.casefold() in SUPPORTED_CHECKPOINT_SUFFIXES)
    return candidates[0] if len(candidates) == 1 else None


def validate_yolo_quality_class_mapping(class_names: dict[int, str] | list[str] | tuple[str, ...]) -> dict[int, str]:
    """Require the exact 12 trained Grade/region class names and order."""

    actual = (
        {index: str(class_names[index]) for index in range(len(class_names))}
        if isinstance(class_names, (list, tuple))
        else {int(index): str(name) for index, name in class_names.items()}
    )
    if actual != SOURCE_CLASSES:
        raise ValueError(f"Model 2 class mapping differs from its trained labels. Expected {SOURCE_CLASSES!r}; got {actual!r}.")
    return actual


class YoloQualityModel:
    """Persistent local Model 2 that grades one Model 1 fish ROI at a time.

    ``last.pt`` is a 12-class *detection* model, not a segmentation model.
    Its real Head/Body/Tail boxes are therefore retained as quality evidence;
    no mask or untrained defect label is fabricated.
    """

    @property
    def supports_masks(self) -> bool:
        try:
            from src.inference.model_adapters import YoloSegmentationAdapter, TorchvisionMaskRCNNV3Adapter
            return isinstance(self.adapter, (YoloSegmentationAdapter, TorchvisionMaskRCNNV3Adapter))
        except ImportError:
            return False

    def __init__(
        self,
        model_path: Path | None = None,
        *,
        confidence_threshold: float = 0.25,
        device: str = "auto",
        image_size: int | None = None,
        model_factory: Callable[[str], Any] | None = None,
        grading_engine: WeightedGradingEngine | None = None,
        quality_inference_mode: str = "crop",
        roi_padding: int = 0,
        model_id: str | None = None,
    ) -> None:
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError("FISH_QUALITY_CONFIDENCE must be between 0 and 1.")
        if image_size is not None and image_size <= 0:
            raise ValueError("FISH_QUALITY_IMAGE_SIZE must be positive.")
        if quality_inference_mode not in QUALITY_INFERENCE_MODES:
            raise ValueError(f"quality_inference_mode must be one of: {', '.join(QUALITY_INFERENCE_MODES)}.")
        if isinstance(roi_padding, bool) or not isinstance(roi_padding, int) or not 0 <= roi_padding <= MAX_QUALITY_ROI_PADDING:
            raise ValueError(f"roi_padding must be an integer between 0 and {MAX_QUALITY_ROI_PADDING}.")
        self._explicit_model_id = bool(model_id)
        if not model_id:
            from src.inference.model_registry import DEFAULT_MODEL2_ID, get_model_registry

            try:
                reg = get_model_registry()
                model_id = reg.get_persisted_model2_id()
            except Exception:
                model_id = DEFAULT_MODEL2_ID
        if model_path is None:
            repo_root = project_root()
            if model_id:
                try:
                    from src.inference.model_registry import get_model_registry
                    reg = get_model_registry()
                    entry = reg.get_model(model_id)
                    if entry is not None:
                        model_path = reg.resolve_checkpoint_path(entry)
                except Exception:
                    pass
            if model_path is None:
                model_path = resolve_yolo_quality_model_path(repo_root)

        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.requested_device = device
        self.compute = resolve_compute(device, os.getenv("FISH_INFERENCE_FP16", "auto"))
        self._explicit_image_size = image_size is not None
        self.image_size = image_size if image_size is not None else 640
        self.quality_inference_mode = quality_inference_mode
        self.roi_padding = roi_padding
        self._model_factory = model_factory
        calibration_started = perf_counter()
        self._grading_engine = grading_engine or WeightedGradingEngine()
        self._fish_geometry_config = load_fish_geometry_config()
        self._physical_calibration = load_physical_calibration()
        self.config_and_calibration_load_ms = (perf_counter()-calibration_started)*1000
        config = self._grading_engine.config
        self._frame_quality_config = FrameQualityConfig(
            use_frame_quality_filter=config.use_frame_quality_filter,
            minimum_detection_confidence=config.minimum_detection_confidence,
            minimum_crop_width=config.minimum_crop_width,
            minimum_crop_height=config.minimum_crop_height,
            minimum_crop_area=config.minimum_crop_area,
            reject_clipped_crops=config.reject_clipped_crops,
            sharpness_filter_enabled=config.sharpness_filter_enabled,
            minimum_sharpness=config.minimum_sharpness,
            best_frame_detection_weight=config.best_frame_detection_weight,
            best_frame_area_weight=config.best_frame_area_weight,
            best_frame_sharpness_weight=config.best_frame_sharpness_weight,
            best_frame_region_weight=config.best_frame_region_weight,
            best_frame_area_reference=config.best_frame_area_reference,
            best_frame_sharpness_reference=config.best_frame_sharpness_reference,
            best_frame_clipped_penalty=config.best_frame_clipped_penalty,
            best_frame_only_usable=config.best_frame_only_usable,
        )
        self._best_frame_selector = BestFrameSelector(self._frame_quality_config)
        # Pixel data is retained only when optional representative-crop saving
        # is enabled, and only for the current best candidate per active ID.
        self._best_crop_data: dict[int, tuple[np.ndarray, tuple[PartDetection, ...], BestFrameSelection]] = {}
        self._finalized_best_frames: dict[int, dict[str, object]] = {}
        self._feature_windows: dict[int, deque] = {}
        self._head_rejection_samples: dict[int, dict[int, str | None]] = {}
        self._crop_retry_frames: dict[int, int] = {}
        self.model: Any | None = None
        self.adapter: Any | None = None
        self.active_model_id: str = model_id or ""
        self.active_model_name: str = ""
        self.device: str | int = self.compute.device
        self.fp16 = self.compute.fp16_enabled
        self.error: str | None = None
        self.class_names: dict[int, str] = {}
        self.last_inference_seconds: float | None = None
        self.last_grading_seconds: float | None = None
        self.last_association_seconds: float | None = None
        self.last_part_assignment_seconds: float | None = None
        self.last_full_frame_roi_seconds: float | None = None
        self.last_raw_parts: tuple[PartDetection, ...] = ()
        self.last_selected_parts: tuple[PartDetection, ...] = ()
        self._photo_parts_cache_key = None
        self._photo_parts_cache: dict = {}
        self.last_photo_part_cache_hits = 0
        self.debug_raw_output = os.getenv("LEMURU_RUNTIME_DIAGNOSTICS", "false").strip().lower() in {"1", "true", "yes", "on"}
        self.checkpoint_sha256: str | None = None
        self.checkpoint_sha256_full: str | None = None
        self.checkpoint_integrity = "unresolved"
        self._lock = RLock()

    @property
    def name(self) -> str:
        if self.active_model_name:
            return self.active_model_name
        checkpoint = self.model_path.name if self.model_path else "checkpoint unresolved"
        return f"YOLO quality part detector ({checkpoint})"

    @property
    def weights_path(self) -> Path | None:
        return self.model_path

    def _resolve_device(self) -> str | int:
        requested = self.requested_device.strip().lower()
        if requested in {"", "auto"}:
            return self.compute.device
        if requested == "cpu":
            return "cpu"
        if requested.startswith("cuda"):
            return self.compute.device
        if requested.isdigit():
            return self.compute.device if self.compute.device.startswith("cuda") else "cpu"
        raise YoloQualityModelLoadError("FISH_QUALITY_DEVICE must be 'auto', 'cpu', a CUDA device, or a numeric GPU index.")

    @model_load
    def load(self) -> bool:
        if self.model is not None and (self.adapter is None or self.adapter.is_loaded):
            return True
        if self.model_path is None:
            self.error = "Model 2 checkpoint is unresolved. Place last.pt in models/fish_quality/weights/ or set FISH_QUALITY_MODEL_PATH."
            return False
        if not self.model_path.is_file():
            self.error = f"Model 2 checkpoint was not found: {self.model_path}. Set FISH_QUALITY_MODEL_PATH to an existing local checkpoint."
            return False
        try:
            from src.inference.model_registry import get_model_registry
            from src.inference.model_adapters import create_part_adapter

            self.device = self._resolve_device()
            registry = get_model_registry()
            selected = registry.get_model(self.active_model_id) if self.active_model_id else None
            entry = registry.find_model_by_checkpoint_path(self.model_path)
            if self._explicit_model_id and (selected is None or entry is None or selected.id != entry.id):
                raise YoloQualityModelLoadError(f"Model ID {self.active_model_id!r} does not match checkpoint path {self.model_path}.")
            if entry is not None:
                compatible, reason = registry.validate_compatibility(entry.id, "model2_grading")
                if not compatible:
                    raise YoloQualityModelLoadError(reason or f"Model {entry.id!r} is not compatible with grading.")
                if selected is not None and selected.id != entry.id:
                    LOGGER.warning("[MODEL 2] Checkpoint path selects %s instead of persisted model %s.", entry.id, selected.id)
            if entry is None:
                from src.inference.model_registry import ModelEntry
                if self.model_path.suffix.lower() != ".pt":
                    raise YoloQualityModelLoadError("An unregistered Model 2 checkpoint must be a YOLO .pt file.")
                entry = ModelEntry(
                    id="custom_model2",
                    role="model2_part_quality",
                    display_name=f"Custom ({self.model_path.name})",
                    name=self.model_path.name,
                    path=str(self.model_path),
                    sha256=None,
                    size_bytes=self.model_path.stat().st_size if self.model_path.exists() else 0,
                    architecture="YOLO detection",
                    framework="ultralytics",
                    task="detect",
                    input_size=self.image_size,
                    classes=12,
                    class_names=dict(SOURCE_CLASSES),
                    adapter="yolo_detection",
                )
            checksum, integrity = self._verify_checkpoint(entry, self.model_path)
            adapter = create_part_adapter(entry, self.model_path, model_factory=self._model_factory)
            if not adapter.load(device=self.device, fp16=self.fp16):
                self.error = adapter.error
                return False

            self.adapter = adapter
            self.model = getattr(adapter, "model", adapter)
            self.active_model_id = entry.id
            self.active_model_name = entry.display_name
            if entry.model_version == "V3" and entry.role == "model2_part_quality" and not self._explicit_image_size:
                self.image_size = entry.input_size
            self.class_names = dict(SOURCE_CLASSES)
            self.error = None
            self.checkpoint_sha256_full = checksum
            self.checkpoint_sha256 = checksum[:12]
            self.checkpoint_integrity = integrity
            LOGGER.info(
                "[MODEL 2] active_model_id=%s requested_device=%s resolved_device=%s class_mapping=%s",
                self.active_model_id,
                self.requested_device,
                self.device,
                self.class_names,
            )
            return True
        except YoloQualityModelLoadError as exc:
            self.error = str(exc)
            return False
        except Exception as exc:
            self.error = f"Unable to load Model 2 as a local quality detector. Details: {exc}"
            return False

    @staticmethod
    def _verify_checkpoint(entry: Any, path: Path) -> tuple[str, str]:
        """Hash once before loading; registered identities must match their bytes."""
        registered_classes = getattr(entry, "class_names", None)
        if registered_classes is not None:
            try:
                mapped_classes = {int(index): str(name) for index, name in registered_classes.items()}
            except (AttributeError, TypeError, ValueError) as exc:
                raise YoloQualityModelLoadError("Invalid Model 2 registry class mapping.") from exc
            if mapped_classes != SOURCE_CLASSES:
                raise YoloQualityModelLoadError("Model 2 registry class mapping differs from the supported grading classes.")
        strict = os.getenv("FISH_STRICT_MODEL_INTEGRITY", "0").strip().lower() in {"1", "true", "yes", "on"}
        expected = getattr(entry, "sha256", None)
        if not expected:
            if strict:
                raise YoloQualityModelLoadError("Strict model integrity requires a registered checkpoint with a known SHA-256; unregistered or unhashed models are not allowed.")
            LOGGER.warning("[MODEL 2] Checkpoint %s has no registered SHA-256 and is unverified.", path)
        checksum = full_sha256(path)
        if checksum is None:
            raise YoloQualityModelLoadError(f"Cannot hash Model 2 checkpoint: {path}")
        if expected and (not isinstance(expected, str) or len(expected.strip()) != 64 or checksum != expected.strip().lower()):
            raise YoloQualityModelLoadError(f"Model 2 SHA-256 mismatch for {path.name}; registry identity cannot be verified.")
        return checksum, "verified" if expected else ("unverified_custom" if entry.id == "custom_model2" else "unverified_registry")

    def switch_model(self, model_id: str) -> None:
        """Switch active Model 2 to another validated compatible model checkpoint."""
        from src.inference.model_registry import get_model_registry
        from src.inference.model_adapters import create_part_adapter

        with self._lock:
            if model_id == self.active_model_id and self.model is not None:
                return
        registry = get_model_registry()
        compatible, reason = registry.validate_compatibility(model_id, "model2_grading")
        if not compatible:
            raise ValueError(reason or f"Model '{model_id}' is not compatible with Model 2 grading.")

        entry = registry.get_model(model_id)
        if entry is None:
            raise ValueError(f"Unknown model ID: {model_id}")

        new_path = registry.resolve_checkpoint_path(entry)
        if not new_path.is_file():
            raise FileNotFoundError(f"Model checkpoint not found: {new_path}")

        with self._lock:
            if model_id == self.active_model_id and self.model is not None:
                return
            old_adapter = self.adapter
            device = self.device if self.device != "unresolved" else self._resolve_device()
            new_adapter = create_part_adapter(entry, new_path, model_factory=self._model_factory)
            previous_evidence = (dict(self._grading_engine._tracks), dict(self._best_frame_selector._best_by_track),
                                 dict(self._best_crop_data), dict(self._finalized_best_frames), dict(self._feature_windows),
                                 dict(self._head_rejection_samples), dict(self._crop_retry_frames))
            try:
                checksum, integrity = self._verify_checkpoint(entry, new_path)
                if not new_adapter.load(device=device):
                    raise RuntimeError(new_adapter.error or f"Failed to load model {model_id}")
                replacement_model = getattr(new_adapter, "model", new_adapter)
                replacement_id, replacement_name, replacement_size = entry.id, entry.display_name, entry.input_size
                self.reset_tracks()
                registry.persist_model2_selection(model_id)
            except Exception:
                (self._grading_engine._tracks, self._best_frame_selector._best_by_track,
                 self._best_crop_data, self._finalized_best_frames, self._feature_windows,
                 self._head_rejection_samples, self._crop_retry_frames) = previous_evidence
                try:
                    new_adapter.unload()
                except Exception as exc:
                    LOGGER.warning("Could not cleanly unload rejected model adapter: %s", exc)
                raise

            self.adapter = new_adapter
            self.model = replacement_model
            self.model_path = new_path
            self.active_model_id = replacement_id
            self.active_model_name = replacement_name
            self.image_size = replacement_size
            self.checkpoint_sha256_full = checksum
            self.checkpoint_sha256 = checksum[:12]
            self.checkpoint_integrity = integrity
            self.error = None
            self.last_raw_parts = ()
            self.last_selected_parts = ()
            self._photo_parts_cache.clear()
            self._photo_parts_cache_key = None
            if old_adapter is not None:
                try:
                    old_adapter.unload()
                except Exception as exc:
                    LOGGER.warning("Could not cleanly unload previous model adapter: %s", exc)
            LOGGER.info("[MODEL 2] Switched active model to: %s (%s)", entry.id, entry.display_name)

    def infer_crop(self, image: np.ndarray) -> list[PartDetection]:
        """Infer parts for a single image crop without running the grading engine."""
        selected, _ = self._infer_parts(image)
        return selected

    @staticmethod
    def _part_detections(result: Any, width: int, height: int, threshold: float) -> list[PartDetection]:
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            return []
        names = validate_yolo_quality_class_mapping(getattr(result, "names", SOURCE_CLASSES))
        parts: list[PartDetection] = []
        for box in boxes:
            class_id = int(box.cls.item()) if getattr(box, "cls", None) is not None else -1
            confidence = float(box.conf.item()) if getattr(box, "conf", None) is not None else float("nan")
            if class_id not in names or not np.isfinite(confidence) or confidence < threshold:
                continue
            xyxy = np.asarray(box.xyxy[0].tolist(), dtype=float).reshape(-1)
            if xyxy.size != 4:
                continue
            bounded = clamp_bbox(tuple(float(value) for value in xyxy), width, height)
            if bounded is not None:
                parts.append(PartDetection.from_source_class(class_id, confidence, bounded))
        return parts

    def set_debug_raw_output(self, enabled: bool) -> None:
        """Expose low-confidence detector output only for an explicit debug run."""
        self.debug_raw_output = bool(enabled)

    @timed("model2_predict")
    def _infer_parts(self, image: np.ndarray, *, image_size: int | None = None) -> tuple[list[PartDetection], list[PartDetection]]:
        self.last_inference_was_first = getattr(self, "first_inference_pending", False)
        self.first_inference_pending = False
        height, width = image.shape[:2]
        eval_floor = 0.001 if self.debug_raw_output else self.confidence_threshold
        with self._lock:
            if self.adapter is not None and self.adapter.is_loaded:
                selected, raw = self.adapter.predict(
                    image=image,
                    conf_threshold=self.confidence_threshold,
                    image_size=image_size or self.image_size,
                    debug_raw=self.debug_raw_output,
                )
                self.last_inference_seconds = self.adapter.last_inference_seconds
                self.last_model2_stages = dict(getattr(self.adapter, "last_stage_ms", {}) or {})
            elif self.model is not None:
                started = timed_start(str(self.device))
                options = {"source": image, "conf": eval_floor, "imgsz": image_size or self.image_size, "device": self.device, "verbose": False}
                if self.fp16:
                    options["half"] = True
                results = self.model.predict(**options)
                self.last_inference_seconds = timed_elapsed(started, str(self.device))
                raw = self._part_detections(results[0], width, height, eval_floor) if results else []
                selected = [part for part in raw if part.confidence >= self.confidence_threshold]
            else:
                raise YoloQualityModelInferenceError(self.error or "Model 2 is not loaded.")

            self.last_raw_parts, self.last_selected_parts = tuple(raw), tuple(selected)
        return selected, raw

    def _infer_photo_parts(self, image, pixel_digest, *, image_size=None):
        """Reuse immutable model output for exactly matching pixels within one upload."""
        key = (pixel_digest, image.shape, image.dtype.str, image_size or self.image_size)
        cached = self._photo_parts_cache.get(key)
        if cached is not None:
            self.last_photo_part_cache_hits += 1
            self.last_inference_seconds = 0.
            self.last_selected_parts, self.last_raw_parts = cached
            return list(cached[0]), list(cached[1])
        selected, raw = self._infer_parts(image, image_size=image_size)
        if len(self._photo_parts_cache) < 5:  # original + at most four genuinely distinct photo retries
            self._photo_parts_cache[key] = (tuple(selected), tuple(raw))
        return selected, raw

    @timed("grade_observation")
    def _grade_parts(
        self,
        crop: np.ndarray,
        track_id: int,
        parts: Sequence[PartDetection],
        *,
        stabilize: bool,
        frame_id: int | str | None,
        frame_quality: Mapping[str, object] | None,
        detection_confidence: float | None,
        parent_bbox: tuple[float, float, float, float] | None,
        frame_shape: tuple[int, ...] | None,
        inference_metadata: Mapping[str, object],
        fish_mask: np.ndarray | None = None,
        fish_mask_metadata: Mapping[str, object] | None = None,
        measurement_frame: np.ndarray | None = None,
        mask_context: RuntimeMaskContext | None = None,
        model2_available: bool = True,
        original_parts: Sequence[PartDetection] | None = None,
        debug_part_cache: dict[int, dict] | None = None,
    ) -> FishQualityObservation:
        """Apply the one canonical temporal grading engine to selected parts."""

        assessment: FrameQualityAssessment | None = None
        quality_payload: dict[str, object] = dict(frame_quality or {})
        width_context = quality_payload.pop("width_context", {})
        width_context = width_context if isinstance(width_context, Mapping) else {}
        # A caller may supply only association context (full-frame mode). Keep
        # measuring the parent crop in that case. An explicit usable/frame
        # quality payload remains authoritative for replay and tests.
        if frame_quality is None or "usable" not in quality_payload:
            assessment = assess_frame_quality(
                crop,
                detection_confidence=detection_confidence,
                bbox=parent_bbox,
                frame_shape=frame_shape,
                frame_id=frame_id,
                config=self._frame_quality_config,
            )
            quality_payload = {**assessment.to_dict(), **quality_payload}
        best_frame: dict[str, object] | None = None
        if assessment is not None and (not stabilize or track_id not in self._finalized_best_frames):
            # Still-image calls use an isolated candidate so separate uploads
            # with local index 1 never share representative-frame state.
            selector = self._best_frame_selector if stabilize else BestFrameSelector(self._frame_quality_config)
            selected = selector.consider(
                track_id=track_id,
                frame_id=frame_id,
                assessment=assessment,
                visible_regions=sorted({part.region for part in parts}),
            )
            if selected is not None:
                best_frame = selected.to_dict()
                if stabilize and selected.best_frame_id == frame_id and self._grading_engine.config.save_best_fish_crop:
                    self._best_crop_data[track_id] = (crop.copy(), tuple(parts), selected)
        elif stabilize and track_id in self._finalized_best_frames:
            best_frame = dict(self._finalized_best_frames[track_id])
        # Reuse detector boxes at original image scale. Crop padding and integer
        # ROI bounds must never become the whole-fish dimensions in the ratio.
        supplied_bounds = inference_metadata.get("crop_bounds", width_context.get("crop_bounds"))
        bounds = self._validated_width_crop_bounds(supplied_bounds, crop.shape, frame_shape)
        origin_source = "explicit_crop_bounds" if bounds is not None else "unverified"
        if supplied_bounds is None and bounds is None and parent_bbox is not None and frame_shape is not None:
            # Direct callers can omit redundant bounds when the exact existing
            # crop_fish floor/ceil/padding geometry reproduces this ROI. A size
            # mismatch remains unverified; no arbitrary origin is guessed.
            bounded_parent = clamp_bbox(parent_bbox, frame_shape[1], frame_shape[0])
            if bounded_parent is not None:
                candidate_bounds = (
                    max(0, int(np.floor(bounded_parent[0])) - self.roi_padding),
                    max(0, int(np.floor(bounded_parent[1])) - self.roi_padding),
                    min(frame_shape[1], int(np.ceil(bounded_parent[2])) + self.roi_padding),
                    min(frame_shape[0], int(np.ceil(bounded_parent[3])) + self.roi_padding),
                )
                bounds = self._validated_width_crop_bounds(candidate_bounds, crop.shape, frame_shape)
                if bounds is not None:
                    origin_source = "verified_parent_crop_geometry"
        coordinate_known = original_parts is not None or bounds is not None
        if original_parts is not None:
            width_parts = list(original_parts)
            origin_source = "original_frame_detections"
        elif bounds is not None:
            offset_x, offset_y = float(bounds[0]), float(bounds[1])
            width_parts = [replace(
                part,
                bbox=(part.bbox[0] + offset_x, part.bbox[1] + offset_y, part.bbox[2] + offset_x, part.bbox[3] + offset_y),
                mask=tuple((x + offset_x, y + offset_y) for x, y in part.mask) if part.mask else None,
            ) for part in parts]
        else:
            width_parts = list(parts)
        association = quality_payload.get("association", {})
        association = association if isinstance(association, Mapping) else {}
        body_crop_clipped = any(
            part.region == "Body" and (part.bbox[0] <= 0 or part.bbox[1] <= 0 or part.bbox[2] >= crop.shape[1] or part.bbox[3] >= crop.shape[0])
            for part in parts
        )
        width = analyze_body_width(
            parent_bbox, width_parts, config=self._grading_engine.body_width_config,
            detection_confidence=detection_confidence,
            parent_usable=model2_available and bool(quality_payload.get("usable", True))
            and bool(quality_payload.get("parent_usable", True)) and not bool(quality_payload.get("parent_uncertain")),
            association_reliable=coordinate_known and not bool(association.get("ambiguous") or quality_payload.get("association_ambiguous")),
            association_status="ambiguous" if association.get("ambiguous") else quality_payload.get("association_status"),
            frame_shape=frame_shape,
            clipped=body_crop_clipped or bool(quality_payload.get("frame_clipped") or quality_payload.get("out_of_frame") or quality_payload.get("parent_frame_clipped") or quality_payload.get("parent_crop_clipped")),
            overlapping=bool(width_context.get("overlapping")),
            minimum_part_confidence=self._grading_engine.config.minimum_part_confidence,
        )
        width["frame_id"] = frame_id
        width["coordinate_space"] = "original_frame" if coordinate_known else "unverified"
        width["coordinate_origin_source"] = origin_source
        width["crop_bounds"] = list(bounds) if bounds is not None else None
        width["body_bbox_coordinate_space"] = "original_frame" if coordinate_known else "crop_local_unverified"
        width["whole_bbox_coordinate_space"] = "original_frame" if parent_bbox is not None else "unavailable"
        mask_started = perf_counter()
        feature_mask = fish_mask
        feature_mask_metadata = dict(fish_mask_metadata or {})
        context_crop_bounds = None
        context_crop_matches = False
        source_crop_matches = False
        crop_ownership_blockers = []
        if (
            bounds is not None and measurement_frame is not None
            and all(float(value).is_integer() for value in bounds)
        ):
            context_crop_bounds = CropBounds(*(int(value) for value in bounds))
            expected_crop = measurement_frame[
                context_crop_bounds.y1:context_crop_bounds.y2,
                context_crop_bounds.x1:context_crop_bounds.x2,
            ]
            source_crop_matches = np.array_equal(crop, expected_crop)
            context_crop_matches = (source_crop_matches and mask_context is not None
                                    and mask_context.is_for_frame(measurement_frame)
                                    and mask_context.frame_id == frame_id
                                    and not isinstance(mask_context.frame_id, (bool, float)))
        if context_crop_matches:
            adaptive = getattr(mask_context, "adaptive_segmentation", None)
            if isinstance(adaptive, Mapping):
                quality_payload["adaptive_segmentation"] = deepcopy(dict(adaptive))
        if context_crop_matches and inference_metadata.get("mode") != "full_frame" and model2_available:
            provider = getattr(mask_context, "_experimental", None)
            parents = list(provider.parents) if provider is not None else []
            parent = next((item for item in parents if item.track_id == track_id), None)
            parent_matches = (parent is not None and parent_bbox is not None
                              and np.allclose(parent.bbox, parent_bbox, rtol=0, atol=1e-9))
            overlapping = bool(width_context.get("overlapping")) or (
                parent_matches and any(other.track_id != track_id and boxes_overlap(parent.bbox, other.bbox)
                                       for other in parents)
            )
            if overlapping:
                crop_ownership_blockers.append("overlapping_parent_boxes_without_instance_ownership")
            if association.get("ambiguous") or quality_payload.get("association_ambiguous"):
                crop_ownership_blockers.append("ambiguous_part_to_parent_association")
            reliable_crop = (parent_matches and not crop_ownership_blockers
                             and quality_payload.get("parent_usable") is not False
                             and not quality_payload.get("parent_uncertain")
                             and quality_payload.get("usable", True))
            if reliable_crop:
                # Crop inference runs after the frame's SAM proposals. Feed its
                # newly detected anatomy back into the same ownership checks;
                # otherwise the initial no-parts result permanently withholds
                # even a usable mask. Preserve every neighboring parent and
                # earlier crop's native-coordinate observations. prepare_instances
                # reuses the existing SAM generation when pixels/prompts agree.
                combined_parts = list(provider.parts)
                for part in width_parts:
                    if part not in combined_parts:
                        combined_parts.append(part)
                try:
                    if len(combined_parts) > len(provider.parts):
                        mask_context.prepare_instances(parents, combined_parts,
                            trusted_parts=provider.trusted_parts,
                            reviewed_instances=provider.reviewed_instances,
                            ownership_only=True, additional_parts=True)
                    feature_mask, feature_mask_metadata = mask_context.get(track_id, context_crop_bounds)
                except Exception as error:
                    LOGGER.warning("Fish %s crop ownership update failed: %s", track_id, error)
                    crop_ownership_blockers.append("crop_anatomical_ownership_processing_failed")
                    feature_mask, feature_mask_metadata = None, {
                        "status": "unavailable", "reason": "Crop anatomical ownership processing failed.",
                        "error_type": type(error).__name__, "parent_isolation_reliable": False,
                    }
        if crop_ownership_blockers:
            fish_mask = None
            feature_mask = None
            feature_mask_metadata.update(
                status="unavailable", parent_isolation_reliable=False,
                parent_isolation_reasons=crop_ownership_blockers,
            )
        if feature_mask is None and context_crop_matches and not crop_ownership_blockers:
            try:
                if inference_metadata.get("mode") == "full_frame" and parent_bbox is not None and not width_context.get("overlapping"):
                    # Full-frame mode previously had no texture mask. Derive
                    # that new diagnostic from the same parent's padded mask
                    # using explicit native-pixel coordinates and validation.
                    feature_mask, feature_mask_metadata = mask_context.get_projected(
                        track_id, measurement_crop_bounds(measurement_frame, parent_bbox), context_crop_bounds,
                        frame=measurement_frame, target_crop=crop,
                        maximum_secondary_component_fraction=self._fish_geometry_config.maximum_secondary_component_fraction,
                        minimum_source_retained_fraction=self._fish_geometry_config.minimum_part_inside_fraction,
                    )
                else:
                    feature_mask, feature_mask_metadata = mask_context.get(track_id, context_crop_bounds)
            except Exception as error:
                # Optional segmentation cannot discard an existing weighted
                # verdict. Damage/texture remain explicitly unavailable.
                LOGGER.warning("Fish %s feature mask failed: %s", track_id, error)
                feature_mask_metadata = {
                    "status": "unavailable", "reason": "Runtime foreground mask processing failed.",
                    "error_type": type(error).__name__,
                }
        mask_seconds = perf_counter() - mask_started
        if feature_mask is None and not feature_mask_metadata:
            feature_mask_metadata = {
                "status": "unavailable",
                "reason": "No foreground mask with a verified source crop was supplied.",
            }
        if str(feature_mask_metadata.get("source", "")).startswith("runtime_"):
            isolation_reasons = []
            if width_context.get("overlapping"):
                isolation_reasons.append("overlapping_parent_boxes_without_instance_ownership")
            if association.get("ambiguous") or quality_payload.get("association_ambiguous"):
                isolation_reasons.append("ambiguous_part_to_parent_association")
            source_metadata = feature_mask_metadata.get("source_mask_metadata", {})
            source_metadata = source_metadata if isinstance(source_metadata, Mapping) else {}
            secondary_fraction = feature_mask_metadata.get("raw_second_component_fraction", source_metadata.get("raw_second_component_fraction", 0))
            if isinstance(secondary_fraction, (int, float)) and secondary_fraction > self._fish_geometry_config.maximum_secondary_component_fraction:
                isolation_reasons.append("multiple_foreground_components")
            if quality_payload.get("parent_usable") is False or quality_payload.get("parent_uncertain"):
                isolation_reasons.append("parent_detection_unreliable")
            feature_mask_metadata.update(parent_isolation_reliable=not isolation_reasons,
                                         parent_isolation_reasons=isolation_reasons)
        # Silhouette metrology is evidence only. It never becomes an input to
        # the legacy bounding-box score or the original weighted decision.
        geometry_parts = list(parts)
        if original_parts is not None and bounds is not None:
            # Grading/rendering clamp boxes to their ROI. Metrology must still
            # see a Body that crosses its parent boundary and reject ownership.
            geometry_parts = [replace(
                part, bbox=(part.bbox[0] - bounds[0], part.bbox[1] - bounds[1],
                            part.bbox[2] - bounds[0], part.bbox[3] - bounds[1]),
                mask=tuple((x - bounds[0], y - bounds[1]) for x, y in part.mask) if part.mask else None,
            ) for part in original_parts]
        geometry_context_reasons = list(crop_ownership_blockers)
        if quality_payload.get("usable") is False:
            geometry_context_reasons.append("source_frame_unusable")
        if quality_payload.get("parent_usable") is False or quality_payload.get("parent_uncertain"):
            geometry_context_reasons.append("parent_detection_unreliable")
        if context_crop_bounds is not None and not source_crop_matches:
            geometry_context_reasons.append("source_crop_pixels_mismatch")
        if mask_context is not None and measurement_frame is not None and not mask_context.is_for_frame(measurement_frame):
            geometry_context_reasons.append("source_mask_context_frame_mismatch")
        if mask_context is not None and measurement_frame is None:
            geometry_context_reasons.append("source_mask_context_frame_unverified")
        geometry_confidence_threshold = self._grading_engine.config.minimum_detection_confidence
        if detection_confidence is not None and geometry_confidence_threshold is not None and detection_confidence < geometry_confidence_threshold:
            geometry_context_reasons.append("parent_detection_below_threshold")
        geometry_mask_metadata = {
            **feature_mask_metadata, "expected_parent_id": track_id,
            "context_reliability_reasons": geometry_context_reasons,
            "head_occluded": quality_payload.get("head_occluded") is True or quality_payload.get("occluded") is True,
            "head_out_of_frame": quality_payload.get("head_out_of_frame") is True,
            "explicit_native_clipping": quality_payload.get("out_of_frame") is True
            or quality_payload.get("parent_frame_clipped") is True,
        }
        if any(quality_payload.get(key) for key in (
            "frame_clipped", "out_of_frame", "parent_frame_clipped", "parent_crop_clipped",
        )):
            native_extent = feature_mask_metadata.get("full_frame_foreground_bbox")
            native_size = feature_mask_metadata.get("native_frame_shape")
            native_inside = (mask_context is not None and mask_context.backend == "mobilesam_experimental"
                             and isinstance(native_extent, (list, tuple)) and len(native_extent) == 4
                             and isinstance(native_size, (list, tuple)) and len(native_size) == 2
                             and native_extent[0] > 0 and native_extent[1] > 0
                             and native_extent[2] < native_size[1] and native_extent[3] < native_size[0])
            geometry_mask_metadata["parent_bbox_frame_contact"] = True
            if not native_inside:
                geometry_mask_metadata["clipped"] = True
        supporting_config = self._grading_engine.supporting_fusion_config
        feature_source = dict(quality_payload.get("source_context") or width_context.get("source_context") or {})
        from src.inference.feature_runtime import measurement_plan
        sampling = quality_payload.get("adaptive_segmentation") or {}
        native_backend = context_crop_matches and mask_context.backend == "mobilesam_experimental"
        adaptive_deferral = stabilize and context_crop_matches and sampling.get("backend") == "geometry_only"
        scoring_available = (supporting_config.mode != "assisted" or
                             (native_backend or adaptive_deferral) and feature_source.get("apply_visible_grading", True))
        if (not stabilize and not feature_source.get("analysis_profile")) or not scoring_available:
            feature_source.setdefault("feature_measurement_profile", "research")
        work_plan = measurement_plan(supporting_config, feature_source, scoring_available=scoring_available)
        supporting_enabled = bool(work_plan["families"])
        assisted = supporting_enabled and supporting_config.mode == "assisted"
        if assisted:
            quality_payload["assisted_supporting_fusion"] = True
        native_integrity_enabled = supporting_config.enabled and supporting_config.mode != "baseline"
        defer_diagnostics = work_plan["skip_optional"]
        defer_visible_diagnostics = defer_diagnostics or assisted and not work_plan["research"]
        geometry_started = perf_counter()
        body_mask, body_metadata = (mask_context.trusted_body_mask(track_id, context_crop_bounds)
                                   if mask_context is not None and context_crop_matches else (None, {}))
        diagnostic_mask, diagnostic_metadata = None, {}
        geometry_mask, measurement_metadata = feature_mask, dict(geometry_mask_metadata)
        geometry_overlap = bool(width_context.get("overlapping"))
        sam_feature_path = (not crop_ownership_blockers
                            and mask_context is not None and mask_context.backend == "mobilesam_experimental"
                            and measurement_frame is not None and context_crop_matches
                            and mask_context.is_for_frame(measurement_frame))
        if sam_feature_path and (supporting_enabled or work_plan["research"] or self._grading_engine.body_feature_enabled):
            diagnostic_mask, diagnostic_metadata = mask_context.experimental_fish_mask(track_id, context_crop_bounds)
            if supporting_enabled and diagnostic_mask is not None:
                if diagnostic_metadata.get("measurement_validated") is not True:
                    geometry_mask, raw_metadata = mask_context.head_integrity_mask(track_id, context_crop_bounds)
                    measurement_metadata = {**measurement_metadata, **raw_metadata,
                        "sampling": {"mode": "mobilesam_candidate", "estimated": True},
                        "feature_pixels_reliable": diagnostic_metadata.get("feature_pixels_reliable") is True}
                if diagnostic_metadata.get("shared_pixels_excluded") == 0:
                    geometry_overlap = False
                    measurement_metadata["bbox_overlap_resolved_by_native_masks"] = True
        try:
            geometry = timed("geometry_extraction")(analyze_fish_geometry)(
                crop, geometry_parts, parent_bbox=parent_bbox, crop_bounds=bounds,
                frame_shape=frame_shape, overlapping=geometry_overlap,
                association_reliable=coordinate_known and model2_available
                and not bool(association.get("ambiguous") or quality_payload.get("association_ambiguous")),
                fish_mask=geometry_mask, fish_mask_metadata=measurement_metadata,
                measurement_frame=measurement_frame,
                mask_context=mask_context, parent_id=track_id,
                config=self._fish_geometry_config, physical_calibration=self._physical_calibration,
                source_context=width_context.get("source_context"),
                body_mask=body_mask, body_mask_metadata=body_metadata,
            )
        except Exception as error:
            # Optional pixel diagnostics must never discard an already computed
            # weighted verdict when segmentation or metrology fails.
            LOGGER.warning("Fish %s silhouette measurement failed: %s", track_id, error, exc_info=True)
            geometry = measure_fish_geometry(None)
            geometry["reasons"].append("measurement_processing_failed")
            geometry["measurement_error_type"] = type(error).__name__
        geometry.update(frame_id=frame_id, parent_track_id=track_id)
        geometry_seconds = perf_counter() - geometry_started
        if ((mask_context is not None and mask_context.backend == "mobilesam_experimental")
                or self._grading_engine.body_width_config.reference_metric == "body_width_to_fish_length_ratio"):
            anatomical = analyze_anatomical_body_width(geometry, config=self._grading_engine.body_width_config)
            width = {**width, **anatomical, "bbox_proxy": dict(width), "anatomical_evidence": dict(anatomical)}
        if defer_diagnostics or (supporting_enabled and not work_plan["research"]):
            quality_payload["optional_measurements_deferred"] = True
        grading_started = perf_counter()
        quality_payload["fusion_geometry"] = geometry
        quality_payload["fusion_checkpoint_sha256"] = getattr(self, "checkpoint_sha256_full", None)
        # Crop mode has no independent ownership assignment across parents.
        # Two boxes inside an overlapping ROI cannot establish that both
        # regions belong to this fish. Full-frame assigned evidence retains
        # its existing per-parent association rules.
        if inference_metadata.get("mode") != "full_frame" and width_context.get("overlapping"):
            quality_payload["association_ambiguous"] = True
        # Geometry recovery is needed only when the primary detector misses
        # anatomy. Source-bound expert evidence can also contradict a detection.
        required_present = {part.region for part in parts
                            if part.confidence > 0 and part.confidence >= self._grading_engine.config.minimum_part_confidence}
        quality_payload["anatomical_input_context"] = {"fish_id": track_id, "frame_id": frame_id,
                                                       "crop_bounds": list(bounds) if bounds is not None else None}
        if measurement_frame is not None and not source_crop_matches:
            quality_payload["source_pixels_mismatch"] = True
        if mask_context is not None and measurement_frame is not None and not context_crop_matches:
            quality_payload["evidence_identity_mismatch"] = True
        source = dict(quality_payload.get("source_context") or width_context.get("source_context") or {})
        recover_anatomy = model2_available and not {"Head", "Body"}.issubset(required_present)
        if recover_anatomy:
            secondary_mask, secondary_metadata = feature_mask, geometry_mask_metadata
            if sam_feature_path:
                try:
                    secondary_mask, secondary_metadata = mask_context.anatomical_candidate(track_id, context_crop_bounds)
                except Exception as error:
                    LOGGER.warning("Fish %s anatomy candidate unavailable: %s", track_id, error)
                    secondary_mask, secondary_metadata = None, {"reason": "Anatomical segmentation candidate processing failed."}
            try:
                quality_payload["anatomical_geometry"] = inspect_silhouette(
                    secondary_mask, secondary_metadata,
                    [part for part in parts if part.confidence >= self._grading_engine.config.minimum_part_confidence],
                    fish_id=track_id, frame_id=frame_id,
                )
            except Exception as error:
                LOGGER.warning("Fish %s anatomical geometry unavailable: %s", track_id, error)
                quality_payload["anatomical_geometry"] = {"status": "unavailable", "orientation": "UNCERTAIN",
                    "reason": "Silhouette verification failed; no anatomical absence can be inferred.", "error_type": type(error).__name__}
            quality_payload["overlapping"] = geometry_overlap
        if recover_anatomy or os.getenv("FISH_ANATOMICAL_EVIDENCE_PATH"):
            if source_crop_matches:
                source.setdefault("source_id", "inspection_frame")
                if not source.get("frame_pixels_sha256"):
                    source["frame_pixels_sha256"] = hashlib.sha256(memoryview(np.ascontiguousarray(measurement_frame))).hexdigest()
            quality_payload["source_context"] = source
            records, catalog_status = load_anatomical_evidence(fish_id=track_id, frame_id=frame_id, source=source)
            supplied_records = quality_payload.get("anatomical_evidence", [])
            quality_payload["anatomical_evidence"] = (list(supplied_records) if isinstance(supplied_records, (list, tuple)) else []) + records
            quality_payload["anatomical_catalog"] = catalog_status
        use_owned_region_diagnostics = sam_feature_path and (supporting_enabled or diagnostic_mask is not None)
        inspection = None
        from src.inference.inspection_runtime import inspect_model_observation, TrackMeasurements
        inspection_context = None if crop_ownership_blockers else mask_context
        if not defer_visible_diagnostics and os.getenv("TAMBAN_SUPPORTING_MODE", "").strip().lower() != "measure_only":
            try:
                inspection = inspect_model_observation(crop, parts, feature_mask=feature_mask, metadata=geometry_mask_metadata,
                    mask_context=inspection_context, track_id=track_id, frame_id=frame_id, bounds=bounds, frame_shape=frame_shape,
                    profile="conveyor" if stabilize else "image")
                if (not use_owned_region_diagnostics and not self._grading_engine.fusion_calibration
                        and inspection["color"]["calculated"]):
                    quality_payload["scoped_pixel_diagnostics"] = {"color":inspection["color"]["values"],"texture":inspection["texture"]["values"]}
            except Exception as error:
                LOGGER.warning("Visible pixel extraction deferred after %s", error)
        verdict: FishVerdict = self._grading_engine.evaluate(
            track_id, crop, list(parts), stabilize=stabilize, frame_id=frame_id,
            frame_quality=quality_payload, best_frame=best_frame, model2_available=model2_available,
            body_width=width,
            fish_mask=diagnostic_mask if use_owned_region_diagnostics else fish_mask,
            texture_mask=diagnostic_mask if use_owned_region_diagnostics else feature_mask,
            texture_mask_metadata=(
                {**diagnostic_metadata, "color_mask_required": True, "color_mask_metadata": {
                    **diagnostic_metadata, "body_region_validated": body_metadata.get("body_region_validated") is True,
                }} if use_owned_region_diagnostics else feature_mask_metadata
            ),
            color_region_masks={"Body": body_mask} if body_mask is not None and body_metadata.get("validated") is True else None,
            source_context=quality_payload.get("source_context") or width_context.get("source_context"),
        )
        self.last_grading_seconds = perf_counter() - grading_started
        votes = {name: round(value, 4) for name, value in verdict.weighted_scores.items()}
        analysis = verdict.to_dict()
        if stabilize and (analysis.get("temporal_stability") or {}).get("current_observation") in ("complete", "pooled"):
            analysis["quality_trace"] = {"evidence_accepted": monotonic()}
        decision_fusion = analysis.get("feature_fusion", {}).get("decision_fusion", {})
        size_contribution = decision_fusion.get("features", {}).get("size", {})
        # Measurement validation and actual grading use are separate facts.
        # Attach use only after fusion has decided; retain the original input
        # geometry in the evidence snapshot without rewriting its provenance.
        analysis["fish_geometry"] = {**geometry, "used_for_grading": size_contribution.get("used_for_grading") is True}
        if size_contribution.get("used_for_grading") is True:
            analysis["fish_geometry"]["grading_contribution"] = {
                "source": "calibrated_decision_fusion", "family": "size",
                "calibration_id": decision_fusion.get("calibration_id"),
                "effective_weight": decision_fusion["effective_weights"]["size"],
                "weighted_class_contributions": deepcopy(size_contribution["weighted_class_contributions"]),
                "class_support_delta": deepcopy(size_contribution["class_support_delta"]),
                "candidate_grade": decision_fusion.get("contribution_target_grade"),
                "final_grade": decision_fusion.get("final_fused_prediction"),
            }
        model1_source = (feature_source.get('model1_detections') or {}).get(track_id)
        if model1_source:
            analysis['model1_detection'] = dict(model1_source)
        analysis["measurement_execution"] = {"optional_measurements_deferred": defer_diagnostics or defer_visible_diagnostics,
            "requested_profile": feature_source.get("analysis_profile") or feature_source.get("performance_profile"),
            "grading_profile": work_plan["profile"],
            "performance_profile": feature_source.get("performance_profile"), **work_plan}
        native_timings = {}
        support_started = perf_counter()
        color_reference = supporting_config.white_balance_references.get(feature_source.get("source_id"))
        if sam_feature_path and not defer_diagnostics:
            from src.inference.body_feature_measurements import measure_body_window
            observed_body, observed_body_meta = mask_context.experimental_body_mask(track_id, context_crop_bounds)
            geometry_body, geometry_meta = observed_body, observed_body_meta
            if supporting_config.body_first:
                from src.inference.anatomy_segmenter import verified_body_pixels
                observed_body, observed_body_meta = verified_body_pixels(
                    mask_context._experimental, observed_body, observed_body_meta, geometry_parts, context_crop_bounds)
            observed_body_meta = {**observed_body_meta,
                "context_reliability_reasons": geometry_context_reasons,
                "feature_mask_blockers": list(observed_body_meta.get("feature_mask_blockers") or [])+geometry_context_reasons}
            try:
                needs_body_features = work_plan['supplementary_body'] or assisted and diagnostic_mask is None
                analysis["body_feature_measurements"] = (measure_body_window(crop, observed_body, observed_body_meta)
                    if needs_body_features else {'mask_metadata': observed_body_meta, 'features': {},
                        'reason': 'supplementary_native_diagnostics_deferred'})
            except Exception as error:
                # A failed optional pixel calculation cannot erase the
                # already-computed anatomical verdict or approve a feature.
                from src.inference.body_feature_measurements import BODY_METHODS
                LOGGER.warning('Fish %s Body measurements failed: %s', track_id, error, exc_info=True)
                analysis['body_feature_measurements'] = {'mask_metadata': observed_body_meta,
                    'error': {'type': type(error).__name__, 'message': str(error)}, 'features': {
                        name: {'measurement_method': method, 'measurement_reliable': False,
                            'measurement_reason': 'body_measurement_processing_failed', 'raw_measurements': {}}
                        for name, method in BODY_METHODS.items()}}
            if observed_body is None:
                for feature in analysis['body_feature_measurements']['features'].values():
                    feature['measurement_reason'] = observed_body_meta.get('reason') or 'body_owned_pixels_unavailable'
            else:
                from src.inference.scoped_body_geometry import measure_scoped_body
                assigned_body = [part for part in parts if part.region == 'Body']
                if ('color' in work_plan['families'] and supporting_config.mode in {'assisted', 'experimental'}
                        and len(assigned_body) == 1 and not body_crop_clipped):
                    from src.inference.owned_color_profile import measure_owned_body_highlights
                    body_highlights = measure_owned_body_highlights(crop, observed_body, observed_body_meta, assigned_body[0])
                    if body_highlights:
                        analysis['body_feature_measurements']['body_highlights'] = body_highlights
                try:
                    analysis['scoped_body_geometry'] = timed("body_geometry")(measure_scoped_body)(
                        geometry_body, {**geometry_meta, "context_reliability_reasons": geometry_context_reasons,
                                        "feature_mask_blockers": observed_body_meta["feature_mask_blockers"]},
                        assigned_body[0] if len(assigned_body) == 1 else None,
                        context_crop_bounds)
                except (ValueError, cv2.error, np.linalg.LinAlgError):
                    LOGGER.debug('Scoped Body geometry unavailable for fish %s', track_id, exc_info=True)
            from src.inference.body_visualization import publish_body_visualizations
            if work_plan['diagnostic_overlays']:
                analysis.update(publish_body_visualizations(analysis['body_feature_measurements'], context_crop_bounds,
                    mask_context.frame_id, track_id, image_bgr=crop, body_mask=observed_body))
        if (mask_context is not None and mask_context.backend == 'mobilesam_experimental'
                and not defer_diagnostics
                and measurement_frame is not None and mask_context.is_for_frame(measurement_frame)):
            from src.inference.whole_fish_measurements import analyze_whole_fish_context
            # Use native frame bounds, independently of Model 2 parts and the
            # parent inference crop. A detector ROI may cut off SAM endpoints.
            source_blockers = [reason for reason in geometry_context_reasons if reason != 'source_frame_unusable']
            analysis.update(timed("native_measurements_and_normalization")(analyze_whole_fish_context)(measurement_frame, mask_context, track_id,
                context_reasons=source_blockers, frame_quality={key:quality_payload[key] for key in ('usable','reason_codes') if key in quality_payload},
                plan=work_plan, timings=native_timings))
            from src.inference.anatomical_clipping import anatomical_clipping
            whole_bounds=CropBounds(0,0,measurement_frame.shape[1],measurement_frame.shape[0])
            whole_mask,whole_metadata=mask_context.whole_fish_feature_mask(track_id,whole_bounds)
            measured = analysis['whole_fish_feature_measurements']
            from src.inference.crack_screen import screen_native_surface
            with stage("crack_structure"):
                screen_native_surface(analysis, measurement_frame, whole_mask, track_id, mask_context.frame_id)
            if not work_plan['diagnostic_overlays'] and not stabilize:
                from src.inference.measurement_contract import retain_sampling_mask
                retain_sampling_mask(analysis, whole_mask, measured['mask_metadata'])
            # The assisted hierarchy can fall back to Body measurements. Do
            # this lazily on an unusable primary feature, including low light.
            if (sam_feature_path and assisted and observed_body is not None and not needs_body_features
                    and any(not (measured.get(group, {}).get(family) or {}).get('measurement_reliable')
                            for group, family in (('features', 'crack'), ('calibration_features', 'color'),
                                                  ('calibration_features', 'texture')) if family in work_plan['families'])):
                try:
                    fallback = measure_body_window(crop, observed_body, observed_body_meta)
                    analysis['body_feature_measurements'].update(fallback)
                    analysis['measurement_execution']['body_fallback'] = True
                except Exception as error:
                    analysis['body_feature_measurements']['error'] = {'type': type(error).__name__}
            owned_native=[row.part for row in getattr(mask_context._experimental,'associations',())
                if getattr(row,'status',None)=='ASSIGNED' and getattr(row,'track_id',None)==track_id]
            analysis['whole_fish_feature_measurements']['anatomical_clipping']=anatomical_clipping(whole_mask,owned_native,
                {**whole_metadata,'native_frame_shape':list(measurement_frame.shape[:2])})
            if supporting_enabled and supporting_config.mode in {'assisted', 'experimental'}:
                from src.inference.owned_color_profile import measure_owned_color
                whole_measurement = analysis['whole_fish_feature_measurements']
                profile = measure_owned_color(measurement_frame, whole_mask, whole_measurement['mask_metadata'], color_reference)
                if profile:
                    whole_measurement['experimental_color_profile'] = profile
                if (not profile or supporting_config.body_first) and sam_feature_path and observed_body is not None:
                    analysis['body_feature_measurements']['experimental_color_profile'] = measure_owned_color(
                        crop, observed_body, observed_body_meta, color_reference)
            if (not analysis.get('scoped_body_geometry', {}).get('measurement_reliable')
                    and not analysis['whole_fish_feature_measurements']['features']['size']['measurement_reliable']
                    and not source_blockers):
                from src.inference.scoped_body_geometry import measure_visible_torso
                try:
                    visible = measure_visible_torso(whole_mask, whole_metadata, whole_bounds)
                    if visible.get('measurement_reliable'):
                        analysis['scoped_body_geometry'] = visible
                except (ValueError, cv2.error, np.linalg.LinAlgError):
                    LOGGER.debug('Visible torso geometry unavailable for fish %s', track_id, exc_info=True)
        elif sam_feature_path and defer_diagnostics:
            bounds_in_frame = CropBounds(0, 0, measurement_frame.shape[1], measurement_frame.shape[0])
            _, owner = mask_context.whole_fish_feature_mask(track_id, bounds_in_frame)
            reasons = list(geometry_context_reasons)
            analysis["whole_fish_feature_measurements"] = {
                "features": {}, "status": "deferred", "reason": "realtime_profile_optional_measurements_deferred",
                "mask_metadata": {**owner, "frame_id": mask_context.frame_id,
                                  "context_reliability_reasons": reasons,
                                  "feature_mask_blockers": list(owner.get("feature_mask_blockers") or [])+reasons},
            }
        supporting_measurement_seconds = perf_counter()-support_started if sam_feature_path else None
        segmentation_report = (mask_context.segmentation_report(track_id, include_visuals=feature_source.get("analysis_profile") != "quick")
                               if mask_context is not None else None)
        if segmentation_report is not None:
            analysis["segmentation"] = segmentation_report
        analysis["fish_mask"] = {
            **feature_mask_metadata,
            "status": feature_mask_metadata.get("status", "provided_for_features" if feature_mask is not None else "unavailable"),
            "frame_id": feature_mask_metadata.get("frame_id", frame_id),
            "observation_frame_id": frame_id, "parent_track_id": track_id,
            "crop_bounds": list(bounds) if bounds is not None else None,
            "coordinate_space": "crop_local_native_pixels" if bounds is not None else "unverified_crop",
            "scope": "current_parent_crop", "measurement_validated": feature_mask_metadata.get("measurement_validated") is True,
            "mask_validated_for_cracks": False,
        }
        if mask_context is not None and measurement_frame is not None and mask_context.is_for_frame(measurement_frame):
            analysis["mask_context"] = mask_context.diagnostics()
        feature_timings = getattr(self._grading_engine, "last_feature_timings", {}) or {}
        color_seconds = feature_timings.get("color_processing_seconds")
        texture_seconds = feature_timings.get("texture_processing_seconds")
        feature_seconds = feature_timings.get("feature_processing_seconds")
        if inspection is not None:
            pixel_timing=inspection.get("performance",{})
            color_seconds=(color_seconds or 0.)+pixel_timing.get("color_ms",0)/1000
            texture_seconds=(texture_seconds or 0.)+pixel_timing.get("texture_ms",0)/1000
            feature_seconds=(feature_seconds or 0.)+pixel_timing.get("total_ms",0)/1000
        analysis["performance"] = {
            "model2_inference_ms": round(self.last_inference_seconds * 1000, 3) if self.last_inference_seconds is not None else None,
            "model2_crop_retry_ms": (association.get('crop_recovery') or {}).get('inference_ms',0.),
            "grading_engine_ms": round(self.last_grading_seconds * 1000, 3) if self.last_grading_seconds is not None else None,
            "mask_preprocessing_ms": round(mask_seconds * 1000, 3),
            "mask_lookup_total_ms": round(mask_seconds * 1000, 3),
            "geometry_processing_ms": round(geometry_seconds * 1000, 3),
            "hsv_processing_ms": (
                round(self._grading_engine.last_hsv_processing_seconds * 1000, 3)
                if self._grading_engine.last_hsv_processing_seconds is not None else None
            ),
            **native_timings,
            "color_processing_ms": round((milliseconds(color_seconds) or 0) + native_timings["native_color_ms"], 3)
            if "native_color_ms" in native_timings else milliseconds(color_seconds),
            "texture_processing_ms": milliseconds(texture_seconds),
            "feature_processing_ms": milliseconds(feature_seconds),
            "supporting_measurement_ms": milliseconds(supporting_measurement_seconds),
            "grading_policy_ms": milliseconds(max(0.0, self.last_grading_seconds - feature_seconds))
            if isinstance(feature_seconds, (int, float)) and self.last_grading_seconds is not None else None,
            "feature_context": feature_timings.get("context", {}),
            "scope": "current_fish_observation",
            "model2_inference_scope": "shared_frame" if inference_metadata.get("mode") == "full_frame" else "current_fish_crop",
            "timing_relationships": {**TIMING_RELATIONSHIPS,
                "color_processing_ms": "Includes native_color_ms within supporting_measurement_ms and any legacy extraction. Use stage_profile for totals.",
                "hsv_processing_ms": "Legacy alias for color-only extraction; texture is reported separately.",
                "mask_preprocessing_ms": "Legacy fish field includes mask lookup and extraction; use frame_performance for the separated stages."},
        }
        analysis["model2_evidence"] = {
            "model_id": self.active_model_id or (self.entry.id if hasattr(self, "entry") else None),
            "model_name": self.active_model_name or self.name,
            "checkpoint_name": self.model_path.name if self.model_path else None,
            "checkpoint_sha256": self.checkpoint_sha256,
            "checkpoint_sha256_full": self.checkpoint_sha256_full,
            "checkpoint_integrity": self.checkpoint_integrity,
            "available": model2_available,
            "detector_threshold": self.confidence_threshold,
            "part_evidence_threshold": self._grading_engine.config.minimum_part_confidence,
            "final_verdict_threshold": self._grading_engine.config.active_final_threshold(),
            # Kept for existing readers; this is raw detector confidence, not
            # a fish-grade probability or the final support threshold.
            "confidence_threshold": self.confidence_threshold,
            "note": "Model 2 values are detector evidence/support scores, not calibrated whole-fish class probabilities.",
        }
        analysis["traceability"] = {
            "model2_id": self.active_model_id or (self.entry.id if hasattr(self, "entry") else None),
            "model2_name": self.active_model_name or self.name,
            "model2_checkpoint": self.model_path.name if self.model_path else None,
            "model2_checkpoint_sha256": self.checkpoint_sha256,
            "grading_config_version": self._grading_engine.config.config_version,
            "part_weights": {"Body": self._grading_engine.config.body_weight, "Head": self._grading_engine.config.head_weight, "Tail": self._grading_engine.config.tail_weight},
            "model2_detector_threshold": self.confidence_threshold,
            "minimum_part_evidence_threshold": self._grading_engine.config.minimum_part_confidence,
            "minimum_grade_margin": self._grading_engine.config.minimum_grade_margin,
            "quality_threshold": self.confidence_threshold,
            "final_verdict_threshold": self._grading_engine.config.active_final_threshold(),
            "minimum_original_weight_coverage": self._grading_engine.config.active_minimum_coverage(),
            "grading_mode": self._grading_engine.config.grading_mode,
            "quality_inference_mode": inference_metadata.get("mode", self.quality_inference_mode),
            "roi_padding": self.roi_padding,
            "model2_available": model2_available,
        }
        analysis["model2_available"] = model2_available
        # Raw PartDetection objects are retained below as JSON-safe debug
        # payloads; do not leak Python objects into durable history metadata.
        analysis["quality_inference"] = {
            key: value for key, value in inference_metadata.items()
            if key not in {"raw_detections", "selected_detections", "unassigned_detections", "detector_selected_detections", "foreign_head_detections"}
        }
        raw_detections = inference_metadata.get("raw_detections", ())
        selected_detections = inference_metadata.get("selected_detections", ())
        include_debug_masks = (feature_source.get("analysis_profile") != "quick"
                               and not (stabilize and feature_source.get("performance_profile") == "realtime"))
        if isinstance(raw_detections, Sequence) and not isinstance(raw_detections, (str, bytes)):
            def debug_row(item):
                if isinstance(item, PartDetection):
                    if debug_part_cache is None or not include_debug_masks:
                        return item.to_dict(include_mask=include_debug_masks)
                    key = id(item)
                    if key not in debug_part_cache:
                        debug_part_cache[key] = item.to_dict()
                    return dict(debug_part_cache[key])
                return dict(item) if include_debug_masks else {**item, "mask": None}

            raw_payload = [debug_row(item) for item in raw_detections if isinstance(item, (PartDetection, Mapping))]
            selected_payload = [debug_row(item) for item in selected_detections if isinstance(item, (PartDetection, Mapping))]
            selected_keys = {
                (item.get("source_class_id"), tuple(item.get("bbox", ())), item.get("confidence"))
                for item in (part.to_dict(include_mask=False) if isinstance(part, PartDetection) else part
                             for part in inference_metadata.get("detector_selected_detections", selected_payload))
            }
            rejected_payload = []
            for item in raw_payload:
                if (item.get("source_class_id"), tuple(item.get("bbox", ())), item.get("confidence")) not in selected_keys:
                    reason = ("below_detector_confidence" if item.get("confidence", 0) < self.confidence_threshold
                              else "not_selected_by_detector_postprocessing")
                    rejected_payload.append({**item, "rejection_reason": reason})
            debug_coordinates = inference_metadata.get("debug_coordinate_space", "crop_local")
            analysis["model2_debug"] = {
                "raw_detections": raw_payload,
                "selected_detections": selected_payload,
                "rejected_detections": rejected_payload,
                "selection_threshold": self.confidence_threshold,
                "coordinate_space": debug_coordinates,
                "frame_id": frame_id,
                "frame_width_px": frame_shape[1] if frame_shape else None,
                "frame_height_px": frame_shape[0] if frame_shape else None,
                "raw_scope": "decoded_native_detections_after_model_NMS; pre_NMS_logits_unavailable",
                "raw_confidence_floor": .001 if self.debug_raw_output else self.confidence_threshold,
                "detector_selected_count": len(selected_keys),
                "debug_masks_included": include_debug_masks,
            }
            for rows in (raw_payload, selected_payload, rejected_payload):
                for row in rows:
                    row["coordinate_space"] = debug_coordinates
                    row["frame_id"] = frame_id
            for row in selected_payload:
                row["parent_track_id"] = track_id
            unassigned = inference_metadata.get("unassigned_detections", ())
            if isinstance(unassigned, Sequence) and not isinstance(unassigned, (str, bytes)):
                analysis["model2_debug"]["unassigned_detections"] = [
                    debug_row(item)
                    for item in unassigned
                    if isinstance(item, (PartDetection, Mapping))
                ]
        final_grade, final_support = verdict.final_grade, verdict.final_score
        # One authoritative visible-pixel result is shared by static images,
        # tracked observations, persistence, previews and feature telemetry.
        from src.inference.inspection_runtime import inspect_model_observation, TrackMeasurements
        from src.inference.inspection_policy import apply_inspection_policy, load_size_references
        try:
            if defer_visible_diagnostics:
                deferred = {
                    "calculated": False,
                    "reason": "Optional pixel analysis deferred by the live execution profile.",
                }
                inspection = {
                    "schema_version": "inspection_evidence_v1",
                    "execution_profile": "conveyor" if stabilize else "image",
                    **{family: dict(deferred) for family in ("geometry", "crack", "color", "texture")},
                    "source": {"frame_id": frame_id, "parent_track_id": track_id},
                    "performance": {"total_ms": 0., "damage_ms": 0., "color_ms": 0., "texture_ms": 0.},
                    "optional_measurements_deferred": True,
                }
            elif inspection is None:
                inspection = inspect_model_observation(
                    crop, parts, feature_mask=feature_mask, metadata=geometry_mask_metadata,
                    mask_context=inspection_context, track_id=track_id, frame_id=frame_id,
                    bounds=bounds, frame_shape=frame_shape, profile="conveyor" if stabilize else "image")
            if stabilize:
                if not hasattr(self, "_inspection_measurements"):
                    self._inspection_measurements = TrackMeasurements()
                inspection = self._inspection_measurements.observe(track_id, inspection)
            inspection["policy_enabled"] = bool(os.getenv("TAMBAN_SUPPORTING_MODE", "measure_only").strip().lower() == "experimental"
                and self._grading_engine.config.image_diagnostics_enabled
                and self._grading_engine.fusion_config.enabled and feature_source.get("apply_visible_grading", True))
            analysis["inspection_evidence"] = inspection
            performance = analysis.setdefault("performance", {})
            measurement_timings = inspection.get("performance", {})
            performance["visible_inspection_ms"] = measurement_timings.get("total_ms")
            performance["masked_damage_ms"] = measurement_timings.get("damage_ms")
            if not supporting_enabled or decision_fusion.get("mode") == "calibrated_fusion":
                analysis = apply_inspection_policy(analysis, size_references=load_size_references())
            # Keep all downstream grade consumers aligned with this decision.
            final_grade = analysis.get("final_grade")
            final_support = analysis.get("final_support")
            votes = dict(analysis.get("weighted_scores") or votes)
        except Exception as error:
            LOGGER.warning("Fish %s visible inspection failed: %s", track_id, error, exc_info=True)
            analysis["inspection_evidence_error"] = {"type": type(error).__name__, "reason": str(error)}
        if final_grade == "Ungraded":
            final_grade = None
        from src.inference.final_verdict import finalize_observation
        if not native_integrity_enabled:
            observation = FishQualityObservation(track_id, final_grade, final_support, tuple(parts), votes, analysis)
            return finalize_observation(observation, self._grading_engine.config.to_policy(), source=feature_source)
        scoped_association = self._head_integrity_association_reliable(association, allow_body_ambiguity=True)
        required_pair = quality_payload.get("required_pair_geometry")
        required_pair = required_pair if isinstance(required_pair, Mapping) else {}
        review_status = quality_payload.get("reviewed_feature_artifacts")
        review_status = review_status if isinstance(review_status, Mapping) else {}
        body_ambiguity_explains_quality_hold = (
            association.get("ambiguous") is True and association.get("required_regions_ambiguous") is True
            and scoped_association and required_pair.get("required_pair_inconsistent") is not True
            and review_status.get("parent_review_status") != "withheld"
        )
        published_grade = self._apply_head_integrity(
            analysis, final_grade, geometry_parts, feature_mask, geometry_mask_metadata,
            inference_metadata=inference_metadata, bounds=bounds, mask_context=mask_context,
            model2_available=model2_available,
            model2_failed=quality_payload.get("model2_unavailable") is True,
            overlapping=bool(width_context.get("overlapping")),
            clipped=geometry_mask_metadata.get("clipped") is True,
            association_reliable=coordinate_known and model2_available
            and (not bool(quality_payload.get("association_ambiguous")) or body_ambiguity_explains_quality_hold)
            and scoped_association,
        )
        if stabilize:
            geometry_source = dict(quality_payload.get("source_context") or width_context.get("source_context") or {})
            pixel_digest = geometry_source.get("frame_pixels_sha256")
            if pixel_digest is None and confirmed_head_absence(analysis) and measurement_frame is not None:
                pixel_digest = hashlib.sha256(memoryview(np.ascontiguousarray(measurement_frame))).hexdigest()
            published_grade = self._gate_live_anatomical_rejection(
                track_id, frame_id, pixel_digest, published_grade, analysis)
        from src.inference.head_state import publish_head_state
        publish_head_state(analysis)
        published_score = (None if analysis.get("verdict_reason_code") == "UG_ANATOMICAL_REJECTION_PENDING"
                           or analysis.get("head_integrity", {}).get("grade_effect") in {"reject", "withhold"}
                           else final_support)
        observation = FishQualityObservation(track_id, published_grade, published_score, tuple(parts), votes, analysis)
        if supporting_enabled and decision_fusion.get("mode") != "calibrated_fusion":
            fusion_started = perf_counter()
            damage = {}
            owned_metadata = {}
            source = feature_source
            source["frame_id"] = mask_context.frame_id if mask_context is not None else frame_id
            source["model2_checkpoint_sha256"] = self.checkpoint_sha256_full or self.checkpoint_sha256
            if (measurement_frame is not None and mask_context is not None and sam_feature_path
                    and mask_context.is_for_frame(measurement_frame) and bounds is not None
                    and "whole_fish_feature_measurements" not in analysis):
                from src.inference.frame_diagnostics import parent_damage
                feature_bounds = CropBounds(*(int(v) for v in bounds))
                _, owned_metadata = mask_context.experimental_fish_mask(track_id, feature_bounds)
                if parent_bbox is not None:
                    _, damage_bounds = crop_fish(measurement_frame, parent_bbox, padding=0)
                    damage = parent_damage(measurement_frame, damage_bounds, track_id, mask_context=mask_context,
                        frame_id=frame_id, parent_context={"overlapping": bool(width_context.get("overlapping")),
                            "ambiguous": bool(association.get("ambiguous")),
                            "bbox_clipped": parent_bbox[0] <= 0 or parent_bbox[1] <= 0
                                or parent_bbox[2] >= measurement_frame.shape[1] or parent_bbox[3] >= measurement_frame.shape[0]})
            if measurement_frame is not None and "frame_pixels_sha256" not in source:
                source["frame_pixels_sha256"] = hashlib.sha256(memoryview(np.ascontiguousarray(measurement_frame))).hexdigest()
            observation = self._fuse_supporting_evidence(observation, damage, owned_metadata, source, stabilize=stabilize)
            observation.analysis["performance"]["supporting_fusion_ms"] = milliseconds(perf_counter()-fusion_started)
        return finalize_observation(observation, self._grading_engine.config.to_policy(), source=feature_source)

    def _gate_live_anatomical_rejection(self, track_id, frame_id, pixel_digest, grade, analysis):
        """Require repeated owned geometry independently of Head grading readiness."""
        head = analysis.get("head_integrity") or {}
        if not confirmed_head_absence(analysis):
            detection = head.get("head_detection_status") or {}
            # A scheduling deferral has no mask. Positive Head evidence or a
            # new, usable silhouette that disagrees ends the absence streak.
            if (head.get("classification") not in {"unavailable", "unverified_model2", None}
                    or detection.get("accepted_count", 0) or detection.get("unassigned_head_intersects")):
                self._head_rejection_samples.pop(track_id, None)
            return grade
        config = self._grading_engine.config
        frames = self._head_rejection_samples.setdefault(track_id, {})
        # A duplicate advances the frame watermark but supplies no evidence.
        # Require a new, attributable observation even after a prior confirmation.
        fresh = type(frame_id) is int and frame_id >= 0 and (not frames or frame_id > max(frames))
        valid_digest = isinstance(pixel_digest, str) and re.fullmatch(r"[0-9a-fA-F]{64}", pixel_digest) is not None
        accepted = False
        if fresh:
            cutoff = frame_id - config.temporal_evidence_limit
            frames = {key: value for key, value in frames.items() if key >= cutoff and value is not None}
            digest = pixel_digest.lower() if valid_digest else None
            accepted = digest is not None and digest not in frames.values()
            frames[frame_id] = digest if accepted else None
            self._head_rejection_samples[track_id] = frames
        evidence = [key for key, value in frames.items() if value is not None]
        ready = accepted and len(evidence) >= config.minimum_track_observations
        analysis["anatomical_rejection_temporal"] = {
            "ready": ready, "independent_frames": evidence, "minimum_frames": config.minimum_track_observations,
            "current_frame": ("invalid_or_out_of_order" if not fresh else "invalid_digest" if not valid_digest
                              else "duplicate_pixels" if not accepted else "accepted")}
        if ready:
            return grade
        reason = "Owned silhouette indicates physical Head absence. A separate live observation is required."
        analysis.update(final_grade="Ungraded", ai_final_grade="Ungraded", final_score=None, final_support=None,
                        verdict_status="NEEDS_REVIEW", verdict_reason_code="UG_ANATOMICAL_REJECTION_PENDING",
                        reason_codes=["UG_ANATOMICAL_REJECTION_PENDING"], verdict_reason_text=reason)
        analysis.pop("verdict_source", None)
        analysis["head_integrity"] = {**head, "used_for_grading": False}
        analysis["anatomical_measurements"] = {**analysis.get("anatomical_measurements", {}), "used_for_grading": False}
        analysis["override"] = {**analysis.get("override", {}), "applied": False}
        fusion = analysis.get("feature_fusion") or {}
        analysis["feature_fusion"] = {**fusion, "final_grade": "Ungraded", "final_support": None,
            "contributions_applied": [source for source in fusion.get("contributions_applied", ()) if source != "head_integrity"]}
        from src.inference.inspection_evidence import supersede_supporting_decision
        supersede_supporting_decision(analysis, "anatomical_rejection_pending")
        return None

    @timed("feature_fusion")
    def _fuse_supporting_evidence(self, observation, damage, metadata, source, *, stabilize):
        from src.inference.supporting_feature_fusion import apply_supporting_fusion
        return apply_supporting_fusion(observation, damage, metadata,
            self._grading_engine.supporting_fusion_config, self._grading_engine.config.to_policy(), source_context=source,
            feature_window=self._feature_windows.setdefault(observation.track_id, deque(maxlen=4)) if stabilize else None,
            retention_limit=self._grading_engine.config.temporal_evidence_limit)

    @staticmethod
    def _mask_space_part(part: PartDetection, origin: tuple[float, float] | None) -> PartDetection:
        if origin is None:
            return part
        ox, oy = origin
        return replace(
            part,
            bbox=(part.bbox[0] - ox, part.bbox[1] - oy, part.bbox[2] - ox, part.bbox[3] - oy),
            mask=tuple((x - ox, y - oy) for x, y in part.mask) if part.mask else None,
        )

    @staticmethod
    def _head_integrity_association_reliable(association: Mapping, *, allow_body_ambiguity=False) -> bool:
        """Optional Tail ambiguity does not invalidate owned Body evidence.

        The unassigned Tail is never used to orient this fish. Body ambiguity
        may be scoped out only for independent Head review, where a measured
        torso and clear native anterior endpoint are still mandatory gates.
        Head ambiguity and incomplete legacy summaries retain their veto.
        """
        if not association.get("ambiguous"):
            return True
        rows = association.get("parts")
        if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
            return False
        ambiguous = [row for row in rows if isinstance(row, Mapping) and row.get("status") == "AMBIGUOUS"]
        allowed = {"Tail", "Body"} if allow_body_ambiguity else {"Tail"}
        return bool(ambiguous) and all(
            isinstance(row.get("part"), Mapping) and row["part"].get("region") in allowed
            for row in ambiguous
        )

    @timed("final_head_integrity")
    def _apply_head_integrity(
        self, analysis, published_grade, geometry_parts, mask, mask_metadata, *,
        inference_metadata, bounds, model2_available, model2_failed, overlapping, clipped,
        association_reliable, mask_context=None,
    ):
        """Attach MobileSAM ratios and reject only a confirmed missing Head."""

        if mask is None and mask_context is not None and bounds is not None and hasattr(mask_context, "head_integrity_mask"):
            try:
                from src.inference.preprocessing import CropBounds
                crop_bounds = bounds if isinstance(bounds, CropBounds) else CropBounds(*(int(value) for value in bounds))
                integrity_mask, integrity_metadata = mask_context.head_integrity_mask(analysis.get("fish_id"), crop_bounds)
            except Exception as error:
                LOGGER.warning("Fish %s Head-integrity mask failed: %s", analysis.get("fish_id"), error)
                integrity_mask, integrity_metadata = None, {}
                mask_metadata = {**dict(mask_metadata or {}), "head_integrity_mask_error": type(error).__name__}
            if integrity_mask is not None:
                mask = integrity_mask
                mask_metadata = {**dict(mask_metadata or {}), **dict(integrity_metadata or {})}

        mask_metadata = dict(mask_metadata or {})
        # Normal feature extraction may have withheld a missing-Head mask.
        # Recheck bbox-only clipping after the independent native candidate is
        # available. Explicit original-frame clipping remains authoritative.
        ownership = mask_metadata.get("ownership", {})
        native_metrics = ownership.get("metrics", {}) if isinstance(ownership, Mapping) else {}
        if (mask_metadata.get("parent_bbox_frame_contact") is True
                and mask_metadata.get("explicit_native_clipping") is not True
                and native_metrics.get("mask_touches_frame_boundary") is False
                and native_metrics.get("foreground_bbox") is not None):
            clipped = False
            mask_metadata["clipped"] = False
            mask_metadata["bbox_only_clipping_disproved_by_native_mask"] = True

        space = inference_metadata.get("debug_coordinate_space", "crop_local")
        origin = (float(bounds[0]), float(bounds[1])) if space == "original_frame" and bounds is not None else None

        def heads(items):
            shifted = []
            if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
                return shifted
            for item in items:
                part = item if isinstance(item, PartDetection) else None
                if part is not None and part.region == "Head":
                    shifted.append(self._mask_space_part(part, origin))
            return shifted

        def same_box(first: PartDetection, second: PartDetection) -> bool:
            return all(abs(left - right) <= 1.0 for left, right in zip(first.bbox, second.bbox))

        owned = [part for part in geometry_parts if getattr(part, "region", None) == "Head"]
        raw_heads = heads(inference_metadata.get("raw_detections", ()))
        unassigned = heads(inference_metadata.get("unassigned_detections", ()))
        other = heads(inference_metadata.get("foreign_head_detections", ()))
        # A raw candidate below the selection threshold has no established
        # parent. It can veto absence, but must not be described as another
        # fish's owned Head without an actual association decision.
        possible_heads = [
            part for part in raw_heads
            if not any(same_box(part, owned_part) for owned_part in owned)
            and not any(same_box(part, pending) for pending in unassigned)
            and not any(same_box(part, foreign) for foreign in other)
        ]
        native_context = None
        experimental = getattr(mask_context, "_experimental", None)
        if experimental is not None and not experimental.is_current():
            # A crop may already have been extracted when the source changes.
            # Dropping only the native context would allow the old mask to pass.
            mask_metadata["stale_source_frame"] = True
        elif experimental is not None:
            native_context = {"candidates": experimental.candidates, "ownership": experimental.ownership,
                "parents": experimental.parents, "parent_id": analysis.get("fish_id"),
                "frame_key": experimental.frame_key, "frame_shape": experimental.frame.shape,
                "frame": experimental.frame}
        integrity_inputs = dict(
            other_heads=other, unassigned_heads=[*unassigned, *possible_heads],
            mask_metadata=mask_metadata, model2_available=model2_available, model2_failed=model2_failed,
            overlapping=overlapping, clipped=clipped, association_reliable=association_reliable,
            config=self._fish_geometry_config,
            minimum_part_confidence=self._grading_engine.config.minimum_part_confidence,
            minimum_candidate_head_confidence=max(getattr(self, "confidence_threshold", 0.25),
                self._grading_engine.config.minimum_part_confidence),
            native_instance_context=native_context,
        )
        from src.inference.head_state import protect_presence, challenge_head
        report = assess_head_integrity(mask, geometry_parts, **integrity_inputs)
        protect_presence(analysis, report)
        if owned:
            challenge_head(analysis, report, experimental, owned, bounds,
                           self._grading_engine.config.final_verdict_threshold, landmarks=geometry_parts)
        check = report.get("candidate_review") or {}
        if (check.get("decision") == "tail_conflict" and check.get("shape_prediction") == "Tail"
                and check.get("opposite_contact") is False and report["state"] == "UNCERTAIN"):
            # Re-evaluate only the independently disputed assignment. Do not
            # manufacture a Tail landmark or relax any ordinary absence gate.
            remaining = [p for p in geometry_parts if p is not owned[0]]
            reassessed = assess_head_integrity(mask, remaining, **integrity_inputs)
            if (reassessed["grade_effect"] == "reject" and not reassessed["failed_rejection_gates"]
                    and reassessed["measurements"].get("cut_end_axis") == check["opposite_axis"]):
                reassessed.update(candidate_review=check, disputed_detection=report["head_detection_status"])
                report = reassessed
        report["endpoint_review"]["frame_id"] = (analysis.get("anatomical_verification") or {}).get("frame_id")
        return apply_head_integrity(analysis, published_grade, report)

    @_locked_model_operation
    def predict(
        self,
        crop_bgr: Any,
        track_id: int,
        *,
        stabilize: bool = True,
        frame_id: int | str | None = None,
        frame_quality: Mapping[str, object] | None = None,
        detection_confidence: float | None = None,
        parent_bbox: tuple[float, float, float, float] | None = None,
        frame_shape: tuple[int, ...] | None = None,
        crop_bounds: CropBounds | Sequence[float] | None = None,
        fish_mask: np.ndarray | None = None,
        fish_mask_metadata: Mapping[str, object] | None = None,
        measurement_frame: np.ndarray | None = None,
        mask_context: RuntimeMaskContext | None = None,
    ) -> FishQualityObservation:
        """Run Model 2 on one Model 1 crop and use the shared grading engine."""

        if self.model is None:
            raise YoloQualityModelInferenceError(self.error or "Model 2 is not loaded.")
        try:
            crop = validate_image(crop_bgr, name="Fish ROI")
            parts, raw_parts = self._infer_parts(crop)
            quality_payload = dict(frame_quality or {})
            required_geometry = None
            # Crop mode bypasses full-frame parent matching, but its strongest
            # required detections still cannot describe the same anatomical
            # location. Reuse the exact contradiction check; do not introduce
            # a parent-association score gate into this legacy inference mode.
            required = {}
            for region in ("Head", "Body"):
                candidates = [part for part in parts if part.region == region]
                if candidates:
                    required[region] = min(candidates, key=lambda part: (-part.confidence, part.source_class_id, part.bbox))
            if len(required) == 2:
                head, body = required["Head"], required["Body"]
                required_geometry = {**required_pair_geometry(head.bbox, body.bbox),
                    "head_bbox": list(head.bbox), "body_bbox": list(body.bbox),
                    "coordinate_space": "crop_local", "frame_id": frame_id,
                    "selection": "strongest_detector_confidence_per_required_region",
                    "reason": None}
                if required_geometry["required_pair_inconsistent"]:
                    required_geometry["reason"] = "required_anatomical_group_inconsistent"
                    quality_payload.update(association_ambiguous=True, required_pair_geometry=required_geometry)
            return self._grade_parts(
                crop,
                track_id,
                parts,
                stabilize=stabilize,
                frame_id=frame_id,
                frame_quality=quality_payload,
                detection_confidence=detection_confidence,
                parent_bbox=parent_bbox,
                frame_shape=frame_shape,
                inference_metadata={
                    "mode": "crop",
                    **({"crop_bounds": [crop_bounds.x1, crop_bounds.y1, crop_bounds.x2, crop_bounds.y2]
                         if isinstance(crop_bounds, CropBounds) else list(crop_bounds)} if crop_bounds is not None else {}),
                    "roi_padding": self.roi_padding,
                    "raw_detections": raw_parts,
                    "selected_detections": parts,
                    **({"required_pair_geometry": required_geometry} if required_geometry is not None else {}),
                    "model2_input_size": [self.image_size, self.image_size],
                    "resize_method": "Ultralytics letterbox inside model.predict",
                },
                fish_mask=fish_mask,
                fish_mask_metadata=fish_mask_metadata,
                measurement_frame=measurement_frame,
                mask_context=mask_context,
            )
        except YoloQualityModelInferenceError:
            raise
        except Exception as exc:
            raise YoloQualityModelInferenceError(f"Model 2 YOLO quality inference failed: {exc}") from exc

    @_locked_model_operation
    def unavailable_observation(
        self,
        crop_bgr: Any,
        track_id: int,
        *,
        stabilize: bool = True,
        frame_id: int | str | None = None,
        detection_confidence: float | None = None,
        parent_bbox: tuple[float, float, float, float] | None = None,
        frame_shape: tuple[int, ...] | None = None,
        error: str | None = None,
        measurement_frame: np.ndarray | None = None,
        mask_context: RuntimeMaskContext | None = None,
    ) -> FishQualityObservation:
        """Record an explicit abstention when the local Model 2 is unavailable.

        This never fabricates a part detection.  It lets the canonical policy
        emit ``UG_MODEL2_UNAVAILABLE`` into live history instead of leaving a
        counted fish with an unexplained blank quality field.
        """

        try:
            crop = validate_image(crop_bgr, name="Fish ROI")
            return self._grade_parts(
                crop,
                track_id,
                (),
                stabilize=stabilize,
                frame_id=frame_id,
                frame_quality={"model2_unavailable": True, "model2_error": error or self.error},
                detection_confidence=detection_confidence,
                parent_bbox=parent_bbox,
                frame_shape=frame_shape,
                inference_metadata={"mode": self.quality_inference_mode, "roi_padding": self.roi_padding, "model2_status": "unavailable"},
                model2_available=False,
                measurement_frame=measurement_frame, mask_context=mask_context,
            )
        except Exception as exc:
            raise YoloQualityModelInferenceError(f"Could not record Model 2 unavailability: {exc}") from exc

    @staticmethod
    def _validated_width_crop_bounds(
        bounds: object, crop_shape: tuple[int, ...], frame_shape: tuple[int, ...] | None,
    ) -> tuple[float, float, float, float] | None:
        """Accept an ROI origin only when its bounds match the actual crop."""
        if isinstance(bounds, CropBounds):
            bounds = (bounds.x1, bounds.y1, bounds.x2, bounds.y2)
        try:
            values = np.asarray(bounds, dtype=np.float64)
        except (TypeError, ValueError):
            return None
        if values.shape != (4,) or not np.isfinite(values).all():
            return None
        x1, y1, x2, y2 = values.tolist()
        if x1 < 0 or y1 < 0 or x2 <= x1 or y2 <= y1:
            return None
        if not np.isclose(x2 - x1, crop_shape[1], rtol=0, atol=1e-8) or not np.isclose(y2 - y1, crop_shape[0], rtol=0, atol=1e-8):
            return None
        if frame_shape is not None and (x2 > frame_shape[1] or y2 > frame_shape[0]):
            return None
        return x1, y1, x2, y2

    @staticmethod
    def _part_to_crop(part: PartDetection, crop_origin: tuple[int, int], crop_shape: tuple[int, ...]) -> PartDetection | None:
        """Translate one full-frame box into one bounded parent crop."""

        offset_x, offset_y = crop_origin
        height, width = crop_shape[:2]
        bounded = clamp_bbox(
            (part.bbox[0] - offset_x, part.bbox[1] - offset_y, part.bbox[2] - offset_x, part.bbox[3] - offset_y),
            width,
            height,
        )
        if bounded is None:
            return None
        return replace(
            part, bbox=bounded,
            mask=tuple((x - offset_x, y - offset_y) for x, y in part.mask) if part.mask else None,
        )

    @_locked_model_operation
    @timed("model2_pipeline")
    def predict_full_frame(
        self,
        frame_bgr: Any,
        parents: Sequence[ParentAnchor],
        *,
        stabilize: bool = True,
        frame_id: int | str | None = None,
        grade_track_ids: set[int] | None = None,
        source_context: str | Mapping[str, object] | None = None,
        mask_context: RuntimeMaskContext | None = None,
    ) -> dict[int, tuple[FishQualityObservation, CropBounds]]:
        """Run Model 2 once on a frame and conservatively assign evidence.

        All parents compete for ownership. Only selected track IDs receive
        observations; by default every parent is graded. Returned part boxes
        remain crop-local for the renderer and grading input.
        """

        if self.model is None:
            raise YoloQualityModelInferenceError(self.error or "Model 2 is not loaded.")
        try:
            frame = validate_image(frame_bgr, name="Quality full frame")
            if (mask_context is None or not mask_context.is_for_frame(frame) or mask_context.frame_id != frame_id
                    or isinstance(mask_context.frame_id, (bool, float))):
                mask_context = RuntimeMaskContext(frame, frame_id=frame_id, backend=getattr(mask_context, "backend", None))
            parent_ids = [parent.track_id for parent in parents]
            if len(set(parent_ids)) != len(parent_ids):
                raise ValueError("Full-frame parent track IDs must be unique.")
            selected_ids = set(parent_ids) if grade_track_ids is None else set(grade_track_ids)
            if not selected_ids.issubset(parent_ids):
                raise ValueError("Every grading track ID must have a visible parent.")
            source_context = ({"source_id": source_context} if isinstance(source_context, str) else dict(source_context or {}))
            source_context.setdefault("source_id", "live_camera" if stabilize else "unidentified_capture")
            frame_digest = hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest()
            source_context.update(frame_pixels_sha256=frame_digest,
                                  frame_width_px=frame.shape[1], frame_height_px=frame.shape[0])
            self.last_photo_part_cache_hits = 0
            cache_photo = (not stabilize and source_context["source_id"] == "uploaded_photo"
                           and source_context.get("analysis_profile") in {"quick", "full"}
                           and self.adapter is not None and self.checkpoint_sha256_full is not None)
            self.last_photo_frame_cache_hit = False
            if cache_photo:
                cache_key = (frame_digest, frame.shape, frame.dtype.str, self.checkpoint_sha256_full,
                             source_context.get("upload_scope"), id(self.adapter), self.active_model_id, self.image_size,
                             self.confidence_threshold, self.debug_raw_output, self.fp16, str(self.device))
                if cache_key != self._photo_parts_cache_key:
                    self._photo_parts_cache.clear()
                    self._photo_parts_cache_key = cache_key
                frame_parts, raw_parts = self._infer_photo_parts(frame, frame_digest)
                self.last_photo_frame_cache_hit = self.last_photo_part_cache_hits > 0
            else:
                frame_parts, raw_parts = self._infer_parts(frame)
            model2_finished = monotonic()
            association_started = perf_counter()
            associations = associate_parts_to_parents(frame_parts, parents)
            from src.inference.reviewed_features import load_reviewed_instances, refine_reviewed_associations
            reviewed, review_status = load_reviewed_instances(frame, parents, source_context)
            if reviewed:
                associations = refine_reviewed_associations(associations, reviewed, frame.shape)
            # Segmentation has its own measured wall time. It is not part of
            # matching latency and must not inflate the association counter.
            self.last_association_seconds = perf_counter() - association_started
            trusted_parts = [{"mask": row["body_mask"], "parent_track_id": identity, "region": "Body",
                              "orientation_reliable": row.get("orientation_reliable") is True,
                              "ownership_validated": True, "mask_validated": True,
                              "coordinate_space": "original_frame", "validation_provenance": row["validation_provenance"]}
                             for identity, row in reviewed.items()]
            supporting_config = self._grading_engine.supporting_fusion_config
            mask_context.prepare_instances(
                parents, frame_parts, associations, trusted_parts=trusted_parts, reviewed_instances=reviewed,
                refine_crowded=supporting_config.enabled and supporting_config.mode != "baseline",
            )
            instance_reports = {}
            experimental = getattr(mask_context, "_experimental", None)
            if experimental is not None and experimental.is_current():
                from src.inference.instance_association import refine_instance_associations
                refinement_started = perf_counter()
                try:
                    refined, instance_report = refine_instance_associations(
                        experimental.candidates, experimental.ownership, parents, frame_parts, associations,
                        frame.shape, experimental.frame_key, protected_parent_ids=reviewed.keys())
                except Exception as error:
                    LOGGER.warning("Native instance association withheld: %s", error)
                    refined, instance_report = associations, {"applied": False, "status": "unavailable",
                        "reason": "Native instance association failed; original assignments retained.",
                        "error_type": type(error).__name__}
                self.last_association_seconds += perf_counter() - refinement_started
                if instance_report.get("applied"):
                    associations = refined
                    # Revalidate final ownership against the exact native
                    # pixels used to calculate the association scores.
                    mask_context.prepare_instances(parents, frame_parts, associations,
                        trusted_parts=trusted_parts, reviewed_instances=reviewed, ownership_only=True)
                instance_reports = instance_report
            crop_recovery = {}
            if experimental is not None and os.getenv("FISH_MODEL2_CROP_RETRY", "1") == "1":
                from src.inference.model2_crop_recovery import recover_missing_parts
                first_frame_call = getattr(self, "last_inference_was_first", False)
                saved_inference=(self.last_inference_seconds,self.last_raw_parts,self.last_selected_parts)
                saved_stages = getattr(self, "last_model2_stages", {})
                try:
                    live_budget = stabilize and source_context.get("performance_profile") != "research"
                    def infer_retry(image):
                        size = max(1024, self.image_size)
                        if cache_photo:
                            digest = hashlib.sha256(memoryview(np.ascontiguousarray(image))).hexdigest()
                            return self._infer_photo_parts(image, digest, image_size=size)
                        return self._infer_parts(image, image_size=size)

                    order = {key: i for i, key in enumerate(source_context.pop("crop_retry_order", ()))}
                    retry_parents = (sorted(parents, key=lambda p: order.get(p.track_id, len(order)))
                                     if live_budget and order else parents)
                    recovered,recovered_associations,retry_raw,crop_recovery=recover_missing_parts(
                        frame,retry_parents,frame_parts,associations,mask_context,
                        infer_retry,
                        threshold=max(self.confidence_threshold,self._grading_engine.config.minimum_part_confidence),
                        selected_ids=selected_ids, maximum_crops=source_context.get('crop_retry_budget', 2) if live_budget else None,
                        recent_attempts=self._crop_retry_frames if live_budget else None,
                        minimum_retry_gap=source_context.get('crop_retry_interval_frames', 12) if live_budget else 0)
                    if len(recovered)>len(frame_parts):
                        mask_context.prepare_instances(parents,recovered,recovered_associations,trusted_parts=trusted_parts,
                            reviewed_instances=reviewed,ownership_only=True,additional_parts=True)
                        frame_parts,associations=recovered,recovered_associations
                    raw_parts=[*raw_parts,*retry_raw]
                except Exception as error:
                    LOGGER.warning('Optional Model 2 crop recovery withheld: %s',error)
                finally:
                    self.last_inference_seconds,self.last_raw_parts,self.last_selected_parts=saved_inference
                    self.last_model2_stages = saved_stages
                    self.last_inference_was_first = first_frame_call
            results: dict[int, tuple[FishQualityObservation, CropBounds]] = {}
            masks_finished = monotonic()
            debug_part_cache = {}
            roi_seconds = 0.0
            assignment_seconds = 0.0
            for parent in parents:
                if parent.track_id not in selected_ids:
                    continue
                owned_parts = [item.part for item in associations if item.status == "ASSIGNED" and item.track_id == parent.track_id]
                roi_started = perf_counter()
                evidence_boxes = [part.bbox for part in owned_parts]
                native_extent = None
                if experimental is not None:
                    ownership = experimental.ownership.get(parent.track_id, {})
                    if ownership.get("mask_geometry_checks_passed") is True:
                        native_extent = ownership.get("metrics", {}).get("foreground_bbox")
                        if native_extent is not None:
                            evidence_boxes.append(native_extent)
                # Detector rectangles are prompts, not silhouette boundaries.
                # Retain all independently checked foreground before measuring
                # endpoints, instead of manufacturing a cut at the ROI edge.
                crop, bounds = crop_assigned_evidence(frame, parent.bbox, evidence_boxes, padding=self.roi_padding)
                roi_seconds += perf_counter() - roi_started
                assignment_started = perf_counter()
                assigned_parts = [
                    translated
                    for part in owned_parts
                    if (translated := self._part_to_crop(part, bounds.origin, crop.shape)) is not None
                ]
                summary = association_summary(associations, parent.track_id,
                                              include_masks=(not stabilize or source_context.get("performance_profile") != "realtime")
                                              and source_context.get("analysis_profile") not in {"quick", "full"})
                summary.update(coordinate_space="original_frame", frame_id=frame_id,
                               frame_width_px=frame.shape[1], frame_height_px=frame.shape[0])
                summary["native_instance_refinement"] = instance_reports
                summary['crop_recovery'] = crop_recovery.get(parent.track_id,{'status':'not_needed'})
                summary["clipping"] = {
                    "parent_box_frame_contact": parent.bbox[0] <= 0 or parent.bbox[1] <= 0 or parent.bbox[2] >= frame.shape[1] or parent.bbox[3] >= frame.shape[0],
                    "analysis_crop_frame_contact": bounds.x1 == 0 or bounds.y1 == 0 or bounds.x2 == frame.shape[1] or bounds.y2 == frame.shape[0],
                    "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                    "context_expanded_for_owned_parts": any(part.bbox[0] < parent.bbox[0] or part.bbox[1] < parent.bbox[1] or part.bbox[2] > parent.bbox[2] or part.bbox[3] > parent.bbox[3] for part in owned_parts),
                    "native_silhouette_extent": native_extent,
                    "context_expanded_for_native_silhouette": bool(native_extent is not None and (
                        native_extent[0] < parent.bbox[0] or native_extent[1] < parent.bbox[1]
                        or native_extent[2] > parent.bbox[2] or native_extent[3] > parent.bbox[3])),
                    "native_silhouette_clipped": None,
                    "note": "Box or crop contact alone does not establish silhouette clipping or anatomical absence.",
                }
                for row in summary["parts"]:
                    box = row["part"]["bbox"]
                    row["part"]["coordinate_space"] = "original_frame"
                    row["clipping"] = {
                        "image_border_contact": box[0] <= 0 or box[1] <= 0 or box[2] >= frame.shape[1] or box[3] >= frame.shape[0],
                        "outside_native_image": box[0] < 0 or box[1] < 0 or box[2] > frame.shape[1] or box[3] > frame.shape[0],
                        "outside_analysis_crop": box[0] < bounds.x1 or box[1] < bounds.y1 or box[2] > bounds.x2 or box[3] > bounds.y2,
                        "used_for_grading": row["status"] == "ASSIGNED" and row.get("track_id") == parent.track_id,
                    }
                assignment_seconds += perf_counter() - assignment_started
                quality_payload: dict[str, object] = {
                    "association": summary,
                    # Assessment.frame_clipped historically means detector-box
                    # contact. It cannot establish lost anatomical pixels.
                    # Keep the raw contact diagnostic and explicit quality
                    # rejection, while leaving native silhouette clipping
                    # unknown unless independently checked evidence proves it.
                    "parent_frame_clipped": None,
                    "source_context": source_context,
                    "reviewed_feature_artifacts": review_status,
                    "width_context": {
                        "overlapping": any(other.track_id != parent.track_id and boxes_overlap(parent.bbox, other.bbox) for other in parents),
                        "source_context": source_context,
                    },
                }
                reviewed_checks = getattr(getattr(mask_context, "_experimental", None), "reviewed_ownership", {}).get(parent.track_id, {})
                reviewed_usable = parent.track_id in reviewed and reviewed_checks.get("engineering_checks_passed") is True
                if reviewed_usable:
                    quality_payload["parent_frame_clipped"] = False
                    summary["clipping"]["native_silhouette_clipped"] = False
                    # Only source-bound reviewed artifacts can attest feature
                    # validation. A successful mask call never grants approval.
                    for key in ("fusion_validation", "head_integrity_evidence"):
                        record = reviewed[parent.track_id].get(key)
                        if isinstance(record, Mapping):
                            payload = deepcopy(dict(record))
                            if key == "fusion_validation":
                                payload.update(review_frame_id=payload.get("frame_id"), frame_id=frame_id)
                            quality_payload[key] = payload
                if parent.track_id in reviewed and not reviewed_usable:
                    quality_payload["association_ambiguous"] = True
                    quality_payload["reviewed_feature_artifacts"] = {**review_status,
                        "parent_review_status": "withheld", "reasons": reviewed_checks.get("reasons", [])}
                structural = reviewed.get(parent.track_id, {}).get("structural_evidence") if reviewed_usable else None
                if isinstance(structural, Mapping):
                    structural = deepcopy(dict(structural))
                    structural.update(review_frame_id=structural.get("frame_id"), frame_id=frame_id)
                    quality_payload["structural_evidence"] = structural
                grading_ambiguous = summary["ambiguous"]
                if self._grading_engine.config.grading_mode == "tail_optional_v1":
                    grading_ambiguous = any(item["status"] == "AMBIGUOUS" and item.get("part", {}).get("region") in {"Head", "Body"}
                                            for item in summary["parts"])
                    summary["required_regions_ambiguous"] = grading_ambiguous
                    summary["optional_tail_ambiguity_only"] = bool(summary["ambiguous"] and not grading_ambiguous)
                if grading_ambiguous:
                    quality_payload["association_ambiguous"] = True
                observation = self._grade_parts(
                    crop,
                    parent.track_id,
                    assigned_parts,
                    stabilize=stabilize,
                    frame_id=frame_id,
                    frame_quality=quality_payload,
                    detection_confidence=parent.confidence,
                    parent_bbox=parent.bbox,
                    frame_shape=frame.shape,
                    original_parts=owned_parts,
                    debug_part_cache=debug_part_cache,
                    measurement_frame=frame,
                    mask_context=mask_context,
                    inference_metadata={
                        "mode": "full_frame",
                        "roi_padding": self.roi_padding,
                        "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                        "padding_hit_frame_limits": bounds.x1 == 0 or bounds.y1 == 0 or bounds.x2 == frame.shape[1] or bounds.y2 == frame.shape[0],
                        "association": summary,
                        "raw_detections": raw_parts,
                        "selected_detections": owned_parts,
                        "detector_selected_detections": frame_parts,
                        "unassigned_detections": [item.part for item in associations if item.status != "ASSIGNED"],
                        "foreign_head_detections": [item.part for item in associations
                            if item.status == "ASSIGNED" and item.track_id != parent.track_id and item.part.region == "Head"],
                        "debug_coordinate_space": "original_frame",
                        "model2_input_size": [self.image_size, self.image_size],
                        "resize_method": "Ultralytics letterbox inside model.predict",
                    },
                )
                if stabilize:
                    observation.analysis["quality_trace"] = dict(observation.analysis.get("quality_trace") or {},
                        model2_finished=model2_finished,
                        masks_finished=masks_finished, required_features_finished=monotonic())
                results[parent.track_id] = (observation, bounds)
            self.last_full_frame_roi_seconds = roi_seconds
            self.last_part_assignment_seconds = assignment_seconds
            return results
        except YoloQualityModelInferenceError:
            raise
        except Exception as exc:
            raise YoloQualityModelInferenceError(f"Model 2 full-frame inference failed: {exc}") from exc

    @staticmethod
    def _safe_frame_token(frame_id: int | str | None) -> str:
        text = str(frame_id if frame_id is not None else "unknown")
        return "".join(character if character.isalnum() or character in {"-", "_"} else "_" for character in text)

    def _save_best_crop(self, track_id: int, selection: BestFrameSelection, crop: np.ndarray, parts: tuple[PartDetection, ...]) -> dict[str, object]:
        """Persist only the selected representative crop, when opted in."""

        payload = selection.to_dict()
        if not self._grading_engine.config.save_best_fish_crop:
            return payload
        try:
            import cv2

            configured = Path(self._grading_engine.config.best_crop_directory)
            directory = configured if configured.is_absolute() else project_root() / configured
            directory.mkdir(parents=True, exist_ok=True)
            token = self._safe_frame_token(selection.best_frame_id)
            base = directory / f"fish_{track_id}_frame_{token}"
            crop_path = base.with_suffix(".jpg")
            if not cv2.imwrite(str(crop_path), crop):
                raise RuntimeError("OpenCV could not encode the representative crop.")
            payload["best_crop_path"] = str(crop_path)
            if self._grading_engine.config.save_annotated_best_fish_crop:
                annotated = crop.copy()
                for part in parts:
                    left, top, right, bottom = (int(round(value)) for value in part.bbox)
                    cv2.rectangle(annotated, (left, top), (right, bottom), (40, 180, 255), 1)
                    cv2.putText(annotated, f"{part.region} {part.grade}", (left, max(12, top - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (40, 180, 255), 1, cv2.LINE_AA)
                annotated_path = base.with_name(base.name + "_annotated").with_suffix(".jpg")
                if not cv2.imwrite(str(annotated_path), annotated):
                    raise RuntimeError("OpenCV could not encode the annotated representative crop.")
                payload["annotated_best_crop_path"] = str(annotated_path)
        except Exception as exc:  # Preserve the fish result even if optional storage fails.
            payload["best_crop_save_error"] = str(exc)
        return payload

    def finalize_track(self, track_id: int, *, lock_measurements: bool = True) -> dict[str, object] | None:
        """Freeze representative-frame metadata when a fish crosses the line."""

        if lock_measurements and hasattr(self, "_inspection_measurements"):
            self._inspection_measurements.finalize(track_id)
        existing = self._finalized_best_frames.get(track_id)
        if existing is not None:
            return dict(existing)
        selection = self._best_frame_selector.pop(track_id)
        if selection is None:
            return None
        stored = self._best_crop_data.pop(track_id, None)
        if stored is not None and stored[2].best_frame_id == selection.best_frame_id:
            payload = self._save_best_crop(track_id, selection, stored[0], stored[1])
        else:
            payload = selection.to_dict()
        self._finalized_best_frames[track_id] = dict(payload)
        self._grading_engine.set_best_frame(track_id, payload)
        return dict(payload)

    @_locked_model_operation
    def reset_tracks(self) -> None:
        if hasattr(self, "_inspection_measurements"):
            self._inspection_measurements.tracks.clear()
        self._grading_engine.reset()
        self._best_frame_selector.reset()
        self._best_crop_data.clear()
        self._finalized_best_frames.clear()
        self._feature_windows.clear()
        self._head_rejection_samples.clear()
        self._crop_retry_frames.clear()

    @_locked_model_operation
    def discard_tracks(self, track_ids: set[int]) -> None:
        """Discard only affected transient evidence after a failed inference."""
        for track_id in track_ids:
            if hasattr(self, "_inspection_measurements"):
                self._inspection_measurements.tracks.pop(track_id, None)
            self._grading_engine._tracks.pop(track_id, None)
            self._best_frame_selector._best_by_track.pop(track_id, None)
            self._best_crop_data.pop(track_id, None)
            self._finalized_best_frames.pop(track_id, None)
            self._feature_windows.pop(track_id, None)
            self._head_rejection_samples.pop(track_id, None)
            self._crop_retry_frames.pop(track_id, None)

    @_locked_model_operation
    def prune_tracks(self, active_track_ids: set[int]) -> None:
        if hasattr(self, "_inspection_measurements"):
            self._inspection_measurements.tracks = {k:v for k,v in self._inspection_measurements.tracks.items() if k in active_track_ids}
        self._grading_engine.discard_except(active_track_ids)
        self._best_frame_selector.discard_except(active_track_ids)
        self._best_crop_data = {track_id: value for track_id, value in self._best_crop_data.items() if track_id in active_track_ids}
        self._finalized_best_frames = {track_id: value for track_id, value in self._finalized_best_frames.items() if track_id in active_track_ids}
        self._feature_windows = {track_id: value for track_id, value in self._feature_windows.items() if track_id in active_track_ids}
        self._head_rejection_samples = {track_id: value for track_id, value in self._head_rejection_samples.items()
                                        if track_id in active_track_ids}
        self._crop_retry_frames = {track_id: value for track_id, value in self._crop_retry_frames.items()
                                   if track_id in active_track_ids}

    def diagnostics(self) -> dict[str, object]:
        return {
            "device": self.device,
            "backend": self.compute.backend,
            "fp16_enabled": self.fp16,
            "compute": self.compute.to_dict(),
            "active_model_id": self.active_model_id,
            "active_model_name": self.active_model_name or self.name,
            "adapter_type": self.adapter.__class__.__name__ if self.adapter else None,
            "is_loaded": bool(self.adapter and self.adapter.is_loaded or self.model is not None),
            "model_error": self.error,
            "last_inference_ms": round(self.last_inference_seconds * 1000, 2) if self.last_inference_seconds is not None else None,
            "last_grading_ms": round(self.last_grading_seconds * 1000, 2) if self.last_grading_seconds is not None else None,
            "last_association_ms": round(self.last_association_seconds * 1000, 2) if self.last_association_seconds is not None else None,
            "last_hsv_processing_ms": (
                round(self._grading_engine.last_hsv_processing_seconds * 1000, 2)
                if self._grading_engine.last_hsv_processing_seconds is not None else None
            ),
            "checkpoint_name": self.model_path.name if self.model_path else None,
            "checkpoint_sha256": self.checkpoint_sha256,
            "checkpoint_sha256_full": self.checkpoint_sha256_full,
            "checkpoint_integrity": self.checkpoint_integrity,
            "quality_inference_mode": self.quality_inference_mode,
            "roi_padding": self.roi_padding,
            "requested_device": self.requested_device,
            "class_mapping": dict(self.class_names),
            "debug_raw_output": self.debug_raw_output,
            "last_raw_candidate_count": len(self.last_raw_parts),
            "last_selected_candidate_count": len(self.last_selected_parts),
            "grading_config": self._grading_engine.configuration_snapshot(),
            "frame_quality_config": self._frame_quality_config.to_dict(),
            "best_frame_tracks": len(self._best_frame_selector._best_by_track),
        }
