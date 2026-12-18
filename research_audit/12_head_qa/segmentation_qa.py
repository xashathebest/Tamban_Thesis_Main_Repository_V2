"""Independent check of merged annotations and the runtime CPU verifier."""
from pathlib import Path
import sys, json, hashlib
import cv2, numpy as np, torch
from pycocotools import mask as coco
from collections import defaultdict

out=Path(__file__).resolve().parent
prior=out.parent/"11_head_anatomy"
root=Path(sys.argv[1])
sys.path.insert(0,str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
from src.inference.anatomy_segmenter import AnatomySegmenter, SIZE, CLASSES
torch.set_num_threads(2)
cv2.setNumThreads(1)
audit=json.loads((prior/"conversion.json").read_text())
reference=json.loads((prior/"segmentation.json").read_text())
ckpt=prior/"anatomy_shadow.pt"
assert hashlib.sha256(ckpt.read_bytes()).hexdigest()==reference["checkpoint_sha256"]
model=AnatomySegmenter(ckpt)
count=0
rejected_heads=0
for split in ("train","val","test"):
    src=(root/f"{split}.coco.json").read_bytes()
    assert hashlib.sha256(src).hexdigest()==audit[split]["sha256"]
    orig=json.loads(src)
    data=json.loads((prior/f"{split}.anatomy.coco.json").read_bytes())
    assert data["images"]==orig["images"]
    for a,b in zip(orig["annotations"],data["annotations"],strict=True):
        assert a["id"]==b["id"] and a["segmentation"]==b["segmentation"] and a["image_id"]==b["image_id"]
        assert CLASSES[b["category_id"]]==a["source_class_name"].split("_")[-1]
        rejected_heads += a["source_class_name"]=="Rejected_Head"
        count+=1
by_image=defaultdict(list)
for a in data["annotations"]:
    by_image[a["image_id"]].append(a)
matrix=np.zeros((4,4),np.int64)
for item in data["images"]:
    image=cv2.imread(str(root/item["file_name"]))
    result=model.predict(cv2.resize(image,SIZE,interpolation=cv2.INTER_AREA))
    planes=np.zeros((3,*result.shape),bool)
    for row in by_image[item["id"]]:
        planes[row["category_id"]-1] |= cv2.resize(coco.decode(row["segmentation"]),SIZE,interpolation=cv2.INTER_NEAREST)>0
    valid=planes.sum(axis=0)<=1
    truth=np.where(planes.any(axis=0),1+planes.argmax(axis=0),0)
    matrix+=np.bincount((4*truth+result)[valid],minlength=16).reshape((4,4))
iou=np.diag(matrix)/(matrix.sum(1)+matrix.sum(0)-np.diag(matrix))
stats=dict(annotations=count, rejected_heads=rejected_heads, images=len(data["images"]), confusion=matrix.tolist(),
           runtime_cpu_iou=dict(zip(CLASSES,iou)),foreground_mean=float(np.mean(iou[1:])))
(out/"segmentation.json").write_text(json.dumps(stats,indent=2))
print(stats)
assert max(abs(reference["test"]["iou"][c]-iou[i]) for i,c in enumerate(CLASSES))<.001
