"""Single-owner webcam and inference worker."""

from __future__ import annotations

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from src.api.live_quality import QualityBatch, configure_surface_worker
from src.api.live_retention import SelectedFrames
from src.api.live_audit import verdict_diagnostics
from src.api.live_evidence import EvidencePolicy, EvidenceTrail
from hashlib import sha256
from dataclasses import replace
from datetime import datetime
import json
import logging
import os
from pathlib import Path
from threading import Event, Lock, RLock, Thread, Thread as FinalizerThread, current_thread
from time import monotonic, perf_counter
from typing import Any, Mapping

import numpy as np

from src.api import operator_camera
from src.api.camera_controls import CameraControlError, CameraHardwareController
from src.api.camera_exposure import CameraExposureController
from src.api.presentation import GRADE_COLORS_BGR, draw_compact_label, grade_mask_color
from src.api.provisional import provisional_evidence
from src.api.domain import (MODEL1_DIRECT_REJECTION, FishLifecycle, InspectionState, QualitySummary,
                            model1_rejection_analysis, deferred_head_review, is_lockable_verdict)
from src.api.runtime import PART_PREVIEW_MODE, WHOLE_FISH_MODE
from src.api.runtime_diagnostics import LatestFrameQueue, RuntimeDiagnostics
from src.api.raw_preview import RawPreview
from src.api.live_frame_status import LiveFrameStatus
from src.inference.association import ParentAnchor
from src.inference import batch_options
from src.inference.candidate_verification import candidate_evidence
from src.inference.body_width import boxes_overlap
from src.inference.frame_diagnostics import parent_damage, draw_damage, draw_geometry, rejection_foreground
from src.inference.feature_display import draw_current_features
from src.inference.stage_metrics import TIMING_RELATIONSHIPS, gpu_memory_snapshot, mask_stage_metrics, milliseconds
from src.inference.yolo_fish_detector import YoloFishDetector
from src.inference.yolo_quality_model import MAX_QUALITY_ROI_PADDING, QUALITY_INFERENCE_MODES, FishQualityObservation, YoloQualityModel
from src.inference.part_types import PartDetection
from src.inference.part_model import YoloPartModel
from src.inference.preprocessing import CropBounds, RuntimeMaskContext, clamp_bbox, crop_fish, generate_runtime_fish_mask, translate_bbox_to_frame
from src.features.damage import analyze_surface_damage


LOGGER = logging.getLogger(__name__)

PART_GRADE_COLORS = GRADE_COLORS_BGR


def _draw_readable_label(image: Any, text: str, x: int, y: int, color: tuple[int, int, int], cv2: Any,
                         occupied: list[tuple[int, int, int, int]] | None = None) -> None:
    """Draw one compact grade-colored label next to a box."""

    draw_compact_label(image, text, x, y, color, cv2, occupied)


class CameraInspectionService:
    """Own exactly one camera reader and one inference loop."""

    def __init__(
        self,
        state: InspectionState,
        model: YoloFishDetector | YoloPartModel,
        camera_index: int = 0,
        runtime_mode: str = WHOLE_FISH_MODE,
        quality_model: YoloQualityModel | None = None,
        quality_interval: int = 3,
        quality_roi_padding: int = 0,
        quality_inference_mode: str = "crop",
        # Compatibility keyword for pre-existing mocked tests and an older
        # experimental adapter. Production passes ``quality_model``.
        segmenter: Any | None = None,
        segmentation_interval: int | None = None,
        segmentation_roi_padding: int | None = None,
        camera_profile_path: Path | None = None,
        segmentation_backend: str | None = None,
        performance_profile: str | None = None,
    ) -> None:
        if runtime_mode not in {WHOLE_FISH_MODE, PART_PREVIEW_MODE}:
            raise ValueError(f"Unsupported runtime mode: {runtime_mode}")
        if state.runtime_mode != runtime_mode:
            raise ValueError("Camera service and inspection state runtime modes must match.")
        self.state = state
        self.model = model
        self.camera_index = camera_index
        self.runtime_mode = runtime_mode
        self.quality_model = quality_model if quality_model is not None else segmenter
        if segmentation_interval is not None:
            quality_interval = segmentation_interval
        if segmentation_roi_padding is not None:
            quality_roi_padding = segmentation_roi_padding
        if quality_interval <= 0:
            raise ValueError("FISH_QUALITY_INTERVAL must be greater than zero.")
        if quality_inference_mode not in QUALITY_INFERENCE_MODES:
            raise ValueError(f"quality_inference_mode must be one of: {', '.join(QUALITY_INFERENCE_MODES)}.")
        if isinstance(quality_roi_padding, bool) or not isinstance(quality_roi_padding, int) or not 0 <= quality_roi_padding <= MAX_QUALITY_ROI_PADDING:
            raise ValueError(f"FISH_QUALITY_ROI_PADDING must be an integer between 0 and {MAX_QUALITY_ROI_PADDING}.")
        self.quality_interval = quality_interval
        self.quality_roi_padding = quality_roi_padding
        self.quality_inference_mode = quality_inference_mode
        self.segmentation_backend = segmentation_backend
        self._feature_measurement_profile = performance_profile or os.getenv("FISH_LIVE_PERFORMANCE_PROFILE")
        self._decision_samples: set[int] = set()
        self._configure_live_sampling()
        self.debug_inference = os.getenv("LEMURU_DEBUG_INFERENCE", "false").strip().lower() in {"1", "true", "yes", "on"}
        self.debug_enabled = os.getenv("LEMURU_RUNTIME_DIAGNOSTICS", "false").strip().lower() in {"1", "true", "yes", "on"}
        self.debug_paused = False
        self.operator_paused = False
        self.resume_after = 0.
        self.capture_mode = None
        self.orientation = 0
        self.named_backend = None
        self.presentation = {"mask_opacity": .12, "label_size": 1., "provisional": True,
                             "detector_score": False, "thumbnails": False}
        self.debug_capture_limit = max(1, int(os.getenv("LEMURU_DEBUG_CAPTURE_LIMIT", "50")))
        self._debug_capture_count = 0
        self._debug_session = datetime.now().astimezone().strftime("session_%Y%m%d_%H%M%S")
        self._debug_root = Path(__file__).resolve().parents[2] / "results" / "debug" / "model2" / self._debug_session
        self._hard_negative_root = Path(__file__).resolve().parents[2] / "results" / "hard_negatives" / self._debug_session
        self._hard_negative_records: dict[str, dict[str, object]] = {}
        # Startup-only experiment switch; does not change debug capture or inference.
        telemetry_recording = os.getenv("FISH_RUNTIME_TELEMETRY", "1").strip().lower() not in {"0", "false", "no", "off"}
        self._runtime_metrics = RuntimeDiagnostics(enabled=telemetry_recording)
        self._live_frames = LiveFrameStatus()
        self._latest_frames = LatestFrameQueue()
        self.raw_preview = RawPreview(os.getenv("FISH_RAW_PREVIEW_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"})
        self._capture_thread: Thread | None = None
        self._active_capture = None
        self._quality_pool = None
        self._surface_pool = None
        self._surface_jobs = []
        self._quality_generation = 0
        self._warmed_models = None
        self._pending_quality = None
        self._pending_finalizations = set()
        self.audit = None
        self.session_id = None
        self._last_capture_gap = 0.
        self._previous_packet_time = 0.
        self._last_sample_time = {}
        self._latest_part_overlays: dict[int, tuple[FishQualityObservation, CropBounds, int]] = {}
        self._latest_damage_evidence: dict[int, dict[str, object]] = {}
        self._frame_mask_context = None
        self._frame_damage_flags = {}
        self._frame_damage_results = {}
        self._last_frame_performance = {}
        self._frame_standalone_damage_seconds = 0.0
        self._skipped_model2_reasons: dict[str, int] = {}
        self._last_model1_debug: list[dict[str, object]] = []
        self._frame_index = 0
        # The underlying tracker may restart its IDs at zero/one after Stop,
        # calibration, or a policy change. Completed events survive those
        # operations, so reserve a fresh range for each tracker epoch.
        self._highest_track_id: int | None = None
        self._track_id_epoch_offset = 0
        self._last_segmented_frame: dict[int, int] = {}
        self._track_grades: dict[int, QualitySummary] = {}
        self._model2_failure_count = 0
        self._model2_retry_after = 0.0
        self._lifecycle_lock = Lock()
        self._processing_lock = RLock()
        self._camera_state_lock = RLock()
        self._stop_event = Event()
        self._thread: Thread | None = None
        self._finalizer_for: Thread | None = None
        self._models_prepared = False
        self._finalized = Event()
        self._finalized.set()
        self.on_worker_exit = None
        profile_path = camera_profile_path or Path(__file__).resolve().parents[2] / "configs" / "camera_settings.yaml"
        self.camera_controls = CameraHardwareController(camera_index, profile_path)
        self.camera_exposure = CameraExposureController(self.camera_controls)
        self._calibration_mode = False
        initial_profile = self.camera_controls.profile()
        self._camera_locked = bool(initial_profile.get("locked", False))
        existing_scenes = initial_profile.get("reference_scenes")
        self._reference_scenes: dict[str, dict[str, object]] = (
            {
                str(name): dict(record)
                for name, record in existing_scenes.items()
                if isinstance(record, Mapping)
            }
            if isinstance(existing_scenes, Mapping)
            else {}
        )
        self._image_statistics: dict[str, object] = {}
        # Retain only the latest bounded camera-open diagnostics.  These are
        # hardware/operator facts; they never affect detection or grading.
        self._camera_open_attempts: list[dict[str, object]] = []
        if isinstance(self.quality_model, YoloQualityModel):
            self.quality_model.set_debug_raw_output(self.debug_enabled)

    def _configure_live_sampling(self) -> None:
        """Read the shared engine policy at startup and every tracker reset."""
        from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule
        engine = getattr(self.quality_model, "_grading_engine", None)
        config = getattr(engine, "supporting_fusion_config", None)
        saved = getattr(config, "measurement_profile", None)
        self.performance_profile = self._feature_measurement_profile or (
            saved if isinstance(saved, str) else "realtime")
        if self.performance_profile not in {"realtime", "research"}:
            raise ValueError("FISH_LIVE_PERFORMANCE_PROFILE must be realtime or research.")
        self._sam_schedule = (AdaptiveSegmentationSchedule(minimum_frame_interval=self.quality_interval)
                              if self.segmentation_backend == "mobilesam_experimental"
                              and self.performance_profile == "realtime" else None)
        self._decision_samples.clear()
        self._last_sample_time = {}
        self._trails: dict[int, EvidenceTrail] = {}
        self._sampling_policy = EvidencePolicy.read()
        if hasattr(self, "_selected_frames"):
            self._selected_frames.close()
        self._selected_frames = SelectedFrames(self._sampling_policy.retained_frame_slots)
        self._last_batch_seconds = 0.

    def _pending_native_decisions(self, eligible):
        """Identify the next temporal confirmation without predicting a grade."""
        config = self.quality_model._grading_engine.supporting_fusion_config
        pending = set()
        for item in eligible:
            track_id = int(item.track_id)
            previous = self._track_grades.get(track_id)
            trail = self._trails.get(track_id)
            if trail and trail.ambiguity_streak >= 2:
                # One fresh native ownership check per unresolved episode. Never
                # relax assignment margins or present a crop as a missing head.
                if (not trail.recovery_attempted and not self._frame_damage_flags.get(track_id, {}).get("clipped")
                        and item.lifecycle == FishLifecycle.CONFIRMED):
                    pending.add(track_id)
                continue
            if previous is None or track_id in self._decision_samples:
                continue
            analysis = previous.analysis
            if analysis.get("verdict_reason_code") == "UG_ANATOMICAL_REJECTION_PENDING":
                pending.add(track_id)
                continue
            if not config.scoring_families or not (config.body_first or config.mode == "validated"):
                continue
            temporal = analysis.get("temporal_stability") or {}
            count = temporal.get("evidence_bearing_frame_count", 0)
            minimum = temporal.get("minimum_valid_frames", 0)
            deficits = temporal.get("required_region_deficit") or {}
            close_to_complete = bool(deficits) and max(deficits.values()) == 1
            if temporal.get("ready") is False and (close_to_complete or (count > 0 and count + 1 >= minimum)):
                pending.add(track_id)
        return pending

    def _live_source_context(self, detections):
        """Bind measurements to this camera in both full-frame and crop inference."""
        return {
            "source_id": f"camera:{self.camera_index}",
            "performance_profile": self.performance_profile,
            "feature_measurement_profile": self.performance_profile,
            "crop_retry_budget": self._sampling_policy.crop_retry_budget,
            "crop_retry_interval_frames": self._sampling_policy.crop_retry_interval_frames,
            "model1_detections": {
                d.track_id: {"predicted_label": d.model1_label, "confidence": d.confidence, "bbox": list(d.bbox)}
                for d in detections if d.track_id is not None
            },
        }

    def _reset_model_tracker(self) -> None:
        """Start a new ID range while preserving completed in-memory events."""
        self._collect_surfaces(wait=True)
        self._quality_generation += 1
        self._finish_quality(wait=True, discard=True)
        self._pending_finalizations.clear()
        self._configure_live_sampling()
        reset_tracker = getattr(self.model, "reset_tracker", None)
        if callable(reset_tracker):
            reset_tracker()
        self._track_id_epoch_offset = self._highest_track_id if self._highest_track_id is not None else 0

    def _scope_tracker_ids(self, detections: list[Any]) -> list[Any]:
        """Keep native tracker IDs stable and distinct across tracker resets."""
        scoped = []
        for detection in detections:
            if detection.track_id is None:
                scoped.append(detection)
                continue
            native_id = int(detection.track_id)
            if native_id < 0:
                # Negative IDs denote untracked detections, not identities.
                scoped.append(replace(detection, track_id=None))
                continue
            track_id = native_id + self._track_id_epoch_offset
            self._highest_track_id = max(self._highest_track_id if self._highest_track_id is not None else track_id, track_id)
            scoped.append(replace(detection, track_id=track_id) if track_id != native_id else detection)
        return scoped

    def _clear_calibration_tracking(self) -> None:
        """Drop transient IDs so calibration frames can never become events."""

        with self._processing_lock:
            self.drain_session_evidence()
            self._reset_model_tracker()
            self.state.tracking.reset_active_tracks()
            self._frame_index = 0
            self._latest_damage_evidence.clear()
            self._frame_mask_context = None
            self._frame_damage_flags.clear()
            self._frame_damage_results.clear()
            self._last_frame_performance.clear()
            self._model2_failure_count = 0
            self._model2_retry_after = 0.0
            self._last_segmented_frame.clear()
            self._last_sample_time.clear()
            self._track_grades.clear()
            self._latest_part_overlays.clear()
            self._latest_frames.clear()
            if self.quality_model is not None and hasattr(self.quality_model, "reset_tracks"):
                self.quality_model.reset_tracks()

    def reset_active_policy_evidence(self) -> None:
        """End all active fish evidence before a new acquisition policy starts.

        Completed counts/history remain intact; callers rotate the durable
        session snapshot after the physical-camera readback has succeeded.
        """

        self._clear_calibration_tracking()

    def calibration_mode(self) -> bool:
        with self._camera_state_lock:
            return self._calibration_mode

    def set_calibration_mode(self, enabled: bool) -> dict[str, object]:
        """Toggle the non-recording calibration path without restarting capture."""

        if not isinstance(enabled, bool):
            raise CameraControlError("calibration_mode must be true or false.")
        with self._camera_state_lock:
            if enabled and self._camera_locked:
                raise CameraControlError("Camera settings are locked. Unlock the inspection camera before calibration.")
            changed = self._calibration_mode != enabled
            self._calibration_mode = enabled
        if changed:
            if not enabled and self.camera_exposure.status().get("native_active"):
                # Native EV selected during calibration is now the acquisition
                # setting. Later display-only changes must never restore it.
                self.camera_exposure.clear()
            # Clear state on both enter and exit, preventing a partial crossing
            # before/after calibration from ever appearing in history.
            self._clear_calibration_tracking()
        return self.camera_status()

    def lock_camera_settings(self, locked: bool) -> dict[str, object]:
        """Make calibration controls read-only until an operator unlocks them."""

        if not isinstance(locked, bool):
            raise CameraControlError("locked must be true or false.")
        # Retain lock state with the actual hardware readback so a restart does
        # not silently turn a deliberately locked inspection camera editable.
        if self.camera_controls.connected:
            self.camera_controls.save_camera_profile(
                self._image_statistics,
                locked=locked,
                reference_scenes=self._reference_scenes,
                processing_resolution=self._processing_resolution(),
            )
        with self._camera_state_lock:
            self._camera_locked = locked
            if locked:
                self._calibration_mode = False
        if locked:
            if self.camera_exposure.status().get("native_active"):
                self.camera_exposure.clear()
            self._clear_calibration_tracking()
        return self.camera_status()

    def _require_camera_adjustment(self) -> None:
        with self._camera_state_lock:
            if self._camera_locked:
                raise CameraControlError("Camera settings are locked. Unlock the inspection camera before making changes.")
            if not self._calibration_mode:
                raise CameraControlError("Enable Calibration Mode before changing physical camera settings.")

    def update_camera_settings(self, values: dict[str, object]) -> dict[str, object]:
        self._require_camera_adjustment()
        result = self.camera_controls.apply_settings(values)
        if result.get("changed") and set(values) & {"exposure", "gain", "auto_exposure", "fps", "frame_width", "frame_height"}:
            self.camera_exposure.clear()
        return result

    def reset_camera_settings(self) -> dict[str, object]:
        self._require_camera_adjustment()
        result = self.camera_controls.reset_camera_settings()
        self.camera_exposure.clear()
        return result

    def update_camera_exposure(self, values: dict[str, object]) -> dict[str, object]:
        """Adjust the preview live; native writes retain calibration safeguards."""

        if not self.camera_controls.connected:
            raise CameraControlError("Start the inspection camera before adjusting exposure.")
        with self._camera_state_lock:
            allow_native = self._calibration_mode and not self._camera_locked
        if values.get("reset") is True:
            exposure = self.camera_exposure.reset(allow_native=allow_native)
        else:
            exposure = self.camera_exposure.configure(
                mode=values.get("mode"), ev=values.get("ev"), allow_native=allow_native,
            )
        return {
            "success": exposure.get("success", True),
            "changed": bool(exposure.get("hardware_changed")),
            "exposure": {**exposure, "available": True, "hardware_allowed": allow_native},
        }

    def _processing_resolution(self) -> list[int] | None:
        snapshot = self.state.snapshot()
        frame_size = snapshot.get("frame_size") if isinstance(snapshot, Mapping) else None
        if not isinstance(frame_size, (list, tuple)) or len(frame_size) != 2:
            return None
        try:
            width, height = int(frame_size[0]), int(frame_size[1])
        except (TypeError, ValueError):
            return None
        return [width, height] if width > 0 and height > 0 else None

    def save_camera_profile(self) -> dict[str, object]:
        self._require_camera_adjustment()
        return self.camera_controls.save_camera_profile(
            self._image_statistics,
            locked=self._camera_locked,
            reference_scenes=self._reference_scenes,
            processing_resolution=self._processing_resolution(),
        )

    def record_camera_reference(self, scene_type: object, note: object = None) -> dict[str, object]:
        """Retain measured, calibration-only reference-scene statistics.

        The operator declares the scene type; the service never guesses whether
        a frame is an empty conveyor or a representative fish.  The resulting
        data are informational acquisition evidence and never reach grading.
        """

        self._require_camera_adjustment()
        name = str(scene_type).strip()
        if name not in {"empty_conveyor", "representative_fish"}:
            raise CameraControlError("scene_type must be 'empty_conveyor' or 'representative_fish'.")
        comment = str(note).strip() if note is not None else ""
        with self._camera_state_lock:
            statistics = dict(self._image_statistics)
            if not statistics:
                raise CameraControlError("Capture at least one calibration frame before recording a reference scene.")
            record = {
                "scene_type": name,
                "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "operator_note": comment or None,
                "statistics": statistics,
            }
            self._reference_scenes[name] = record
        return {"success": True, "reference_scene": record, "pending_reference_scenes": dict(self._reference_scenes)}

    def confirm_camera_profile(
        self,
        *,
        operator_confirmed: object,
        operator_name: object = None,
        installation: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        """Persist explicit operator confirmation after a saved reference profile."""

        self._require_camera_adjustment()
        return self.camera_controls.confirm_camera_profile(
            operator_confirmed=operator_confirmed,
            operator_name=operator_name,
            installation=installation,
        )

    def load_camera_profile(self) -> dict[str, object]:
        self._require_camera_adjustment()
        result = self.camera_controls.load_camera_profile()
        self.camera_exposure.clear()
        with self._camera_state_lock:
            self._camera_locked = bool(result.get("profile", {}).get("locked", False)) if isinstance(result.get("profile"), dict) else False
            if self._camera_locked:
                self._calibration_mode = False
        return result

    def live_frame_status(self) -> dict[str, object]:
        """Read frame freshness without acquiring a camera or rerunning inference."""
        state = self.state.snapshot()
        return self._live_frames.snapshot(
            active=state["inspection_status"] in {"starting", "running", "stopping"},
            connected=state["camera_status"] == "connected",
            loading=state["inspection_status"] == "starting",
            paused=self.debug_paused or self.operator_paused,
        )

    def camera_status(self) -> dict[str, object]:
        """Return camera readbacks, preview exposure, and acquisition warnings."""

        data = self.camera_controls.settings()
        capabilities = self.camera_controls.capabilities()
        profile = self.camera_controls.profile()
        with self._camera_state_lock:
            calibration_mode = self._calibration_mode
            locked = self._camera_locked
            statistics = dict(self._image_statistics)
            pending_reference_scenes = dict(self._reference_scenes)
            open_attempts = [dict(item) for item in self._camera_open_attempts]
        warnings: list[dict[str, object]] = []
        drift = data.get("profile_drift") if isinstance(data.get("profile_drift"), Mapping) else {}
        for item in drift.get("warnings", []) if isinstance(drift, Mapping) else []:
            if isinstance(item, Mapping):
                warnings.append(dict(item))
        scenes = profile.get("reference_scenes") if isinstance(profile.get("reference_scenes"), Mapping) else {}
        empty = scenes.get("empty_conveyor") if isinstance(scenes, Mapping) else None
        empty_statistics = empty.get("statistics") if isinstance(empty, Mapping) and isinstance(empty.get("statistics"), Mapping) else {}
        reference = profile.get("reference") if isinstance(profile.get("reference"), Mapping) else {}
        reference_background = empty_statistics.get("background_mean_brightness") if isinstance(empty_statistics, Mapping) else None
        if reference_background is None and isinstance(reference, Mapping):
            reference_background = reference.get("background_brightness")
        background = statistics.get("background_mean_brightness", statistics.get("background_brightness"))
        if isinstance(reference_background, (int, float)) and isinstance(background, (int, float)):
            difference = abs(background - reference_background)
            threshold = max(15.0, abs(float(reference_background)) * 0.20)
            if difference >= threshold:
                warnings.append({
                    "code": "BACKGROUND_BRIGHTNESS_CHANGED",
                    "message": "Current background brightness differs significantly from the saved inspection reference.",
                    "difference": round(difference, 1),
                })
        return {
            **data,
            "capabilities": capabilities,
            "calibration_mode": calibration_mode,
            "locked": locked,
            "exposure": {
                **self.camera_exposure.status(),
                "available": bool(data.get("available")),
                "hardware_allowed": calibration_mode and not locked,
            },
            "image_statistics": statistics,
            "pending_reference_scenes": pending_reference_scenes,
            "configured_camera_index": self.camera_index,
            "configured_camera_note": "The camera index can be changed at runtime; the last selection is remembered as the default for the next start, and LEMURU_CAMERA_INDEX overrides it.",
            "open_attempts": open_attempts,
            "condition_warning": warnings[0] if warnings else None,
            "condition_warnings": warnings,
            "profile": profile,
        }

    @staticmethod
    def _camera_scan_limit() -> int:
        """Bound device probing so a missing driver cannot stall the request."""

        try:
            value = int(os.getenv("LEMURU_CAMERA_SCAN_LIMIT", "6"))
        except (TypeError, ValueError):
            value = 6
        return max(1, min(value, 12))

    def validate_camera_index(self, device_index: object) -> int:
        """Accept only an integer index inside the bounded scan range."""

        if isinstance(device_index, bool) or not isinstance(device_index, int):
            raise CameraControlError("Camera device index must be an integer.")
        limit = self._camera_scan_limit()
        if not 0 <= device_index < limit:
            raise CameraControlError(f"Camera device index must be between 0 and {limit - 1}.")
        return device_index

    def set_camera_index(self, device_index: int) -> None:
        """Select the device index the next camera worker opens."""

        self.camera_index = device_index
        self.camera_controls.select_camera_index(device_index)

    def camera_devices(self, cv2: Any | None = None) -> dict[str, object]:
        """Probe a bounded index range so an operator can select a camera.

        OpenCV exposes indexes, not physical device names, so availability is
        reported per index. The active device is reported without reopening it,
        and every other probed handle is released immediately.
        """

        backend_module = cv2
        if backend_module is None:
            import cv2 as backend_module  # type: ignore[no-redef]
        candidates = self._capture_backend_candidates(backend_module)
        preferred = self._requested_capture_backend() or self._saved_preferred_backend()
        if preferred is not None:
            candidates.sort(key=lambda candidate: 0 if candidate[2] == preferred else 1)
        _, backend, _ = candidates[0]
        limit = self._camera_scan_limit()
        active_index = self.camera_index if self.has_live_worker() else None
        devices: list[dict[str, object]] = []
        for index in range(limit):
            if index == active_index:
                devices.append({"index": index, "name": f"Camera #{index}", "available": True, "active": True})
                continue
            capture = None
            try:
                capture = backend_module.VideoCapture(index, backend) if backend is not None else backend_module.VideoCapture(index)
                available = bool(capture.isOpened())
            except Exception as exc:
                LOGGER.info("[CAMERA] Probe of camera index %s failed: %s", index, exc)
                available = False
            finally:
                if capture is not None:
                    try:
                        capture.release()
                    except Exception:
                        pass
            devices.append({"index": index, "name": f"Camera #{index}", "available": available, "active": False})
        return {
            "devices": devices,
            "configured_camera_index": self.camera_index,
            "scan_limit": limit,
            "active": active_index is not None,
            "note": "OpenCV reports device indexes, not brand names. Use Preview to identify the device.",
        }

    def set_runtime_diagnostics(self, updates: Mapping[str, object]) -> dict[str, object]:
        """Change debug-only capture/overlay controls without touching policy."""

        allowed = {"enabled", "paused"}
        unknown = set(updates) - allowed
        if unknown:
            raise CameraControlError(f"Unsupported runtime diagnostic setting(s): {', '.join(sorted(unknown))}.")
        for name in allowed:
            if name in updates and not isinstance(updates[name], bool):
                raise CameraControlError(f"Runtime diagnostic {name} must be boolean.")
        if "enabled" in updates:
            self.debug_enabled = bool(updates["enabled"])
            if isinstance(self.quality_model, YoloQualityModel):
                self.quality_model.set_debug_raw_output(self.debug_enabled)
        if "paused" in updates:
            self.debug_paused = bool(updates["paused"])
        return self.runtime_diagnostics()

    def mark_hard_negative(self, capture_id: str) -> dict[str, object]:
        """Operator-label a saved research crop without changing inference."""

        record = self._hard_negative_records.get(capture_id)
        if record is None:
            raise CameraControlError("Hard-negative capture was not found in this debug session.")
        record["operator_label"] = "NOT_FISH"
        record["labelled_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        metadata_path = record.get("metadata_path")
        if isinstance(metadata_path, str):
            try:
                Path(metadata_path).write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
            except OSError as exc:
                raise CameraControlError(f"Could not save NOT_FISH label: {exc}") from exc
        return dict(record)

    def surface_damage_evidence(self) -> dict[str, dict[str, object]]:
        """Return the latest conservative, non-grading damage evidence by track."""

        with self._processing_lock:
            return {str(track_id): dict(evidence) for track_id, evidence in self._latest_damage_evidence.items()}

    def runtime_diagnostics(self) -> dict[str, object]:
        """Expose only bounded debug telemetry; it is never used for grading."""

        raw_count = associated_count = rejected_count = unassigned_count = 0
        for observation, _bounds, _frame_id in tuple(self._latest_part_overlays.values()):
            debug = observation.analysis.get("model2_debug") if isinstance(observation.analysis, Mapping) else None
            if isinstance(debug, Mapping):
                raw_count += len(debug.get("raw_detections", ())) if isinstance(debug.get("raw_detections"), list) else 0
                associated_count += len(debug.get("selected_detections", ())) if isinstance(debug.get("selected_detections"), list) else 0
                rejected_count += len(debug.get("rejected_detections", ())) if isinstance(debug.get("rejected_detections"), list) else 0
                unassigned_count += len(debug.get("unassigned_detections", ())) if isinstance(debug.get("unassigned_detections"), list) else 0
        return {
            "fish_verification": (
                self.model.candidate_verification.diagnostics()
                if isinstance(self.model, YoloFishDetector) and self.model.candidate_verification is not None else {}
            ),
            "enabled": self.debug_enabled,
            "paused": self.debug_paused,
            "debug_capture_limit": self.debug_capture_limit,
            "debug_capture_count": self._debug_capture_count,
            "model2_raw_candidates": raw_count,
            "model2_associated_parts": associated_count,
            "model2_rejected_candidates": rejected_count,
            "model2_unassigned_candidates": unassigned_count,
            "model1_detections": list(self._last_model1_debug),
            "active_tracks": sum(row["lifecycle"] != FishLifecycle.TEMPORARILY_LOST
                                 for row in self.state.tracking.active_tracks()),
            "quality_inference_mode": self.quality_inference_mode,
            "performance_profile": self.performance_profile,
            "sam_schedule": self._sam_schedule.diagnostics() if self._sam_schedule is not None else None,
            "camera_open_attempts": self._camera_open_attempts_snapshot(),
            "timing_provenance": {
                "model1_inference": "Host-observed model call duration; GPU work may be asynchronous.",
                "model2_inference": "Host-observed duration per successful Model 2 call; GPU work may be asynchronous.",
                "tracker": "Model 1 tracker update; separate from event_tracking.",
                "event_tracking": "Inspection state/counting update, including durable-event target capture and queue hand-off; normal SQLite work is excluded, but pathological ordered backpressure is included.",
                "roi_extraction": "Crop mode: per-fish extraction; full-frame mode: summed extraction per Model 2 invocation.",
                "part_assignment": "Summed full-frame per-fish part translation and association-summary preparation, excluding association and grading.",
                "hsv": "Legacy alias for per-fish color-only extraction; excludes texture and part scoring.",
                "texture": "Per-fish texture extraction, included in grading_engine.",
                "grading_engine": "Per-fish grading; includes color, texture, and evidence preparation.",
                "total_processing": "Frame processing including stages and overlays, excluding JPEG and publication.",
                "capture_to_publish": "Capture timestamp to encoded JPEG publication in the server state; excludes client, network, and browser paint.",
                "first_detection_to_decision": "First persistent Model 1 detection to accepted verdict or qualifying line crossing.",
                "first_detection_to_verdict": "First persistent detection to async grade acceptance, independent of line crossing.",
                "first_detection_to_line": "First persistent detection to first qualifying directional crossing.",
                "sampling_wait": "First deferred due opportunity to fresh capture selected for this identity.",
                "quality_queue_wait": "Submission to execution start, once per shared batch.",
                "quality_batch": "Shared worker execution. Excludes background surface diagnostics.",
                "background_surface": "Optional per-fish diagnostics. Can overlap later batch execution.",
                "sam_refinement": "Includes retry prompts. Do not add to prompt or segmentation wall time.",
                "creation_to_first_commit": "Record creation to the first successful database delivery.",
                "lock_to_verdict_commit": "Grade lock to the first successful delivery of the locked verdict.",
                "event_persistence": "Background FIFO durable-event worker duration; normal SQLite work is outside frame processing and does not affect grading or counts.",
                "mjpeg_dispatch": "Generator yield-to-resume time, including consumer pacing; not browser paint or network latency.",
                "frontend_render": "Browser DOM render samples only while debug capture is enabled.",
                "note": "Stage windows overlap and do not sum to total processing. Counts and percentiles use bounded rolling samples.",
            },
            "skipped_model2_reasons": dict(self._skipped_model2_reasons),
            "frame_queue": self._latest_frames.snapshot(),
            "quality_queue": {"capacity": 1, "in_flight": int(self._pending_quality is not None)},
            "evidence_cache": {"active_trails": len(self._trails),
                               "track_grades": len(self._track_grades),
                               "last_batch_seconds": self._last_batch_seconds},
            "performance": self._runtime_metrics.snapshot(),
            "frame_performance": deepcopy(self._last_frame_performance),
            "hard_negative_records": list(self._hard_negative_records.values())[-20:],
            "artifacts": {
                "model2_directory": str(self._debug_root),
                "hard_negative_directory": str(self._hard_negative_root),
                "note": "Debug artifacts are bounded and never enter production inspection history or inference.",
            },
        }

    def record_frontend_render(self, milliseconds: float) -> None:
        """Accept a bounded browser render measurement for diagnostics only."""

        if not self.debug_enabled or not 0.0 <= milliseconds <= 60_000.0:
            return
        self._runtime_metrics.record_latency("frontend_render", milliseconds / 1000.0)

    def record_stream_dispatch(self, seconds: float) -> None:
        """Record MJPEG generator pacing without claiming network completion."""

        self._runtime_metrics.record_latency("mjpeg_dispatch", seconds)
        self._runtime_metrics.record_call("mjpeg_dispatch")

    def record_event_persistence(self, seconds: float) -> None:
        """Record background durable-write work without changing inspection decisions."""

        self._runtime_metrics.record_latency("event_persistence", seconds)

    def _record_model2_skip(self, reason: str) -> None:
        self._skipped_model2_reasons[reason] = self._skipped_model2_reasons.get(reason, 0) + 1
        self._runtime_metrics.increment(f"model2_skipped_{reason}")

    @staticmethod
    def _letterbox_preview(image: Any, image_size: int, cv2: Any) -> tuple[Any, dict[str, object]]:
        """Create a documented visual approximation of YOLO's square input."""

        height, width = image.shape[:2]
        ratio = min(image_size / max(1, width), image_size / max(1, height))
        resized_width, resized_height = max(1, round(width * ratio)), max(1, round(height * ratio))
        resized = cv2.resize(image, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
        left = (image_size - resized_width) // 2
        top = (image_size - resized_height) // 2
        preview = cv2.copyMakeBorder(
            resized,
            top,
            image_size - resized_height - top,
            left,
            image_size - resized_width - left,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114),
        )
        return preview, {
            "resize_method": "YOLO-compatible letterbox preview; model.predict performs the authoritative internal preprocessing",
            "scale": round(ratio, 8),
            "padding": {"left": left, "top": top, "right": image_size - resized_width - left, "bottom": image_size - resized_height - top},
        }

    def _save_debug_artifacts(
        self,
        frame: Any,
        crop: Any,
        detection: Any,
        bounds: CropBounds,
        observation: FishQualityObservation,
    ) -> None:
        """Save a bounded, research-only record of an exact Model 2 input."""

        if not self.debug_enabled or self._debug_capture_count >= self.debug_capture_limit:
            return
        try:
            import cv2

            directory = self._debug_root / f"fish_{int(detection.track_id)}"
            directory.mkdir(parents=True, exist_ok=True)
            token = f"frame_{self._frame_index:06d}"
            original = frame.copy()
            left, top, right, bottom = (int(round(value)) for value in detection.bbox)
            cv2.rectangle(original, (left, top), (right, bottom), (0, 220, 255), 2)
            cv2.putText(original, f"Track {detection.track_id}", (max(0, left), max(18, top - 5)), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 220, 255), 2, cv2.LINE_AA)
            rendered = crop.copy()
            debug = observation.analysis.get("model2_debug", {}) if isinstance(observation.analysis, Mapping) else {}
            raw = debug.get("raw_detections", ()) if isinstance(debug, Mapping) else ()
            for item in raw if isinstance(raw, list) else ():
                bbox = item.get("bbox") if isinstance(item, Mapping) else None
                if not isinstance(bbox, list) or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = (int(round(float(value))) for value in bbox)
                cv2.rectangle(rendered, (x1, y1), (x2, y2), (255, 255, 0), 1)
                cv2.putText(rendered, f"{item.get('source_class_name', 'part')} {float(item.get('confidence', 0)) * 100:.1f}%", (max(0, x1), max(13, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, .38, (255, 255, 0), 1, cv2.LINE_AA)
            model2_size = int(getattr(self.quality_model, "image_size", 640))
            tensor_preview, letterbox = self._letterbox_preview(crop, model2_size, cv2)
            cv2.imwrite(str(directory / f"{token}_original.jpg"), frame)
            cv2.imwrite(str(directory / f"{token}_model1_box.jpg"), original)
            cv2.imwrite(str(directory / f"{token}_roi.jpg"), crop)
            cv2.imwrite(str(directory / f"{token}_model2_input_preview.jpg"), tensor_preview)
            cv2.imwrite(str(directory / f"{token}_detections.jpg"), rendered)
            metadata = {
                "fish_id": int(detection.track_id),
                "frame_number": self._frame_index,
                "model1_box": list(detection.bbox),
                "padded_roi_box": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                "roi_original_dimensions": {"width": bounds.width, "height": bounds.height},
                "model2_input_dimensions": {"width": model2_size, "height": model2_size},
                "model2_confidence_threshold": getattr(self.quality_model, "confidence_threshold", None),
                "letterbox": letterbox,
                "raw_detections": raw,
                "selected_detections": debug.get("selected_detections", ()) if isinstance(debug, Mapping) else (),
                "note": "This is a debug-only, bounded artifact. It is not inspection history and cannot alter a prediction.",
            }
            (directory / f"{token}_metadata.json").write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
            self._debug_capture_count += 1
        except Exception as exc:  # Debug I/O must never stop the conveyor.
            LOGGER.warning("[DEBUG] Could not save Model 2 artifact: %s", exc)

    def _save_hard_negative_candidate(self, frame: Any, detection: Any, *, model2_compatible: bool) -> None:
        """Retain an operator-labelable Model 1 crop for future research only."""

        if not self.debug_enabled or self._debug_capture_count >= self.debug_capture_limit:
            return
        if detection.track_id is None:
            return
        try:
            import cv2

            crop, bounds = crop_fish(frame, detection.bbox, padding=0)
            confidence = f"{float(detection.confidence):.3f}"
            capture_id = f"frame_{self._frame_index:06d}_track_{int(detection.track_id)}_conf_{confidence}"
            self._hard_negative_root.mkdir(parents=True, exist_ok=True)
            image_path = self._hard_negative_root / f"{capture_id}.jpg"
            metadata_path = self._hard_negative_root / f"{capture_id}.json"
            metadata = {
                "capture_id": capture_id,
                "frame_number": self._frame_index,
                "track_id": int(detection.track_id),
                "candidate_id": (int(detection.track_id) - self._track_id_epoch_offset
                                 if detection.lifecycle == FishLifecycle.CANDIDATE else None),
                "confidence": float(detection.confidence),
                "bbox": list(detection.bbox),
                "width": bounds.width,
                "height": bounds.height,
                "aspect_ratio": round(bounds.width / bounds.height, 6) if bounds.height else None,
                "area": bounds.width * bounds.height,
                "model2_compatible_part_evidence": bool(model2_compatible),
                "operator_label": None,
                "image_path": str(image_path),
                "metadata_path": str(metadata_path),
                "research_only": True,
                "note": "Set operator_label to NOT_FISH only after review. This record never feeds live inference.",
            }
            cv2.imwrite(str(image_path), crop)
            metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
            self._hard_negative_records[capture_id] = metadata
            self._debug_capture_count += 1
        except Exception as exc:
            LOGGER.warning("[DEBUG] Could not save hard-negative candidate: %s", exc)

    def has_live_worker(self) -> bool:
        """Treat a worker as busy until its exit cleanup has completed."""
        with self._lifecycle_lock:
            return self._thread is not None

    def start(self) -> bool:
        with self._lifecycle_lock:
            if self._thread is not None:
                return False
            if not self._models_prepared and not self._prepare_models_locked():
                return False
            self._models_prepared = False
            self._reset_model_tracker()
            if self.quality_model is not None and hasattr(self.quality_model, "reset_tracks"):
                self.quality_model.reset_tracks()
            self._frame_index = 0
            self._model2_failure_count = 0
            self._model2_retry_after = 0.0
            self._last_segmented_frame.clear()
            self._last_sample_time.clear()
            self._track_grades.clear()
            self._latest_part_overlays.clear()
            self._latest_frames.clear()
            if not self.state.begin_start():
                return False
            self.operator_paused = False
            self.resume_after = 0.
            self._stop_event.clear()
            self._finalized.clear()
            self._thread = Thread(target=self._run, name="camera-inference", daemon=True)
            try:
                self._thread.start()
            except Exception as exc:
                self._thread = None
                self._finalized.set()
                self.state.mark_error(f"Could not start inspection worker: {exc}")
                raise
            return True

    def prepare_models(self) -> bool:
        """Resolve the real tracker before the durable startup snapshot."""
        with self._lifecycle_lock:
            self._models_prepared = self._thread is None and self._prepare_models_locked()
            return self._models_prepared

    def _prepare_models_locked(self) -> bool:
        if self.model.model is None:
            if not self.model.load():
                self.state.mark_error(self.model.error or "Model is unavailable.")
                return False
            self.state.set_model("ready", self.model.name, str(self.model.weights_path), f"Model ready on {self.model.device}.")
        if self.quality_model is not None and self.quality_model.model is None:
            if self.quality_model.load():
                self.state.set_segmenter("ready", self.quality_model.name, str(self.quality_model.weights_path), f"Quality Model ready on {self.quality_model.device}.")
            else:
                self.state.set_segmenter("unavailable", None, str(self.quality_model.weights_path) if self.quality_model.weights_path else None, self.quality_model.error or "Quality Model is unavailable.")
        strict_integrity = os.getenv("FISH_STRICT_MODEL_INTEGRITY", "0").strip().lower() in {"1", "true", "yes", "on"}
        if strict_integrity and getattr(self.model, "checkpoint_integrity", None) != "verified":
            self.state.mark_error("Strict model integrity requires a verified Model 1 checkpoint before inspection.")
            return False
        if strict_integrity and (self.quality_model is None or self.quality_model.model is None or getattr(self.quality_model, "checkpoint_integrity", None) != "verified"):
            self.state.mark_error("Strict model integrity requires a verified Model 2 checkpoint before inspection.")
            return False
        # Warm each pair once without creating tracks, feeding the evidence
        # accumulator or writing a session. Keep repeated starts and resets cheap.
        if (isinstance(self.model, YoloFishDetector) and isinstance(self.quality_model, YoloQualityModel)
                and self.quality_model.model is not None and self.model.checkpoint_integrity == "verified"
                and self.quality_model.checkpoint_integrity == "verified"):
            current = (id(self.model.model), id(self.quality_model.model))
            if current != self._warmed_models:
                t = monotonic()
                sample = np.zeros((360, 640, 3), dtype=np.uint8)
                try:
                    self.model.detect(sample)
                    self.quality_model._infer_parts(sample)
                except (RuntimeError, ValueError, OSError) as exc:
                    LOGGER.exception("Warm-up failed before camera acquisition")
                    self.state.mark_error(f"Model warm-up failed: {exc}")
                    return False
                self._warmed_models = current
                LOGGER.info("Live model warm-up took %.1f ms", (monotonic()-t)*1000)
        return True

    def stop(self, timeout: float | None = 3.0) -> bool:
        """Request stop; ``None`` waits for durable finalization during shutdown."""

        deadline = None if timeout is None else monotonic() + max(0.0, timeout)
        with self._lifecycle_lock:
            thread = self._thread
            if thread is None:
                self.state.mark_stopped()
                return False
            self._stop_event.set()
            self.state.mark_stopping()
        thread.join(timeout=None if deadline is None else max(0.0, deadline - monotonic()))
        self._schedule_finalizer(thread)
        return self._finalized.wait(None if deadline is None else max(0.0, deadline - monotonic()))

    def request_stop_after_current_frame(self, reason: str) -> None:
        """Safely stop a worker when a non-frame subsystem becomes unhealthy.

        This is deliberately non-blocking so callbacks invoked under the frame
        processing lock can request shutdown without attempting to join their
        own camera thread.
        """

        self.state.mark_error(str(reason))
        self._stop_event.set()

    def _schedule_finalizer(self, thread: Thread) -> None:
        """At most one daemon waits for a worker; API requests never wait on it."""
        with self._lifecycle_lock:
            if self._thread is not thread or self._finalizer_for is thread:
                return
            self._finalizer_for = thread
            FinalizerThread(target=self._wait_for_worker, args=(thread,), name="camera-finalizer", daemon=True).start()

    def _wait_for_worker(self, thread: Thread) -> None:
        thread.join()
        self._finalize_worker(thread)

    def _finalize_worker(self, thread: Thread) -> None:
        try:
            self._retire_evidence(set())
            self.state.tracking.prune_live_cache(set())
            self._clear_transient_state()
            if callable(self.on_worker_exit):
                self.on_worker_exit()
            if self.state.snapshot()["inspection_status"] != "errored":
                self.state.mark_stopped()
        except Exception as exc:
            LOGGER.exception("Could not finalize the inspection after worker exit")
            self.state.mark_error(f"Inspection cleanup failed: {exc}")
        finally:
            with self._lifecycle_lock:
                if self._thread is thread:
                    self._thread = None
                    self._finalizer_for = None
                    self._finalized.set()

    def _clear_transient_state(self) -> None:
        """Reset live-only state after Stop without clearing production totals."""

        with self._processing_lock:
            self._reset_model_tracker()
            self._frame_index = 0
            self._model2_failure_count = 0
            self._model2_retry_after = 0.0
            self._last_segmented_frame.clear()
            self._last_sample_time.clear()
            self._track_grades.clear()
            self._latest_part_overlays.clear()
            self._latest_damage_evidence.clear()
            self._frame_mask_context = None
            self._frame_damage_flags = {}
            self._frame_damage_results = {}
            self._last_frame_performance = {}
            self._latest_frames.clear()
            if self.quality_model is not None and hasattr(self.quality_model, "reset_tracks"):
                self.quality_model.reset_tracks()
            self.state.clear_transient_tracking()

    def reset_session(self) -> None:
        """Atomically reset tracker identities and all session event data."""

        with self._processing_lock:
            # A deliberate session reset clears history and starts Fish #1
            # again. Stop/calibration retain their collision-free ID range.
            self._highest_track_id = None
            self._track_id_epoch_offset = 0
            self._reset_model_tracker()
            self._frame_index = 0
            self._model2_failure_count = 0
            self._model2_retry_after = 0.0
            self._last_segmented_frame.clear()
            self._last_sample_time.clear()
            self._track_grades.clear()
            self._latest_part_overlays.clear()
            self._latest_damage_evidence.clear()
            self._frame_mask_context = None
            self._frame_damage_flags = {}
            self._frame_damage_results = {}
            self._last_frame_performance = {}
            self._latest_frames.clear()
            if self.quality_model is not None and hasattr(self.quality_model, "reset_tracks"):
                self.quality_model.reset_tracks()
            self._live_frames.reset()
            self._runtime_metrics = RuntimeDiagnostics(enabled=self._runtime_metrics.enabled)
            self._skipped_model2_reasons.clear()
            self._latest_frames.reset()
            self.raw_preview.invalidate()
            self._previous_packet_time = 0.
            self.state.reset_session()

    def _diagnostic_masks(self, frame):
        context = getattr(self, "_frame_mask_context", None)
        if context is None or not context.is_for_frame(frame) or context.frame_id != self._frame_index:
            context = RuntimeMaskContext(frame, frame_id=self._frame_index)
            self._frame_mask_context = context
        return context

    @staticmethod
    def _damage_parent_id(detection):
        return int(detection.track_id) if detection.track_id is not None else f"untracked:{id(detection)}"

    def _damage_flags(self, frame, detection, detections):
        key = self._damage_parent_id(detection)
        flags = getattr(self, "_frame_damage_flags", {}).get(key)
        if flags is not None:
            return flags
        box = detection.bbox
        return {"overlapping": any(other is not detection and boxes_overlap(box, other.bbox) for other in detections),
                "clipped": box[0] <= 0 or box[1] <= 0 or box[2] >= frame.shape[1] or box[3] >= frame.shape[0],
                "ambiguous": False}

    def _annotate(self, frame, detections, cv2, occupied: list[tuple[int, int, int, int]] | None = None):
        """Draw persistent IDs, live classifications, and the inspection line."""

        annotated = frame.copy()
        if occupied is None:
            occupied = []
        display = self.state.current_display_settings()
        height, width = annotated.shape[:2]
        config = self.state.tracking.config
        line_color = (0, 183, 235)
        if config.line_orientation == "vertical":
            coordinate = int(width * config.line_position)
            cv2.line(annotated, (coordinate, 0), (coordinate, height), line_color, 3)
            arrow = ">>" if config.conveyor_direction == "left_to_right" else "<<"
            label_position = (max(8, min(coordinate + 8, width - 190)), 25)
        else:
            coordinate = int(height * config.line_position)
            cv2.line(annotated, (0, coordinate), (width, coordinate), line_color, 3)
            arrow = "vv" if config.conveyor_direction == "top_to_bottom" else "^^"
            label_position = (8, max(22, coordinate - 9))
        cv2.putText(
            annotated,
            f"INSPECTION LINE {arrow}",
            label_position,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            line_color,
            2,
            cv2.LINE_AA,
        )

        active = {track["track_id"]: track for track in self.state.tracking.active_tracks()}
        verifier = self.model.candidate_verification if isinstance(self.model, YoloFishDetector) else None
        for detection in detections:
            left, top, right, bottom = (int(value) for value in detection.bbox)
            track = active.get(detection.track_id)
            verdict_source = ((track or {}).get("analysis") or {}).get("verdict_source")
            rejected = (verifier is not None and verifier.has_rejected_label(detection)
                        and verdict_source != MODEL1_DIRECT_REJECTION
                        and not (track and track.get("counted")
                                 and self.state.tracking.is_grade_locked(detection.track_id)))
            if detection.lifecycle == FishLifecycle.CANDIDATE or rejected:
                color = GRADE_COLORS_BGR["Rejected"] if rejected else (190, 170, 90)
                if display["outlines"]:
                    for x in range(left, right, 12):
                        for y in (top, bottom):
                            cv2.line(annotated, (x, y), (min(x + 6, right), y), color, 1)
                    for y in range(top, bottom, 12):
                        for x in (left, right):
                            cv2.line(annotated, (x, y), (x, min(y + 6, bottom)), color, 1)
                if display["fish_ids"]:
                    label = "Rejected (verifying fish)" if rejected else "Verifying"
                    _draw_readable_label(annotated, label, left, top, color, cv2, occupied)
                continue
            parent_id = self._damage_parent_id(detection)
            cached = getattr(self, "_frame_damage_results", {}).get(parent_id)
            if self.quality_model is None and not (track or {}).get("grade_locked"):
                # Preserve standalone diagnostics when no Model 2 is configured.
                # With Model 2, rendering never schedules foreground work on
                # interval/finalized frames or reuses another frame's evidence.
                _, damage_bounds = crop_fish(frame, detection.bbox, padding=0)
                standalone_started = perf_counter()
                damage = parent_damage(
                    frame, damage_bounds, parent_id,
                    mask_context=self._diagnostic_masks(frame), frame_id=self._frame_index,
                    parent_context=self._damage_flags(frame, detection, detections),
                )
                self._frame_standalone_damage_seconds += perf_counter() - standalone_started
            elif cached is not None:
                damage, damage_bounds = cached
            else:
                damage, damage_bounds = {}, None
            if damage and detection.track_id is not None:
                self._latest_damage_evidence[int(detection.track_id)] = {
                    key: value for key, value in damage.items() if key != "overlay_mask"
                }
            feature_layers = draw_current_features(frame, annotated,
                (active.get(detection.track_id) or {}).get('analysis') or {}, self._frame_index, detection.track_id, display)
            if not feature_layers['cracks'] and damage_bounds is not None and display.get("damage_overlays") and damage.get("status") == "suspected":
                draw_damage(annotated, damage, damage_bounds)
            counted = bool(track and track["counted"])
            quality = track.get("quality") if track else None
            analysis = (track or {}).get("analysis") or {}
            lock = analysis.get("grade_lock") or {}
            if lock.get("locked") and lock.get("grade") in GRADE_COLORS_BGR:
                quality = lock["grade"]
            elif quality is None and analysis.get("final_grade") == "Ungraded":
                quality = "Ungraded"
            color = GRADE_COLORS_BGR.get(quality, GRADE_COLORS_BGR["Ungraded"])
            mask_note = ""
            if display.get("fish_masks"):
                context = getattr(self, "_frame_mask_context", None)
                provider = getattr(context, "_experimental", None) if context is not None and context.is_for_frame(frame) else None
                candidate = provider.candidates.get(parent_id, {}) if provider is not None and provider.is_current() else {}
                pixels = candidate.get("mask")
                if isinstance(pixels, np.ndarray) and pixels.shape == frame.shape[:2] and pixels.dtype == np.bool_:
                    report = provider.report(parent_id)
                    reviewed = report.get("engineering_checks_passed") is True
                    fill_color = grade_mask_color(parent_id, quality)
                    alpha = self.presentation["mask_opacity"]
                    annotated[pixels] = ((1-alpha) * annotated[pixels] + alpha * np.asarray(fill_color)).astype(np.uint8)
                    contours, _ = cv2.findContours(pixels.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    cv2.drawContours(annotated, contours, -1, color, 1)
                    mask_note = "Mask: Estimated" if reviewed else "Mask: Requires Review"
                else:
                    mask_note = "Mask: Unavailable"
            if display["outlines"]:
                cv2.rectangle(annotated, (left, top), (right, bottom), color, 1)
            number = (track or {}).get("fish_number")
            identity = f"Fish #{number}" if number else (
                "Needs Review" if analysis.get("terminal_review") else
                "Finalized" if lock.get("locked") or (track or {}).get("grade_locked") else "Analyzing")
            label_parts: list[str] = []
            if display["fish_ids"]:
                label_parts.append(f"{identity} · COUNTED" if counted else identity)
            if display["grades"]:
                label_parts.append(str(quality or ("Ungraded" if counted else "Pending")))
            if self.presentation["detector_score"] and display["confidence"]:
                label_parts.append(f"det {detection.confidence:.0%}")
            if display["features"] and track and track.get("parts"):
                regions = sorted({str(part.get("region", "")) for part in track["parts"] if isinstance(part, dict) and part.get("region")})
                if regions:
                    label_parts.append("/".join(regions))
            label = " · ".join(label_parts)
            if mask_note:
                cv2.putText(annotated, mask_note, (max(0, left), max(14, min(height - 4, bottom + 14))), cv2.FONT_HERSHEY_SIMPLEX, .36, (220, 220, 220), 1, cv2.LINE_AA)
            if not label:
                continue
            held = provisional_evidence(track, "Ungraded") if (
                self.presentation["provisional"] and display["grades"] and track and (quality == "Ungraded" or counted and not quality)) else {}
            if held:
                # Hershey labels use ASCII. Reserve both lines in the same
                # collision rectangle, keeping the primary outline neutral.
                subtitle = held["provisional_display"].replace("\u00b7", "-")
                accent = GRADE_COLORS_BGR.get(held["provisional_grade"], color)
                draw_compact_label(annotated, label.replace("\u00b7", "-"), left, top, color, cv2, occupied,
                                   secondary=(subtitle, accent), size_factor=self.presentation["label_size"])
            elif self.presentation["label_size"] == 1:
                _draw_readable_label(annotated, label, left, top, color, cv2, occupied)
            else:
                draw_compact_label(annotated, label, left, top, color, cv2, occupied, size_factor=self.presentation["label_size"])
        return annotated

    def _annotate_debug_parts(self, annotated: Any, items: object, crop_bounds: CropBounds, color: tuple[int, int, int], prefix: str, cv2: Any, *, coordinate_space: str = "crop_local") -> None:
        """Draw the declared native or crop-local debug coordinates once."""

        if not isinstance(items, list):
            return
        height, width = annotated.shape[:2]
        for item in items:
            if not isinstance(item, Mapping):
                continue
            bbox = item.get("bbox")
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                continue
            try:
                values = tuple(float(value) for value in bbox)
            except (TypeError, ValueError, OverflowError):
                continue
            if not np.isfinite(values).all():
                continue
            space = item.get("coordinate_space", coordinate_space)
            if space == "original_frame":
                translated = clamp_bbox(values, width, height)
            elif space in {"crop_local", "full_frame_then_crop_local"}:
                translated = translate_bbox_to_frame(values, crop_bounds, width, height)
            else:
                continue
            if translated is None:
                continue
            left, top, right, bottom = (int(round(value)) for value in translated)
            cv2.rectangle(annotated, (left, top), (right, bottom), color, 2)
            if self.state.current_display_settings().get("model2_labels", False):
                label = f"{prefix}: {item.get('region', '?')} {item.get('grade', '')} {float(item.get('confidence', 0.0)) * 100:.1f}%"
                cv2.putText(annotated, label, (max(0, left), max(14, top - 4)), cv2.FONT_HERSHEY_SIMPLEX, .38, color, 1, cv2.LINE_AA)

    def _annotate_quality(self, annotated: Any, results: list[tuple[FishQualityObservation, CropBounds]], cv2: Any,
                          occupied: list[tuple[int, int, int, int]] | None = None) -> Any:
        """Overlay Model 2 boxes and optional raw detector trace layers.

        The production ``part_overlays`` switch now includes a visible box
        boundary.  It is no longer silently dependent on the unrelated global
        ``outlines`` switch, which was why enabled part overlays could look as
        though they had disappeared in the live feed.
        """

        height, width = annotated.shape[:2]
        display = self.state.current_display_settings()
        if occupied is None:
            occupied = []
        for result, crop_bounds in results:
            if display.get("roi_boundary", False):
                cv2.rectangle(annotated, (crop_bounds.x1, crop_bounds.y1), (crop_bounds.x2, crop_bounds.y2), (255, 255, 0), 1)
                cv2.putText(annotated, "Model 2 ROI", (crop_bounds.x1, max(14, crop_bounds.y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, .38, (255, 255, 0), 1, cv2.LINE_AA)
            for part in result.parts:
                part_region = getattr(part, "region", getattr(part, "part", ""))
                color = (180, 180, 180)
                translated = translate_bbox_to_frame(part.bbox, crop_bounds, width, height)
                if translated is not None:
                    left, top, right, bottom = translated
                    if display["part_overlays"]:
                        # Model 2 supplies a detection box, not a segmentation
                        # mask. Tint only the measured box and make its border
                        # independently visible at live-video scale.
                        target = annotated[max(0, int(top)):min(height, int(bottom) + 1), max(0, int(left)):min(width, int(right) + 1)]
                        if target.size:
                            tint = np.empty_like(target)
                            tint[:] = color
                            cv2.addWeighted(tint, 0.20, target, 0.80, 0, target)
                        cv2.rectangle(annotated, (int(left), int(top)), (int(right), int(bottom)), color, 1)
                    elif display["outlines"]:
                        cv2.rectangle(annotated, (int(left), int(top)), (int(right), int(bottom)), color, 1)
                    if display["features"]:
                        _draw_readable_label(annotated, part_region, int(left), int(top), color, cv2, occupied)
            debug = result.analysis.get("model2_debug") if isinstance(result.analysis, Mapping) else None
            geometry = result.analysis.get("fish_geometry", {})
            if display.get("features") and geometry.get("frame_id") == self._frame_index:
                draw_geometry(annotated, geometry)
            if self.debug_enabled and isinstance(debug, Mapping):
                # Model 2 overlays can be retained between scheduled frames.
                # Native diagnostic candidates describe their own source frame;
                # never paint a different frame or image-size snapshot as fresh.
                if ((debug.get("frame_id") is not None and str(debug["frame_id"]) != str(self._frame_index))
                        or debug.get("frame_width_px") not in (None, width)
                        or debug.get("frame_height_px") not in (None, height)):
                    continue
                space = debug.get("coordinate_space", "crop_local")
                if display.get("model2_raw_boxes", False):
                    self._annotate_debug_parts(annotated, debug.get("raw_detections"), crop_bounds, (0, 255, 255), "Raw", cv2, coordinate_space=space)
                if display.get("model2_associated_boxes", False):
                    self._annotate_debug_parts(annotated, debug.get("selected_detections"), crop_bounds, (255, 255, 0), "Associated", cv2, coordinate_space=space)
                if display.get("model2_rejected_boxes", False):
                    self._annotate_debug_parts(annotated, debug.get("rejected_detections"), crop_bounds, (0, 0, 255), "Rejected", cv2, coordinate_space=space)
                    self._annotate_debug_parts(annotated, debug.get("unassigned_detections"), crop_bounds, (0, 90, 255), "Unassigned", cv2, coordinate_space=space)
        return annotated

    def _annotate_part_preview(self, frame: Any, detections: list[PartDetection], cv2: Any) -> Any:
        """Draw raw part masks and boxes without fish IDs or inspection lines."""

        import numpy as np

        annotated = frame.copy()
        height, width = annotated.shape[:2]
        occupied: list[tuple[int, int, int, int]] = []
        for detection in detections:
            color = PART_GRADE_COLORS.get(detection.grade, (180, 180, 180))
            left, top, right, bottom = (int(round(value)) for value in detection.bbox)
            polygon = None
            try:
                if detection.mask and len(detection.mask) >= 3:
                    points = np.asarray(detection.mask, dtype=np.float32)
                    if points.shape == (len(detection.mask), 2) and np.isfinite(points).all():
                        points[:, 0] = np.clip(points[:, 0], 0, max(0, width - 1))
                        points[:, 1] = np.clip(points[:, 1], 0, max(0, height - 1))
                        polygon = np.rint(points).astype(np.int32).reshape((-1, 1, 2))
                        overlay = annotated.copy()
                        cv2.fillPoly(overlay, [polygon], color)
                        cv2.addWeighted(overlay, 0.22, annotated, 0.78, 0, annotated)
                        cv2.polylines(annotated, [polygon], True, color, 2, cv2.LINE_AA)
            except Exception:  # One malformed mask must fall back to its box without stopping the feed.
                polygon = None
            cv2.rectangle(annotated, (left, top), (right, bottom), color, 1)
            _draw_readable_label(annotated, str(detection.source_class_name), left, top, color, cv2, occupied)
        cv2.rectangle(annotated, (0, 0), (min(width - 1, 430), 48), (25, 32, 42), -1)
        cv2.putText(annotated, "PART MODEL PREVIEW", (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(annotated, "Raw parts - fish counting disabled", (10, 39), cv2.FONT_HERSHEY_SIMPLEX, 0.43, (210, 220, 230), 1, cv2.LINE_AA)
        return annotated

    def _update_image_statistics(self, frame: Any, detections: list[Any], cv2: Any) -> None:
        """Measure the untouched camera frame for calibration reference only.

        The numbers are deliberately not supplied to either model, HSV analysis,
        or the grading engine.  Bounding boxes are used only to exclude detected
        fish from the background estimate when they are available.
        """

        profile = self.camera_controls.profile()
        confirmed = profile.get("operator_confirmation") if isinstance(profile.get("operator_confirmation"), Mapping) else {}
        with self._camera_state_lock:
            monitor_conditions = self._calibration_mode or (
                self._camera_locked and bool(confirmed.get("confirmed"))
            )
        if not monitor_conditions:
            return
        try:
            import numpy as np

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            height, width = gray.shape[:2]
            fish_mask = np.zeros((height, width), dtype=bool)
            for detection in detections:
                bbox = getattr(detection, "bbox", None)
                if not bbox or len(bbox) != 4:
                    continue
                left, top, right, bottom = (int(round(value)) for value in bbox)
                left, right = max(0, min(width, left)), max(0, min(width, right))
                top, bottom = max(0, min(height, top)), max(0, min(height, bottom))
                if right > left and bottom > top:
                    fish_mask[top:bottom, left:right] = True
            frame_brightness = float(gray.mean())
            fish_brightness = float(gray[fish_mask].mean()) if fish_mask.any() else None
            background_mask = ~fish_mask
            background_brightness = float(gray[background_mask].mean()) if background_mask.any() else None
            contrast = abs(fish_brightness - background_brightness) if fish_brightness is not None and background_brightness is not None else None
            background_values = gray[background_mask]
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            hsv_means = hsv.reshape((-1, 3)).mean(axis=0)
            with self._camera_state_lock:
                self._image_statistics = {
                    "frame_brightness": round(frame_brightness, 1),
                    "fish_roi_brightness": round(fish_brightness, 1) if fish_brightness is not None else None,
                    "background_brightness": round(background_brightness, 1) if background_brightness is not None else None,
                    "background_mean_brightness": round(background_brightness, 1) if background_brightness is not None else None,
                    "background_median_brightness": round(float(np.median(background_values)), 1) if background_values.size else None,
                    "background_std_brightness": round(float(np.std(background_values)), 1) if background_values.size else None,
                    "fish_background_contrast": round(contrast, 1) if contrast is not None else None,
                    "frame_hsv_mean": {
                        "h": round(float(hsv_means[0]), 2),
                        "s": round(float(hsv_means[1]), 2),
                        "v": round(float(hsv_means[2]), 2),
                    },
                }
        except Exception as exc:
            LOGGER.debug("[CAMERA] Could not calculate calibration statistics: %s", exc)

    def _record_quality_observation(
        self,
        detection: Any,
        result: FishQualityObservation,
        crop_bounds: CropBounds,
        crop_shape: tuple[int, ...],
        fresh: list[tuple[FishQualityObservation, CropBounds]],
        *,
        frame: Any | None = None,
        crop: Any | None = None,
        overlapping: bool = False,
        batch: QualityBatch | None = None,
    ) -> None:
        """Attach Model 1 provenance without changing Model 2 grade evidence."""

        source_index = batch.index if batch else self._frame_index
        context = batch.context if batch else self._frame_mask_context
        summary = result.summary()
        prior = self._track_grades.get(detection.track_id)
        sampling = getattr(context, "adaptive_segmentation", None) or {}
        if prior and deferred_head_review(prior.analysis, summary.analysis,
                                           native_deferred=sampling.get("backend") == "geometry_only"):
            from src.inference.head_state import withhold_deferred_head
            held = withhold_deferred_head(summary.analysis, prior.analysis)
            summary = replace(summary, quality=None, quality_confidence=None, analysis=held)
        candidate = detection.lifecycle == FishLifecycle.CANDIDATE
        if candidate:
            verifier = self.model.candidate_verification
            minimum_part_confidence = result.analysis.get("model2_evidence", {}).get("part_evidence_threshold", 0.)
            evidence = candidate_evidence(detection, result, crop_bounds, source_index, overlapping=overlapping,
                                          minimum_part_confidence=max(verifier.config.part_confidence, minimum_part_confidence))
            verifier.corroborate(int(detection.track_id) - self._track_id_epoch_offset,
                                captured_at=batch.captured_at if batch else None, **evidence)
        analysis = dict(summary.analysis)
        trail = self._trails.get(detection.track_id)
        if trail is not None:
            received = monotonic()
            trace = dict(analysis.get("quality_trace") or {})
            trace["result_received"] = received
            if is_lockable_verdict(summary, require_temporal_evidence=True):
                trace["gates_satisfied"] = received
            analysis["quality_trace"] = trace
            trail.record(source_index, analysis, result.parts, received_at=received)
            if self._sampling_policy.crack_shadow and not trail.ambiguity_streak:
                from src.inference.crack_shadow import assess
                try:
                    shadow = assess(analysis, detection.track_id, source_index, trail.previous_crack)
                    if shadow:
                        analysis["crack_shadow"] = shadow
                    trail.previous_crack = shadow
                except (TypeError, ValueError, KeyError, IndexError):
                    trail.previous_crack = None
                    self._runtime_metrics.increment("crack_shadow_unavailable")
            analysis["live_evidence"] = trail.snapshot()
        crop_height, crop_width = crop_shape[:2]
        analysis["model1_detection"] = {
            "confidence": detection.confidence,
            "predicted_label": detection.model1_label,
            "source": "Model 1 whole-fish detector",
            "note": "Detection confidence is retained for traceability and does not modify Model 2 grade scores.",
        }
        model2_detections = [
            {
                "label": getattr(part, "source_class_name", getattr(part, "class_name", "unknown")),
                "region": getattr(part, "region", getattr(part, "part", "unknown")),
                "grade": getattr(part, "grade", getattr(part, "quality", "unknown")),
                "evidence_score": getattr(part, "confidence", None),
                "crop_bbox": list(getattr(part, "bbox", ())),
            }
            for part in result.parts
        ]
        inference = analysis.get("quality_inference") if isinstance(analysis.get("quality_inference"), dict) else {}
        inference = dict(inference)
        inference.setdefault("crop_bounds", [crop_bounds.x1, crop_bounds.y1, crop_bounds.x2, crop_bounds.y2])
        inference.setdefault(
            "padding_hit_frame_limits",
            crop_bounds.x1 == 0 or crop_bounds.y1 == 0 or crop_bounds.x2 == (self.state.frame_size or (0, 0))[0] or crop_bounds.y2 == (self.state.frame_size or (0, 0))[1],
        )
        analysis["quality_inference"] = inference
        analysis["inference_debug"] = {
            "model1_detection": {
                "fish_id": detection.track_id,
                "confidence": detection.confidence,
                "frame_bbox": list(detection.bbox),
            },
            "fish_crop_dimensions": {"width": crop_width, "height": crop_height},
            "model2_detections": model2_detections,
            "weighted_scores": dict(analysis.get("weighted_scores", {})),
            "final_decision": {
                "grade": analysis.get("final_grade", "Ungraded"),
                "support": analysis.get("final_score"),
                "best_evidence_grade": analysis.get("provisional_grade"),
                "best_evidence_support": analysis.get("provisional_score"),
                "status": analysis.get("verdict_status"),
                "reason_codes": analysis.get("reason_codes", analysis.get("verdict_reason_code")),
            },
        }
        if self.debug_inference:
            LOGGER.info(
                "[Model 2] track %s detections=%s weighted_scores=%s final=%s (%s)",
                detection.track_id,
                model2_detections,
                analysis["inference_debug"]["weighted_scores"],
                analysis["inference_debug"]["final_decision"].get("grade"),
                analysis["inference_debug"]["final_decision"].get("status"),
            )
        traceability = analysis.get("traceability") if isinstance(analysis.get("traceability"), dict) else {}
        traceability = dict(traceability)
        traceability.update({
            "model1_checkpoint": self.model.weights_path.name if getattr(self.model, "weights_path", None) else None,
            "model1_checkpoint_sha256": getattr(self.model, "checkpoint_sha256", None),
            "model1_detector_threshold": getattr(self.model, "confidence_threshold", self.state.confidence_threshold),
            "detection_threshold": getattr(self.model, "confidence_threshold", self.state.confidence_threshold),
            "tracker_backend": getattr(self.model, "tracker_backend", "iou_fallback"),
            "model2_inference_interval_frames": self.quality_interval,
            "model2_inference_frame_id": source_index,
            "model2_candidate_grading_frames": analysis.get("candidate_frame_count"),
            "model2_usable_grading_frames": analysis.get("observation_count"),
        })
        analysis["traceability"] = traceability
        quality_details = analysis.get("frame_quality")
        latest_quality = quality_details.get("latest") if isinstance(quality_details, dict) else None
        latest_quality = latest_quality if isinstance(latest_quality, dict) else {}
        analysis["inspection_source"] = {
            "type": "live_camera", "frame_id": source_index,
            "frame_width_px": frame.shape[1] if frame is not None else latest_quality.get("frame_width"),
            "frame_height_px": frame.shape[0] if frame is not None else latest_quality.get("frame_height"),
        }
        analysis["observation_accounting"] = {
            "model2_inference_interval_frames": self.quality_interval,
            "model2_inference_frame_id": source_index,
            "candidate_grading_frames": analysis.get("candidate_frame_count"),
            "usable_grading_frames": analysis.get("observation_count"),
            "note": "Candidate and usable grading-frame counts are keyed to the persistent Model 1 track ID.",
        }
        if batch is None and frame is not None and not candidate:
            damage_seconds = self._record_surface_evidence(frame, detection, analysis)
        performance = analysis.get("performance") if isinstance(analysis.get("performance"), dict) else {}
        performance = dict(performance)
        performance["observation_frame_id"] = source_index
        if batch is None and frame is not None and not candidate:
            performance["structural_damage_ms"] = milliseconds(damage_seconds)
        detector_seconds = batch.detector_seconds if batch else getattr(self.model, "last_inference_seconds", None)
        performance["model1_inference_ms"] = round(float(detector_seconds) * 1000, 3) if detector_seconds is not None else None
        compute = getattr(self.quality_model, "compute", None)
        performance["compute_report"] = compute.to_dict() if compute is not None and hasattr(compute, "to_dict") else {}
        if frame is not None:
            performance["mask_context"] = (context if batch else self._diagnostic_masks(frame)).diagnostics()
            performance["mask_context_scope"] = "shared_frame_cumulative_at_this_observation; never sum across fish"
        if batch is not None:
            performance.update(capture_to_evidence_ms=round((monotonic()-batch.captured_at)*1000, 3),
                               timing_scope="asynchronous_quality_from_source_frame")
            analysis["frame_performance"] = {"source_frame": source_index,
                "captured_monotonic": batch.captured_at, "timing_scope": performance["timing_scope"],
                "model1_inference_ms": performance["model1_inference_ms"]}
        analysis["performance"] = performance
        serialized_parts = []
        for index, payload in enumerate(summary.parts):
            serialized = dict(payload)
            local_bbox = list(serialized["bbox"])
            serialized.update(
                bbox=[local_bbox[0] + crop_bounds.x1, local_bbox[1] + crop_bounds.y1,
                      local_bbox[2] + crop_bounds.x1, local_bbox[3] + crop_bounds.y1],
                crop_local_bbox=local_bbox,
                coordinate_space="original_frame",
            )
            source_part = result.parts[index]
            if isinstance(source_part, PartDetection) and source_part.mask:
                serialized["crop_local_mask"] = [list(point) for point in source_part.mask]
                serialized["mask"] = [[x + crop_bounds.x1, y + crop_bounds.y1] for x, y in source_part.mask]
                serialized["mask_coordinate_space"] = "original_frame"
            serialized_parts.append(serialized)
        # Durable live events use frame coordinates, while the renderer keeps
        # the original crop-local PartDetection objects below.
        summarized = replace(summary, parts=tuple(serialized_parts), analysis=analysis)
        # Retain the strongest provisional evidence through an isolated bad
        # observation. Never mask a new rejection or an integrity hold.
        if (prior and prior.quality is None and summarized.quality is None
                and prior.analysis.get("provisional_grade")
                and analysis.get("verdict_reason_code") in {"UG_MISSING_PART_EVIDENCE", "UG_TEMPORAL_EVIDENCE"}
                and not analysis.get("provisional_grade")
                and (analysis.get("observation_count") or 0) <= (prior.analysis.get("observation_count") or 0)):
            summarized = replace(prior, analysis={**prior.analysis, "latest_withheld_observation": {
                "frame_id": source_index, "reason": analysis.get("verdict_reason_code")}})
        self._track_grades[detection.track_id] = summarized
        self._last_segmented_frame[detection.track_id] = source_index
        overlay_observation = FishQualityObservation(
            summarized.track_id,
            summarized.quality,
            summarized.quality_confidence,
            tuple(result.parts),
            dict(summarized.quality_votes),
            dict(summarized.analysis),
        )
        if batch is None:
            self._latest_part_overlays[int(detection.track_id)] = (overlay_observation, crop_bounds, source_index)
        fresh.append((overlay_observation, crop_bounds))
        diagnostics = analysis.get("model2_debug") if isinstance(analysis.get("model2_debug"), Mapping) else {}
        raw = diagnostics.get("raw_detections", ()) if isinstance(diagnostics, Mapping) else ()
        for item in raw if isinstance(raw, list) else ():
            if isinstance(item, Mapping):
                confidence = item.get("confidence")
                region = item.get("region")
                if isinstance(confidence, (float, int)) and isinstance(region, str):
                    self._runtime_metrics.record_confidence(region, float(confidence))
        # Full-frame inference grades several fish before returning; read each
        # observation's own timing rather than the model's last fish timing.
        for stage, key in (("grading_engine", "grading_engine_ms"), ("hsv", "hsv_processing_ms"),
                           ("color", "color_processing_ms"), ("texture", "texture_processing_ms"),
                           ("supporting_measurement", "supporting_measurement_ms"),
                           ("native_crack", "native_crack_ms"), ("mask_processing", "mask_preprocessing_ms"),
                           ("grading_policy", "grading_policy_ms"), ("geometry", "geometry_processing_ms"),
                           ("feature_normalization", "feature_normalization_ms"),
                           ("structural_damage", "structural_damage_ms")):
            elapsed_ms = performance.get(key)
            if isinstance(elapsed_ms, (int, float)) and not isinstance(elapsed_ms, bool):
                self._runtime_metrics.record_latency(stage, elapsed_ms / 1000.0)
        self._runtime_metrics.record_call("model2_roi")
        if frame is not None and crop is not None and not candidate:
            self._save_debug_artifacts(frame, crop, detection, crop_bounds, overlay_observation)

    def _record_surface_evidence(self, frame, detection, analysis):
        track_id = int(detection.track_id)
        _, bounds = crop_fish(frame, detection.bbox, padding=0)
        flags = dict(self._frame_damage_flags.get(track_id, {}))
        association = (analysis.get("quality_inference") or {}).get("association") or {}
        flags["ambiguous"] = bool(association.get("ambiguous"))
        self._frame_damage_flags[track_id] = flags
        started = monotonic()
        damage = parent_damage(frame, bounds, track_id, mask_context=self._diagnostic_masks(frame),
                               parent_context=flags, frame_id=self._frame_index, single_use=True)
        elapsed = monotonic() - started
        self._frame_damage_results[track_id] = (dict(damage), bounds)
        damage.pop("overlay_mask", None)
        for key in ("brightness", "oiliness"):
            if key in damage:
                analysis[key] = damage.pop(key)
        analysis["surface_damage"] = damage
        self._latest_damage_evidence[track_id] = dict(damage)
        return elapsed

    def _retire_evidence(self, retained_ids):
        for key in self._trails.keys() - retained_ids:
            trail = self._trails.pop(key)
            if not self.state.tracking.is_grade_locked(key):
                trail.terminal_reason = trail.terminal_reason or "inspection_ended_without_verdict"
                if self.audit:
                    self.audit.emit(self.session_id, "evidence_retired", identity=key,
                        recorded=self.state.tracking.is_counted(key), reason=trail.terminal_reason)
            if self.state.tracking.is_counted(key):
                self.state.tracking.update_event_analysis(key, {"live_evidence": {**trail.snapshot(), "retired": True},
                    **({"terminal_review": trail.terminal_reason} if trail.terminal_reason else {})})

    def _prune_track_evidence(self, retained_ids: set[int]) -> None:
        """Keep Model 2 state only while the domain tracker retains its identity."""
        self._decision_samples.intersection_update(retained_ids)
        # A late worker still owns its source evidence even after the track is
        # no longer visible. Archive accounting once that result is consumed.
        pending = {d.track_id for d in self._pending_quality[0].selected} if self._pending_quality else set()
        self._retire_evidence(retained_ids | pending)
        if self._quality_pool is not None:
            self.state.tracking.prune_live_cache(retained_ids | pending | self._pending_finalizations)
        self._latest_damage_evidence = {k: v for k,v in self._latest_damage_evidence.items() if k in retained_ids}
        self._last_sample_time = {k: v for k,v in self._last_sample_time.items() if k in retained_ids}
        self._track_grades = {track_id: grade for track_id, grade in self._track_grades.items() if track_id in retained_ids}
        self._last_segmented_frame = {track_id: seen for track_id, seen in self._last_segmented_frame.items() if track_id in retained_ids}
        self._latest_part_overlays = {track_id: overlay for track_id, overlay in self._latest_part_overlays.items() if track_id in retained_ids}
        if self._pending_quality is None and self.quality_model is not None and hasattr(self.quality_model, "prune_tracks"):
            self.quality_model.prune_tracks(retained_ids)

    def _record_model2_failures(self, frame: Any, detections: list[Any], message: str) -> None:
        """Replace affected live results with explicit, non-fabricated abstentions."""
        ids = {int(item.track_id) for item in detections}
        # A failed inference discards the temporal window. Its replacement
        # window still needs a native confirmation before it can lock.
        self._decision_samples.difference_update(ids)
        if isinstance(self.quality_model, YoloQualityModel):
            self.quality_model.discard_tracks(ids)
        for detection in detections:
            track_id = int(detection.track_id)
            self._latest_part_overlays.pop(track_id, None)
            self._last_segmented_frame.pop(track_id, None)
            try:
                if not isinstance(self.quality_model, YoloQualityModel):
                    raise RuntimeError("Canonical Model 2 unavailable-observation adapter is unavailable")
                crop, bounds = crop_fish(frame, detection.bbox, padding=self.quality_roi_padding)
                result = self.quality_model.unavailable_observation(
                    crop, track_id, frame_id=self._frame_index,
                    detection_confidence=detection.confidence, parent_bbox=detection.bbox,
                    frame_shape=frame.shape, error=message,
                )
                self._record_quality_observation(detection, result, bounds, crop.shape, [])
                self._latest_part_overlays.pop(track_id, None)
                self._last_segmented_frame.pop(track_id, None)
            except Exception:
                LOGGER.exception("Could not build Model 2 abstention for track %s; recording a minimal failure result.", track_id)
                if isinstance(self.quality_model, YoloQualityModel):
                    self.quality_model.discard_tracks({track_id})
                self._track_grades[track_id] = QualitySummary(track_id, None, None, analysis={
                    "final_grade": "Ungraded", "final_score": None,
                    "verdict_status": "NEEDS_REVIEW", "verdict_reason_code": "UG_MODEL2_UNAVAILABLE",
                    "reason_codes": ["UG_MODEL2_UNAVAILABLE"],
                    "verdict_reason_text": "Model 2 inference failed; no quality grade was issued.",
                    "model2_available": False, "model2_error": message,
                })

    def _apply_model1_rejection(self, detection, verifier):
        if verifier is None or detection.lifecycle != FishLifecycle.CONFIRMED or detection.track_id is None:
            return False
        track_id = int(detection.track_id)
        if self.state.tracking.is_counted(track_id) and self.state.tracking.is_grade_locked(track_id):
            return False
        previous = self._track_grades.get(track_id)
        if previous and previous.analysis.get("verdict_source") == MODEL1_DIRECT_REJECTION:
            return True
        if self._frame_damage_flags.get(track_id, {}).get("clipped"):
            return False
        evidence = verifier.direct_rejection(track_id - self._track_id_epoch_offset)
        if evidence is None:
            return False
        analysis = model1_rejection_analysis(
            evidence, reason="Model 1 detected this verified fish as Rejected.",
        )
        analysis.update(
            model1_detection={"confidence": detection.confidence, "predicted_label": "Rejected"},
            temporal_stability={"ready": True, "model1_rejected_observations": evidence["observations"]},
            traceability={
                "model1_checkpoint": self.model.weights_path.name if self.model.weights_path else None,
                "model1_checkpoint_sha256": self.model.checkpoint_sha256_full or self.model.checkpoint_sha256,
                "model1_rejected_threshold": evidence["threshold"],
            },
        )
        self._track_grades[track_id] = QualitySummary(track_id, "Rejected", evidence["minimum_confidence"], analysis=analysis)
        self._latest_part_overlays.pop(track_id, None)
        return True

    def drain_session_evidence(self):
        """Run under the processing lock while the original durable target is still active."""
        self._finish_quality(wait=True)
        self._collect_surfaces(wait=True)
        self._retire_evidence(set())

    def _collect_surfaces(self, *, wait=False):
        while self._surface_jobs and (wait or self._surface_jobs[0][1].done()):
            batch, future = self._surface_jobs.pop(0)
            try:
                rows = future.result()
            except Exception:
                LOGGER.exception("Optional surface analysis failed for frame %s", batch.index)
                rows = {d.track_id: ({"surface_damage": {"status": "unavailable",
                        "reason": "background_surface_failed", "used_for_grading": False}}, 0.)
                        for d in batch.selected}
                self._runtime_metrics.increment("surface_failures")
            if batch.generation != self._quality_generation:
                continue
            for key, (updates, elapsed) in rows.items():
                grade = self._track_grades.get(key)
                current = grade and (grade.analysis.get("inspection_source") or {}).get("frame_id") == batch.index
                if current:
                    self._track_grades[key] = replace(grade, analysis={**grade.analysis, **updates,
                        "performance": {**grade.analysis.get("performance", {}),
                        "structural_damage_scope": "background", "structural_damage_ms": round(elapsed*1000, 3)}})
                    self._latest_damage_evidence[key] = updates["surface_damage"]
                attached = self.state.tracking.attach_surface(key, batch.index, updates, elapsed)
                if not attached and not current:
                    self._runtime_metrics.increment("superseded_surfaces")
        if wait and self._surface_pool is not None:
            self._surface_pool.shutdown()
            self._surface_pool = None

    def _finish_quality(self, *, wait=False, discard=False):
        """Only the tracking owner publishes results. Reset waits for outstanding native work."""
        self._collect_surfaces()
        pending = self._pending_quality
        if pending is None:
            return
        batch, future = pending
        if not wait and not future.done():
            return
        self._pending_quality = None
        verifier = getattr(self.model, "candidate_verification", None)
        try:
            self._consume_quality(batch, future, discard=discard)
        finally:
            if verifier is not None:
                verifier.end_quality_batch()

    def _consume_quality(self, batch, future, *, discard):
        if discard or batch.generation != self._quality_generation:
            # Cancel unstarted work, or wait for a running model before resetting its caches.
            # A failed job from another generation must not back off this one.
            if not future.cancel():
                future.exception()
            self._runtime_metrics.increment("discarded_old_quality_batches")
            return
        try:
            observations = future.result()
        except Exception as exc:
            LOGGER.exception("Live quality job failed for frame %s", batch.index)
            message = f"Model 2 frame {batch.index} failed: {exc}"
            self.state.set_segmenter("error", self.quality_model.name, str(self.quality_model.weights_path), message)
            self._decision_samples.difference_update(d.track_id for d in batch.selected)
            self._runtime_metrics.increment("failed_quality_batches")
            self._model2_failure_count = min(6, self._model2_failure_count + 1)
            self._model2_retry_after = monotonic() + min(5., .25 * 2**(self._model2_failure_count-1))
            if self.audit:
                for detection in batch.selected:
                    self.audit.emit(self.session_id, "quality_error", identity=detection.track_id,
                        frame_id=batch.index, reason=str(exc), finalization_blockers=["quality_job_failed"])
            self._finalize_ready_tracks()
            return
        finally:
            if self._sam_schedule is not None:
                self._sam_schedule.record(batch.context.diagnostics().get("segmentation_ms", 0.))
        if self._model2_failure_count:
            self._model2_failure_count = 0
            self._model2_retry_after = 0.
            self.state.set_segmenter("ready", self.quality_model.name, str(self.quality_model.weights_path),
                                     "Quality Model inference recovered.")
        selected_frames = []
        surfaces = []
        for detection, result, bounds, analysis in observations:
            key = detection.track_id
            trail = self._trails.get(key)
            association = (analysis.get("quality_inference") or {}).get("association") or {}
            reason = ("missing_result" if result is None else
                      "identity_mismatch" if result.track_id != key or key not in batch.flags
                          or analysis.get("fish_id") not in (None, key) else
                      "source_frame_mismatch" if association.get("frame_id") not in (None, batch.index) else
                      "identity_retired" if trail is None or trail.first > batch.captured_at else
                      "out_of_order_result" if batch.index <= max(trail.last_result_frame,
                          self._last_segmented_frame.get(key, -1)) else None)
            if reason:
                self._runtime_metrics.increment("invalidated_quality_results")
                if self.audit:
                    self.audit.emit(self.session_id, "quality_invalidated", identity=key,
                                    frame_id=batch.index, reason=reason)
                continue
            if self.state.tracking.is_grade_locked(key):
                self._runtime_metrics.increment("invalidated_quality_results")
                if self.audit:
                    self.audit.emit(self.session_id, "quality_skipped", identity=key, frame_id=batch.index,
                        reason="already_finalized", grade=self.state.tracking.locked_grade(key))
                continue
            # Admit optional work only after mandatory inference. A busy
            # diagnostic worker must never move a whole batch of surface
            # measurements onto the grading thread.
            run_surface = batch.defer_surface and (not batch_options.SURFACE or len(self._surface_jobs) < 2)
            if batch.defer_surface and not run_surface:
                analysis["surface_damage"] = {"status": "unavailable", "frame_id": batch.index,
                    "reason": "supplementary_queue_full", "used_for_grading": False}
                self._runtime_metrics.increment("surface_skipped_busy")
            self._record_quality_observation(detection, replace(result, analysis=analysis), bounds,
                (bounds.height, bounds.width, batch.frame.shape[2]), [], frame=batch.frame,
                overlapping=batch.flags[key]["overlapping"], batch=batch)
            grade = self._track_grades[key]
            if (grade.analysis.get("inspection_source") or {}).get("frame_id") == batch.index:
                self._latest_damage_evidence[key] = analysis["surface_damage"]
                if run_surface:
                    surfaces.append((detection, result, bounds, analysis))
            confirmation = None
            if detection.lifecycle == FishLifecycle.CANDIDATE and is_lockable_verdict(grade, require_temporal_evidence=True):
                confirmation = self.model.candidate_verification.publish_ready(key - self._track_id_epoch_offset)
                if confirmation is not None:
                    latest, seen, visible = confirmation
                    confirmation = (replace(latest, track_id=key), seen, visible)
            if self.presentation["thumbnails"] and not self.state.tracking.is_counted(key) and grade.quality:
                import cv2
                grade = replace(grade, analysis={**grade.analysis,
                    **operator_camera.thumbnail(batch.frame, detection.bbox, cv2)})
            now = monotonic()
            accepted = self.state.accept_quality_result(grade, confirmation=confirmation,
                decision_timestamp=now, processing_time_ms=(now - batch.captured_at) * 1000)
            if accepted and self.state.tracking.is_grade_locked(key):
                selected_frames.append(key)
                self._runtime_metrics.record_latency("first_detection_to_verdict", now - trail.first)
                self._pending_finalizations.add(key)
            if self.audit:
                self.audit.emit(self.session_id, "quality_result", identity=key, frame_id=batch.index,
                    accepted=accepted, observation=(analysis.get("temporal_stability") or {}).get("current_observation"),
                    trace=grade.analysis.get("quality_trace"), **verdict_diagnostics(grade.analysis,
                        confirmed=accepted or detection.lifecycle == FishLifecycle.CONFIRMED,
                        locked=self.state.tracking.is_grade_locked(key), recorded=self.state.tracking.is_counted(key)),
                    grade=grade.quality, reason=grade.analysis.get("verdict_reason_code"),
                    regions=grade.analysis.get("observed_regions"),
                    qualified_regions=(grade.analysis.get("temporal_stability") or {}).get("regional_observations"),
                    required_deficit=(grade.analysis.get("temporal_stability") or {}).get("required_region_deficit"),
                    assignment=(grade.analysis.get("quality_inference") or {}).get("association", {}).get("status"),
                    head_state=(grade.analysis.get("head_integrity") or {}).get("classification"),
                    observations=grade.analysis.get("observation_count"), age_ms=round((monotonic()-batch.captured_at)*1000,2),
                    timings={k:v for k,v in (analysis.get("performance") or {}).items() if k.endswith("_ms")})
        self._selected_frames.offer(batch, self.session_id, selected_frames, self._runtime_metrics)
        if surfaces:
            if self._surface_pool is None:
                priority = (dict(initializer=configure_surface_worker, initargs=(self._runtime_metrics,))
                            if batch_options.SURFACE else {})
                self._surface_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-surface", **priority)
            future = self._surface_pool.submit(batch.supplementary, surfaces, self._runtime_metrics)
            self._surface_jobs.append((batch, future))
            future.add_done_callback(lambda _: self._latest_frames.wake())
        self._last_batch_seconds = max(0., monotonic() - batch.captured_at)
        self._runtime_metrics.record_latency("capture_to_quality_result", self._last_batch_seconds)
        self._finalize_ready_tracks()

    def _finalize_ready_tracks(self):
        if self._pending_quality is not None:
            return
        while self._pending_finalizations:
            key = self._pending_finalizations.pop()
            try:
                if (isinstance(self.quality_model, YoloQualityModel)
                        and hasattr(self.quality_model, "_inspection_measurements")
                        and not self.state.tracking.is_grade_locked(key)):
                    best_frame = self.quality_model.finalize_track(key, lock_measurements=False)
                else:
                    best_frame = self.quality_model.finalize_track(key)
                if best_frame:
                    self.state.tracking.update_event_analysis(key, {"best_frame": best_frame})
            except Exception as exc:
                LOGGER.exception("Representative crop finalization failed")
                self.state.set_segmenter("error", self.quality_model.name, str(self.quality_model.weights_path),
                                         f"Best-frame finalization failed: {exc}")

    def process_frame(self, frame: Any, cv2: Any, *, captured_at: float | None = None) -> Any:
        """Run the active mode for one frame; exposed for webcam-free tests."""

        processing_started = monotonic()
        publishing_quality = self._pending_quality is not None and self._pending_quality[1].done()
        self._finish_quality()
        if publishing_quality:
            self._runtime_metrics.record_latency("quality_publication", monotonic()-processing_started)
        self.state.set_frame_size(frame.shape[1], frame.shape[0])
        self._frame_mask_context = None
        self._frame_damage_flags = {}
        self._frame_damage_results = {}
        self._last_frame_performance = {}
        self._frame_standalone_damage_seconds = 0.0
        if self.runtime_mode == PART_PREVIEW_MODE:
            detections = self.model.predict(frame)
            self._update_image_statistics(frame, detections, cv2)
            return self._annotate_part_preview(frame, detections, cv2)  # type: ignore[arg-type]
        verifier = self.model.candidate_verification if isinstance(self.model, YoloFishDetector) else None
        detected = (self.model.predict(frame, timestamp=captured_at)
                    if captured_at is not None and isinstance(self.model, YoloFishDetector) else self.model.predict(frame))
        detections = self._scope_tracker_ids(detected)
        self._runtime_metrics.record_call("model1")
        self._runtime_metrics.record_latency("model1_inference", getattr(self.model, "last_inference_seconds", None))
        self._runtime_metrics.record_latency("tracker", getattr(self.model, "last_tracking_seconds", None))
        self._update_image_statistics(frame, detections, cv2)
        if self.debug_enabled:
            rows: list[dict[str, object]] = []
            for detection in detections:
                left, top, right, bottom = (float(value) for value in detection.bbox)
                box_width, box_height = max(0.0, right - left), max(0.0, bottom - top)
                rows.append({
                    "track_id": detection.track_id,
                    "model1_label": detection.model1_label,
                    "confidence": detection.confidence,
                    "bbox": list(detection.bbox),
                    "width": round(box_width, 3),
                    "height": round(box_height, 3),
                    "aspect_ratio": round(box_width / box_height, 6) if box_height else None,
                    "area": round(box_width * box_height, 3),
                    "frame_number": self._frame_index + 1,
                    "model2_compatible_part_evidence": False,
                })
            self._last_model1_debug = rows
        if self.calibration_mode():
            # Detection can stay visible while calibration is active, but no
            # model-2 evidence, tracker state, counters, history, exports, or
            # grading records are produced from calibration frames.
            return self._annotate(frame, detections, cv2)
        frame_size = (frame.shape[1], frame.shape[0])
        self._frame_index += 1
        self._frame_mask_context = RuntimeMaskContext(frame, frame_id=self._frame_index,
            backend="geometry_only" if self._sam_schedule is not None else self.segmentation_backend)
        self._frame_damage_flags = {}
        for detection in detections:
            key = self._damage_parent_id(detection)
            self._frame_damage_flags[key] = self._damage_flags(frame, detection, detections)
        fresh: list[tuple[FishQualityObservation, CropBounds]] = []
        eligible: list[Any] = []
        scheduled_track_ids: set[int] = set()
        review_ids: set[int] = set()
        foreground_budget = 2
        # Detector association and evidence expiry share the frame's capture
        # time. Slow inference must not age an already captured observation.
        frame_timestamp = captured_at if captured_at is not None else processing_started
        existing_tracks = {
            int(item["track_id"]): item
            for item in self.state.tracking.active_tracks()
            if item.get("track_id") is not None
            and frame_timestamp - float(item.get("last_seen_monotonic", frame_timestamp)) <= self.state.tracking.config.track_timeout
        }
        retained_ids = ({key + self._track_id_epoch_offset for key in verifier.retained_ids()}
                        if verifier is not None else None)
        self._prune_track_evidence(retained_ids if retained_ids is not None else set(existing_tracks))
        digest = None
        for index, detection in enumerate(detections):
            if detection.track_id is None:
                self._record_model2_skip("untracked_detection")
                continue
            track_id = int(detection.track_id)
            trail = self._trails.setdefault(track_id, EvidenceTrail(frame_timestamp))
            transit = self._sampling_policy.transit_seconds
            if transit is not None:
                trail.deadline = trail.first + transit
            distance = self.state.tracking.config.distance(detection.center, frame_size)
            trail.observe(frame_timestamp, distance)
            if (verifier is not None and detection.lifecycle == FishLifecycle.CANDIDATE
                    and verifier.has_rejected_label(detection)):
                identity = track_id - self._track_id_epoch_offset
                if (foreground_budget > 0 and not self._frame_damage_flags[track_id]["clipped"]
                        and verifier.needs_rejection_foreground(identity, self.quality_interval)):
                    foreground_budget -= 1
                    started = monotonic()
                    evidence = rejection_foreground(frame, detection, frame_id=self._frame_index, neighbors=detections)
                    self._runtime_metrics.record_latency("model1_rejection_foreground", monotonic() - started)
                    verifier.corroborate_rejection_foreground(identity, evidence)
                # An unverified label leaves the fish eligible for Model 2.
                unscoped = replace(detection, track_id=identity)
                detection, = self._scope_tracker_ids(verifier.publish([unscoped]))
                detections[index] = detection
            if self._apply_model1_rejection(detection, verifier):
                trail.skips["model1_direct_rejection"] += 1
                self._record_model2_skip("model1_direct_rejection")
                continue
            existing_track = existing_tracks.get(track_id)
            counted = bool((existing_track or {}).get("counted")) or self.state.tracking.is_counted(track_id)
            # Active Ungraded tracks can accrue evidence after crossing.
            # Retired counted identities still inform ownership as neighbors.
            if (counted and existing_track is None) or self.state.tracking.is_grade_locked(track_id):
                self._latest_part_overlays.pop(track_id, None)
                trail.skips["finalized_track"] += 1
                self._record_model2_skip("finalized_track")
                continue
            if trail.deadline is not None and frame_timestamp >= trail.deadline:
                # A sample captured in time retains its full opportunity to settle.
                if self._pending_quality and any(d.track_id == track_id for d in self._pending_quality[0].selected):
                    trail.skips["awaiting_last_observation"] += 1
                    continue
                if detection.lifecycle in (None, FishLifecycle.CONFIRMED) and not trail.terminal_reason:
                    prior = self._track_grades.get(track_id, QualitySummary(track_id, None, None))
                    if is_lockable_verdict(prior, require_temporal_evidence=True):
                        review_ids.add(track_id)
                        continue
                    trail.terminal_reason = "UG_INSPECTION_DISTANCE_EXHAUSTED"
                    review = {**prior.analysis, "terminal_review": trail.terminal_reason,
                              "verdict_reason_code": trail.terminal_reason,
                              "reason_codes": [trail.terminal_reason, *(prior.analysis.get("reason_codes") or [])],
                              "verdict_reason_text": "Insufficient verified evidence in the measured inspection area.",
                              "live_evidence": trail.snapshot()}
                    from src.inference.final_verdict import publish
                    publish(review, None, None)
                    self._track_grades[track_id] = replace(prior, quality=None, quality_confidence=None, analysis=review)
                    review_ids.add(track_id)
                    self._runtime_metrics.increment("deadline_reviews")
                trail.skips["inspection_distance_exhausted"] += 1
                continue
            if track_id in scheduled_track_ids:
                trail.skips["duplicate_track_same_frame"] += 1
                self._record_model2_skip("duplicate_track_same_frame")
                continue
            priority = verifier is not None and verifier.priority_sample(track_id - self._track_id_epoch_offset)
            if trail.deadline is not None:
                priority |= trail.near_decision(self.quality_interval, self._last_batch_seconds)
            last_sample = self._last_segmented_frame.get(track_id)
            if verifier is not None and last_sample is not None:
                prior = self._track_grades.get(track_id)
                temporal = (prior.analysis.get("temporal_stability") or {}) if prior else {}
                needs_more = not temporal.get("ready")
                # Revisit a confirmed fish as soon as a second independent
                # capture is available. Do not wait for the line or a fixed FPS.
                short = needs_more and temporal.get("evidence_bearing_frame_count", 0) > 0
                priority |= trail.due(self.quality_interval, self._last_batch_seconds,
                                      self._sampling_policy.maximum_wait_seconds, needs_more)
                priority |= short and (detection.lifecycle == FishLifecycle.CONFIRMED or -.15 <= distance <= .04)
            if not priority and last_sample is not None and self._frame_index - last_sample < self.quality_interval:
                # The preceding in-flight result may have satisfied the deferred request.
                trail.waiting_since = None
                trail.skips["interval_not_due"] += 1
                self._record_model2_skip("interval_not_due")
                continue
            if self._pending_quality is not None:
                # Keep the raw opportunity count comparable with archived sessions.
                trail.skips["quality_worker_busy"] += 1
                self._record_model2_skip("quality_worker_busy")
                self._runtime_metrics.increment("quality_deferred" if trail.defer(frame_timestamp)
                                                else "quality_coalesced")
                continue
            if self._quality_pool is not None:
                if monotonic() < self._model2_retry_after:
                    trail.skips["error_backoff"] += 1
                    self._record_model2_skip("error_backoff")
                    continue
                if digest is None:
                    digest = sha256(memoryview(frame) if frame.flags.c_contiguous else frame.tobytes()).hexdigest()
                window = self.quality_model._grading_engine.config.temporal_evidence_limit
                if not trail.remember_pixels(digest, window):
                    trail.skips["duplicate_source_pixels"] += 1
                    self._record_model2_skip("duplicate_source_pixels")
                    continue
            scheduled_track_ids.add(track_id)
            if trail.waiting_since is not None:
                self._runtime_metrics.record_latency("sampling_wait", frame_timestamp - trail.waiting_since)
            trail.mark_attempt(frame_timestamp)
            self._last_sample_time[track_id] = frame_timestamp
            eligible.append(detection)
        if self._quality_pool is not None and monotonic() < self._model2_retry_after:
            eligible.clear()
            scheduled_track_ids.clear()
        if self.quality_model is not None and eligible and monotonic() < self._model2_retry_after:
            self._record_model2_failures(frame, eligible, "Model 2 retry is temporarily delayed after an inference failure.")
        elif self.quality_model is not None and eligible:
            completed_ids: set[int] = set()
            try:
                if isinstance(self.quality_model, YoloQualityModel) and self.quality_model.model is not None:
                    live_source = self._live_source_context(detections)
                    # Rotate the two optional isolated crop attempts. First
                    # consider tracks that have never had a retry, then those
                    # with the oldest retry. Tie-break by predicted deadline.
                    def retry_order(item):
                        trail = self._trails[item.track_id]
                        prior = self._track_grades.get(item.track_id)
                        temporal = prior.analysis.get("temporal_stability") or {} if prior else {}
                        remaining = (temporal.get("minimum_valid_frames") or 0) - (
                            temporal.get("evidence_bearing_frame_count") or 0)
                        return (trail.last_crop,
                                not trail.near_decision(self.quality_interval, self._last_batch_seconds),
                                remaining != 1,
                                item.lifecycle != FishLifecycle.CONFIRMED, trail.first)
                    live_source["crop_retry_order"] = [d.track_id for d in sorted(eligible, key=retry_order)]
                    # Both inference modes need every visible neighbor for
                    # mask ownership, including finalized and untracked fish.
                    tracked_ids = {int(item.track_id) for item in detections if item.track_id is not None}
                    parents = []
                    seen_ids: set[int] = set()
                    transient_id = -1
                    for item in detections:
                        if item.track_id is None or int(item.track_id) in seen_ids:
                            while transient_id in tracked_ids:
                                transient_id -= 1
                            parent_id = transient_id
                            transient_id -= 1
                        else:
                            parent_id = int(item.track_id)
                        seen_ids.add(parent_id)
                        parents.append(ParentAnchor(parent_id, item.bbox, item.confidence))
                    if self._sam_schedule is not None:
                        pending = self._pending_native_decisions(eligible)
                        chosen_backend = self._sam_schedule.choose(
                            parents, self._frame_index, decision_refresh=bool(pending))
                        if chosen_backend == "mobilesam_experimental":
                            for key in pending:
                                if self._trails[key].ambiguity_streak >= 2:
                                    self._trails[key].recovery_attempted = True
                                    self._runtime_metrics.increment("ambiguity_native_refresh")
                                else:
                                    self._decision_samples.add(key)
                        self._frame_mask_context = RuntimeMaskContext(frame, frame_id=self._frame_index, backend=chosen_backend)
                        self._frame_mask_context.adaptive_segmentation = {
                            **self._sam_schedule.diagnostics(), "backend": chosen_backend,
                            "decision_track_ids": sorted(pending),
                        }
                    if self.quality_inference_mode == "crop":
                        # Crop detections revalidate these same candidates
                        # after Model 2 runs; this shares one frame embedding.
                        self._frame_mask_context.prepare_instances(parents)
                if isinstance(self.quality_model, YoloQualityModel) and self.quality_model.model is None:
                    # Keep the counted fish explicit: a missing local Model 2
                    # checkpoint is an abstention with UG_MODEL2_UNAVAILABLE,
                    # never a blank quality or fabricated part result.
                    for detection in eligible:
                        roi_started = monotonic()
                        crop, bounds = crop_fish(frame, detection.bbox, padding=self.quality_roi_padding)
                        self._runtime_metrics.record_latency("roi_extraction", monotonic() - roi_started)
                        result = self.quality_model.unavailable_observation(
                            crop,
                            int(detection.track_id),
                            frame_id=self._frame_index,
                            detection_confidence=detection.confidence,
                            parent_bbox=detection.bbox,
                            frame_shape=frame.shape,
                        )
                        self._record_quality_observation(detection, result, bounds, crop.shape, fresh, frame=frame, crop=crop)
                        completed_ids.add(int(detection.track_id))
                elif self.quality_model.model is not None and isinstance(self.quality_model, YoloQualityModel) and self.quality_inference_mode == "full_frame":
                    # A requested part/mask overlay has to be rendered on the source image.
                    display = self.state.current_display_settings()
                    synchronous_overlay = self.debug_enabled or any(display.get(k) for k in (
                        "part_overlays", "features", "fish_masks", "damage_overlays", "roi_boundary",
                        "fish_measurements", "fish_texture", "fish_brightness"))
                    if self._quality_pool is not None and not synchronous_overlay:
                        # A bytes-backed snapshot enables the mask provider's audited digest cache.
                        # A camera buffer or a writable view cannot safely be reused by a worker.
                        pixels = np.frombuffer(frame.tobytes(), dtype=frame.dtype).reshape(frame.shape)
                        context = RuntimeMaskContext(pixels, frame_id=self._frame_index,
                                                     backend=self._frame_mask_context.backend)
                        if hasattr(self._frame_mask_context, "adaptive_segmentation"):
                            context.adaptive_segmentation = self._frame_mask_context.adaptive_segmentation
                        background = self.performance_profile == "realtime" and context._experimental is not None
                        if background and not batch_options.SURFACE and len(self._surface_jobs) >= 2:
                            background = False
                            self._runtime_metrics.increment("surface_inline_fallback")
                        batch = QualityBatch(self._quality_generation, self._frame_index, frame_timestamp,
                            pixels, context, tuple(parents), tuple(eligible), live_source,
                            self._frame_damage_flags, self.model.last_inference_seconds, defer_surface=background)
                        future = self._quality_pool.submit(batch.run, self.quality_model, self._runtime_metrics)
                        self._pending_quality = (batch, future)
                        verifier.begin_quality_batch(d.track_id - self._track_id_epoch_offset for d in eligible)
                        # Wake the tracking owner. Never mutate tracking or session state on the model thread.
                        future.add_done_callback(lambda _: self._latest_frames.wake())
                        # Rendering and tracking must not touch the worker's mutable mask cache.
                        self._frame_mask_context = None
                        scheduled_track_ids.clear()
                    else:
                        full_frame_results = self.quality_model.predict_full_frame(
                            frame, parents, frame_id=self._frame_index,
                            grade_track_ids={int(item.track_id) for item in eligible},
                            source_context=live_source,
                            mask_context=self._frame_mask_context,
                        )
                        self._runtime_metrics.record_call("model2")
                        self._runtime_metrics.record_latency("model2_inference", self.quality_model.last_inference_seconds)
                        self._runtime_metrics.record_latency("association", self.quality_model.last_association_seconds)
                        self._runtime_metrics.record_latency("roi_extraction", self.quality_model.last_full_frame_roi_seconds)
                        self._runtime_metrics.record_latency("part_assignment", self.quality_model.last_part_assignment_seconds)
                        for detection in eligible:
                            result, bounds = full_frame_results[int(detection.track_id)]
                            self._record_quality_observation(detection, result, bounds, (bounds.height, bounds.width, frame.shape[2]), fresh,
                                                             frame=frame, crop=frame[bounds.y1:bounds.y2, bounds.x1:bounds.x2])
                            completed_ids.add(int(detection.track_id))
                elif self.quality_model.model is not None:
                    for detection in eligible:
                        roi_started = monotonic()
                        crop, bounds = crop_fish(frame, detection.bbox, padding=self.quality_roi_padding)
                        self._runtime_metrics.record_latency("roi_extraction", monotonic() - roi_started)
                        if self.debug_inference:
                            LOGGER.info(
                                "[Model 1] track %s confidence=%.2f%% bbox=%s -> Model 2 %s=%sx%s",
                                detection.track_id,
                                detection.confidence * 100,
                                tuple(round(value, 1) for value in detection.bbox),
                                self.quality_inference_mode,
                                crop.shape[1],
                                crop.shape[0],
                            )
                        if isinstance(self.quality_model, YoloQualityModel):
                            fish_mask, mask_metadata = self._frame_mask_context.get(int(detection.track_id), bounds)
                            result = self.quality_model.predict(
                                crop,
                                int(detection.track_id),
                                frame_id=self._frame_index,
                                detection_confidence=detection.confidence,
                                parent_bbox=detection.bbox,
                                frame_shape=frame.shape,
                                frame_quality={"adaptive_segmentation": dict(getattr(self._frame_mask_context, "adaptive_segmentation", {})),
                                    "width_context": {
                                    "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                                    "overlapping": any(other is not detection and boxes_overlap(detection.bbox, other.bbox) for other in detections),
                                    "source_context": live_source,
                                }},
                                fish_mask=fish_mask,
                                fish_mask_metadata=mask_metadata,
                                measurement_frame=frame,
                                mask_context=self._frame_mask_context,
                            )
                            result = replace(
                                result,
                                analysis={
                                    **result.analysis,
                                    "fish_mask": result.analysis.get("fish_mask", mask_metadata),
                                },
                            )
                            self._runtime_metrics.record_call("model2")
                        else:
                            # Compatibility adapter path; production uses
                            # YoloQualityModel and the canonical policy.
                            result = self.quality_model.predict(crop, int(detection.track_id))
                            self._runtime_metrics.record_call("model2")
                        self._runtime_metrics.record_latency("model2_inference", getattr(self.quality_model, "last_inference_seconds", None))
                        self._record_quality_observation(detection, result, bounds, crop.shape, fresh, frame=frame, crop=crop,
                            overlapping=self._frame_damage_flags[int(detection.track_id)].get("overlapping", False))
                        completed_ids.add(int(detection.track_id))
                if self._model2_failure_count and self.quality_model.model is not None:
                    self._model2_failure_count = 0
                    self._model2_retry_after = 0.0
                    self.state.set_segmenter("ready", getattr(self.quality_model, "name", None), str(getattr(self.quality_model, "weights_path", None)), "Quality Model inference recovered.")
            except Exception as exc:
                LOGGER.exception("Model 2 %s processing failed.", self.quality_inference_mode)
                message = f"Quality Model inference failed: {exc}"
                self._model2_failure_count = min(self._model2_failure_count + 1, 6)
                self._model2_retry_after = monotonic() + min(5.0, .25 * (2 ** (self._model2_failure_count - 1)))
                self.state.set_segmenter("error", getattr(self.quality_model, "name", None), str(getattr(self.quality_model, "weights_path", None)), message)
                affected = [item for item in eligible if int(item.track_id) not in completed_ids and not bool(existing_tracks.get(int(item.track_id), {}).get("counted"))]
                self._record_model2_failures(frame, affected, message)
            finally:
                if self._sam_schedule is not None and self._pending_quality is None:
                    # Record the shared frame's segmentation once in either
                    # inference mode, including a failed optional decoder.
                    self._sam_schedule.record(self._frame_mask_context.diagnostics().get("segmentation_ms", 0.))
        if verifier is not None:
            unscoped = [replace(item, track_id=item.track_id - self._track_id_epoch_offset)
                        if item.track_id is not None else item for item in detections]
            detections = self._scope_tracker_ids(verifier.publish(unscoped))
            for item in detections:
                if item.confirmation is not None and self._apply_model1_rejection(item, verifier):
                    continue
                if item.confirmation is None or self._last_segmented_frame.get(item.track_id) != self._frame_index:
                    continue
                grade = self._track_grades[item.track_id]
                analysis = dict(grade.analysis)
                elapsed = self._record_surface_evidence(frame, item, analysis)
                analysis["performance"] = {**analysis.get("performance", {}), "structural_damage_ms": milliseconds(elapsed)}
                self._track_grades[item.track_id] = replace(grade, analysis=analysis)
                self._runtime_metrics.record_latency("structural_damage", elapsed)
        for detection in detections:
            overlay = self._latest_part_overlays.get(int(detection.track_id)) if detection.track_id is not None else None
            compatible = bool(overlay and overlay[0].parts)
            if self._quality_pool is not None and self._pending_quality is not None:
                # Outstanding evidence is unknown, never a hard negative.
                continue
            self._save_hard_negative_candidate(frame, detection, model2_compatible=compatible)
            for row in self._last_model1_debug:
                if row.get("track_id") == detection.track_id:
                    row["model2_compatible_part_evidence"] = compatible
        processing_time_ms = (monotonic() - processing_started) * 1000
        prefix_performance = self._frame_timing_snapshot(processing_time_ms)
        # Attach the full per-frame pipeline time before history/event creation.
        self._track_grades = {
            track_id: replace(
                grade,
                analysis={
                    **grade.analysis,
                    "performance": {
                        **(grade.analysis.get("performance") if isinstance(grade.analysis.get("performance"), dict) else {}),
                        **({"total_processing_ms": round(processing_time_ms, 3),
                            "timing_scope": "observation_frame_before_event_tracking_and_annotation"}
                           if self._last_segmented_frame.get(track_id) == self._frame_index else {}),
                    },
                    "frame_performance": prefix_performance,
                },
            ) if self._last_segmented_frame.get(track_id) == self._frame_index else grade
            for track_id, grade in self._track_grades.items()
        }
        tracking_started = monotonic()
        # Keep a verified track available only to its outstanding evidence.
        # The verifier's association/recovery window is independent of this retention.
        if retained_ids is not None and self._pending_quality is not None:
            retained_ids.update(d.track_id for d in self._pending_quality[0].selected)

        def event_metadata(track):
            # Include source-frame details in the initial write instead of
            # issuing a second database update for every new inspection.
            performance = track.quality_analysis.get("performance") or {}
            return {"performance": {**performance, "tracking_ms": round((monotonic()-tracking_started)*1000, 3)},
                    **(operator_camera.thumbnail(frame, track.bbox, cv2) if self.presentation["thumbnails"] else {}),
                    **({"live_evidence": self._trails[track.track_id].snapshot()}
                       if track.track_id in self._trails else {})}

        events = self.state.process_detections(
            detections,
            frame_size,
            timestamp=frame_timestamp,
            grades={key: grade for key, grade in self._track_grades.items()
                    if key in scheduled_track_ids or key in review_ids or key not in existing_tracks
                    or grade.analysis.get("verdict_source") == MODEL1_DIRECT_REJECTION},
            processing_time_ms=processing_time_ms,
            retained_track_ids=retained_ids,
            event_metadata=event_metadata,
        )
        tracking_ms = (monotonic() - tracking_started) * 1000
        self._runtime_metrics.record_latency("event_tracking", tracking_ms / 1000.0)
        for event in events:
            conveyor_timing = event.analysis.get("conveyor_timing") if isinstance(event.analysis, Mapping) else None
            if isinstance(conveyor_timing, Mapping):
                latency_ms = conveyor_timing.get("first_detection_to_decision_ms")
                if isinstance(latency_ms, (int, float)):
                    self._runtime_metrics.record_latency("first_detection_to_decision", float(latency_ms) / 1000.0)
                deadline_status = conveyor_timing.get("deadline_status")
                if deadline_status in {"met", "missed"}:
                    self._runtime_metrics.increment(f"decision_deadline_{deadline_status}")
        if self.quality_model is not None and hasattr(self.quality_model, "finalize_track"):
            self._pending_finalizations.update(event.track_id for event in events)
            # A crossing may already own an Ungraded record. Its eventual
            # synchronous lock must freeze measurements just like a delayed lock.
            self._pending_finalizations.update(key for key, track in existing_tracks.items()
                if track.get("counted") and not track.get("grade_locked") and self.state.tracking.is_grade_locked(key))
            self._finalize_ready_tracks()
        overlay_started = perf_counter()
        # A cached grade is track evidence. A cached box belongs to its source frame.
        visible_ids = {int(item.track_id) for item in detections
                       if item.track_id is not None and item.lifecycle != FishLifecycle.CANDIDATE}
        overlays = [(observation, bounds) for track_id, (observation, bounds, frame_id) in self._latest_part_overlays.items()
                    if track_id in visible_ids and (frame_id == self._frame_index or verifier is None)]
        label_rects: list[tuple[int, int, int, int]] = []
        annotated = self._annotate_quality(self._annotate(frame, detections, cv2, label_rects), overlays, cv2, label_rects)
        annotation_seconds = perf_counter() - overlay_started
        final_seconds = monotonic() - processing_started
        self._last_frame_performance = self._frame_timing_snapshot(final_seconds * 1000)
        self._last_frame_performance.update(
            timing_scope="complete_process_frame; excludes capture_wait_jpeg_publication_network_browser",
            annotation_wall_ms=milliseconds(annotation_seconds),
            annotation_rendering_ms=milliseconds(max(0.0, annotation_seconds - self._frame_standalone_damage_seconds)),
            tracking_ms=round(tracking_ms, 3),
        )
        self._runtime_metrics.record_latency("overlay_rendering", annotation_seconds)
        self._runtime_metrics.record_latency("total_processing", final_seconds)
        if self.audit is not None:
            self._audit_frame(detections, events, verifier, frame_timestamp, processing_started)
        return annotated

    def _audit_frame(self, detections, events, verifier, captured, started):
        tracks = {row["track_id"]: row for row in self.state.tracking.active_tracks()}
        verification = verifier.diagnostics() if verifier else {}
        in_flight = {d.track_id for d in self._pending_quality[0].selected} if self._pending_quality else set()
        rows = []
        for item in detections:
            track = tracks.get(item.track_id, {})
            if track.get("line_crossed_monotonic") == captured:
                trail = self._trails.get(item.track_id)
                if trail is not None:
                    self._runtime_metrics.record_latency("first_detection_to_line", captured - trail.first)
                self.audit.emit(self.session_id, "line_crossed", identity=item.track_id, captured=captured)
            grade = self._track_grades.get(item.track_id)
            analysis = grade.analysis if grade and not track.get("grade_locked") else track.get("analysis", {})
            rows.append(dict(detection_index=item.detection_index, native_id=item.native_track_id,
                             **verdict_diagnostics(analysis, confirmed=bool(track), locked=bool(track.get("grade_locked")),
                                 recorded=bool(track.get("counted")), in_flight=item.track_id in in_flight),
                             identity=item.track_id, fish_number=track.get("fish_number"),
                             bbox=item.bbox, confidence=item.confidence, lifecycle=track.get("lifecycle", item.lifecycle),
                             grade=track.get("quality"), observations=analysis.get("observation_count", 0),
                             reason=analysis.get("verdict_reason_code"), codes=analysis.get("reason_codes")))
        self.audit.emit(self.session_id, "frame", frame_id=self._frame_index, capture=captured, processing=started,
                        age_ms=round((started-captured)*1000, 2), queue=self._latest_frames.snapshot(),
                        detections=rows, transitions=verification.get("last_changes"),
                        duplicate_boxes_suppressed=verification.get("duplicate_boxes_suppressed"),
                        crossings=[dict(identity=e.track_id, fish_number=e.fish_number,
                                        reason="confirmed_directional_crossing") for e in events
                                   if e.analysis.get("inspection_trigger") == "directional_crossing"],
                        timings={k:v for k,v in self._last_frame_performance.items() if k.endswith("_ms")})

    def _frame_timing_snapshot(self, total_ms: float) -> dict[str, object]:
        """Aggregate only current observations; shared inference/masks once."""
        current = [grade.analysis.get("performance", {}) for track_id, grade in self._track_grades.items()
                   if self._last_segmented_frame.get(track_id) == self._frame_index]
        def values(key):
            return [row[key] for row in current if isinstance(row.get(key), (int, float))
                    and not isinstance(row[key], bool) and np.isfinite(row[key])]
        stages = {}
        for key in ("color_processing_ms", "hsv_processing_ms", "texture_processing_ms", "feature_processing_ms",
                    "grading_engine_ms", "grading_policy_ms", "geometry_processing_ms", "structural_damage_ms"):
            readings = values(key)
            stages[key] = round(sum(readings), 3) if readings else 0.0 if not current else None
        model2 = values("model2_inference_ms")
        shared = self.quality_inference_mode == "full_frame"
        stages["model2_inference_ms"] = (max(model2) if shared else round(sum(model2), 3)) if model2 else 0.0 if not current else None
        if self.quality_model is None:
            stages["structural_damage_ms"] = milliseconds(self._frame_standalone_damage_seconds)
        context = self._frame_mask_context.diagnostics() if self._frame_mask_context is not None else {}
        return {
            **stages, **mask_stage_metrics(context), "mask_context": context,
            "frame_id": self._frame_index, "quality_observations": len(current),
            "total_processing_ms": round(total_ms, 3),
            "model1_inference_ms": milliseconds(getattr(self.model, "last_inference_seconds", None)),
            "model2_inference_scope": "shared_frame_once" if shared else "sum_current_fish_crops",
            "timing_scope": "frame_before_event_tracking_and_annotation",
            "timing_relationships": dict(TIMING_RELATIONSHIPS),
            "gpu_memory": gpu_memory_snapshot(),
            "damage_cadence": "current_scheduled_quality_observation" if self.quality_model is not None else "standalone_each_display_frame",
        }

    def _open_capture(self, cv2: Any) -> tuple[Any | None, str]:
        """Open one capture, honoring a known saved backend before safe fallbacks."""

        candidates = self._capture_backend_candidates(cv2)
        preferred = self._requested_capture_backend() or self._saved_preferred_backend()
        if preferred is not None:
            candidates.sort(key=lambda candidate: 0 if candidate[2] == preferred else 1)
        with self._camera_state_lock:
            self._camera_open_attempts = []
        for label, backend, _candidate_key in candidates:
            if self.named_backend and _candidate_key != self.named_backend:
                continue
            try:
                capture = cv2.VideoCapture(self.camera_index, backend) if backend is not None else cv2.VideoCapture(self.camera_index)
            except Exception as exc:
                self._record_camera_open_attempt(label, "exception", detail=str(exc))
                LOGGER.warning("[CAMERA] %s open attempt failed: %s", label, exc)
                continue
            try:
                opened = bool(capture.isOpened())
            except Exception as exc:
                self._record_camera_open_attempt(label, "exception", detail=f"isOpened failed: {exc}")
                LOGGER.warning("[CAMERA] %s open-state check failed: %s", label, exc)
                try:
                    capture.release()
                except Exception:
                    pass
                continue
            if opened:
                try:
                    operator_camera.set_format(capture, cv2, self.capture_mode)
                except Exception:
                    capture.release()
                    raise
                try:
                    reported = capture.getBackendName()
                except Exception:
                    reported = label
                self._record_camera_open_attempt(label, "opened", reported_backend=str(reported or label))
                return capture, str(reported or label)
            try:
                capture.release()
            except Exception:
                pass
            self._record_camera_open_attempt(label, "not_opened")
            LOGGER.warning("[CAMERA] %s could not open camera index %s", label, self.camera_index)
        return None, "Unavailable"

    @staticmethod
    def _capture_backend_candidates(cv2: Any) -> list[tuple[str, int | None, str]]:
        """Return the application's fixed, portable fallback order."""

        candidates: list[tuple[str, int | None, str]] = []
        if os.name == "nt" and hasattr(cv2, "CAP_DSHOW"):
            candidates.append(("DSHOW", cv2.CAP_DSHOW, "dshow"))
        if os.name == "nt" and hasattr(cv2, "CAP_MSMF"):
            candidates.append(("MSMF", cv2.CAP_MSMF, "msmf"))
        candidates.append(("OpenCV default", None, "default"))
        return candidates

    @staticmethod
    def _requested_capture_backend() -> str | None:
        value = os.getenv("LEMURU_CAMERA_BACKEND", "").strip().casefold()
        return {
            "dshow": "dshow",
            "directshow": "dshow",
            "msmf": "msmf",
            "media foundation": "msmf",
            "default": "default",
            "opencv default": "default",
        }.get(value)

    def _saved_preferred_backend(self) -> str | None:
        """Map only known persisted backend names to safe candidate keys."""

        value = self.camera_controls.profile().get("preferred_backend")
        if not isinstance(value, str):
            return None
        normalized = " ".join(value.strip().casefold().split())
        aliases = {
            "dshow": "dshow",
            "directshow": "dshow",
            "msmf": "msmf",
            "media foundation": "msmf",
            "opencv default": "default",
            "default": "default",
        }
        return aliases.get(normalized)

    @staticmethod
    def _camera_attempt_detail(value: object) -> str:
        """Keep driver exception text useful but bounded and single-line."""

        return " ".join(str(value).split())[:240]

    def _record_camera_open_attempt(
        self,
        backend: str,
        status: str,
        *,
        detail: object | None = None,
        reported_backend: str | None = None,
    ) -> None:
        record: dict[str, object] = {"backend": backend, "status": status}
        if detail:
            record["detail"] = self._camera_attempt_detail(detail)
        if reported_backend:
            record["reported_backend"] = self._camera_attempt_detail(reported_backend)
        with self._camera_state_lock:
            self._camera_open_attempts.append(record)
            self._camera_open_attempts = self._camera_open_attempts[-8:]

    def _camera_open_attempts_snapshot(self) -> list[dict[str, object]]:
        with self._camera_state_lock:
            return [dict(item) for item in self._camera_open_attempts]

    def _camera_open_failure_message(self) -> str:
        """Give the operator bounded, actionable context without guessing cause."""

        attempts = self._camera_open_attempts_snapshot()
        if not attempts:
            return f"Camera {self.camera_index} could not be opened. Check its connection, permission, and configured index."
        summary = ", ".join(
            f"{item.get('backend', 'unknown')} ({item.get('status', 'failed')})"
            for item in attempts
        )
        return (
            f"Camera {self.camera_index} could not be opened after: {summary}. "
            "Check the connection, another application using the device, permissions, or the configured camera index."
        )

    def _capture_guard(self, capture):
        try:
            self._capture_frames(capture)
        except Exception as exc:
            LOGGER.exception("Capture worker terminated")
            self.state.mark_error(f"Camera acquisition failed: {exc}")
            if self.audit:
                self.audit.emit(self.session_id, "capture_error", reason=str(exc))
            self._stop_event.set()

    def _capture_frames(self, capture: Any) -> None:
        """Keep reading the sole camera so inference never creates a backlog."""

        import cv2
        failures = 0
        last_good = monotonic()
        self._active_capture = capture
        while not self._stop_event.is_set():
            generation = self._quality_generation
            capture_started = monotonic()
            try:
                with self.camera_controls.lock:
                    ok, frame = capture.read() if capture is not None else (False, None)
                problem = "no frame returned"
            except (cv2.error, OSError, RuntimeError) as exc:
                ok, frame = False, None
                problem = f"{type(exc).__name__}: {exc}"
            self._runtime_metrics.record_latency("camera_capture", monotonic() - capture_started)
            if self._stop_event.is_set():
                return
            if not ok or frame is None:
                failures += 1
                reason = f"Camera {self.camera_index} read failure {failures}: {problem}"
                LOGGER.warning(reason)
                if self.audit:
                    self.audit.emit(self.session_id, "camera_interruption", reason=reason)
                self.state.camera_gap(reason)
                self._latest_frames.clear()
                self.raw_preview.invalidate()
                self._last_capture_gap = monotonic()
                if failures >= 7:
                    self.state.mark_error(f"Camera unavailable after bounded retries. {reason}")
                    self._stop_event.set()
                    return
                if self._stop_event.wait(min(2., .10 * 2**(failures-1))):
                    return
                if failures >= 3:
                    if capture is not None:
                        self.camera_controls.detach(capture)
                        with self.camera_controls.lock:
                            capture.release()
                        self._active_capture = None
                    capture, backend = self._open_capture(cv2)
                    self._active_capture = capture
                    if capture is not None:
                        self.camera_controls.attach(capture, cv2, backend)
                        try:
                            self.camera_controls.initialize_camera_settings()
                        except CameraControlError as exc:
                            LOGGER.warning("Reconnected camera profile: %s", exc)
                continue
            captured_at = monotonic()
            if generation != self._quality_generation:
                continue
            if captured_at - last_good > self.state.tracking.config.track_timeout:
                self._last_capture_gap = captured_at
            if failures:
                LOGGER.info("Camera %s recovered after %s failed reads", self.camera_index, failures)
                if self.audit:
                    self.audit.emit(self.session_id, "camera_recovered", attempts=failures)
            last_good = captured_at
            failures = 0
            frame = operator_camera.orient(frame, self.orientation, cv2)
            self._live_frames.capture(frame.shape[1], frame.shape[0], when=captured_at)
            # An opened device alone does not prove that usable frames arrive.
            self.state.mark_running()
            try:
                self.raw_preview.offer(frame, captured_at)
            except Exception:
                LOGGER.exception("Raw preview frame could not be copied")
            self._latest_frames.offer(frame, captured_at=captured_at)
            self._runtime_metrics.record_call("camera_capture")

    def _run(self) -> None:
        """Own setup/teardown while capture and inference exchange one frame."""

        capture = None
        try:
            self._live_frames.reset()
            import cv2

            capture, backend = self._open_capture(cv2)
            if capture is None:
                if self.audit:
                    self.audit.emit(self.session_id, "camera_open_failure",
                                    reason=self._camera_open_failure_message(), attempts=self._camera_open_attempts_snapshot())
                self.state.mark_error(self._camera_open_failure_message())
                return
            self.camera_controls.attach(capture, cv2, backend)
            try:
                profile_result = self.camera_controls.initialize_camera_settings()
                profile = profile_result.get("profile")
                if isinstance(profile, dict):
                    with self._camera_state_lock:
                        self._camera_locked = bool(profile.get("locked", False))
                if not profile_result.get("success"):
                    LOGGER.warning("[CAMERA] Inspection profile loaded with rejected settings: %s", profile_result.get("results"))
            except CameraControlError as exc:
                # A missing profile is normal on a new installation. A profile
                # error must never block raw acquisition or grading.
                LOGGER.info("[CAMERA] Inspection profile was not applied: %s", exc)
            if self._stop_event.is_set():
                return
            if (isinstance(self.model, YoloFishDetector) and self.model.candidate_verification is not None
                    and isinstance(self.quality_model, YoloQualityModel) and self.quality_model.model is not None
                    and self.quality_inference_mode == "full_frame"):
                self._quality_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-quality")
            self.raw_preview.start(self._stop_event, cv2)
            self._active_capture = capture
            self._capture_thread = Thread(target=self._capture_guard, args=(capture,), name="camera-capture", daemon=True)
            self._capture_thread.start()
            previous_time = monotonic()
            smoothed_fps = 0.0
            consecutive_processing_errors = 0

            while not self._stop_event.is_set():
                frame_generation = self.state.frame_generation()
                packet = self._latest_frames.take(timeout=.1)
                try:
                    if packet is None or self.debug_paused or self.operator_paused:
                        if packet is not None:
                            self._runtime_metrics.increment("paused_frames")
                        with self._processing_lock:
                            self._finish_quality()
                        continue
                    self._runtime_metrics.record_latency("capture_to_process", monotonic() - packet.captured_at)
                    with self._processing_lock:
                        if self.operator_paused or packet.captured_at < self.resume_after or frame_generation != self.state.frame_generation():
                            continue
                        if isinstance(self.model, YoloFishDetector) and self.model.candidate_verification is not None:
                            self.model.candidate_verification.capture_continuity(
                                self._previous_packet_time > self._last_capture_gap)
                            self._previous_packet_time = packet.captured_at
                            annotated = self.process_frame(packet.frame, cv2, captured_at=packet.captured_at)
                        else:
                            annotated = self.process_frame(packet.frame, cv2)
                    self._live_frames.processed()
                    self._runtime_metrics.record_call("processed_frame")
                    consecutive_processing_errors = 0
                except Exception as exc:
                    LOGGER.exception("Frame processing failed")
                    if self.audit:
                        self.audit.emit(self.session_id, "processing_failure", reason=str(exc))
                    consecutive_processing_errors += 1
                    if self.runtime_mode == WHOLE_FISH_MODE:
                        self.state.report_tracker_error(f"Fish detection/tracking frame failed: {exc}")
                    if consecutive_processing_errors >= 5:
                        activity = "Part-preview inference" if self.runtime_mode == PART_PREVIEW_MODE else "Fish detection/tracking"
                        self.state.mark_error(f"{activity} failed on five consecutive frames. Inspection stopped. Last error: {exc}")
                        self._stop_event.set()
                        return
                    if packet is None:
                        continue
                    annotated = packet.frame
                exposure_started = monotonic()
                # Exposure compensation is a display operation. All model,
                # segmentation, color measurements and grading above receive
                # the untouched camera frame; the diagnostic raw stream does too.
                preview_frame = self.camera_exposure.apply(annotated)
                self._runtime_metrics.record_latency("exposure_preview", monotonic() - exposure_started)
                encode_started = monotonic()
                encoded, buffer = cv2.imencode(".jpg", preview_frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                self._runtime_metrics.record_latency("jpeg_encoding", monotonic() - encode_started)
                if not encoded:
                    self._runtime_metrics.increment("jpeg_encode_failures")
                    continue
                now = monotonic()
                instant_fps = 1.0 / max(now - previous_time, 1e-6)
                smoothed_fps = instant_fps if smoothed_fps == 0 else (0.85 * smoothed_fps + 0.15 * instant_fps)
                previous_time = now
                jpeg = buffer.tobytes()
                self.state.publish_frame(jpeg, smoothed_fps, generation=frame_generation)
                self._runtime_metrics.record_latency("capture_to_publish", monotonic() - packet.captured_at)
        except Exception as exc:
            LOGGER.exception("Inspection worker failed")
            if self.audit:
                self.audit.emit(self.session_id, "worker_failure", reason=str(exc))
            self.state.mark_error(f"Inspection failed: {exc}")
        finally:
            self._stop_event.set()
            if self._quality_pool is not None:
                self._quality_pool.shutdown(wait=True)
                self._quality_pool = None
                with self._processing_lock:
                    try:
                        self._finish_quality(wait=True)
                        self._collect_surfaces(wait=True)
                    except Exception as exc:
                        LOGGER.exception("Failed to publish remaining quality evidence at stop")
                        self.state.mark_error(f"Quality shutdown failed: {exc}")
            self.raw_preview.finish()
            capture_thread = self._capture_thread
            if capture_thread is not None:
                capture_thread.join()
                capture = self._active_capture
                self._active_capture = None
            self._capture_thread = None
            self.camera_exposure.clear()
            if capture is not None:
                self.camera_controls.detach(capture)
                with self.camera_controls.lock:
                    capture.release()
            # A separate, bounded-count daemon joins this worker before closing
            # the durable session or permitting a new worker.
            self._schedule_finalizer(current_thread())
