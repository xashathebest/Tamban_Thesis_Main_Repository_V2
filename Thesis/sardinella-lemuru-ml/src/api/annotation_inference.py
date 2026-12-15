"""One-image subprocess worker, reusing production adapters without live state."""
from __future__ import annotations

import gc
import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from src.api.dataset_annotation_store import new_id


def fingerprint(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def baseline_proposals(seed, fish, provenance):
    """Propose owners for cleaned masks without replacing source geometry/classes."""
    from copy import deepcopy
    from src.api.dataset_annotation_store import class_id
    from src.inference.association import ParentAnchor, associate_parts_to_parents
    from src.inference.part_types import PartDetection
    from src.api.annotation_topology import ownership_scorer, apply_connectivity

    parts = deepcopy(seed["parts"])
    candidates, rows = [], {}
    for row in parts:
        if row.get("rejected") or not row.get("segmentation"):
            continue
        part = PartDetection.from_source_class(class_id(row["part"], row["grade"]), 1.0,
            tuple(row["bbox"]), row["segmentation"]["polygons"][0])
        candidates.append(part)
        rows[id(part)] = row
    parents = [ParentAnchor(i + 1, tuple(f["bbox"]), f["confidence"]) for i, f in enumerate(fish)]
    scorer = ownership_scorer({key:row["segmentation"] for key,row in rows.items()}, fish, seed["width"], seed["height"])
    for association in associate_parts_to_parents(candidates, parents, candidate_scorer=scorer):
        row = rows[id(association.part)]
        owner = association.track_id
        row.update(fish_id=fish[owner - 1]["id"] if owner else None,
                   association_status=association.status,
                   association_confidence=association.confidence,
                   association_evidence=association.to_dict())
    provenance.update(primary_task="segment", mask_source="cleaned_baseline",
                      baseline_source=seed["baseline_source"],
                      ownership_scope="Model 1 ownership proposals only; cleaned masks and classes retained")
    result = dict(width=seed["width"],height=seed["height"],fish=fish, parts=parts, masks=[],
                  segmentation={"backend":"cleaned_baseline"}, provenance=provenance)
    apply_connectivity(result)
    return result


def whole_fish_guidance(fish, image_path, root, width, height):
    """Model 1 supplies independent anchors; SAM 3 optionally refines their boundaries."""
    from src.api.annotation_topology import raster_mask, component_count
    from src.api.annotation_assist import assist
    from src.api.annotation_geometry import validate_segmentation

    masks, parent_masks, conflicted = [], {}, set()
    segmentation = {"backend":"model1", "sam3_available":False,
                    "reason":"SAM 3 checkpoint unavailable; Model 1 whole-fish anchors are active"}
    if not (root/"models/sam3/sam3.pt").is_file():
        return masks, segmentation, conflicted
    errors = []
    for index,parent in enumerate(fish[:8],1):
        try:
            candidate = assist(image_path,{"backend":"sam3","bbox":list(parent["bbox"]),"points":[],"labels":[]},root)
            geometry = candidate["segmentation"]
            validate_segmentation(geometry,width,height)
            mask = raster_mask(geometry,(height,width))
            if component_count(mask) != 1:
                raise ValueError("SAM 3 whole-fish candidate has disconnected pieces; Model 1 anchor retained")
            from math import ceil, floor
            a,b,c,d = parent["bbox"]
            support = int(mask[max(0,ceil(b)):min(height,floor(d)+1),max(0,ceil(a)):min(width,floor(c)+1)].sum())/max(1,int(mask.sum()))
            if support < .80:
                raise ValueError("SAM 3 whole-fish candidate extends outside its Model 1 anchor")
            parent_masks[index] = mask
            parent.update(segmentation=geometry,mask_source="SAM 3",mask_provenance=candidate["provenance"])
            masks.append({"fish_id":parent["id"],"contours":geometry["polygons"],
                          "provenance":candidate["provenance"],"ownership_status":"AI Proposed"})
        except Exception as exc:
            errors.append({"fish_id":parent["id"],"error":str(exc)})
    for a in parent_masks:
        for b in parent_masks:
            if a<b and int((parent_masks[a]&parent_masks[b]).sum())/max(1,min(int(parent_masks[a].sum()),int(parent_masks[b].sum())))>.2:
                conflicted.update((a,b))
    segmentation.update(backend="model1+sam3",sam3_available=True,errors=errors,
                        generated_whole_fish_masks=len(parent_masks),parent_prompt_limit=8)
    for index in conflicted:
        fish[index-1]["whole_fish_mask_conflict"] = True
    return masks, segmentation, conflicted


def infer(image_path, use_mobilesam=False, seed_document=None):
    import cv2
    import torch
    from src.inference.association import ParentAnchor, associate_parts_to_parents
    from src.inference.model_registry import DEFAULT_ANNOTATION_MODEL_ID, ModelRegistry
    from src.inference.model_adapters import create_part_adapter
    from src.inference.yolo_fish_detector import YoloFishDetector, resolve_yolo_fish_detector_model_path
    from src.preprocessing.dataset_utils import project_root

    started = perf_counter()
    root = project_root()
    registry = ModelRegistry(repo_root=root)
    entry1 = registry.get_model(registry.get_default_model1_id())
    # Annotation segmentation selection is independent from production Model 2.
    from src.api.dataset_annotation_store import AnnotationStore
    settings=AnnotationStore(root/"data/annotation_workspace")
    selected=settings.setting("annotation_model", {})
    entry2 = registry.get_model(selected.get("model_id", DEFAULT_ANNOTATION_MODEL_ID))
    if selected.get("checkpoint"):
        from dataclasses import replace
        prototype=registry.get_model("yolo26n_seg_exp4")
        entry2=replace(prototype,id=selected.get("version","annotation_candidate"),path=selected["checkpoint"],
                       sha256=selected.get("sha256"),input_size=selected.get("imgsz",640))
    baseline = bool(seed_document and seed_document.get("baseline_source"))
    if entry1 is None or (entry2 is None and not baseline):
        raise ValueError("Registered Model 1 and Model 2 are required")
    path1 = resolve_yolo_fish_detector_model_path(root, os.getenv("FISH_DETECTOR_MODEL_PATH"))
    path2 = registry.resolve_checkpoint_path(entry2) if not baseline else None
    if not baseline and (entry2.task != "segment" or entry2.adapter != "yolo_segmentation"):
        raise ValueError("Annotation requires a segmentation checkpoint; detection models are only spatial guidance")
    if not path1 or not path1.is_file() or (not baseline and not path2.is_file()):
        raise ValueError("Local model weights unavailable; no weights are downloaded")
    device = os.getenv("ANNOTATION_DEVICE",settings.setting("annotation_device","cpu"))
    cuda = device.startswith("cuda")
    if cuda:
        if not torch.cuda.is_available():
            raise RuntimeError("Requested annotation CUDA device is unavailable")
        torch.cuda.set_device(torch.device(device))
        torch.cuda.init()
        torch.cuda.reset_peak_memory_stats(device)
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("Image decoding failed")
    if baseline and (seed_document["width"],seed_document["height"]) != (image.shape[1],image.shape[0]):
        raise ValueError("Cleaned mask dimensions do not match the original image; correct the source coordinates before inference")
    provenance = {"model1_sha256": fingerprint(path1), "model2_sha256": fingerprint(path2) if not baseline else None,
                  "image_sha256": fingerprint(image_path),
                  "model1": str(path1), "model2": entry2.id if not baseline else "cleaned_baseline", "model2_path": str(path2) if path2 else None, "device": device,
                  "model1_imgsz": int(os.getenv("FISH_DETECTOR_IMAGE_SIZE", str(entry1.input_size))),
                  "model2_imgsz": int(os.getenv("FISH_QUALITY_IMAGE_SIZE", str(entry2.input_size))) if not baseline else None,
                  "model1_confidence": float(os.getenv("FISH_DETECTION_CONFIDENCE", "0.5")),
                  "model2_confidence": float(os.getenv("FISH_QUALITY_CONFIDENCE", os.getenv("FISH_SEGMENTATION_CONFIDENCE", "0.25"))),
                  "segmentation_requested": "mobilesam_experimental" if use_mobilesam else "none"}
    provenance["pipeline_sha256"]=fingerprint(Path(__file__))
    detector = YoloFishDetector(path1, device=device, image_size=provenance["model1_imgsz"],
        confidence_threshold=provenance["model1_confidence"],
        iou_threshold=float(os.getenv("FISH_DETECTOR_IOU", "0.70")),
        max_detections=int(os.getenv("FISH_DETECTOR_MAX_DETECTIONS", "132")))
    stage = perf_counter()
    if not detector.load():
        raise RuntimeError(detector.error or "Model 1 load failed")
    detections = detector.detect(image)
    fish = [dict(id=new_id(), bbox=list(d.bbox), confidence=d.confidence, source="Model 1",
                 status="AI Proposed", rejected=False, missing={}) for d in detections]
    try:
        prior_fish=settings.get(provenance["image_sha256"])["fish"]
    except KeyError:prior_fish=[]
    used=set()
    for current in fish:
        candidates=[]
        a=current["bbox"]
        for old in prior_fish:
            if old["id"] in used or old.get("rejected"):continue
            b=old["bbox"]
            intersection=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
            union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
            candidates.append((intersection/union if union else 0,old["id"]))
        if candidates:
            overlap,identity=max(candidates)
            if overlap>=.5:current["id"]=identity;used.add(identity)
    provenance["model1_seconds_including_load"] = perf_counter() - stage
    del detector
    gc.collect()
    if cuda:
        torch.cuda.empty_cache()
    masks, segmentation, conflicted = whole_fish_guidance(fish,image_path,root,image.shape[1],image.shape[0])
    if baseline:
        result = baseline_proposals(seed_document, fish, provenance)
        result["masks"] = masks
        result["segmentation"].update(segmentation,anatomical_mask_source="cleaned_baseline")
        provenance["elapsed_seconds"] = perf_counter() - started
        return result
    # Production registry adapters preserve exact classes and original coordinates.
    stage = perf_counter()
    adapter = create_part_adapter(entry2, path2)
    try:
        if not adapter.load(device=device, fp16=False):
            raise RuntimeError(adapter.error or "Model 2 load failed")
        parts, _ = adapter.predict(image, provenance["model2_confidence"], provenance["model2_imgsz"])
        from src.inference.part_types import PartDetection
        import math
        roi_runs=0
        for parent in fish[:16]:
            box=parent["bbox"]
            observed={p.region for p in parts if box[0]<p.center[0]<box[2] and box[1]<p.center[1]<box[3]}
            if {"Head","Body"}.issubset(observed):continue
            x1=max(0,math.floor(box[0]));y1=max(0,math.floor(box[1]));x2=min(image.shape[1],math.ceil(box[2]));y2=min(image.shape[0],math.ceil(box[3]))
            crop=image[y1:y2,x1:x2]
            if not crop.size:continue
            local,_=adapter.predict(crop,provenance["model2_confidence"],provenance["model2_imgsz"]);roi_runs+=1
            for p in local:
                if not p.mask:continue
                global_box=(p.bbox[0]+x1,p.bbox[1]+y1,p.bbox[2]+x1,p.bbox[3]+y1)
                # Reuse native model masks, with only the crop coordinate offset.
                if any(q.source_class_id==p.source_class_id and max(0,min(q.bbox[2],global_box[2])-max(q.bbox[0],global_box[0]))*max(0,min(q.bbox[3],global_box[3])-max(q.bbox[1],global_box[1]))/max(1,(global_box[2]-global_box[0])*(global_box[3]-global_box[1]))>.7 for q in parts):continue
                parts.append(PartDetection.from_source_class(p.source_class_id,p.confidence,global_box,[(x+x1,y+y1) for x,y in p.mask]))
        provenance["anatomical_roi_retries"]=roi_runs
        provenance["inference_mode"]="full frame plus incomplete-parent ROI proposals; ownership still validated globally"
    finally:
        adapter.unload()
        del adapter
        gc.collect()
        if cuda:
            torch.cuda.empty_cache()
    provenance["model2_seconds_including_load"] = perf_counter() - stage
    assisted_geometry={}
    sam3_path=root/"models/sam3/sam3.pt"
    assistant_backend=settings.setting("assistant_backend","sam3")
    prompt_checkpoint=sam3_path if assistant_backend=="sam3" else root/"models/experimental/mobilesam/mobile_sam.pt"
    provenance["sam3_status"]="checkpoint_available_not_yet_validated" if sam3_path.is_file() else "official_checkpoint_access_required"
    if prompt_checkpoint.is_file() and settings.setting("box_guided_assistance",True):
        from src.api.annotation_assist import assist
        from src.inference.part_types import PartDetection
        guide_entry=registry.get_model("effnetv2m_retinanet")
        guide=create_part_adapter(guide_entry,registry.resolve_checkpoint_path(guide_entry))
        try:
            guide_parts=[]
            if guide.load(device=device,fp16=False):
                guide_parts,_=guide.predict(image,provenance["model2_confidence"],guide_entry.input_size)
                for parent in fish[:16]:
                    box=parent["bbox"];x1=max(0,math.floor(box[0]));y1=max(0,math.floor(box[1]));x2=min(image.shape[1],math.ceil(box[2]));y2=min(image.shape[0],math.ceil(box[3]))
                    crop=image[y1:y2,x1:x2]
                    if not crop.size:continue
                    local,_=guide.predict(crop,provenance["model2_confidence"],guide_entry.input_size)
                    for p in local:guide_parts.append(PartDetection.from_source_class(p.source_class_id,p.confidence,(p.bbox[0]+x1,p.bbox[1]+y1,p.bbox[2]+x1,p.bbox[3]+y1)))
            else:provenance["localizer_error"]=guide.error
        finally:
            guide.unload();del guide;gc.collect()
            if cuda:torch.cuda.empty_cache()
        def overlap(a,b):
            intersection=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
            union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
            return intersection/union if union else 0
        failures=[]
        for guide_part in sorted(guide_parts,key=lambda p:-p.confidence)[:8]:
            if any(p.region==guide_part.region and overlap(p.bbox,guide_part.bbox)>=.5 for p in parts):continue
            try:
                candidate=assist(image_path,{"backend":assistant_backend,"bbox":list(guide_part.bbox),"points":[],"labels":[]},root)
                geometry=candidate["segmentation"]
                refined=PartDetection.from_source_class(guide_part.source_class_id,guide_part.confidence,guide_part.bbox,geometry["polygons"][0])
                parts.append(refined);assisted_geometry[id(refined)]=candidate
            except Exception as exc:failures.append(str(exc))
        provenance["box_assistance"]={"localizer":guide_entry.id,"proposals":len(assisted_geometry),"errors":failures}
    parents = [ParentAnchor(i + 1, tuple(f["bbox"]), f["confidence"]) for i, f in enumerate(fish)]
    if not sam3_path.is_file() and use_mobilesam and parents:
        from src.inference.experimental_segmentation import ExperimentalFrameSegmentation
        stage = perf_counter()
        engine = ExperimentalFrameSegmentation(image, fingerprint(image_path))
        engine.prepare(parents)
        segmentation = {"backend": "mobilesam_experimental", "sam3_available": False,
                        "validation": "unvalidated boundary guidance only", "diagnostics": engine.diagnostics()}
        for parent in parents:
            report = engine.report(parent.track_id)
            if report.get("ownership", {}).get("conflicting_parent_ids"):
                conflicted.add(parent.track_id)
            # Exclusive visual pixels only; conflicting pixels are withheld by existing code.
            overlay = report.get("mask_overlay", {})
            masks.append({"fish_id": fish[parent.track_id - 1]["id"],
                          "contours": overlay.get("contours", []),
                          "ownership_status": report.get("ownership_status"),
                          "reason": report.get("reasons", []),
                          "provenance": report.get("provenance", {})})
        provenance["segmentation_seconds"] = perf_counter() - stage
    proposals = []
    withheld=[]
    # Mask containment augments annotation ownership; production association and
    # all grade weights/thresholds remain untouched.
    from src.api.annotation_topology import ownership_scorer, apply_connectivity
    geometries = {id(p):assisted_geometry[id(p)]["segmentation"] if id(p) in assisted_geometry
                  else {"polygons":[[list(point) for point in p.mask]],"holes":[]} for p in parts if p.mask}
    score_mask = ownership_scorer(geometries,fish,image.shape[1],image.shape[0])
    for association in associate_parts_to_parents(parts, parents,candidate_scorer=score_mask):
        part = association.part
        row = association.to_dict()
        owner = association.track_id
        status = association.status
        if owner in conflicted:
            owner, status = None, "AMBIGUOUS"
        if not part.mask or len(part.mask)<3:
            withheld.append({"class_id":part.source_class_id,"reason":"No native anatomical mask"})
            continue
        from src.api.annotation_geometry import validate_segmentation
        mask_geometry={"polygons":[[list(p) for p in part.mask]],"holes":[]}
        try:
            validate_segmentation(mask_geometry,image.shape[1],image.shape[0])
        except ValueError as exc:
            withheld.append({"class_id":part.source_class_id,"reason":str(exc)})
            continue
        proposals.append(dict(id=new_id(), bbox=list(part.bbox), confidence=part.confidence,
            segmentation={"polygons": [[list(p) for p in part.mask]], "holes": []} if part.mask and len(part.mask) >= 3 else None,
            part=part.region, grade=part.grade, source="Anatomical segmentation model", source_class_id=part.source_class_id,
            fish_id=fish[owner-1]["id"] if owner else None,
            association_status=status, association_confidence=association.confidence,
            association_evidence=row, status="AI Proposed" if status == "ASSIGNED" else "Needs Review",
            rejected=False))
        if id(part) in assisted_geometry:
            proposals[-1].update(segmentation=assisted_geometry[id(part)]["segmentation"],source="EfficientNet localization + "+assistant_backend+" mask",status="Needs Review",assistant_provenance=assisted_geometry[id(part)]["provenance"])
        # Extremely rectangular native model output is still a model prediction,
        # not a trustworthy boundary. Keep it visible as a review candidate.
        ring=list(part.mask)
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))/2
        box_area=(part.bbox[2]-part.bbox[0])*(part.bbox[3]-part.bbox[1])
        if box_area and area/box_area>.97:
            proposals[-1].update(status="Needs Review",boundary_warning="Near-rectangular native model mask; refine boundary")
    provenance["withheld_masks"]=withheld
    provenance["primary_task"]="segment"
    result = dict(width=image.shape[1],height=image.shape[0],fish=fish,parts=proposals,
                  masks=masks,segmentation=segmentation,provenance=provenance)
    apply_connectivity(result)
    from src.inference.grading_engine import calculate_part_scores,load_grading_config
    from src.inference.grading_policy import FishGradingInput,grade_fish
    from src.inference.part_types import PartDetection
    config=load_grading_config()
    for index,parent in enumerate(fish,1):
        owned=[p for p in proposals if p["fish_id"]==parent["id"] and p["association_status"]=="ASSIGNED"]
        evidence=[PartDetection.from_source_class(p["source_class_id"],p["confidence"],tuple(p["bbox"])) for p in owned]
        scores,presence,_=calculate_part_scores(evidence)
        ambiguous=any(index in p.get("association_evidence",{}).get("ambiguous_track_ids",[]) for p in proposals)
        verdict=grade_fish(FishGradingInput(part_scores=scores,presence_confidence=presence,
            association_status="AMBIGUOUS" if ambiguous else "ASSIGNED"),config.to_policy())
        parent.update(proposed_grade=verdict.final_grade or "Ungraded",grading_proposal=verdict.to_dict(),rejection_assessment="Not assessed")
    provenance["grading_scope"]="Existing configured policy, single-image proposal only; whole-fish human rejection remains independent"
    provenance["elapsed_seconds"] = perf_counter() - started
    provenance["gpu_peak_allocated_mib"] = torch.cuda.max_memory_allocated(device) / 1024**2 if cuda else 0
    provenance["gpu_peak_reserved_mib"] = torch.cuda.max_memory_reserved(device) / 1024**2 if cuda else 0
    provenance["memory_scope"] = "annotation subprocess only; CPU default; live process memory excluded"
    return result


if __name__ == "__main__":
    seed = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8")) if len(sys.argv) > 4 else None
    result = infer(Path(sys.argv[1]), use_mobilesam=sys.argv[3] == "1", seed_document=seed)
    Path(sys.argv[2]).write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
