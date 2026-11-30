"""Run the shared annotation library without loading the live camera pipeline."""
import os
from contextlib import asynccontextmanager
import asyncio

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.api.annotation_library import create_library_router
from src.api.annotation_workspace import create_annotation_router
from src.annotation.store import get_annotation_store
from src.preprocessing.dataset_utils import project_root


def create_app():
    @asynccontextmanager
    async def lifespan(app):
        from src.annotation.batch import BatchQueue
        from src.api.annotation_review import start_learning_maintenance, stop_learning_maintenance
        queue = BatchQueue(get_annotation_store())
        await asyncio.to_thread(queue.ensure_running)
        start_learning_maintenance()
        yield
        stop_learning_maintenance()
    app = FastAPI(title="Sardinella Annotation Review", lifespan=lifespan)
    frontend = project_root() / "frontend"
    store = get_annotation_store()
    app.mount("/assets", StaticFiles(directory=frontend), name="assets")
    app.include_router(create_library_router(store))
    app.include_router(create_annotation_router(store))
    from src.api.annotation_review import create_review_router
    app.include_router(create_review_router(store))

    @app.get("/")
    def home():
        return RedirectResponse("/annotations")

    @app.get("/annotations")
    def annotations():
        return FileResponse(frontend / "annotations.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/auth/mode")
    def auth_mode():
        return {"lan_security": False}

    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.getenv("FISH_ANNOTATION_PORT", "8001")))
