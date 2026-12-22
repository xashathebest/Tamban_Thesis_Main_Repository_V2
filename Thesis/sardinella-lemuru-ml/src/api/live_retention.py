"""Opt-in bounded native replay evidence. The owner only offers immutable frames."""
from concurrent.futures import ThreadPoolExecutor
import json
import logging
from pathlib import Path

import numpy as np


class SelectedFrames:
    def __init__(self, slots, directory=None):
        self.slots = slots
        self.directory = directory or Path(__file__).resolve().parents[2] / "results/live_validation"
        self.pool = self.pending = None
        self.cursor = 0

    def offer(self, batch, session, identities, metrics):
        if not self.slots or not identities:
            return
        if self.pending is not None and not self.pending.done():
            metrics.increment("validation_frames_skipped_busy")
            return
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="selected-frames")
        self.pending = self.pool.submit(self._save, batch, session, tuple(identities), metrics)

    def _save(self, batch, session, identities, metrics):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            slot = self.directory / f"slot_{self.cursor:03}.npz"
            temp = slot.with_suffix(".part")
            masks = {}
            provider = getattr(batch.context, "_experimental", None)
            if provider and provider.is_current():
                for key in identities:
                    if provider.ownership.get(key, {}).get("engineering_checks_passed") is True:
                        mask = provider.candidates.get(key, {}).get("mask")
                        if isinstance(mask, np.ndarray) and mask.shape == batch.frame.shape[:2]:
                            masks[f"mask_{key}"] = mask.astype(bool)
            metadata = dict(session=session, generation=batch.generation, frame=batch.index,
                            track_ids=identities, captured=batch.captured_at, coordinate_space="native",
                            masks="engineering checks passed only, not reviewed labels")
            with temp.open("wb") as stream:
                np.savez_compressed(stream, bgr=batch.frame, metadata=json.dumps(metadata), **masks)
            temp.replace(slot)
            self.cursor = (self.cursor + 1) % self.slots
            metrics.increment("validation_frames_saved")
        except Exception:
            metrics.increment("validation_frames_failed")
            logging.getLogger(__name__).exception("Selected evidence write failed")

    def close(self):
        if self.pool:
            self.pool.shutdown()
            self.pool = self.pending = None
