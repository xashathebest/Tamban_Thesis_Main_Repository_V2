"""Train only on expert Head/Tail masks. A Tail is a negative for Head presence at that end."""
from pathlib import Path
import json
import hashlib

import cv2
import numpy as np
from pycocotools import mask as coco
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from src.inference.anatomy_segmenter import shape_vector


def samples(data, *, chipped_tails=False):
    rows, labels, ids = [], [], []
    for row in data["annotations"]:
        if row["category_id"] not in (1, 3):
            continue
        x, y, w, h = map(int, coco.toBbox(row["segmentation"]))
        mask = coco.decode(row["segmentation"])[y:y+h, x:x+w]
        if chipped_tails:
            if row["category_id"] != 3 or min(w, h) < 6:
                continue
            # Synthetic partial loss of a protruding lobe. Never derive damage
            # or absence labels from quality grades or perturb validation masks.
            mask = mask.copy()
            ys, xs = np.nonzero(mask)
            tip = np.argmax(((xs-xs.mean())/w)**2 + ((ys-ys.mean())/h)**2)
            cv2.circle(mask, (int(xs[tip]), int(ys[tip])), max(2, round(.30*min(w,h))), 0, -1)
        contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        if not contours:
            continue
        vector = shape_vector(max(contours, key=cv2.contourArea))
        if vector:
            rows.append(vector)
            labels.append(int(row["category_id"] == 3))
            ids.append(row["id"])
    return np.array(rows), np.array(labels), np.array(ids)


def fit(root, output):
    train, val = [json.loads((root/f"{split}.anatomy.coco.json").read_bytes()) for split in ("train","val")]
    def sources(data):
        return {row.get("source_image_id", row["id"]) for row in data["images"]}
    if sources(train) & sources(val):
        raise ValueError("Repeated source")
    x, y, ids = samples(train)
    mean, scale = x.mean(0), x.std(0)
    z = (x-mean)/scale
    clf = LogisticRegression(class_weight="balanced").fit(z, y)
    # Extra emphasis on ambiguous Tail silhouettes without relabeling damaged Heads.
    hard = (y == 1) & (clf.predict(z) == 0)
    chipped, _, source_ids = samples(train, chipped_tails=True)
    chipped = (chipped-mean)/scale
    mistaken = clf.predict(chipped) == 0
    clf.fit(np.vstack((z, chipped[mistaken])), np.r_[y, np.ones(mistaken.sum())],
            sample_weight=np.r_[1. + hard, np.ones(mistaken.sum())])
    vx, vy, _ = samples(val)
    matrix = confusion_matrix(vy, clf.predict((vx-mean)/scale))
    model = dict(version=1, classes=["Head","Tail"], mean=mean.tolist(), scale=scale.tolist(),
                 coef=clf.coef_[0].tolist(), intercept=float(clf.intercept_[0]),
                 segmentation_sha256=hashlib.sha256((root/"anatomy_shadow.pt").read_bytes()).hexdigest(),
                 training_support=np.bincount(y).tolist(), hard_tail_training_ids=ids[hard].tolist(),
                 synthetic_chipped_tail_training_ids=source_ids[mistaken].tolist(),
                 validation_confusion=matrix.tolist(), use="corroboration_only")
    print(np.bincount(y), hard.sum(), mistaken.sum(), matrix)
    output.write_text(json.dumps(model, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    app = Path(__file__).resolve().parents[2]
    fit(app.parents[1]/"research_audit/11_head_anatomy", app/"configs/endpoint_shape.json")
