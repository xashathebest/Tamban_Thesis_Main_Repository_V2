"""Source-bound color support with an independently reviewed calibration.

No default color threshold or grade transfer is supplied. Candidate SAM pixels
and rectangular ROI summaries cannot approve a measurement for grading.
"""
from dataclasses import asdict, dataclass, field, replace
import math
from pathlib import Path
from collections.abc import Mapping

from src.inference.grading_policy import recoverable_score_hold, grade_margin_passes, GRADE_NAMES


@dataclass(frozen=True)
class ColorSupportConfig:
    enabled: bool = False
    calibration_validated: bool = False
    policy_id: str | None = None
    reference_set_id: str | None = None
    reference_source_id: str | None = None
    reference_metric: str = "discoloration_coverage_proxy"
    region: str = "Body"
    normal_reference_max: float | None = None
    extreme_reference: float | None = None
    maximum_contribution: float = 0.0
    target_grade: str = "Class C"
    support_mapping: str = "reviewed_linear_reference_excess_v1"
    validation_sample_count: int = 0
    reference_distribution: tuple = ()
    reference_sample_ids: tuple = ()
    review_provenance: Mapping = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.enabled, bool) or not isinstance(self.calibration_validated, bool):
            raise ValueError("Color policy flags must be boolean")
        if self.region not in {"Body", "Head", "Tail", "Whole Fish"} or self.target_grade not in {"Class B", "Class C"}:
            raise ValueError("Unsupported color region or support target")
        if self.reference_metric not in {"yellow_ratio_proxy", "brown_ratio_proxy", "dark_patch_ratio_proxy", "discoloration_coverage_proxy"}:
            raise ValueError("Unsupported color reference metric")
        if self.support_mapping != "reviewed_linear_reference_excess_v1":
            raise ValueError("Unsupported reviewed color support mapping")
        if isinstance(self.maximum_contribution, bool) or not isinstance(self.maximum_contribution, (int, float)) or not math.isfinite(self.maximum_contribution) or not 0 <= self.maximum_contribution <= .10:
            raise ValueError("Color contribution must be finite and within the 0.10 hard cap")
        if isinstance(self.validation_sample_count, bool) or not isinstance(self.validation_sample_count, int) or self.validation_sample_count < 0:
            raise ValueError("Color validation sample count must be a nonnegative integer")
        if self.calibration_validated:
            limits = (self.normal_reference_max, self.extreme_reference)
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in limits) or not 0 <= limits[0] < limits[1] <= 1:
                raise ValueError("Validated color policy requires reviewed, ordered reference boundaries")
            if (not all(isinstance(v, str) and v.strip() for v in (self.policy_id, self.reference_set_id, self.reference_source_id))
                or not isinstance(self.review_provenance, Mapping)
                or not all(isinstance(self.review_provenance.get(k), str) and self.review_provenance[k].strip() for k in ("review_id", "reviewer", "reference_set_id"))
                or self.review_provenance["reference_set_id"] != self.reference_set_id
                or len(self.reference_distribution) != len(self.reference_sample_ids)
                or not self.reference_distribution or self.validation_sample_count < len(self.reference_distribution)
                or len(set(self.reference_sample_ids)) != len(self.reference_sample_ids)
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in self.reference_distribution)):
                raise ValueError("Validated color policy requires reviewed samples, unique specimen IDs and source provenance")

    def to_dict(self):
        return asdict(self)


def load_color_support_config(path=None):
    import yaml
    target = Path(path) if path else Path(__file__).resolve().parents[2] / "configs/color_support.yaml"
    if not target.exists():
        return ColorSupportConfig()
    payload = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, Mapping) or set(payload) - set(ColorSupportConfig.__dataclass_fields__):
        raise ValueError("Invalid color support configuration")
    return ColorSupportConfig(**payload)


def integrate_color_support(decision, colors, config, policy, *, source_context=None, adjustment_enabled=False):
    result = {"status": "unavailable", "contribution_applied": False, "score_shift": 0.,
        "contribution_reason": "not_calibrated", "policy_id": config.policy_id, "region": config.region,
        "reference_metric": config.reference_metric, "reference_source_id": config.reference_source_id,
        "threshold_configuration": config.to_dict(), "measurement": None,
        "original_grade": decision.final_grade or "Ungraded", "final_grade": decision.final_grade or "Ungraded"}
    reading = colors.get(config.region, {})
    value = reading.get(config.reference_metric)
    result["measurement"] = value
    if not config.calibration_validated:
        return decision, result
    if not config.enabled or not adjustment_enabled:
        result["contribution_reason"] = "color_support_disabled"
        return decision, result
    metadata = reading.get("mask_metadata") or {}
    context = source_context or {}
    if (reading.get("status") != "measured" or reading.get("foreground_only") is not True
        or reading.get("measurement_validated") is not True or reading.get("ownership_validated") is not True
        or not reading.get("validation_provenance") or metadata.get("experimental") is True
        or (config.region != "Whole Fish" and reading.get("part_region_validated") is not True)
        or metadata.get("context_reliability_reasons") or metadata.get("stale_source_frame")
        or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1):
        result["contribution_reason"] = "unreviewed_or_unreliable_fish_only_color"
        return decision, result
    if context.get("source_id") != config.reference_source_id:
        result["contribution_reason"] = "reference_capture_context_mismatch"
        return decision, result
    if (metadata.get("source_id") != context.get("source_id")
        or not isinstance(context.get("frame_pixels_sha256"), str) or len(context["frame_pixels_sha256"]) != 64
        or metadata.get("frame_pixels_sha256") != context.get("frame_pixels_sha256")):
        result["contribution_reason"] = "reviewed_color_source_pixels_mismatch"
        return decision, result
    result["status"] = "measured"
    recovering = recoverable_score_hold(decision, policy)
    if decision.final_grade is None and not recovering:
        result["contribution_reason"] = "baseline_ungraded_evidence_gates"
        return decision, result
    if decision.override or decision.final_grade == "Rejected":
        result["contribution_reason"] = "existing_rejected_safeguard_preserved"
        return decision, result
    excess = max(0., min(1., (value - config.normal_reference_max) / (config.extreme_reference - config.normal_reference_max)))
    scores = dict(decision.weighted_scores)
    total = sum(scores.values())
    if total <= 0 or excess <= 0:
        result["contribution_reason"] = "within_reviewed_reference_range"
        return decision, result
    # Preserve absolute support on holds. Rescaling weak predictions to
    # sum to one could otherwise create a winner without any new evidence.
    normalized = scores.copy() if recovering else {grade: scores.get(grade, 0.) / total for grade in GRADE_NAMES}
    donors = ("Class A",) if config.target_grade == "Class B" else ("Class A", "Class B")
    donor = sum(normalized[g] for g in donors)
    shift = min(excess * config.maximum_contribution, donor)
    if shift <= 0:
        result["contribution_reason"] = "no_available_donor_support"
        return decision, result
    for grade in donors:
        normalized[grade] -= shift * normalized[grade] / donor
    normalized[config.target_grade] += shift
    ranked = sorted(GRADE_NAMES, key=lambda grade: (-normalized[grade], GRADE_NAMES.index(grade)))
    first, second = ranked[:2]
    if (first == "Rejected" or normalized[first] < policy.final_verdict_threshold
        or (recovering and first != config.target_grade)
        or not grade_margin_passes(normalized[first] - normalized[second], policy.minimum_grade_margin)):
        result["contribution_reason"] = "support_or_margin_gate_would_fail"
        return decision, result
    updated = replace(decision, weighted_scores=normalized, top_grade=first, top_support=normalized[first],
        second_grade=second, second_support=normalized[second], grade_margin=normalized[first] - normalized[second],
        final_grade=first, final_support=normalized[first], reason_codes=("GR_REVIEWED_COLOR_SUPPORT",))
    result.update(resolved_score_hold=recovering, contribution_applied=True, score_shift=shift, contribution_reason="reviewed_color_support_applied",
                  final_grade=first, changed_classification=first != decision.final_grade,
                  validation_provenance=dict(config.review_provenance))
    return updated, result
