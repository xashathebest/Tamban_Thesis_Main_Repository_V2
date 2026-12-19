"""Run genuine photo inspections, never using archive predictions as labels."""
import csv
import hashlib
import io
from collections import Counter
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
from fastapi.testclient import TestClient
import cv2, torch
from src.inference.supporting_feature_fusion import load_supporting_fusion_config
from src.api.export import inspection_row


def check_research_export(fish, store, profile):
    """Exercise the real ZIP writer against the same recorded observations."""
    from src.api.research_export import build_research_zip
    stream = build_research_zip(fish, root=store.path.parent, database=store.path,
                                media_root=store.media_root, detail="summary")
    with stream, zipfile.ZipFile(stream) as archive:
        def rows(name):
            return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8-sig"))))
        summary = rows("summary/fish.csv")
        components = rows("summary/grading_components.csv")
        assert json.loads(archive.read("manifest.json"))["configured_weights"] == (
            fish[0]["analysis"]["supporting_feature_fusion"]["configuration"]["weights"])
        assert {f["weight_profile"] for f in summary} == {profile}
        assert Counter((f["final_classification"], f["final_reason"], f["head_state"]) for f in summary) == (
            Counter((f["quality"], f["analysis"]["verdict_reason_code"], f["analysis"]["head_integrity"]["state"])
                    for f in fish))
        keys = ("configured_weight", "effective_weight", "applied_weight")
        assert Counter((c["feature"], *(float(c[k]) for k in keys)) for c in components) == Counter(
            (n, *(c[k] for k in keys)) for f in fish
            for n,c in f["analysis"]["supporting_feature_fusion"]["components"].items())


def inspect(client, code, data, profile, mode, store):
    started = perf_counter()
    response = client.post("/api/analyze-image", content=data,
                           headers={"X-Analysis-Profile":mode, "X-Filename":"qa.jpg"})
    response.raise_for_status()
    elapsed = perf_counter()-started
    fish = response.json()["fish"]
    check_research_export(fish, store, profile)
    results = []
    for f in fish:
        a=f["analysis"]
        h=a.get("head_integrity", {})
        s=a.get("supporting_feature_fusion") or {}
        c=s.get("components",{})
        row=inspection_row(f)
        w={k:e.get("applied_weight") for k,e in c.items()}
        assert row["verdict_reason_code"]==a["verdict_reason_code"]
        assert row["grade"]==f["quality"]==a["final_grade"]
        assert row["head_anatomical_state"]==h.get("state")==a["anatomical_verification"]["parts"]["Head"]["state"]
        assert json.loads(row["grading_trace"])==a["grade_trace"]
        hypothesis = a["grade_trace"].get("crack_hypothesis")
        if hypothesis:
            assert profile in {"60_40", "50_50"} and hypothesis["applied_weight"] == w["crack"]
            assert not hypothesis["damage_cause_verified"] and 0 < hypothesis["hypothesis_score"] <= 1
            if hypothesis.get("decision_rule") == "experimental_single_crack_class_b_v1":
                assert hypothesis["largest_span_px"] >= hypothesis["class_b_cutoff_px"]
                assert s["original_grade"] == "Class A" and s["changed_classification"]
                assert f["quality"] == "Class B" and a["verdict_reason_code"] == "GR_LARGE_CRACK_CLASS_B"
                assert a["final_support"] is None and not any(w.values())
                assert a["inspection_evidence"]["utilization"]["crack"]["changed_final_decision"]
        assert json.loads(row["overall_applied_weights"])==w
        assert s["configuration"]["weight_profile"]==profile
        assert abs(sum(w.values())-1)<1e-8 or sum(w.values())==0
        if s["contribution_applied"]:
            for g in ("Class A","Class B","Class C","Rejected"):
                assert abs(sum(e["actual_weighted_contribution"][g] for e in c.values())-a["weighted_scores"][g])<1e-7
        if h["state"]=="CONFIRMED_ABSENT":
            assert f["quality"]=="Rejected" and a["verdict_reason_code"]=="RJ_CONFIRMED_HEAD_ABSENCE" and not any(w.values())
        if h.get("candidate_review",{}).get("decision")=="tail_conflict" and h["state"]!="CONFIRMED_ABSENT":
            assert f["quality"]=="Ungraded" and not any(w.values())
        if profile=="100_0":
            assert not any(v for k,v in w.items() if k!="model2")

        original=(a.get("feature_fusion") or {}).get("primary_anatomical",{})
        results.append(dict(id=f["id"], bbox=f["bbox"], grade=f["quality"], support=a["final_support"],
                            original=original.get("grade"), original_support=original.get("support"),
                            reason=a["verdict_reason_code"], state=h.get("state"), endpoint=h.get("candidate_review"),
                            verdict=a["verdict_reason_text"], weight_profile=s.get("configuration",{}).get("weight_profile"),
                            policy=s.get("reason"), configured=s["configuration"]["weights"], applied=w, effective={k:e.get("effective_weight") for k,e in c.items()},
                            measurements={k:e.get("measurement_method") for k,e in c.items()},
                            raw_metrics={k:{n:v for n,v in (e.get("raw_measurements") or {}).items()
                                            if isinstance(v,(int,float))} for k,e in c.items() if k!="model2"},
                            crack_hypothesis=hypothesis, reliability={k:e.get("measurement_reliability") for k,e in c.items()},
                            exclusions={k:e.get("exclusion_reason") for k,e in c.items()},
                            contributions={k:e.get("actual_weighted_contribution") for k,e in c.items()},
                            csv_grade=row.get("grade"), csv_reason=row.get("verdict_reason_code"),
                            csv_policy=row.get("overall_support_policy"), csv_head=row.get("head_anatomical_state"),
                            csv_applied=row.get("overall_applied_weights"), changed=s.get("changed_classification")))
    print(code,profile,mode,len(results),[(r["grade"],r["state"]) for r in results],flush=True)
    assert results
    return dict(source=code, sha256=hashlib.sha256(data).hexdigest(), mode=mode, profile=profile,
                seconds=elapsed, fish=results)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ["FISH_INSPECTION_DB_PATH"]=str(Path(d)/"temp.db")
        from src.api import app as api
        from src.api.learning_store import LearningStore
        cv2.setNumThreads(1)
        torch.set_num_threads(6)
        store=LearningStore(Path(d)/"record.db",Path(d)/"media")
        api.get_learning_store=lambda:store
        api.inspection_database=SimpleNamespace(path=store.path)
        assert api.model.load() and api.quality_model.load()
        client=TestClient(api.app)
        engine=api.quality_model._grading_engine
        runs=[]
        for code in ("20261218_184137","20261218_035717","20261217_071233"):
            with zipfile.ZipFile(Path.home()/f"Downloads/fish-research-dataset_{code}.zip") as z:
                data=z.read(next(n for n in z.namelist() if n.startswith("images/original/")))
            for profile in ("60_40","70_30","100_0","50_50"):
                engine.supporting_fusion_config=load_supporting_fusion_config(weight_profile=profile)
                for mode in (("quick","full") if profile=="60_40" else ("quick",)):
                    runs.append(inspect(client,code,data,profile,mode,store))
                    if "--probe" in sys.argv:
                        sys.exit(0)
        from ablation import diagnostics
        diagnostics(runs)
        (out/"replay.json").write_text(json.dumps(runs,indent=2,allow_nan=False)+"\n", encoding="utf-8")
