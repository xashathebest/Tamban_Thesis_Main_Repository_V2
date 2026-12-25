"""Small live projections and asynchronous operational diagnostics. No media in logs."""
from __future__ import annotations

from collections import deque, OrderedDict
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Full, Queue
from threading import Lock, Thread
from time import monotonic


def select(row, keys):
    return {key: row[key] for key in keys if key in row}


def verdict_diagnostics(analysis, *, confirmed, locked, recorded, in_flight=False):
    """Distinguish a model prediction, the track's accepted lock and an inspection event."""
    temporal = analysis.get("temporal_stability") or {}
    status = analysis.get("verdict_status")
    blockers = []
    if not locked:
        if not confirmed:
            blockers.append("identity_unconfirmed")
        if in_flight:
            blockers.append("quality_in_flight")
        if status == "AUTO_GRADED":
            blockers.append("temporal_evidence_not_ready" if temporal.get("ready") is False
                            else "verdict_not_accepted")
        elif analysis.get("verdict_reason_code"):
            blockers.append(analysis["verdict_reason_code"])
        elif not in_flight:
            blockers.append("no_final_verdict")
    return dict(verdict_status=status, final_grade=analysis.get("final_grade"),
                final_support=analysis.get("final_support", analysis.get("final_score")),
                support_threshold=(analysis.get("grading_config") or {}).get("final_verdict_threshold"),
                grade_locked=locked, inspection_created=recorded, quality_in_flight=in_flight,
                temporal_ready=temporal.get("ready"),
                pending_requirements={} if locked else temporal.get("required_region_deficit") or {},
                finalization_blockers=blockers)


def grade_audit(analysis):
    fusion = analysis.get("supporting_feature_fusion") or {}
    components = {name: {**select(component, (
        "eligible", "measurement_reason", "measurement_issues", "measurement_reliable", "measurement_reliability", "calculation_status",
        "configured_weight", "effective_weight", "applied_weight", "actual_weighted_contribution",
        "class_evidence", "weighted_contribution", "decision_rule", "measurement_method", "calibration_failure_reasons",
        "exclusion_reason", "scoring_basis", "used_in_final_decision", "reason", "calibration_exclusion_reason",
    )), "measurement_available": (component["calculation_status"] == "measured"
            if component.get("calculation_status") else bool(component.get("raw_measurements"))),
        "requested": name in ((fusion.get("configuration") or {}).get("scoring_families") or ()) or name == "model2"}
        for name, component in (fusion.get("components") or {}).items()}
    association = (analysis.get("quality_inference") or {}).get("association") or {}
    decision = analysis.get("decision_audit") or {}
    regions = analysis.get("observed_regions") or decision.get("confirmed_present") or []
    codes = list(analysis.get("reason_codes") or [])
    primary = analysis.get("verdict_reason_code") or (codes[0] if codes else None)
    if primary and primary not in codes:
        codes.insert(0, primary)
    return {
        **select(analysis, ("provisional_grade", "provisional_score", "second_grade", "second_support",
                           "grade_margin", "verdict_status", "final_grade", "verdict_reason_text",
                           "grading_evidence_mode", "temporal_stability", "conveyor_timing")),
        "primary": primary, "secondary": [code for code in codes if code != primary],
        "failed_gates": list(dict.fromkeys([c for c in codes if str(c).startswith("UG_")]
            + ([decision["gate"]] if isinstance(decision.get("gate"), str) and str(primary).startswith("UG_") else []))),
        "gate_details": select(decision, ("gate", "threshold", "threshold_gap", "required_completeness",
                                           "confirmed_present", "eligible_weight", "decision_basis")),
        "candidate_ranking": decision.get("candidate_ranking"),
        "observed_regions": regions,
        "missing_required_regions": [r for r in ("Head", "Body") if r not in regions],
        "model2_observations": analysis.get("observation_count", 0),
        "coverage": analysis.get("original_weight_coverage", analysis.get("evidence_coverage")),
        "association": select(association, ("status", "ambiguous", "reasons", "assigned_part_count",
                                             "ambiguous_part_count", "required_regions_ambiguous",
                                             "optional_tail_ambiguity_only", "frame_id")),
        "track_seconds": (analysis.get("track_stability") or {}).get("track_duration_seconds"),
        "features": components,
    }


def live_record(row):
    """Keep complete evidence in the history API and durable record only."""
    if not row:
        return row
    raw = row.get("analysis") or {}
    analysis = select(raw, (
        "inspection_trigger", "terminal_review", "quality_trace", "final_verdict", "final_grade", "final_score", "final_support", "provisional_grade", "provisional_score",
        "reason_codes", "verdict_reason_code", "verdict_reason_text", "verdict_status",
        "verdict_source", "weighted_scores", "grade_margin", "second_grade", "second_support",
        "observed_regions", "original_weight_coverage", "evidence_coverage", "observation_count",
        "model1_detection", "model2_evidence", "grade_lock", "temporal_stability",
        "grading_evidence_mode", "effective_weights", "track_stability", "conveyor_timing",
    ))
    audit = grade_audit(raw)
    fusion = raw.get("supporting_feature_fusion") or {}
    if fusion:
        analysis["supporting_feature_fusion"] = {
            **select(fusion, ("reason", "final_grade", "combined_scores", "original_grade",
                              "contribution_applied", "changed_classification", "feature_observation_frame_id")),
            "components": audit["features"],
        }
    analysis["quality_inference"] = {"association": audit["association"]}
    # Preserve operator readouts without copying native masks, pixel runs, or
    # candidate contours into every status refresh.
    for key, keys in {
        "brightness": ("status", "mean_brightness", "median_brightness", "brightness_std",
                       "measurement_reliability", "reason"),
        "oiliness": ("status", "highlight_fraction_percent", "measurement_reliability", "reason"),
        "surface_damage": ("status", "evidence_state", "mask_validated_for_cracks",
                           "frame_id", "frame_width_px", "frame_height_px", "parent_track_id", "source_parent_id",
                           "validation_status", "validation_provenance", "crop_bounds", "coordinate_space",
                           "confirmed_count", "suspected_count", "rejected_count", "total_crack_length_px",
                           "crack_area_px", "crack_density", "structure_counts"),
    }.items():
        if isinstance(raw.get(key), dict):
            analysis[key] = select(raw[key], keys)
    if "surface_damage" in analysis:
        openings = raw["surface_damage"].get("body_openings")
        if isinstance(openings, dict):
            analysis["surface_damage"]["body_openings"] = {
                **select(openings, ("status", "reason", "used_for_grading", "damage_cause_verified")),
                "candidates": [select(c, ("x", "y", "width", "height", "area_px", "near_body_margin"))
                               for c in openings.get("candidates", [])]}
        analysis["surface_damage"]["locations"] = [
            select(location, ("x", "y", "width", "height"))
            for location in (raw["surface_damage"].get("locations") or [])[:10] if isinstance(location, dict)]
    color = ((raw.get("whole_fish_feature_measurements") or {}).get("features") or {}).get("color")
    if color:
        analysis["whole_fish_feature_measurements"] = {"features": {"color": {
            "measurement_reliable": color.get("measurement_reliable"),
            "raw_measurements": select(color.get("raw_measurements") or {}, ("mean_value",))}}}
    analysis["part_results"] = {region: select(part, ("present", "status", "grade", "grade_confidence",
                                    "visibility_state", "presence_confidence"))
                                for region, part in (raw.get("part_results") or {}).items() if isinstance(part, dict)}
    if raw.get("inspection_source"):
        analysis["inspection_source"] = select(raw["inspection_source"], ("type", "frame_id"))
    if raw.get("decision_audit"):
        analysis["decision_audit"] = select(raw["decision_audit"], (
            "version", "decision_basis", "decision_method", "reviewed_rules", "review_recommendation", "required_completeness",
            "regions", "mean_presence_confidence", "raw_region_support", "available_region_support",
            "candidate_support", "recorded_ranking", "physical_assessment", "crack_size_met", "crack_verified", "required_regions", "confirmed_present", "gate", "threshold",
            "crack_structure", "crack_structure_reason",
            "threshold_gap", "candidate_ranking", "score_only_hold", "reason", "final_grade"))
    decision = ("Finalized" if row.get("quality") in ("Class A", "Class B", "Class C", "Rejected")
                else "Needs Review" if raw.get("verdict_status") == "NEEDS_REVIEW"
                else "Provisional" if raw.get("provisional_grade")
                else "Ungraded" if row.get("fish_number") else "Analyzing")
    segmentation = raw.get("segmentation") or {}
    preview = raw.get("thumbnail")
    if not preview and isinstance(segmentation, dict):
        overlay = segmentation.get("mask_overlay")
        preview = (overlay.get("source_preview_image") if isinstance(overlay, dict) else None) or segmentation.get("source_preview_image")
    return {**row, "analysis": analysis, "grading_state": decision,
            **({"thumbnail": preview} if isinstance(preview, str) and len(preview) < 250_000 else {}),
            "parts": [select(p, ("grade", "region", "confidence", "bbox", "source_class_name"))
                      for p in row.get("parts", ())]}


def compact_status(snapshot):
    for key in ("current_detection", "latest_event"):
        snapshot[key] = live_record(snapshot.get(key))
    snapshot["active_tracks"] = [live_record(row) for row in snapshot.get("active_tracks", ())]
    # History rows drive the compact results table. Detailed evidence is
    # supplied by latest_event, the individual inspection and export routes.
    snapshot["recent_history"] = [
        {**row, "parts": [], "analysis": select(row.get("analysis") or {}, (
            "thumbnail", "inspection_trigger", "grade_lock",
            "final_grade", "final_support", "final_score", "verdict_status", "verdict_reason_code",
            "verdict_reason_text", "reason_codes", "verdict_source", "provisional_grade",
            "provisional_score", "observed_regions", "observation_count", "grade_margin",
            "original_weight_coverage", "grading_evidence_mode"))}
        for row in snapshot.get("recent_history", ())
    ]
    return snapshot


class WriteReceipts:
    """Bounded FIFO delivery state. A metadata write cannot acknowledge a newer verdict."""

    def __init__(self, limit=2048):
        self.rows = OrderedDict()
        self.limit = limit
        self.lock = Lock()

    def note(self, session, identity, status, *, grade=None, trace=None):
        key = (session, identity)
        with self.lock:
            row = self.rows.setdefault(key, {"outstanding": 0})
            self.rows.move_to_end(key)
            durations = {}
            if status == "submitting":
                row["outstanding"] += 1
                row["grade"] = grade or "Ungraded"
                if row.get("state") != "failed":
                    row["state"] = "pending"
            elif status == "committed":
                row["outstanding"] = max(0, row["outstanding"] - 1)
                now = row["committed_monotonic"] = monotonic()
                for field, origin, name in (
                    ("record_persisted", "inspection_created", "creation_to_first_commit"),
                    ("verdict_persisted", "grade_locked", "lock_to_verdict_commit"),
                ):
                    start = (trace or {}).get(origin)
                    if field not in row and isinstance(start, (float, int)) and start <= now:
                        row[field] = now
                        durations[name] = now - start
                if not row["outstanding"]:
                    row["state"] = "committed"
            else:
                row["state"] = "failed"
            if len(self.rows) > self.limit:
                self.rows.popitem(last=False)
            return durations

    def displayed(self, session, identity, grade):
        with self.lock:
            row = self.rows.get((session, identity))
            if row is None or row.get("grade") != grade or row.get("displayed_grade") == grade:
                return False
            row.update(display_acknowledged=monotonic(), displayed_grade=grade)
            return True

    def milestones(self, session, identity):
        with self.lock:
            row = self.rows.get((session, identity), {})
            return select(row, ("record_persisted", "verdict_persisted", "display_acknowledged", "displayed_grade"))

    def attach(self, session, snapshot):
        rows = [snapshot.get("latest_event"), snapshot.get("current_detection"),
                *snapshot.get("recent_history", ()), *snapshot.get("active_tracks", ())]
        with self.lock:
            for row in rows:
                if row and (receipt := self.rows.get((session, row.get("track_id")))):
                    row["persistence"] = dict(receipt)


class LiveAudit:
    """One bounded, non-blocking log writer for the application process."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.queue = Queue(maxsize=256)
        self.recent = deque(maxlen=120)
        self.dropped = 0
        self.lock = Lock()
        self.worker = None

    def emit(self, session_id, kind, **fields):
        row = dict(utc=datetime.now(timezone.utc).isoformat(), monotonic=monotonic(),
                   session_id=session_id, kind=kind, **fields)
        with self.lock:
            self.recent.append(row)
            if self.worker is None or not self.worker.is_alive():
                self.worker = Thread(target=self._write, name="live-audit", daemon=True)
                self.worker.start()
        try:
            self.queue.put_nowait(row)
        except Full:
            self.dropped += 1

    def snapshot(self, session_id):
        with self.lock:
            return {"dropped_log_entries": self.dropped,
                    "records": [r for r in self.recent if r["session_id"] == session_id]}

    def _write(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(self.directory / "live.jsonl", maxBytes=4*1024*1024,
                                      backupCount=4, encoding="utf-8")
        try:
            while True:
                row = self.queue.get()
                try:
                    if row is None:
                        return
                    handler.emit(logging.LogRecord("live", logging.INFO, "", 0,
                                                  json.dumps(row, default=str), (), None))
                finally:
                    self.queue.task_done()
        finally:
            handler.close()

    def close(self):
        if self.worker and self.worker.is_alive():
            self.queue.put(None, timeout=2)
            self.worker.join(timeout=2)

