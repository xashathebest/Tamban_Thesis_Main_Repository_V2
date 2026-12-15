"""Additive annotation API. The app's existing LAN guard protects every route."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import RLock, Thread, Event
import uuid
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from src.api.dataset_annotation_store import AnnotationStore, validate
from src.api.annotation_classes import palette
from src.inference.model_registry import DEFAULT_ANNOTATION_MODEL_ID


class AnnotationWorkspace:
    def __init__(self, root, project,autodiscover=False):
        self.root, self.project = Path(root), Path(project)
        self._store = None
        self.lock = RLock()
        self.job = {"status": "idle", "done": 0, "total": 0, "errors": []}
        self.cancel=Event()
        self.discovery_started=False
        self.autodiscover=autodiscover
        self.discovery={"status":"idle"}
        self.sam_download_thread=None

    @property
    def store(self):
        with self.lock:
            if self._store is None:
                self._store = AnnotationStore(self.root)
            return self._store

    def ensure_resources(self,force=False):
        if (not self.autodiscover and not force) or self.discovery_started or (self.store.setting("raw_registration") and not force):return self.discovery
        self.discovery_started=True;self.discovery={"status":"running"}
        def run():
            try:
                from src.api.annotation_datasets import discover,register_raw,import_baseline
                resources=discover(self.project)
                if resources["raw"]:register_raw(self.store,resources["raw"],lambda r:self.discovery.update(r))
                if resources["baseline"].is_file():import_baseline(self.store,resources["baseline"])
                self.discovery["status"]="completed"
            except Exception as exc:self.discovery={"status":"failed","error":str(exc)}
            finally:self.discovery_started=False
        Thread(target=run,daemon=True).start()
        return self.discovery

    def start(self, ids, mobilesam, regenerate=False):
        if not isinstance(ids, list) or not ids or len(ids) > 50 or len(ids) != len(set(ids)):
            raise ValueError("Select 1–50 unique pilot images; full-dataset processing remains gated")
        docs = [self.store.get(i) for i in ids]
        # A lifetime pilot cap prevents bypassing the gate with repeated batches.
        with self.store.connection() as db:
            processed={r[0] for r in db.execute("SELECT id FROM images WHERE json_extract(document,'$.ai_original') IS NOT NULL")}
        if len(processed | set(ids)) > 50:
            raise ValueError("Pilot limited to 50 distinct images until reference accuracy is reviewed")
        with self.lock:
            from src.api.annotation_learning import training_status
            if training_status(self.store).get("status") in {"starting","running"}:
                raise ValueError("Wait for annotation training to finish before starting inference")
            if self.job["status"] in {"running","cancelling"}:
                raise ValueError("An annotation job is already running")
            self.job = dict(status="running", done=0, total=len(docs), errors=[], cached=0, current=None)
            self.cancel.clear()
            Thread(target=self._run, args=(docs, bool(mobilesam),regenerate), daemon=True).start()
        return deepcopy(self.job)

    def _run(self, docs, mobilesam,regenerate=False):
        for doc in docs:
            if self.cancel.is_set():break
            doc=self.store.get(doc["id"])
            with self.lock:
                self.job["current"] = doc["id"]
            try:
                # Preserve manual edits and cached proposals. A new image may be processed once.
                baseline_seed = bool(doc.get("baseline_source") and doc.get("parts"))
                baseline_owners = baseline_seed and not doc.get("fish")
                box_only = any(not p.get("rejected") and not p.get("segmentation") for p in doc.get("parts", []))
                human_edited = doc.get("human_edited", any(r["actor"] not in {"import", "local inference", "inference", "inference failure"}
                    for r in self.store.history(doc["id"])[1:]))
                if doc["status"] == "Human Verified" or (not baseline_owners and (
                    human_edited or (doc["ai_original"] is not None and not regenerate and not box_only)
                    or (doc.get("parts") and doc["ai_original"] is None))):
                    if doc["status"] != "Human Verified" and not human_edited and doc.get("ai_original"):
                        from src.api.annotation_topology import apply_connectivity
                        previous = deepcopy(doc)
                        apply_connectivity(doc)
                        doc["validation"] = validate(doc, trusted=True)
                        if doc != previous:
                            doc["human_edited"] = False
                            self.store.commit(doc,doc["revision"],"local inference")
                    with self.lock:
                        self.job["cached"] += 1
                    continue
                output = self.root / ("worker-" + uuid.uuid4().hex + ".json")
                seed_path = output.with_suffix(".seed.json")
                try:
                    arguments = [sys.executable, "-m", "src.api.annotation_inference",
                        str(self.store.image_path(doc["id"])), str(output), "1" if mobilesam else "0"]
                    if baseline_seed:
                        seed_path.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
                        arguments.append(str(seed_path))
                    result = subprocess.run(arguments,
                        cwd=self.project, capture_output=True, text=True, timeout=900,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    if result.returncode and "out of memory" in (result.stderr or "").lower():
                        env=dict(os.environ);env["ANNOTATION_DEVICE"]="cpu"
                        result=subprocess.run(arguments,
                            cwd=self.project,capture_output=True,text=True,timeout=900,env=env,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
                    if result.returncode or not output.is_file():
                        raise RuntimeError((result.stderr or result.stdout or "Inference failed")[-1800:])
                    proposals = json.loads(output.read_text(encoding="utf-8"))
                    if any(not p.get("rejected") and not p.get("segmentation") for p in proposals.get("parts", [])):
                        raise ValueError("Annotation inference returned detection boxes without anatomical masks; proposals withheld")
                    if proposals.get("provenance", {}).get("image_sha256") != doc["id"]:
                        raise ValueError("Image fingerprint changed; proposals withheld")
                    model_hash = (proposals.get("provenance", {}).get("model2_sha256")
                                  or proposals.get("provenance", {}).get("baseline_source") or "unknown")
                    self.store.cache_prediction(doc["id"],"primary:"+model_hash+":"+uuid.uuid4().hex,proposals)
                    if self.store.get(doc["id"])["revision"]!=doc["revision"]:
                        with self.lock:self.job["cached"]+=1
                        continue
                    doc.update(proposals)
                    doc["ai_original"] = deepcopy(proposals)
                    doc["status"] = "Needs Review"
                    doc["queue_state"]="AI Annotated" if doc.get("parts") else "Needs Review"
                    doc.pop("inference_warning", None)
                    if not doc.get("parts"):doc["inference_warning"]="No anatomical masks were generated. Configure box-guided assistance or review the image; missing predictions do not establish physical absence."
                    elif not doc.get("fish"):doc["inference_warning"]="Cleaned masks are preserved, but Model 1 found no fish owners. Add and assign the visible fish before verification."
                    doc.pop("inference_error",None)
                    doc["validation"] = validate(doc, trusted=True)
                    self.store.commit(doc, doc["revision"], "local inference")
                    self.store.set_setting("segmentation_inference_validated",True)
                finally:
                    output.unlink(missing_ok=True)
                    seed_path.unlink(missing_ok=True)
            except Exception as exc:
                latest=self.store.get(doc["id"])
                if not latest.get("human_edited") and latest["status"]!="Human Verified":
                    latest.update(queue_state="Failed",inference_error=str(exc))
                    latest.setdefault("human_edited",False)
                    self.store.commit(latest,latest["revision"],"inference failure")
                with self.lock:
                    self.job["errors"].append({"image_id": doc["id"], "error": str(exc)})
            finally:
                with self.lock:
                    self.job["done"] += 1
        with self.lock:
            self.job["status"] = "cancelled" if self.cancel.is_set() else "completed_with_errors" if self.job["errors"] else "completed"
            self.job["current"] = None
            self.store.set_setting("last_inference_job",self.job)

    def assist(self,image_id,data):
        image=self.store.image_path(image_id)
        backend=data.get("backend","sam3")
        checkpoint=self.project/("models/sam3/sam3.pt" if backend=="sam3" else "models/experimental/mobilesam/mobile_sam.pt")
        if not checkpoint.is_file():raise ValueError("SAM 3 checkpoint is gated or missing. Approve facebook/sam3 access, authenticate locally, and download models/sam3/sam3.pt.")
        import hashlib
        key="assist:"+hashlib.sha256(json.dumps({"request":data,"checkpoint_mtime":checkpoint.stat().st_mtime_ns},sort_keys=True).encode()).hexdigest()
        with self.store.connection() as db:
            cached=db.execute("SELECT document FROM predictions WHERE image_id=? AND cache_key=?",(image_id,key)).fetchone()
        if cached:return json.loads(cached[0])
        token=uuid.uuid4().hex
        request_path=self.root/("assist-"+token+".request.json");output_path=self.root/("assist-"+token+".json")
        request_path.write_text(json.dumps(data),encoding="utf-8")
        try:
            result=subprocess.run([sys.executable,"-m","src.api.annotation_assist",str(image),str(request_path),str(output_path)],
                cwd=self.project,capture_output=True,text=True,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
            if result.returncode or not output_path.is_file():raise ValueError((result.stderr or result.stdout or "Prompt inference failed")[-1800:])
            candidate=json.loads(output_path.read_text(encoding="utf-8"))
            candidate["cache_key"]=key
            if candidate["provenance"]["image_sha256"]!=image_id:raise ValueError("Image changed during mask refinement")
            self.store.cache_prediction(image_id,key,candidate)
            if backend=="sam3":self.store.set_setting("sam3_validated",True)
            return candidate
        finally:
            request_path.unlink(missing_ok=True);output_path.unlink(missing_ok=True)


async def bounded_body(request, limit):
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > limit:
            raise HTTPException(413, "Request too large")
    return bytes(raw)


def create_router(workspace):
    router = APIRouter(prefix="/api/annotation-datasets", tags=["dataset annotation"])

    def translate(call):
        try:
            return call()
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        except (ValueError, TypeError, OSError) as exc:
            raise HTTPException(409 if "Revision conflict" in str(exc) else 422, str(exc)) from exc

    @router.get("")
    def listing():
        workspace.ensure_resources()
        rows=workspace.store.list()
        for row in rows:
            if row["id"]==workspace.job.get("current"):row["queue_state"]="Processing"
        return {"images": rows,"discovery":workspace.discovery, "sam3_available": (workspace.project/"models/sam3/sam3.pt").is_file(),
                "pilot_limit": 50, "full_dataset_enabled": False}

    @router.get("/capabilities")
    def capabilities():
        from src.inference.model_registry import ModelRegistry
        registry = ModelRegistry(repo_root=workspace.project)
        def info(model_id):
            entry = registry.get_model(model_id)
            if entry is None:
                return {"available": False, "name": model_id}
            try:
                available = registry.resolve_checkpoint_path(entry).is_file()
            except (ValueError, OSError):
                available = False
            return {"available": available, "name": entry.display_name, "task": entry.task}
        annotation_selection=workspace.store.setting("annotation_model",{})
        annotation_info=info(annotation_selection.get("model_id", DEFAULT_ANNOTATION_MODEL_ID))
        if annotation_selection.get("checkpoint"):
            annotation_info={"name":annotation_selection.get("version","Local trained segmentation"),"task":"segment","available":Path(annotation_selection["checkpoint"]).is_file()}
        from src.api.annotation_topology import VERSION
        return {"schema_version": 3, "manual_masks": True, "connectivity_version":VERSION, "pilot_limit": 50,"classes":palette(),
                "model1": info(registry.get_default_model1_id()),
                "model2": info(registry.get_persisted_model2_id()),
                "sam3": {"available": (workspace.project/"models/sam3/sam3.pt").is_file(), "reason": "Official checkpoint access required" if not (workspace.project/"models/sam3/sam3.pt").is_file() else "Checkpoint present; real inference status is recorded per request", "inference_validated":workspace.store.setting("sam3_validated",False)},
                "annotation_model":annotation_info,
                "auto_on_open":workspace.store.setting("auto_on_open",False),
                "assistant_backend":workspace.store.setting("assistant_backend","sam3"),
                "mobilesam": {"available": (workspace.project / "models/experimental/mobilesam/mobile_sam.pt").is_file(),
                              "name": "MobileSAM — optional unvalidated boundary guidance"}}

    @router.post("/images")
    async def upload(request: Request):
        raw = await bounded_body(request, 10 * 1024 * 1024)
        doc, created = await run_in_threadpool(translate, lambda: workspace.store.import_image(raw, unquote(request.headers.get("x-filename", "image"))))
        return {"image": doc, "created": created}

    @router.get("/job")
    def job():
        with workspace.lock:
            return deepcopy(workspace.job)

    @router.post("/jobs/cancel")
    def cancel():
        workspace.cancel.set()
        with workspace.lock:
            if workspace.job["status"]=="running":workspace.job["status"]="cancelling"
        return {"status":"cancelling","note":"Finishes the current image safely, then stops queued images"}

    @router.get("/management")
    def management():
        from src.api.annotation_learning import summary,training_status
        return {**summary(workspace.store),"training_job":training_status(workspace.store)}

    @router.post("/discover")
    def rescan():
        return workspace.ensure_resources(force=True)

    @router.post("/sam3/download")
    def download_sam():
        if workspace.sam_download_thread and workspace.sam_download_thread.is_alive():return {"status":"downloading"}
        workspace.store.set_setting("sam3_download",{"status":"downloading"})
        def run():
            from src.evaluation.download_sam3_checkpoint import download
            workspace.store.set_setting("sam3_download",download(workspace.project))
        workspace.sam_download_thread=Thread(target=run,daemon=True);workspace.sam_download_thread.start()
        return {"status":"downloading","source":"https://huggingface.co/facebook/sam3"}

    @router.get("/sam3/download")
    def sam_status():
        return workspace.store.setting("sam3_download",{"status":"access_required","source":"https://huggingface.co/facebook/sam3"})

    @router.post("/preferences")
    async def preferences(request:Request):
        data=json.loads(await bounded_body(request,4096))
        if type(data.get("auto_on_open",False)) is not bool:raise HTTPException(422,"auto_on_open must be boolean")
        if data.get("assistant_backend","sam3") not in {"sam3","mobilesam_experimental"}:raise HTTPException(422,"Unknown assistant")
        workspace.store.set_setting("auto_on_open",data.get("auto_on_open",False))
        workspace.store.set_setting("assistant_backend",data.get("assistant_backend","sam3"))
        if "milestones" in data:
            values=data["milestones"]
            if not isinstance(values,dict) or set(values)!={"pilot","initial","subsequent"} or any(type(v) is not int or not 1<=v<=10000 for v in values.values()):raise HTTPException(422,"Invalid learning milestones")
            workspace.store.set_setting("learning_milestones",values)
        return {"saved":True,"pilot_validated":workspace.store.setting("pilot_validated",False)}

    @router.get("/json")
    def export_json(image_id:str|None=None,all_annotations:bool=False):
        from src.api.annotation_exports import project_json
        return translate(lambda:project_json(workspace.store,not all_annotations,image_id))

    @router.get("/coco")
    def export_coco():
        from src.api.annotation_exports import coco_json
        return coco_json(workspace.store)

    @router.post("/import-json")
    async def import_json(request:Request):
        from src.api.annotation_exports import import_json as restore
        data=json.loads(await bounded_body(request,64*1024*1024))
        return await run_in_threadpool(translate,lambda:restore(workspace.store,data))

    @router.get("/backup")
    def export_backup():
        from src.api.annotation_exports import backup
        return FileResponse(backup(workspace.store),filename="annotation_backup.zip")

    @router.post("/restore-backup")
    async def restore(request:Request):
        from src.api.annotation_exports import restore_backup
        data=json.loads(await bounded_body(request,8192))
        return await run_in_threadpool(translate,lambda:restore_backup(workspace.store,data["path"]))

    @router.post("/snapshot")
    async def version(request:Request):
        from src.api.annotation_learning import snapshot
        data=json.loads(await bounded_body(request,65536))
        return await run_in_threadpool(translate,lambda:snapshot(workspace.store,data.get("group_splits")))

    @router.post("/train")
    async def train(request:Request):
        from src.api.annotation_learning import start_training
        data=json.loads(await bounded_body(request,8192))
        if workspace.job["status"] in {"running","cancelling"}:raise HTTPException(409,"Finish or cancel inference before retraining")
        return translate(lambda:start_training(workspace.store,workspace.project,data["version"],data.get("epochs",1),data.get("device","cpu")))

    @router.post("/activate")
    async def activate_model(request:Request):
        from src.api.annotation_learning import activate
        data=json.loads(await bounded_body(request,8192))
        return await run_in_threadpool(translate,lambda:activate(workspace.store,data["checkpoint"],workspace.project,data.get("rollback",False)))

    @router.post("/jobs")
    async def start(request: Request):
        try:
            data = json.loads(await bounded_body(request, 64 * 1024))
            if not isinstance(data, dict) or type(data.get("mobilesam", False)) is not bool:
                raise ValueError("Expected an object and boolean mobilesam option")
            return translate(lambda: workspace.start(data["image_ids"], data.get("mobilesam", False),data.get("regenerate",False)))
        except (ValueError, TypeError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/export")
    def export(format: str = "detection"):
        if format not in {"detection", "segmentation"}:
            raise HTTPException(422, "Choose detection or segmentation export")
        return Response(workspace.store.export(segmentation=format == "segmentation"), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="verified_model2_annotations.zip"'})

    @router.get("/pilot")
    def pilot():
        from src.evaluation.annotation_pilot import evaluate_documents
        return evaluate_documents([workspace.store.get(row["id"]) for row in workspace.store.list()])

    @router.get("/images/{image_id}")
    def image(image_id: str):
        from src.api.annotation_topology import assess_connectivity
        doc = translate(lambda: workspace.store.get(image_id))
        doc["connectivity"] = assess_connectivity(doc)
        return doc

    @router.post("/images/{image_id}/connectivity")
    async def connectivity(image_id: str, request: Request):
        from src.api.annotation_topology import assess_connectivity
        doc = translate(lambda: workspace.store.get(image_id))
        data = json.loads(await bounded_body(request, 16 * 1024 * 1024))
        if not isinstance(data, dict):
            raise HTTPException(422, "Expected an annotation object")
        for kind in ("fish", "parts"):
            rows = data.get(kind, doc[kind])
            if not isinstance(rows, list) or len(rows) > 1000 or any(not isinstance(r,dict) or not isinstance(r.get("id"),str) for r in rows):
                raise HTTPException(422, "Invalid annotation array")
            doc[kind] = rows
        errors = translate(lambda: validate(doc))
        if errors:
            raise HTTPException(422, "; ".join(errors))
        return await run_in_threadpool(assess_connectivity, doc)

    @router.get("/images/{image_id}/original")
    def original(image_id: str):
        return FileResponse(translate(lambda: workspace.store.image_path(image_id)))

    @router.get("/images/{image_id}/thumbnail")
    def thumbnail(image_id: str):
        return FileResponse(translate(lambda: workspace.store.thumbnail(image_id)))

    @router.post("/images/{image_id}/geometry")
    async def geometry(image_id: str, request: Request):
        from src.api.annotation_geometry import edit_mask
        doc = translate(lambda: workspace.store.get(image_id))
        try:
            data = json.loads(await bounded_body(request, 16 * 1024 * 1024))
            if not isinstance(data, dict):
                raise ValueError("Expected mask operation object")
            result = await run_in_threadpool(translate, lambda: edit_mask(doc["width"], doc["height"], data.get("segmentation"),
                    data.get("operation"), data.get("points", []), data.get("radius", 8), data.get("other")))
            return {"segmentation": result}
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/images/{image_id}/assist")
    async def assist(image_id:str,request:Request):
        data=json.loads(await bounded_body(request,65536))
        return await run_in_threadpool(translate,lambda:workspace.assist(image_id,data))

    @router.get("/images/{image_id}/history")
    def history(image_id: str):
        return translate(lambda: workspace.store.history(image_id))

    @router.put("/images/{image_id}")
    async def save(image_id: str, request: Request):
        try:
            data = json.loads(await bounded_body(request, 16 * 1024 * 1024))
            if not isinstance(data, dict):
                raise ValueError("Expected an annotation object")
            return await run_in_threadpool(translate, lambda: workspace.store.save_human(image_id, data, str(data.get("reviewer", ""))))
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    return router
