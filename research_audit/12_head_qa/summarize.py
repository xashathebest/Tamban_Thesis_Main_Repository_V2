"""Compare inverse-transformed parent boxes, and audit matched positive controls."""
from collections import Counter
from pathlib import Path
import csv
import json
import sys

import numpy as np

out = Path(__file__).resolve().parent
runs = json.loads((out / "replay_results.json").read_bytes())
assert len(runs) == 14


def inverse_box(box, variant, width, height):
    x1, y1, x2, y2 = box
    if variant == "horizontal_flip":
        return width-x2, y1, width-x1, y2
    assert variant == "quarter_turn"
    return y1, height-x2, y2, height-x1


def iou(a, b):
    x, y, r, t = a
    u, v, w, h = b
    area = max(0, min(r,w)-max(x,u)) * max(0, min(t,h)-max(y,v))
    return area / ((r-x)*(t-y) + (w-u)*(h-v) - area)


checks = []
for run in runs:
    key = run["archive"]
    variant = run["variant"]
    if variant == "original":
        continue
    reference = next(r for r in runs if r["archive"] == key and r["variant"] == "original"
                     and r["mode"] == "quick" and r["shadow"] == "measured")["fish"]
    height, width = json.loads((out/f"{key}_panels.json").read_bytes())[0]["analysis"]["head_integrity"]["endpoint_review"]["frame_shape"]
    mapped = [inverse_box(f["bbox"], variant, width, height) for f in run["fish"]]
    overlaps = np.asarray([[iou(f["bbox"], box) for box in mapped] for f in reference])
    pairs = []
    for i, fish in enumerate(reference):
        j = int(np.argmax(overlaps[i]))
        if overlaps[i,j] < .5 or i != np.argmax(overlaps[:,j]):
            continue
        match = run["fish"][j]
        pairs.append(dict(original=fish["id"], transformed=match["id"], box_iou=round(float(overlaps[i,j]), 4),
                          same_grade=fish["grade"] == match["grade"], same_state=fish["state"] == match["state"],
                          same_reason=fish["reason"] == match["reason"], before=fish["state"], after=match["state"],
                          original_grade=fish["grade"], new_grade=match["grade"], decision=match.get("decision"),
                          gates=match.get("gates"), parts=match["parts"]))
    checks.append(dict(archive=key, variant=variant, original=len(reference), detected=len(run["fish"]),
                       pairs=pairs, unmatched=[r["id"] for r in reference if r["id"] not in {p["original"] for p in pairs}],
                       extra=[r["id"] for r in run["fish"] if r["id"] not in {p["transformed"] for p in pairs}]))
by_variant = {}
for name in ["horizontal_flip", "quarter_turn"]:
    selected = [c for c in checks if c["variant"] == name]
    pairs = [p for c in selected for p in c["pairs"]]
    by_variant[name] = {"original": sum(c["original"] for c in selected),
                        "detected": sum(c["detected"] for c in selected),
                        "matched": len(pairs), "min_matched_iou": min(p["box_iou"] for p in pairs),
                        **{k: sum(p[k] for p in pairs) for k in ("same_state","same_grade","same_reason")},
                        "retained_absence": sum(p["same_state"] and p["before"] == "CONFIRMED_ABSENT" for p in pairs),
                        "new_absence": sum(not p["same_state"] and p["after"] == "CONFIRMED_ABSENT" for p in pairs)}
print(by_variant)
(out/"transformations.json").write_text(json.dumps(dict(summary=by_variant, comparisons=checks), indent=2))
if "--variants-only" in sys.argv:
    sys.exit(0)

source = out.parent / "11_head_anatomy" / "test.parts.csv"
with source.open(encoding="utf-8-sig") as f:
    refs = {(int(r["image_id"]), int(r["annotation_id"])): r["original_label"] for r in csv.DictReader(f)}
baseline = json.loads((out/"controls.json").read_bytes())
final = json.loads((out/"final.json").read_bytes())
assert final["summary"]["images"] == baseline["summary"]["images"] == 150
original = {(d["image"], f["parent"]): f for d in baseline["reports"] for f in d["fish"]}
after = {(d["image"], f["parent"]): f for d in final["reports"] for f in d["fish"]}
assert original.keys() == after.keys()
changes = []
controls = []
for key, fish in after.items():
    old = original[key]
    assert old["box"] == fish["box"] and old["reference_head"] == fish["reference_head"]
    changed = {k: [old[k], fish[k]] for k in ("grade", "reason", "state", "parts", "retry") if old[k] != fish[k]}
    if changed:
        changes.append(dict(image=key[0], parent=key[1], changes=changed))
    if fish["reference_head"] is not None and fish["reason"] != "MODEL1_DIRECT_REJECTION":
        label = refs[(key[0], fish["reference_head"])]
        assert label.endswith("_Head")
        controls.append((label, fish["state"]))
latency = [r["seconds"] for r in final["reports"]]
metrics = dict(**final["summary"], ungraded_rate=final["summary"]["ungraded"]/len(after),
               baseline_ungraded=baseline["summary"]["ungraded"],
               p50_seconds=float(np.median(latency)), p95_seconds=float(np.percentile(latency,95)),
               positive_states=Counter(s for _,s in controls), positive_labels=Counter(c for c,_ in controls),
               rejected_head_states=Counter(s for c,s in controls if c=="Rejected_Head"),
               unscored_rejections=[k for k,r in after.items() if r["state"]=="CONFIRMED_ABSENT" and r["reference_head"] is None],
               changes=changes, api_requests=len(runs), api_fish=sum(len(r["fish"]) for r in runs),
               segmentation=json.loads((out/"segmentation.json").read_bytes())["runtime_cpu_iou"], orientation=by_variant)
print(metrics)
(out/"metrics.json").write_text(json.dumps(metrics, indent=2))
