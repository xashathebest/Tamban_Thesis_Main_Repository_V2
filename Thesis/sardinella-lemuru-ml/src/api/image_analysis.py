"""In-memory still-image analysis using the existing two local models."""

from __future__ import annotations

import base64
from contextlib import nullcontext
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from time import perf_counter
from typing import Any
import warnings

import cv2
import numpy as np
from PIL import Image, JpegImagePlugin, PngImagePlugin
from src.api.domain import (LOCKABLE_GRADE_NAMES, MODEL1_DIRECT_REJECTION, independently_rejected, deferred_head_review,
                            large_crack_verdict, model1_rejection_analysis)
from src.api.presentation import GRADE_COLORS_BGR, draw_compact_label

from src.inference.yolo_fish_detector import FishDetection, YoloFishDetector, fish_detection_label
from src.inference.yolo_quality_model import FishQualityObservation, YoloQualityModel
from src.inference.association import ParentAnchor
from src.inference.body_width import BodyWidthConfig, boxes_overlap
from src.inference.experimental_segmentation import inspection_segmentation_backend, segmentation_backend as resolve_backend
from src.inference.inspection_results import normalize_inspection_results
from src.inference.inspection_runtime import TrackMeasurements
from src.inference.frame_diagnostics import parent_damage, draw_damage, draw_geometry
from src.inference.inspection_timing import profile_frame, stage
from src.inference.stage_metrics import TIMING_RELATIONSHIPS, gpu_memory_snapshot, mask_stage_metrics, milliseconds
from src.inference.part_types import PartDetection
from src.inference.part_model import YoloPartModel
from src.inference.preprocessing import (
    CropBounds,
    RuntimeMaskContext,
    PreprocessingError,
    canonicalize_image,
    clamp_bbox,
    crop_fish,
    generate_runtime_fish_mask,
    translate_bbox_to_frame,
    validate_image,
)
from src.features.damage import analyze_surface_damage


ALLOWED_IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})
ALLOWED_VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".webm"})
DEFAULT_QUALITY_COUNTS = ("Class A", "Class B", "Class C", "Rejected", "Ungraded")
RESULTS_SCHEMA_VERSION = "body_width_v3"


def complete_inspection_payload(
    payload: dict[str, object], *, source_metadata: dict[str, object] | None = None,
    frame_shape: tuple[int, ...] | None = None, body_width_config: BodyWidthConfig | None = None,
) -> dict[str, object]:
    """Complete serialized fish evidence without another inference or pixel pass."""
    if not isinstance(payload.get("fish"), list):
        return payload
    metadata = dict(payload.get("source_metadata") or {})
    metadata.update(source_metadata or {})
    if payload.get("analyzed_at") and not metadata.get("analyzed_at"):
        metadata["analyzed_at"] = payload["analyzed_at"]
    result = dict(payload)
    complete = all(
        isinstance(fish, dict) and isinstance(fish.get("analysis"), dict)
        and (
            fish["analysis"].get("verdict_source") == MODEL1_DIRECT_REJECTION
            or (
                isinstance(fish["analysis"].get("body_width"), dict) and bool(fish["analysis"]["body_width"])
                and bool(fish["analysis"].get("geometric_support"))
                and isinstance(fish["analysis"].get("fish_geometry"), dict) and bool(fish["analysis"]["fish_geometry"])
                and bool(fish["analysis"]["body_width"].get("threshold_configuration"))
            )
        )
        for fish in payload["fish"]
    )
    if payload.get("results_schema_version") != RESULTS_SCHEMA_VERSION or not complete:
        result["fish"] = normalize_inspection_results(
            payload["fish"], source_metadata=metadata, frame_shape=frame_shape,
            body_width_config=body_width_config if isinstance(body_width_config, BodyWidthConfig) else None,
        )
    # Cached results can contain stale top-level grades or counters. Never
    # let a preview, manual correction or provisional score supply the AI grade.
    from src.api.grade_sources import original_ai_grade
    counters = dict.fromkeys(DEFAULT_QUALITY_COUNTS, 0)
    aligned = []
    for fish in result["fish"]:
        verdict = (fish.get("analysis") or {}).get("final_verdict") or {}
        if verdict.get("schema") == "inspection_verdict_v1":
            grade = original_ai_grade(fish)
            fish = {**fish, "quality": grade, "ai_final_grade": grade,
                    "quality_confidence": verdict.get("support") if verdict.get("grade") == grade else None}
        grade = fish.get("quality") or "Ungraded"
        counters[grade] = counters.get(grade, 0) + 1
        aligned.append(fish)
    result.update(fish=aligned, quality_counters=counters)
    result["source_metadata"] = metadata
    result["results_schema_version"] = RESULTS_SCHEMA_VERSION
    return result


class ImageUploadError(ValueError):
    """A client-safe upload validation error."""


class VideoUploadError(ValueError):
    """A client-safe video upload validation error."""


def _box_iou(first: list[float], second: list[float]) -> float:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection <= 0:
        return 0.0
    first_area = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    second_area = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = first_area + second_area - intersection
    return intersection / union if union > 0 else 0.0


def _webp_dimensions(data: bytes) -> tuple[int, int]:
    """Read the VP8/VP8L/VP8X canvas size without initializing a decoder."""
    if len(data) < 25:
        raise ImageUploadError("The uploaded WEBP header is incomplete.")
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        return (1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little"))
    if chunk == b"VP8L" and data[20] == 0x2F:
        packed = int.from_bytes(data[21:25], "little")
        return (1 + (packed & 0x3FFF), 1 + ((packed >> 14) & 0x3FFF))
    if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
        return (int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF)
    raise ImageUploadError("The uploaded WEBP header is invalid.")


def decode_uploaded_image(
    data: bytes,
    filename: str,
    *,
    max_bytes: int,
    max_dimension: int,
    max_pixels: int,
) -> np.ndarray:
    """Validate and decode a supported image without writing it to disk."""

    suffix = filename.lower().rsplit(".", 1)
    extension = f".{suffix[-1]}" if len(suffix) == 2 else ""
    if extension not in ALLOWED_IMAGE_SUFFIXES:
        supported = ", ".join(sorted(ALLOWED_IMAGE_SUFFIXES))
        raise ImageUploadError(f"Unsupported image format. Use one of: {supported}.")
    if not data:
        raise ImageUploadError("The uploaded image is empty.")
    if len(data) > max_bytes:
        raise ImageUploadError(f"The uploaded image exceeds the {max_bytes} byte limit.")
    # Parse supported image headers before asking OpenCV to allocate decoded
    # pixels. The filename is not evidence of the actual encoded format.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            # Use the format-specific header readers directly: Ultralytics
            # monkey-patches Image.open to try installing an unrelated HEIF
            # plugin when identification fails.
            if data.startswith(b"\xff\xd8\xff"):
                header_reader = JpegImagePlugin.JpegImageFile
            elif data.startswith(b"\x89PNG\r\n\x1a\n"):
                header_reader = PngImagePlugin.PngImageFile
            elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
                header_reader = None
            else:
                raise ImageUploadError("The uploaded file is not a supported, decodable image.")
            if header_reader is None:
                width, height = _webp_dimensions(data)
            else:
                with header_reader(BytesIO(data)) as header:
                    width, height = header.size
            if not width or not height or width > max_dimension or height > max_dimension or width * height > max_pixels:
                raise ImageUploadError("The uploaded image dimensions exceed the configured limit.")
    except ImageUploadError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageUploadError("The uploaded image dimensions exceed the configured limit.") from exc
    except (OSError, ValueError, SyntaxError, OverflowError, EOFError) as exc:
        raise ImageUploadError("The uploaded file is not a supported, decodable image.") from exc
    try:
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ImageUploadError("The uploaded file is not a decodable color image.") from exc
    if image is None:
        raise ImageUploadError("The uploaded file is not a decodable color image.")
    try:
        # IMREAD_COLOR yields BGR and, without IMREAD_IGNORE_ORIENTATION, uses
        # OpenCV's normal EXIF-orientation handling. The rendered image and the
        # inference image are therefore the same canonical pixels.
        image = canonicalize_image(image, source_color_order="bgr", name="Uploaded image")
    except PreprocessingError as exc:
        raise ImageUploadError(str(exc)) from exc
    height, width = image.shape[:2]
    if not width or not height or width > max_dimension or height > max_dimension or width * height > max_pixels:
        raise ImageUploadError("The uploaded image dimensions exceed the configured limit.")
    return image


@dataclass(frozen=True)
class _UploadFish:
    index: int
    bbox: tuple[float, float, float, float]
    confidence: float
    quality_result: FishQualityObservation | None
    crop_bounds: CropBounds | None = None
    damage_result: dict[str, object] | None = None
    damage_bounds: CropBounds | None = None
    structural_damage_ms: float | None = None
    model1_label: str = "Fish"

    @property
    def quality(self) -> str:
        return self.quality_result.quality if self.quality_result and self.quality_result.quality else "Ungraded"


class StillImageAnalyzer:
    """Analyze one uploaded frame without tracker, camera, or session mutations."""

    def __init__(self, detector: YoloFishDetector, quality_model: YoloQualityModel | None, roi_padding: int = 0,
                 *, development_feature_config=None) -> None:
        from src.api.photo_evidence import PhotoExtension
        self.photo_extension = PhotoExtension()
        self.detector = detector
        self.quality_model = quality_model
        self.roi_padding = roi_padding
        from src.inference.development_feature_support import load_development_feature_config
        self.development_feature_config = (development_feature_config if development_feature_config is not None
                                           else load_development_feature_config())

    @staticmethod
    def _draw_quality(frame: np.ndarray, fish: _UploadFish,
                      occupied: list[tuple[int, int, int, int]] | None = None) -> None:
        if fish.quality_result is None:
            return
        height, width = frame.shape[:2]
        colors = GRADE_COLORS_BGR
        bounds = fish.crop_bounds
        if bounds is None:
            return
        for part in fish.quality_result.parts:
            translated = translate_bbox_to_frame(part.bbox, bounds, width, height)
            if translated is not None:
                left, top, right, bottom = translated
                grade = getattr(part, "grade", getattr(part, "quality", ""))
                region = getattr(part, "region", getattr(part, "part", ""))
                color = colors.get(grade, (180, 180, 180))
                cv2.rectangle(frame, (int(left), int(top)), (int(right), int(bottom)), color, 1)
                # Region names are available in the inspection legend; text
                # over these small windows obscures the actual anatomy.

    def _fish_payload(self, fish: _UploadFish, frame_width: int, frame_height: int, *, include_part_masks=True) -> dict[str, object]:
        parts: list[dict[str, object]] = []
        if fish.quality_result and fish.crop_bounds is not None:
            for part in fish.quality_result.parts:
                translated = translate_bbox_to_frame(part.bbox, fish.crop_bounds, frame_width, frame_height)
                if translated is None:
                    continue
                if isinstance(part, PartDetection):
                    payload = part.to_dict(include_mask=False)
                else:
                    payload = part.to_dict() if hasattr(part, "to_dict") else part.compact()
                payload["bbox"] = [round(value, 2) for value in translated]
                payload["coordinate_space"] = "original_frame"
                payload["source_roi"] = [
                    fish.crop_bounds.x1,
                    fish.crop_bounds.y1,
                    fish.crop_bounds.x2,
                    fish.crop_bounds.y2,
                ]
                if include_part_masks and isinstance(part, PartDetection) and part.mask:
                    payload["mask"] = [[x + fish.crop_bounds.x1, y + fish.crop_bounds.y1] for x, y in part.mask]
                    payload["mask_coordinate_space"] = "original_frame"
                parts.append(payload)
        analysis = dict(getattr(fish.quality_result, "analysis", {})) if fish.quality_result else {}
        quality_inference = analysis.get("quality_inference")
        quality_inference = quality_inference if isinstance(quality_inference, dict) else {}
        association = quality_inference.get("association")
        association = association if isinstance(association, dict) else analysis.get("association")
        association = association if isinstance(association, dict) else None
        debug = analysis.get("model2_debug")
        if isinstance(debug, dict) and fish.crop_bounds is not None:
            debug = dict(debug)
            for key in ("raw_detections", "selected_detections", "rejected_detections", "unassigned_detections"):
                values = debug.get(key)
                if not isinstance(values, list):
                    continue
                normalized: list[dict[str, object]] = []
                for value in values:
                    if not isinstance(value, dict):
                        continue
                    item = dict(value)
                    if item.get("coordinate_space", debug.get("coordinate_space")) == "original_frame":
                        normalized.append(item)
                        continue
                    box = item.get("bbox")
                    translated = translate_bbox_to_frame(
                        tuple(float(number) for number in box),
                        fish.crop_bounds,
                        frame_width,
                        frame_height,
                    ) if isinstance(box, (list, tuple)) and len(box) == 4 else None
                    if translated is not None:
                        item["bbox"] = [round(number, 2) for number in translated]
                        item["coordinate_space"] = "original_frame"
                        normalized.append(item)
                debug[key] = normalized
            debug.update(coordinate_space="original_frame", frame_width_px=frame_width, frame_height_px=frame_height)
            analysis["model2_debug"] = debug
        analysis["performance"] = {**analysis.get("performance", {}),
                                   "structural_damage_ms": fish.structural_damage_ms}
        analysis["model1_detection"] = {
            "confidence": fish.confidence,
            "predicted_label": fish.model1_label,
            "bbox": list(fish.bbox),
            "width_px": fish.bbox[2] - fish.bbox[0],
            "height_px": fish.bbox[3] - fish.bbox[1],
            "source": "Model 1 whole-fish detector",
            "note": "Detection confidence is retained for traceability and does not modify Model 2 grade scores.",
        }
        traceability = analysis.get("traceability") if isinstance(analysis.get("traceability"), dict) else {}
        traceability = dict(traceability)
        traceability.update({
            "model1_checkpoint": self.detector.weights_path.name if getattr(self.detector, "weights_path", None) else None,
            "model1_checkpoint_sha256": getattr(self.detector, "checkpoint_sha256", None),
            "detection_threshold": getattr(self.detector, "confidence_threshold", None),
        })
        if self.quality_model is not None and analysis.get("verdict_source") != MODEL1_DIRECT_REJECTION:
            traceability.update({
                "model2_id": getattr(self.quality_model, "active_model_id", None),
                "model2_name": getattr(self.quality_model, "active_model_name", getattr(self.quality_model, "name", None)),
                "model2_checkpoint": self.quality_model.weights_path.name if getattr(self.quality_model, "weights_path", None) else None,
                "model2_checkpoint_sha256": getattr(self.quality_model, "checkpoint_sha256", None),
            })
        analysis["traceability"] = traceability
        if fish.damage_result is not None:
            analysis["surface_damage"] = {
                key: value for key, value in fish.damage_result.items() if key not in {"overlay_mask", "brightness", "oiliness"}
            }
            if "brightness" in fish.damage_result:
                analysis["brightness"] = fish.damage_result["brightness"]
            if "oiliness" in fish.damage_result:
                analysis["oiliness"] = fish.damage_result["oiliness"]
            overall = analysis.get("supporting_feature_fusion") or {}
            crack_component = overall.get("components", {}).get("crack", {})
            from src.inference.supporting_feature_fusion import METHODS
            if (crack_component.get("used_in_final_decision") is True
                    and crack_component.get('measurement_method') == METHODS['crack']):
                analysis["surface_damage"].update(used_for_grading=True, grading_mode=overall.get("configuration", {}).get("policy_id"),
                    weighted_class_contribution=crack_component.get("actual_weighted_contribution"))
        analysis["inspection_source"] = {
            "type": "uploaded_photo", "frame_width_px": frame_width, "frame_height_px": frame_height,
        }
        return {
            "id": fish.index,
            "bbox": [round(value, 2) for value in fish.bbox],
            "detector_confidence": round(fish.confidence, 4),
            "quality": fish.quality,
            "quality_confidence": fish.quality_result.quality_confidence if fish.quality_result else None,
            "parts": parts,
            "association": (
                association
            ),
            "analysis": analysis,
        }

    @staticmethod
    def _draw_damage(frame: np.ndarray, fish: _UploadFish) -> None:
        if not fish.damage_result or fish.damage_result.get("status") != "suspected":
            return
        if fish.damage_bounds is not None:
            draw_damage(frame, fish.damage_result, fish.damage_bounds)

    @profile_frame
    def analyze(self, frame: np.ndarray, *, frame_id="still-full-frame", source_type="uploaded_photo", segmentation_backend=None,
                segmentation_schedule=None, segmentation_sequence=0, analysis_profile=None, inspection_token=None, upload_scope=None) -> dict[str, object]:
        processing_started = perf_counter()
        if self.detector.model is None:
            raise RuntimeError(self.detector.error or "Model 1 Fish detector is unavailable.")
        try:
            frame = validate_image(frame, name="Uploaded image")
        except PreprocessingError as exc:
            raise ImageUploadError(str(exc)) from exc
        # Own immutable original pixels throughout this observation. This
        # permits safe reuse of the source digest instead of hashing an entire
        # high-resolution photo on every fish/feature lookup. Annotation uses
        # a separate writable copy below; live/mutable contexts retain checks.
        frame = np.frombuffer(frame.tobytes(), dtype=frame.dtype).reshape(frame.shape)
        from src.api.photo_evidence import photo_key, extend_measurements, PROTOCOL
        photo = source_type == "uploaded_photo" and analysis_profile in {"quick", "full"}
        key = photo_key(self, frame, frame_id, segmentation_backend, upload_scope) if photo else None
        extension = self.photo_extension.take(inspection_token, key) if key and analysis_profile == "full" else None
        detection_started = perf_counter()
        if extension:
            mask_context, detections, cached_results = extension
            frame = mask_context._frame
            model1_ms = 0.
        else:
            first_detection = getattr(self.detector, "first_inference_pending", False)
            with stage("model1_detection"):
                detections: list[FishDetection] = self.detector.detect(frame)
            model1_ms = round((perf_counter() - detection_started) * 1000, 3)
        class_names = getattr(self.detector, "class_names", ())
        rejection_threshold = getattr(self.detector, "rejection_threshold", 0.0)
        labels = {index: fish_detection_label(detection, class_names)
                  for index, detection in enumerate(detections, start=1)}
        rejected_ids = {
            index for index, detection in enumerate(detections, start=1)
            if labels[index] == "Rejected" and rejection_threshold is not None
            and detection.confidence >= rejection_threshold
            and 0 < detection.bbox[0] < detection.bbox[2] < frame.shape[1]
            and 0 < detection.bbox[1] < detection.bbox[3] < frame.shape[0]
        }
        if segmentation_schedule is not None:
            segmentation_backend = segmentation_schedule.choose(
                [ParentAnchor(i, detection.bbox, detection.confidence) for i, detection in enumerate(detections, 1)],
                segmentation_sequence)
        if analysis_profile is not None:
            segmentation_backend = inspection_segmentation_backend(segmentation_backend)
        if not extension:
            mask_context = RuntimeMaskContext(frame, frame_id=frame_id, backend=segmentation_backend)
        development_requested = source_type == "uploaded_photo" and self.development_feature_config.enabled
        grading_context = {"source_id": source_type}
        engine = getattr(self.quality_model, "_grading_engine", None)
        quick = analysis_profile == "quick"
        core = False
        token = None
        if photo and upload_scope:
            grading_context["upload_scope"] = upload_scope
        if development_requested:
            grading_context["apply_visible_grading"] = False
        if analysis_profile is not None:
            grading_context["analysis_profile"] = analysis_profile
            legacy_measurements_required = engine is not None and (
                engine.fusion_calibration or engine.color_config.enabled
                or os.getenv("TAMBAN_SUPPORTING_MODE", "").strip().lower() == "experimental"
            )
            # Both profiled uploads use the same assisted core. Legacy calibrated
            # consumers keep their complete inputs, regardless of the UI choice.
            core = (engine is not None and engine.supporting_fusion_config.mode == "assisted"
                    and bool(engine.supporting_fusion_config.scoring_families)
                    and not (engine.structural_config.enabled
                             or legacy_measurements_required or development_requested)
                    and mask_context.backend == "mobilesam_experimental")
            grading_context["feature_measurement_profile"] = (
                "realtime" if core else "research" if (development_requested or legacy_measurements_required
                    or engine is not None and engine.supporting_fusion_config.scoring_families) else "realtime"
            )
        grading_started = perf_counter()
        supplementary_surface_ms = 0.
        results: list[_UploadFish] = []
        full_frame_results: dict[int, tuple[FishQualityObservation, CropBounds]] = {}
        if mask_context.backend == "mobilesam_experimental" and (
            getattr(self.quality_model, "quality_inference_mode", None) != "full_frame" or getattr(self.quality_model, "model", None) is None
        ):
            mask_context.prepare_instances([ParentAnchor(index, detection.bbox, detection.confidence)
                                            for index, detection in enumerate(detections, start=1)])
        if (
            isinstance(self.quality_model, YoloQualityModel)
            and self.quality_model.model is not None
            and self.quality_model.quality_inference_mode == "full_frame"
        ):
            parents = []
            for index, detection in enumerate(detections, start=1):
                bounded_parent = clamp_bbox(detection.bbox, frame.shape[1], frame.shape[0])
                if bounded_parent is not None:
                    parents.append(ParentAnchor(index, detection.bbox, detection.confidence))
            grade_ids = {parent.track_id for parent in parents} - rejected_ids
            if extension:
                full_frame_results = cached_results
            elif grade_ids:
                full_frame_results = self.quality_model.predict_full_frame(
                    frame,
                    parents,
                    stabilize=False,
                    frame_id=frame_id,
                    grade_track_ids=grade_ids,
                    mask_context=mask_context,
                    source_context={**grading_context, "source_id": source_type, "model1_detections": {
                        index: {'predicted_label':labels[index], 'confidence':d.confidence, 'bbox':list(d.bbox)}
                        for index,d in enumerate(detections,1)}},
                )
        if key and core and quick:
            token = self.photo_extension.save(key, mask_context, detections, full_frame_results)
        for index, detection in enumerate(detections, start=1):
            bounded = clamp_bbox(detection.bbox, frame.shape[1], frame.shape[0])
            if bounded is None:
                continue
            if index in rejected_ids:
                evidence = {
                    "label": "Rejected",
                    "threshold": rejection_threshold,
                    "minimum_observations": 1,
                    "observations": 1,
                    "minimum_confidence": detection.confidence,
                    "latest_confidence": detection.confidence,
                }
                analysis = model1_rejection_analysis(evidence, reason="Model 1 detected this fish as Rejected.")
                result = FishQualityObservation(index, "Rejected", detection.confidence, (), {}, analysis)
                results.append(_UploadFish(index, bounded, detection.confidence, result, model1_label=labels[index]))
                continue
            quality_result = None
            crop_bounds = None
            if isinstance(self.quality_model, YoloQualityModel):
                if self.quality_model.model is None:
                    # Match the live pipeline: an unavailable Model 2 is an
                    # explicit abstention, not a blank upload result.  The
                    # canonical grading policy records UG_MODEL2_UNAVAILABLE
                    # with the same per-fish traceability as a live frame.
                    crop, crop_bounds = crop_fish(frame, bounded, padding=self.roi_padding)
                    quality_result = self.quality_model.unavailable_observation(
                        crop,
                        index,
                        stabilize=False,
                        frame_id=frame_id,
                        detection_confidence=detection.confidence,
                        parent_bbox=bounded,
                        frame_shape=frame.shape,
                        measurement_frame=frame, mask_context=mask_context,
                    )
                elif self.quality_model.quality_inference_mode == "full_frame":
                    quality_result, crop_bounds = full_frame_results[index]
                else:
                    crop, crop_bounds = crop_fish(frame, bounded, padding=self.roi_padding)
                    fish_mask, fish_mask_metadata = mask_context.get(index, crop_bounds)
                    quality_result = self.quality_model.predict(
                        crop,
                        index,
                        stabilize=False,
                        frame_id=frame_id,
                        detection_confidence=detection.confidence,
                        parent_bbox=detection.bbox,
                        frame_shape=frame.shape,
                        frame_quality={"source_context": grading_context, "width_context": {
                            "crop_bounds": [crop_bounds.x1, crop_bounds.y1, crop_bounds.x2, crop_bounds.y2],
                            "overlapping": any(other is not detection and boxes_overlap(detection.bbox, other.bbox) for other in detections),
                        }},
                        fish_mask=fish_mask,
                        fish_mask_metadata=fish_mask_metadata,
                        measurement_frame=frame,
                        mask_context=mask_context,
                    )
            elif self.quality_model is not None and self.quality_model.model is not None:
                # Compatibility for the prior experimental RF-DETR adapter.
                crop, crop_bounds = crop_fish(frame, bounded, padding=self.roi_padding)
                quality_result = self.quality_model.predict(crop, index)
            _, damage_bounds = crop_fish(frame, bounded, padding=0)
            quality_analysis = getattr(quality_result, "analysis", {})
            inference = quality_analysis.get("quality_inference", {})
            association = inference.get("association", {}) if isinstance(inference, dict) else {}
            damage_started = perf_counter()
            execution = quality_analysis.get("measurement_execution") or {}
            if core and not quick and execution.get("profile") == "realtime" and not execution.get("research"):
                extend_measurements(quality_analysis, frame, mask_context, index, crop_bounds)
                if crop_bounds is not None:
                    # The visible inspector also populates the owned-surface
                    # cache used by parent_damage. Keep it out of grading.
                    from src.inference.inspection_runtime import inspect_model_observation
                    from src.inference.inspection_evidence import sync_inspection_evidence
                    try:
                        visible = inspect_model_observation(
                            frame[crop_bounds.y1:crop_bounds.y2, crop_bounds.x1:crop_bounds.x2],
                            quality_result.parts, mask_context=mask_context, track_id=index,
                            frame_id=frame_id, bounds=crop_bounds, frame_shape=frame.shape)
                        visible.update(policy_enabled=False, origin="post_inspection_research")
                        quality_analysis["inspection_evidence"] = visible
                        quality_analysis["post_inspection_research"]["visible_inspection"] = "inspection_evidence"
                        sync_inspection_evidence(quality_analysis)
                    except Exception as exc:
                        quality_analysis["post_inspection_research"]["visible_error"] = type(exc).__name__
            surface_already_measured = (engine is not None and engine.supporting_fusion_config.mode == 'assisted'
                                        and not development_requested)
            surface_started = perf_counter()
            damage_result = ({'status':'deferred', 'reason':'native_surface_already_measured_or_disabled_by_active_policy',
                              'locations':[], 'used_for_grading':False} if quick and (
                                  execution.get('profile') == 'realtime' or surface_already_measured) else parent_damage(
                frame, damage_bounds, index, mask_context=mask_context, frame_id=frame_id,
                parent_context={
                    "overlapping": any(other is not detection and boxes_overlap(detection.bbox, other.bbox) for other in detections),
                    "ambiguous": bool(association.get("ambiguous")),
                    "bbox_clipped": bounded[0] <= 0 or bounded[1] <= 0 or bounded[2] >= frame.shape[1] or bounded[3] >= frame.shape[0],
                },
            ))
            if analysis_profile == 'full' and execution.get('profile') == 'realtime':
                supplementary_surface_ms += (perf_counter() - damage_started) * 1000
            if quality_analysis.get("post_inspection_research"):
                quality_analysis["post_inspection_research"]["total_including_visible_and_damage_ms"] = round(
                    (perf_counter() - damage_started) * 1000, 3)
            supporting_report = quality_analysis.get("supporting_feature_fusion") or {}
            recorded_projection = supporting_report.get("schema_version") == "recorded_policy_projection_v1"
            decision = (quality_analysis.get("feature_fusion") or {}).get("decision_fusion") or {}
            if (development_requested and isinstance(quality_result, FishQualityObservation)
                    and (not supporting_report or recorded_projection) and decision.get("mode") != "calibrated_fusion"):
                from src.inference.development_feature_support import apply_development_features
                from src.inference.grading_policy import GradingPolicy
                support_metadata = {}
                if mask_context.backend == "mobilesam_experimental" and crop_bounds is not None:
                    _, support_metadata = mask_context.experimental_fish_mask(index, crop_bounds)
                engine = getattr(self.quality_model, "_grading_engine", None)
                policy = engine.config.to_policy() if engine is not None else GradingPolicy()
                quality_result = apply_development_features(quality_result, damage_result, support_metadata,
                    self.development_feature_config, policy,
                    minimum_body_class_c_evidence=getattr(getattr(engine, "body_width_config", None),
                                                         "minimum_class_c_evidence", .25))
                provisional_surface = quality_result.analysis.get("feature_fusion", {}).get(
                    "development_support", {}).get("features", {}).get("surface", {})
                if provisional_surface.get("applied_shift", 0) > 0:
                    damage_result = {**damage_result, "used_for_grading": True, "grading_mode": "provisional_development",
                        "provisional_grade_support": dict(provisional_surface),
                        "grade_adjustment": provisional_surface["applied_shift"]}
            fish = _UploadFish(index, bounded, detection.confidence, quality_result, crop_bounds, damage_result, damage_bounds,
                               round((perf_counter() - surface_started) * 1000, 3), model1_label=labels[index])
            results.append(fish)

        annotation_started = perf_counter()
        grading_ms = round((annotation_started - grading_started) * 1000, 3)
        annotated = frame.copy()
        counts = {name: 0 for name in DEFAULT_QUALITY_COUNTS}
        label_rects: list[tuple[int, int, int, int]] = []
        for fish in results:
            self._draw_quality(annotated, fish, label_rects)
            self._draw_damage(annotated, fish)
            if fish.quality_result is not None:
                draw_geometry(annotated, getattr(fish.quality_result, "analysis", {}).get("fish_geometry", {}))
            counts[fish.quality] = counts.get(fish.quality, 0) + 1
            left, top, right, bottom = (int(round(value)) for value in fish.bbox)
            color = GRADE_COLORS_BGR.get(fish.quality, GRADE_COLORS_BGR["Ungraded"])
            cv2.rectangle(annotated, (left, top), (right, bottom), color, 1)
            # Identity and the three grade sources are shown beside the image.
        annotation_ms = round((perf_counter() - annotation_started) * 1000, 3)
        encoding_started = perf_counter()
        ok, encoded = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise RuntimeError("Unable to encode the annotated image.")
        encoding_ms = round((perf_counter() - encoding_started) * 1000, 3)
        analyzed_at = datetime.now().astimezone().isoformat(timespec="seconds")
        evidence_started = perf_counter()
        payloads = [self._fish_payload(fish, frame.shape[1], frame.shape[0], include_part_masks=not quick or core and photo) for fish in results]
        source_preview = None
        if payloads and not quick and mask_context.backend == "mobilesam_experimental" and source_type == "uploaded_video":
            scale = min(1.0, 1024 / max(frame.shape[:2]))
            preview = cv2.resize(frame, (max(1, round(frame.shape[1] * scale)), max(1, round(frame.shape[0] * scale))))
            encoded_ok, encoded_preview = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if encoded_ok:
                source_preview = "data:image/jpeg;base64," + base64.b64encode(encoded_preview.tobytes()).decode("ascii")
        for payload in payloads:
            payload["timestamp"] = analyzed_at
            payload["analysis"]["inspection_source"].update(type=source_type, frame_id=frame_id)
            if analysis_profile is not None:
                a = payload["analysis"]
                a["inspection_source"]["analysis_profile"] = analysis_profile
                plan = a.get("measurement_execution") or {}
                post = a.get("post_inspection_research", {})
                a["execution_provenance"] = {
                    "requested": analysis_profile, "grading": plan.get("grading_profile", "model1_or_unavailable"),
                    "executed": "core_plus_research" if post else "research" if plan.get("research")
                                else plan.get("profile", "model1_or_unavailable"),
                    "measurement_protocol": PROTOCOL, "core_origin": "cached_quick" if extension else "inspection",
                    "deferred_at_grading": [name for name in ("native_texture", "supplementary_body", "diagnostic_overlays")
                                            if plan.get(name) is False and not (name == "supplementary_body"
                                                and (a.get("body_feature_measurements") or {}).get("features"))],
                    "additional_research": sorted(post), "research_changes_decision": False}
                if extension:
                    current = a.pop("performance", {})
                    a["recorded_core_timing"] = {k: v for k, v in current.items() if k != "structural_damage_ms"}
                    a["performance"] = {"scope": "extension_only", "structural_damage_ms": current.get("structural_damage_ms")}
            debug = payload["analysis"].get("model2_debug")
            if isinstance(debug, dict) and debug.get("coordinate_space") == "original_frame":
                # A crop observation may have a per-fish grading token. The
                # translated debug boxes belong to this source image instead.
                debug["frame_id"] = frame_id
            if mask_context.backend == "mobilesam_experimental":
                whole = payload['analysis'].get('whole_fish_feature_measurements') or {}
                if not quick and (not whole or whole.get('status') == 'deferred'):
                    from src.inference.whole_fish_measurements import analyze_whole_fish_context
                    blockers = (whole.get('mask_metadata') or {}).get('context_reliability_reasons') or ()
                    extra = analyze_whole_fish_context(frame, mask_context, payload['id'], context_reasons=blockers)
                    if (extra["whole_fish_feature_measurements"].get("surface_evidence") or {}).get("locations"):
                        from src.inference.crack_screen import screen_native_surface
                        bounds = CropBounds(0, 0, frame.shape[1], frame.shape[0])
                        owned, _ = mask_context.whole_fish_feature_mask(payload["id"], bounds)
                        screen_native_surface(extra, frame, owned, payload["id"], mask_context.frame_id)
                    post = payload["analysis"].setdefault("post_inspection_research",
                        {"origin": "full_evidence", "used_for_grading": False})
                    post["additional_whole_fish_measurements"] = extra.pop("whole_fish_feature_measurements")
                    payload["analysis"].update(extra)
                    if not whole:
                        # Detector-only observations have no prior measurement to preserve.
                        payload["analysis"]["whole_fish_feature_measurements"] = post["additional_whole_fish_measurements"]
                    provenance = payload["analysis"].get("execution_provenance")
                    if provenance:
                        provenance.update(executed="core_plus_research", additional_research=sorted(post))
                    from src.inference.inspection_evidence import sync_inspection_evidence
                    sync_inspection_evidence(payload['analysis'])
                report = mask_context.segmentation_report(payload["id"], include_visuals=not quick)
                payload["analysis"]["segmentation"] = report
                if not quick or core and photo:
                    from src.api.research_pixels import retain_candidate_mask
                    candidate_mask = retain_candidate_mask(mask_context, payload["id"])
                    if candidate_mask is not None:
                        payload["analysis"]["research_masks"] = {"raw_mobilesam": candidate_mask}
                    if not quick:
                        report["source_parts"] = payload.get("parts", [])
                if source_preview:
                    report["mask_overlay"]["source_preview_image"] = source_preview
        payload = {
            "fish_detected": len(results),
            "quality_counters": counts,
            "model2_available": bool(self.quality_model and self.quality_model.model is not None),
            "model2_id": getattr(self.quality_model, "active_model_id", None),
            "model2_name": getattr(self.quality_model, "active_model_name", getattr(self.quality_model, "name", None)),
            "fish": payloads,
            "analyzed_at": analyzed_at,
            "inspection_source": {"type": source_type, "frame_id": frame_id, "frame_width_px": frame.shape[1], "frame_height_px": frame.shape[0]},
            "annotated_image": "data:image/jpeg;base64," + base64.b64encode(encoded.tobytes()).decode("ascii"),
        }
        completed = complete_inspection_payload(
            payload, frame_shape=frame.shape,
            body_width_config=getattr(engine, "body_width_config", None),
        )
        if token:
            completed["inspection_token"] = token
        if mask_context.backend == "mobilesam_experimental" and not quick:
            from src.api.segmentation_preview import generate_mask_preview
            completed["segmentation_preview"] = generate_mask_preview(
                frame, completed["fish"], image_sha256=hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest(),
                mask_context=mask_context, reused=True,
                recorded_fish_refs=analysis_profile == "full" and source_type == "uploaded_photo")
        if segmentation_schedule is not None:
            if mask_context.backend == "mobilesam_experimental":
                segmentation_schedule.record(mask_context.diagnostics().get("segmentation_ms", 0.))
            completed["segmentation_schedule"] = {**segmentation_schedule.diagnostics(), "backend": mask_context.backend}
        finished = perf_counter()
        total_ms = round((finished - processing_started) * 1000, 3)
        compute = getattr(self.quality_model, "compute", None)
        context_metrics = mask_context.diagnostics()
        if extension:
            context_metrics = {"segmentation_backend": mask_context.backend, "segmentation_ms": 0.,
                               "origin": "cached_quick", "recorded_core": context_metrics}

        def summed_stage(name):
            values = [item["analysis"].get("performance", {}).get(name) for item in completed["fish"]
                      if item["analysis"].get("verdict_source") != MODEL1_DIRECT_REJECTION]
            if not values:
                return 0.0
            return round(sum(values), 3) if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values) else None
        performance = {
            "total_processing_ms": total_ms,
            "timing_scope": "decoded frame through annotated JPEG and structured results; excludes network and decode",
            "scope": "whole_original_frame",
            "model1_inference_ms": model1_ms,
            "segmentation_backend": mask_context.backend,
            "mask_context": context_metrics,
            **mask_stage_metrics(context_metrics),
            **{key: summed_stage(key) for key in (
                "color_processing_ms", "texture_processing_ms", "feature_processing_ms", "grading_engine_ms",
                "grading_policy_ms", "geometry_processing_ms", "structural_damage_ms", "model2_crop_retry_ms",
                "supporting_measurement_ms", "supporting_fusion_ms", "visible_inspection_ms",
            )},
            "requested_profile": analysis_profile, "core_cache_hit": bool(extension),
            "startup_ms_outside_frame": {"model1": getattr(self.detector, "load_ms", None),
                "model2": getattr(self.quality_model, "load_ms", None),
                "grading_config_and_calibration": getattr(self.quality_model, "config_and_calibration_load_ms", None)},
            "first_call_includes_lazy_warmup": {
                "model1": bool(not extension and first_detection),
                "model2": bool(not extension and full_frame_results and not getattr(self.quality_model, "last_photo_frame_cache_hit", False)
                               and getattr(self.quality_model, "last_inference_was_first", False))},
            "extension_status": "reused" if extension else "miss" if inspection_token else "not_requested",
            "model1_execution": "cached_core" if extension else "executed",
            "model2_execution": ("cached_core" if extension else
                "cached_parts" if full_frame_results and getattr(self.quality_model, "last_photo_frame_cache_hit", False) else
                "executed" if full_frame_results else "per_crop_or_skipped"),
            "model2_inference_ms": 0. if extension else milliseconds(getattr(self.quality_model, "last_inference_seconds", None))
            if full_frame_results else summed_stage("model2_inference_ms"),
            "model2_photo_part_cache_hits": 0 if extension else getattr(self.quality_model, "last_photo_part_cache_hits", 0) if full_frame_results else 0,
            "annotation_rendering_ms": annotation_ms,
            "jpeg_encoding_ms": encoding_ms,
            "exclusive_wall_ms": {
                "input_preparation": round((detection_started - processing_started) * 1000, 3),
                "model1": model1_ms,
                "grading_setup": round((grading_started - detection_started) * 1000 - model1_ms, 3),
                "grading_and_association": round(grading_ms - supplementary_surface_ms, 3),
                "supplementary_surface": round(supplementary_surface_ms, 3),
                "annotation": annotation_ms,
                "jpeg_encoding": encoding_ms,
                "result_and_evidence_preparation": round((finished - evidence_started) * 1000, 3),
            },
            "gpu_memory": gpu_memory_snapshot(),
            "timing_relationships": TIMING_RELATIONSHIPS,
            "compute_report": compute.to_dict() if compute is not None and hasattr(compute, "to_dict") else {},
        }
        completed["performance"] = performance
        for item in completed["fish"]:
            analysis = item["analysis"]
            analysis["frame_performance"] = performance
            analysis["mask_context"] = context_metrics
            analysis["performance"] = {**analysis.get("performance", {}),
                "total_processing_ms": total_ms, "total_processing_scope": "whole_original_frame_legacy_alias",
                "compute_report": performance["compute_report"], "timing_scope": "current fish stages; total_processing_ms is a shared frame aggregate"}
        return completed


class VideoUploadAnalyzer:
    """Process uploaded video frames with the same still-image inference path."""

    def __init__(self, analyzer: StillImageAnalyzer, *, frame_guard=None) -> None:
        self.analyzer = analyzer
        self._frame_guard = frame_guard if frame_guard is not None else nullcontext()

    @staticmethod
    def _observation_rank(fish: dict) -> tuple:
        analysis = fish.get("analysis") or {}
        graded = (fish.get("quality") in LOCKABLE_GRADE_NAMES
                  and analysis.get("verdict_status", "AUTO_GRADED") == "AUTO_GRADED"
                  and analysis.get("final_grade", fish["quality"]) == fish["quality"])
        support = fish.get("quality_confidence")
        support = float(support) if graded and isinstance(support, (int, float)) and np.isfinite(support) else 0.
        # For unresolved tracks prefer a single, more complete owned observation.
        # Never create a verdict by combining regions from different samples.
        audit = analysis.get("decision_audit") or {}
        completeness = audit.get("required_completeness")
        available = (float(completeness) if not graded and isinstance(completeness, (int, float))
                     and 0 <= completeness <= 1 else 0.)
        return (independently_rejected(analysis) and graded, graded, support, available, bool(audit.get("review_recommendation")),
                TrackMeasurements.rank(analysis.get("inspection_evidence", {})),
                float(fish.get("detector_confidence") or 0.))

    @classmethod
    def _distinct_observations(cls, fish: list[dict]) -> list[dict]:
        # Collapse coincident class-specific detections without merging nearby
        # fish. The slot retains its original order for deterministic matching.
        retained: dict[tuple, dict] = {}
        for item in fish:
            box = tuple(item["bbox"])
            if box not in retained or cls._observation_rank(item) > cls._observation_rank(retained[box]):
                retained[box] = item
        return list(retained.values())

    @staticmethod
    def _snapshot(fish: dict, track_id: int) -> dict:
        segmentation = (fish.get("analysis") or {}).get("segmentation")
        if not isinstance(segmentation, dict):
            return {}
        return {**segmentation, "parent_track_id": track_id, "source_detection_id": fish["id"]}

    @classmethod
    def _finalize_track(cls, track: dict, track_id: int) -> dict:
        selected = track["fish"]
        evidence_frame = track["evidence_frame"]
        if selected.get("quality") == "Class A" and track.get("crack_limit"):
            # Frame ranking uses numeric support. A scoreless rule would otherwise
            # always lose to an A frame where the crack was hard to see.
            evidence_frame, selected = track["crack_limit"]
        elif selected.get("quality") in {"Class A", "Class B", "Class C"}:
            # Pick the verdict by the normal video ranking. Then preserve its
            # actual scored feature observation when the same track agrees.
            assisted = track.get("assisted_evidence", {}).get(selected["quality"])
            if assisted:
                _, evidence_frame, selected = assisted
        analysis = dict(selected.get("analysis") or {})
        source = {**(analysis.get("inspection_source") or {}), "type": "uploaded_video",
                  "video_track_id": track_id, "source_detection_id": selected["id"]}
        source.setdefault("frame_id", f"video-{evidence_frame}")
        analysis["inspection_source"] = source
        if "segmentation" in analysis:
            analysis["segmentation"] = cls._snapshot(selected, track_id)
        if track.get("segmentation_snapshot"):
            analysis["video_segmentation_snapshot"] = {**track["segmentation_snapshot"], "parent_track_id": track_id}
        analysis["video_tracking"] = {
            "first_sample_frame": track["first_seen_frame"], "last_sample_frame": track["last_seen_frame"],
            "selected_evidence_frame": evidence_frame, "matched_sample_count": track["hits"],
            "unambiguous_region_observations": dict(track.get("region_counts", {})),
            "duplicate_pixel_samples": track.get("duplicate_pixel_samples", 0),
            "independent_sample_count": track["hits"] - track.get("duplicate_pixel_samples", 0),
            "ambiguous_samples": track.get("ambiguous_samples", 0),
            "deferred_head_reviews": track.get("deferred_head_reviews", 0),
            "confirmation": "repeated_detection" if track["hits"] >= 2 else "single_frame_supported_verdict",
            "evidence_selection": ("A large crack on this track limited Class A to Class B."
                                   if large_crack_verdict(analysis) else
                                   "Independent rejection first, then eligible grade support. Applied features are retained for the selected grade when available."),
        }
        return {**selected, "id": track_id, "source_detection_id": selected["id"],
                "grade_state": "finalized", "analysis": analysis}

    def analyze(self, path: Path, progress: Any, *, segmentation_backend=None, analysis_profile=None) -> dict[str, object]:
        if analysis_profile is not None:
            segmentation_backend = inspection_segmentation_backend(segmentation_backend)
        effective_backend = resolve_backend(segmentation_backend)
        try:
            sam_interval = max(1, int(os.getenv("MOBILESAM_VIDEO_FRAME_INTERVAL", "5")))
        except ValueError:
            sam_interval = 5
        from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule
        adaptive = (AdaptiveSegmentationSchedule(minimum_frame_interval=sam_interval, latency_aware=False)
                    if effective_backend == "mobilesam_experimental" and type(self.analyzer).analyze is StillImageAnalyzer.analyze else None)
        started = perf_counter()
        decode_seconds = 0.0
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise VideoUploadError("The uploaded video could not be opened.")
        reported_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        total_frames = max(0, int(reported_frames)) if np.isfinite(reported_frames) else 0
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        if not np.isfinite(fps) or fps <= 0:
            fps = 0.0
        sample_limit = 90
        sample_every = max(1, (total_frames + sample_limit - 1) // sample_limit) if total_frames else max(1, round(fps / 2))
        expected_samples = min(sample_limit, (total_frames + sample_every - 1) // sample_every) if total_frames else sample_limit
        # An archived location is not evidence that a later fish is the same
        # individual. Bound association to recent observations while retaining
        # every completed result. Always allow adjacent sampled frames, even
        # when a long video's sample interval exceeds the normal timeout.
        maximum_association_gap = max(sample_every, round(fps * 1.5)) if fps else sample_every * 3
        tracks: list[dict[str, Any]] = []
        annotated_frames: list[str] = []
        frame_tracks: list[list[dict]] = []
        frame_index = 0
        processed = 0
        frame_detection_counts = []
        latest_mask_preview = None
        sampling_stopped_at_limit = False
        duplicate_detection_count = 0
        try:
            while True:
                decode_started = perf_counter()
                if frame_index % sample_every != 0:
                    # Advance the decoder without materializing a BGR frame
                    # for a sample that will never be graded or displayed.
                    ok = capture.grab()
                    decode_seconds += perf_counter() - decode_started
                    if not ok:
                        break
                    frame_index += 1
                    continue
                if processed >= sample_limit:
                    sampling_stopped_at_limit = capture.grab()
                    decode_seconds += perf_counter() - decode_started
                    break
                ok, frame = capture.read()
                decode_seconds += perf_counter() - decode_started
                if not ok:
                    break
                segmentation_options = {}
                if analysis_profile is not None:
                    segmentation_options["analysis_profile"] = analysis_profile
                if effective_backend == "mobilesam_experimental":
                    if adaptive is not None:
                        segmentation_options.update(segmentation_backend=effective_backend,
                                                    segmentation_schedule=adaptive, segmentation_sequence=processed)
                    else:
                        segmentation_options["segmentation_backend"] = effective_backend if processed % sam_interval == 0 else "geometry_only"
                elif segmentation_backend is not None:
                    segmentation_options["segmentation_backend"] = effective_backend
                with self._frame_guard:
                    result = (self.analyzer.analyze(frame, frame_id=f"video-{frame_index}", source_type="uploaded_video", **segmentation_options)
                              if isinstance(self.analyzer, StillImageAnalyzer) else self.analyzer.analyze(frame))
                processed += 1
                fish_observations = self._distinct_observations(result["fish"])
                duplicate_detection_count += len(result["fish"]) - len(fish_observations)
                frame_detection_counts.append({"frame_index": frame_index, "fish_detected": len(fish_observations)})
                # Assign the entire frame once. Greedy per-detection matching
                # could merge two fish or consume a neighbor's best match.
                assignments = {}
                ambiguous = set()
                active_indices = [index for index, track in enumerate(tracks)
                                  if frame_index - track["last_seen_frame"] <= maximum_association_gap]
                if active_indices and fish_observations:
                    from scipy.optimize import linear_sum_assignment
                    overlaps = np.array([[_box_iou(tracks[index]["bbox"], fish["bbox"]) for fish in fish_observations]
                                         for index in active_indices])
                    possible = overlaps >= .3
                    contested = possible.sum(axis=1) > 1
                    ambiguous = set(np.flatnonzero((possible.sum(axis=0) > 1) | possible[contested].any(axis=0)))
                    costs = np.where(possible, 1. - overlaps, 1e6)
                    track_indices, detection_indices = linear_sum_assignment(costs)
                    assignments = {int(detection): active_indices[int(track)] for track, detection in zip(track_indices, detection_indices)
                                   if overlaps[track, detection] >= .3}
                source_to_track = {}
                digest = hashlib.sha256(memoryview(np.ascontiguousarray(frame))).digest() if fish_observations else None
                for detection_index, fish in enumerate(fish_observations):
                    bbox = list(fish["bbox"])
                    rank = self._observation_rank(fish)
                    if detection_index not in assignments:
                        match = {"bbox": bbox, "fish": fish, "rank": rank, "hits": 0,
                                 "first_seen_frame": frame_index, "evidence_frame": frame_index}
                        tracks.append(match)
                        track_index = len(tracks) - 1
                    else:
                        track_index = assignments[detection_index]
                        match = tracks[track_index]
                    match["hits"] += 1
                    source_to_track[fish["id"]] = track_index + 1
                    digests = match.setdefault("pixel_digests", set())
                    duplicate_pixels = digest in digests
                    if duplicate_pixels:
                        match["duplicate_pixel_samples"] = match.get("duplicate_pixel_samples", 0) + 1
                    digests.add(digest)
                    deferred = (result.get("segmentation_schedule") or {}).get("backend") == "geometry_only"
                    if deferred_head_review(match["fish"].get("analysis") or {}, fish.get("analysis") or {},
                                            native_deferred=deferred and detection_index in assignments):
                        # Keep the selected evidence frame intact. Only the position moves.
                        match["deferred_head_reviews"] = match.get("deferred_head_reviews", 0) + 1
                        match.update(bbox=bbox, last_seen_frame=frame_index)
                        continue
                    if detection_index in ambiguous:
                        match["ambiguous_samples"] = match.get("ambiguous_samples", 0) + 1
                    elif not duplicate_pixels:
                        audit = (fish.get("analysis") or {}).get("decision_audit") or {}
                        counts = match.setdefault("region_counts", {})
                        for region, entry in (audit.get("regions") or {}).items():
                            if region in ("Head", "Body", "Tail") and entry.get("eligible") is True:
                                counts[region] = counts.get(region, 0) + 1
                    if rank > match["rank"]:
                        match.update(fish=fish, rank=rank, evidence_frame=frame_index)
                    if fish.get("quality") == "Class B" and large_crack_verdict(fish.get("analysis") or {}):
                        match["crack_limit"] = (frame_index, fish)
                    fusion = (fish.get("analysis") or {}).get("supporting_feature_fusion") or {}
                    if (rank[1] and fusion.get("contribution_applied") is True
                            and (fusion.get("configuration") or {}).get("mode") == "assisted"
                            and fusion.get("final_grade") == fish.get("quality")):
                        applied = match.setdefault("assisted_evidence", {})
                        grade = fish["quality"]
                        if grade not in applied or rank > applied[grade][0]:
                            applied[grade] = (rank, frame_index, fish)
                    if snapshot := self._snapshot(fish, track_index + 1):
                        match["segmentation_snapshot"] = snapshot
                    match["bbox"] = bbox
                    match["last_seen_frame"] = frame_index
                if isinstance(result.get("segmentation_preview"), dict):
                    from copy import deepcopy
                    latest_mask_preview = deepcopy(result["segmentation_preview"])
                    latest_mask_preview["source"]["type"] = "uploaded_video_snapshot"
                    latest_mask_preview["source"]["fish_id_mapping"] = dict(source_to_track)
                    for entry in latest_mask_preview.get("fish", []):
                        source_id = entry["id"]
                        entry["source_parent_id"] = source_id
                        entry["id"] = source_to_track.get(source_id)
                        if entry["id"] is None:
                            continue
                        entry["segmentation"].update(parent_track_id=entry["id"], source_detection_id=source_id)
                        for part in entry.get("parts", []):
                            part["source_parent_id"] = source_id
                            part["parent_track_id"] = entry["id"]
                # Retain only positions here. Resolve the recorded verdict by
                # durable track ID after confirmation, never by detection order.
                frame_tracks.append([{"track_id": source_to_track[item["id"]], "bbox": list(item["bbox"])}
                                     for item in fish_observations])
                annotated_frames.append(str(result["annotated_image"]))
                frame_index += 1
                progress(processed, expected_samples)
        finally:
            capture.release()
        if processed == 0:
            raise VideoUploadError("The uploaded video contains no readable frames.")
        confirmed = {i: track for i, track in enumerate(tracks, 1) if track["hits"] >= 2 or track["rank"][1]}
        # Candidate indices can have gaps after one-frame detections are
        # discarded. Project the confirmed tracks into a dense video-local
        # namespace once, including the recorded frame and mask ownership.
        numbers = {candidate: number for number, candidate in enumerate(confirmed, 1)}
        fish = []
        for candidate, track in confirmed.items():
            number = numbers[candidate]
            record = self._finalize_track(track, number)
            record.update(fish_number=number, fish_label=f"Fish #{number}")
            record["analysis"]["video_tracking"]["candidate_track_id"] = candidate
            fish.append(record)
        if latest_mask_preview is not None:
            latest_mask_preview["fish"] = [entry for entry in latest_mask_preview.get("fish", []) if entry["id"] in confirmed]
            for entry in latest_mask_preview["fish"]:
                number = numbers[entry["id"]]
                entry["id"] = number
                entry["segmentation"]["parent_track_id"] = number
                for part in entry.get("parts", []):
                    part["parent_track_id"] = number
            latest_mask_preview["source"]["fish_id_mapping"] = {
                source_id: numbers[track_id] for source_id, track_id in latest_mask_preview["source"]["fish_id_mapping"].items()
                if track_id in confirmed
            }
        counts = {name: 0 for name in DEFAULT_QUALITY_COUNTS}
        for item in fish:
            counts[item.get("quality", "Ungraded")] = counts.get(item.get("quality", "Ungraded"), 0) + 1
        counting_note = "Estimated unique fish from analyzed frames. Fish visible only between sampled frames can be missed; occlusions and motion can affect identity association."
        counting_note += f" This mode analyzes up to {sample_limit} frames."
        if sampling_stopped_at_limit:
            counting_note += " The sample limit was reached before the end of the video."
        source_frame_count = total_frames or (None if sampling_stopped_at_limit else frame_index)
        return {
            "fish_detected": len(fish),
            "quality_counters": counts,
            "fish": fish,
            "annotated_frames": annotated_frames,
            "frame_tracks": [[{**item, "track_id": numbers[item["track_id"]]} for item in frame
                              if item["track_id"] in confirmed] for frame in frame_tracks],
            "annotated_image": annotated_frames[-1] if annotated_frames else None,
            "frames_processed": processed,
            "frame_detection_counts": frame_detection_counts,
            "total_frames": source_frame_count,
            "video_fps": fps,
            "analysis_mode": "video",
            "counting": {
                "scope": "sampled_video_detections",
                "analysis_profile": analysis_profile or "full",
                "segmentation_backend": effective_backend,
                "sample_limit": sample_limit,
                "sampling_stopped_at_limit": sampling_stopped_at_limit,
                "frame_sample_interval": sample_every,
                "association_max_gap_frames": maximum_association_gap,
                "unconfirmed_tracks_discarded": len(tracks) - len(confirmed),
                "duplicate_detections_discarded": duplicate_detection_count,
                "note": counting_note,
            },
            **({"segmentation_preview": latest_mask_preview} if latest_mask_preview is not None else {}),
            **({"segmentation_schedule": adaptive.diagnostics()} if adaptive is not None else {}),
            "performance": {"total_processing_ms": round((perf_counter() - started) * 1000, 3),
                            "video_decode_ms": round(decode_seconds * 1000, 3),
                            "timing_scope": "video decode, selected-frame analysis and temporal association; excludes upload/network"},
            "inspection_source": {"type": "uploaded_video", "frames_processed": processed, "total_frames": source_frame_count},
            "analyzed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }


class PartPreviewImageAnalyzer:
    """Upload-only raw part segmentation when the whole-fish model is absent.

    The available checkpoint recognizes individual Head/Body/Tail instances,
    not physical whole-fish instances.  This adapter is deliberately separate
    from ``StillImageAnalyzer`` so a test upload can never alter live tracking,
    counters, or be presented as a production whole-fish grade.
    """

    _COLORS = GRADE_COLORS_BGR

    def __init__(self, model: YoloPartModel) -> None:
        self.model = model

    @staticmethod
    def _draw_detection(frame: np.ndarray, detection: PartDetection,
                        occupied: list[tuple[int, int, int, int]] | None = None) -> None:
        color = PartPreviewImageAnalyzer._COLORS.get(detection.grade, (160, 160, 160))
        height, width = frame.shape[:2]
        if detection.mask and len(detection.mask) >= 3:
            points = np.asarray(detection.mask, dtype=np.float32)
            if points.shape == (len(detection.mask), 2) and np.isfinite(points).all():
                points[:, 0] = np.clip(points[:, 0], 0, max(0, width - 1))
                points[:, 1] = np.clip(points[:, 1], 0, max(0, height - 1))
                polygon = np.rint(points).astype(np.int32).reshape((-1, 1, 2))
                overlay = frame.copy()
                cv2.fillPoly(overlay, [polygon], color)
                cv2.addWeighted(overlay, 0.22, frame, 0.78, 0, frame)
                cv2.polylines(frame, [polygon], True, color, 2, cv2.LINE_AA)
        left, top, right, bottom = (int(round(value)) for value in detection.bbox)
        cv2.rectangle(frame, (left, top), (right, bottom), color, 1)
        draw_compact_label(frame, str(detection.source_class_name), left, top, color, cv2, occupied)

    def analyze(self, frame: np.ndarray) -> dict[str, object]:
        if self.model.model is None:
            raise RuntimeError(self.model.error or "The upload test model is unavailable.")
        try:
            frame = validate_image(frame, name="Uploaded image")
        except PreprocessingError as exc:
            raise ImageUploadError(str(exc)) from exc
        detections = self.model.predict(frame)
        annotated = frame.copy()
        quality_counters = {name: 0 for name in ("Class A", "Class B", "Class C", "Rejected")}
        label_rects: list[tuple[int, int, int, int]] = []
        for detection in detections:
            self._draw_detection(annotated, detection, label_rects)
            quality_counters[detection.grade] = quality_counters.get(detection.grade, 0) + 1
        ok, encoded = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise RuntimeError("Unable to encode the annotated image.")
        return {
            "fish_detected": 0,
            "parts_detected": len(detections),
            "quality_counters": quality_counters,
            "model2_available": False,
            "analysis_mode": "part_preview",
            "analysis_label": "Raw part-segmentation test",
            "parts": [detection.to_dict() for detection in detections],
            "annotated_image": "data:image/jpeg;base64," + base64.b64encode(encoded.tobytes()).decode("ascii"),
        }
