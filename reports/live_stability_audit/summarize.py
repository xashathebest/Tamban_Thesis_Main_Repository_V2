"""Aggregate measured timings and track observations, without deriving an accuracy estimate."""
from pathlib import Path
import csv,json,statistics,math
from collections import Counter
out=Path(__file__).resolve().parent
def read(path): return json.loads((out/path).read_text())
def csvdata(name):
    with (out/name).open(encoding='utf8') as f: return list(csv.DictReader(f))
def save(name,columns,rows):
    with (out/name).open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f); w.writerow(columns.split()); w.writerows(rows)
def stats(xs):
    return [len(xs),round(statistics.mean(xs),3),round(statistics.median(xs),3),
            round(sorted(xs)[math.ceil(.95*len(xs))-1],3),round(max(xs),3)]
def metrics(d):return [d[k] for k in ("count","mean","p50","p95","max")]
timings=[]
comparison=[]
for f in ["before", "after_efficientnet_maskrcnn_v3","after_resnet50_maskrcnn_v3","after_yolo26_v3_seg","after_yolo26m_partdet","paced","paced_with_parallel_suite","gpu_soak"]:
    if not (out/(f+'.json')).exists(): continue
    data=read(f+'.json')
    perf=data.get('performance',data)
    for stage,d in perf['timings'].items(): timings.append([f,stage,*metrics(d)])
    if 'performance' in data: continue
    rows=csvdata(f+'_frames.csv')
    comparison.append([f,data.get('model2'),data.get('image_size'),data.get('tracker'),*metrics(perf['timings']['total_processing']),
        round(statistics.mean([int(x["snapshot_bytes"]) for x in rows]),2),max(int(x["snapshot_bytes"]) for x in rows)])
for tag in ['render','render_verified']:
    if (out/(tag+'.json')).exists():
        timings.append(['headless_chrome_'+tag,'stopped_dashboard_render',*stats(read(tag+'.json')["samples"])])
if (out/'exports.csv').exists():
    for name in sorted({r["format"] for r in csvdata("exports.csv")}):
        timings.append(["saved_events",name,*stats([float(r["ms"]) for r in csvdata("exports.csv") if r["format"]==name and r["http"]=="200"])])
save("latency.csv","run stage n mean_ms p50_ms p95_ms max_ms",timings)
save("comparison.csv","run model2 image_size tracker frames mean_ms p50_ms p95_ms max_ms mean_state_bytes max_state_bytes",comparison)
reasons=Counter((r["latest_grade"],r["reason"]) for r in csvdata("paced_samples.csv"))
save("sample_reasons.csv","last_observed_grade last_reason sampled_identities",[[g,k,v] for (g,k),v in reasons.most_common()])
rates=[]
for tag in ("paced","paced_with_parallel_suite","gpu_soak"):
    if not (out/(tag+".json")).exists(): continue
    d=read(tag+".json")
    secs=d["seconds"]
    c=d["performance"]["counters"]
    rates.append([tag,round(secs,3),d["queue"]["captured_frames"],d["queue"]["dropped_frames"],
        c["processed_frame"],c["raw_preview_received"],c["annotated_received"],
        round(c["processed_frame"]/secs,3),round(c["raw_preview_received"]/secs,3),
        round(c["annotated_received"]/secs,3),c["model2"],d["saved"],len(d["errors"])])
save("throughput.csv","run seconds captured replaced processed raw_seen annotated_seen processed_fps raw_seen_fps annotated_seen_fps quality_batches saved errors",rates)
if (out/"gpu_soak_events.csv").exists():
    rows=csvdata("gpu_soak_events.csv")
    # Raw model quality may be null on explicit abstention. Match the domain
    # counter and SQL final_grade for reporting, preserving the original CSV.
    rows.sort(key=lambda row:int(row["operator_number"]))
    results=read("gpu_soak.json")
    assert results["saved"]==len(rows)==len({row["identity"] for row in rows})
    assert [int(row["operator_number"]) for row in rows]==list(range(1,len(rows)+1))
    for row in rows:
        row["quality"]=row["quality"] or "Ungraded"
        assert row["quality"]!="Ungraded" or row["reason"].startswith("UG_")
    assert Counter(row["quality"] for row in rows)==Counter(results["quality"])
    save("completed_decisions.csv"," ".join(rows[0]),[list(row.values()) for row in rows])
    groups=Counter((r["quality"],r["reason"]) for r in rows)
    save("completed_reasons.csv","grade primary_reason completed_count",[[g,r,n] for (g,r),n in groups.most_common()])
    features=[]
    for family in ("model2","size","color","texture","crack"):
        weights=[json.loads(r["applied"]).get(family) or 0 for r in rows]
        used=[w for w in weights if w>0]
        features.append([family,len(used),len(rows),min(used,default=None),max(used,default=None)])
    save("applied_weights.csv","component events_positive_weight completed_events min_positive max_positive",features)
    print(rates[-1],groups)
print(*comparison,sep="\n")

