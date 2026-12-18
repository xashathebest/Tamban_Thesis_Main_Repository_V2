"""Run only on audit fixtures. Predictions are regression references, never human labels."""
import csv, json
from pathlib import Path
from math import isclose
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"06_grading_validation"))
from validate import evaluate


def read(name):
    return json.loads((root/"03_performance"/(name+".json")).read_text())


def signature(run):
    return [(f["id"],f["grade"],f["support"],f["reasons"],f["weights"],f["mask"]) for f in run["fish"]]


def check():
    archives = json.loads((root/"01_baseline/archives.json").read_text())
    with (root/"05_geometry_and_masks/masks.csv").open() as f:
        truth = list(csv.DictReader(f))
    baseline=read("baseline_replay")
    assert len(truth)==4 and len(baseline["runs"])==7
    reference=signature(baseline["runs"][0])
    assert [s[1] for s in reference] == ["Class A"]+["Rejected"]*3
    assert isclose(reference[0][2],.7234996776623093,abs_tol=1e-9)
    assert all(s[2] is None and "RJ_CONFIRMED_HEAD_ABSENCE" in s[3] for s in reference[1:])
    assert abs(sum(reference[0][4].values())-1)<1e-10
    assert all(sum(s[4].values())==0 for s in reference[1:])
    assert archives[0]["feature_hashes"]==archives[1]["feature_hashes"]
    for name in ("baseline_replay","after","standalone"):
        data=read(name)
        assert len(data["runs"])==7 and data["source_sha256"]==archives[0]["sha256"]==archives[1]["sha256"]
        assert all(data[m]["checkpoint"]==baseline[m]["checkpoint"] for m in ("model1","model2"))
        for run in data["runs"]:
            assert reference == signature(run), (name,run["profile"])
            if name=="baseline_replay":
                continue
            p=run["performance"]
            stages=p["stage_profile"]["stages"]
            assert all(s["exclusive_ms"]>=0 for s in stages.values())
            assert abs(sum(s["exclusive_ms"] for s in stages.values())-stages["frame"]["inclusive_ms"])<.05
            assert p["requested_profile"]==run["profile"]
            assert p["core_cache_hit"] == (name=="after" and run["profile"]=="full")
            assert (p["model2_inference_ms"]==0)==(p["model2_execution"] in {"cached_parts","cached_core"})
            assert p["model1_inference_ms"]>0 or p["core_cache_hit"]
            assert run["server_timing"].startswith("serialization;dur=")
            for row, v, fish, fields in zip(truth, run["brightness_api"], run["fish"], run["post"], strict=True):
                assert abs(float(row["brightness_pct"])-v)<1e-7
                assert fish["execution"]["optional_measurements_deferred"]
                assert fish["provenance"]["requested"] == run["profile"]
                assert (fish["provenance"]["core_origin"] == "cached_quick") == p["core_cache_hit"]
                assert not fish["mask_checks"] and not fish["geometry"]["whole_fish_reliable"]
                assert fish["geometry"]["whole_fish_length_px"] is None
                assert fish["geometry"]["grading_geometry_used"] == bool(fish["weights"]["size"])
                if row["visible_length"]:
                    assert isclose(fish["geometry"]["visible_length_px"], float(row["visible_length"]))
                if row["body_reliable"] == "True":
                    assert isclose(fish["geometry"]["body_length_px"], float(row["body_length"]))
                if run["profile"]=="quick":
                    assert not fields and fish["timing"]["native_color_ms"]>0
                else:
                    assert "native_texture" in fields and not any(k.endswith("_error") for k in fields)
        assert len(data["exports"]) == (2 if name=="baseline_replay" else 3)
        for job in data["exports"]:
            assert job["integrity"]=="passed"
            assert job["pixel_tables"]==(4 if job["detail"]=="full" else 0)
            if job["timings"]:
                assert job["derived_measurements"] == (4 if name=="after" and job["detail"]=="full" else 0)
                assert not job["timings"]["inspection_changed"] and not job["timings"]["model_calls"]
                assert job["sampling_masks"]==(0 if job["detail"]=="summary" else 4)
    for name in ("zip_quick", "zip_full"):
        audited = read(name)
        assert audited["source_sha256"] == baseline["source_sha256"]
        assert signature(audited["runs"][0]) == reference
        assert [j["detail"] for j in audited["exports"]] == ["summary","recorded","full"]
        for job in audited["exports"]:
            assert job["integrity"] == "passed" and job["timings"]["model_calls"] == 0
            assert job["sampling_masks"] == (0 if job["detail"]=="summary" else 4)
            assert job["pixel_tables"] == (4 if job["detail"]=="full" else 0)
            assert job["derived_measurements"] == (4 if name=="zip_quick" and job["detail"]=="full" else 0)
    print("23 four-specimen replays and 14 ZIP inventories passed, including final Quick and Full exports")
    before=read("difficult_baseline")
    second=read("difficult")
    assert second["source_sha256"]==before["source_sha256"]
    for run in second["runs"]:
        assert signature(run)==signature(before["runs"][0])
        assert sum(f["grade"]=="Ungraded" for f in run["fish"])==4
    print("Ten-specimen baseline, Quick and standalone Full agree on verdicts, weights, reasons, warnings and supports")
    for prefix in ("static", "camera"):
        original, current = [read(prefix+"_"+s) for s in ("before", "after")]
        assert original["source_sha256"] == current["source_sha256"]
        for key in ("observations", "counters", "quality"):
            assert original["camera_replay"][key] == current["camera_replay"][key]
        for run in original["runs"] + current["runs"]:
            assert run["quality_counters"] == original["runs"][0]["quality_counters"]
            assert len(run["tracks"]) == (4 if prefix=="static" else 0)
            assert len({t[0] for t in run["tracks"]}) == len(run["tracks"])
            assert all(t[2]["matched_sample_count"] == run["frames_processed"] for t in run["tracks"])
    print("Camera observations and counters agree, uploaded video retains stable track counts across profiles")


def test_scorer():
    # Fabricated test inputs solely for a deterministic unit test of the calculator.
    row=dict(split="validation", source_group="s1",source_sha256="0"*64,physical_specimen_id="one",
             reviewer="test",human_verified="true",label_scope="annotator_verified_whole_fish_grade",
             truth="Rejected",before="Class A",after="Ungraded")
    result=evaluate([row])["validation"]
    assert result["before"]["false_acceptance_rate"]==1 and result["after"]["coverage"]==0
    assert result["after"]["macro_f1"] is None
    for invalid in (dict(row,human_verified="false"),dict(row,split="held_out_test",physical_specimen_id="two")):
        try:
            evaluate([row,invalid])
        except ValueError:
            continue
        raise AssertionError("Cross-split or unverified reference was admitted")
    print("Human reference split and abstention guards passed")


if __name__=="__main__":
    check()
    test_scorer()
