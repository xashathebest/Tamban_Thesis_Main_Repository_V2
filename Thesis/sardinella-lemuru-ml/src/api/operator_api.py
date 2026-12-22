"""Operator metadata and on-demand health, independent of the inference worker."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool


class SessionDetails(BaseModel, extra="forbid"):
    name: str = Field("", max_length=100)
    batch: str = Field("", max_length=100)
    operator: str = Field("", max_length=120)
    notes: str = Field("", max_length=2000)


class FishNote(BaseModel, extra="forbid"):
    flagged: StrictBool
    notes: str = Field("", max_length=2000)
    reviewer: str = Field("", max_length=120)


class Presentation(BaseModel, extra="forbid"):
    mask_opacity: float = Field(.12, ge=.05, le=.75)
    label_size: float = Field(1, ge=.8, le=1.6)
    provisional: StrictBool = True
    thumbnails: StrictBool = False
    detector_score: StrictBool = False


def routes(database, service):
    router = APIRouter()

    @router.put("/api/sessions/{session_id}/operator")
    def update(session_id: str, details: SessionDetails):
        if not database.save_operator(session_id, details.model_dump()):
            raise HTTPException(404, "Saved inspection session not found.")
        return {"operator": details.model_dump()}

    @router.put("/api/sessions/{session_id}/notes/{track_id}")
    def note(session_id: str, track_id: int, entry: FishNote):
        if not database.event_exists(session_id, track_id):
            raise HTTPException(404, "Wait until this fish is saved before adding review notes.")
        database.save_note(session_id, track_id, entry.model_dump())
        return {"note": entry.model_dump()}

    @router.put("/api/operator/display")
    def display(settings: Presentation):
        service.presentation = settings.model_dump()
        return service.presentation

    @router.get("/api/operator/display")
    def current_display():
        return service.presentation

    facets = {}
    @router.get("/api/operator/facets")
    def choices():
        from src.api.operator_records import defects, source_of
        import json
        from collections import Counter
        with database._connection() as db:
            db.execute("BEGIN")
            revision = db.execute("SELECT MAX(change_id) FROM inspection_event_changes").fetchone()[0]
            if facets.get("revision") == revision and facets:
                return facets
            sources, findings = Counter(), Counter()
            for row in db.execute("SELECT analysis_json FROM fish_inspections"):
                try:
                    analysis = json.loads(row[0])
                    if isinstance(analysis, dict):
                        sources[source_of(analysis)] += 1
                        findings.update(defects(analysis))
                except (ValueError, TypeError):
                    continue
            facets.update(revision=revision, source_counts=dict(sources), defects=dict(findings))
        return facets

    @router.get("/api/operator/health")
    def health():
        usage = shutil.disk_usage(database.path.parent)
        result = {"free": usage.free, "capacity": usage.total, "cpu": platform.processor() or platform.machine(),
                  "cores": os.cpu_count(), "database_bytes": database.path.stat().st_size}
        utility = shutil.which("nvidia-smi")
        if utility:
            try:
                raw = subprocess.run([utility, "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                                      "--format=csv,noheader,nounits"], check=True, timeout=2, capture_output=True,
                                     text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                result["gpus"] = [dict(name=name, utilization=int(percent), used=int(used), total=int(total))
                                  for name, percent, used, total in (line.split(", ") for line in raw.stdout.splitlines())]
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
        return result
    return router

