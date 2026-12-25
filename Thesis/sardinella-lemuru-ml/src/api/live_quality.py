"""One full-frame quality job at a time, bound to the original native pixels."""
from dataclasses import dataclass, field
from time import monotonic

from src.inference.frame_diagnostics import parent_damage
from src.inference.preprocessing import crop_fish


def configure_surface_worker(metrics):
    """Lower only this optional worker's scheduler priority where supported."""
    import os
    import sys

    try:
        if os.name == "nt":
            import ctypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentThread.restype = ctypes.c_void_p
            kernel.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_int)
            if not kernel.SetThreadPriority(kernel.GetCurrentThread(), -1):  # THREAD_PRIORITY_BELOW_NORMAL
                raise ctypes.WinError(ctypes.get_last_error())
        elif sys.platform.startswith("linux"):
            from threading import get_native_id
            tid = get_native_id()
            os.setpriority(os.PRIO_PROCESS, tid, max(5, os.getpriority(os.PRIO_PROCESS, tid)))
        else:
            metrics.increment("surface_priority_unavailable")
            return
    except (AttributeError, OSError):
        # Priority is advisory. Bounded admission operates independently of it.
        metrics.increment("surface_priority_unavailable")
        return
    metrics.increment("surface_priority_lowered")


@dataclass(frozen=True)
class QualityBatch:
    generation: int
    index: int
    captured_at: float
    frame: object
    context: object
    parents: tuple
    selected: tuple
    source: dict
    flags: dict
    detector_seconds: float | None
    submitted_at: float = field(default_factory=monotonic)
    defer_surface: bool = False

    def surface(self, detection, analysis, result=None, bounds=None):
        key = detection.track_id
        association = (analysis.get("quality_inference") or {}).get("association") or {}
        flags = {**self.flags[key], "ambiguous": bool(association.get("ambiguous"))}
        _, native = crop_fish(self.frame, detection.bbox, padding=0)
        t = monotonic()
        damage = parent_damage(self.frame, native, key, mask_context=self.context,
                               parent_context=flags, frame_id=self.index, single_use=True)
        if (not flags["ambiguous"] and getattr(result, "parts", None)
                and result.track_id == key and analysis.get("fish_id") in (None, key)
                and association.get("frame_id") in (None, self.index)):
            import cv2
            from src.inference.crack_screen import attach_live_openings
            try:
                attach_live_openings(damage, self.frame, result.parts, bounds, key, self.index)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, cv2.error) as error:
                # Keep the existing surface and its brightness/oiliness evidence.
                damage["body_openings"] = {"status": "unavailable", "reason": type(error).__name__,
                                           "used_for_grading": False, "candidates": []}
        elapsed = monotonic()-t
        damage.pop("overlay_mask", None)
        updates = {feature: damage.pop(feature) for feature in ("brightness", "oiliness") if feature in damage}
        return {**updates, "surface_damage": damage}, elapsed

    def supplementary(self, observations, metrics):
        output = {}
        for detection, result, bounds, analysis in observations:
            updates, elapsed = self.surface(detection, analysis, result, bounds)
            metrics.record_latency("background_surface", elapsed)
            output[detection.track_id] = (updates, elapsed)
        return output

    def run(self, model, metrics):
        started = monotonic()
        metrics.record_latency("quality_queue_wait", started - self.submitted_at)
        metrics.record_latency("capture_to_submission", self.submitted_at - self.captured_at)
        results = model.predict_full_frame(
            self.frame, self.parents, frame_id=self.index, source_context=self.source,
            mask_context=self.context, grade_track_ids={d.track_id for d in self.selected},
        )
        predicted = monotonic()
        metrics.record_call("model2")
        for stage, milliseconds in getattr(model, "last_model2_stages", {}).items():
            if isinstance(milliseconds, (int, float)):
                metrics.record_latency(f"model2_native_{stage}", milliseconds / 1000.)
        for name, attr in (("model2_inference", "last_inference_seconds"),
                           ("association", "last_association_seconds"),
                           ("roi_extraction", "last_full_frame_roi_seconds"),
                           ("part_assignment", "last_part_assignment_seconds")):
            metrics.record_latency(name, getattr(model, attr, None))
        masks = self.context.diagnostics()
        metrics.record_latency("segmentation", masks.get("segmentation_ms", 0.) / 1000)
        sam = masks.get("experimental_segmentation") or {}
        for stage in ("embedding", "prompt", "ownership", "refinement"):
            if isinstance(sam.get(stage + "_ms"), (int, float)):
                metrics.record_latency("sam_" + stage, sam[stage + "_ms"] / 1000.)
        observations = []
        for detection in self.selected:
            key = detection.track_id
            result, bounds = results.get(key, (None, None))
            if result is None or result.track_id != key:
                # Let the owner log and invalidate only this fish. The remaining
                # observations are independent even though inference was shared.
                observations.append((detection, result, bounds, {}))
                continue
            analysis = dict(result.analysis)
            analysis["quality_trace"] = dict(generation=self.generation, frame_id=self.index,
                captured=self.captured_at, submitted=self.submitted_at,
                worker_started=started, predictions_ready=predicted,
                **analysis.get("quality_trace", {}))
            if self.defer_surface:
                analysis["surface_damage"] = {"status": "pending", "frame_id": self.index,
                                              "used_for_grading": False}
            else:
                updates, elapsed = self.surface(detection, analysis, result, bounds)
                analysis.update(updates)
                analysis["performance"] = {**analysis.get("performance", {}),
                                           "structural_damage_ms": round(elapsed*1000, 3)}
            observations.append((detection, result, bounds, analysis))
        finished = monotonic()
        metrics.record_latency("quality_batch", finished-started)
        metrics.quality_execution(started, finished)
        return observations

