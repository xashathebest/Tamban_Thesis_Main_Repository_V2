"""Bounded, cancellable preparation of ZIP exports from recorded evidence."""

from dataclasses import dataclass, field
import logging
from threading import Event, Lock, Thread
from time import monotonic
from typing import BinaryIO
from uuid import uuid4


LOGGER = logging.getLogger(__name__)


class ExportCancelled(Exception):
    pass


@dataclass
class ExportJob:
    state: dict = field(default_factory=lambda: {"status": "running", "stage": "Starting export",
                                                 "processed_fish": 0, "total_fish": 0})
    cancel: Event = field(default_factory=Event)
    archive: BinaryIO | None = None
    finished: float | None = None


class ResearchExportJobs:
    def __init__(self, *, ttl_seconds=900, maximum_retained=4):
        self._jobs = {}
        self._lock = Lock()
        self._ttl_seconds = ttl_seconds
        self._maximum_retained = maximum_retained

    def _prune(self):
        expired = [key for key, job in self._jobs.items()
                   if job.finished is not None and monotonic() - job.finished >= self._ttl_seconds]
        for key in expired:
            self._discard(key)

    def _discard(self, key):
        job = self._jobs.pop(key)
        job.cancel.set()
        if job.archive is not None:
            job.archive.close()

    def start(self, build):
        with self._lock:
            self._prune()
            if any(job.finished is None for job in self._jobs.values()):
                return None
            while len(self._jobs) >= self._maximum_retained:
                self._discard(next(iter(self._jobs)))
            job_id = uuid4().hex
            job = ExportJob()
            self._jobs[job_id] = job
            try:
                Thread(target=self._build, args=(job, build), daemon=True).start()
            except RuntimeError:
                self._discard(job_id)
                raise
            return job_id

    def _build(self, job, build):
        def progress(stage, processed, total):
            with self._lock:
                if job.cancel.is_set():
                    raise ExportCancelled
                job.state.update(stage=stage, processed_fish=processed, total_fish=total)

        archive, error = None, None
        try:
            archive = build(progress)
        except ExportCancelled:
            pass
        except ValueError as exc:
            error = str(exc)
        except Exception:
            LOGGER.exception("Unable to prepare research export")
            error = "Research archive preparation failed."
        with self._lock:
            job.finished = monotonic()
            if job.cancel.is_set():
                if archive is not None:
                    archive.close()
                job.state.update(status="cancelled")
            elif error is not None:
                job.state.update(status="error", error=error)
            else:
                job.archive = archive
                job.state.update(status="ready", stage="Archive ready")
                try:
                    position = archive.tell()
                    job.state["size_bytes"] = archive.seek(0, 2)
                    archive.seek(position)
                except (AttributeError, OSError):
                    pass

    def status(self, job_id):
        with self._lock:
            self._prune()
            return dict(self._jobs[job_id].state)

    def cancel(self, job_id):
        with self._lock:
            self._prune()
            job = self._jobs[job_id]
            job.cancel.set()
            if job.archive is not None:
                job.archive.close()
                job.archive = None
            job.state.update(status="cancelled" if job.finished is not None else "cancelling")
            return dict(job.state)

    def take(self, job_id):
        with self._lock:
            self._prune()
            job = self._jobs[job_id]
            if job.state['status'] != 'ready':
                return None
            archive = job.archive
            job.archive = None
            self._discard(job_id)
            return archive

    def close(self):
        with self._lock:
            for job_id in list(self._jobs):
                self._discard(job_id)
