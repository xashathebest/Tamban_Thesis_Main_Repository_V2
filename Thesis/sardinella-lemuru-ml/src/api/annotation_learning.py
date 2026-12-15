"""Versioned local training inputs; verification, training and activation are separate."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import uuid

from src.api.dataset_annotation_store import class_id,validate,now
from src.api.annotation_datasets import sha256
from src.api.annotation_classes import palette
from src.inference.model_registry import DEFAULT_ANNOTATION_MODEL_ID, ModelRegistry


def candidates(store):
    baseline=store.setting("baseline") or {}
    source=[]
    if baseline.get("archive"):
        path=Path(baseline["archive"])/"index.json"
        if path.is_file():
            for row in json.loads(path.read_text(encoding="utf-8")):
                doc=row["document"]
                if not doc.get("baseline_conversion_issues") and doc.get("parts"):
                    doc["training_origin"]="cleaned_source_baseline"
                    source.append(doc)
    by_id={d["id"]:d for d in source}
    for row in store.list():
        if row["status"]!="Human Verified":continue
        doc=store.get(row["id"])
        if not validate(doc,trusted=True,require_masks=True):
            doc["training_origin"]="human_verified_workspace"
            by_id[doc["id"]]=doc
    return list(by_id.values())


def summary(store):
    rows=store.list();verified=[r for r in rows if r["status"]=="Human Verified"]
    used=set(store.setting("trained_image_ids",[]))
    eligible=candidates(store)
    counts=Counter()
    groups=Counter()
    for doc in eligible:
        groups[doc.get("capture_group","unknown")]+=1
        for part in doc["parts"]:
            if not part.get("rejected"):counts[part["part"]+" / "+part["grade"]]+=1
    milestones=store.setting("learning_milestones",{"pilot":50,"initial":100,"subsequent":250})
    fresh=sum(r["id"] not in used for r in verified)
    return {"registered_images":len(rows),"verified_images":len(verified),"new_verified_not_trained":fresh,
            "training_candidates":len(eligible),"capture_groups":dict(groups),"class_counts":dict(counts),
            "milestones":milestones,"retraining_suggested":fresh>=milestones["initial"],
            "active_model":store.setting("annotation_model",{"model_id":DEFAULT_ANNOTATION_MODEL_ID}),
            "versions":store.setting("dataset_versions",[]),"baseline":store.setting("baseline"),
            "raw_registration":store.setting("raw_registration"),"group_splits":store.setting("group_splits",{}),
            "pilot_validated":store.setting("pilot_validated",False),
            "note":"Saving annotations does not train or change model weights. Source baseline completeness and specimen independence remain study limitations."}


def snapshot(store, group_splits=None):
    assignments=group_splits or store.setting("group_splits",{})
    if any(v not in {"train","val","test"} for v in assignments.values()):
        raise ValueError("Group partitions must be train, val or test")
    docs=candidates(store)
    version="dataset_"+uuid.uuid4().hex[:12]
    folder=store.root/"versions"/version
    folder.mkdir(parents=True,exist_ok=False)
    records=[];counts=Counter();class_counts={k:Counter() for k in ("train","val","test")};issues=[]
    for doc in docs:
        group=doc.get("capture_group","unknown")
        subset=assignments.get(group,"train")
        labels=[];unsupported=[]
        for part in doc["parts"]:
            if part.get("rejected"):continue
            seg=part.get("segmentation")
            if not seg or seg.get("holes") or len(seg["polygons"])!=1:
                unsupported.append(part["id"]);continue
            cls=class_id(part["part"],part["grade"])
            labels.append(str(cls)+" "+" ".join(f"{v:.10f}" for p in seg["polygons"][0] for v in (p[0]/doc["width"],p[1]/doc["height"])))
        if unsupported:
            issues.append({"image_id":doc["id"],"unsupported_annotations":unsupported});continue
        image=store.image_path(doc["id"])
        if sha256(image)!=doc["id"]:
            raise ValueError("Source image content changed; snapshot was stopped")
        for kind in ("images","labels"):(folder/kind/subset).mkdir(parents=True,exist_ok=True)
        image_name=doc["id"]+image.suffix.lower()
        os.link(image,folder/"images"/subset/image_name)
        label_path=folder/"labels"/subset/(doc["id"]+".txt")
        label_path.write_text("\n".join(labels)+("\n" if labels else ""),encoding="utf-8")
        counts[subset]+=1
        for part in doc["parts"]:
            if not part.get("rejected"):class_counts[subset][class_id(part["part"],part["grade"])]+=1
        records.append({"id":doc["id"],"revision":doc["revision"],"capture_group":group,"split":subset,
                        "source":str(image),"image_sha256":doc["id"],"label_sha256":sha256(label_path),
                        "origin":doc.get("training_origin"),"document":doc})
    # Near duplicates reported by the cleaned archive must remain in the same split.
    baseline=store.setting("baseline") or {}
    near=Path(baseline.get("archive",store.root))/"near_duplicate_candidates.csv"
    leakage=[]
    if near.is_file():
        import csv
        split_by_id={r["id"]:r["split"] for r in records}
        for pair in csv.DictReader(near.read_text().splitlines()):
            a,b=Path(pair["image_1"]).stem,Path(pair["image_2"]).stem
            if a in split_by_id and b in split_by_id and split_by_id[a]!=split_by_id[b]:leakage.append([a,b])
    blockers=[]
    split_by_id={r["id"]:r["split"] for r in records}
    for pair in (store.setting("near_duplicates") or {}).get("pairs",[]):
        if pair["a"] in split_by_id and pair["b"] in split_by_id and split_by_id[pair["a"]]!=split_by_id[pair["b"]]:leakage.append([pair["a"],pair["b"]])
    if any(not counts[k] for k in ("train","val","test")):
        blockers.append("Provide verified, separate capture/specimen groups for nonempty train, validation and test sets. No random frame split is substituted.")
    if leakage:blockers.append("Near-duplicate candidates cross evaluation partitions")
    missing={subset:[p["name"] for p in palette() if class_counts[subset][p["id"]]==0] for subset in class_counts}
    manifest={"version":version,"created":now(),"counts":dict(counts),"class_counts":{k:dict(v) for k,v in class_counts.items()},
              "missing_classes":missing,"records":records,"conversion_issues":issues,"blockers":blockers,
              "training_ready":not blockers,"source_baseline_sha256":baseline.get("zip_sha256"),
              "independence":"capture groups isolated; physical specimen independence must be established by study metadata"}
    (folder/"snapshot.json").write_text(json.dumps(manifest,allow_nan=False),encoding="utf-8")
    (folder/"data.yaml").write_text("path: "+json.dumps(str(folder.resolve()))+"\ntrain: images/train\nval: images/val\ntest: images/test\nnc: 12\nannotation_unit: fish_part\nnames:\n"+"".join(f'  {p["id"]}: {p["name"]}\n' for p in palette()),encoding="utf-8")
    versions=store.setting("dataset_versions",[])
    entry={k:manifest[k] for k in ("version","created","counts","missing_classes","blockers","training_ready")}
    entry["path"]=str(folder);entry["snapshot_sha256"]=sha256(folder/"snapshot.json")
    store.set_setting("dataset_versions",versions+[entry])
    store.set_setting("group_splits",assignments)
    return entry


def training_status(store):
    job=store.setting("training_job",{"status":"idle"})
    if job.get("status_file") and Path(job["status_file"]).is_file():
        try:
            state={**job,**json.loads(Path(job["status_file"]).read_text(encoding="utf-8"))}
            if state.get("status") in {"running","starting"} and state.get("pid"):
                import psutil
                if not psutil.pid_exists(state["pid"]):state.update(status="interrupted",error="Training process exited without a completion record; saved annotations and dataset version are intact")
            return state
        except ValueError:pass
    return job


def start_training(store,project,version,epochs=1,device="cpu"):
    if type(epochs) is not int or not 1<=epochs<=100:
        raise ValueError("Epoch count must be 1–100")
    if device not in {"cpu","0","cuda:0"}:raise ValueError("Use cpu or CUDA device 0")
    selected=next((v for v in store.setting("dataset_versions",[]) if v["version"]==version),None)
    if not selected:raise ValueError("Unknown immutable dataset version")
    if not selected["training_ready"]:raise ValueError("; ".join(selected["blockers"]))
    if training_status(store).get("status") in {"starting","running"}:raise ValueError("Training is already running")
    job_id="train_"+uuid.uuid4().hex[:12];output=store.root/"training"/job_id;output.mkdir(parents=True)
    request={"version":selected,"epochs":epochs,"batch":1,"imgsz":640,"device":device,"output":str(output.resolve()),
             "initial":store.setting("annotation_model",{"model_id":DEFAULT_ANNOTATION_MODEL_ID}),"store_root":str(store.root.resolve())}
    request_path=output/"request.json";request_path.write_text(json.dumps(request),encoding="utf-8")
    with (output/"worker.log").open("w",encoding="utf-8") as log:
        process=subprocess.Popen([sys.executable,"-u","-m","src.training.annotation_train",str(request_path.resolve())],
            cwd=project,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    job={"id":job_id,"status":"starting","pid":process.pid,"status_file":str((output/"status.json").resolve()),"output":str(output.resolve())}
    store.set_setting("training_job",job)
    return job


def activate(store,checkpoint,project,rollback=False):
    project=Path(project).resolve()
    checkpoint=(project/Path(checkpoint)).resolve()
    allowed=(store.root/"training").resolve()
    registry=ModelRegistry(project)
    builtins={registry.resolve_checkpoint_path(entry):entry for model_id in (DEFAULT_ANNOTATION_MODEL_ID,"yolo26n_seg_exp4")
              if (entry:=registry.get_model(model_id))}
    builtin=builtins.get(checkpoint)
    if not (checkpoint.is_relative_to(allowed) or builtin) or not checkpoint.is_file():
        raise ValueError("Choose an existing local annotation training checkpoint")
    digest=sha256(checkpoint)
    if builtin and digest!=builtin.sha256:
        raise ValueError("Registered annotation checkpoint failed checksum validation")
    from ultralytics import YOLO
    from src.inference.yolo_quality_model import validate_yolo_quality_class_mapping
    model=YOLO(str(checkpoint))
    if model.task!="segment":raise ValueError("Activation requires a segmentation checkpoint")
    validate_yolo_quality_class_mapping(model.names)
    prior=store.setting("annotation_model",{"model_id":DEFAULT_ANNOTATION_MODEL_ID})
    if not rollback:
        status=training_status(store)
        if status.get("status")!="completed" or not status.get("validation_comparison"):
            raise ValueError("Evaluate candidate and previous checkpoint before activation")
        if checkpoint!=Path(status["checkpoint"]).resolve():
            raise ValueError("Choose the checkpoint from the recorded validation comparison")
        if status["validation_comparison"]["candidate_mask_map"]<status["validation_comparison"]["previous_mask_map"]:
            raise ValueError("Candidate mask mAP regressed on the validation set; activation withheld")
    elif not builtin and not any(h.get("selection",{}).get("checkpoint")==str(checkpoint) for h in store.setting("annotation_model_history",[])):
        raise ValueError("Rollback requires a previously active annotation checkpoint")
    history=store.setting("annotation_model_history",[])
    history.append({"selection":prior,"changed":now()})
    value=({"model_id":builtin.id} if builtin else
           {"checkpoint":str(checkpoint),"sha256":digest,"version":checkpoint.parent.parent.name,"imgsz":640})
    store.set_setting("annotation_model_history",history)
    store.set_setting("annotation_model",value)
    return value
