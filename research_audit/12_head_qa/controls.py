"""Evaluate every V3 test image against annotated Head masks."""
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
native = "--native" in sys.argv
manifest = root.parent / "reports/splits_and_conversion/splits/split_manifest.csv"
split = list(csv.DictReader(manifest.open(encoding="utf-8-sig")))
groups = {}
for row in split:
    assert groups.setdefault(row["group_id"], row["split"]) == row["split"]
print(Counter(groups.values()))
group_by_id = {int(r["image_id"]):r["group_id"] for r in split}
for name in ("train", "val", "test"):
    data = json.loads((out.parent/"11_head_anatomy"/f"{name}.anatomy.coco.json").read_bytes())
    for image in data["images"]:
        assert groups[group_by_id[image.get("source_image_id",image["id"])]] == name
heads = defaultdict(list)
for a in data["annotations"]:
    if a["category_id"] == 1:
        heads[a["image_id"]].append(a)
examples = {}
for item in sorted(data["images"], key=lambda i: i["id"]):
    examples[item["id"]] = item


def assess(client, item):
    image = cv2.imread(str(root/item["file_name"]))
    scaled = image if native else cv2.resize(image, (960,540), interpolation=cv2.INTER_AREA)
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
        xs, ys = xs*scaled.shape[1]/image.shape[1], ys*scaled.shape[0]/image.shape[0]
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
        h = a.get("head_integrity", {})
        v = a.get("anatomical_verification", {})
        state = h.get("state")
        if not native and item["id"]==338 and f["id"]==2:
            keys=("head_integrity","anatomical_verification","verdict_status","verdict_reason_code","verdict_reason_text")
            (out/"margin_panel.json").write_text(json.dumps(dict(id=f["id"],bbox=f["bbox"],analysis={k:a[k] for k in keys})))

        issues = []
        if state not in {"PRESENT", "UNCERTAIN", "CONFIRMED_ABSENT", "OCCLUDED_OR_OUT_OF_FRAME"}:
            issues.append("unknown_state")
        if v.get("parts",{}).get("Head",{}).get("state") != state:
            issues.append("contradiction")
        if (state == "CONFIRMED_ABSENT") != (a["verdict_reason_code"] == "RJ_CONFIRMED_HEAD_ABSENCE"):
            issues.append("reason")
        if state == "CONFIRMED_ABSENT":
            if not v.get("automatic_rejection") or f["quality"] != "Rejected" or a.get("final_support") is not None or h["failed_rejection_gates"]:
                issues.append("invalid_rejection")
            if any(p["region"]=="Head" for p in f["parts"]):
                issues.append("head_accepted")
        if a["verdict_reason_code"] != "MODEL1_DIRECT_REJECTION" and (a.get("part_results") or {}).get("Head",{}).get("anatomical_state") != state:
            issues.append("part_result")
        recovery=a.get("quality_inference",{}).get("association",{}).get("crop_recovery",{})

        rows.append(dict(parent=f["id"], issues=issues, parts=[[p["region"],p["grade"]] for p in f["parts"]],
                         endpoint={k:v for k,v in h.get("endpoint_review",{}).items() if k!="outline"},
                         width=h.get("representative_body_width_px"), gates=h.get("failed_rejection_gates"),
                         decision=h.get("decision_reason"), summary=h.get("summary"), retry=recovery.get("status"), retry_reason=recovery.get("reason"),
                         posterior_only=h.get("endpoint_review",{}).get("verified_posterior_contact_only"), reference_head=ids[0] if len(ids)==1 else None,
                         grade=f["quality"], reason=a.get("verdict_reason_code"),
                         state=(a.get("head_integrity") or {}).get("state"), box=f["bbox"]))
    return dict(image=item["id"], seconds=elapsed, reference_heads=len(refs), fish=rows)


targeted = "--targeted" in sys.argv
probe="--probe" in sys.argv or native
if probe:
    examples={i:v for i,v in examples.items() if i in (338,444)}
elif targeted:
    baseline=json.loads((out/"controls.json").read_text())
    chosen={d["image"] for d in baseline["reports"] if any(
        f["retry"] in ("recovered","no_new_reliable_parts") or f["state"]=="CONFIRMED_ABSENT" or f["posterior_only"]
        for f in d["fish"])}
    examples={i:v for i,v in examples.items() if i in chosen}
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
    for image_id,item in sorted(examples.items(), key=lambda pair: (pair[0] not in (338,444),pair[0])):
        group = group_by_id[image_id]
        report = assess(client,item)
        reports.append(dict(group=group, **report))
        all_rows = [r for row in reports for r in row["fish"]]
        matched = [r for r in all_rows if r["reference_head"] is not None]
        controls = [r for r in matched if r["reason"] != "MODEL1_DIRECT_REJECTION"]
        errors = sum(r["reason"]=="RJ_CONFIRMED_HEAD_ABSENCE" for r in controls)
        summary = dict(images=len(reports), groups=len(set(r["group"] for r in reports)), parents=len(all_rows), issues=sum(bool(r["issues"]) for r in all_rows), matched_heads=len(matched), evaluated_heads=len(controls),
                       reference_heads=sum(r["reference_heads"] for r in reports),
                       head_absence_false_rejections=errors,
                       matched_control_false_rejection_rate=errors/len(controls) if controls else None,
                       ungraded=sum(r["grade"]=="Ungraded" for r in all_rows),
                       physical_absence_precision=None, physical_absence_recall=None)
        print(summary, flush=True)
        (out/("native.json" if native else "probe.json" if probe else "targeted.json" if targeted else "final.json")).write_text(json.dumps(dict(summary=summary, reports=reports), indent=2))


assert summary["issues"] == 0 and errors == 0, summary
if not native:
    assert next(f for r in reports if r["image"]==338 for f in r["fish"] if f["parent"]==2)["decision"] == "anterior_margin_underexposed"
