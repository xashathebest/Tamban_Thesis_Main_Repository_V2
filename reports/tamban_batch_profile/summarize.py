"""Summarize standalone runs. No aggregation of overlapping worker-lane times."""
from collections import Counter
from pathlib import Path
import argparse
import json
import numpy as np

out=Path(__file__).resolve().parent
def read(name):
    return json.loads((out/(name+".json")).read_text())

def dist(values):
    values=list(values)
    if not values:
        return None
    q1,med,q3,p90,mx=np.percentile(values,[25,50,75,90,100])
    return dict(n=len(values),median=round(float(med),5),iqr=round(float(q3-q1),5),
                p90=round(float(p90),5),maximum=round(float(mx),5))

def stage_costs(b):
    stages=b["stages"]
    # Each tagged scope is exclusive except full/retry. Those are the
    # parents of model2_predict, so use their subtrees instead of both.
    groups = {
      "sam_encode":["sam_encoder"],"sam_decode":["sam_decode"],
      "mask_ownership":["mask_ownership_validation","exclusive_pixels"],
      "refinement":["refinement_selection","mask_refinement_plan"],
      "association":["anatomical_association","instance_association","association_summary"],
      "gpu_budget":["memory_preflight"],
      "head_verification":["head_absence_assessment","final_head_integrity","head_geometry"],
      "geometry":["geometry_extraction","fish_geometry","body_geometry","scoped_transects","silhouette_geometry"],
      "color":["color","native_color","owned_color_profile","body_highlights"],
      "texture":["texture","native_texture"],"normalization":["normalization","feature_normalization"],
      "crack":["native_crack"],"supporting_fusion":["feature_fusion"],
      "grade_policy":["grading_policy_and_inputs","policy_inputs","physical_rejection"],
      "inline_surface":["supplementary_surface","diagnostic_damage","diagnostic_geometry","diagnostic_contrast",
                        "oiliness","surface_brightness"],
      "mask_setup":["segmentation_and_ownership","mask_report"],
      "retry_screen":["crop_retry_screen_and_inference"]}
    mapped = [k for group in groups.values() for k in group]
    assert len(set(mapped))==len(mapped)
    result={group:sum(stages.get(k,[0,0,0])[2] for k in keys) for group,keys in groups.items()}
    result["model2_full"] = stages["full_call"][1]
    result["model2_recovery"] = stages.get("retry_call",[0,0])[1]
    result["other_host"] = stages["batch"][1]-sum(result.values())
    assert result["other_host"]>=-.02
    return result

def analyze(rows):
    batches=[b for r in rows for b in r["batch"]]
    samples=[s for r in rows for s in r["hardware"]]
    stages=[stage_costs(b) for b in batches]
    names=["input_end","quality_end","surface_end","retire_end","total"]
    durations = {}
    for field,prior in zip(["feed","quality_wait","supplement_wait","retire","db_wait"],[None]+names[:-1]):
        index=len(durations)
        durations[field]=dist(r[names[index]]-(r[prior] if prior else 0.) for r in rows)
    phases=[(r["input_end"],r["quality_end"]-r["input_end"],r["surface_end"]-r["quality_end"],
             r["retire_end"]-r["surface_end"],r["total"]-r["retire_end"]) for r in rows]
    def overlap(r,spans):
        return sum(max(0,min(b["end"],end)-max(b["begin"],start))
                   for b in r["batch"] for start,end in spans)
    return dict(
        frames=[r["frames"] for r in rows],
        recorded=[[e[0] for e in r["events"]] for r in rows],
        latencies_s=dist(t for r in rows for t in r["latency"].values()) if rows[0]["mode"]=="paced" else None,
        run_medians_s=dist(np.median(list(r["latency"].values())) for r in rows if r["latency"]) if rows[0]["mode"]=="paced" else None,
        batches_ms=dist(b["stages"]["batch"][1] for b in batches),
        by_backend_ms={backend:dist(b["stages"]["batch"][1] for b in batches if b["backend"]==backend)
                       for backend in sorted({b["backend"] for b in batches})},
        by_parent_count_ms={count:dist(b["stages"]["batch"][1] for b in batches if len(b["selected"])==count)
                            for count in sorted({len(b["selected"]) for b in batches})},
        worker_utilization=dist(r["stats"]["quality_worker"]["utilization"] for r in rows),
        queue_wait_run_medians_ms=dist(r["stats"]["timings"]["quality_queue_wait"]["p50"] for r in rows),
        peak_torch_bytes=dist(r["peak"] for r in rows),
        batches_per_run=dist(len(r["batch"]) for r in rows),
        parents_per_batch=dist(len(b["selected"]) for b in batches),
        overlapping_selected=sum(b["overlapping"] for b in batches),
        selected=sum(len(b["selected"]) for b in batches),
        per_batch_counts=dict(Counter(str(len(b["selected"])) for b in batches)),
        total_s=dist(r["total"]for r in rows), active_fps=dist(r["frames"]/r["input_end"] for r in rows),
        drained_fps=dist(r["frames"]/r["total"] for r in rows),
        records_per_s=dist(len(r["events"])/r["total"] for r in rows),
        exclusive_phases_s=durations,per_run_phase_s=phases,
        total_quality_s=dist(sum(b["end"]-b["begin"] for b in r["batch"]) for r in rows),
        quality_worker_cpu_s=dist(sum(b["cpu"] for b in r["batch"]) for r in rows),
        total_supplement_s=dist(sum(b["end"]-b["begin"] for b in r["supplement"]) for r in rows),
        total_db_s=dist(sum(e-t for _,_,t,e in r["db"]) for r in rows),
        db_operations=dist(len(r["db"]) for r in rows),
        quality_overlaps_supplement_s=dist(overlap(r,[(s["begin"],s["end"])for s in r["supplement"]])for r in rows),
        quality_overlaps_db_s=dist(overlap(r,[(t,e)for _,_,t,e in r["db"]])for r in rows),
        exclusive_ms={k:dist(s[k] for s in stages) for k in stages[0]},
        mean_ms={k:round(float(np.mean([s[k] for s in stages])),3) for k in stages[0]},
        supplement_ms=dist(b["stages"]["supplement"][1] for r in rows for b in r["supplement"]),
        supplementary_damage_ms=dist(b["stages"].get("diagnostic_damage",[0,0])[1] for r in rows for b in r["supplement"]),
        supplemental_per_fish_ms=dist(b["stages"]["diagnostic_damage"][1]/b["stages"]["diagnostic_damage"][0]
            for r in rows for b in r["supplement"] if "diagnostic_damage" in b["stages"]),
        model2_calls=dict(Counter(c[0] for r in rows for c in r["model_calls"])),
        sam_batches=sum(b["backend"]=="mobilesam_experimental" for b in batches),
        cpu_all_cores_pct=dist(100*r["cpu"]/r["total"] for r in rows),
        hardware={name:dist(v[i] for v in samples)for i,name in enumerate(["gpu_pct","gpu_c","gpu_mhz","available_ram_mib"])},
        skip_totals=dict(sum((Counter(r["stats"]["counters"]) for r in rows),Counter())),
        observations=len([o for r in rows for o in r["observations"]]))

def compare(before,after):
    assert before["baseline"] and not after["baseline"]
    for key in ("python","torch","opencv","checkpoints","gpu","cv_threads"):
        assert before[key]==after[key],key
    diffs={}
    assert len(before["runs"])==len(after["runs"])
    for a,b in zip(before["runs"],after["runs"]):
        mode=a["mode"]
        assert a["input_sha256"]==b["input_sha256"] and mode==b["mode"]
        keys=["native","active","observations","events","creates","source_frames","masks"]
        diffs[mode]=[key for key in keys if a[key]!=b[key]]
        for run in (a,b):
            assert sorted(run["creates"])==[e[0] for e in run["events"]]
            assert len(set(run["creates"]))==len(run["creates"])
            assert len({(o[0],o[1]) for o in run["observations"]})==len(run["observations"])
            assert all(not run["stats"]["counters"].get(key) for key in (
                "invalidated_quality_results","failed_quality_batches","surface_failures","surface_skipped_busy"))
        if mode!="paced":
            assert not diffs[mode],(mode,diffs[mode])
            assert [(b["frame"],b["selected"],b["backend"]) for b in a["batch"]]==[
                   (b["frame"],b["selected"],b["backend"]) for b in b["batch"]]
    return diffs

def paced_pairs(pairs):
    """Match track IDs within each input replay. Retain every missing outcome."""
    rows=[]
    for index,pair in enumerate(pairs,1):
        a,b=(next(r for r in run["runs"] if r["mode"]=="paced") for run in pair)
        before,after=({e[0]:e[1:] for e in run["events"]} for run in (a,b))
        common=sorted(before.keys() & after.keys())
        rows.append(dict(pair=index,native_equal=a["native"]==b["native"],
                         active_equal=a["active"]==b["active"],
                         baseline_only=sorted(before.keys()-after.keys()),
                         candidate_only=sorted(after.keys()-before.keys()),
                         changed_events=[i for i in common if before[i]!=after[i]],
                         shared_latency_s={i:[a["latency"][str(i)],b["latency"][str(i)]] for i in common
                                           if all(str(i) in r["latency"] for r in (a,b))},
                         track2=[[[o[0],o[4],o[5]] for o in run["observations"] if o[1]==2] for run in (a,b)],
                         drained_fps=[r["frames"]/r["total"] for r in (a,b)]))
    samples=[v for row in rows for v in row["shared_latency_s"].values()]
    return dict(runs=rows,shared_baseline_s=dist(a for a,b in samples),
                shared_candidate_s=dist(b for a,b in samples),paired_delta_s=dist(b-a for a,b in samples),
                improved_pairs=sum(b<a for a,b in samples))

def archived_repeat():
    """Original runs have service totals, without job start/end timestamps."""
    old=Path(__file__).resolve().parent.parent/"live_inspection_20261222"
    result={}
    for name in ("paced_before_repeat","paced_after_repeat"):
        row=json.loads((old/(name+".json")).read_text())
        timings=row["stats"]["timings"]
        def work(key):
            if key in timings:
                return round(timings[key]["count"]*timings[key]["mean"]/1000,6)
        result[name]=dict(wall_s=row["seconds"],quality_s=work("quality_batch"),
                          outside_quality_s=row["seconds"]-work("quality_batch"),
                          db_s=work("event_persistence"),writes=timings["event_persistence"]["count"],
                          background_surface_s=work("background_surface"))
    return result

def detail_report():
    # These probes include deliberate synchronization and have different
    # sampling boundaries. Keep them out of all normal service distributions.
    before,after=read("trace_a"),read("trace_b")
    assert before["detail"] and after["detail"]
    result={"matched_schedule_differences":compare(before,after)}
    for index,run in enumerate(before["runs"],1):
        # The two recorded schedules came from the original pair of A runs.
        # Fresh paced trials can select different source frames.
        archive=Path(__file__).resolve().parent/"withdrawn"
        original=next(r for r in json.loads((archive/f"a{index}.json").read_text())["runs"] if r["mode"]=="paced")
        result[run["mode"]+"_archive_differences"]=[key for key in (
            "input_sha256","native","active","observations","events","creates","source_frames","masks")
            if run[key]!=original[key]]
        result[run["mode"]]=dict(frames=[b["frame"] for b in run["batch"]],events=run["events"],
                                 track2=[[o[0],o[4],o[5]] for o in run["observations"] if o[1]==2])
    for name,data in (("baseline",before),("candidate",after)):
        batches=[b for r in data["runs"] for b in r["batch"]]
        calls=[c for r in data["runs"] for c in r["model_calls"]]
        scopes={}
        for tag in ("cuda_explicit_fence","tensor_to_cpu","tensor_to_gpu","sam_encoder","sam_decode"):
            values=[b["stages"].get(tag,[0,0,0]) for b in batches]
            scopes[tag]=dict(calls=sum(v[0] for v in values),exclusive_per_batch_ms=dist(v[2] for v in values),
                             inclusive_per_batch_ms=dist(v[1] for v in values))
        result[name]=dict(probes=scopes,model2_ms={kind:{k:dist(a[k] for label,_,a in calls if label==kind)
                          for k in ("preprocess","inference","postprocess","mask_projection")}
                          for kind in ("full","retry")})
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",type=Path,default=out)
    out=parser.parse_args().input
    pairs=[(read(f"a{i}"),read(f"b{i}")) for i in range(1,5)]
    assert len({b.get("options","transects,sam_input,nvml,surface") for _,b in pairs})==1
    for a,b in pairs:
        assert len(a["warmups"])==len(b["warmups"])>=2
        for key in ("python","torch","opencv","checkpoints","gpu","cv_threads"):
            assert a[key]==pairs[0][0][key],key
        assert [(r["mode"],r["input_sha256"]) for r in a["runs"]]==[
            (r["mode"],r["input_sha256"]) for r in pairs[0][0]["runs"]]
    result=dict(order="ABBAABBA",pair_differences=[compare(*pair) for pair in pairs])
    assert all(not r["detail"] for pair in pairs for r in pair)
    result["equivalence_gate"]=all(not differences for pair in result["pair_differences"] for differences in pair.values())
    result["controlled_probes"]=detail_report()
    result["paced_pairs"]=paced_pairs(pairs)
    result["previous_repeat"]=archived_repeat()
    for mode in ("fixed","paced","single","dense"):
        result[mode]={key:analyze([r for pair in pairs for r in pair[j]["runs"] if r["mode"]==mode])
                      for j,key in enumerate(("baseline","candidate"))}
        print(mode,[(k, row["batches_ms"]["median"], row["drained_fps"]["median"]) for k,row in result[mode].items()])
    print(result["pair_differences"])
    print("Full equivalence gate", "passed" if result["equivalence_gate"] else "held")
    (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
