"""Isolated API diagnostic with shadow inference. No source photo is a label."""
import os, sys, json, hashlib, tempfile, zipfile
from time import perf_counter
from types import SimpleNamespace
from pathlib import Path

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
os.environ["FISH_ANATOMY_SHADOW_CHECKPOINT"] = str(out/"anatomy_shadow.pt")


def compact(event):
    a = event["analysis"]
    v = a["anatomical_verification"]
    h = a["head_integrity"]
    r = a["quality_inference"]["association"]["crop_recovery"]
    view = h.get("endpoint_review", {})
    return dict(view=view, cut=h.get("cut_end_confirmed"),
                parts=[dict(region=p["region"], bbox=p["bbox"], mask=p.get("mask")) for p in event['parts']],
                id=event["id"], bbox=event["bbox"], grade=event["quality"], reason=a["verdict_reason_code"],
                detail=a["verdict_reason_text"], accepted=[[p["region"], p["grade"]] for p in event["parts"]],
                head=v["parts"]["Head"]["state"], integrity=h["classification"], state=h.get("state"),
                automatic=v["automatic_rejection"], gates=h["failed_rejection_gates"],
                frame_id=view.get("frame_id"), parent_id=view.get("parent_id"),
                ends=view.get("ends"), clipping=h["clipping_checks"], retry=r, summary=h["summary"])


def replay(client, pattern, modes):
    path = next((Path.home()/"Downloads").glob(f"fish-research-dataset_{pattern}*.zip"))
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        name, = [n for n in archive.namelist() if n.startswith("images/original/")]
        image = archive.read(name)
        report = dict(archive=path.name, image_sha256=hashlib.sha256(image).hexdigest(), runs=[])
        original = []
        for n in archive.namelist():
            if not n.endswith("recorded_ai_event.json"):
                continue
            e = json.loads(archive.read(n))
            for key in ("head_integrity", "quality_inference", "anatomical_verification"):
                ref = e["analysis"][key].get("$tamban_ref")
                if ref:
                    e["analysis"][key] = json.loads(archive.read(ref))
            original.append(compact(e))
        report["archived"] = original
    for mode in modes:
        start = perf_counter()
        res = client.post("/api/analyze-image", content=image, headers={"X-Analysis-Profile":mode,"X-Filename":Path(name).name})
        elapsed = perf_counter() - start
        res.raise_for_status()
        data = res.json()
        rows = [compact(f) for f in data["fish"]]
        report["runs"].append(dict(mode=mode, seconds=elapsed, fish=rows,
                                    ungraded_rate=sum(r["grade"]=="Ungraded" for r in rows)/len(rows)))
        (out/f"{pattern}.json").write_text(json.dumps(report, indent=2))
        print(pattern, mode, elapsed, [(r["id"],r["grade"],r["head"],r["retry"]["status"]) for r in rows], flush=True)
        for row in rows:
            assert row["state"] == row["head"]
            if row["retry"].get("orientation_normalized"):
                assert row["retry"]["anatomy_verifier"]["status"] == "measured"
            if row["state"] == "CONFIRMED_ABSENT":
                assert row["automatic"] and row["grade"] == "Rejected" and row["reason"] == "RJ_CONFIRMED_HEAD_ABSENCE"
    keys = ["id","grade","head","reason"]
    for run in report["runs"]:
        assert [[f[k] for k in keys] for f in run["fish"]] == [[f[k] for k in keys] for f in report["runs"][0]["fish"]]
    return report


with tempfile.TemporaryDirectory() as d:
    os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(d)/"test.db")
    from fastapi.testclient import TestClient
    import cv2, torch
    from src.api import app as api
    from src.api.learning_store import LearningStore
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    store = LearningStore(Path(d)/"record.db", Path(d)/"media")
    api.get_learning_store = lambda: store
    api.inspection_database = SimpleNamespace(path=store.path)
    assert api.model.load() and api.quality_model.load()
    client = TestClient(api.app)
    replay(client, "20261218_035717", ["quick", "full", "quick"])
    replay(client, "20261217_071233", ["quick", "full"])

