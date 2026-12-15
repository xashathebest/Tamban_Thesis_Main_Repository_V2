"""Explicit isolated annotation retraining from an immutable, verified snapshot."""
from pathlib import Path
import json
import sys
from datetime import datetime,timezone


def main(request_path):
    request=json.loads(Path(request_path).read_text(encoding="utf-8"))
    output=Path(request["output"]);status_path=output/"status.json"
    def status(**values):
        temp=status_path.with_suffix(".tmp")
        temp.write_text(json.dumps({"output":str(output),**values},allow_nan=False),encoding="utf-8")
        temp.replace(status_path)
    try:
        status(status="running",phase="snapshot_validation")
        from src.api.annotation_datasets import sha256
        version=request["version"];folder=Path(version["path"])
        if sha256(folder/"snapshot.json")!=version["snapshot_sha256"]:
            raise ValueError("Dataset snapshot changed")
        manifest=json.loads((folder/"snapshot.json").read_text(encoding="utf-8"))
        if not manifest["training_ready"]:raise ValueError("Dataset preflight is blocked")
        for row in manifest["records"]:
            if sha256(row["source"])!=row["image_sha256"] or sha256(folder/"labels"/row["split"]/(row["id"]+".txt"))!=row["label_sha256"]:
                raise ValueError("A snapshot image or label changed")
        from ultralytics import YOLO
        import torch
        from src.api.dataset_annotation_store import AnnotationStore
        from src.inference.model_registry import DEFAULT_ANNOTATION_MODEL_ID, ModelRegistry
        from src.inference.yolo_quality_model import validate_yolo_quality_class_mapping
        project=Path(__file__).resolve().parents[2]
        initial=request["initial"].get("checkpoint")
        if not initial:
            registry=ModelRegistry(project)
            initial=str(registry.resolve_checkpoint_path(request["initial"].get("model_id",DEFAULT_ANNOTATION_MODEL_ID)))
        model=YOLO(initial)
        if model.task!="segment":raise ValueError("Initial model is not anatomical segmentation")
        validate_yolo_quality_class_mapping(model.names)
        device=request["device"]
        cuda=device!="cpu"
        if cuda:
            if not torch.cuda.is_available():raise RuntimeError("Requested CUDA training device is unavailable")
            torch.cuda.init();torch.cuda.reset_peak_memory_stats(0)
        data=str(folder/"data.yaml")
        status(status="running",phase="previous_validation")
        previous=model.val(data=data,split="val",imgsz=request["imgsz"],batch=1,device=device,workers=0,plots=False,
                           project=str(output),name="previous_val",verbose=False)
        previous_map=float(previous.seg.map)
        status(status="running",phase="training",epochs=request["epochs"])
        model.train(data=data,epochs=request["epochs"],batch=1,imgsz=request["imgsz"],device=device,workers=0,
                    project=str(output),name="run",exist_ok=False,plots=False,amp=False,seed=42,
                    optimizer="AdamW",lr0=.0001,patience=10,save=True,cache=False)
        best=output/"run/weights/best.pt"
        candidate=YOLO(str(best))
        metrics=candidate.val(data=data,split="val",imgsz=request["imgsz"],batch=1,device=device,workers=0,plots=False,
                              project=str(output),name="candidate_val",verbose=False)
        # The independent test set is not used for selection or this comparison.
        value={"status":"completed","checkpoint":str(best.resolve()),"checkpoint_sha256":sha256(best),
               "dataset_version":version["version"],"validation_comparison":{"candidate_mask_map":float(metrics.seg.map),"previous_mask_map":previous_map},
               "gpu_peak_allocated_mib":torch.cuda.max_memory_allocated(0)/1024**2 if cuda else 0,
               "gpu_peak_reserved_mib":torch.cuda.max_memory_reserved(0)/1024**2 if cuda else 0,
               "test_evaluated":False,"completed":datetime.now(timezone.utc).isoformat()}
        status(**value)
        store=AnnotationStore(Path(request.get("store_root",project/"data/annotation_workspace")))
        used=set(store.setting("trained_image_ids",[]))
        used.update(row["id"] for row in manifest["records"] if row["split"]=="train")
        store.set_setting("trained_image_ids",sorted(used))
    except Exception as exc:
        status(status="failed",error=type(exc).__name__+": "+str(exc))
        raise


if __name__=="__main__":
    main(sys.argv[1])
