"""Real promptable mask inference. SAM 3 is never aliased to MobileSAM."""
from __future__ import annotations
import json
from pathlib import Path
import sys
from time import perf_counter


def assist(image_path, request, project):
    import numpy as np
    from ultralytics import SAM
    from src.api.annotation_geometry import validate_segmentation
    from src.api.annotation_datasets import sha256
    from PIL import Image
    backend=request.get("backend","sam3")
    paths={"sam3":Path(project)/"models/sam3/sam3.pt",
           "mobilesam_experimental":Path(project)/"models/experimental/mobilesam/mobile_sam.pt"}
    if backend not in paths:
        raise ValueError("Unknown interactive segmentation backend")
    checkpoint=paths[backend]
    if not checkpoint.is_file():
        raise FileNotFoundError("SAM 3 weights unavailable: request Meta/Hugging Face access and download models/sam3/sam3.pt" if backend=="sam3" else "MobileSAM checkpoint unavailable")
    with Image.open(image_path) as image:
        width,height=image.size
    points=request.get("points",[]);labels=request.get("labels",[]);box=request.get("bbox")
    if len(points)!=len(labels) or len(points)>32 or not all(label in (0,1) for label in labels):
        raise ValueError("Use at most 32 labeled positive/negative points")
    for point in points:
        if len(point)!=2 or not all(type(v) in (int,float) and np.isfinite(v) for v in point) or not 0<=point[0]<=width or not 0<=point[1]<=height:
            raise ValueError("Prompt outside original image")
    if not points and not box:
        raise ValueError("A point or box prompt is required")
    if box and (len(box)!=4 or not 0<=box[0]<box[2]<=width or not 0<=box[1]<box[3]<=height):
        raise ValueError("Invalid prompt box")
    started=perf_counter()
    # CPU default avoids co-loading a large SAM 3 backbone on the 4 GB GPU.
    model=SAM(str(checkpoint))
    if backend=="sam3" and not model.is_sam3:
        raise RuntimeError("Checkpoint did not initialize the SAM 3 architecture")
    options={"source":str(image_path),"device":"cpu","verbose":False,"save":False}
    if box:options["bboxes"]=[box]
    if points:options.update(points=points,labels=labels)
    result=model.predict(**options)[0]
    if result.masks is None or not len(result.masks.xy):
        raise RuntimeError(f"{backend} produced no mask for these prompts")
    # Preserve binary-mask holes and disconnected visible components. Native
    # SAM masks are already scaled to the source image by its postprocessor.
    import cv2,gc
    binary=result.masks.data[0].detach().cpu().numpy()
    if binary.shape!=(height,width):raise RuntimeError("SAM mask does not match original image coordinates")
    contours,hierarchy=cv2.findContours((binary>0).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    rings=[];holes=[]
    if hierarchy is not None:
        for i,contour in enumerate(contours):
            ring=cv2.approxPolyDP(contour,.5,True).reshape(-1,2).astype(float).tolist()
            if len(ring)<3:continue
            (rings if hierarchy[0][i][3]<0 else holes).append(ring)
    geometry={"polygons":rings,"holes":holes}
    validate_segmentation(geometry,width,height)
    del model;gc.collect()
    return {"segmentation":geometry,"provenance":{"backend":backend,"checkpoint_sha256":sha256(checkpoint),
        "image_sha256":sha256(image_path),"points":points,"labels":labels,"bbox":box,
        "elapsed_seconds":perf_counter()-started,"device":"cpu","human_verified":False}}


if __name__=="__main__":
    request=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result=assist(Path(sys.argv[1]),request,Path(__file__).resolve().parents[2])
    Path(sys.argv[3]).write_text(json.dumps(result,allow_nan=False),encoding="utf-8")
