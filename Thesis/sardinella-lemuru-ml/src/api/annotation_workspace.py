"""Local annotation API, mounted alongside the existing inspection routes."""
from __future__ import annotations

import asyncio
import sqlite3
from functools import wraps
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from src.annotation.store import AnnotationError, AnnotationStore, get_annotation_store

_automation = None


def set_automation(callback):
    global _automation
    _automation = callback


def _guard(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except AnnotationError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        except (OSError, sqlite3.Error) as error:
            raise HTTPException(503, "Annotation storage operation failed. The previous saved revision remains available; retry after checking local disk access.") from error
    return guarded


def create_annotation_router(store: AnnotationStore | None = None, automation=None):
    router = APIRouter(prefix="/api/annotations", tags=["Annotation workspace"])

    def workspace():
        return store if store is not None else get_annotation_store()

    def annotation_engine():
        if automation is not None:
            return automation
        from src.annotation.engine import get_annotation_engine
        return get_annotation_engine(workspace())

    @router.get('/confidence-policy')
    @_guard
    def confidence_policy():
        from src.annotation.review_policy import policy
        return policy(workspace())

    @router.put('/confidence-policy')
    @_guard
    def confidence_settings(body: dict):
        from src.annotation.review_policy import configure
        return configure(workspace(), body)

    @router.get('/batch')
    @_guard
    def batch_status():
        from src.annotation.batch import BatchQueue
        return BatchQueue(workspace()).status()

    @router.post('/prepare')
    @_guard
    def prepare(body: dict):
        from src.annotation.batch import BatchQueue
        queue = BatchQueue(workspace())
        if 'buffer_size' in body:
            queue.configure({'buffer_size': body['buffer_size']})
        queue.register_saved(body.get('dataset_id'))
        queue.prioritize(body.get('image_id'), body.get('upcoming', []))
        queue.ensure_running()
        return queue.status()

    @router.post('/batch')
    @_guard
    def batch_start(body: dict):
        from src.annotation.batch import BatchQueue
        queue = BatchQueue(workspace())
        if body.get('directory'):
            queue.register(body['directory'])
        else:
            queue.register_saved(body.get('dataset_id'))
        if body.get('refresh_fish_masks'):
            queue.register_mask_refresh(body.get('dataset_id'))
        queue.configure({'enabled': True})
        return queue.start(retry=bool(body.get('retry')))

    @router.post('/batch/control')
    @_guard
    def batch_control(body: dict):
        from src.annotation.batch import BatchQueue
        return BatchQueue(workspace()).control(body.get('action'))

    @router.post('/batch/prioritize')
    @_guard
    def batch_priority(body: dict):
        from src.annotation.batch import BatchQueue
        BatchQueue(workspace()).prioritize(body.get('image_id'), body.get('upcoming', []))
        return {'prioritized': body.get('image_id')}

    @router.post('/images/{image_id}/refine')
    @_guard
    def refine_mask(image_id: str, body: dict):
        from src.annotation.engine import refine
        try:
            return refine(workspace(), image_id, body)
        except (RuntimeError, ImportError) as error:
            raise HTTPException(503, str(error)) from error

    @router.post('/images/{image_id}/brush')
    @_guard
    def brush_mask(image_id: str, body: dict):
        import cv2
        import math
        from src.annotation.masks import segmentation_to_mask, mask_to_rle
        document = workspace().get(image_id)
        workspace()._check_revision(document, body.get('expected_revision'))
        points, radius = body.get('points'), body.get('radius', 8)
        if (not isinstance(points, list) or not 1 <= len(points) <= 2000 or
            not isinstance(radius, (float, int)) or not math.isfinite(radius) or not 1 <= radius <= 200):
            raise AnnotationError('Provide a brush stroke and a radius between 1 and 200 pixels.')
        mask = segmentation_to_mask(body.get('segmentation'), document['height'], document['width'])
        previous = None
        for point in points:
            if (not isinstance(point, list) or len(point) != 2 or
                any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in point) or
                not 0 <= point[0] < document['width'] or not 0 <= point[1] < document['height']):
                raise AnnotationError('Brush points must be inside the image.')
            center = tuple(int(v) for v in point)
            value = 0 if body.get('erase') else 1
            cv2.circle(mask, center, int(radius), value, -1)
            if previous is not None:
                cv2.line(mask, previous, center, value, int(radius)*2)
            previous = center
        if not mask.any():
            raise AnnotationError('The stroke removes the entire mask. Use Delete to remove the object.')
        return {'segmentation': mask_to_rle(mask), 'bbox': list(cv2.boundingRect(mask))}

    @router.post('/images/{image_id}/geometry')
    @_guard
    def geometry(image_id: str, body: dict):
        from src.annotation.editing import geometry_proposal
        return geometry_proposal(workspace(), image_id, body)

    @router.post('/images/{image_id}/regenerate')
    @_guard
    def regenerate(image_id: str, body: dict):
        try:
            return workspace().regenerate(image_id, body.get('expected_revision'), annotation_engine())
        except (RuntimeError, ImportError) as error:
            raise HTTPException(503, f"Annotation models are unavailable: {error}") from error

    @router.get("/datasets")
    @_guard
    def datasets():
        return workspace().datasets()

    @router.get("/classes")
    @_guard
    def classes():
        return workspace().classes()

    @router.post("/classes")
    @_guard
    def add_class(body: dict):
        return workspace().add_class(body)

    @router.patch("/classes/{class_id}")
    @_guard
    def update_class(class_id: int, body: dict):
        return workspace().update_class(class_id, body)

    @router.delete("/classes/{class_id}")
    @_guard
    def delete_class(class_id: int):
        return workspace().delete_class(class_id)

    @router.get("/images")
    @_guard
    def images():
        return workspace().list()

    @router.post("/images")
    async def upload(request: Request):
        filename = request.headers.get("x-filename", "image.png")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 40 * 1024 * 1024:
                raise HTTPException(413, "Image exceeds the 40 MiB limit.")
        try:
            return await asyncio.to_thread(workspace().upload, bytes(body), filename,
                                           dataset_id=request.headers.get("x-dataset-id") or None)
        except AnnotationError as error:
            raise HTTPException(error.status_code, str(error)) from error
        except (OSError, sqlite3.Error) as error:
            raise HTTPException(503, "Image could not be saved. Check local disk access and retry.") from error

    @router.post("/import-manual")
    @_guard
    def import_manual(body: dict | None = None):
        return workspace().import_manual((body or {}).get("splits"))

    @router.get("/images/{image_id}")
    @_guard
    def image(image_id: str):
        return workspace().get(image_id)

    @router.get("/images/{image_id}/pixels")
    @_guard
    def pixels(image_id: str):
        return FileResponse(workspace().pixels_path(image_id), media_type="image/png", headers={"Cache-Control": "no-store"})

    @router.put("/images/{image_id}")
    @_guard
    def save(image_id: str, body: dict):
        return workspace().save(image_id, body.get("expected_revision"), body.get("annotations"), body.get("status"), body.get("metadata"))

    @router.post("/images/{image_id}/approve")
    @_guard
    def approve(image_id: str, body: dict):
        return workspace().approve(image_id, body.get("expected_revision"))

    @router.post("/images/{image_id}/auto")
    @_guard
    def auto(image_id: str, body: dict):
        try:
            return workspace().auto(image_id, body.get("expected_revision"), annotation_engine())
        except (RuntimeError, ImportError) as error:
            raise HTTPException(503, f"Local automation is unavailable: {error}") from error

    @router.get("/images/{image_id}/history")
    @_guard
    def history(image_id: str):
        return workspace().history(image_id)

    @router.get("/images/{image_id}/history/{revision}")
    @_guard
    def revision(image_id: str, revision: int):
        return workspace().get_revision(image_id, revision)

    @router.post("/images/{image_id}/restore")
    @_guard
    def restore(image_id: str, body: dict):
        return workspace().restore(image_id, body.get("expected_revision"), body.get("revision"))

    @router.post("/validate")
    @_guard
    def validate(body: dict | None = None):
        return workspace().validate((body or {}).get("image_ids"))

    @router.post("/export")
    @_guard
    def export(body: dict):
        path = workspace().export(body.get("format", "coco"), body.get("image_ids"), body.get("split", False))
        return FileResponse(path, media_type="application/zip", filename=path.name)

    @router.post("/verified/export")
    @_guard
    def export_verified(body: dict | None = None):
        package = (body or {}).get("package", False)
        path = workspace().export("coco", verified_only=True, package=package)
        return FileResponse(path, media_type="application/zip" if package else "application/json",
                            filename=path.name, headers={"Cache-Control": "no-store"})

    return router


router = create_annotation_router()
