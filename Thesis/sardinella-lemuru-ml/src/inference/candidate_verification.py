"""Verify live inspection identities at the Model 1 association boundary."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
import logging
from math import isfinite
from time import monotonic

from src.api.domain import Detection, DetectionConfirmation, FishLifecycle, TrackingConfig, is_lockable_verdict


LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class CandidateVerificationConfig:
    minimum_observations: int = 3
    observation_window_seconds: float = 2.0
    minimum_duration_seconds: float = 0.08
    recovery_seconds: float = 1.5
    evidence_frames: int = 2
    part_confidence: float = 0.65
    roi: tuple[float, float, float, float] = (0., 0., 1., 1.)
    reject_confidence: float | None = None
    reject_observations: int = 3

    def __post_init__(self):
        if self.minimum_observations < 2 or self.evidence_frames < 1:
            raise ValueError("Candidate verification requires at least two detections and one corroborating frame.")
        times = (self.observation_window_seconds, self.minimum_duration_seconds, self.recovery_seconds)
        if (not all(isfinite(value) for value in times)
                or not 0 <= self.minimum_duration_seconds < self.observation_window_seconds
                or self.recovery_seconds <= 0):
            raise ValueError("Invalid candidate observation or recovery duration.")
        if not 0 <= self.part_confidence <= 1:
            raise ValueError("Candidate part confidence must be in [0, 1].")
        if self.reject_confidence is not None and not 0 <= self.reject_confidence <= 1:
            raise ValueError("Model 1 Rejected confidence must be in [0, 1].")
        if self.reject_observations < 1:
            raise ValueError("Model 1 Rejected needs at least one current observation.")
        if len(self.roi) != 4:
            raise ValueError("Inspection ROI requires four normalized coordinates.")
        left, top, right, bottom = self.roi
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Inspection ROI requires increasing normalized coordinates in [0, 1].")

    def rejection_threshold(self, detection_threshold):
        return None if self.reject_confidence is None else max(self.reject_confidence, detection_threshold)


def _area(box):
    return max(0., box[2] - box[0]) * max(0., box[3] - box[1])


def _intersection(a, b):
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _iou(a, b):
    intersection = _intersection(a, b)
    union = _area(a) + _area(b) - intersection
    return intersection / union if union else 0.


@dataclass
class _Candidate:
    first: Detection
    latest: Detection
    first_seen: float
    last_seen: float
    native_id: int | None
    previous: Detection | None = None
    previous_seen: float | None = None
    observation_times: deque = field(default_factory=deque)
    evidence_times: deque = field(default_factory=deque)
    reason: str | None = None
    crossing: bool = False
    armed: bool = False
    direction_samples: int = 0
    strong_samples: int = 0
    recovery_reason: str | None = None
    published: bool = False
    downstream_exit: bool = False
    lifetime_observations: int = 0
    reject_votes: deque = field(default_factory=deque)
    last_reject_frame: int = 0
    last_reject_foreground_frame: int | None = None
    rejection_foreground: dict | None = None

    def predicted_box(self, now):
        if self.previous is None or self.previous_seen == self.last_seen:
            return self.latest.bbox
        # Bound extrapolation. At a prolonged occlusion require spatial
        # corroboration rather than predicting arbitrarily far down the belt.
        steps = min(2., (now - self.last_seen) / (self.last_seen - self.previous_seen))
        dx, dy = (steps * (a - b) for a, b in zip(self.latest.center, self.previous.center))
        x1, y1, x2, y2 = self.latest.bbox
        return x1 + dx, y1 + dy, x2 + dx, y2 + dy


class CandidateFishIdentities:
    """Promote existing live associations using current owned evidence."""

    def __init__(self, config: CandidateVerificationConfig, conveyor: TrackingConfig):
        self.config = config
        self.conveyor = conveyor
        self.axis = 0 if conveyor.line_orientation == "vertical" else 1
        self.forward = conveyor.conveyor_direction in {"left_to_right", "top_to_bottom"}
        if not config.roi[self.axis] < conveyor.line_position < config.roi[self.axis + 2]:
            raise ValueError("The inspection counting line must lie inside the candidate ROI.")
        self.reset()

    def reset(self):
        self._states = {}
        self._pending_evidence = {}
        self._next_id = 1
        self._now = 0.
        self._continuous_capture = False
        self._changes = []
        self._current = set()
        self._frame = 0
        self._reject_threshold = self.config.reject_confidence
        self._priority = set()
        self._terminal = deque(maxlen=100)
        self._counts = Counter()

    def capture_continuity(self, continuous):
        # Only the acquisition worker can attest that intervening frames
        # actually arrived during a long inference. Replay timestamps alone
        # cannot distinguish GPU stalls from camera outages.
        self._continuous_capture = continuous

    def retained_ids(self):
        return set(self._states)

    def begin_quality_batch(self, identities):
        # Preserve only the single worker's source identities. An expired
        # identity must not participate in association with a subsequent fish.
        self._pending_evidence = {key: self._states[key] for key in identities if key in self._states}

    def end_quality_batch(self):
        pending, self._pending_evidence = self._pending_evidence, {}
        for key, state in pending.items():
            if key not in self._states:
                self._terminal_record(key, state)

    def priority_sample(self, identity):
        return identity in self._priority

    def has_rejected_label(self, detection):
        return (self._reject_threshold is not None and detection.model1_label == "Rejected"
                and detection.confidence >= self._reject_threshold)

    def _rejection_ready(self, identity, state):
        return (state is not None and identity in self._current
                and state.last_reject_frame == self._frame
                and len(state.reject_votes) >= self.config.reject_observations)

    def needs_rejection_foreground(self, identity, interval):
        """Attempt a bounded, independent foreground check when the label streak qualifies."""
        state = self._states.get(identity)
        if not self._rejection_ready(identity, state) or state.reason or state.evidence_times:
            return False
        last = state.last_reject_foreground_frame
        if last is not None and self._frame - last < interval:
            return False
        state.last_reject_foreground_frame = self._frame
        return True

    def corroborate_rejection_foreground(self, identity, evidence):
        state = self._states.get(identity)
        if evidence and self._rejection_ready(identity, state) and state.reason is None:
            state.rejection_foreground = evidence
            state.reason = "model1_rejected_with_isolated_foreground"

    def direct_rejection(self, identity):
        """Return evidence only for a currently visible, verified fish."""
        state = self._states.get(identity)
        if not self._rejection_ready(identity, state) or not state.reason:
            return None
        return {
            "label": "Rejected",
            "threshold": self._reject_threshold,
            "minimum_observations": self.config.reject_observations,
            "observations": len(state.reject_votes),
            "minimum_confidence": min(score for _, score in state.reject_votes),
            "latest_confidence": state.reject_votes[-1][1],
            "first_capture_monotonic": state.reject_votes[0][0],
            "last_capture_monotonic": state.reject_votes[-1][0],
            "fish_verification_reason": state.reason,
            "foreground_verification": state.rejection_foreground,
        }

    def _terminal_record(self, identity, state):
        if identity in self._pending_evidence:
            return
        lifetime = state.last_seen - state.first_seen
        if state.reason:
            lifecycle, reason = ((FishLifecycle.EXITED, "observed_downstream_exit") if state.downstream_exit
                                 else (FishLifecycle.FINALIZED, "recovery_window_elapsed"))
        else:
            lifecycle = FishLifecycle.DISCARDED
            if state.downstream_exit:
                reason = "downstream_exit_without_sufficient_fish_evidence"
            elif lifetime <= self.config.observation_window_seconds:
                reason = "transient_insufficient_fish_evidence"
                self._counts["suppressed_transient_detections"] += 1
            else:
                reason = "persistent_insufficient_fish_evidence"
        self._counts[lifecycle.value] += 1
        record = {"candidate_id": identity, "lifecycle": lifecycle, "reason": reason,
                  "first_seen_monotonic": state.first_seen, "last_seen_monotonic": state.last_seen,
                  "last_bbox": list(state.latest.bbox), "confidence": state.latest.confidence,
                  "observations": state.lifetime_observations,
                  "recent_corroborating_frames": len(state.evidence_times),
                  "observed_lifetime_seconds": round(lifetime, 3),
                  "observed_line_crossing": state.crossing}
        self._terminal.append(record)
        self._changes.append(record)
        if lifecycle == FishLifecycle.DISCARDED:
            LOGGER.info("Discarded fish candidate: %s", record)

    def _forward_exit(self, previous, current, roi):
        axis = self.axis
        old, new = previous.center[axis], current.center[axis]
        edge = roi[axis + 2] if self.forward else roi[axis]
        side = 1 - axis
        return (roi[side] <= current.center[side] <= roi[side + 2]
                and (old < edge <= new if self.forward else old > edge >= new))

    def _reaches_downstream_edge(self, previous, current, roi):
        # At the image boundary the center may never be observed outside.
        # Require visible movement into the downstream edge, not mere contact.
        axis = self.axis
        edge_index = axis + 2 if self.forward else axis
        movement = current.center[axis] - previous.center[axis]
        minimum_movement = .1 * (current.bbox[axis + 2] - current.bbox[axis])
        old, edge, new = previous.bbox[edge_index], roi[edge_index], current.bbox[edge_index]
        if self.forward:
            return movement >= minimum_movement and old < edge <= new
        return movement <= -minimum_movement and old > edge >= new

    def observe(self, detections, frame_size, *, minimum_confidence, timestamp=None):
        """Accept current tracker observations and conservatively recover lost IDs."""
        now = monotonic() if timestamp is None else timestamp
        if not isfinite(now) or (self._frame and now <= self._now):
            self._counts["stale_frames"] += 1
            return []
        previous_time = self._now
        self._now = now
        self._changes = []
        self._reject_threshold = self.config.rejection_threshold(minimum_confidence)
        self._frame += 1
        self._current.clear()
        self._priority.clear()
        for identity, state in list(self._states.items()):
            if (self._now - state.last_seen > self.config.recovery_seconds
                    and not (self._continuous_capture and state.last_seen == previous_time)):
                self._terminal_record(identity, self._states.pop(identity))

        width, height = frame_size
        roi = tuple(value * side for value, side in zip(self.config.roi, (width, height, width, height)))
        candidates = []
        for detection in sorted(detections, key=lambda item: item.confidence, reverse=True):
            if any(_iou(detection.bbox, other.bbox) >= .93 for other in candidates):
                if detection.confidence >= minimum_confidence:
                    self._counts["duplicate_boxes_suppressed"] += 1
                continue
            candidates.append(detection)

        # Match current native observations first. If ByteTrack changed its ID
        # or has not published one, require an unambiguous one-to-one spatial
        # match before carrying evidence forward.
        native_counts = Counter(item.track_id for item in candidates if item.track_id is not None)
        identities_by_native = defaultdict(list)
        for key, state in self._states.items():
            if state.native_id is not None:
                identities_by_native[state.native_id].append(key)
        predictions = {key: state.predicted_box(self._now) for key, state in self._states.items()}
        matches = {}
        claimed = set()
        for index, item in enumerate(candidates):
            if item.track_id is None or native_counts[item.track_id] != 1:
                continue
            possible = []
            for key in identities_by_native.get(item.track_id, ()):
                state = self._states[key]
                score = max(_iou(item.bbox, state.latest.bbox), _iou(item.bbox, predictions[key]))
                # The native tracker can follow a fast conveyor displacement.
                # Reject abrupt scale changes and distant recycled native IDs.
                dx, dy = (abs(a - b) for a, b in zip(item.center, state.latest.center))
                box = state.latest.bbox
                scale = _area(item.bbox) / _area(box)
                near = dx <= 1.75 * (box[2] - box[0]) and dy <= 1.75 * (box[3] - box[1])
                # Across a long compute stall, require actual spatial support.
                stale = self._now - state.last_seen > self.config.recovery_seconds
                axis, side = self.axis, 1-self.axis
                length = box[axis+2] - box[axis]
                advance = (item.center[axis] - state.latest.center[axis]) * (1 if self.forward else -1)
                lateral = abs(item.center[side] - state.latest.center[side])
                # Continuously acquired frames and an established trajectory
                # distinguish a slow GPU from a physical camera interruption.
                continuous_motion = (stale and self._continuous_capture and state.direction_samples > 0
                    and .75 <= scale <= 1.33 and 0 < advance <= .65*length
                    and lateral <= .12*(box[side+2] - box[side]))
                if .4 <= scale <= 2.5 and (score >= (.6 if stale else .15) or (near and not stale) or continuous_motion):
                    possible.append(key)
            if len(possible) == 1:
                matches[index] = possible[0]
                claimed.add(possible[0])

        options = {}
        for index, item in enumerate(candidates):
            if index in matches or item.confidence < minimum_confidence:
                continue
            choices = []
            for key, prediction in predictions.items():
                if key not in claimed:
                    score = max(_iou(item.bbox, prediction), _iou(item.bbox, self._states[key].latest.bbox))
                    state = self._states[key]
                    old = state.latest.bbox
                    axis, side = self.axis, 1 - self.axis
                    advance = (item.center[axis] - state.latest.center[axis]) * (1 if self.forward else -1)
                    lateral = abs(item.center[side] - state.latest.center[side])
                    length = old[axis + 2] - old[axis]
                    similar = all(.68 <= (item.bbox[i+2]-item.bbox[i])/(old[i+2]-old[i]) <= 1.47 for i in (0, 1))
                    # Fast, unambiguous displacement in the belt direction can
                    # have zero IoU. Never associate two competing trajectories.
                    fast = (state.last_seen == previous_time and similar and .1*length < advance <= 1.85*length
                            and lateral < .18*(old[side+2]-old[side]) and not state.downstream_exit
                            and (state.previous is None or state.direction_samples > 0))
                    if self._now - state.last_seen > self.config.recovery_seconds:
                        fast = False
                    if score >= .55 or fast:
                        choices.append((max(score, .54 if fast else 0.), key))
            if choices:
                options[index] = sorted(choices, reverse=True)
        contenders = Counter(key for choices in options.values() for _, key in choices)
        for index, choices in options.items():
            score, key = choices[0]
            if contenders[key] == 1 and (len(choices) == 1 or score - choices[1][0] >= .15):
                matches[index] = key

        for key, state in list(self._states.items()):
            if key not in matches.values() and self._now - state.last_seen > self.config.recovery_seconds:
                self._terminal_record(key, self._states.pop(key))

        output = []
        for index, item in enumerate(candidates):
            key = matches.get(index)
            state = self._states.get(key)
            if item.confidence < minimum_confidence:
                if state is not None and state.reason:
                    state.previous, state.previous_seen = state.latest, state.last_seen
                    state.latest, state.last_seen = item, self._now
                continue
            x, y = item.center
            inside = roi[0] <= x <= roi[2] and roi[1] <= y <= roi[3]
            exiting = state is not None and self._forward_exit(state.latest, item, roi)
            if not inside and not exiting:
                output.append(replace(item, track_id=None, lifecycle=FishLifecycle.CANDIDATE))
                continue
            if state is None:
                if index in options:
                    output.append(replace(item, track_id=None, lifecycle=FishLifecycle.CANDIDATE))
                    continue
                key = self._next_id
                self._next_id += 1
                state = self._states[key] = _Candidate(item, item, self._now, self._now, item.track_id)
                self._changes.append({"candidate_id": key, "reason": "new_observation"})
            else:
                if item.track_id != state.native_id or state.last_seen != previous_time:
                    state.recovery_reason = ("spatial_reassociation" if item.track_id != state.native_id else "short_gap")
                    self._counts["recoveries"] += 1
                    self._changes.append({"candidate_id": key, "reason": state.recovery_reason})
                distance = self.conveyor.distance(item.center, frame_size)
                previous = self.conveyor.distance(state.latest.center, frame_size)
                band = self.conveyor.line_hysteresis
                state.armed |= previous <= -band if band else previous < 0
                crossed = state.armed and distance >= band
                state.crossing = crossed and item.confidence >= self.conveyor.counting_confidence_threshold
                if distance - previous > .001:
                    state.direction_samples += 1
                elif distance - previous < -max(.005, band):
                    state.direction_samples = 0
                reaches_edge = exiting or self._reaches_downstream_edge(state.latest, item, roi)
                state.downstream_exit |= reaches_edge
                if (crossed and previous < band) or (state.reason is None and reaches_edge):
                    self._priority.add(key)
                state.previous, state.previous_seen = state.latest, state.last_seen
                state.latest, state.last_seen = item, self._now
                if item.track_id is not None:
                    state.native_id = item.track_id
            if item.model1_label == "Fish" and item.confidence >= max(minimum_confidence, self.conveyor.counting_confidence_threshold):
                state.strong_samples += 1
            state.lifetime_observations += 1
            state.observation_times.append(self._now)
            self._trim(state)
            self._current.add(key)
            output.append(replace(item, track_id=key, lifecycle=FishLifecycle.CANDIDATE
                                  if not state.published else FishLifecycle.CONFIRMED))
        self._observe_rejected_labels(output)
        return output

    def _observe_rejected_labels(self, detections):
        if self._reject_threshold is None:
            return
        for item in detections:
            if item.track_id is None:
                continue
            state = self._states[item.track_id]
            votes = state.reject_votes
            if (not self.has_rejected_label(item)
                    or any(other is not item and _iou(item.bbox, other.bbox) >= .3 for other in detections)):
                votes.clear()
                continue
            if state.last_reject_frame != self._frame - 1:
                votes.clear()
            while votes and votes[0][0] < self._now - self.config.observation_window_seconds:
                votes.popleft()
            if not votes or self._now > votes[-1][0]:
                votes.append((self._now, item.confidence))
            state.last_reject_frame = self._frame

    def _trim(self, state):
        cutoff = self._now - self.config.observation_window_seconds
        for times in (state.observation_times, state.evidence_times):
            while times and times[0] < cutoff:
                times.popleft()

    def corroborate(self, identity, *, anatomical_regions=0, owned_mask=False, reviewed_mask=False, verdict=False,
                    captured_at=None):
        state = self._states.get(identity)
        if captured_at is not None and state is None:
            state = self._pending_evidence.get(identity)
        if state is None or (captured_at is None and identity not in self._current):
            return
        if state.reason is not None:
            return
        observed_at = self._now if captured_at is None else captured_at
        if not state.first_seen <= observed_at <= state.last_seen:
            return
        if (anatomical_regions or owned_mask or reviewed_mask) and (
                not state.evidence_times or state.evidence_times[-1] < observed_at):
            state.evidence_times.append(observed_at)
        if verdict:
            state.reason = "reliable_grade"
        elif reviewed_mask or anatomical_regions >= 2 or (owned_mask and anatomical_regions):
            state.reason = "reliable_segmentation_or_anatomy"

    def publish_ready(self, identity):
        """Release a newly corroborated candidate even if acquisition has paused."""
        state = self._states.get(identity) or self._pending_evidence.get(identity)
        if state is None or state.published or state.reason is None:
            return None
        latest = replace(state.latest, track_id=identity)
        return self._confirm(latest, state), state.last_seen, identity in self._current

    def _confirm(self, item, state):
        state.published = True
        self._counts["confirmed_fish"] += 1
        return replace(item, lifecycle=FishLifecycle.CONFIRMED, confirmation=DetectionConfirmation(
            state.first.bbox, state.first.confidence, state.first_seen, state.reason, state.crossing,
        ))

    def publish(self, detections):
        output = []
        for item in detections:
            state = self._states.get(item.track_id)
            if item.lifecycle != FishLifecycle.CANDIDATE or state is None:
                output.append(item)
                continue
            times = state.observation_times
            if state.reason is None and times:
                if self._rejection_ready(item.track_id, state) and state.evidence_times:
                    state.reason = "model1_rejected_with_corroborating_fish_evidence"
                elif (len(times) >= self.config.minimum_observations
                        and times[-1] - times[0] >= self.config.minimum_duration_seconds
                        and len(state.evidence_times) >= self.config.evidence_frames):
                    state.reason = "consistent_observations_with_fish_evidence"
                elif (state.crossing and len(times) >= 2 and state.strong_samples >= 2
                      and state.first.track_id is not None and state.first.track_id == state.latest.track_id
                      and min(state.first.confidence, state.latest.confidence) >= .85
                      and state.direction_samples >= 1
                      and abs(state.latest.center[self.axis] - state.first.center[self.axis])
                          >= .6 * (state.first.bbox[self.axis+2] - state.first.bbox[self.axis])):
                    state.reason = "fast_crossing_with_continuous_tracker"
                elif (state.crossing and state.direction_samples >= 2
                      and state.strong_samples >= self.config.minimum_observations
                      and state.last_seen - state.first_seen >= self.config.minimum_duration_seconds
                      and abs(state.latest.center[self.axis] - state.first.center[self.axis])
                          >= .25 * (state.first.bbox[self.axis+2] - state.first.bbox[self.axis])):
                    # Strong, repeated whole-fish observations and directed
                    # movement suffice for counting even with no usable parts.
                    state.reason = "confirmed_directional_trajectory"
                elif state.downstream_exit and len(times) >= 2 and state.evidence_times:
                    state.reason = "observed_downstream_exit_with_fish_evidence"
            if state.reason is None:
                output.append(item)
                continue
            output.append(self._confirm(item, state))
        return output

    def diagnostics(self):
        states = list(self._states.items())
        return {
            "recoveries": self._counts["recoveries"],
            "stale_frames": self._counts["stale_frames"],
            "last_changes": list(self._changes),
            "current_candidates": sum(key in self._current and not item.reason for key, item in states),
            "temporarily_lost": sum(key not in self._current for key, _ in states),
            "confirmed_fish": self._counts["confirmed_fish"],
            "discarded_candidates": self._counts[FishLifecycle.DISCARDED.value],
            "suppressed_transient_detections": self._counts["suppressed_transient_detections"],
            "duplicate_boxes_suppressed": self._counts["duplicate_boxes_suppressed"],
            "model1_rejected_threshold": self._reject_threshold,
            "model1_rejected_minimum_observations": self.config.reject_observations,
            "recent_terminal_states": list(self._terminal),
        }


def candidate_evidence(detection, result, bounds, frame_id, *, overlapping, minimum_part_confidence):
    """Read one fresh Model 2 result without changing any grading policy."""
    if result.track_id != detection.track_id:
        return {}
    analysis = result.analysis
    if analysis.get("model2_available") is not True:
        return {}
    quality = (analysis.get("frame_quality") or {}).get("latest") or {}
    association = (analysis.get("quality_inference") or {}).get("association") or {}
    if (quality.get("frame_id", frame_id) != frame_id or association.get("frame_id", frame_id) != frame_id
            or quality.get("usable") is False or quality.get("parent_usable") is False
            or quality.get("parent_uncertain")):
        return {}
    if result.quality is not None and is_lockable_verdict(result.summary(), require_temporal_evidence=True):
        return {"verdict": True}
    if association.get("required_regions_ambiguous", association.get("ambiguous")):
        return {}

    metadata = (analysis.get("whole_fish_feature_measurements") or {}).get("mask_metadata") or {}
    owned = (metadata.get("frame_id") == frame_id and metadata.get("parent_track_id") == result.track_id
             and metadata.get("feature_pixels_reliable") is True and metadata.get("native_pixels_modified") is False
             and not metadata.get("feature_mask_blockers") and not metadata.get("context_reliability_reasons")
             and not metadata.get("stale_source_frame") and not metadata.get("shared_pixels_excluded"))
    reviewed = owned and metadata.get("ownership_validated") is True and bool(metadata.get("validation_provenance"))
    regions = set()
    if association or not overlapping:
        for part in result.parts:
            if part.region not in {"Head", "Body", "Tail"} or part.confidence < minimum_part_confidence:
                continue
            x1, y1, x2, y2 = part.bbox
            box = x1 + bounds.x1, y1 + bounds.y1, x2 + bounds.x1, y2 + bounds.y1
            if _area(box) and _intersection(box, detection.bbox) / _area(box) >= .7:
                regions.add(part.region)
    return {"anatomical_regions": len(regions), "owned_mask": owned, "reviewed_mask": reviewed}
