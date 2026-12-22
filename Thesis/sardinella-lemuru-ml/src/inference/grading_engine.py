"""Evidence-aware fish-level grading from actual Model 2 part detections.

The supplied ``last.pt`` checkpoint emits independent detection confidences,
not calibrated whole-fish class probabilities.  This module deliberately keeps
Model 1 detection confidence, Model 2 label evidence, and the weighted final
grade support separate.  It never invents a defect, segmentation mask,
missing-part finding, or HSV-based grade rule.
"""

from __future__ import annotations
from src.inference.inspection_timing import timed

import math
from collections import Counter, deque
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
from time import perf_counter
from typing import Iterable, Mapping

import numpy as np

from src.features.color import ColorSettings, extract_color_features
from src.features.texture import TextureSettings, extract_texture_features
from src.features.runtime import RuntimeFeatureContext
from src.features.fusion import extract_fusion_measurements
from src.features.body_evidence import measure_associated_body
from src.inference.body_feature_scoring import (
    load_artifact as load_body_scoring_artifact, apply_body_features, resolve_body_feature_observation,
)
from src.inference.decision_fusion import (
    DecisionFusionConfig, fingerprint, fuse_decision, load_calibration, load_decision_fusion_config,
    serializable_evidence,
)
from src.inference.body_width import BodyWidthConfig, analyze_body_width, load_body_width_config, supplement_body_scores
from src.inference.geometric_support import integrate_geometric_support
from src.inference.feature_fusion import (
    StructuralFusionConfig, feature_fusion_report, integrate_structural_support,
    load_structural_fusion_config,
)
from src.inference.part_types import PartDetection
from src.inference.anatomical_verification import (
    apply_anatomical_gate, independently_present_regions, recover_temporal_anatomy, verify_anatomy,
)
from src.inference.grading_policy import (
    GRADE_NAMES,
    PART_NAMES,
    FishGradingInput,
    GradingPolicy,
    UG_ASSOCIATION_AMBIGUOUS,
    UG_FRAME_QUALITY,
    UG_INSUFFICIENT_COVERAGE,
    UG_INSUFFICIENT_REGIONS,
    UG_TWO_PART_EVIDENCE,
    UG_LOW_GRADE_SUPPORT,
    UG_LOW_MARGIN,
    UG_MISSING_PART_EVIDENCE,
    UG_MODEL2_UNAVAILABLE,
    UG_OUT_OF_FRAME,
    UG_PARENT_UNCERTAIN,
    UG_TEMPORAL_EVIDENCE,
    grade_fish,
    recoverable_score_hold,
)
from src.inference.preprocessing import clamp_bbox
from src.preprocessing.dataset_utils import project_root


def _finite(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _empty_scores() -> dict[str, float]:
    return {grade: 0.0 for grade in GRADE_NAMES}


def _clipping_state(quality: Mapping[str, object]) -> tuple[bool, bool]:
    """Separate original-image clipping from an analysis ROI losing pixels.

    Explicit parent-frame evidence overrides the legacy detector-box contact
    flag. Crop clipping can explain missing evidence, but cannot establish
    that the fish extends outside the original source image.
    """
    frame_clipped = bool(quality.get("out_of_frame") or quality.get(
        "parent_frame_clipped", quality.get("frame_clipped", False)))
    crop_clipped = bool(quality.get("parent_crop_clipped") or quality.get("crop_clipped"))
    reasons = quality.get("reasons", ())
    if not quality.get("usable", True) and isinstance(reasons, (list, tuple, set)):
        for value in reasons:
            reason = str(value).strip().lower()
            if reason in {"frame_clipped", "parent_frame_clipped", "out_of_frame", "bbox_outside_frame"}:
                frame_clipped = True
            elif reason == "crop_clipped" or reason.endswith(("_crop_clipped", "_roi_clipped")):
                crop_clipped = True
    return frame_clipped, crop_clipped


def _safe_mean(values: Iterable[object]) -> float | None:
    finite = [number for value in values if (number := _finite(value)) is not None]
    return sum(finite) / len(finite) if finite else None


def _statistics(values: Iterable[object], *, eligible_frames: int) -> dict[str, float | int | None]:
    finite = [number for value in values if (number := _finite(value)) is not None]
    if not finite:
        return {
            "number_of_valid_observations": 0,
            "mean_confidence": None,
            "max_confidence": None,
            "min_confidence": None,
            "standard_deviation": None,
            "detection_frequency": 0.0,
        }
    return {
        "number_of_valid_observations": len(finite),
        "mean_confidence": float(np.mean(finite)),
        "max_confidence": max(finite),
        "min_confidence": min(finite),
        "standard_deviation": float(np.std(finite)),
        "detection_frequency": sum(value > 0 for value in finite) / eligible_frames if eligible_frames else 0.0,
    }


@dataclass(frozen=True)
class GradingConfig:
    """Runtime configuration, including the shared pure verdict policy.

    The image/temporal fields below control evidence collection.  The policy
    fields are adapted into :class:`GradingPolicy` and are the exact same
    values used by the offline replay module.
    """

    config_version: str = "3.1"
    head_weight: float = 0.30
    body_weight: float = 0.50
    tail_weight: float = 0.20
    require_body: bool = True
    minimum_part_confidence: float = 0.25
    # ``minimum_final_score`` is a deprecated alias, never an additional gate.
    # ``None`` lets older callers supply only the alias without conflicting
    # with the canonical default threshold.
    minimum_final_score: float | None = None
    final_verdict_threshold: float | None = None
    grading_mode: str = "standard"
    minimum_regions_observed: int = 1
    minimum_original_weight_coverage: float = 0.50
    strict_minimum_regions_observed: int = 3
    strict_minimum_original_weight_coverage: float = 1.00
    minimum_grade_margin: float = 0.0
    minimum_track_observations: int = 2
    temporal_evidence_limit: int = 120
    maximum_grade_stddev: float | None = None
    rejected_override_threshold: float | None = None
    color_adjustments_enabled: bool = False
    defect_adjustments_enabled: bool = False
    image_diagnostics_enabled: bool = True
    # Frame quality gates. They are applied only when explicitly configured.
    use_frame_quality_filter: bool = False
    minimum_detection_confidence: float | None = None
    minimum_crop_width: int | None = None
    minimum_crop_height: int | None = None
    minimum_crop_area: int | None = None
    reject_clipped_crops: bool = False
    sharpness_filter_enabled: bool = False
    minimum_sharpness: float | None = None
    # Best-frame selection configuration. It does not affect grading.
    best_frame_detection_weight: float = 0.35
    best_frame_area_weight: float = 0.20
    best_frame_sharpness_weight: float = 0.25
    best_frame_region_weight: float = 0.20
    best_frame_area_reference: float | None = None
    best_frame_sharpness_reference: float | None = None
    best_frame_only_usable: bool = True
    best_frame_clipped_penalty: float = 0.0
    save_best_fish_crop: bool = False
    save_annotated_best_fish_crop: bool = False
    best_crop_directory: str = "results/best_fish_crops"

    def __post_init__(self) -> None:
        configured = self.final_verdict_threshold
        legacy = self.minimum_final_score
        if configured is None and legacy is None:
            configured = 0.50
        elif configured is None:
            configured = legacy
        elif legacy is not None:
            canonical_number, legacy_number = _finite(configured), _finite(legacy)
            if canonical_number is None or legacy_number is None or not math.isclose(canonical_number, legacy_number, abs_tol=1e-12):
                raise ValueError(
                    "minimum_final_score is a deprecated alias for final_verdict_threshold and cannot conflict with it."
                )
        if _finite(configured) is None:
            raise ValueError("final_verdict_threshold must be between 0 and 1.")
        object.__setattr__(self, "final_verdict_threshold", float(configured))
        if legacy is not None:
            legacy_number = _finite(legacy)
            if legacy_number is None or not 0.0 <= legacy_number <= 1.0:
                raise ValueError("minimum_final_score must be null or between 0 and 1.")
            object.__setattr__(self, "minimum_final_score", float(legacy_number))

        # Validate every verdict-affecting value in the shared policy object.
        self.to_policy()
        if not isinstance(self.image_diagnostics_enabled, bool):
            raise ValueError("image_diagnostics_enabled must be a boolean.")
        if self.minimum_track_observations < 1 or self.temporal_evidence_limit < self.minimum_track_observations:
            raise ValueError("The temporal evidence window must contain at least the required number of frames.")
        for name in ("minimum_detection_confidence",):
            value = getattr(self, name)
            if value is not None and (_finite(value) is None or not 0.0 <= float(value) <= 1.0):
                raise ValueError(f"{name} has an invalid value.")
        if self.minimum_sharpness is not None and (_finite(self.minimum_sharpness) is None or self.minimum_sharpness < 0):
            raise ValueError("minimum_sharpness must be null or non-negative.")
        for name in ("minimum_crop_width", "minimum_crop_height", "minimum_crop_area"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, int) or value <= 0):
                raise ValueError(f"{name} must be null or a positive integer.")
        score_weights = (
            self.best_frame_detection_weight,
            self.best_frame_area_weight,
            self.best_frame_sharpness_weight,
            self.best_frame_region_weight,
        )
        if any(weight < 0 for weight in score_weights) or sum(score_weights) <= 0:
            raise ValueError("Best-frame score weights must be non-negative and have a positive total.")
        if self.best_frame_clipped_penalty < 0:
            raise ValueError("best_frame_clipped_penalty must be non-negative.")

    @classmethod
    def from_mapping(cls, values: Mapping[str, object]) -> "GradingConfig":
        """Read documented nested or legacy-flat configuration without drops.

        A typo in an operating threshold must fail at startup rather than be
        silently accepted and leave a different policy active.
        """

        if not isinstance(values, Mapping):
            raise ValueError("Grading configuration must be a mapping.")
        root = values
        nested = root.get("grading")
        if nested is not None and not isinstance(nested, Mapping):
            raise ValueError("grading must be a mapping.")
        source: Mapping[str, object] = nested if isinstance(nested, Mapping) else root
        fields = set(cls.__dataclass_fields__)
        nested_sections = {"weights", "temporal", "frame_quality", "best_frame", "storage", "rejected_override", "hsv_adjustment"}

        def mapping(scope: Mapping[str, object], name: str) -> Mapping[str, object]:
            value = scope.get(name)
            if value is None:
                return {}
            if not isinstance(value, Mapping):
                raise ValueError(f"{name} must be a mapping.")
            return value

        def reject_unknown(scope: Mapping[str, object], allowed: set[str], *, label: str) -> None:
            unknown = sorted(str(key) for key in scope if key not in allowed)
            if unknown:
                raise ValueError(f"Unknown grading configuration key(s) in {label}: {', '.join(unknown)}.")

        root_allowed = fields | nested_sections | {"grading"}
        reject_unknown(root, root_allowed, label="root")
        if source is not root:
            reject_unknown(source, fields | nested_sections, label="grading")

        resolved: dict[str, object] = {}

        def map_values(scope: Mapping[str, object]) -> None:
            weights = mapping(scope, "weights")
            reject_unknown(weights, {"body", "head", "tail"}, label="weights")
            for region, field_name in (("body", "body_weight"), ("head", "head_weight"), ("tail", "tail_weight")):
                if region in weights:
                    resolved[field_name] = weights[region]

            temporal = mapping(scope, "temporal")
            temporal_aliases = {
                "minimum_valid_frames": "minimum_track_observations",
                "minimum_track_observations": "minimum_track_observations",
                "temporal_evidence_limit": "temporal_evidence_limit",
                "maximum_grade_stddev": "maximum_grade_stddev",
                "use_frame_quality_filter": "use_frame_quality_filter",
            }
            reject_unknown(temporal, set(temporal_aliases), label="temporal")
            for nested_name, field_name in temporal_aliases.items():
                if nested_name in temporal:
                    resolved[field_name] = temporal[nested_name]

            frame_quality_fields = {
                "use_frame_quality_filter",
                "minimum_detection_confidence",
                "minimum_crop_width",
                "minimum_crop_height",
                "minimum_crop_area",
                "reject_clipped_crops",
                "sharpness_filter_enabled",
                "minimum_sharpness",
            }
            frame_quality = mapping(scope, "frame_quality")
            reject_unknown(frame_quality, frame_quality_fields, label="frame_quality")
            resolved.update({key: value for key, value in frame_quality.items()})

            best_frame_fields = {
                "best_frame_detection_weight",
                "best_frame_area_weight",
                "best_frame_sharpness_weight",
                "best_frame_region_weight",
                "best_frame_area_reference",
                "best_frame_sharpness_reference",
                "best_frame_only_usable",
                "best_frame_clipped_penalty",
            }
            best_frame = mapping(scope, "best_frame")
            reject_unknown(best_frame, best_frame_fields, label="best_frame")
            resolved.update({key: value for key, value in best_frame.items()})

            storage_fields = {"save_best_fish_crop", "save_annotated_best_fish_crop", "best_crop_directory"}
            storage = mapping(scope, "storage")
            reject_unknown(storage, storage_fields, label="storage")
            resolved.update({key: value for key, value in storage.items()})

            rejected_override = mapping(scope, "rejected_override")
            reject_unknown(rejected_override, {"enabled", "threshold"}, label="rejected_override")
            if "threshold" in rejected_override:
                resolved["rejected_override_threshold"] = rejected_override["threshold"]
            if rejected_override.get("enabled") is False:
                resolved["rejected_override_threshold"] = None

            hsv_adjustment = mapping(scope, "hsv_adjustment")
            reject_unknown(hsv_adjustment, {"enabled"}, label="hsv_adjustment")
            if "enabled" in hsv_adjustment:
                resolved["color_adjustments_enabled"] = hsv_adjustment["enabled"]

            for field_name in fields:
                if field_name in scope:
                    resolved[field_name] = scope[field_name]

        # Root-level operational sections are retained for legacy config
        # layouts; the explicit ``grading`` section overrides the root values.
        map_values(root)
        if source is not root:
            map_values(source)

        def values_for(name: str) -> list[float]:
            result: list[float] = []
            for scope in (root, source) if source is not root else (root,):
                if name in scope:
                    value = _finite(scope[name])
                    if value is None:
                        raise ValueError(f"{name} must be a finite value.")
                    result.append(value)
            return result

        canonical_values = values_for("final_verdict_threshold")
        legacy_values = values_for("minimum_final_score")
        if len(set(canonical_values)) > 1 or len(set(legacy_values)) > 1:
            raise ValueError("Conflicting final verdict threshold values were supplied.")
        if canonical_values and legacy_values and not math.isclose(canonical_values[-1], legacy_values[-1], abs_tol=1e-12):
            raise ValueError(
                "minimum_final_score is deprecated and conflicts with final_verdict_threshold; use final_verdict_threshold only."
            )
        return cls(**resolved)  # type: ignore[arg-type]

    def weight(self, region: str) -> float:
        return {"Head": self.head_weight, "Body": self.body_weight, "Tail": self.tail_weight}[region]

    def active_minimum_regions(self) -> int:
        return self.to_policy().active_minimum_regions()

    def active_minimum_coverage(self) -> float:
        return self.strict_minimum_original_weight_coverage if self.grading_mode == "strict" else self.minimum_original_weight_coverage

    def active_final_threshold(self) -> float:
        return float(self.final_verdict_threshold)

    def to_policy(self) -> GradingPolicy:
        return GradingPolicy(
            body_weight=self.body_weight,
            head_weight=self.head_weight,
            tail_weight=self.tail_weight,
            require_body=self.require_body,
            minimum_part_confidence=self.minimum_part_confidence,
            final_verdict_threshold=float(self.final_verdict_threshold),
            grading_mode=self.grading_mode,
            minimum_regions_observed=self.minimum_regions_observed,
            minimum_original_weight_coverage=self.minimum_original_weight_coverage,
            strict_minimum_regions_observed=self.strict_minimum_regions_observed,
            strict_minimum_original_weight_coverage=self.strict_minimum_original_weight_coverage,
            minimum_grade_margin=self.minimum_grade_margin,
            rejected_override_threshold=self.rejected_override_threshold,
            maximum_grade_stddev=self.maximum_grade_stddev,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "config_version": self.config_version,
            "part_weights": {region: self.weight(region) for region in PART_NAMES},
            "require_body": self.require_body,
            "minimum_part_confidence": self.minimum_part_confidence,
            "minimum_final_score": self.minimum_final_score,
            "deprecated_minimum_final_score_used": self.minimum_final_score is not None,
            "final_verdict_threshold": self.final_verdict_threshold,
            "active_final_verdict_threshold": self.active_final_threshold(),
            "grading_mode": self.grading_mode,
            "minimum_regions_observed": self.active_minimum_regions(),
            "minimum_original_weight_coverage": self.active_minimum_coverage(),
            "strict_minimum_regions_observed": self.strict_minimum_regions_observed,
            "strict_minimum_original_weight_coverage": self.strict_minimum_original_weight_coverage,
            "minimum_grade_margin": self.minimum_grade_margin,
            "minimum_track_observations": self.minimum_track_observations,
            "temporal_evidence_limit": self.temporal_evidence_limit,
            "maximum_grade_stddev": self.maximum_grade_stddev,
            "rejected_override_threshold": self.rejected_override_threshold,
            "color_adjustments_enabled": self.color_adjustments_enabled,
            "defect_adjustments_enabled": self.defect_adjustments_enabled,
            "image_diagnostics_enabled": self.image_diagnostics_enabled,
            "frame_quality": {
                "use_frame_quality_filter": self.use_frame_quality_filter,
                "minimum_detection_confidence": self.minimum_detection_confidence,
                "minimum_crop_width": self.minimum_crop_width,
                "minimum_crop_height": self.minimum_crop_height,
                "minimum_crop_area": self.minimum_crop_area,
                "reject_clipped_crops": self.reject_clipped_crops,
                "sharpness_filter_enabled": self.sharpness_filter_enabled,
                "minimum_sharpness": self.minimum_sharpness,
            },
            "best_frame": {
                "detection_weight": self.best_frame_detection_weight,
                "area_weight": self.best_frame_area_weight,
                "sharpness_weight": self.best_frame_sharpness_weight,
                "region_weight": self.best_frame_region_weight,
                "area_reference": self.best_frame_area_reference,
                "sharpness_reference": self.best_frame_sharpness_reference,
                "only_usable": self.best_frame_only_usable,
                "clipped_penalty": self.best_frame_clipped_penalty,
                "save_best_fish_crop": self.save_best_fish_crop,
                "save_annotated_best_fish_crop": self.save_annotated_best_fish_crop,
                "best_crop_directory": self.best_crop_directory,
            },
        }


def load_grading_config(path: Path | None = None) -> GradingConfig:
    config_path = path or project_root() / "configs" / "grading_engine.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"Grading configuration is missing or empty: {config_path}")
    try:
        import yaml
    except ImportError as exc:  # PyYAML is already a project dependency via model tooling.
        raise RuntimeError("PyYAML is required to load nested grading configuration.") from exc
    with config_path.open("r", encoding="utf-8") as handle:
        values = yaml.safe_load(handle)
    if not values:
        raise FileNotFoundError(f"Grading configuration is missing or empty: {config_path}")
    if not isinstance(values, Mapping):
        raise ValueError(f"Grading configuration must be a mapping: {config_path}")
    return GradingConfig.from_mapping(values)


@dataclass(frozen=True)
class FrameEvidence:
    """Non-duplicated actual Model 2 evidence retained from one fish crop."""

    part_scores: dict[str, dict[str, float]]
    presence_confidence: dict[str, float]
    colors: dict[str, dict[str, object]]
    frame_id: int | str | None = None
    frame_quality: dict[str, object] = field(default_factory=dict)
    candidate_index: int = 0


@dataclass
class _TrackEvidence:
    usable_frames: deque[FrameEvidence]
    partial_frames: deque[FrameEvidence] = field(default_factory=deque)
    candidate_frame_count: int = 0
    rejected_reason_counts: Counter[str] = field(default_factory=Counter)
    latest_frame_quality: dict[str, object] = field(default_factory=dict)
    best_frame: dict[str, object] | None = None
    parent_uncertain: bool = False
    association_ambiguous: bool = False
    out_of_frame: bool = False
    # Set after a real Model 2 attempt. Until then a no-evidence verdict can
    # distinguish an unavailable detector from an available detector that saw
    # no reliable part boxes.
    model2_available: bool = False
    quality_usable_count: int = 0
    historical_uncertainty_counts: Counter[str] = field(default_factory=Counter)
    latest_numeric_frame_id: int | None = None
    recent_frame_ids: deque[str] = field(default_factory=deque)
    duplicate_frame_count: int = 0
    latest_body_width: dict[str, object] = field(default_factory=dict)
    latest_diagnostic_frame: FrameEvidence | None = None


@dataclass(frozen=True)
class FishVerdict:
    """Serializable, reproducible weighted-grade result for one Model 1 ID."""

    fish_id: int
    provisional_grade: str | None
    provisional_score: float | None
    second_grade: str | None
    second_score: float | None
    grade_margin: float | None
    final_grade: str | None
    final_score: float | None
    weighted_scores: dict[str, float]
    part_results: dict[str, dict[str, object]]
    observed_regions: tuple[str, ...]
    original_weight_coverage: float
    effective_weights: dict[str, float]
    evidence_completeness: str
    observation_count: int
    candidate_frame_count: int
    verdict_status: str
    verdict_reason_code: str
    reason_codes: tuple[str, ...]
    verdict_reason_text: str
    temporal_stability: dict[str, object]
    frame_quality: dict[str, object]
    best_frame: dict[str, object] | None
    adjustments: tuple[dict[str, object], ...]
    override: dict[str, object] | None
    color: dict[str, dict[str, object]]
    supporting_image_measurements: dict[str, object]
    explanation: tuple[str, ...]
    grading_config: dict[str, object]
    body_width: dict[str, object] = field(default_factory=dict)
    geometric_support: dict[str, object] = field(default_factory=dict)
    feature_fusion: dict[str, object] = field(default_factory=dict)
    anatomical_verification: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        tail = self.part_results.get("Tail", {})
        tail_status = "evaluated" if tail.get("present") else tail.get("status", "unavailable")
        if tail_status not in {"evaluated", "not_detected", "below_threshold"}:
            tail_status = "unavailable"
        if self.grading_config.get("grading_mode") == "tail_optional_v1":
            if {"Body", "Head"}.issubset(self.observed_regions):
                weighting_method = "three_part" if tail_status == "evaluated" else "head_body_only"
            else:
                weighting_method = "incomplete"
        else:
            weighting_method = "fixed_original"
        return {
            "fish_id": self.fish_id,
            "provisional_grade": self.provisional_grade,
            "provisional_score": self.provisional_score,
            "best_evidence_class": self.geometric_support.get("original_provisional_grade", self.provisional_grade),
            "best_evidence_score": self.geometric_support.get("original_provisional_support", self.provisional_score),
            "top_grade": self.provisional_grade,
            "top_support": self.provisional_score,
            "second_grade": self.second_grade,
            "second_support": self.second_score,
            "grade_margin": self.grade_margin,
            "final_grade": self.final_grade or "Ungraded",
            "final_score": self.final_score,
            "final_support": self.final_score,
            "weighted_scores": dict(self.weighted_scores),
            "part_results": {region: dict(result) for region, result in self.part_results.items()},
            "observed_regions": list(self.observed_regions),
            "original_weight_coverage": self.original_weight_coverage,
            "coverage_percentage": self.original_weight_coverage * 100,
            "effective_weights": dict(self.effective_weights),
            "weights_used": dict(self.effective_weights),
            "weighting_method": weighting_method,
            "tail_status": tail_status,
            "evidence_completeness": self.evidence_completeness,
            "observation_count": self.observation_count,
            "candidate_frame_count": self.candidate_frame_count,
            "model2_available": self.frame_quality.get("model2_available", True),
            "aggregation_method": "highest Model 2 confidence per region/grade per usable frame; arithmetic mean over observed frames",
            "verdict_status": self.verdict_status,
            "verdict_reason_code": self.verdict_reason_code,
            "reason_codes": list(self.reason_codes),
            "verdict_reason_text": self.verdict_reason_text,
            "temporal_stability": dict(self.temporal_stability),
            "frame_quality": dict(self.frame_quality),
            "best_frame": dict(self.best_frame) if self.best_frame else None,
            "adjustments": [dict(item) for item in self.adjustments],
            "override": dict(self.override) if self.override else None,
            "color": {region: dict(values) for region, values in self.color.items()},
            "supporting_image_measurements": dict(self.supporting_image_measurements),
            "explanation": list(self.explanation),
            "grading_config": dict(self.grading_config),
            "body_width": dict(self.body_width),
            "geometric_support": dict(self.geometric_support),
            "feature_fusion": deepcopy(self.feature_fusion),
            "anatomical_verification": deepcopy(self.anatomical_verification),
        }


def _measurement_payload(
    image_bgr: np.ndarray,
    bbox: tuple[float, float, float, float] | None,
    scope: str,
    *,
    mask: np.ndarray | None = None,
    feature_context: RuntimeFeatureContext | None = None,
) -> dict[str, object]:
    """Return measured HSV values without turning them into quality labels."""

    if not isinstance(image_bgr, np.ndarray) or image_bgr.ndim != 3 or image_bgr.shape[2] != 3 or image_bgr.size == 0:
        return {"status": "unavailable", "source": scope, "message": "Invalid or empty three-channel image crop"}
    height, width = image_bgr.shape[:2]
    bounded = clamp_bbox(bbox, width, height) if bbox is not None else (0.0, 0.0, float(width), float(height))
    if bounded is None:
        return {"status": "unavailable", "source": scope}
    left, top, right, bottom = (int(math.floor(bounded[0])), int(math.floor(bounded[1])), int(math.ceil(bounded[2])), int(math.ceil(bounded[3])))
    region = image_bgr[top:bottom, left:right]
    if region.size == 0:
        return {"status": "unavailable", "source": scope}
    # Both supplied checkpoints are detection-only. A rectangular Model 1/2
    # ROI is the only real support available; it is labeled as such so it is
    # never mistaken for a fish or part segmentation mask.
    rgb = region[..., ::-1]
    try:
        region_mask = mask[top:bottom, left:right] if mask is not None and mask.shape == image_bgr.shape[:2] else None
        if feature_context is not None:
            features = feature_context.color_summary((left, top, right, bottom), region_mask)
        else:
            features = extract_color_features(
                rgb, region_mask if region_mask is not None else np.ones(region.shape[:2], dtype=bool),
                ColorSettings(), summary_only=True,
            )
    except Exception as exc:
        return {"status": "unavailable", "source": scope, "message": str(exc)}
    keys = {
        "mean_hue_deg": "circular_mean_hue_deg",
        "median_hue_deg": "median_hue_deg",
        "mean_saturation": "mean_saturation",
        "median_saturation": "median_saturation",
        "mean_value": "mean_value",
        "median_value": "median_value",
        "yellow_ratio_proxy": "yellow_ratio_proxy",
        "brown_ratio_proxy": "brown_ratio_proxy",
        "dark_patch_ratio_proxy": "dark_patch_ratio_proxy",
        "discoloration_coverage_proxy": "discoloration_coverage_proxy",
        "specular_ratio_proxy": "specular_ratio_proxy",
    }
    payload: dict[str, object] = {"status": "measured", "source": scope, "roi_bbox": [left, top, right, bottom],
        "foreground_only": region_mask is not None,
        "foreground_pixel_count": int(region_mask.sum()) if region_mask is not None else int(region.shape[0] * region.shape[1])}
    for output, source in keys.items():
        payload[output] = _finite(features.get(source))
    payload["grade_adjustment"] = 0.0
    payload["grade_adjustment_reason"] = "No validated HSV grading rule is active."
    return payload


def _texture_payload(
    image_bgr: np.ndarray, mask: np.ndarray | None, metadata: Mapping[str, object] | None = None,
    *, feature_context: RuntimeFeatureContext | None = None,
) -> dict[str, object]:
    if mask is None or mask.shape != image_bgr.shape[:2] or not bool(mask.any()):
        return {"status": "unavailable", "missing_value_reason": "no_validated_fish_mask_in_runtime"}
    try:
        values = feature_context.texture_summary(mask) if feature_context is not None else extract_texture_features(image_bgr[..., ::-1], mask, TextureSettings())
    except Exception as exc:
        return {"status": "unavailable", "missing_value_reason": str(exc)}
    payload = {
        "status": "measured",
        "source": "runtime foreground mask checked for feature extraction",
        "mask_metadata": dict(metadata or {}),
        "measurement_validated": bool(metadata and metadata.get("measurement_validated") is True
                                      and metadata.get("ownership_validated") is True
                                      and metadata.get("validation_provenance")),
        "mask_validated_for_cracks": False,
        "values": values,
    }
    sampling = metadata.get("sampling", {}) if isinstance(metadata, Mapping) else {}
    estimated = isinstance(sampling, Mapping) and sampling.get("estimated") is True
    if estimated:
        payload["foreground_estimated"] = True
        payload["reliability"] = "Estimated foreground support"
    if isinstance(metadata, Mapping) and metadata.get("parent_isolation_reliable") is False:
        payload["reliability"] = "Unreliable parent isolation"
        payload["parent_isolation_reasons"] = list(metadata.get("parent_isolation_reasons") or [])
    return payload


def calculate_part_scores(parts: Iterable[PartDetection]) -> tuple[dict[str, dict[str, float]], dict[str, float], dict[str, PartDetection]]:
    """Keep the strongest actual detection for each region/grade in a frame.

    Duplicate Model 2 boxes are not summed. The strongest regional box is used
    only for descriptive colour measurement, never as a fabricated mask.
    """

    scores = {region: _empty_scores() for region in PART_NAMES}
    presence = {region: 0.0 for region in PART_NAMES}
    strongest_part: dict[str, PartDetection] = {}
    for part in parts:
        if part.region not in scores or part.grade not in GRADE_NAMES:
            continue
        scores[part.region][part.grade] = max(scores[part.region][part.grade], float(part.confidence))
        presence[part.region] = max(presence[part.region], float(part.confidence))
        previous = strongest_part.get(part.region)
        if previous is None or part.confidence > previous.confidence:
            strongest_part[part.region] = part
    return scores, presence, strongest_part


class WeightedGradingEngine:
    """Track-aware part fusion with explicit evidence-acceptance gates."""

    def __init__(self, config: GradingConfig | None = None, *, body_width_config: BodyWidthConfig | None = None,
                 structural_config: StructuralFusionConfig | None = None,
                 fusion_config: DecisionFusionConfig | None = None, fusion_calibration: Mapping | None = None,
                 body_feature_enabled: bool | None = None, body_feature_artifact: Mapping | None = None,
                 color_config=None, supporting_fusion_config=None) -> None:
        self.config = config or load_grading_config()
        self.body_width_config = body_width_config or load_body_width_config()
        self.structural_config = structural_config or load_structural_fusion_config()
        self.fusion_config = fusion_config or load_decision_fusion_config()
        self.fusion_calibration, self.fusion_calibration_error = (
            (deepcopy(fusion_calibration), None) if fusion_calibration is not None else load_calibration(self.fusion_config)
        )
        self._fusion_calibration_sha256 = fingerprint(self.fusion_calibration) if self.fusion_calibration else None
        self.body_feature_artifact,self.body_feature_sha256,self.body_feature_error=load_body_scoring_artifact()
        if body_feature_artifact is not None:
            self.body_feature_artifact=deepcopy(dict(body_feature_artifact));self.body_feature_sha256=fingerprint(body_feature_artifact)
            self.body_feature_error=None
        legacy_body_policy = self.config.config_version in {"4.2", "4.3"}
        self.body_feature_enabled = (legacy_body_policy and bool((self.body_feature_artifact or {}).get("enabled"))
                                     if body_feature_enabled is None else bool(body_feature_enabled))
        from src.inference.color_support import load_color_support_config
        self.color_config = color_config or load_color_support_config()
        from src.inference.supporting_feature_fusion import load_supporting_fusion_config
        self.supporting_fusion_config = (supporting_fusion_config if supporting_fusion_config is not None
                                        else load_supporting_fusion_config())
        if (supporting_fusion_config is None and body_feature_enabled is True
                and self.supporting_fusion_config.mode == "assisted"
                and "FISH_FEATURE_FUSION_MODE" not in self.supporting_fusion_config.snapshot()["environment_overrides"]):
            # Explicit legacy Body scoring keeps its original policy when no
            # whole-fish policy was supplied by the caller.
            self.supporting_fusion_config = replace(self.supporting_fusion_config, mode="validated")
        self._tracks: dict[int, _TrackEvidence] = {}
        self.last_hsv_processing_seconds: float | None = None
        self.last_feature_timings: dict[str, object] = {}
        self.last_evaluation_seconds: float | None = None

    def configuration_snapshot(self, *, body_feature_enabled: bool | None = None) -> dict[str, object]:
        use_body = self.body_feature_enabled if body_feature_enabled is None else body_feature_enabled
        snapshot = {**self.config.to_dict(), "body_width": self.body_width_config.to_dict(),
                "experimental_body_features":{"enabled":use_body,"artifact_sha256":self.body_feature_sha256,
                    "artifact":deepcopy(self.body_feature_artifact) if use_body else None,
                    "parameters_sha256":fingerprint(self.body_feature_artifact) if use_body and self.body_feature_artifact else None,
                    "status":"experimental_annotation_trained" if self.body_feature_artifact else "unavailable",
                    "accuracy_improvement_validated":False,"error":self.body_feature_error},
                "structural_features": self.structural_config.to_dict(),
                "decision_fusion": {**self.fusion_config.to_dict(),
                    "calibration_id": self.fusion_calibration.get("calibration_id") if self.fusion_calibration else None,
                    "calibration_sha256": self._fusion_calibration_sha256,
                    "calibration_status": self.fusion_calibration_error or "Loaded; each fish still requires validation"}}
        snapshot["supporting_features"] = self.supporting_fusion_config.snapshot()
        if self.color_config.enabled or self.color_config.calibration_validated:
            snapshot["color_support"] = self.color_config.to_dict()
        return snapshot

    def reset(self) -> None:
        self._tracks.clear()

    def discard_except(self, active_track_ids: set[int]) -> None:
        self._tracks = {track_id: values for track_id, values in self._tracks.items() if track_id in active_track_ids}

    def set_best_frame(self, fish_id: int, best_frame: Mapping[str, object] | None) -> None:
        """Attach representative-frame metadata selected outside the grade math."""

        if fish_id in self._tracks:
            self._tracks[fish_id].best_frame = dict(best_frame) if best_frame else None

    def best_frame(self, fish_id: int) -> dict[str, object] | None:
        record = self._tracks.get(fish_id)
        return dict(record.best_frame) if record and record.best_frame else None

    @timed("policy_inputs")
    def _frame_evidence(
        self,
        crop_bgr: np.ndarray,
        parts: Iterable[PartDetection],
        *,
        frame_id: int | str | None,
        frame_quality: Mapping[str, object] | None,
        fish_mask: np.ndarray | None = None,
        texture_mask: np.ndarray | None = None,
        texture_mask_metadata: Mapping[str, object] | None = None,
        color_region_masks: Mapping[str, np.ndarray] | None = None,
    ) -> FrameEvidence:
        scores, presence, strongest = calculate_part_scores(parts)
        color_seconds = texture_seconds = 0.0
        feature_context = None
        color_metadata = dict((texture_mask_metadata or {}).get("color_mask_metadata") or {})
        require_color_mask = (texture_mask_metadata or {}).get("color_mask_required") is True
        defer_diagnostics = (frame_quality or {}).get("optional_measurements_deferred") is True
        shared = (frame_quality or {}).get("scoped_pixel_diagnostics")
        if shared and self.config.image_diagnostics_enabled:
            colors = {region:{"status":"unavailable","source":"See scoped owned-pixel measurements; rectangular anatomical diagnostics superseded.","grade_adjustment":0.} for region in PART_NAMES}
            colors["Whole Fish"] = {"status":"measured","source":"Visible exclusively owned fish surface", "scope":"visible_owned_surface",
                                    "grade_adjustment":0.,**shared["color"],"texture":{"status":"measured","values":shared["texture"],"mask_metadata":dict(texture_mask_metadata or {})}}
        elif self.config.image_diagnostics_enabled and not defer_diagnostics and not (require_color_mask and fish_mask is None):
            color_started = perf_counter()
            try:
                feature_context = RuntimeFeatureContext(crop_bgr[..., ::-1])
            except Exception:
                # Existing payload validation still reports an unavailable
                # diagnostic without suppressing the model-backed grade.
                feature_context = None
            whole_fish = _measurement_payload(
                crop_bgr, None,
                "Model 1 fish crop with feature-checked runtime foreground mask"
                if fish_mask is not None else "Model 1 rectangular fish ROI; foreground isolation not validated",
                mask=fish_mask,
                feature_context=feature_context,
            )
            colors = {"Whole Fish": whole_fish}
            for region in PART_NAMES:
                selected = strongest.get(region)
                region_pixels = (color_region_masks or {}).get(region)
                region_validated = False
                if isinstance(region_pixels, np.ndarray) and fish_mask is not None and region_pixels.shape == fish_mask.shape:
                    supplied_pixels = np.asarray(region_pixels, dtype=bool)
                    region_pixels = supplied_pixels & np.asarray(fish_mask, dtype=bool)
                    region_validated = (color_metadata.get("body_region_validated") is True if region == "Body" else False)
                    region_validated = region_validated and bool(supplied_pixels.any()) and int(region_pixels.sum()) / max(1, int(supplied_pixels.sum())) >= .95
                else:
                    region_pixels = None
                colors[region] = (
                    _measurement_payload(crop_bgr, None if region_pixels is not None else selected.bbox,
                        "Reviewed Body pixel mask" if region_validated else "Owned fish-mask pixels inside assigned Model 2 region ROI" if fish_mask is not None else "Model 2 part-detection bounding box; no segmentation mask",
                        mask=region_pixels if region_pixels is not None else fish_mask, feature_context=feature_context)
                    if selected is not None
                    else {"status": "unavailable", "source": "No Model 2 part detection in this frame", "grade_adjustment": 0.0}
                )
                colors[region]["part_region_validated"] = region_validated
            if require_color_mask:
                if fish_mask is None:
                    colors = {region: {"status": "unavailable", "source": "Fish-owned MobileSAM pixels unavailable",
                        "message": color_metadata.get("reason", "individual_mask_unavailable"),
                        "grade_adjustment": 0.0} for region in (*PART_NAMES, "Whole Fish")}
                    whole_fish = colors["Whole Fish"]
                for reading in colors.values():
                    reading.update(mask_metadata=dict(color_metadata), measurement_validated=color_metadata.get("measurement_validated") is True,
                        ownership_validated=color_metadata.get("ownership_validated") is True,
                        validation_provenance=color_metadata.get("validation_provenance"),
                        mask_scope=color_metadata.get("feature_scope"),
                        roi_is_anatomical_segmentation=reading.get("part_region_validated") is True)
            if feature_context is not None:
                feature_context.release_color_maps()
            color_seconds = perf_counter() - color_started
            texture_started = perf_counter()
            whole_fish["texture"] = _texture_payload(
                crop_bgr, fish_mask if fish_mask is not None else texture_mask, texture_mask_metadata,
                feature_context=feature_context,
            )
            texture_seconds = perf_counter() - texture_started
        else:
            reason = ("realtime_profile_optional_measurements_deferred" if defer_diagnostics else
                      color_metadata.get("reason", "individual_mask_unavailable") if require_color_mask else "diagnostics_disabled")
            source = ("Live diagnostics deferred" if defer_diagnostics else
                      "Fish-owned MobileSAM pixels unavailable" if require_color_mask else "Image diagnostics disabled")
            colors = {region: {"status": "unavailable", "source": source, "message": reason,
                "grade_adjustment": 0.0} for region in (*PART_NAMES, "Whole Fish")}
        self.last_hsv_processing_seconds = color_seconds
        self.last_feature_timings = {
            "color_processing_seconds": color_seconds,
            "texture_processing_seconds": texture_seconds,
            "feature_processing_seconds": color_seconds + texture_seconds,
            "context": feature_context.diagnostics() if feature_context is not None else {},
        }
        quality = dict(frame_quality or {})
        quality["frame_id"] = frame_id
        anatomical_records = quality.get("anatomical_evidence", [])
        anatomical_records = list(anatomical_records) if isinstance(anatomical_records, (list, tuple)) else []
        head_integrity = quality.get("head_integrity_evidence")
        if isinstance(head_integrity, Mapping):
            anatomical_records.append({"source": "expert_review", **head_integrity, "region": "Head"})
        quality["anatomical_verification"] = verify_anatomy(
            presence, threshold=self.config.minimum_part_confidence,
            fish_id=quality.get("fusion_fish_id"), frame_id=frame_id, source=quality.get("source_context"),
            geometry=quality.get("anatomical_geometry"), evidence=anatomical_records,
            frame_quality=quality, model2_available=quality.get("model2_available", True),
        )
        fusion_started = perf_counter()
        core_only = (defer_diagnostics and quality.get("assisted_supporting_fusion") is True
                     and not self.fusion_calibration and self.supporting_fusion_config.mode == 'assisted'
                     and not self.color_config.enabled and not self.structural_config.enabled)
        if core_only:
            quality.setdefault("fusion_measurements", {})
        if "fusion_measurements" not in quality:
            quality["fusion_measurements"] = extract_fusion_measurements(
                crop_bgr[..., ::-1], fish_mask if fish_mask is not None else texture_mask,
                fish_id=quality.get("fusion_fish_id"), frame_id=frame_id,
                source=quality.get("source_context"), geometry=quality.get("fusion_geometry"),
                validation=quality.get("fusion_validation"), mask_metadata=texture_mask_metadata,
                texture_values=colors["Whole Fish"].get("texture", {}).get("values"),
            )
        fusion_seconds = perf_counter() - fusion_started
        self.last_feature_timings["fusion_measurement_seconds"] = fusion_seconds
        self.last_feature_timings["feature_processing_seconds"] += fusion_seconds
        body_started = perf_counter()
        body_part = strongest.get("Body")
        body_mask = fish_mask if fish_mask is not None else texture_mask
        body_metadata = dict(texture_mask_metadata or {})
        body_metadata.update(fish_id=quality.get("fusion_fish_id"), frame_id=frame_id,
                             coordinate_space="crop_local_native_pixels")
        if (body_part is None or body_part.confidence < self.config.minimum_part_confidence
                or str(quality.get("association_status", "")).lower() == "ambiguous"
                or quality.get("parent_usable") is False
                or quality.get("evidence_identity_mismatch") is True
                or body_metadata.get("parent_isolation_reliable") is False
                or body_metadata.get("ownership_ambiguous") is True):
            body_part = None
        try:
            quality["body_feature_evidence"] = (
                {"status": "unavailable", "reason": "legacy_body_diagnostics_deferred", "used_for_grading": False}
                if core_only else measure_associated_body(
                    crop_bgr[..., ::-1], body_mask, body_part, metadata=body_metadata))
        except Exception as error:
            # A diagnostic backend failure must not suppress Model 2 grading.
            quality["body_feature_evidence"] = {"status": "unavailable", "used_for_grading": False,
                "reason": "body_diagnostic_extraction_failed", "error_type": type(error).__name__}
        body_seconds = perf_counter() - body_started
        self.last_feature_timings["body_measurement_seconds"] = body_seconds
        self.last_feature_timings["feature_processing_seconds"] += body_seconds
        return FrameEvidence(scores, presence, colors, frame_id=frame_id, frame_quality=quality)

    def _is_evidence_bearing(self, frame: FrameEvidence) -> bool:
        """Require the active policy's regional gates in each accepted frame."""
        observed = {region for region in PART_NAMES if frame.presence_confidence[region] > 0 and frame.presence_confidence[region] >= self.config.minimum_part_confidence}
        required = set(self.config.to_policy().required_regions())
        return (
            required.issubset(observed)
            and (self.config.grading_mode != "two_part_v1" or bool({"Head", "Tail"} & observed))
            and len(observed) >= self.config.active_minimum_regions()
            and sum(self.config.weight(region) for region in observed) >= self.config.active_minimum_coverage()
        )

    @staticmethod
    def _aggregate_color(observations: Iterable[dict[str, object]]) -> dict[str, object]:
        values = list(observations)
        measured = [item for item in values if item.get("status") == "measured"]
        if not measured:
            return {"status": "unavailable", "observations": 0, "grade_adjustment": 0.0, "reason": str(values[-1].get("message") or values[-1].get("source") or "No eligible frame") if values else "No eligible frame"}
        result: dict[str, object] = {
            "status": "measured",
            "observations": len(measured),
            "source": str(measured[-1].get("source", "Measured ROI")),
            "grade_adjustment": 0.0,
            "grade_adjustment_reason": "No validated HSV grading rule is active.",
        }
        for key in ("foreground_only", "foreground_pixel_count", "measurement_validated", "ownership_validated",
                    "validation_provenance", "mask_scope", "mask_metadata", "roi_is_anatomical_segmentation", "part_region_validated"):
            if key in measured[-1]:
                result[key] = measured[-1][key]
        # A reviewed latest frame cannot approve earlier unreviewed pixels that
        # also contributed to this temporal summary. Source-bound grading may
        # consume the mean only when all contributing evidence is approved for
        # the same native source pixels.
        for key in ("foreground_only", "measurement_validated", "ownership_validated", "part_region_validated"):
            if any(key in item for item in measured):
                result[key] = all(item.get(key) is True for item in measured)
        if len(measured) > 1 and any(item.get("measurement_validated") is True for item in measured):
            source_keys = [(item.get("mask_metadata") or {}).get("source_id") for item in measured]
            pixel_keys = [(item.get("mask_metadata") or {}).get("frame_pixels_sha256") for item in measured]
            if (not all(source_keys) or not all(pixel_keys)
                    or len(set(source_keys)) != 1 or len(set(pixel_keys)) != 1):
                result["measurement_validated"] = False
                result["measurement_validation_reason"] = "temporal_color_source_pixels_mismatch"
        for key in ("mean_hue_deg", "median_hue_deg", "mean_saturation", "median_saturation", "mean_value", "median_value", "yellow_ratio_proxy", "brown_ratio_proxy", "dark_patch_ratio_proxy", "discoloration_coverage_proxy", "specular_ratio_proxy"):
            result[key] = _safe_mean(item.get(key) for item in measured)
        hues = [_finite(item.get("mean_hue_deg")) for item in measured]
        hues = [value for value in hues if value is not None]
        if hues:
            angles = np.deg2rad(hues)
            sine, cosine = float(np.sin(angles).sum()), float(np.cos(angles).sum())
            result["mean_hue_deg"] = (math.degrees(math.atan2(sine, cosine)) % 360
                                      if math.hypot(sine, cosine) > 1e-12 else None)
        return result

    @staticmethod
    def _region_status(
        region: str,
        *,
        available: set[str],
        raw_presence: float,
        usable_count: int,
        candidate_count: int,
        rejected_reasons: Mapping[str, int],
        temporal_ready: bool,
    ) -> str:
        if region in available:
            return "observed"
        if raw_presence > 0:
            return "below_threshold"
        if usable_count == 0 and rejected_reasons.get("frame_clipped", 0):
            return "frame_clipped"
        if candidate_count > 0 and not temporal_ready:
            return "insufficient_frames"
        if usable_count > 0:
            return "not_detected"
        return "unknown"

    def _policy_reason_text(
        self,
        reason_codes: tuple[str, ...],
        support: float | None,
        margin: float | None,
        override: Mapping[str, object] | None = None,
    ) -> str:
        """Human-readable context; structured codes remain the authority."""

        messages = {
            UG_PARENT_UNCERTAIN: "The Model 1 parent-fish evidence is uncertain, so no verdict was issued.",
            "UG_ANATOMY_UNCERTAIN": "Secondary verification cannot confidently determine whether the undetected Head or Body exists.",
            UG_ASSOCIATION_AMBIGUOUS: "Model 2 part-to-parent association is ambiguous, so no verdict was issued.",
            UG_MISSING_PART_EVIDENCE: "Required " + " and ".join(self.config.to_policy().required_regions()) + " evidence was not reliably observed; this is not a physical missing-part claim.",
            UG_MODEL2_UNAVAILABLE: "Model 2 produced no reliable Head, Body, or Tail evidence.",
            UG_OUT_OF_FRAME: "Required anatomical evidence is unavailable and the original image boundary was flagged.",
            UG_FRAME_QUALITY: "No candidate crop passed the configured frame-quality gate.",
            UG_INSUFFICIENT_REGIONS: f"Fewer than {self.config.active_minimum_regions()} reliable regions were observed.",
            UG_TWO_PART_EVIDENCE: "The experimental two-part policy also requires reliable Head or Tail evidence.",
            UG_INSUFFICIENT_COVERAGE: (
                f"Reliable original anatomy-weight coverage was below {self.config.active_minimum_coverage() * 100:.2f}%.") ,
            UG_TEMPORAL_EVIDENCE: f"At least {self.config.minimum_track_observations} distinct evidence-bearing tracked observations are required.",
            UG_LOW_GRADE_SUPPORT: (
                f"Highest weighted grade support was {(support or 0.0) * 100:.2f}%, below the "
                f"{self.config.active_final_threshold() * 100:.2f}% final verdict threshold."),
            UG_LOW_MARGIN: (
                "Top grades have equal support; no unique winning grade is available."
                if margin is not None and math.isclose(margin, 0., rel_tol=0., abs_tol=1e-12) else
                f"Top-versus-second grade margin was {(margin or 0.0) * 100:.2f}%, below the "
                f"{self.config.minimum_grade_margin * 100:.2f}% configured minimum."),
        }
        if reason_codes == ("GR_CONFIDENT",):
            return f"The top weighted grade passed all evidence gates with {(support or 0.0) * 100:.2f}% support."
        if reason_codes == ("RJ_GRADE_EVIDENCE",):
            if override:
                return (f"Configured Model 2 Rejected_{override['region']} override applied at "
                        f"{float(override['confidence']) * 100:.2f}% part support. "
                        f"Weighted Rejected support is {(support or 0.0) * 100:.2f}%.")
            return f"Rejected won the same weighted Model 2 evidence policy with {(support or 0.0) * 100:.2f}% support."
        return " ".join(messages.get(code, code) for code in reason_codes)

    def _aggregate(
        self,
        fish_id: int,
        evidence: list[FrameEvidence],
        *,
        temporal_ready: bool,
        candidate_frame_count: int,
        rejected_reason_counts: Mapping[str, int],
        latest_frame_quality: Mapping[str, object] | None,
        best_frame: Mapping[str, object] | None,
        parent_usable: bool = True,
        association_status: str | None = None,
        out_of_frame: bool = False,
        model2_available: bool = True,
        quality_usable_count: int | None = None,
        historical_uncertainty_counts: Mapping[str, int] | None = None,
        duplicate_frame_count: int = 0,
        evidence_bearing_frame_count: int | None = None,
        body_width: Mapping[str, object] | None = None,
        fish_mask: np.ndarray | None = None,
        diagnostic_frame: FrameEvidence | None = None,
        pooled_regions: set[str] | None = None,
    ) -> FishVerdict:
        usable_count = len(evidence)
        quality_count = usable_count if quality_usable_count is None else quality_usable_count
        evidence_count = usable_count if evidence_bearing_frame_count is None else evidence_bearing_frame_count
        aggregate_scores = {region: _empty_scores() for region in PART_NAMES}
        presence = {region: 0.0 for region in PART_NAMES}
        region_frames_by_name: dict[str, list[FrameEvidence]] = {}
        colors: dict[str, dict[str, object]] = {}
        # Descriptive pixels remain available when a real frame fails the
        # grading evidence gates. Reuse its already extracted diagnostics.
        diagnostic_evidence = evidence or ([diagnostic_frame] if diagnostic_frame is not None else [])
        for region in PART_NAMES:
            region_frames = [frame for frame in evidence if frame.presence_confidence[region] > 0
                             and frame.presence_confidence[region] >= self.config.minimum_part_confidence
                             and (pooled_regions is None or region in pooled_regions)]
            region_frames_by_name[region] = region_frames
            if region_frames:
                presence[region] = _safe_mean(frame.presence_confidence[region] for frame in region_frames) or 0.0
                for grade in GRADE_NAMES:
                    aggregate_scores[region][grade] = _safe_mean(frame.part_scores[region][grade] for frame in region_frames) or 0.0
            colors[region] = self._aggregate_color(frame.colors[region] for frame in diagnostic_evidence)
        colors["Whole Fish"] = self._aggregate_color(frame.colors["Whole Fish"] for frame in diagnostic_evidence)
        measurements: dict[str, object] = {}
        for region in (*PART_NAMES, "Whole Fish"):
            color = colors[region]
            measured_frames = [frame for frame in diagnostic_evidence if frame.colors[region].get("status") == "measured"]
            missing_reason = None if measured_frames else ("diagnostics_disabled" if not self.config.image_diagnostics_enabled else color.get("reason", "no_eligible_measurement"))
            values = {key: color.get(key) for key in ("mean_hue_deg", "median_hue_deg", "mean_saturation", "median_saturation", "mean_value", "median_value", "yellow_ratio_proxy", "brown_ratio_proxy", "dark_patch_ratio_proxy", "discoloration_coverage_proxy", "specular_ratio_proxy")}
            measurements[region] = {
                "status": color.get("status"),
                "measurement_source": color.get("source") if measured_frames else None,
                "missing_value_reason": missing_reason,
                "missing_values": {key: ("hue_undefined_for_achromatic_pixels" if key == "mean_hue_deg" and color.get("mean_saturation") == 0 else "undefined_or_not_measured") for key, value in values.items() if value is None},
                "frame_rois": [{"frame_id": frame.frame_id, "frame_id_missing_reason": "caller_did_not_supply_frame_id" if frame.frame_id is None else None, "crop_local_bbox": frame.colors[region].get("roi_bbox")} for frame in measured_frames],
                "values": values,
            }
        supporting = {
            "fish_id": fish_id,
            "algorithm_version": "fish_owned_mask_rgb_hsv_lab_v2" if colors["Whole Fish"].get("foreground_only") else "rectangular_rgb_hsv_lab_proxies_v1",
            "used_for_final_grade": False,
            "enabled": self.config.image_diagnostics_enabled,
            "aggregation": "arithmetic mean over measured evidence-bearing frames; still images use one frame" if evidence else "latest candidate-frame diagnostics only; excluded from grading evidence",
            "diagnostic_only_fallback": not bool(evidence) and bool(diagnostic_evidence),
            "regions": measurements,
            "texture": diagnostic_evidence[-1].colors["Whole Fish"].get(
                "texture", {"status": "unavailable", "missing_value_reason": "no_validated_fish_mask_in_runtime"}
            ) if diagnostic_evidence else {"status": "unavailable", "missing_value_reason": "no_validated_fish_mask_in_runtime"},
        }

        latest_quality = dict(latest_frame_quality or {})
        assisted_handoff = (self.supporting_fusion_config.mode == "assisted"
                            and latest_quality.get("assisted_supporting_fusion") is True)
        use_supporting_families = bool(self.supporting_fusion_config.scoring_families) and (
            self.supporting_fusion_config.mode != "assisted" or assisted_handoff)
        latest_reasons = latest_quality.get("reasons", ())
        current_rejected_reasons = Counter(
            str(reason).lower() for reason in latest_reasons
        ) if not latest_quality.get("usable", True) and isinstance(latest_reasons, (list, tuple, set)) else Counter()
        parent_frame_clipped, parent_crop_clipped = _clipping_state(latest_quality)
        inferred_out_of_frame = out_of_frame or parent_frame_clipped
        # Retain the original Model 2 weighted classification. The old Body
        # redistribution is available only for explicitly versioned replay.
        raw_scores = {region: dict(scores) for region, scores in aggregate_scores.items()}
        width = dict(body_width or analyze_body_width(None, (), config=self.body_width_config))
        legacy_width = self.body_width_config.scoring_method == "body_component_v1" and not use_supporting_families
        if legacy_width:
            aggregate_scores, width = supplement_body_scores(aggregate_scores, width, config=self.body_width_config)
        else:
            width.update(score_applied=False, score_contributed=False, applied_body_score_shift=0.0)
        policy = self.config.to_policy()
        policy_input = FishGradingInput(
                part_scores=aggregate_scores,
                presence_confidence=presence,
                observation_count=usable_count,
                temporal_ready=temporal_ready,
                parent_usable=parent_usable,
                association_status=association_status,
                model2_available=model2_available,
                frame_quality_rejected=quality_count == 0 and candidate_frame_count > 0,
                out_of_frame=inferred_out_of_frame,
                independently_present_regions=independently_present_regions(latest_quality.get("anatomical_verification")),
            )
        decision = grade_fish(policy_input, policy)
        anatomical_decision = grade_fish(replace(policy_input, part_scores=raw_scores), policy) if legacy_width else decision
        available = list(decision.observed_regions)
        available_set = set(available)
        original_weight_coverage = decision.evidence_coverage
        # Legacy field names contain the shared policy's effective weights.
        normalized_weights_all = dict(decision.effective_weights)
        effective_weights = dict(decision.effective_weights)
        weighted = dict(decision.weighted_scores)
        provisional = decision.top_grade
        provisional_score = decision.top_support

        def visibility_for(status: str, *, observed: bool) -> str:
            if observed:
                return "PRESENT"
            if parent_frame_clipped:
                return "PARENT_FRAME_CLIPPED"
            if parent_crop_clipped:
                return "PARENT_CROP_CLIPPED"
            if status == "below_threshold":
                return "BELOW_THRESHOLD"
            if status == "not_detected":
                return "NOT_DETECTED"
            return "UNKNOWN"

        part_results: dict[str, dict[str, object]] = {}
        for region in PART_NAMES:
            region_frames = region_frames_by_name[region]
            part_grade = max(GRADE_NAMES, key=lambda grade: (raw_scores[region][grade], -GRADE_NAMES.index(grade))) if region_frames else None
            per_grade_stats = {
                grade: _statistics((frame.part_scores[region][grade] for frame in region_frames), eligible_frames=usable_count)
                for grade in GRADE_NAMES
            }
            top_statistics = dict(per_grade_stats[part_grade]) if part_grade else _statistics((), eligible_frames=usable_count)
            status = self._region_status(
                region,
                available=available_set,
                raw_presence=max((frame.presence_confidence[region] for frame in evidence), default=0.0),
                usable_count=usable_count,
                candidate_count=candidate_frame_count,
                rejected_reasons=current_rejected_reasons,
                temporal_ready=temporal_ready,
            )
            part_results[region] = {
                "present": region in available_set,
                "status": status,
                "observation_status": status,
                "visibility_state": visibility_for(status, observed=region in available_set),
                "presence_confidence": presence[region],
                "grade": part_grade,
                "grade_confidence": raw_scores[region][part_grade] if part_grade else None,
                "grade_evidence": dict(raw_scores[region]),
                "adjusted_grade_evidence": dict(aggregate_scores[region]),
                "weight": self.config.weight(region),
                "original_weight": self.config.weight(region),
                "normalized_weight": normalized_weights_all[region],
                "effective_weight": normalized_weights_all[region],
                "contributions": {grade: aggregate_scores[region][grade] * normalized_weights_all[region] for grade in GRADE_NAMES},
                # Legacy field; this never makes a physical-missing claim.
                "missing_status": "present" if region in available_set else "unknown_not_observed",
                "physical_missing": None,
                "temporal_statistics": {
                    "eligible_frame_count": usable_count,
                    "region_observation_count": len(region_frames),
                    "top_grade": part_grade,
                    "top_grade_statistics": top_statistics,
                    "by_grade": per_grade_stats,
                },
                "color": colors[region],
            }

        winner_stddevs: list[float] = []
        for region in available:
            if part_results[region].get("grade") != provisional:
                continue
            temporal = part_results[region].get("temporal_statistics")
            if not isinstance(temporal, dict):
                continue
            top = temporal.get("top_grade_statistics")
            value = top.get("standard_deviation") if isinstance(top, dict) else None
            if (numeric := _finite(value)) is not None:
                winner_stddevs.append(numeric)
        max_winner_stddev = max(winner_stddevs) if winner_stddevs else None
        temporal_stability: dict[str, object] = {
            "minimum_valid_frames": self.config.minimum_track_observations,
            "candidate_frame_count": candidate_frame_count,
            "usable_frame_count": quality_count,
            "evidence_bearing_frame_count": evidence_count,
            "evidence_window_candidate_limit": self.config.temporal_evidence_limit,
            "historical_uncertainty_counts": dict(historical_uncertainty_counts or {}),
            "duplicate_frame_count": duplicate_frame_count,
            "rejected_frame_count": max(0, candidate_frame_count - quality_count),
            "rejected_reason_counts": dict(rejected_reason_counts),
            "ready": temporal_ready,
            "winning_grade_max_standard_deviation": max_winner_stddev,
            "configured_maximum_grade_stddev": self.config.maximum_grade_stddev,
        }
        frame_quality = {
            "candidate_frame_count": candidate_frame_count,
            "usable_frame_count": quality_count,
            "evidence_bearing_frame_count": evidence_count,
            "rejected_frame_count": max(0, candidate_frame_count - quality_count),
            "rejected_reason_counts": dict(rejected_reason_counts),
            "latest": dict(latest_frame_quality or {}),
            "model2_available": model2_available,
            "parent_usable": parent_usable,
            "association_status": association_status,
            "out_of_frame": inferred_out_of_frame,
        }

        # Runtime aggregation is complete above; the shared pure policy now
        # makes the final decision just as offline replay does.
        if policy.maximum_grade_stddev is not None and max_winner_stddev is not None:
            decision = grade_fish(replace(policy_input, temporal_grade_stddev=max_winner_stddev), policy)
            model2_decision = grade_fish(replace(policy_input, part_scores=raw_scores,
                                               temporal_grade_stddev=max_winner_stddev), policy) if legacy_width else decision
        else:
            model2_decision = anatomical_decision
        baseline_decision = decision
        # Independently reviewed source-bound transfers can resolve a hold
        # before the general mixture. Never apply both to the same evidence.
        allow_reviewed = not use_supporting_families or recoverable_score_hold(decision, policy)
        geometric_support: dict[str, object] = {}
        if not legacy_width:
            decision, width, geometric_support = integrate_geometric_support(
                decision, width, replace(self.body_width_config, scoring_enabled=False)
                if not allow_reviewed else self.body_width_config, policy, part_scores=raw_scores,
            )
        structural_payload = latest_quality.get("structural_evidence")
        structural_source = latest_quality.get("source_context")
        from src.inference.color_support import integrate_color_support
        decision, color_support = integrate_color_support(decision, colors, self.color_config, policy,
            source_context=structural_source, adjustment_enabled=self.config.color_adjustments_enabled
            and allow_reviewed and not geometric_support.get("resolved_score_hold"))
        supporting["color_support"] = color_support
        supporting["used_for_final_grade"] = color_support["contribution_applied"]
        if color_support["contribution_applied"]:
            colors[self.color_config.region]["grade_adjustment"] = color_support["score_shift"]
            colors[self.color_config.region]["grade_adjustment_reason"] = color_support["contribution_reason"]
        current_frame_id = diagnostic_frame.frame_id if diagnostic_frame is not None else None
        decision, structural_support, eligibility = integrate_structural_support(
            decision, structural_payload, self.structural_config, policy,
            fish_id=fish_id, frame_id=current_frame_id, source_context=structural_source,
        )
        latest_feature_usable = (latest_quality.get("usable", True) and diagnostic_frame is not None
                                 and self._is_evidence_bearing(diagnostic_frame))
        measurements_for_fusion = latest_quality.get("fusion_measurements") if latest_feature_usable else {}
        model_context = {"checkpoint_sha256": latest_quality.get("fusion_checkpoint_sha256"),
                         "anatomical_policy_sha256": fingerprint(policy.to_dict())}
        decision, intelligent_fusion = fuse_decision(
            model2_decision, measurements_for_fusion, self.fusion_config, self.fusion_calibration,
            fish_id=fish_id, frame_id=current_frame_id, source=structural_source,
            model_context=model_context, head_evidence=latest_quality.get("head_integrity_evidence"),
            restricted_grades=eligibility["restricted_grades"], fallback=decision,
            calibration_error=self.fusion_calibration_error,
        )
        intelligent_fusion["anatomical_policy"] = policy.to_dict()
        prior_scoring=(intelligent_fusion["mode"]!="model2_only" or bool(geometric_support.get("contribution_applied"))
                       or bool(structural_support.get("score_shift")) or bool(width.get("score_applied")))
        use_body_scoring = self.body_feature_enabled and not assisted_handoff
        body_measurements = latest_quality.get("body_feature_evidence") if latest_feature_usable else {}
        body_measurement_frame_id = current_frame_id
        # Adaptive sampling deliberately leaves stable frames without a mask.
        # Retain an actual observation from this track's active window instead
        # of erasing its feature points. Never project its pixels onto this frame.
        sampling = latest_quality.get("adaptive_segmentation", {})
        if (use_body_scoring and latest_feature_usable and isinstance(body_measurements, Mapping)
                and body_measurements.get("status") == "unavailable"
                and isinstance(sampling, Mapping) and sampling.get("backend") == "geometry_only"
                and sampling.get("last_reason") == "stable_geometry_waiting_for_refresh"):
            for previous in reversed(evidence):
                if previous.frame_id == current_frame_id:
                    continue
                previous_quality = previous.frame_quality
                previous_measurements = previous_quality.get("body_feature_evidence", {})
                previous_sampling = previous_quality.get("adaptive_segmentation", {})
                if (previous_measurements.get("status") == "unavailable"
                        and previous_sampling.get("backend") == "geometry_only"
                        and previous_sampling.get("last_reason") == "stable_geometry_waiting_for_refresh"):
                    continue
                observation = {
                    "schema_version": "body_feature_observation_v1", "fish_id": fish_id,
                    "source_frame_id": previous.frame_id, "observation_frame_id": current_frame_id,
                    "source_candidate_index": previous.candidate_index,
                    "source_context": deepcopy(previous_quality.get("source_context", {})),
                    "measurements": deepcopy(previous_measurements),
                }
                # Source use describes its earlier decision. This copy's
                # contribution flag must describe the decision being made now.
                observation["measurements"]["used_for_grading"] = False
                observation["measurements"].pop("scoring_status", None)
                body_measurements, body_measurement_frame_id = resolve_body_feature_observation(
                    latest_quality, observation, fish_id=fish_id, frame_id=current_frame_id,
                    candidate_frame_count=candidate_frame_count,
                    temporal_evidence_limit=self.config.temporal_evidence_limit,
                )
                if body_measurement_frame_id != current_frame_id:
                    frame_quality["body_feature_scoring_observation"] = observation
                break
        decision,body_scoring=apply_body_features(decision,
            replace(policy_input,part_scores=raw_scores,temporal_grade_stddev=max_winner_stddev),policy,
            body_measurements,self.body_feature_artifact,
            fish_id=fish_id,frame_id=body_measurement_frame_id,enabled=use_body_scoring,
            prior_scoring_applied=prior_scoring,restricted_grades=eligibility["restricted_grades"],
            anatomy=latest_quality.get("anatomical_verification"))
        body_scoring.update(observation_retained=body_measurement_frame_id != current_frame_id,
                            observation_frame_id=current_frame_id)
        if use_body_scoring and not prior_scoring:
            configured_body=(self.body_feature_artifact or {}).get("body_feature_weights",{})
            intelligent_fusion.update(
                configured_weights={"model2":1-policy.body_weight*sum(configured_body.values()),
                                    **{k:policy.body_weight*v for k,v in configured_body.items()}},
                effective_weights=body_scoring["effective_whole_fish_weights"],
                body_feature_scoring=body_scoring,accuracy_improvement_validated=False,
                validation_reasons=body_scoring["exclusion_reasons"],
                unallocated_supporting_weight=policy.body_weight*sum(configured_body.values()))
            values=(body_measurements or {}).get("values",{})
            for family,entry in body_scoring["features"].items():
                keys=(self.body_feature_artifact or {}).get("families",{}).get(family,{}).get("keys",[])
                intelligent_fusion["features"][family].update(
                    eligible=entry["used_for_grading"],used_for_grading=entry["used_for_grading"],
                    calibration_validated=False,extracted=bool(keys) and all(k in values for k in keys),
                    assessment=max(entry["class_support"],key=entry["class_support"].get) if entry["class_support"] else "Excluded from score pool",
                    leading_grades=[],reliability=None,measurement_reliability=None,calibration_reliability=None,
                    effective_weight=entry["effective_whole_fish_weight"],class_support=entry["class_support"],
                    weighted_class_contributions=entry["weighted_class_contributions"],
                    class_support_delta=entry["class_score_change"],reasons=entry["reasons"],
                    measurements={k:values.get(k) for k in keys})
        if body_scoring["used_for_grading"]:
            feature_pool = {g:sum(f["weighted_class_contributions"][g] for f in body_scoring["features"].values()) for g in GRADE_NAMES}
            pool_total = sum(feature_pool.values())
            feature_pool = {g:v/pool_total for g,v in feature_pool.items()}
            part_results["Body"]["adjusted_grade_evidence"]=body_scoring["adjusted_body_scores"]
            part_results["Body"]["contributions"]=dict(decision.contributions["Body"])
            scored_evidence = (frame_quality["body_feature_scoring_observation"]["measurements"]
                               if body_scoring["observation_retained"] else frame_quality["latest"]["body_feature_evidence"])
            scored_evidence["used_for_grading"]=True
            scored_evidence["scoring_status"]="experimental_annotation_trained"
            intelligent_fusion.update(mode="experimental_body_features",decision_state="EXPERIMENTAL_BODY_FEATURES",
                accuracy_improvement_validated=False,final_fused_prediction=decision.final_grade or "Ungraded",
                per_class_combined_support=dict(decision.weighted_scores),changed_prediction=body_scoring["classification_changed"],
                effective_weights=body_scoring["effective_whole_fish_weights"],
                configured_weights={"model2":1-policy.body_weight*.30,**{k:policy.body_weight*v for k,v in self.body_feature_artifact["body_feature_weights"].items()}},
                confidence_kind="experimental_weighted_detector_support_not_probability",decision_confidence=decision.final_support,
                score_interpretation=body_scoring["interpretation"],review_required=decision.final_grade is None,
                final_reason_codes=list(decision.reason_codes),body_feature_scoring=body_scoring,
                feature_only_class_support=feature_pool,feature_only_prediction=max(feature_pool,key=feature_pool.get),
                feature_only_leading_grades=[g for g,v in feature_pool.items() if v==max(feature_pool.values())],
                combined_leading_grades=[g for g,v in decision.weighted_scores.items() if v==decision.top_support],
                validation_reasons=["Experimental annotation-trained Body scoring; held-out whole-fish accuracy improvement is unvalidated"],
                allocated_weights=body_scoring["effective_whole_fish_weights"],
                per_source_class_contributions={"model2":body_scoring["model2_remaining_contributions"],
                    **{k:v["weighted_class_contributions"] for k,v in body_scoring["features"].items()}},
                contribution_target_grade=decision.top_grade,
                unallocated_supporting_weight=max(0.,.30*decision.effective_weights["Body"]-sum(v["effective_whole_fish_weight"] for v in body_scoring["features"].values())))
        if intelligent_fusion["mode"] == "calibrated_fusion":
            # A new 70/30 decision replaces score transfers; applying both would
            # count the same size or crack evidence twice. Eligibility survives.
            geometric_support.update(contribution_applied=False, width_changed_classification=False,
                                     contribution_reason="replaced_by_calibrated_70_30_fusion")
            width.update(score_applied=False, score_contributed=False)
            if structural_support.get("score_shift"):
                structural_support.update(legacy_score_shift_not_applied=structural_support["score_shift"], score_shift=0.)
            structural_support["used_for_grading"] = bool(eligibility["rule_applied"])
            structural_support["changed_classification"] = bool(eligibility["rule_applied"] and decision.final_grade != model2_decision.final_grade)
            structural_support["contribution_reason"] = ("reviewed_eligibility_constraint" if eligibility["rule_applied"]
                                                         else "replaced_by_calibrated_70_30_fusion")
        fusion = feature_fusion_report(model2_decision, geometric_support, structural_support, eligibility, decision)
        fusion["experimental_body_features"]=body_scoring
        fusion["decision_fusion"] = intelligent_fusion
        fusion["contributions_applied"] += [name for name, value in intelligent_fusion["features"].items() if value["used_for_grading"]]
        anatomy = deepcopy(latest_quality.get("anatomical_verification", {}))
        if temporal_ready and parent_usable and association_status is None and model2_available:
            recover_temporal_anatomy(anatomy, part_results, minimum_frames=self.config.minimum_track_observations,
                                     threshold=self.config.minimum_part_confidence)
        quality_decision = decision
        decision = apply_anatomical_gate(quality_decision, anatomy)
        fusion["anatomical_verification"] = anatomy
        fusion.update(final_grade=decision.final_grade or "Ungraded", final_support=decision.final_support)
        body_scoring.update(final_grade=decision.final_grade or "Ungraded",classification_changed=decision.final_grade!=model2_decision.final_grade)
        if decision is not quality_decision:
            intelligent_fusion.update(
                quality_prediction_before_anatomical_verification=quality_decision.final_grade or "Ungraded",
                final_fused_prediction=decision.final_grade or "Ungraded", decision_confidence=None,
                final_reason_codes=list(decision.reason_codes),
                final_decision_authority="mandatory_anatomical_gate",
                changed_prediction=decision.final_grade != model2_decision.final_grade,
                confidence_kind="anatomical_gate_no_quality_probability",
                decision_state="ANATOMY_REJECTED" if anatomy.get("automatic_rejection") else "ANATOMY_UNCERTAIN",
                review_required=decision.final_grade is None,
                automatic_status="HUMAN_REVIEW" if decision.final_grade is None else "AUTOMATIC",
                review_reasons=list(decision.reason_codes) if decision.final_grade is None else [],
                anatomical_verification=anatomy,
            )
        for region in ("Head", "Body"):
            verification = anatomy.get("parts", {}).get(region, {})
            part_results[region]["anatomical_state"] = verification.get("state", "UNCERTAIN")
            part_results[region]["physical_missing"] = (True if verification.get("state") in {"MISSING", "CONFIRMED_ABSENT"} else
                                                        False if verification.get("state") == "PRESENT" else None)
            part_results[region]["anatomical_presence_detail"] = verification.get("presence_detail")
        fusion["color"] = color_support
        if color_support["contribution_applied"]:
            fusion["contributions_applied"].append("reviewed_color_support")
        available = list(decision.observed_regions)
        available_set = set(available)
        original_weight_coverage = decision.evidence_coverage
        normalized_weights_all = dict(decision.effective_weights)
        effective_weights = dict(decision.effective_weights)
        weighted = dict(decision.weighted_scores)
        provisional = decision.top_grade
        provisional_score = decision.top_support
        final_grade = decision.final_grade
        final_score = decision.final_support
        if legacy_width:
            width["score_applied"] = bool(width.get("score_contributed"))
            width["score_contributed"] = bool(width.get("score_contributed") and final_grade is not None)
            if width["score_applied"] and final_grade is None:
                width["contribution_reason"] = "applied_to_provisional_support_only"
        verdict_status = decision.verdict_status
        reason_code = decision.reason_codes[0]
        reason_text = self._policy_reason_text(
            decision.reason_codes, decision.final_support if decision.final_grade is not None else decision.top_support,
            decision.grade_margin, override=decision.override,
        )
        if geometric_support.get("contribution_applied") and final_grade is not None and final_score is not None:
            reason_text = f"Combined {final_grade} support {float(final_score) * 100:.2f}% satisfies the configured support and margin gates; required anatomy was available before geometry."
        if geometric_support.get("width_changed_classification"):
            reason_text += f" Validated width support changed {baseline_decision.final_grade or 'Ungraded'} to {final_grade}; the original evidence gates remain satisfied."
        if color_support["contribution_applied"]:
            reason_text = (f"Reviewed fish-owned color evidence transferred {color_support['score_shift']:.4f} of support "
                           f"toward {self.color_config.target_grade}; final {color_support['final_grade']} support satisfies the configured "
                           "score and margin gates. Original anatomical weights and evidence gates are retained.")
        if structural_support.get("used_for_grading"):
            reason_text = (eligibility["reason"] + " " if eligibility["rule_applied"] else "") + (
                f"The final eligible grade is {final_grade}; its existing support and margin gates remain satisfied."
                if final_grade is not None else
                "No remaining eligible grade satisfies the configured support and margin gates; expert review is required.")
        if body_scoring["used_for_grading"] and decision is quality_decision:
            reason_text=(f"Experimental annotation-trained Body features contributed to {decision.final_grade or 'Ungraded'}; "
                         f"original Model 2 result was {model2_decision.final_grade or 'Ungraded'}. "
                         "Head/Tail evidence and anatomy gates are preserved. Support scores are not calibrated accuracy probabilities.")
        if decision is quality_decision and (intelligent_fusion["mode"] == "calibrated_fusion" or intelligent_fusion["head_integrity"]["confirmed_missing_head"]):
            reason_text = (f"{intelligent_fusion['decision_state'].replace('_', ' ').title()}: "
                           f"Model 2-only {intelligent_fusion['model_only_prediction']}; "
                           f"combined {intelligent_fusion['final_fused_prediction']}; "
                           f"decision confidence {intelligent_fusion['decision_confidence']:.4f}. "
                           + " ".join(intelligent_fusion["disagreement_reasons"] + intelligent_fusion["review_reasons"]))
        override = decision.override
        if anatomy.get("automatic_rejection"):
            reason_text = anatomy["rejection_reason"]
        elif decision.override and decision.override.get("source") == "validated_structural_rejection":
            reason_text = decision.override["reason"]
        elif anatomy.get("status") == "UNCERTAIN":
            reason_text = (anatomy.get("review_reason") or anatomy["reason"]) + " " + reason_text
        for region in PART_NAMES:
            part_results[region]["normalized_weight"] = decision.effective_weights[region]
            part_results[region]["effective_weight"] = decision.effective_weights[region]
            part_results[region]["contributions"] = dict(decision.contributions[region])

        explanations: list[str] = []
        if available:
            explanations.append(
                "Observed regions: " + ", ".join(available) + f"; original evidence coverage {original_weight_coverage * 100:.2f}%."
            )
            if self.config.grading_mode == "tail_optional_v1" and {"Body", "Head"}.issubset(available_set) and "Tail" not in available_set:
                explanations.append("Tail is unavailable; its weight is redistributed proportionally between observed Body and Head. This does not establish physical tail absence.")
            elif len(available) < len(PART_NAMES):
                explanations.append("Unobserved region contributions are zero; original part weights are not redistributed for this result.")
            original_provisional = baseline_decision.top_grade
            if original_provisional is not None:
                for region in available:
                    contributions = part_results[region].get("contributions")
                    contribution = contributions.get(original_provisional) if isinstance(contributions, dict) else 0.0
                    explanations.append(
                        f"{region}: {original_provisional} evidence {aggregate_scores[region][original_provisional] * 100:.2f}% × "
                        f"effective weight {normalized_weights_all[region] * 100:.2f}% = {float(contribution) * 100:.2f}% contribution."
                    )
                explanations.append(f"Original weighted evidence: {original_provisional} {baseline_decision.top_support * 100:.2f}%.")
        else:
            explanations.append("No Model 2 evidence satisfied the configured part-confidence requirement.")
        explanations.append(reason_text)
        if self.config.grading_mode == "two_part_v1" and "Body" in available_set and "Tail" in available_set and "Head" not in available_set:
            explanations.append("Head was not detected; physical head integrity is unverified, and the experimental Body+Tail result is provisional for expert review.")
        explanations.append("Rectangular ROI HSV metrics remain descriptive. Calibrated whole-fish color support is recorded separately in decision fusion.")
        explanations.append("Decision fusion: " + intelligent_fusion["mode"].replace("_", " ") + ". " + intelligent_fusion["score_interpretation"])
        if width.get("score_applied"):
            if legacy_width:
                explanations.append("Legacy calibrated width redistributed bounded Body A/B support to Class C.")
            else:
                explanations.append(f"Validated width {float(width['class_c_supporting_points']):.2f}/10 transferred {float(width['applied_geometric_score_shift']):.4f} of normalized A/B support to C after weighted grading; original anatomy weights are retained.")
        else:
            explanations.append("Width contribution inactive: " + str(width.get("contribution_reason", "unavailable")).replace("_", " ") + ".")
        explanations.append("Structural contribution: " + str(structural_support.get("contribution_reason", "unavailable")).replace("_", " ") + ".")
        explanations.append("Color contribution: " + str(color_support.get("contribution_reason", "unavailable")).replace("_", " ") + ".")
        if eligibility["rule_applied"]:
            explanations.append(eligibility["reason"])
        if self.config.defect_adjustments_enabled:
            explanations.append("The legacy defect switch has no independent validated adjustment rule. The recorded fusion policy controls calibrated feature contributions.")

        return FishVerdict(
            fish_id=fish_id,
            provisional_grade=provisional,
            provisional_score=provisional_score,
            second_grade=decision.second_grade,
            second_score=decision.second_support,
            grade_margin=decision.grade_margin,
            final_grade=final_grade,
            final_score=final_score,
            weighted_scores=weighted,
            part_results=part_results,
            observed_regions=tuple(available),
            original_weight_coverage=original_weight_coverage,
            effective_weights=effective_weights,
            evidence_completeness="complete" if len(available) == 3 else ("partial" if available else "insufficient"),
            observation_count=usable_count,
            candidate_frame_count=candidate_frame_count,
            verdict_status=verdict_status,
            verdict_reason_code=reason_code,
            reason_codes=decision.reason_codes,
            verdict_reason_text=reason_text,
            temporal_stability=temporal_stability,
            frame_quality=frame_quality,
            best_frame=dict(best_frame) if best_frame else None,
            adjustments=(({"source": "validated_body_width", "stage": "post_weighted_v2", "applied_score_shift": width.get("applied_geometric_score_shift")},) if geometric_support.get("contribution_applied") else ())
                        + (({"source": "reviewed_structural_evidence", "stage": "post_geometry_structural_v1",
                             "applied_score_shift": structural_support.get("score_shift", 0.),
                             "eligibility": dict(eligibility)},) if structural_support.get("used_for_grading") else ())
                        + (({"source": "calibrated_decision_fusion", "effective_weights": intelligent_fusion["effective_weights"]},)
                           if intelligent_fusion["mode"] == "calibrated_fusion" else ())
                        + (({"source":"experimental_annotation_body_features","effective_weights":body_scoring["effective_whole_fish_weights"],
                             "accuracy_improvement_validated":False},) if body_scoring["used_for_grading"] else ())
                        + (({"source": "reviewed_color_support", "stage": "post_geometry_pre_structural_color_v1",
                             "applied_score_shift": color_support["score_shift"]},) if color_support["contribution_applied"] else ()),
            override=override,
            color=colors,
            supporting_image_measurements=supporting,
            explanation=tuple(explanations),
            grading_config=self.configuration_snapshot(body_feature_enabled=use_body_scoring),
            body_width=width,
            geometric_support=geometric_support,
            feature_fusion=fusion,
            anatomical_verification=anatomy,
        )

    @timed("grading_policy_and_inputs")
    def evaluate(
        self,
        fish_id: int,
        crop_bgr: np.ndarray,
        parts: Iterable[PartDetection],
        *,
        stabilize: bool,
        frame_id: int | str | None = None,
        frame_quality: Mapping[str, object] | None = None,
        best_frame: Mapping[str, object] | None = None,
        parent_usable: bool | None = None,
        association_status: str | None = None,
        model2_available: bool = True,
        body_width: Mapping[str, object] | None = None,
        fish_mask: np.ndarray | None = None,
        texture_mask: np.ndarray | None = None,
        texture_mask_metadata: Mapping[str, object] | None = None,
        color_region_masks: Mapping[str, np.ndarray] | None = None,
        structural_evidence: Mapping[str, object] | None = None,
        source_context: Mapping[str, object] | None = None,
        fusion_measurements: Mapping[str, object] | None = None,
        head_integrity_evidence: Mapping[str, object] | None = None,
        anatomical_evidence: Iterable[Mapping[str, object]] | None = None,
    ) -> FishVerdict:
        """Add one usable candidate crop (or explain why it was excluded).

        ``frame_quality`` is deliberately a plain serializable mapping so this
        engine remains usable in batch validation and tests without OpenCV.
        A missing mapping means the caller did not configure a quality filter.
        """

        quality_payload = dict(frame_quality or {})
        if (("fusion_fish_id" in quality_payload and (quality_payload["fusion_fish_id"] != fish_id
                or isinstance(quality_payload["fusion_fish_id"], (bool, np.bool_, float, np.floating))))
                or (quality_payload.get("frame_id") is not None and (quality_payload["frame_id"] != frame_id
                or isinstance(quality_payload["frame_id"], (bool, np.bool_, float, np.floating))))):
            quality_payload["evidence_identity_mismatch"] = True
        quality_payload["fusion_fish_id"] = fish_id
        if anatomical_evidence is not None:
            quality_payload["anatomical_evidence"] = serializable_evidence(deepcopy(list(anatomical_evidence)))
        if fusion_measurements is not None:
            quality_payload["fusion_measurements"] = serializable_evidence(deepcopy(dict(fusion_measurements)))
        if head_integrity_evidence is not None:
            quality_payload["head_integrity_evidence"] = serializable_evidence(deepcopy(dict(head_integrity_evidence)))
        if structural_evidence is not None:
            quality_payload["structural_evidence"] = deepcopy(dict(structural_evidence))
        if source_context is not None:
            quality_payload["source_context"] = deepcopy(dict(source_context))
        for key in ("structural_evidence", "source_context", "fusion_measurements", "fusion_validation", "head_integrity_evidence"):
            if key in quality_payload:
                quality_payload[key] = serializable_evidence(deepcopy(quality_payload[key]))
        if not isinstance(model2_available, bool):
            raise ValueError("model2_available must be a boolean.")
        quality_payload["model2_available"] = model2_available
        width_payload = dict(body_width or analyze_body_width(None, (), config=self.body_width_config))
        evaluation_started = perf_counter()
        usable = bool(quality_payload.get("usable", True))
        inferred_parent_usable = (
            bool(parent_usable)
            if parent_usable is not None
            else not bool(quality_payload.get("parent_uncertain", False))
            and bool(quality_payload.get("parent_usable", True))
        )
        inferred_association_status = association_status
        if inferred_association_status is None:
            inferred_association_status = str(quality_payload.get("association_status") or "") or None
        if bool(quality_payload.get("association_ambiguous", False)):
            inferred_association_status = "ambiguous"
        quality_payload["parent_usable"] = inferred_parent_usable
        quality_payload["association_status"] = inferred_association_status
        inferred_out_of_frame, _ = _clipping_state(quality_payload)
        frame = self._frame_evidence(
            crop_bgr, parts, frame_id=frame_id, frame_quality=quality_payload, fish_mask=fish_mask,
            texture_mask=texture_mask, texture_mask_metadata=texture_mask_metadata, color_region_masks=color_region_masks,
        )
        quality_payload = frame.frame_quality
        reasons = quality_payload.get("reasons", ())
        rejection_reasons = [str(reason) for reason in reasons] if isinstance(reasons, (list, tuple, set)) else []

        if not stabilize:
            result = self._aggregate(
                fish_id,
                [frame] if usable else [],
                temporal_ready=True,
                candidate_frame_count=1,
                rejected_reason_counts=Counter(rejection_reasons) if not usable else Counter(),
                latest_frame_quality=quality_payload,
                best_frame=best_frame,
                parent_usable=inferred_parent_usable,
                association_status=inferred_association_status,
                out_of_frame=inferred_out_of_frame,
                model2_available=model2_available,
                evidence_bearing_frame_count=int(usable and model2_available and inferred_parent_usable and str(inferred_association_status or "").strip().lower() not in {"ambiguous", "association_ambiguous"} and self._is_evidence_bearing(frame)),
                body_width=width_payload,
                diagnostic_frame=frame,
            )
            self.last_evaluation_seconds = perf_counter() - evaluation_started
            return result

        track = self._tracks.setdefault(fish_id, _TrackEvidence(deque(maxlen=self.config.temporal_evidence_limit)))
        numeric_frame = isinstance(frame_id, int) and not isinstance(frame_id, bool)
        if numeric_frame:
            duplicate = track.latest_numeric_frame_id is not None and frame_id <= track.latest_numeric_frame_id
        else:
            duplicate = frame_id is not None and frame_id in track.recent_frame_ids
        if duplicate:
            track.duplicate_frame_count += 1
        else:
            if numeric_frame:
                track.latest_numeric_frame_id = frame_id
            elif isinstance(frame_id, str):
                track.recent_frame_ids.append(frame_id)
                if len(track.recent_frame_ids) > self.config.temporal_evidence_limit:
                    track.recent_frame_ids.popleft()
            if best_frame is not None:
                track.best_frame = dict(best_frame)
            track.candidate_frame_count += 1
            sampling = quality_payload.get("adaptive_segmentation", {})
            old_source = track.latest_frame_quality.get("source_context", {})
            new_source = quality_payload.get("source_context", {})
            stable_gap = (isinstance(sampling, Mapping) and sampling.get("backend") == "geometry_only"
                          and sampling.get("last_reason") == "stable_geometry_waiting_for_refresh")
            same_source = (isinstance(old_source, Mapping) and isinstance(new_source, Mapping)
                           and old_source.get("source_id") == new_source.get("source_id"))
            # A new sampling attempt or changed context ends earlier feature
            # reuse even when that candidate fails the regional evidence gate
            # and never enters usable_frames.
            quality_payload["body_feature_sampling_epoch"] = (
                track.latest_frame_quality.get("body_feature_sampling_epoch", 0)
                if stable_gap and same_source else track.candidate_frame_count
            )
            track.latest_frame_quality = quality_payload
            track.latest_body_width = width_payload
            track.latest_diagnostic_frame = frame
            track.parent_uncertain = not inferred_parent_usable
            track.association_ambiguous = str(inferred_association_status or "").strip().lower() in {"ambiguous", "association_ambiguous"}
            track.out_of_frame = inferred_out_of_frame
            track.model2_available = model2_available
            if usable:
                track.quality_usable_count += 1
            else:
                track.rejected_reason_counts.update(rejection_reasons or ["frame_quality_rejected"])
            # A detector miss can be recovered from earlier frames. An inference
            # outage or uncertain track ownership requires fresh evidence.
            if track.parent_uncertain or track.association_ambiguous or not model2_available:
                track.usable_frames.clear()
                track.partial_frames.clear()
                if track.parent_uncertain:
                    track.historical_uncertainty_counts["parent_uncertain"] += 1
                if track.association_ambiguous:
                    track.historical_uncertainty_counts["association_ambiguous"] += 1
                if not model2_available:
                    track.historical_uncertainty_counts["model2_unavailable"] += 1
            elif usable:
                # The aggregate reads just these three fields on *older*
                # samples. Retain the full diagnostic tree on the latest
                # observation and the durable decision, never 120 copies.
                historical = {key: quality_payload[key] for key in
                              ("body_feature_evidence", "adaptive_segmentation", "source_context")
                              if key in quality_payload}
                scored_frame = replace(frame, candidate_index=track.candidate_frame_count,
                                       frame_quality=historical)
                if self._is_evidence_bearing(frame):
                    track.usable_frames.append(scored_frame)
                elif not inferred_out_of_frame and any(
                        frame.presence_confidence[region] > 0
                        and frame.presence_confidence[region] >= self.config.minimum_part_confidence
                        for region in PART_NAMES):
                    track.partial_frames.append(scored_frame)
            # The window advances on all distinct candidate frames, including
            # empty and unusable ones, so stale evidence cannot persist forever.
            oldest = track.candidate_frame_count - self.config.temporal_evidence_limit
            while track.usable_frames and track.usable_frames[0].candidate_index <= oldest:
                track.usable_frames.popleft()
            while track.partial_frames and track.partial_frames[0].candidate_index <= oldest:
                track.partial_frames.popleft()
        evidence = list(track.usable_frames)
        pooled_regions = None
        minimum_frames = self.config.minimum_track_observations
        # Audit qualifying distinct observations even before the minimum is
        # reached. Never treat a cached mask, a partial tail or a rejected
        # association as a fresh complete observation.
        pooled = sorted([*evidence, *track.partial_frames], key=lambda item: item.candidate_index)
        by_region = {region: [item for item in pooled if item.presence_confidence[region] > 0
                              and item.presence_confidence[region] >= self.config.minimum_part_confidence]
                     for region in PART_NAMES}
        counts = {region: len(items) for region, items in by_region.items()}
        if len(evidence) < minimum_frames and track.partial_frames:
            observed = {region for region, count in counts.items() if count >= minimum_frames}
            if (set(self.config.to_policy().required_regions()).issubset(observed)
                    and (self.config.grading_mode != "two_part_v1" or bool({"Head", "Tail"} & observed))
                    and len(observed) >= self.config.active_minimum_regions()
                    and sum(self.config.weight(region) for region in observed) >= self.config.active_minimum_coverage()):
                qualifying = {item.candidate_index for region in observed for item in by_region[region]}
                evidence = [item for item in pooled if item.candidate_index in qualifying]
                pooled_regions = observed
        result = self._aggregate(
            fish_id,
            evidence,
            temporal_ready=len(evidence) >= minimum_frames,
            candidate_frame_count=track.candidate_frame_count,
            rejected_reason_counts=track.rejected_reason_counts,
            latest_frame_quality=track.latest_frame_quality,
            best_frame=track.best_frame,
            parent_usable=not track.parent_uncertain,
            association_status="ambiguous" if track.association_ambiguous else None,
            out_of_frame=track.out_of_frame,
            model2_available=track.model2_available,
            quality_usable_count=track.quality_usable_count,
            historical_uncertainty_counts=track.historical_uncertainty_counts,
            duplicate_frame_count=track.duplicate_frame_count,
            body_width=track.latest_body_width,
            diagnostic_frame=track.latest_diagnostic_frame,
            pooled_regions=pooled_regions,
        )
        # Report the outcome of the existing window update. A retained aggregate
        # can stay unchanged even when a new frame replaces an expired sample.
        if duplicate:
            outcome = "duplicate"
        elif track.parent_uncertain or track.association_ambiguous or not track.model2_available:
            outcome = "window_cleared"
        elif not usable:
            outcome = "quality_rejected"
        elif track.usable_frames and track.usable_frames[-1].candidate_index == track.candidate_frame_count:
            outcome = "complete"
        elif track.partial_frames and track.partial_frames[-1].candidate_index == track.candidate_frame_count:
            outcome = "pooled" if evidence and evidence[-1].candidate_index == track.candidate_frame_count else "partial"
        else:
            outcome = "no_usable_parts"
        result.temporal_stability.update(
            current_observation=outcome,
            regional_observations=counts,
            regional_best_confidence={region: max((item.presence_confidence[region] for item in items), default=None)
                                      for region, items in by_region.items()},
            independent_frames_required=minimum_frames,
            required_region_deficit={region: max(0, minimum_frames - counts[region])
                                     for region in self.config.to_policy().required_regions()},
            pooled_regions=sorted(pooled_regions or ()),
            complete_observations=len(track.usable_frames),
            partial_observations=len(track.partial_frames),
        )
        self.last_evaluation_seconds = perf_counter() - evaluation_started
        return result
