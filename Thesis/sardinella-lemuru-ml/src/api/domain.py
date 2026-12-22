"""Thread-safe multi-fish tracking and inspection-event domain state."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from enum import StrEnum
import logging
from math import isfinite
from numbers import Integral, Real
from threading import RLock
from time import monotonic
from typing import Callable, Iterable

from src.api.runtime import PART_PREVIEW_MODE, WHOLE_FISH_MODE
from src.inference.grading_policy import GR_LARGE_CRACK, LARGE_CRACK_RULE, MODEL2_REJECTION_OVERRIDE
from src.inference.structural_evidence import requires_human_review
from src.api.inspection_time import utc_now


# Both Model 1 whole-fish labels share the Fish identity class. Direct
# rejection uses a separate grade summary after fish verification.
CLASS_NAMES = ("Fish",)
LOCKABLE_GRADE_NAMES = ("Class A", "Class B", "Class C", "Rejected")
MODEL1_DIRECT_REJECTION = "Model 1 Direct Rejection"
ANATOMICAL_REJECTION = "Independent Anatomical Rejection"
PHYSICAL_REJECTION = "Independent Physical Rejection"
MODEL2_FEATURE_GRADING = "Model 2 + Feature-Based Grading"
QUALITY_COUNTER_NAMES = (*LOCKABLE_GRADE_NAMES, "Ungraded")
MANUAL_GRADE_NAMES = LOCKABLE_GRADE_NAMES
VALID_DIRECTIONS = ("left_to_right", "right_to_left", "top_to_bottom", "bottom_to_top")
SESSION_ARCHIVE_LIMIT = 10_000
LOGGER = logging.getLogger(__name__)


class FishLifecycle(StrEnum):
    CANDIDATE = "Candidate"
    CONFIRMED = "Confirmed"
    INSPECTING = "Inspecting"
    REVIEW_REQUIRED = "Needs Review"
    GRADED = "Graded"
    TEMPORARILY_LOST = "Temporarily Lost"
    FINALIZED = "Finalized"
    EXITED = "Exited"
    DISCARDED = "Discarded"

# Model 2 reports the three detected anatomical regions for its real 12-class
# Grade A/B/C/Rejected part labels. It does not classify cracks, yellowing,
# fatty fish, missing parts, or deformities, so those must not be inferred.
FEATURE_CAPABILITIES = {
    "Head": {"available": True, "source": "Model 2 detected region."},
    "Body": {"available": True, "source": "Model 2 detected region."},
    "Tail": {"available": True, "source": "Model 2 detected region."},
}


@dataclass(frozen=True)
class DetectionConfirmation:
    """First observed position retained while a camera track was confirmed."""

    bbox: tuple[float, float, float, float]
    confidence: float
    timestamp: float
    reason: str | None = None
    observed_line_crossing: bool = False


@dataclass(frozen=True)
class Detection:
    """One tracked model detection in pixel coordinates."""

    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]
    track_id: int | None = None
    confirmation: DetectionConfirmation | None = field(default=None, compare=False, repr=False)
    model1_rejected: bool = field(default=False, compare=False)
    model1_source_class: str | None = field(default=None, compare=False)
    lifecycle: FishLifecycle | None = field(default=None, compare=False)
    model1_label: str | None = field(default=None, compare=False)
    native_track_id: int | None = field(default=None, compare=False)
    detection_index: int | None = field(default=None, compare=False)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.bbox[0] + self.bbox[2]) / 2, (self.bbox[1] + self.bbox[3]) / 2)

    @property
    def decision(self) -> str:
        return "DETECTED"

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        for key in ("native_track_id", "detection_index"):
            if payload[key] is None:
                payload.pop(key)
        if self.confirmation is None:
            payload.pop("confirmation")
        if not self.model1_rejected:
            payload.pop("model1_rejected")
        if self.model1_source_class is None:
            payload.pop("model1_source_class")
        if self.model1_label is None:
            payload.pop("model1_label")
        if self.lifecycle is None:
            payload.pop("lifecycle")
        elif self.lifecycle == FishLifecycle.CANDIDATE:
            payload["track_id"] = None
        payload["bbox"] = list(self.bbox)
        payload["confidence_percent"] = round(self.confidence * 100, 1)
        payload["decision"] = self.decision
        return payload


@dataclass(frozen=True)
class QualitySummary:
    """Grading result associated with one persistent Model 1 track."""

    track_id: int
    quality: str | None
    quality_confidence: float | None
    parts: tuple[dict[str, object], ...] = ()
    quality_votes: dict[str, float] = field(default_factory=dict)
    analysis: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "track_id": self.track_id,
            "quality": self.quality,
            "quality_confidence": self.quality_confidence,
            "parts": [dict(part) for part in self.parts],
            "quality_votes": dict(self.quality_votes),
            "analysis": dict(self.analysis),
        }


def confirmed_head_absence(analysis: dict) -> bool:
    head = analysis.get("head_integrity") or {}
    return (analysis.get("verdict_reason_code") == "RJ_CONFIRMED_HEAD_ABSENCE"
            and head.get("classification") == "confirmed_absent" and head.get("grade_effect") == "reject"
            and head.get("reliable_ownership") is True and (head.get("mask_eligibility") or {}).get("eligible") is True
            and head.get("failed_rejection_gates") == [])


def anatomical_rejection(analysis: dict) -> bool:
    if confirmed_head_absence(analysis):
        return True
    anatomy = analysis.get("anatomical_verification") or {}
    if anatomy.get("status") == "MISSING" and anatomy.get("automatic_rejection") is True:
        for region in anatomy.get("missing_regions", ()):
            part = (anatomy.get("parts") or {}).get(region, {})
            if (region in {"Head", "Body"} and part.get("state") in {"MISSING", "CONFIRMED_ABSENT"}
                    and part.get("source") == "reviewed_anatomy" and part.get("evidence")
                    and (f"RJ_CONFIRMED_MISSING_{region.upper()}" in (analysis.get("reason_codes") or ())
                         or region == "Head" and "RJ_CONFIRMED_HEAD_ABSENCE" in (analysis.get("reason_codes") or ()))):
                return True
    return False


def deferred_head_review(previous: dict, current: dict, *, native_deferred: bool) -> bool:
    """An unsampled frame cannot resolve a current track's native Head dispute.

    The caller supplies only observations from one active track. A new native
    review always gets a chance. Independent rejection needs no Head vote.
    """
    if not native_deferred or previous.get("final_grade") != "Ungraded":
        return False
    prior = (previous.get("head_integrity") or {}).get("candidate_review") or {}
    if prior.get("decision") not in {"tail_conflict", "unverified"}:
        return False
    if not (prior.get("owned_pixels") or prior.get("reason") in {"insufficient_owned_head_pixels", "native_head_review_deferred"}):
        return False
    now = (current.get("head_integrity") or {}).get("candidate_review") or {}
    if now.get("decision") == "corroborated" or now.get("owned_pixels"):
        return False
    if independently_rejected(current):
        override = current.get("override") or {}
        return override.get("source") == MODEL2_REJECTION_OVERRIDE and override.get("region") == "Head"
    return True


def independently_rejected(analysis: dict) -> bool:
    """Recognize authoritative rejection provenance from the grading engine."""
    if analysis.get("verdict_status") != "AUTO_GRADED" or analysis.get("final_grade") != "Rejected":
        return False
    if analysis.get("verdict_source") == MODEL1_DIRECT_REJECTION:
        return (analysis.get("model1_direct_rejection") or {}).get("observations", 0) >= 1
    if anatomical_rejection(analysis):
        return True
    override = analysis.get("override") or {}
    if (override.get("applied") is True and override.get("source") == MODEL2_REJECTION_OVERRIDE
            and "RJ_GRADE_EVIDENCE" in (analysis.get("reason_codes") or ())):
        support, threshold = override.get("confidence"), override.get("configured_threshold")
        return (all(isinstance(value, Real) and not isinstance(value, bool) for value in (support, threshold))
                and 0 <= threshold <= support <= 1)
    physical = analysis.get("physical_rejection_assessment") or {}
    return (analysis.get("verdict_source") == PHYSICAL_REJECTION
            and physical.get("automatic_rejection") is True
            and ((physical.get("validated_severe_damage") is True and physical.get("validated_rejection_rule") is True)
                 or (override.get("source") == "corroborated_provisional_color_rejection"
                     and physical.get("corroborated_provisional_color_rejection") is True)))


def large_crack_verdict(analysis: dict) -> bool:
    """Check provenance for the scoreless experimental A-to-B decision."""
    if analysis.get("verdict_reason_code") != GR_LARGE_CRACK or analysis.get("final_grade") != "Class B":
        return False
    report = analysis.get("supporting_feature_fusion") or {}
    crack = (report.get("components") or {}).get("crack") or {}
    h = crack.get("crack_hypothesis") or {}
    return (analysis.get("verdict_status") == "AUTO_GRADED" and report.get("original_grade") == "Class A"
            and report.get("final_decision_authority") == LARGE_CRACK_RULE
            and report.get("current_observation_frame_id") is not None
            and report.get("current_observation_frame_id") == report.get("feature_observation_frame_id")
            and crack.get("decision_rule") == LARGE_CRACK_RULE and crack.get("used_in_final_decision") is True
            and crack.get("measurement_reliable") is True and h.get("meets_class_b_size") is True)


def is_lockable_verdict(grade: QualitySummary, *, require_temporal_evidence: bool = False) -> bool:
    confidence = grade.quality_confidence
    if grade.quality == "Class B" and confidence is None and large_crack_verdict(grade.analysis):
        return not require_temporal_evidence or (grade.analysis.get("temporal_stability") or {}).get("ready") is True
    if grade.analysis.get("verdict_source") == ANATOMICAL_REJECTION and confirmed_head_absence(grade.analysis):
        return (grade.quality == "Rejected" and confidence is None and confirmed_head_absence(grade.analysis)
                and grade.analysis.get("verdict_status") == "AUTO_GRADED" and grade.analysis.get("final_grade") == "Rejected"
                and (not require_temporal_evidence or (grade.analysis.get("anatomical_rejection_temporal") or {}).get("ready") is True))
    if (grade.quality == "Rejected" and grade.analysis.get("verdict_source") != MODEL1_DIRECT_REJECTION
            and independently_rejected(grade.analysis)):
        if (grade.analysis.get("override") or {}).get("source") != MODEL2_REJECTION_OVERRIDE:
            return True
        return not require_temporal_evidence or (grade.analysis.get("temporal_stability") or {}).get("ready") is True
    if (grade.quality not in LOCKABLE_GRADE_NAMES or isinstance(confidence, bool)
            or not isinstance(confidence, Real) or not isfinite(confidence) or not 0 <= confidence <= 1):
        return False
    if (grade.analysis.get("verdict_status", "AUTO_GRADED") != "AUTO_GRADED"
            or grade.analysis.get("final_grade", grade.quality) != grade.quality):
        return False
    if require_temporal_evidence and (
            grade.analysis.get("verdict_status") != "AUTO_GRADED"
            or grade.analysis.get("final_grade") != grade.quality
            or (grade.analysis.get("temporal_stability") or {}).get("ready") is not True):
        return False
    config = grade.analysis.get("grading_config", {})
    threshold = config.get("final_verdict_threshold") if isinstance(config, dict) else None
    return threshold is None or (
        isinstance(threshold, Real) and not isinstance(threshold, bool)
        and isfinite(threshold) and 0 <= threshold <= confidence
    )


def is_model1_rejection(grade: QualitySummary) -> bool:
    return (grade.quality == "Rejected" and grade.analysis.get("verdict_source") == MODEL1_DIRECT_REJECTION
            and is_lockable_verdict(grade, require_temporal_evidence=True))


def model1_rejection_analysis(evidence: dict, *, reason: str) -> dict:
    confidence = evidence["minimum_confidence"]
    # The direct path has no associated part measurement. Never describe a
    # whole-fish quality prediction as evidence for physical Head removal.
    unavailable = "Model 1 made a direct quality rejection. Head anatomy was not assessed."
    analysis = {
        "head_integrity": {"state": "UNCERTAIN", "classification": "unavailable",
                           "grade_effect": "none", "used_for_grading": False, "summary": unavailable},
        "anatomical_verification": {
            "status": "UNAVAILABLE", "activated": False, "automatic_rejection": False,
            "head_state": "UNCERTAIN", "reason": unavailable,
            "parts": {"Head": {"state": "UNCERTAIN", "source": "unavailable",
                               "reason": unavailable, "confidence": None}},
        },
        "final_grade": "Rejected",
        "final_score": confidence,
        "verdict_status": "AUTO_GRADED",
        "verdict_source": MODEL1_DIRECT_REJECTION,
        "verdict_reason_code": "MODEL1_DIRECT_REJECTION",
        "reason_codes": ["MODEL1_DIRECT_REJECTION"],
        "verdict_reason_text": reason,
        "model1_direct_rejection": evidence,
        "model2_used_for_grading": False,
    }
    from src.inference.final_verdict import publish
    publish(analysis, "Rejected", confidence)
    from src.inference.inspection_evidence import grade_trace
    from src.inference.decision_audit import decision_audit
    analysis["decision_audit"] = decision_audit(analysis)
    analysis["grade_trace"] = grade_trace(analysis)
    return analysis


@dataclass(frozen=True)
class TrackingConfig:
    """Validated conveyor tracking and inspection-line configuration."""

    tracker: str = "bytetrack.yaml"
    line_orientation: str = "vertical"
    line_position: float = 0.65
    conveyor_direction: str = "left_to_right"
    track_timeout: float = 1.5
    history_limit: int = 25
    evidence_limit: int = 120
    counting_confidence_threshold: float = 0.0
    # An acceptance limit is optional: there is no invented conveyor target.
    # When configured by an operator, it is recorded with each counted event
    # and never changes the count, class, or grade.
    decision_deadline_seconds: float | None = None
    line_hysteresis: float = 0.0

    def __post_init__(self) -> None:
        if self.line_orientation not in {"vertical", "horizontal"}:
            raise ValueError("Line orientation must be 'vertical' or 'horizontal'.")
        if not 0.0 < self.line_position < 1.0:
            raise ValueError("Line position must be between 0 and 1 (exclusive).")
        if self.conveyor_direction not in VALID_DIRECTIONS:
            raise ValueError(f"Unsupported conveyor direction: {self.conveyor_direction}")
        expected = "vertical" if self.conveyor_direction in {"left_to_right", "right_to_left"} else "horizontal"
        if self.line_orientation != expected:
            raise ValueError(f"{self.conveyor_direction} requires a {expected} inspection line.")
        if not 0 <= self.line_hysteresis < min(self.line_position, 1 - self.line_position):
            raise ValueError("Line hysteresis must fit on both sides of the line.")
        if not isfinite(self.track_timeout) or self.track_timeout <= 0:
            raise ValueError("Track timeout must be greater than zero.")
        if self.history_limit <= 0 or self.evidence_limit <= 0:
            raise ValueError("History and evidence limits must be greater than zero.")
        if not 0.0 <= self.counting_confidence_threshold <= 1.0:
            raise ValueError("Counting confidence must be between 0 and 1.")
        deadline = self.decision_deadline_seconds
        if deadline is not None:
            if isinstance(deadline, bool) or not isinstance(deadline, (int, float)):
                raise ValueError("Decision deadline must be a positive finite number of seconds when set.")
            if not isfinite(deadline) or deadline <= 0:
                raise ValueError("Decision deadline must be a positive finite number of seconds when set.")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def distance(self, center, frame_size) -> float:
        """Signed distance in fractions of frame width/height. Positive is downstream."""
        axis = 0 if self.line_orientation == "vertical" else 1
        direction = 1 if self.conveyor_direction in {"left_to_right", "top_to_bottom"} else -1
        return direction * (center[axis] / frame_size[axis] - self.line_position)

    def crossed(self, previous: tuple[float, float], current: tuple[float, float],
                frame_size: tuple[int, int]) -> bool:
        axis = 0 if self.line_orientation == "vertical" else 1
        line = frame_size[axis] * self.line_position
        if self.conveyor_direction in {"left_to_right", "top_to_bottom"}:
            return previous[axis] < line <= current[axis]
        return previous[axis] > line >= current[axis]


@dataclass
class TrackState:
    """Accumulated detection confidence and movement state for one ByteTrack identity."""

    track_id: int
    bbox: tuple[float, float, float, float]
    current_class: str
    current_confidence: float
    created_at: float
    last_seen: float
    previous_center: tuple[float, float] | None
    current_center: tuple[float, float]
    counted: bool = False
    pending_crossing: bool = False
    observations: list[tuple[str, float]] = field(default_factory=list)
    # ``observations`` is deliberately bounded for classification aggregation;
    # retain the independent lifetime count so audit records never mistake the
    # rolling evidence window for the number of tracked detection frames.
    lifetime_detection_frames: int = 0
    final_class: str | None = None
    final_confidence: float | None = None
    quality: str | None = None
    quality_confidence: float | None = None
    quality_parts: tuple[dict[str, object], ...] = ()
    quality_votes: dict[str, float] = field(default_factory=dict)
    quality_analysis: dict[str, object] = field(default_factory=dict)
    temporarily_lost: bool = False
    pending_line_crossing: bool = False
    crossed_at: float | None = None
    confirmation_reason: str | None = None
    armed: bool = False
    fish_number: int | None = None
    native_track_id: int | None = None
    detection_index: int | None = None

    @property
    def lifecycle(self) -> FishLifecycle:
        if self.temporarily_lost:
            return FishLifecycle.TEMPORARILY_LOST
        if self.counted and self.grade_locked:
            return FishLifecycle.FINALIZED
        if self.grade_locked:
            return FishLifecycle.GRADED
        if self.quality_analysis.get("terminal_review"):
            return FishLifecycle.REVIEW_REQUIRED
        return FishLifecycle.INSPECTING if self.quality_analysis else FishLifecycle.CONFIRMED

    @property
    def grade_locked(self) -> bool:
        return self.quality in LOCKABLE_GRADE_NAMES

    @classmethod
    def from_detection(cls, detection: Detection, timestamp: float, grade: QualitySummary | None = None) -> TrackState:
        if detection.track_id is None:
            raise ValueError("A persistent track ID is required.")
        confirmation = detection.confirmation
        previous_center = (
            ((confirmation.bbox[0] + confirmation.bbox[2]) / 2,
             (confirmation.bbox[1] + confirmation.bbox[3]) / 2)
            if confirmation is not None else None
        )
        observations = [(detection.class_name, detection.confidence)]
        if confirmation is not None:
            observations.insert(0, (detection.class_name, confirmation.confidence))
        track = cls(
            track_id=detection.track_id,
            bbox=detection.bbox,
            current_class=detection.class_name,
            current_confidence=detection.confidence,
            created_at=confirmation.timestamp if confirmation is not None else timestamp,
            last_seen=timestamp,
            previous_center=previous_center,
            current_center=detection.center,
            observations=observations,
            lifetime_detection_frames=len(observations),
            pending_line_crossing=bool(confirmation and confirmation.observed_line_crossing),
            confirmation_reason=confirmation.reason if confirmation else None,
        )
        if grade:
            track.set_grade(grade)
        return track

    def observe(self, detection: Detection, timestamp: float, evidence_limit: int, grade: QualitySummary | None = None) -> None:
        self.temporarily_lost = False
        self.previous_center = self.current_center
        self.current_center = detection.center
        self.bbox = detection.bbox
        self.current_class = detection.class_name
        self.current_confidence = detection.confidence
        self.last_seen = timestamp
        self.lifetime_detection_frames += 1
        if not self.counted:
            self.observations.append((detection.class_name, detection.confidence))
            if len(self.observations) > evidence_limit:
                del self.observations[: len(self.observations) - evidence_limit]
        if grade:
            self.set_grade(grade)

    def set_grade(self, grade: QualitySummary) -> None:
        if grade.track_id != self.track_id:
            raise ValueError("A grading result must use the same Model 1 track ID.")
        if self.counted and self.grade_locked:
            return
        if self.grade_locked:
            physical = (grade.analysis.get("verdict_source") == ANATOMICAL_REJECTION
                        and confirmed_head_absence(grade.analysis)
                        and is_lockable_verdict(grade, require_temporal_evidence=True))
            if self.quality_analysis.get("verdict_source") == MODEL1_DIRECT_REJECTION or not (
                    physical or is_model1_rejection(grade)):
                return
        # The grading engine owns evidence, temporal, confidence, and geometry
        # gates. Only its final eligible result may lock; provisional scores
        # and explicit abstentions must remain open to further observations.
        if grade.quality in LOCKABLE_GRADE_NAMES and not is_lockable_verdict(grade):
            return
        self.quality = grade.quality
        self.quality_confidence = grade.quality_confidence
        self.quality_parts = deepcopy(grade.parts)
        self.quality_votes = deepcopy(grade.quality_votes)
        # Camera summaries are immutable after publication. Copy the envelope
        # we modify, leaving source-bound mask/feature arrays shared.
        self.quality_analysis = dict(grade.analysis) if grade.analysis.get("inspection_source", {}).get("type") == "live_camera" else deepcopy(grade.analysis)
        if self.grade_locked:
            self.quality_analysis["final_grade"] = self.quality
            trace = dict(self.quality_analysis.get("quality_trace") or {})
            trace.setdefault("grade_locked", monotonic())
            trace.setdefault("verdict_established", trace["grade_locked"])
            self.quality_analysis["quality_trace"] = trace
            self.quality_analysis.setdefault("verdict_source", MODEL2_FEATURE_GRADING)
        self.quality_analysis["grade_lock"] = {
            "locked": self.grade_locked,
            "track_id": self.track_id,
            "grade": self.quality if self.grade_locked else None,
        }

    def aggregate_classification(self) -> tuple[str, float]:
        """Aggregate Fish detection confidence without assigning a quality grade."""

        scores = {name: 0.0 for name in CLASS_NAMES}
        counts = {name: 0 for name in CLASS_NAMES}
        for class_name, confidence in self.observations:
            if class_name in scores:
                scores[class_name] += confidence
                counts[class_name] += 1
        winner = max(CLASS_NAMES, key=lambda name: (scores[name], counts[name]))
        confidence = scores[winner] / counts[winner] if counts[winner] else 0.0
        return winner, confidence

    def to_dict(self) -> dict[str, object]:
        provisional_class, provisional_confidence = self.aggregate_classification()
        return {
            "track_id": self.track_id,
            "fish_number": self.fish_number,
            "native_track_id": self.native_track_id,
            "detection_index": self.detection_index,
            "fish_label": f"Fish #{self.fish_number}" if self.fish_number else (
                "Needs Review" if self.quality_analysis.get("terminal_review") else "Analyzing"),
            "label": f"Fish #{self.fish_number}" if self.fish_number else (
                "Needs Review" if self.quality_analysis.get("terminal_review") else "Analyzing"),
            "bbox": list(self.bbox),
            "current_class": self.current_class,
            "current_confidence": self.current_confidence,
            "confidence_percent": round(self.current_confidence * 100, 1),
            "previous_center": list(self.previous_center) if self.previous_center else None,
            "current_center": list(self.current_center),
            "counted": self.counted,
            "line_crossed_monotonic": self.crossed_at,
            "observation_count": len(self.observations),
            "track_lifetime_detection_frames": self.lifetime_detection_frames,
            "provisional_class": provisional_class,
            "provisional_confidence": round(provisional_confidence, 4),
            "final_class": self.final_class,
            "final_confidence": self.final_confidence,
            "quality": self.quality,
            "grade_locked": self.grade_locked,
            "grade_state": ("finalized" if self.grade_locked or self.counted else
                            "review_required" if self.quality_analysis.get("terminal_review") else "pending"),
            "quality_confidence": self.quality_confidence,
            "parts": [dict(part) for part in self.quality_parts],
            "quality_votes": dict(self.quality_votes),
            "analysis": dict(self.quality_analysis),
            "first_seen_monotonic": self.created_at,
            "last_seen_monotonic": self.last_seen,
            "track_duration_seconds": max(0.0, self.last_seen - self.created_at),
            "finalized_state": "counted" if self.counted else "active",
            "lifecycle": self.lifecycle,
        }


@dataclass(frozen=True)
class InspectionEvent:
    """One inspection, created on a valid verdict or a qualifying line crossing."""

    track_id: int
    timestamp: str
    final_class: str
    final_confidence: float
    decision: str
    bbox: tuple[float, float, float, float]
    quality: str | None = None
    quality_confidence: float | None = None
    parts: tuple[dict[str, object], ...] = ()
    processing_time_ms: float | None = None
    analysis: dict[str, object] = field(default_factory=dict)
    # Manual review is intentionally separate from the original AI result.
    manual_override: bool = False
    manual_grade: str | None = None
    review_timestamp: str | None = None
    reviewer: str | None = None
    review_source: str | None = None
    fish_number: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "track_id": self.track_id,
            "fish_number": self.fish_number,
            "fish_label": f"Fish #{self.fish_number}" if self.fish_number else "Inspection",
            "timestamp": self.timestamp,
            "final_class": self.final_class,
            "final_confidence": self.final_confidence,
            "confidence_percent": round(self.final_confidence * 100, 1),
            "decision": self.decision,
            "bbox": list(self.bbox),
            "quality": self.quality,
            "grade_state": "finalized",
            "quality_confidence": self.quality_confidence,
            "parts": [dict(part) for part in self.parts],
            "processing_time_ms": round(self.processing_time_ms, 1) if self.processing_time_ms is not None else None,
            "analysis": dict(self.analysis),
            "manual_override": self.manual_override,
            "manual_grade": self.manual_grade,
            "review_timestamp": self.review_timestamp,
            "reviewer": self.reviewer,
            "review_source": self.review_source,
        }


class SessionStatistics:
    """Event-based Fish counters for the current operator session."""

    def __init__(self) -> None:
        self._counts = {name: 0 for name in CLASS_NAMES}
        self._quality_counts = {name: 0 for name in QUALITY_COUNTER_NAMES}

    def reset(self) -> None:
        self._counts = {name: 0 for name in CLASS_NAMES}
        self._quality_counts = {name: 0 for name in QUALITY_COUNTER_NAMES}

    @staticmethod
    def _quality_bucket(quality: str | None) -> str:
        """Keep every counted Fish in exactly one supported quality bucket."""

        return quality if quality in QUALITY_COUNTER_NAMES else "Ungraded"

    def _assert_quality_invariant(self) -> None:
        total = sum(self._counts.values())
        if sum(self._quality_counts.values()) != total or any(value < 0 for value in self._quality_counts.values()):
            raise RuntimeError("Quality counters must be non-negative and sum exactly to the counted Fish total.")

    def record(self, event: InspectionEvent) -> None:
        if event.final_class not in self._counts:
            return
        self._counts[event.final_class] += 1
        quality = self._quality_bucket(event.quality)
        self._quality_counts[quality] += 1
        self._assert_quality_invariant()

    def snapshot(self) -> dict[str, int]:
        result = dict(self._counts)
        result["total"] = sum(result.values())
        return result

    def quality_snapshot(self) -> dict[str, int]:
        return dict(self._quality_counts)

    def reclassify(self, previous: str | None, current: str | None) -> None:
        """Move one already-counted fish between quality buckets exactly once."""

        old_name, new_name = self._quality_bucket(previous), self._quality_bucket(current)
        if old_name == new_name:
            return
        if self._quality_counts[old_name] <= 0:
            raise RuntimeError(f"Cannot reclassify a Fish from empty quality bucket {old_name!r}.")
        self._quality_counts[old_name] -= 1
        self._quality_counts[new_name] += 1
        self._assert_quality_invariant()


class TrackingManager:
    """Record each verified identity once, on grade lock or a qualifying crossing."""

    def __init__(self, config: TrackingConfig | None = None) -> None:
        self.config = config or TrackingConfig()
        self._lock = RLock()
        self._tracks: dict[int, TrackState] = {}
        # Expiring a live track must not make its completed event countable
        # again. This identity guard outlives the bounded display archive.
        self._counted_track_ids: set[int] = set()
        # Lifecycle decisions outlive live-track expiry and the bounded UI
        # archive. Retain counted records too so late Ungraded completion can
        # update the same durable event even after display eviction.
        self._locked_grades: dict[int, QualitySummary] = {}
        self._events_by_track: dict[int, InspectionEvent] = {}
        self._saved_retired: set[int] = set()
        self._history: deque[InspectionEvent] = deque(maxlen=self.config.history_limit)
        # Keep a bounded session archive for the history page and file exports;
        # ``_history`` stays intentionally compact for the live dashboard.
        self._archive: deque[InspectionEvent] = deque(maxlen=SESSION_ARCHIVE_LIMIT)
        self._statistics = SessionStatistics()
        # Persistence is optional at the domain layer.  Listeners receive a
        # serializable snapshot only after the in-memory event mutation has
        # completed, so a database error can never interrupt conveyor counting.
        self._event_listeners: list[Callable[[str, dict[str, object]], None]] = []

    def add_event_listener(self, listener: Callable[[str, dict[str, object]], None]) -> None:
        """Subscribe to completed-event create/update/review snapshots."""

        if not callable(listener):
            raise TypeError("An inspection event listener must be callable.")
        with self._lock:
            if listener not in self._event_listeners:
                self._event_listeners.append(listener)

    def remove_event_listener(self, listener: Callable[[str, dict[str, object]], None]) -> None:
        with self._lock:
            self._event_listeners = [registered for registered in self._event_listeners if registered != listener]

    def _notify_event_listeners(self, action: str, event: InspectionEvent) -> None:
        with self._lock:
            listeners = tuple(self._event_listeners)
        payload = event.to_dict()
        for listener in listeners:
            try:
                listener(action, dict(payload))
            except Exception as exc:  # pragma: no cover - defensive integration boundary
                LOGGER.exception("Inspection event listener failed for %s / track %s: %s", action, event.track_id, exc)

    def reset_session(self) -> None:
        """Clear statistics and active tracks to avoid stale post-reset crossings."""

        with self._lock:
            self._tracks.clear()
            self._counted_track_ids.clear()
            self._locked_grades.clear()
            self._events_by_track.clear()
            self._saved_retired.clear()
            self._history.clear()
            self._archive.clear()
            self._statistics.reset()

    def reset_active_tracks(self) -> None:
        """Clear transient identities without changing production history or totals."""

        with self._lock:
            self._tracks.clear()

    def _crossed(self, previous: tuple[float, float], current: tuple[float, float], frame_size: tuple[int, int]) -> bool:
        return self.config.crossed(previous, current, frame_size)

    def _downstream(self, center: tuple[float, float], frame_size: tuple[int, int]) -> bool:
        """Whether a pending crossing still belongs to the configured exit side."""

        axis = 0 if self.config.line_orientation == "vertical" else 1
        line = frame_size[axis] * self.config.line_position
        if self.config.conveyor_direction in {"left_to_right", "top_to_bottom"}:
            return center[axis] >= line
        return center[axis] <= line

    @staticmethod
    def _event_analysis(
        track: TrackState,
        *,
        conveyor_timing: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """Merge grade evidence with non-claiming persistent-track diagnostics."""

        result = dict(track.quality_analysis)
        trace = dict(result.get("quality_trace") or {})
        trace["first_persistent_detection"] = (result.get("live_evidence") or {}).get(
            "first_detection_monotonic", track.created_at)
        if track.crossed_at is not None:
            trace["line_crossed"] = track.crossed_at
        result["quality_trace"] = trace
        if not track.grade_locked and not result.get("verdict_reason_code"):
            result.update(verdict_status="NEEDS_REVIEW", final_grade="Ungraded",
                          verdict_reason_code="UG_NO_GRADING_EVIDENCE",
                          reason_codes=["UG_NO_GRADING_EVIDENCE"],
                          verdict_reason_text="Confirmed crossing without usable grading evidence.")
        from src.inference.final_verdict import publish
        publish(result, track.quality, track.quality_confidence)
        result["track_stability"] = {
            "track_id": track.track_id,
            "number_of_frames": track.lifetime_detection_frames,
            "track_lifetime_detection_frames": track.lifetime_detection_frames,
            "classification_evidence_frames": len(track.observations),
            "number_of_frames_note": "Tracked Model 1 detection frames; this is separate from the bounded classification evidence window.",
            "first_seen_monotonic": track.created_at,
            "last_seen_monotonic": track.last_seen,
            "track_duration_seconds": max(0.0, track.last_seen - track.created_at),
            "finalized_state": "counted" if track.counted else "active",
            "lifecycle": track.lifecycle,
            "confirmation_reason": track.confirmation_reason,
            "native_track_id": track.native_track_id,
            "detection_index": track.detection_index,
            "fish_number": track.fish_number,
        }
        if conveyor_timing is not None:
            # The count-line decision is final. Later Model 2 refreshes may
            # update quality evidence, but must never rewrite this elapsed time.
            result["conveyor_timing"] = dict(conveyor_timing)
        from src.api.live_audit import grade_audit
        result["inspection_audit"] = grade_audit(result)
        return result

    def _conveyor_timing(self, track: TrackState, decision_timestamp: float, *, at_line: bool) -> dict[str, object]:
        """Describe elapsed tracked time without claiming a physical conveyor SLA."""

        elapsed_seconds = max(0.0, decision_timestamp - track.created_at)
        deadline = self.config.decision_deadline_seconds
        if deadline is None:
            deadline_status = "not_configured"
        elif elapsed_seconds <= deadline:
            deadline_status = "met"
        else:
            deadline_status = "missed"
        return {
            "first_detection_to_decision_ms": round(elapsed_seconds * 1000.0, 1),
            "decision_deadline_seconds": deadline,
            "deadline_status": deadline_status,
            "measurement_scope": (
                "Elapsed monotonic time from the first persistent Model 1 detection "
                + ("to the virtual count-line decision; not physical entry or actuator confirmation."
                   if at_line else "to the accepted grading verdict, independent of line crossing.")
            ),
        }

    @staticmethod
    def _valid_detection(detection: Detection, timestamp: float) -> bool:
        """Reject malformed tracker output before it can create domain state."""

        def finite_number(value: object) -> bool:
            return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)

        def valid_box(value: object) -> bool:
            return (
                isinstance(value, (tuple, list)) and len(value) == 4
                and all(finite_number(coordinate) for coordinate in value)
                and value[2] > value[0] and value[3] > value[1]
            )

        if not isinstance(detection, Detection):
            return False
        if detection.lifecycle not in (None, FishLifecycle.CONFIRMED):
            return False
        if (not isinstance(detection.class_id, Integral) or isinstance(detection.class_id, bool)
                or detection.class_id != 0 or detection.class_name != "Fish"):
            return False
        if (not isinstance(detection.track_id, Integral) or isinstance(detection.track_id, bool)
                or detection.track_id <= 0):
            return False
        if not finite_number(detection.confidence) or not 0 <= detection.confidence <= 1:
            return False
        if not valid_box(detection.bbox):
            return False
        confirmation = detection.confirmation
        return confirmation is None or (
            isinstance(confirmation, DetectionConfirmation)
            and valid_box(confirmation.bbox)
            and finite_number(confirmation.confidence) and 0 <= confirmation.confidence <= 1
            and finite_number(confirmation.timestamp) and confirmation.timestamp <= timestamp
        )

    def acknowledge_retirement(self, record: dict) -> None:
        """Release full evidence only after SQLite committed the final live snapshot."""
        analysis = record.get("analysis") or {}
        if not (analysis.get("live_evidence") or {}).get("retired"):
            return
        key = record.get("track_id")
        with self._lock:
            current = self._events_by_track.get(key)
            if (current is not None and current.timestamp == record.get("timestamp")
                    and current.quality == record.get("quality")
                    and current.analysis.get("live_evidence") == analysis["live_evidence"]):
                self._saved_retired.add(key)

    def prune_live_cache(self, retained: set[int]) -> None:
        """The live verifier never recycles expired IDs. Keep session counts and locks
        through recovery and late work. Offload only acknowledged historical evidence.
        """
        with self._lock:
            for key in self._locked_grades.keys() - retained:
                # A counted grade can be restored from its event until offloaded.
                del self._locked_grades[key]
            if not self._saved_retired:
                return
            expired = self._saved_retired - retained - {e.track_id for e in self._history}
            if expired:
                self._archive = deque((e for e in self._archive if e.track_id not in expired),
                                      maxlen=SESSION_ARCHIVE_LIMIT)
                for key in expired:
                    self._events_by_track.pop(key, None)
                self._saved_retired.difference_update(expired)

    def _restore_counted_track(self, track: TrackState) -> None:
        """Keep a returning ID finalized even after its live state timed out."""

        track.counted = True
        event = self._events_by_track.get(track.track_id)
        if event is not None:
            track.fish_number = event.fish_number
            track.final_class = event.final_class
            track.final_confidence = event.final_confidence
            track.quality = event.quality
            track.quality_confidence = event.quality_confidence
            track.quality_parts = tuple(dict(part) for part in event.parts)
            track.quality_analysis = dict(event.analysis)

    def _replace_event(self, event: InspectionEvent) -> None:
        """Replace one session record without appending or counting it again."""
        self._events_by_track[event.track_id] = event
        self._history = deque(
            (event if item.track_id == event.track_id else item for item in self._history),
            maxlen=self.config.history_limit,
        )
        self._archive = deque(
            (event if item.track_id == event.track_id else item for item in self._archive),
            maxlen=SESSION_ARCHIVE_LIMIT,
        )

    def _apply_grade(self, track, grade, notifications):
        track_id = track.track_id
        previous_quality = track.quality
        was_locked = track.grade_locked
        direct_rejection = (not (track.counted and was_locked) and grade is not None and is_model1_rejection(grade)
                            and track.quality_analysis.get("verdict_source") != MODEL1_DIRECT_REJECTION)
        if grade is not None:
            track.set_grade(grade)
        rejection_update = direct_rejection or (was_locked and track.quality != previous_quality
            and track.quality_analysis.get("verdict_source") == ANATOMICAL_REJECTION)
        if track.grade_locked and (rejection_update or track_id not in self._locked_grades):
            self._locked_grades[track_id] = QualitySummary(
                track_id, track.quality, track.quality_confidence,
                track.quality_parts, track.quality_votes, track.quality_analysis,
            )
        if track.counted and grade is not None and not was_locked:
            if previous_quality != track.quality:
                self._statistics.reclassify(previous_quality, track.quality)
            event = self._events_by_track[track_id]
            current_analysis = self._event_analysis(track)
            # A direct decision has no weighted verdict. Keeping an
            # older fusion payload made readers restore its old grade.
            analysis = current_analysis if direct_rejection else {**event.analysis, **current_analysis}
            analysis["quality_trace"] = {**event.analysis.get("quality_trace", {}), **current_analysis["quality_trace"]}
            # A provisional pair and its reasons belong to exactly one
            # grading observation. An unavailable refresh clears them.
            for field in ("provisional_grade", "provisional_score", "verdict_reason_code",
                          "verdict_reason_text", "reason_codes"):
                if field not in current_analysis:
                    analysis.pop(field, None)
            # Metadata captured at counting/review time stays attached
            # when an Ungraded result later receives its final grade.
            for key in ("conveyor_timing", "inspection_trigger", "structural_evidence", "best_frame", "thumbnail"):
                if key in event.analysis:
                    analysis[key] = event.analysis[key]
            if "inspection_audit" in analysis and "conveyor_timing" in analysis:
                analysis["inspection_audit"]["conveyor_timing"] = analysis["conveyor_timing"]
            updated_event = replace(
                event, quality=track.quality,
                quality_confidence=track.quality_confidence,
                parts=track.quality_parts, analysis=analysis,
            )
            if updated_event != event:
                self._replace_event(updated_event)
                notifications.append(("updated", updated_event))

    def _create_inspection(self, track: TrackState, notifications, now: float, *, at_line=False,
                           event_timestamp=None, processing_time_ms=None, event_metadata=None) -> InspectionEvent:
        """Called under the tracker lock. One identity owns one number and one creation."""
        if track.track_id in self._counted_track_ids or not (track.grade_locked or at_line):
            raise RuntimeError("Inspection creation requires a new, eligible track.")
        metadata = event_metadata(track) if event_metadata else {}
        track.final_class, track.final_confidence = track.aggregate_classification()
        track.counted = True
        track.fish_number = len(self._counted_track_ids) + 1
        track.pending_crossing = track.pending_line_crossing = False
        timing = self._conveyor_timing(track, now, at_line=at_line)
        analysis = self._event_analysis(track, conveyor_timing=timing)
        analysis["quality_trace"]["inspection_created"] = monotonic()
        analysis.update(metadata)
        analysis["inspection_trigger"] = "directional_crossing" if at_line else "final_verdict"
        event = InspectionEvent(
            track_id=track.track_id, fish_number=track.fish_number,
            timestamp=event_timestamp or utc_now(), final_class=track.final_class,
            final_confidence=track.final_confidence, decision="COUNTED", bbox=track.bbox,
            quality=track.quality, quality_confidence=track.quality_confidence,
            parts=track.quality_parts, processing_time_ms=processing_time_ms, analysis=analysis,
        )
        self._counted_track_ids.add(track.track_id)
        self._history.appendleft(event)
        self._archive.appendleft(event)
        self._events_by_track[track.track_id] = event
        self._statistics.record(event)
        notifications.append(("created", event))
        return event

    def accept_evidence(self, grade: QualitySummary, *, confirmation: tuple[Detection, float, bool] | None = None,
                        decision_timestamp: float | None = None, processing_time_ms: float | None = None) -> bool:
        """Apply one source-bound delayed result without simulating a detection."""
        if grade.quality in LOCKABLE_GRADE_NAMES and not is_lockable_verdict(grade, require_temporal_evidence=True):
            return False
        notifications = []
        with self._lock:
            track = self._tracks.get(grade.track_id)
            if track is None and confirmation is not None and grade.track_id not in self._counted_track_ids:
                # A delayed verdict can itself confirm a candidate. Use the verifier's
                # latest real observation without advancing any other track.
                detection, observed_at, visible = confirmation
                if (detection.track_id != grade.track_id or detection.lifecycle != FishLifecycle.CONFIRMED
                        or not self._valid_detection(detection, observed_at)):
                    return False
                track = TrackState.from_detection(detection, observed_at)
                track.native_track_id = detection.native_track_id
                track.detection_index = detection.detection_index
                track.temporarily_lost = not visible
                self._tracks[grade.track_id] = track
            if track is None:
                event = self._events_by_track.get(grade.track_id)
                if event is None or event.quality in LOCKABLE_GRADE_NAMES:
                    return False
                evidence = event.analysis.get("track_stability", {})
                last = evidence.get("last_seen_monotonic", 0.)
                track = TrackState.from_detection(Detection(0, "Fish", event.final_confidence,
                                                            event.bbox, event.track_id), last)
                self._restore_counted_track(track)
                track.created_at = evidence.get("first_seen_monotonic", last)
                track.lifetime_detection_frames = evidence.get("track_lifetime_detection_frames", 1)
                track.confirmation_reason = evidence.get("confirmation_reason")
                track.native_track_id = evidence.get("native_track_id")
                track.detection_index = evidence.get("detection_index")
            if track.grade_locked:
                return False
            self._apply_grade(track, grade, notifications)
            if track.grade_locked and not track.counted:
                self._create_inspection(track, notifications,
                    track.last_seen if decision_timestamp is None else decision_timestamp,
                    processing_time_ms=processing_time_ms)
        for action, event in notifications:
            self._notify_event_listeners(action, event)
        return True

    def _qualifying_crossing(self, track: TrackState, frame_size: tuple[int, int]) -> bool:
        """Fallback for a verified fish with no accepted grade at the line."""
        if track.previous_center is None:
            return False
        band = self.config.line_hysteresis
        if band:
            track.armed |= self.config.distance(track.previous_center, frame_size) <= -band
            distance = self.config.distance(track.current_center, frame_size)
            crossed = track.armed and distance >= band
            if distance < band:
                track.pending_crossing = track.pending_line_crossing = False
        else:
            crossed = self._crossed(track.previous_center, track.current_center, frame_size)
        if crossed:
            track.pending_crossing = True
        elif not self._downstream(track.current_center, frame_size):
            track.pending_crossing = track.pending_line_crossing = False
        return (track.current_confidence >= self.config.counting_confidence_threshold
                and (track.pending_crossing or track.pending_line_crossing))

    def update(
        self,
        detections: Iterable[Detection],
        frame_size: tuple[int, int],
        timestamp: float | None = None,
        event_timestamp: str | None = None,
        grades: dict[int, QualitySummary] | None = None,
        processing_time_ms: float | None = None,
        retained_track_ids: set[int] | None = None,
        event_metadata: Callable[[TrackState], dict] | None = None,
    ) -> list[InspectionEvent]:
        now = monotonic() if timestamp is None else timestamp
        notifications: list[tuple[str, InspectionEvent]] = []
        with self._lock:
            self._tracks = {
                track_id: track
                for track_id, track in self._tracks.items()
                if (track_id in retained_track_ids if retained_track_ids is not None
                    else now - track.last_seen <= self.config.track_timeout)
            }
            # Defensive deduplication: retain the strongest detection if a tracker
            # ever emits the same identity more than once in one frame.
            tracked_detections: dict[int, Detection] = {}
            for detection in detections:
                if not self._valid_detection(detection, now):
                    continue
                previous = tracked_detections.get(detection.track_id)
                if previous is None or detection.confidence > previous.confidence:
                    tracked_detections[detection.track_id] = detection
            for track_id, track in self._tracks.items():
                track.temporarily_lost = track_id not in tracked_detections

            events: list[InspectionEvent] = []
            for track_id, detection in tracked_detections.items():
                if track_id in self._counted_track_ids and track_id not in self._events_by_track:
                    # A stale delivery cannot resurrect an archived physical identity.
                    continue
                grade = (grades or {}).get(track_id)
                if (detection.lifecycle == FishLifecycle.CONFIRMED and grade is not None
                        and grade.quality in LOCKABLE_GRADE_NAMES
                        and not is_lockable_verdict(grade, require_temporal_evidence=True)):
                    grade = None
                track = self._tracks.get(track_id)
                if track is None:
                    track = TrackState.from_detection(detection, now)
                    self._tracks[track_id] = track
                    if track_id in self._counted_track_ids:
                        self._restore_counted_track(track)
                    locked = self._locked_grades.get(track_id)
                    if locked is not None:
                        # Restore the original decision before considering a
                        # returning fish's current prediction.
                        track.quality = None
                        track.set_grade(locked)
                else:
                    track.observe(detection, now, self.config.evidence_limit)
                track.native_track_id = detection.native_track_id
                track.detection_index = detection.detection_index
                crossing = track.crossed_at is None and self._qualifying_crossing(track, frame_size)
                if crossing:
                    track.crossed_at = now
                    if track.counted and track_id in self._events_by_track:
                        previous = self._events_by_track[track_id]
                        trace = previous.analysis.get("quality_trace") or {}
                        if "line_crossed" not in trace:
                            updated = replace(previous, analysis={**previous.analysis,
                                "quality_trace": {**trace, "line_crossed": now}})
                            self._replace_event(updated)
                            # Persist this telemetry with the existing retirement update.
                            # A crossing after lock must never create another delivery.
                self._apply_grade(track, grade, notifications)
                if track.counted:
                    continue
                if not track.grade_locked and not crossing:
                    continue
                events.append(self._create_inspection(track, notifications, now, at_line=not track.grade_locked,
                    event_timestamp=event_timestamp, processing_time_ms=processing_time_ms, event_metadata=event_metadata))
        for action, event in notifications:
            self._notify_event_listeners(action, event)
        return events

    def active_tracks(self) -> list[dict[str, object]]:
        with self._lock:
            return [self._tracks[track_id].to_dict() for track_id in sorted(self._tracks)]

    def history(self) -> list[dict[str, object]]:
        with self._lock:
            return [event.to_dict() for event in self._history]

    def latest_event(self) -> dict[str, object] | None:
        with self._lock:
            return self._history[0].to_dict() if self._history else None

    def archive_history(self) -> list[dict[str, object]]:
        """Return the bounded current-session archive, newest event first."""

        with self._lock:
            return [event.to_dict() for event in self._archive]

    def archive_counts(self) -> tuple[int, int]:
        """Count archive and unreviewed entries without serializing events."""
        with self._lock:
            return len(self._archive), sum(
                1 for event in self._archive
                if isinstance(event.analysis, dict)
                and requires_human_review(event.analysis)
                and not event.manual_override
            )

    def review_queue(self, *, include_reviewed: bool = False) -> list[dict[str, object]]:
        """Return fish whose original AI verdict needs operator review."""

        with self._lock:
            values = []
            for event in self._archive:
                analysis = event.analysis
                needs_review = requires_human_review(analysis)
                if needs_review and (include_reviewed or not event.manual_override):
                    values.append(event.to_dict())
            return values

    def apply_manual_review(self, track_id: int, manual_grade: str | None, *, reviewer: str | None = None,
                            review_timestamp: str | None = None, notify: bool = True) -> dict[str, object]:
        """Store an operator's final grade without changing the AI verdict."""

        if manual_grade is not None and manual_grade not in MANUAL_GRADE_NAMES:
            raise ValueError(f"manual_grade must be one of: {', '.join(MANUAL_GRADE_NAMES)}.")
        with self._lock:
            found = False
            review_time = (review_timestamp or datetime.now().astimezone().isoformat(timespec="seconds")) if manual_grade is not None else None
            def reviewed(event: InspectionEvent) -> InspectionEvent:
                nonlocal found
                if event.track_id != track_id:
                    return event
                found = True
                return replace(
                    event,
                    manual_override=manual_grade is not None,
                    manual_grade=manual_grade,
                    review_timestamp=review_time,
                    reviewer=reviewer if manual_grade is not None else None,
                    review_source="operator" if manual_grade is not None else None,
                )

            self._history = deque((reviewed(event) for event in self._history), maxlen=self.config.history_limit)
            self._archive = deque((reviewed(event) for event in self._archive), maxlen=SESSION_ARCHIVE_LIMIT)
            if not found:
                raise KeyError(track_id)
            for event in self._archive:
                if event.track_id == track_id:
                    reviewed_event = event
                    break
            else:
                reviewed_event = None
            # Defensive fallback for a very small archive limit.
            if reviewed_event is None:
                raise KeyError(track_id)
            self._events_by_track[track_id] = reviewed_event
        if notify:
            self._notify_event_listeners("reviewed", reviewed_event)
        return reviewed_event.to_dict()

    def attach_surface(self, track_id, frame_id, updates, elapsed):
        """A delayed diagnostic can enrich only the exact observation that produced it."""
        def merge(analysis):
            if (analysis.get("inspection_source") or {}).get("frame_id") != frame_id:
                return None
            return {**analysis, **updates, "performance": {**analysis.get("performance", {}),
                    "structural_damage_ms": round(elapsed * 1000, 3), "structural_damage_scope": "background"}}

        with self._lock:
            track = self._tracks.get(track_id)
            active = merge(track.quality_analysis) if track else None
            if active is not None:
                track.quality_analysis = active
            locked = self._locked_grades.get(track_id)
            refreshed = merge(locked.analysis) if locked else None
            if refreshed is not None:
                self._locked_grades[track_id] = replace(locked, analysis=refreshed)
            event = self._events_by_track.get(track_id)
            enriched = merge(event.analysis) if event else None
            if enriched is not None:
                event = replace(event, analysis=enriched)
                self._replace_event(event)
        if enriched is not None:
            self._notify_event_listeners("updated", event)
        return active is not None or enriched is not None

    def update_event_analysis(self, track_id: int, updates: dict[str, object]) -> dict[str, object] | None:
        """Add finalized metadata (for example one saved best crop) to an event.

        This does not alter the original AI verdict, quality counters, or any
        manual review fields. Later live grade refreshes retain the same values
        through the normal event replacement path.
        """

        with self._lock:
            found: InspectionEvent | None = None

            def merge(event: InspectionEvent) -> InspectionEvent:
                nonlocal found
                if event.track_id != track_id:
                    return event
                analysis = dict(event.analysis)
                analysis.update(updates)
                result = replace(event, analysis=analysis)
                found = result
                return result

            self._history = deque((merge(event) for event in self._history), maxlen=self.config.history_limit)
            self._archive = deque((merge(event) for event in self._archive), maxlen=SESSION_ARCHIVE_LIMIT)
            if found is not None:
                self._events_by_track[track_id] = found
        if found is not None:
            self._notify_event_listeners("updated", found)
            return found.to_dict()
        return None

    def counters(self) -> dict[str, int]:
        with self._lock:
            return self._statistics.snapshot()

    def is_counted(self, track_id: int) -> bool:
        """Keep a finalized identity closed even when its live state expired."""
        with self._lock:
            return track_id in self._counted_track_ids

    def is_grade_locked(self, track_id: int) -> bool:
        """Query a lifecycle decision even while its live track is absent."""
        with self._lock:
            return track_id in self._locked_grades

    def locked_grade(self, track_id: int) -> str | None:
        with self._lock:
            grade = self._locked_grades.get(track_id)
            return grade.quality if grade is not None else None

    def quality_counters(self) -> dict[str, int]:
        with self._lock:
            return self._statistics.quality_snapshot()


class InspectionState:
    """Synchronize API metadata shared by the camera and request threads."""

    def __init__(
        self,
        tracking_config: TrackingConfig | None = None,
        runtime_mode: str = WHOLE_FISH_MODE,
    ) -> None:
        self._lock = RLock()
        if runtime_mode not in {WHOLE_FISH_MODE, PART_PREVIEW_MODE}:
            raise ValueError(f"Unsupported runtime mode: {runtime_mode}")
        self.runtime_mode = runtime_mode
        self.model_task = "part_segmentation" if runtime_mode == PART_PREVIEW_MODE else "whole_fish_detection"
        self.inspection_status = "stopped"
        self.camera_status = "disconnected"
        self.model_status = "checking"
        self.segmenter_status = "checking"
        self.tracker_status = "disabled" if runtime_mode == PART_PREVIEW_MODE else "checking"
        self.message = "Inspection is stopped."
        self.fps = 0.0
        self.model_name: str | None = None
        self.weights_path: str | None = None
        self.segmenter_name: str | None = None
        self.segmenter_weights_path: str | None = None
        self.segmenter_message = "Model 2 status is checking."
        self.confidence_threshold = 0.50
        self.quality_confidence_threshold = 0.25
        self.detections: list[Detection] = []
        self.tracking = TrackingManager(tracking_config)
        self.frame_jpeg: bytes | None = None
        self.frame_version = 0
        self._frame_generation = 0
        self._session_frame_base = 0
        self._started_monotonic: float | None = None
        self._capturing_seconds = 0.0
        self.frame_size: tuple[int, int] | None = None
        self.session_started_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self.display_settings = {
            # The deployed Model 2 is a detector, so it has boxes rather than
            # segmentation masks. This switch controls a translucent fill of
            # those measured part boxes and does not claim to be a mask.
            "part_overlays": False,
            "fish_ids": True,
            "grades": True,
            "confidence": True,
            "features": False,
            "damage_overlays": False,
            "fish_measurements": False,
            "fish_brightness": False,
            "fish_texture": False,
            "outlines": True,
            "fish_masks": False,
            # Developer-only Model 2 trace layers. They are inert until the
            # runtime diagnostics endpoint explicitly enables debug capture.
            "model2_raw_boxes": False,
            "model2_associated_boxes": False,
            "model2_rejected_boxes": False,
            "model2_labels": False,
            "roi_boundary": False,
        }

    def set_model(self, status: str, model_name: str | None, weights_path: str | None, message: str) -> None:
        with self._lock:
            self.model_status = status
            self.model_name = model_name
            self.weights_path = weights_path
            self.message = message

    def set_segmenter(self, status: str, model_name: str | None, weights_path: str | None, message: str) -> None:
        with self._lock:
            self.segmenter_status = status
            self.segmenter_name = model_name
            self.segmenter_weights_path = weights_path
            self.segmenter_message = message

    def mark_tracker_ready(self) -> None:
        """Report a successfully initialized whole-fish tracker before capture starts."""

        with self._lock:
            if self.runtime_mode == WHOLE_FISH_MODE:
                self.tracker_status = "ready"

    def begin_start(self) -> bool:
        with self._lock:
            if self.inspection_status in {"starting", "running", "stopping"}:
                return False
            self.inspection_status = "starting"
            self.camera_status = "connecting"
            if not self._capturing_seconds:
                self.session_started_at = datetime.now().astimezone().isoformat(timespec="seconds")
            self.tracker_status = "disabled" if self.runtime_mode == PART_PREVIEW_MODE else "starting"
            self.message = (
                "Opening the camera for raw part-model preview. Fish counting is disabled."
                if self.runtime_mode == PART_PREVIEW_MODE
                else "Opening the camera and tracker..."
            )
            self.fps = 0.0
            self.detections = []
            self.frame_jpeg = None
            self.frame_size = None
            self.tracking.reset_active_tracks()
            return True

    def mark_running(self) -> None:
        with self._lock:
            if self.inspection_status != "starting":
                return
            self.inspection_status = "running"
            self._started_monotonic = monotonic()
            self.camera_status = "connected"
            self.tracker_status = "disabled" if self.runtime_mode == PART_PREVIEW_MODE else "ready"
            self.message = (
                "Part-model preview is running. Whole-fish tracking, grading, and counting are disabled."
                if self.runtime_mode == PART_PREVIEW_MODE
                else "Inspection is running."
            )

    def _pause_clock(self):
        if self._started_monotonic is not None:
            self._capturing_seconds += max(0., monotonic()-self._started_monotonic)
            self._started_monotonic = None

    def mark_stopping(self) -> None:
        with self._lock:
            self._pause_clock()
            if self.inspection_status != "errored":
                self.inspection_status = "stopping"
                self.message = "Stop requested; waiting for the camera and inference worker to finish."
                self.frame_jpeg = None

    def mark_stopped(self, message: str = "Inspection is stopped.") -> None:
        with self._lock:
            self._pause_clock()
            self.inspection_status = "stopped"
            self.camera_status = "disconnected"
            self.tracker_status = "disabled" if self.runtime_mode == PART_PREVIEW_MODE else "stopped"
            self.message = message
            self.fps = 0.0
            self.detections = []
            self.frame_jpeg = None
            self.frame_size = None

    def clear_transient_tracking(self) -> None:
        """Discard live-only IDs/detections while preserving completed counts and history."""

        with self._lock:
            self.tracking.reset_active_tracks()
            self.detections = []
            self.fps = 0.0

    def camera_gap(self, reason: str) -> None:
        with self._lock:
            if self.inspection_status in {"starting", "running"}:
                self.inspection_status = "starting"
                self._pause_clock()
                self.camera_status = "reconnecting"
                self.message = reason
                self._frame_generation += 1
                self.frame_jpeg = None
                self.fps = 0.

    def mark_error(self, message: str) -> None:
        with self._lock:
            self._pause_clock()
            self.inspection_status = "errored"
            self.camera_status = "error"
            self.tracker_status = "disabled" if self.runtime_mode == PART_PREVIEW_MODE else "error"
            self.message = message
            self.fps = 0.0
            self.detections = []
            self.frame_jpeg = None
            self.frame_size = None

    def report_tracker_error(self, message: str) -> None:
        with self._lock:
            self.tracker_status = "error"
            self.message = message

    def accept_quality_result(self, grade: QualitySummary, *, confirmation, decision_timestamp, processing_time_ms) -> bool:
        """Publish delayed evidence atomically with respect to status snapshots."""
        with self._lock:
            accepted = self.tracking.accept_evidence(grade, confirmation=confirmation,
                decision_timestamp=decision_timestamp, processing_time_ms=processing_time_ms)
            if accepted and confirmation is not None:
                detection, _, visible = confirmation
                if visible:
                    self.detections = [detection if d.track_id == grade.track_id else d for d in self.detections]
            return accepted

    def process_detections(
        self,
        detections: list[Detection],
        frame_size: tuple[int, int],
        timestamp: float | None = None,
        grades: dict[int, QualitySummary] | None = None,
        processing_time_ms: float | None = None,
        retained_track_ids: set[int] | None = None,
        event_metadata: Callable[[TrackState], dict] | None = None,
    ) -> list[InspectionEvent]:
        with self._lock:
            if self.runtime_mode != WHOLE_FISH_MODE:
                raise RuntimeError("Whole-fish detection processing is disabled in part-preview mode.")
            self.detections = list(detections)
            events = self.tracking.update(
                detections,
                frame_size,
                timestamp=timestamp,
                grades=grades,
                processing_time_ms=processing_time_ms,
                retained_track_ids=retained_track_ids,
                event_metadata=event_metadata,
            )
            self.tracker_status = "ready"
            if events:
                self.message = f"{len(events)} inspection event{'s' if len(events) != 1 else ''} completed."
            elif self.inspection_status == "running":
                self.message = "Inspection is running."
            return events

    def frame_generation(self) -> int:
        """Identify the current session's live-frame generation."""
        with self._lock:
            return self._frame_generation

    def publish_frame(self, frame_jpeg: bytes, fps: float, *, generation: int | None = None) -> None:
        with self._lock:
            # A stop or capture error can arrive while inference is completing.
            # Never publish that old frame after the lifecycle has moved on.
            if self.inspection_status != "running" or (generation is not None and generation != self._frame_generation):
                return
            self.frame_jpeg = frame_jpeg
            self.frame_version += 1
            self.fps = fps

    def set_frame_size(self, width: int, height: int) -> None:
        with self._lock:
            self.frame_size = (width, height) if width > 0 and height > 0 else None

    def set_confidence_threshold(self, value: float) -> None:
        if not 0.0 <= value <= 1.0:
            raise ValueError("Confidence threshold must be between 0 and 1.")
        with self._lock:
            self.confidence_threshold = value

    def set_quality_confidence_threshold(self, value: float) -> None:
        if not 0.0 <= value <= 1.0:
            raise ValueError("Quality confidence threshold must be between 0 and 1.")
        with self._lock:
            self.quality_confidence_threshold = value

    def validate_display_settings(self, updates: dict[str, bool]) -> dict[str, bool]:
        updates = dict(updates)
        # Let a browser with a cached pre-overlay UI update safely while the
        # server exposes the clearer ``part_overlays`` setting going forward.
        if "masks" in updates:
            if "part_overlays" in updates:
                raise ValueError("Use only one of masks or part_overlays in a display update.")
            updates["part_overlays"] = updates.pop("masks")
        allowed = set(self.display_settings)
        invalid = set(updates) - allowed
        if invalid:
            raise ValueError(f"Unsupported display setting(s): {', '.join(sorted(invalid))}.")
        if not all(isinstance(value, bool) for value in updates.values()):
            raise ValueError("Display settings must be boolean values.")
        if updates.get("fish_masks") and updates.get("outlines"):
            raise ValueError("Choose Bounding Boxes or Fish Masks, not both.")
        if updates.get("fish_masks"):
            updates["outlines"] = False
        elif updates.get("outlines"):
            updates["fish_masks"] = False
        return updates

    def set_display_settings(self, updates: dict[str, bool]) -> None:
        updates = self.validate_display_settings(updates)
        with self._lock:
            self.display_settings.update(updates)

    def current_display_settings(self) -> dict[str, bool]:
        with self._lock:
            return dict(self.display_settings)

    def reset_session(self) -> None:
        with self._lock:
            self.tracking.reset_session()
            self.detections = []
            self._frame_generation += 1
            self._session_frame_base = self.frame_version
            self._started_monotonic = monotonic() if self.inspection_status == "running" else None
            self._capturing_seconds = 0.0
            self.frame_jpeg = None
            self.fps = 0.0
            self.session_started_at = datetime.now().astimezone().isoformat(timespec="seconds")
            self.message = (
                "Part preview reset. Fish counting remains disabled."
                if self.runtime_mode == PART_PREVIEW_MODE
                else "Session statistics and active tracks were reset."
            )

    def frame(self) -> tuple[bytes | None, int]:
        with self._lock:
            return self.frame_jpeg, self.frame_version

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            latest_event = self.tracking.latest_event()
            if self.inspection_status == "errored" or self.tracker_status == "error":
                system_status = "error"
            elif self.model_status == "ready":
                system_status = "healthy"
            else:
                system_status = "attention"
            active_tracks = [row for row in self.tracking.active_tracks()
                             if row["lifecycle"] != FishLifecycle.TEMPORARILY_LOST]
            # The live result panel must follow a currently detected fish, not
            # wait until that fish crosses the virtual counting line.  Completed
            # events remain available as the fallback when no track is active.
            current_detection: dict[str, object] | None = None
            if active_tracks:
                current_detection = dict(
                    max(active_tracks, key=lambda track: float(track.get("last_seen_monotonic", 0.0)))
                )
                current_detection["live_track"] = True
            elif latest_event is not None:
                current_detection = dict(latest_event)
            counters = self.tracking.counters()
            elapsed_seconds = self._capturing_seconds
            if self._started_monotonic is not None:
                elapsed_seconds += max(0., monotonic() - self._started_monotonic)
            fish_per_minute = counters["total"] / elapsed_seconds * 60.0 if elapsed_seconds else 0.0
            archive_size, review_queue_count = self.tracking.archive_counts()
            return {
                "runtime_mode": self.runtime_mode,
                "model_task": self.model_task,
                "system_status": system_status,
                "inspection_status": self.inspection_status,
                "camera_status": self.camera_status,
                "model_status": self.model_status,
                "segmenter_status": self.segmenter_status,
                "tracker_status": self.tracker_status,
                "message": self.message,
                "fps": round(self.fps, 1),
                "active_model": self.model_name,
                "weights_path": self.weights_path,
                "segmenter_model": self.segmenter_name,
                "segmenter_weights_path": self.segmenter_weights_path,
                "segmenter_message": self.segmenter_message,
                "confidence_threshold": self.confidence_threshold,
                "quality_confidence_threshold": self.quality_confidence_threshold,
                "display_settings": dict(self.display_settings),
                "frame_size": list(self.frame_size) if self.frame_size else None,
                "session_started_at": self.session_started_at,
                "session_capture_seconds": round(elapsed_seconds, 3),
                "active_fish_count": len(active_tracks),
                "active_tracks": active_tracks,
                "latest_event": latest_event,
                "current_detection": current_detection,
                "detections": [detection.to_dict() for detection in self.detections],
                "counters": counters,
                "quality_counters": self.tracking.quality_counters(),
                "recent_history": self.tracking.history(),
                "archive_size": archive_size,
                "review_queue_count": review_queue_count,
                "system_performance": {
                    "fps": round(self.fps, 2),
                    "frames_published": self.frame_version - self._session_frame_base,
                    "fish_per_minute": round(fish_per_minute, 2),
                    "dropped_frames": None,
                    "dropped_frames_note": "Camera backend does not expose a reliable dropped-frame count.",
                },
                "tracking_config": self.tracking.config.to_dict(),
            }
