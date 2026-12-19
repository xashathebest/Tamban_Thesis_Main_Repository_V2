"""Score saved observations and fit offline Body challengers. No app settings are written."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Thesis/sardinella-lemuru-ml"))
from src.inference.body_feature_scoring import FAMILY_KEYS
from src.inference.grading_policy import GRADE_NAMES

GRADES = list(GRADE_NAMES)
HOLD = "Ungraded"
ARMS = ["100_0", "70_30", "60_40", "50_50", "cut_15", "cut_20", "cut_30", "cut_35",
        "cut_40", "cut_50", "cut_60", "cut_75", "soft_60", "soft_50"]
CUTOFFS = ["60_40", "cut_20", "cut_30", "cut_15", "cut_35", "cut_40", "cut_50",
           "cut_60", "cut_75", "soft_60"]
FAMILIES = {
    "color": FAMILY_KEYS["color"], "texture": FAMILY_KEYS["texture"],
    "shape": FAMILY_KEYS["size"], "dark": FAMILY_KEYS["cracks"],
    "appearance": FAMILY_KEYS["color"] + FAMILY_KEYS["texture"],
    "all_features": sum(FAMILY_KEYS.values(), []),
}
BLENDS = {"body_mix_70": .70, "body_mix_60": .60, "body_mix_50": .50}
BODY_ARMS = ["model2", *FAMILIES, *BLENDS]
SEED = 61219


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def ratio(a, b):
    return float(a/b) if b else None


def verify(images, dev):
    for k in ["group", "image", "pixels", "sha256"]:
        if len({r[k] for r in images}) != len(images):
            raise ValueError(f"Duplicate {k} across captures")
    if len({(r["model2"], r["calibration"], r["threshold"]) for r in images}) != 1:
        raise ValueError("Mixed models or configurations")
    expected = {"train": 69, "val": 20}
    if not dev:
        expected["test"] = 38
    if Counter(r["split"] for r in images) != expected:
        raise ValueError("Incomplete V3 pilot")
    for im in images:
        assert im["smoke_only"] == (im["split"] == "test" and im["image"] == 6)
        if im["split"] == "train":
            assert im["file"].endswith("_view0.png")
        pairs = [b for b in im["bodies"] if "prediction" in b]
        assert len({b["candidate"] for b in pairs}) == len(pairs)
        assert len(pairs) <= im["detections"]
        assert all(b["iou"] >= .50 and b["prediction"] in GRADES for b in pairs)
        for f in im.get("parents", []):
            assert set(f["decisions"]) == set(ARMS)
            for arm, d in f["decisions"].items():
                assert d["grade"] in GRADES + [HOLD]
                if f["head"] == "CONFIRMED_ABSENT":
                    assert d["grade"] == "Rejected" and d["reason"] == "RJ_CONFIRMED_HEAD_ABSENCE"
                if d["reason"] == "GR_LARGE_CRACK_CLASS_B":
                    assert d["grade"] == "Class B" and not arm.startswith("soft_")
                if arm == "100_0":
                    assert not any(v for k, v in d["applied"].items() if k != "model2")
    if not dev:
        assert sum(im["smoke_only"] for im in images) == 1


def records(images, kind):
    for im in images:
        if not im["smoke_only"]:
            for obj in im.get(kind, []):
                yield dict(group=im["group"], image=im["image"], split=im["split"], **obj)


def fit(train):
    if {b["split"] for b in train} != {"train"}:
        raise ValueError("Body fit requires training records only")
    models = {}
    for name, keys in FAMILIES.items():
        used = [b for b in train if all(k in b.get("features", {}) for k in keys)]
        x = np.array([[b["features"][k] for k in keys] for b in used])
        y = [GRADES.index(b["truth"]) for b in used]
        assert set(y) == set(range(4))
        scale = StandardScaler().fit(x)
        model = LogisticRegression(C=1., class_weight="balanced", max_iter=2000,
                                   random_state=SEED).fit(scale.transform(x), y)
        models[name] = dict(keys=keys, n=len(used), groups=len({b["group"] for b in used}),
                            mean=scale.mean_.tolist(), scale=scale.scale_.tolist(),
                            coefficients=model.coef_.tolist(), intercept=model.intercept_.tolist())
        # The exported parameters and the fitted estimator must give identical scores.
        np.testing.assert_allclose([infer(b, models[name]) for b in used],
                                   model.predict_proba(scale.transform(x)), atol=1e-10)
    return models


def infer(b, model):
    vals = b.get("features", {})
    if any(k not in vals for k in model["keys"]):
        return None
    x = np.array([vals[k] for k in model["keys"]])
    z = (x - model["mean"])/model["scale"]
    logits = np.asarray(model["coefficients"]) @ z + model["intercept"]
    exp = np.exp(logits - logits.max())
    return exp / exp.sum()


def body_decisions(b, models):
    original = b.get("prediction", HOLD)
    scores = {name: infer(b, model) for name, model in models.items()}
    decisions = {"model2": original}
    for name, support in scores.items():
        decisions[name] = original if support is None else GRADES[np.argmax(support)]
    for name, fraction in BLENDS.items():
        decisions[name] = original
        if scores["appearance"] is not None and original != HOLD:
            mixed = (1-fraction)*scores["appearance"]
            mixed[GRADES.index(original)] += fraction*b["confidence"]
            decisions[name] = GRADES[np.argmax(mixed)]
    return dict(group=b["group"], image=b["image"], annotation=b["annotation"], truth=b["truth"],
                iou=b.get("iou"), confidence=b.get("confidence"),
                available=" ".join(k for k, v in scores.items() if v is not None), **decisions)


def unanimous(labels):
    if not all(len(labels.get(p, [])) == 1 for p in ("Head", "Body", "Tail")):
        return None
    values = {labels[p][0] for p in ("Head", "Body", "Tail")}
    return values.pop() if len(values) == 1 else None


def parent_decisions(f):
    d = f["decisions"]
    return dict(group=f["group"], image=f["image"], parent=f["parent"],
                truth=unanimous(f["labels"]), head_state=f["head"],
                span_width=d["60_40"]["span"], reason_60=d["60_40"]["reason"],
                **{a: d[a]["grade"] for a in ARMS})


def paired_ci(rows, arm, base):
    by_group = defaultdict(lambda: [0, 0])
    for r in rows:
        record = by_group[r["group"]]
        record[0] += int(r[arm] == r["truth"]) - int(r[base] == r["truth"])
        record[1] += 1
    if len(by_group) < 2:
        return None
    data = np.array(list(by_group.values()))
    ids = np.random.default_rng(SEED).integers(len(data), size=(10000, len(data)))
    samples = data[ids].sum(axis=1)
    return np.percentile(samples[:, 0]/samples[:, 1], [2.5, 97.5]).tolist()


def metrics(rows, arm, baseline):
    n = len(rows)
    if n == 0:
        raise ValueError("No eligible labels for this comparison")
    cm = np.zeros((4, 5), dtype=int)
    changes = Counter()
    for row in rows:
        gt, before, after = row["truth"], row[baseline], row[arm]
        cm[GRADES.index(gt), (GRADES + [HOLD]).index(after)] += 1
        if before == after:
            continue
        outcome = "corrected" if after == gt else ("harmed" if before == gt else "both_wrong")
        changes[outcome] += 1
        changes["new_holds"] += int(after == HOLD)
        changes["released_holds"] += int(before == HOLD)
    per_class = {}
    for i, label in enumerate(GRADES):
        total, predicted, tp = int(cm[i].sum()), int(cm[:, i].sum()), int(cm[i, i])
        per_class[label] = dict(support=total, precision=ratio(tp, predicted), recall=ratio(tp, total),
                                f1=ratio(2*tp, total + predicted))
    correct, held = int(cm.trace()), int(cm[:, -1].sum())
    f1 = [r["f1"] for r in per_class.values() if r["support"]]
    return dict(n=n, groups=len({r["group"] for r in rows}), correct=correct, accuracy=correct/n,
                graded_accuracy=ratio(correct, n-held), macro_f1=float(np.mean(f1)), per_class=per_class,
                confusion=cm.tolist(), ungraded=held, ungraded_rate=held/n,
                rejected_recall=per_class["Rejected"]["recall"],
                false_rejection_rate=ratio(int(cm[:3, 3].sum()), int(cm[:3].sum())),
                corrected=changes["corrected"], harmed=changes["harmed"], both_wrong=changes["both_wrong"],
                new_holds=changes["new_holds"], released_holds=changes["released_holds"],
                accuracy_delta=(changes["corrected"]-changes["harmed"])/n,
                delta_ci95=paired_ci(rows, arm, baseline))


def rank(stats, names):
    # Stable order breaks ties without consulting the test set.
    return max(names, key=lambda n: (stats[n]["macro_f1"], stats[n]["accuracy"]))


def score(images, models):
    bodies = [body_decisions(b, models) for b in records(images, "bodies")]
    parents = [parent_decisions(f) for f in records(images, "parents")]
    proxy = [r for r in parents if r["truth"]]
    matched = [r for r in bodies if r["model2"] != HOLD]
    complete = [r for r in bodies if set(r["available"].split()) == set(FAMILIES)]
    op = {}
    for arm in ARMS:
        decisions = [f["decisions"][arm] for f in records(images, "parents")]
        op[arm] = dict(grades=dict(Counter(d["grade"] for d in decisions)),
                       reasons=dict(Counter(d["reason"] for d in decisions)),
                       ungraded_rate=sum(d["grade"] == HOLD for d in decisions)/len(decisions),
                       feature_applied={k: sum(d["applied"][k] > 0 for d in decisions)
                                        for k in ("color", "texture", "size", "crack")},
                       changes_vs_baseline=sum(r[arm] != r["100_0"] for r in parents))
    result = dict(
        images=len(images), body_annotations=len(bodies), matched=len(matched),
        measured_appearance=sum("appearance" in r["available"].split() for r in bodies),
        mean_matched_iou=float(np.mean([r["iou"] for r in matched])),
        unmatched_predictions=sum(im["detections"] for im in images)-len(matched),
        body={a: metrics(bodies, a, "model2") for a in BODY_ARMS},
        complete_body={a: metrics(complete, a, "model2") for a in BODY_ARMS},
        detected_parents=len(parents), head_states=dict(Counter(r["head_state"] for r in parents)),
        absent_with_unique_head=[dict(image=f["image"], parent=f["parent"])
                                 for f in records(images, "parents")
                                 if f["head"] == "CONFIRMED_ABSENT" and len(f["labels"]["Head"]) == 1],
        operational=op, unanimous_count=len(proxy),
        agreement={a: metrics(proxy, a, "100_0") for a in ARMS},
        cutoff_vs_current={a: metrics(proxy, a, "60_40") for a in CUTOFFS},
        crack_caps={a: dict(Counter(unanimous(f["labels"]) or "no_consensus"
                                    for f in records(images, "parents")
                                    if f["decisions"][a]["reason"] == "GR_LARGE_CRACK_CLASS_B"))
                    for a in CUTOFFS},
    )
    return result, bodies, parents


def run(path, output, dev=False):
    images = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if dev:
        images = [r for r in images if r["split"] != "test"]
    verify(images, dev)
    output.mkdir(parents=True, exist_ok=True)
    sets = {k: [im for im in images if im["split"] == k and not im["smoke_only"]]
            for k in ("train", "val", "test")}
    models = fit(list(records(sets["train"], "bodies")))
    validation, val_b, val_p = score(sets["val"], models)
    selection = dict(body=rank(validation["body"], BODY_ARMS),
                     policy=rank(validation["agreement"], ARMS),
                     cutoff=rank(validation["agreement"], CUTOFFS))
    frozen = dict(scope="offline_predicted_Body_only", classes=GRADES,
                  training_groups=[i["group"] for i in sets["train"]],
                  validation_groups=[i["group"] for i in sets["val"]],
                  models=models, selection=selection)
    lock = output/"development.json"
    if lock.exists() and json.loads(lock.read_text()) != frozen:
        raise ValueError("Frozen development fit or selection changed. Use a new output directory.")
    write_json(lock, frozen)
    report = dict(data_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), selection=selection,
                  model2_sha256=images[0]["model2"], model2_threshold=images[0]["threshold"],
                  feature_calibration_sha256=images[0]["calibration"],
                  classes=GRADES, columns=GRADES+[HOLD], validation=validation)
    print("validation selections", selection)
    if not dev:
        test, test_b, test_p = score(sets["test"], models)
        report["test"] = test
        write_csv(output/"test_body.csv", test_b)
        write_csv(output/"test_parents.csv", test_p)
    write_csv(output/"validation_body.csv", val_b)
    write_csv(output/"validation_parents.csv", val_p)
    write_csv(output/"manifest.csv", [{k: im[k] for k in ("split", "image", "group", "file", "sha256",
                                                          "pixels", "smoke_only")} for im in images])
    write_json(output/"metrics.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=HERE/"observations.jsonl")
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--development-only", action="store_true")
    args = parser.parse_args()
    run(args.input, args.output, args.development_only)
