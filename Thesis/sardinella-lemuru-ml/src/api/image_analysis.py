"""In-memory still-image analysis using the existing two local models."""

from __future__ import annotations

import base64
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
from src.api.domain import MODEL1_DIRECT_REJECTION, model1_rejection_analysis
from src.api.presentation import GRADE_COLORS_BGR, draw_compact_label

from src.inference.yolo_fish_detector import FishDetection, YoloFishDetector, fish_detection_label
from src.inference.yolo_quality_model import FishQualityObservation, YoloQualityModel
from src.inference.association import ParentAnchor
from src.inference.body_width import BodyWidthConfig, boxes_overlap
from src.inference.inspection_results import normalize_inspection_results
from src.inference.inspection_runtime import TrackMeasurements
from src.inference.frame_diagnostics import parent_damage, draw_damage, draw_geometry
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
        counters = dict.fromkeys(DEFAULT_QUALITY_COUNTS, 0)
        for fish in result["fish"]:
            grade = fish.get("quality") or "Ungraded"
            counters[grade] = counters.get(grade, 0) + 1
        result["quality_counters"] = counters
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

    def _fish_payload(self, fish: _UploadFish, frame_width: int, frame_height: int) -> dict[str, object]:
        parts: list[dict[str, object]] = []
        if fish.quality_result and fish.crop_bounds is not None:
            for part in fish.quality_result.parts:
                translated = translate_bbox_to_frame(part.bbox, fish.crop_bounds, frame_width, frame_height)
                if translated is None:
                    continue
                payload = part.to_dict() if hasattr(part, "to_dict") else part.compact()
                payload["bbox"] = [round(value, 2) for value in translated]
                payload["coordinate_space"] = "original_frame"
                payload["source_roi"] = [
                    fish.crop_bounds.x1,
                    fish.crop_bounds.y1,
                    fish.crop_bounds.x2,
                    fish.crop_bounds.y2,
                ]
                if isinstance(part, PartDetection) and part.mask:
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
            if (overall.get("contribution_applied") and crack_component.get("eligible")
                    and not str(crack_component.get('measurement_method', '')).startswith('owned_body_')):
                analysis["surface_damage"].update(used_for_grading=True, grading_mode="weighted_support_70_30_v1",
                    weighted_class_contribution=crack_component.get("weighted_contribution"))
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

    def analyze(self, frame: np.ndarray, *, frame_id="still-full-frame", source_type="uploaded_photo", segmentation_backend=None,
                segmentation_schedule=None, segmentation_sequence=0) -> dict[str, object]:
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
        detection_started = perf_counter()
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
        }
        if segmentation_schedule is not None:
            segmentation_backend = segmentation_schedule.choose(
                [ParentAnchor(i, detection.bbox, detection.confidence) for i, detection in enumerate(detections, 1)],
                segmentation_sequence)
        mask_context = RuntimeMaskContext(frame, frame_id=frame_id, backend=segmentation_backend)
        development_requested = source_type == "uploaded_photo" and self.development_feature_config.enabled
        grading_context = {"apply_visible_grading": False} if development_requested else {}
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
            if grade_ids:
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
            damage_result = ({'status':'deferred', 'reason':'native_surface_already_measured_or_disabled_by_active_policy',
                              'locations':[], 'used_for_grading':False} if execution.get('profile') == 'realtime' else parent_damage(
                frame, damage_bounds, index, mask_context=mask_context, frame_id=frame_id,
                parent_context={
                    "overlapping": any(other is not detection and boxes_overlap(detection.bbox, other.bbox) for other in detections),
                    "ambiguous": bool(association.get("ambiguous")),
                    "bbox_clipped": bounded[0] <= 0 or bounded[1] <= 0 or bounded[2] >= frame.shape[1] or bounded[3] >= frame.shape[0],
                },
            ))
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
                               round((perf_counter() - damage_started) * 1000, 3), model1_label=labels[index])
            results.append(fish)

        annotation_started = perf_counter()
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
        payloads = [self._fish_payload(fish, frame.shape[1], frame.shape[0]) for fish in results]
        source_preview = None
        if payloads and mask_context.backend == "mobilesam_experimental" and source_type == "uploaded_video":
            scale = min(1.0, 1024 / max(frame.shape[:2]))
            preview = cv2.resize(frame, (max(1, round(frame.shape[1] * scale)), max(1, round(frame.shape[0] * scale))))
            encoded_ok, encoded_preview = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if encoded_ok:
                source_preview = "data:image/jpeg;base64," + base64.b64encode(encoded_preview.tobytes()).decode("ascii")
        for payload in payloads:
            payload["timestamp"] = analyzed_at
            payload["analysis"]["inspection_source"].update(type=source_type, frame_id=frame_id)
            debug = payload["analysis"].get("model2_debug")
            if isinstance(debug, dict) and debug.get("coordinate_space") == "original_frame":
                # A crop observation may have a per-fish grading token. The
                # translated debug boxes belong to this source image instead.
                debug["frame_id"] = frame_id
            if mask_context.backend == "mobilesam_experimental":
                if 'whole_fish_feature_measurements' not in payload['analysis']:
                    from src.inference.whole_fish_measurements import analyze_whole_fish_context
                    payload['analysis'].update(analyze_whole_fish_context(frame, mask_context, payload['id']))
                report = mask_context.segmentation_report(payload["id"])
                payload["analysis"]["segmentation"] = report
                from src.api.research_pixels import retain_candidate_mask
                candidate_mask = retain_candidate_mask(mask_context, payload["id"])
                if candidate_mask is not None:
                    payload["analysis"]["research_masks"] = {"raw_mobilesam": candidate_mask}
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
        engine = getattr(self.quality_model, "_grading_engine", None)
        completed = complete_inspection_payload(
            payload, frame_shape=frame.shape,
            body_width_config=getattr(engine, "body_width_config", None),
        )
        if mask_context.backend == "mobilesam_experimental":
            from src.api.segmentation_preview import generate_mask_preview
            completed["segmentation_preview"] = generate_mask_preview(
                frame, completed["fish"], image_sha256=hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest(),
                mask_context=mask_context, reused=True)
            if segmentation_schedule is not None:
                segmentation_schedule.record(mask_context.diagnostics().get("segmentation_ms", 0.))
        if segmentation_schedule is not None:
            completed["segmentation_schedule"] = segmentation_schedule.diagnostics()
        total_ms = round((perf_counter() - processing_started) * 1000, 3)
        compute = getattr(self.quality_model, "compute", None)
        context_metrics = mask_context.diagnostics()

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
                "supporting_measurement_ms", "supporting_fusion_ms",
            )},
            "model2_inference_ms": milliseconds(getattr(self.quality_model, "last_inference_seconds", None))
            if full_frame_results else summed_stage("model2_inference_ms"),
            "annotation_rendering_ms": annotation_ms,
            "jpeg_encoding_ms": encoding_ms,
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

    def __init__(self, analyzer: StillImageAnalyzer) -> None:
        self.analyzer = analyzer

    def analyze(self, path: Path, progress: Any, *, segmentation_backend=None, analysis_profile=None) -> dict[str, object]:
        from src.inference.experimental_segmentation import segmentation_backend as resolve_backend
        effective_backend = resolve_backend(segmentation_backend)
        try:
            sam_interval = max(1, int(os.getenv("MOBILESAM_VIDEO_FRAME_INTERVAL", "5")))
        except ValueError:
            sam_interval = 5
        from src.inference.segmentation_schedule import AdaptiveSegmentationSchedule
        adaptive = (AdaptiveSegmentationSchedule(minimum_frame_interval=sam_interval)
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
        quick_limit = 30 if analysis_profile == "quick" else None
        if quick_limit is not None:
            sample_every = max(1, (total_frames + quick_limit - 1) // quick_limit) if total_frames else max(1, round(fps / 2))
        else:
            sample_every = max(1, total_frames // 90)
        expected_samples = (total_frames + sample_every - 1) // sample_every
        if quick_limit is not None:
            expected_samples = min(expected_samples, quick_limit) if expected_samples else quick_limit
        # An archived location is not evidence that a later fish is the same
        # individual. Bound association to recent observations while retaining
        # every completed result. Always allow adjacent sampled frames, even
        # when a long video's sample interval exceeds the normal timeout.
        maximum_association_gap = max(sample_every, round(fps * 1.5)) if fps else sample_every * 3
        tracks: list[dict[str, Any]] = []
        annotated_frames: list[str] = []
        frame_index = 0
        processed = 0
        frame_detection_counts = []
        latest_mask_preview = None
        sampling_stopped_at_limit = False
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
                if quick_limit is not None and processed >= quick_limit:
                    sampling_stopped_at_limit = capture.grab()
                    decode_seconds += perf_counter() - decode_started
                    break
                ok, frame = capture.read()
                decode_seconds += perf_counter() - decode_started
                if not ok:
                    break
                segmentation_options = {}
                if effective_backend == "mobilesam_experimental":
                    if adaptive is not None:
                        segmentation_options.update(segmentation_backend=effective_backend,
                                                    segmentation_schedule=adaptive, segmentation_sequence=processed)
                    else:
                        segmentation_options["segmentation_backend"] = effective_backend if processed % sam_interval == 0 else "geometry_only"
                elif segmentation_backend is not None:
                    segmentation_options["segmentation_backend"] = effective_backend
                result = (self.analyzer.analyze(frame, frame_id=f"video-{frame_index}", source_type="uploaded_video", **segmentation_options)
                          if isinstance(self.analyzer, StillImageAnalyzer) else self.analyzer.analyze(frame))
                processed += 1
                frame_detection_counts.append({"frame_index": frame_index, "fish_detected": len(result["fish"])})
                # Assign the entire frame once. Greedy per-detection matching
                # could merge two fish or consume a neighbor's best match.
                assignments = {}
                active_indices = [index for index, track in enumerate(tracks)
                                  if frame_index - track["last_seen_frame"] <= maximum_association_gap]
                if active_indices and result["fish"]:
                    from scipy.optimize import linear_sum_assignment
                    overlaps = np.array([[_box_iou(tracks[index]["bbox"], fish["bbox"]) for fish in result["fish"]]
                                         for index in active_indices])
                    costs = np.where(overlaps >= .3, 1. - overlaps, 1e6)
                    track_indices, detection_indices = linear_sum_assignment(costs)
                    assignments = {int(detection): active_indices[int(track)] for track, detection in zip(track_indices, detection_indices)
                                   if overlaps[track, detection] >= .3}
                source_to_track = {}
                for detection_index, fish in enumerate(result["fish"]):
                    bbox = list(fish["bbox"])
                    if detection_index not in assignments:
                        match = {"bbox": bbox, "fish": dict(fish), "hits": 0}
                        match["fish"]["id"] = len(tracks) + 1
                        match["fish"]["source_detection_id"] = fish["id"]
                        tracks.append(match)
                        track_index = len(tracks) - 1
                    else:
                        track_index = assignments[detection_index]
                        match = tracks[track_index]
                    match["hits"] += 1
                    source_to_track[fish["id"]] = track_index + 1
                    previous = match["fish"]
                    direct = fish.get("analysis", {}).get("verdict_source") == MODEL1_DIRECT_REJECTION
                    previous_direct = previous.get("analysis", {}).get("verdict_source") == MODEL1_DIRECT_REJECTION
                    current_is_graded = fish.get("quality") in DEFAULT_QUALITY_COUNTS[:-1]
                    selected_is_graded = previous.get("quality") in DEFAULT_QUALITY_COUNTS[:-1]
                    current_geometry = TrackMeasurements.rank(fish.get("analysis", {}).get("inspection_evidence", {}))
                    selected_geometry = TrackMeasurements.rank(previous.get("analysis", {}).get("inspection_evidence", {}))
                    current_rank = (direct, fish.get("quality") == "Rejected", current_is_graded,
                                    current_geometry, float(fish.get("detector_confidence") or 0))
                    selected_rank = (previous_direct, previous.get("quality") == "Rejected", selected_is_graded,
                                     selected_geometry, float(previous.get("detector_confidence") or 0))
                    if current_rank > selected_rank:
                        match["fish"] = dict(fish)
                        match["fish"]["id"] = track_index + 1
                        match["fish"]["source_detection_id"] = fish["id"]
                    selected = match["fish"]
                    current_segmentation = fish.get("analysis", {}).get("segmentation")
                    if isinstance(current_segmentation, dict):
                        match["segmentation_snapshot"] = current_segmentation
                    analysis = dict(selected.get("analysis", {}))
                    source = dict(analysis.get("inspection_source", {}))
                    source.update(type="uploaded_video", video_track_id=track_index + 1,
                                  source_detection_id=selected.get("source_detection_id"))
                    analysis["inspection_source"] = source
                    if isinstance(match.get("segmentation_snapshot"), dict):
                        analysis["segmentation"] = {**match["segmentation_snapshot"], "parent_track_id": track_index + 1,
                                                    "source_detection_id": match["segmentation_snapshot"].get("parent_track_id")}
                    selected["analysis"] = analysis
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
                        entry["id"] = source_to_track.get(source_id, source_id)
                        entry["segmentation"].update(parent_track_id=entry["id"], source_detection_id=source_id)
                        for part in entry.get("parts", []):
                            part["source_parent_id"] = source_id
                            part["parent_track_id"] = entry["id"]
                if len(annotated_frames) < 90 and (quick_limit is not None or processed == 1 or processed % sample_every == 0):
                    annotated_frames.append(str(result["annotated_image"]))
                frame_index += 1
                progress(processed, expected_samples)
        finally:
            capture.release()
        if processed == 0:
            raise VideoUploadError("The uploaded video contains no readable frames.")
        fish = [track["fish"] for track in tracks]
        counts = {name: 0 for name in DEFAULT_QUALITY_COUNTS}
        for item in fish:
            counts[item.get("quality", "Ungraded")] = counts.get(item.get("quality", "Ungraded"), 0) + 1
        counting_note = "Estimated unique fish from analyzed frames. Fish visible only between sampled frames can be missed; occlusions and motion can affect identity association."
        if quick_limit is not None:
            counting_note += f" Quick grade analyzes up to {quick_limit} frames."
            if sampling_stopped_at_limit:
                counting_note += " The sample limit was reached before the end of the video."
        source_frame_count = total_frames or (None if sampling_stopped_at_limit else frame_index)
        return {
            "fish_detected": len(fish),
            "quality_counters": counts,
            "fish": fish,
            "annotated_frames": annotated_frames,
            "annotated_image": annotated_frames[-1] if annotated_frames else None,
            "frames_processed": processed,
            "frame_detection_counts": frame_detection_counts,
            "total_frames": source_frame_count,
            "video_fps": fps,
            "analysis_mode": "video",
            "counting": {
                "scope": "sampled_video_detections",
                "analysis_profile": analysis_profile or "full",
                "sample_limit": quick_limit,
                "sampling_stopped_at_limit": sampling_stopped_at_limit,
                "frame_sample_interval": sample_every,
                "association_max_gap_frames": maximum_association_gap,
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
