"""Review/teach operations protected by the dashboard's existing LAN guard."""
import json

import cv2
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
import numpy as np


def create_learning_router(get_store, *, resolve_history=None):
    router = APIRouter(prefix="/api/learning", tags=["verified case learning"])

    def call(function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except KeyError as error:
            raise HTTPException(404, detail=str(error)) from error
        except (ValueError, TypeError) as error:
            raise HTTPException(422, detail=str(error)) from error

    async def body(request):
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 16384:
                raise HTTPException(413, detail="Learning review payload is too large")
            chunks.append(chunk)
        data = b"".join(chunks)
        try:
            payload = json.loads(data)
        except (ValueError, UnicodeDecodeError) as error:
            raise HTTPException(400, detail="Provide a JSON object") from error
        if not isinstance(payload, dict):
            raise HTTPException(422, detail="Provide a JSON object")
        return payload

    @router.get("/cases")
    def cases(offset: int = 0, limit: int = 100):
        if offset < 0 or not 1 <= limit <= 100:
            raise HTTPException(422, detail="Invalid pagination")
        items = get_store().cases()
        return {"items": items[offset:offset + limit], "total": len(items)}

    @router.get("/observations/{observation_id}")
    def observation(observation_id: str):
        return call(get_store().observation, observation_id)

    @router.post("/observations/{observation_id}/review")
    async def review(observation_id: str, request: Request):
        payload = await body(request)
        return call(get_store().review, observation_id, payload, actor=getattr(request.state, "lan_role", None))

    @router.post("/observations/{observation_id}/assist")
    def assist(observation_id: str):
        return call(get_store().assist, observation_id)

    @router.delete("/cases/{case_id}")
    async def delete(case_id: str, request: Request):
        payload = await body(request)
        call(get_store().delete, case_id, reviewer=payload.get("reviewer"), expected_revision=payload.get("expected_revision"))
        return {"deleted": True, "audit_retained": True}

    @router.get("/cases/{case_id}/audit")
    def audit(case_id: str):
        return {"items": get_store().audit(case_id)}

    @router.get("/export")
    def export():
        return get_store().export()

    @router.get("/observations/{observation_id}/crop")
    def crop(observation_id: str, overlay: bool = False):
        store = get_store()
        observation = call(store.observation, observation_id)
        # Paths come exclusively from server-created content-addressed sources.
        path = store.media_root / (observation["content_sha256"] + ".source")
        try:
            frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        except OSError as error:
            raise HTTPException(404, detail="Retained source image is unavailable") from error
        if frame is None:
            raise HTTPException(404, detail="Retained source image is unavailable")
        original = observation["original"]
        box = original["bbox"]
        x1, y1 = max(0, int(box[0])), max(0, int(box[1]))
        x2, y2 = min(frame.shape[1], int(np.ceil(box[2]))), min(frame.shape[0], int(np.ceil(box[3])))
        if x2 <= x1 or y2 <= y1:
            raise HTTPException(422, detail="Crop does not intersect the retained source image")
        image = frame[y1:y2, x1:x2].copy()
        if overlay:
            polygons = (original.get("analysis") or {}).get("segmentation", {}).get("mask_overlay", {}).get("contours", [])
            for polygon in polygons:
                points = np.asarray(polygon, dtype=np.int32) - (x1, y1)
                cv2.polylines(image, [points.reshape(-1, 1, 2)], True, (0, 220, 255), 2)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise HTTPException(500, detail="Crop encoding failed")
        return Response(encoded.tobytes(), media_type="image/png", headers={"Cache-Control": "private,no-store"})

    if resolve_history:
        @router.post("/history/{session_id}/{track_id}")
        def historical(session_id: str, track_id: int):
            return call(resolve_history, session_id, track_id)

    return router
