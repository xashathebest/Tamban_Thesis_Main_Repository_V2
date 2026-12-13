"""Lossless project JSON and COCO exports, round-trip import and disk backups."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import zipfile

from src.api.dataset_annotation_store import validate,now
from src.api.annotation_classes import palette


def documents(store, verified=True, image_id=None):
    ids=[image_id] if image_id else [r["id"] for r in store.list()]
    return [d for identity in ids if (d:=store.get(identity)) and
            (not verified or (d["status"]=="Human Verified" and not validate(d,trusted=True,require_masks="any")))]


def project_json(store, verified=True, image_id=None):
    docs=documents(store,verified,image_id)
    return {"format":"tamban_annotation_v2","schema_version":2,"created":now(),"classes":palette(),
            "source_classes":(store.setting("baseline") or {}).get("categories",[]),
            "documents":docs,"history":{d["id"]:store.history(d["id"]) for d in docs}}


def coco_json(store):
    from src.api.annotation_classes import compatibility
    source_categories=(store.setting("baseline") or {}).get("categories",[])
    categories=deepcopy(source_categories) if source_categories else [{"id":p["id"],"name":p["name"]} for p in palette()]
    mapping=compatibility(categories)
    canonical_to_source={v["class_id"]:key for key,v in mapping.items()}
    for p in palette():
        if p["id"] not in canonical_to_source:
            identity=max(c["id"] for c in categories)+1
            categories.append({"id":identity,"name":p["name"]});canonical_to_source[p["id"]]=identity
    result={"info":{"description":"Human-verified Tamban anatomical segmentation","created":now()},
            "categories":categories,"images":[],"annotations":[],"canonical_class_mapping":list(compatibility(categories).values()),
            "source_categories":(store.setting("baseline") or {}).get("categories",[])}
    for doc in documents(store):
        result["images"].append({"id":doc["id"],"file_name":doc["id"]+Path(doc["image_file"]).suffix.lower(),"width":doc["width"],"height":doc["height"],
                                 "fish":doc["fish"],"project_metadata":{k:v for k,v in doc.items() if k not in {"fish","parts","ai_original"}}})
        for row in doc["parts"]:
            if row.get("rejected"):continue
            from src.api.dataset_annotation_store import class_id
            x1,y1,x2,y2=row["bbox"]
            rings=row["segmentation"]["polygons"]
            coco_seg=[[v for p in r for v in p] for r in rings]
            area=sum(abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(r,r[1:]+r[:1])))/2 for r in rings)
            if row["segmentation"].get("holes"):
                import cv2,numpy as np
                mask=np.zeros((doc["height"],doc["width"]),np.uint8)
                cv2.fillPoly(mask,[np.rint(r).astype(np.int32) for r in rings+row["segmentation"]["holes"]],1)
                flat=mask.ravel(order="F");cuts=np.flatnonzero(flat[1:]!=flat[:-1])+1
                counts=np.diff(np.concatenate(([0],cuts,[flat.size]))).tolist()
                if flat[0]:counts.insert(0,0)
                coco_seg={"size":[doc["height"],doc["width"]],"counts":counts};area=int(mask.sum())
            result["annotations"].append({"id":row["id"],"image_id":doc["id"],"category_id":canonical_to_source[class_id(row["part"],row["grade"])],
                "bbox":[x1,y1,x2-x1,y2-y1],"area":area,"iscrowd":0,"segmentation":coco_seg,
                "fish_id":row["fish_id"],"project_annotation":row})
    return result


def import_json(store,payload):
    if isinstance(payload,dict) and "images" in payload and "annotations" in payload:
        if any("project_metadata" not in im for im in payload["images"]) or any("project_annotation" not in a for a in payload["annotations"]):
            raise ValueError("External COCO needs baseline import; this round-trip importer requires project metadata")
        docs=[]
        for im in payload["images"]:
            doc=deepcopy(im["project_metadata"])
            doc.update(id=im["id"],fish=im["fish"],parts=[a["project_annotation"] for a in payload["annotations"] if a["image_id"]==im["id"]])
            docs.append(doc)
        payload={"format":"tamban_annotation_v2","documents":docs}
    if not isinstance(payload,dict) or payload.get("format")!="tamban_annotation_v2":
        raise ValueError("Import a tamban_annotation_v2 JSON export to preserve all project relationships")
    docs=payload.get("documents",[])
    if not isinstance(docs,list) or len(docs)>10000:
        raise ValueError("Invalid document list")
    imported,skipped=0,0
    for incoming in docs:
        identity=incoming["id"]
        if not isinstance(identity,str) or len(identity)!=64 or any(c not in "0123456789abcdef" for c in identity):
            raise ValueError("Invalid image content identity")
        try:
            existing=store.get(identity)
        except KeyError:
            raise ValueError(f"Register original image {identity} before importing its annotations") from None
        if existing.get("human_edited") or existing["status"]=="Human Verified":
            skipped+=1;continue
        restored=deepcopy(incoming)
        # A JSON file cannot redirect serving to an arbitrary filesystem path.
        for key in ("image_file","image_reference","reference_root","width","height"):
            restored.pop(key,None)
            if key in existing:restored[key]=existing[key]
        errors=validate(restored,trusted=restored["status"]=="Human Verified",require_masks="any" if restored["status"]=="Human Verified" else False)
        if errors:raise ValueError("; ".join(errors))
        restored["imported_history"]=payload.get("history",{}).get(identity,[])
        restored["human_edited"]=True
        store.commit(restored,existing["revision"],"annotation JSON import")
        imported+=1
    return {"imported":imported,"protected_existing":skipped}


def backup(store):
    folder=store.root/"backups";folder.mkdir(exist_ok=True)
    target=folder/("annotation_backup_"+now().replace(":","").replace(".","")+".zip")
    with zipfile.ZipFile(target,"x",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("annotations.json",json.dumps(project_json(store,False),allow_nan=False))
        with store.connection() as db:
            archive.writestr("workspace_settings.json",json.dumps({k:json.loads(v) for k,v in db.execute("SELECT key,value FROM settings")}))
            archive.writestr("predictions.json",json.dumps([{"image_id":r[0],"cache_key":r[1],"document":json.loads(r[2])} for r in db.execute("SELECT image_id,cache_key,document FROM predictions")]))
        if (store.root/"baseline").is_dir():
            for file in (store.root/"baseline").rglob("*"):
                if file.is_file() and file.suffix.lower() in {".json",".csv",".txt"}:archive.write(file,"baseline/"+file.relative_to(store.root/"baseline").as_posix())
        for row in store.list():
            image_path=store.image_path(row["id"])
            archive.write(image_path,"images/"+row["id"]+image_path.suffix.lower())
    return target


def restore_backup(store,path):
    import hashlib,shutil
    path=Path(path).resolve()
    if not path.is_relative_to((store.root/"backups").resolve()) or not path.is_file():
        raise ValueError("Restore a backup located in the local annotation backups folder")
    with zipfile.ZipFile(path) as archive:
        payload=json.loads(archive.read("annotations.json"))
        for doc in payload["documents"]:
            try:store.get(doc["id"]);continue
            except KeyError:pass
            identity=doc["id"]
            if len(identity)!=64 or any(c not in "0123456789abcdef" for c in identity):raise ValueError("Invalid backup image identity")
            suffix=Path(doc["image_file"]).suffix.lower()
            if suffix not in {".jpg",".png",".jpeg",".webp",".bmp"}:raise ValueError("Invalid backup image format")
            target=store.root/"images"/(identity+suffix)
            temp=target.with_suffix(suffix+".restore")
            with archive.open("images/"+identity+suffix) as source,temp.open("wb") as output:
                shutil.copyfileobj(source,output,1024*1024)
            from src.api.annotation_datasets import sha256
            if sha256(temp)!=identity:temp.unlink();raise ValueError("Backup image fingerprint mismatch")
            temp.replace(target)
            store.insert(store.blank(identity,doc["filename"],doc["width"],doc["height"],target.name),"backup image restore")
        result=import_json(store,payload)
        identities={d["id"] for d in payload["documents"]}
        if "predictions.json" in archive.namelist():
            for record in json.loads(archive.read("predictions.json")):
                if record["image_id"] in identities:store.cache_prediction(record["image_id"],record["cache_key"],record["document"])
        return result
