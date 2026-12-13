"""Isolated browser fixture; these routes are never installed in production."""
import importlib
import os
from datetime import datetime, timezone

import uvicorn
from fastapi import Body

from src.api.domain import Detection, QualitySummary, TrackingConfig, TrackingManager

m = importlib.import_module("src.api.app")


def tracker():
    result = TrackingManager(TrackingConfig(line_position=.5))
    result.add_event_listener(m._enqueue_tracking_event)
    return result


if not m.inspection_database.session("history-000"):
    for index in range(60):
        identifier = f"history-{index:03}"
        m.inspection_database.create_session({"started_at": f"2026-10-{index % 28 + 1:02}T00:00:00Z"}, session_id=identifier)
        m.inspection_database.end_session(identifier)
m.inspection_sessions.start({})
m.state.tracking = tracker()


@m.app.post("/__test__/finalize")
def finalize(payload: dict = Body(...)):
    identity = int(payload.get("track_id", 1))
    grade = payload.get("grade", "Class A")
    stamp = payload.get("timestamp") or datetime.now(timezone.utc).isoformat()
    summary = QualitySummary(identity, grade, .81 if grade != "Ungraded" else None,
                             analysis={"final_grade": grade, "final_score": .81 if grade != "Ungraded" else None,
                                       "part_results": {"Head": {"present": True}, "Body": {"present": True}}})
    # Multiple observations of one real domain track, crossing the actual line.
    for x in (40, 60, 65, 70, 75):
        m.state.tracking.update([Detection(0, "Fish", .94, (x-5, 20, x+5, 40), identity)],
                                (100, 100), event_timestamp=stamp, grades={identity: summary}, processing_time_ms=12)
    m._require_drained_event_persistence("browser fixture")
    return {"session_id": m.inspection_sessions.session_id,
            "count": len(m.inspection_database.events())}


@m.app.post("/__test__/camera")
def camera(payload: dict = Body(...)):
    m.state.camera_status = payload["status"]
    return {"status": m.state.camera_status}


@m.app.post("/__test__/session")
def session():
    m._require_drained_event_persistence("browser session fixture")
    identity = m.inspection_sessions.rotate({})
    m.state.tracking = tracker()
    return {"session_id": identity}


if __name__ == "__main__":
    uvicorn.run(m.app, host="127.0.0.1", port=int(os.environ["LEMURU_PORT"]))
