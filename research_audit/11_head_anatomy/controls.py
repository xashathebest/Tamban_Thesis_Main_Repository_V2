"""Evaluate one image per V3 test capture group against annotated Head masks."""
import csv, json, sys, os, tempfile
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import cv2
import numpy as np
from pycocotools import mask as coco

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
root = Path(sys.argv[1])
manifest = root.parent / "reports/splits_and_conversion/splits/split_manifest.csv"
split = list(csv.DictReader(manifest.open(encoding="utf-8-sig")))
groups = {}
for row in split:
    assert groups.setdefault(row["group_id"], row["split"]) == row["split"]
print(Counter(groups.values()))
group_by_id = {int(r["image_id"]):r["group_id"] for r in split}
for name in ("train", "val", "test"):
    data = json.loads((out/f"{name}.anatomy.coco.json").read_bytes())
    for image in data["images"]:
        assert groups[group_by_id[image.get("source_image_id",image["id"])]] == name
heads = defaultdict(list)
for a in data["annotations"]:
    if a["category_id"] == 1:
        heads[a["image_id"]].append(a)
examples = {}
for item in sorted(data["images"], key=lambda i: i["id"]):
    examples.setdefault(group_by_id[item["id"]], item)


def assess(client, item):
    image = cv2.imread(str(root/item["file_name"]))
    scaled = cv2.resize(image, (960,540), interpolation=cv2.INTER_AREA)
    content = cv2.imencode(".png", scaled)[1].tobytes()
    start = perf_counter()
    result = client.post("/api/analyze-image", content=content,
                         headers={"X-Analysis-Profile":"quick", "X-Filename":"control.png"})
    elapsed = perf_counter()-start
    result.raise_for_status()
    fish = result.json()["fish"]
    matches = defaultdict(list)
    refs = heads[item["id"]]
    for annotation in refs:
        ys, xs = np.nonzero(coco.decode(annotation["segmentation"]))
        xs, ys = xs*960/image.shape[1], ys*540/image.shape[0]
        candidates = []
        for f in fish:
            l,t,r,b = f["bbox"]
            coverage = np.mean((xs>=l)&(xs<r)&(ys>=t)&(ys<b))
            if coverage > .5:
                candidates.append(f["id"])
        if len(candidates) == 1:
            matches[candidates[0]].append(annotation["id"])
    rows = []
    for f in fish:
        a = f["analysis"]
        ids = matches[f["id"]]
        rows.append(dict(parent=f["id"], reference_head=ids[0] if len(ids)==1 else None,
                         grade=f["quality"], reason=a.get("verdict_reason_code"),
                         state=(a.get("head_integrity") or {}).get("state"), box=f["bbox"]))
    return dict(image=item["id"], seconds=elapsed, reference_heads=len(refs), fish=rows)


with tempfile.TemporaryDirectory() as d:
    os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(d)/"test.db")
    from fastapi.testclient import TestClient
    import torch
    from src.api import app as api
    from src.api.learning_store import LearningStore
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    store = LearningStore(Path(d)/"record.db", Path(d)/"media")
    api.get_learning_store = lambda: store
    api.inspection_database = SimpleNamespace(path=store.path)
    assert api.model.load() and api.quality_model.load()
    client = TestClient(api.app)
    reports = []
    for group,item in examples.items():
        report = assess(client,item)
        reports.append(dict(group=group, **report))
        all_rows = [r for row in reports for r in row["fish"]]
        matched = [r for r in all_rows if r["reference_head"] is not None]
        controls = [r for r in matched if r["reason"] != "MODEL1_DIRECT_REJECTION"]
        errors = sum(r["reason"]=="RJ_CONFIRMED_HEAD_ABSENCE" for r in controls)
        summary = dict(groups=len(reports), parents=len(all_rows), matched_heads=len(matched), evaluated_heads=len(controls),
                       reference_heads=sum(r["reference_heads"] for r in reports),
                       head_absence_false_rejections=errors,
                       matched_control_false_rejection_rate=errors/len(controls) if controls else None,
                       ungraded=sum(r["grade"]=="Ungraded" for r in all_rows),
                       physical_absence_precision=None, physical_absence_recall=None)
        print(summary, flush=True)
        (out/"controls.json").write_text(json.dumps(dict(summary=summary, reports=reports), indent=2))

