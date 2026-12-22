"""Per-identity scheduling and evidence accounting. No classification thresholds here."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path

import yaml


@dataclass(frozen=True)
class EvidencePolicy:
    maximum_wait_seconds: float
    crop_retry_budget: int
    crop_retry_interval_frames: int
    single_observation_mode: str
    inspection_distance_mm: float | None = None
    conveyor_speed_mm_s: float | None = None
    retained_frame_slots: int = 0
    crack_shadow: bool = False

    @property
    def transit_seconds(self):
        if self.inspection_distance_mm is None and self.conveyor_speed_mm_s is None:
            return None
        for value in (self.inspection_distance_mm, self.conveyor_speed_mm_s):
            if type(value) not in (float, int) or not isfinite(value) or value <= 0:
                raise ValueError("Set both inspection distance and conveyor speed to positive measured values")
        return self.inspection_distance_mm / self.conveyor_speed_mm_s

    @classmethod
    def read(cls):
        path = Path(__file__).resolve().parents[2] / "configs/live_evidence.yaml"
        policy = cls(**yaml.safe_load(path.read_text(encoding="utf8")))
        if type(policy.crack_shadow) is not bool:
            raise ValueError("crack_shadow must be a boolean")
        if type(policy.retained_frame_slots) is not int or not 0 <= policy.retained_frame_slots <= 256:
            raise ValueError("Use 0 to 256 retained frame slots")
        _ = policy.transit_seconds
        if (not isfinite(policy.maximum_wait_seconds) or policy.maximum_wait_seconds <= 0
                or type(policy.crop_retry_budget) is not int or policy.crop_retry_budget < 1
                or type(policy.crop_retry_interval_frames) is not int or policy.crop_retry_interval_frames < 1
                or policy.single_observation_mode != "audit_only"):
            raise ValueError("Invalid scheduling policy or unvalidated single-frame grading requested")
        return policy


@dataclass
class EvidenceTrail:
    first: float
    last: float | None = None
    first_attempt: float | None = None
    last_attempt: float | None = None
    previous_distance: float | None = None
    interval: float = 0.
    speed: float = 0.
    detections: int = 0
    attempts: int = 0
    results: int = 0
    skips: Counter = field(default_factory=Counter)
    regions: Counter = field(default_factory=Counter)
    best: dict = field(default_factory=dict)
    best_features: dict = field(default_factory=dict)
    recent_pixels: deque = field(default_factory=deque)
    last_result_frame: int = -1
    decision_observed: float | None = None
    last_result_at: float | None = None
    single_observation: dict | None = None
    feature_attempts: Counter = field(default_factory=Counter)
    crop_successes: Counter = field(default_factory=Counter)
    crop_retries: int = 0
    last_crop: int = -1
    crop_status: Counter = field(default_factory=Counter)
    waiting_since: float | None = None
    coalesced: int = 0
    terminal_reason: str | None = None
    deadline: float | None = None
    ambiguity_streak: int = 0
    recovery_attempted: bool = False
    previous_crack: dict | None = None
    history: deque = field(default_factory=lambda: deque(maxlen=32))

    def defer(self, when):
        """Keep one request per identity. Pixels always come from the next visible frame."""
        if self.waiting_since is None:
            self.waiting_since = when
            return True
        self.coalesced += 1
        return False

    def observe(self, now, distance):
        if self.last is not None and now > self.last:
            self.interval = now - self.last
            self.speed = (distance - self.previous_distance) / self.interval
        self.detections += 1
        self.previous_distance = distance
        self.last = now

    def near_decision(self, stride, batch_seconds):
        if self.deadline is not None and self.last is not None and self.last + batch_seconds >= self.deadline:
            return True
        if self.previous_distance is None or self.previous_distance >= 0 or self.speed <= 0:
            return False
        # How far could the fish travel before another real frame can be graded?
        return -self.previous_distance <= self.speed * max(self.interval * stride, batch_seconds)

    def due(self, stride, batch_seconds, max_wait, needs_more):
        if self.last_attempt is None:
            return True
        return (self.last - self.last_attempt >= max_wait
                or (needs_more and self.near_decision(stride, batch_seconds)))

    def mark_attempt(self, when):
        self.waiting_since = None
        if self.first_attempt is None:
            self.first_attempt = when
        self.last_attempt = when
        self.attempts += 1

    def record(self, frame_id, analysis, parts, *, received_at=None):
        if frame_id <= self.last_result_frame:
            return
        self.last_result_frame = frame_id
        self.results += 1
        self.last_result_at = received_at
        temporal = analysis.get("temporal_stability") or {}
        self.history.append(dict(analysis.get("quality_trace") or {}, frame_id=frame_id, received=received_at,
            evidence_frames=temporal.get("evidence_bearing_frame_count"),
            observation=temporal.get("current_observation"),
            complete=temporal.get("complete_observations"), temporal_ready=temporal.get("ready"),
            status=analysis.get("verdict_status"), reason=analysis.get("verdict_reason_code"),
            support=analysis.get("final_support", analysis.get("final_score")),
            pending=temporal.get("required_region_deficit")))
        if analysis.get("final_grade") in {"Class A", "Class B", "Class C", "Rejected"}:
            self.decision_observed = received_at
        assoc = (analysis.get("quality_inference") or {}).get("association") or {}
        self.history[-1].update(association=assoc.get("status"), association_reasons=assoc.get("reasons"),
                                required_ambiguous=assoc.get("required_regions_ambiguous"))
        if assoc.get("required_regions_ambiguous", assoc.get("ambiguous")):
            self.ambiguity_streak += 1
            self.previous_crack = None
        else:
            self.ambiguity_streak = 0
            self.recovery_attempted = False
        crop = assoc.get("crop_recovery") or {}
        if crop:
            self.crop_status[crop.get("reason") or crop.get("status") or "unknown"] += 1
            for item in crop.get("accepted") or ():
                region = item.get("region") if isinstance(item, dict) else item
                if region in {"Head", "Body"}:
                    self.crop_successes[region] += 1
            if crop.get("crop_bounds"):
                self.last_crop = frame_id
                self.crop_retries += 1
        if assoc.get("required_regions_ambiguous", assoc.get("ambiguous")):
            return
        for region in {getattr(part, "region", None) for part in parts} & {"Head", "Body", "Tail"}:
            confidence = max(float(p.confidence) for p in parts if getattr(p, "region", None) == region)
            self.regions[region] += 1
            if confidence > self.best.get(region, {}).get("confidence", -1):
                self.best[region] = dict(confidence=confidence, frame_id=frame_id)
        # Keep original source references and scalar evidence. A previous measurement
        # cannot silently overwrite a later physical finding or a calibration failure.
        fusion = analysis.get("supporting_feature_fusion") or {}
        if (analysis.get("temporal_stability") or {}).get("complete_observations") == 1:
            # Data for future validation. A provisional winner never unlocks a verdict.
            self.single_observation = dict(mode="audit_only", frame_id=frame_id,
                grade=analysis.get("provisional_grade"), support=analysis.get("provisional_score"),
                margin=analysis.get("grade_margin"), gates=analysis.get("reason_codes"),
                observed=analysis.get("observed_regions"), eligible_features=[
                    name for name, entry in (fusion.get("components") or {}).items()
                    if name != "model2" and entry.get("eligible")])
        if fusion.get("feature_observation_frame_id", frame_id) != frame_id:
            return
        for name, part in (fusion.get("components") or {}).items():
            if name == "model2":
                continue
            if part.get("calculation_status") == "measured":
                self.feature_attempts[name] += 1
            if not part.get("measurement_reliable"):
                continue
            rank = (bool(part.get("eligible")), part.get("measurement_reliability") or 0.)
            old = self.best_features.get(name)
            if old is None or rank > (old["eligible"], old["reliability"]):
                self.best_features[name] = dict(frame_id=frame_id, eligible=rank[0], reliability=rank[1],
                    source=part.get("measurement_source_id"), method=part.get("measurement_method"),
                    values={key:value for key,value in (part.get("raw_measurements") or {}).items()
                            if type(value) in (int, float) and isfinite(value)})

    def snapshot(self):
        return dict(first_detection_monotonic=self.first, last_detection_monotonic=self.last,
                    deadline_monotonic=self.deadline, terminal_reason=self.terminal_reason,
                    coalesced_requests=self.coalesced, recent_observations=list(self.history),
                    detection_observations=self.detections, first_attempt_monotonic=self.first_attempt,
                    model2_attempts=self.attempts, model2_results=self.results,
                    skipped=dict(self.skips), regional_observations=dict(self.regions),
                    best_assigned_parts=dict(self.best), crop_attempts=self.crop_retries,
                    crop_outcomes=dict(self.crop_status), crop_recovered_regions=dict(self.crop_successes),
                    last_result_at_monotonic=self.last_result_at, grade_received_monotonic=self.decision_observed,
                    single_observation_audit=self.single_observation,
                    measured_frames=dict(self.feature_attempts), best_reliable_measurements=dict(self.best_features))

    def remember_pixels(self, digest, limit):
        if digest in self.recent_pixels:
            return False
        self.recent_pixels.append(digest)
        while len(self.recent_pixels) > limit:
            self.recent_pixels.popleft()
        return True

