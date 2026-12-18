"""Build descriptive, local performance and coverage tables from actual API replays."""
from pathlib import Path
from statistics import median,mean
import csv,json,math

AUDIT=Path(__file__).resolve().parents[1]
PERF=AUDIT/"03_performance"


def read(name):
    return json.loads((PERF/(name+".json")).read_text())


def save(name,rows):
    with (AUDIT/name).open("w",newline="",encoding="utf-8") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def p95(values):
    v=sorted(values)
    i=(len(v)-1)*.95
    j=int(i)
    return v[j]+(i-j)*(v[math.ceil(i)]-v[j])


def summarize(label, runs):
    v=[r["api_ms"] for r in runs]
    return dict(path=label, n=len(v), median_ms=round(median(v),2), p95_ms=round(p95(v),2),
                analyzer_median_ms=round(median(r["performance"]["total_processing_ms"] for r in runs),2),
                cpu_process_mean_pct=round(mean(r["cpu_pct"] for r in runs),2),
                gpu_device_mean_pct=round(sum(r["gpu_pct"]*r["gpu_samples"] for r in runs)/sum(r["gpu_samples"] for r in runs),2),
                peak_device_mib=max(r["peak_device_mib"] for r in runs),
                peak_torch_mib=round(max(r["peak_torch_mib"] for r in runs),2),
                response_median_bytes=median(r["bytes"] for r in runs))


def chart(stats,archives):
    display = dict((r["path"],r) for r in stats)
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{margin:0;font:14px/1.4 var(--font-sans,system-ui);color:var(--foreground,inherit);font-variant-numeric:tabular-nums}
h3{font-size:15px;margin:0 0 5px}small{display:block;color:var(--muted-foreground,inherit);margin-bottom:10px}
.row{display:grid;grid-template-columns:100px 1fr 62px;gap:10px;align-items:center;margin:5px 0;font-size:13px}
.track{height:13px;background:var(--secondary,#8882);border-radius:4px;overflow:hidden}.fill{height:13px;border-radius:4px}
b{text-align:right;font-size:13px}.group{margin:0 0 16px}.subtitle{font-weight:600;margin:6px 0}
</style><body><h3>Warm API latency on the four-fish photo</h3>
<small>Median of three requests per path on an RTX 2050. Shorter bars mean less time.</small>"""]
    def bar(label, value, maximum, units, color):
        parts.append(f'<div class="row"><span>{label}</span><div class="track"><div class="fill" style="width:{value/maximum*100:.4f}%;min-width:1px;background:{color}"></div></div><b>{value:.2f} {units}</b></div>')
    for mode in ("Quick","Full"):
        parts.append(f'<div class="group"><div class="subtitle">{mode} {"Grade" if mode=="Quick" else "Evidence"}</div>')
        for label,key,color in [("Original","Original "+mode,"var(--chart-3,#888)"),("Revised","Revised "+mode,"var(--chart-2,#009785)")]:
            bar(label,display[key]["median_ms"]/1000,25,"s",color)
        if mode=="Full":
            bar("Extend Quick",display["Extension"]["median_ms"]/1000,25,"s","var(--chart-1,#3587ca)")
        parts.append("</div>")
    parts.append("<small>Extension time starts after a matching Quick result. Standalone Full starts from the uploaded image.</small>")
    parts.append("<h3>ZIP size from the same Quick inspection</h3><small>One export per level, with CRC and artifact hashes verified.</small>")
    for a in archives:
        if a["run"]=="zip_quick":
            label={"summary":"Summary","recorded":"Standard","full":"Complete"}[a["detail"]]
            mb=a["bytes"]/1e6
            bar(label,mb if mb>=1 else mb*1000,42 if mb>=1 else 42000,"MB" if mb>=1 else "kB","var(--chart-2,#009785)")
    parts.append("</body></html>")
    (AUDIT/"09_before_after/comparison.html").write_text("".join(parts),encoding="utf8")


base=read("baseline_replay")
quick=read("after")
full=read("standalone")
warm=[]
for data,mode,label in [(base,"quick","Original Quick"),(quick,"quick","Revised Quick"),
                        (base,"full","Original Full"),(full,"full","Revised Full"),(quick,"full","Extension"),
                        (full,"quick","Cross-check Quick")]:
    warm.append(summarize(label,[r for r in data["runs"][1:] if r["profile"]==mode]))
save("09_before_after/warm.csv",warm)
cold=[]
for data,label in [(base,"Original Quick"),(quick,"Revised Quick"),(full,"Revised Full")]:
    cold.append({**summarize(label,[data["runs"][0]]),"application_import_incl_model2_ms":round(data["startup_with_model2_ms"],2),
          "explicit_model1_load_ms":round(data["model1"]["load_call_ms"],2)})
save("09_before_after/first_request.csv",cold)
archives=[]
timing=[]
stages=[]
for name,data in [("baseline_replay",base),("after",quick),("standalone",full)]:
    export_name = {"after":"zip_quick", "standalone":"zip_full"}.get(name, name)
    for a in read(export_name)["exports"]:
        archives.append(dict(run=export_name,inspection=data["runs"][0]["profile"],derived_measurements=a.get("derived_measurements",0),
                **{k:v for k,v in a.items() if k not in {"timings","derived_measurements"}},
                artifact_ms=(a.get("timings") or {}).get("artifact_generation_excluding_zip_ms"),
                zip_write_ms=(a.get("timings") or {}).get("zip_member_write_including_compression_ms")))
    for i,r in enumerate(data["runs"]):
        p=r["performance"]
        timing.append(dict(run=name,index=i,mode=r["profile"],api_ms=round(r["api_ms"],3),
            analyzer_ms=p["total_processing_ms"],decode_ms=p["upload_decode_ms"],wait_ms=p["upload_model_wait_ms"],
            retention_ms=p["upload_research_retention_ms"],server_timing=r["server_timing"],
            model2_origin=p.get("model2_execution"),model2_ms=p.get("model2_inference_ms"),
            first_fish_reported_color_ms=r["fish"][0]["timing"].get("color_processing_ms"),
            first_fish_native_color_ms=r["fish"][0]["timing"].get("native_color_ms")))
        for stage,values in p.get("stage_profile",{}).get("stages",{}).items():
            stages.append(dict(run=name,index=i,mode=r["profile"],stage=stage,**values))
save("03_performance/api_timing.csv",timing)
save("03_performance/stages.csv",stages)
save("07_export_optimization/exports.csv",archives)
stats=[]
for name in ("baseline_replay","after","standalone","difficult_baseline","difficult"):
    data=read(name)
    fish=data["runs"][0]["fish"]
    n=len(fish)
    stats.append(dict(run=name,n=n,coverage=sum(f["grade"]!="Ungraded" for f in fish)/n,
        ungraded_rate=sum(f["grade"]=="Ungraded" for f in fish)/n,
        # Success also has explanatory text in "reasons". Use the actual check result.
        review_warnings=n-data["runs"][0]["performance"]["mask_context"]["experimental_segmentation"]["engineering_checks_passed"],
        **{key+"_applied_count":sum((f["weights"].get(key) or 0)>0 for f in fish) for key in ("model2","size","color","texture","crack")}))
save("09_before_after/coverage.csv",stats)
chart(warm,archives)
calibration = json.loads((AUDIT.parent/"Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json").read_text(encoding="utf8"))
rows = []
for family,record in calibration["features"].items():
    metrics = record["validation_metrics"]
    lo, hi = metrics["source_group_bootstrap_improvement_90_interval"]
    rows.append(dict(family=family, enabled=record["enabled"], validated=record["calibration_validated"],
                     saved_reference_rows=len(record["reference_records"]), saved_validation_rows=len(record["validation_records"]),
                     metric_denominator=metrics["records"], historical_brier_improvement=metrics["brier_improvement"],
                     group_bootstrap_90_low=lo, group_bootstrap_90_high=hi,
                     reasons=" | ".join(record["validation_failure_reasons"])))
save("04_feature_contributions/historical_calibration.csv",rows)
