"""Fit provisional protocol-matched width references without using diagnostics.

Validation/test acquisitions and cross-split image groups are excluded. This
does not validate biological cutoffs, masks, specimen independence or accuracy.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np

from src.features.scoped_geometry import measure_visible_geometry, VERSION


def capture_group(image):
    return str(image.get("extra",{}).get("name") or image["file_name"].split(".rf.")[0]).replace("_jpg",".jpg").replace("_png",".png").casefold()


def build_references(dataset, output, *, diagnostic_hashes=(), diagnostic_groups=()):
    dataset=Path(dataset)
    documents={name:json.loads((dataset/name/"_annotations.coco.json").read_text(encoding="utf-8"))
               for name in ("train","valid","test") if (dataset/name/"_annotations.coco.json").exists()}
    groups={name:{capture_group(i) for i in doc["images"]} for name,doc in documents.items()}
    excluded=set().union(*(g for name,g in groups.items() if name!="train"))
    conflicts=sorted(groups.get("train",set()) & excluded)
    excluded.update(capture_group({"file_name":name}) for name in diagnostic_groups)
    held_hashes=set(diagnostic_hashes)
    for name,doc in documents.items():
        if name=="train":continue
        for image in doc["images"]:
            path=dataset/name/image["file_name"]
            if path.exists():held_hashes.add(sha256(path.read_bytes()).hexdigest())
    train=documents["train"]
    categories={c["id"]:c["name"] for c in train["categories"]}
    annotations=defaultdict(list)
    for a in train["annotations"]:annotations[a["image_id"]].append(a)
    seen=set();records=[];skipped=Counter()
    for image in train["images"]:
        group=capture_group(image)
        if group in excluded or group in seen:
            skipped["cross_split_or_repeated_acquisition"]+=1;continue
        path=dataset/"train"/image["file_name"]
        if not path.exists():skipped["missing_image"]+=1;continue
        digest=sha256(path.read_bytes()).hexdigest()
        if digest in held_hashes:skipped["held_out_or_diagnostic_hash"]+=1;continue
        seen.add(group)
        shape=(image["height"],image["width"])
        body_rows=[a for a in annotations[image["id"]] if categories.get(a["category_id"],"").endswith("_Body")]
        masks=[]
        for a in body_rows:
            mask=np.zeros(shape,np.uint8)
            for polygon in a.get("segmentation",[]):
                if isinstance(polygon,list) and len(polygon)>=6:
                    cv2.fillPoly(mask,[np.rint(np.asarray(polygon).reshape(-1,2)).astype(np.int32)],1)
            masks.append(mask.astype(bool))
        occupancy=np.sum(masks,axis=0) if masks else np.zeros(shape,np.uint8)
        for a,mask in zip(body_rows,masks):
            if not mask.any() or np.any(mask & (occupancy>1)) or mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any():
                skipped["incomplete_or_conflicting_body"]+=1;continue
            x,y,w,h=cv2.boundingRect(mask.astype(np.uint8))
            body=np.pad(mask[y:y+h,x:x+w],2)
            geometry=measure_visible_geometry(body,body_mask=body,metadata={"body_complete":True})
            if not geometry["calculated"]:skipped["unmeasurable"]+=1;continue
            if geometry["partial"]:skipped["partial_geometry_requires_visibility_specific_reference"]+=1;continue
            records.append({"protocol":geometry["measurement_protocol"],"ratio":geometry["values"]["robust_width_to_length_ratio"],
                "capture_group":group,"image_sha256":digest,"annotation_id":a["id"],"grade_label":categories[a["category_id"]],
                "fit_role":"calibration_reference","mask_manually_reverified":False})
    protocols={}
    for protocol in sorted({r["protocol"] for r in records}):
        rows=[r for r in records if r["protocol"]==protocol]
        # Equal acquisition weight: augmented images and crowded captures cannot dominate.
        grouped=defaultdict(list)
        for row in rows:grouped[row["capture_group"]].append(row["ratio"])
        values=[float(np.median(v)) for v in grouped.values()]
        protocols[protocol]={"fit_role":"calibration_reference","independent_groups":len(grouped),"records":len(rows),
            "q25":float(np.quantile(values,.25)),"q75":float(np.quantile(values,.75)),"metric":"robust_width_to_length_ratio",
            "calibration_validated":False,"approved_class_c_width_criterion":False,"grade_counts":dict(Counter(r["grade_label"] for r in rows)),
            "scope":"complete_anatomical_body_only","physical_specimen_independence_established":False}
    report={"schema_version":"visible_geometry_references_v1","extractor_version":VERSION,"protocols":protocols,
        "calibration_validated":False,"diagnostic_samples_used":False,"diagnostic_groups_excluded":list(diagnostic_groups),
        "diagnostic_hashes_excluded":list(diagnostic_hashes),"cross_split_groups_excluded":conflicts,
        "skipped":dict(skipped),"records":records,"dataset":str(dataset),
        "limitations":["Provisional relative width reference; not a validated Class C cutoff.",
                       "Annotation labels are not new verified defect ground truth.",
                       "Physical specimen identity across acquisitions remains unverified.",
                       "Partial torso ratios are display-only until matched visibility references are validated."]}
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    Path(output).write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("dataset");parser.add_argument("output")
    parser.add_argument("--diagnostic-archive")
    args=parser.parse_args();hashes=[];groups=[]
    if args.diagnostic_archive:
        import zipfile
        with zipfile.ZipFile(args.diagnostic_archive) as archive:
            sources=json.loads(archive.read("provenance/selected_sources.json"))
            hashes=[r["content_sha256"] for r in sources]
            groups=[r["metadata"]["name"] for r in sources]
    report=build_references(args.dataset,args.output,diagnostic_hashes=hashes,diagnostic_groups=groups)
    print(json.dumps({"protocols":report["protocols"],"cross_split_groups_excluded":len(report["cross_split_groups_excluded"]),"skipped":report["skipped"]},indent=2))
