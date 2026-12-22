"""Render the measured distributions from the paired replay summaries."""
from pathlib import Path
import argparse
import json

parser = argparse.ArgumentParser()
parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent)
folder = parser.parse_args().input
data = json.loads((folder / "summary.json").read_text())
arms = ("baseline", "candidate")
modes = ("single", "fixed", "dense", "paced")
lines = ["# Paired replay distributions", "",
         "A is the audited baseline. B includes only the retained experiments. Each column uses "
         "its own sample distribution. IQR is the 75th minus the 25th percentile. The maximum "
         "throughput is the fastest run. A long latency tail is easier to see in the maximum duration.", ""]


def table(header, rows):
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join(["---"] + ["---:"] * (len(header)-1)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(map(str, row)) + " |")
    lines.append("")


def fmt(row):
    if not row:
        return ["—"] * 5
    return [row["n"]] + [f"{row[k]:.3f}" for k in ("median", "iqr", "p90", "maximum")]


cols = ["n", "Median", "IQR", "P90", "Max"]
lines.extend(["## Time and throughput", "",
              "Each batch is counted once, regardless of the number of selected fish. Paced verdicts "
              "use detection to first final event. A track without a final event has no latency in this table.", ""])
rows = []
for mode in modes:
    for metric, title in (("batches_ms", "Batch ms"), ("drained_fps", "FPS through drain")):
        for label, arm in zip("AB", arms):
            rows.append([mode, title, label, *fmt(data[mode][arm][metric])])
for metric, title in (("latencies_s","Verdict s"),("run_medians_s","Run median verdict s"),
                      ("active_fps","Feed FPS"),("records_per_s","Records/s through drain"),
                      ("total_s","Elapsed s"),("worker_utilization","Worker busy fraction"),
                      ("queue_wait_run_medians_ms","Run median submission wait ms"),
                      ("supplement_ms","Optional batch ms"), ("supplementary_damage_ms","Damage per optional batch ms"),
                      ("total_db_s","DB service s per run"), ("quality_overlaps_db_s","Quality and DB overlap s"),
                      ("quality_overlaps_supplement_s","Quality and diagnostic overlap s"),
                      ("cpu_all_cores_pct","Process CPU % across cores"),("peak_torch_bytes","Peak PyTorch bytes")):
    for label, arm in zip("AB", arms):
        rows.append(["paced",title,label,*fmt(data["paced"][arm][metric])])
table(["Mode","Metric","Arm",*cols],rows)

lines.extend(["## Batch composition", "",
              "The adaptive policy can select a geometry-only frame. Backend and fish count are two "
              "separate groupings of the same batches. The count is the number selected for grading.", ""])
rows = []
for mode in modes:
    for label, arm in zip("AB", arms):
        for key in ("by_backend_ms","by_parent_count_ms"):
            for name,row in data[mode][arm][key].items():
                rows.append([mode,label,name if key=="by_backend_ms" else f"{name} selected",*fmt(row)])
table(["Mode","Arm","Batch grouping in ms",*cols],rows)

lines.extend(["## Critical path of the quality worker", "",
              "Each entry is milliseconds per shared batch, including zero when a stage did not run. "
              "Arithmetic means within each arm add to mean elapsed time, subject to rounding. "
              "Full and recovery inference include their own nested work. Other groups use exclusive "
              "wall time. The residual includes host coordination and unclassified scopes.", ""])
rows = []
for stage in data["paced"]["baseline"]["mean_ms"]:
    for label, arm in zip("AB", arms):
        source = data["paced"][arm]
        rows.append([stage,label,f'{source["mean_ms"][stage]:.2f}',*fmt(source["exclusive_ms"][stage])])
table(["Paced stage","Arm","Mean",*cols],rows)

lines.extend(["## Paced session timeline", "",
              "These columns partition each run. Feed includes cadence waits, detection and result delivery. "
              "Remaining waits start after the previous phase returns. Concurrent work completed before "
              "a wait starts is absent from that wait. Every timestamp is in seconds.", ""])
rows = []
for label, arm in zip("AB", arms):
    for i, spans in enumerate(data["paced"][arm]["per_run_phase_s"], 1):
        run = json.loads((folder/f"{label.lower()}{i}.json").read_text())
        paced = next(r for r in run["runs"] if r["mode"]=="paced")
        assert abs(sum(spans)-paced["total"])<1e-6
        rows.append([label+str(i),*(f"{v:.3f}" for v in spans),f"{sum(spans):.3f}",
                     ", ".join(str(b["frame"]) for b in paced["batch"]),
                     ", ".join(str(e[0]) for e in paced["events"])])
table(["Run","Feed","Quality","Optional","Retire","DB","Total","Source frames","Record IDs"],rows)

lines.extend(["## Transfer and synchronization probe", "",
              "The seven controlled batches per arm use explicit CUDA barriers in the adapter. "
              "These are observed host calls. Waiting on earlier GPU work may be charged to a copy "
              "or a fence. Framework-internal transfers are outside the Python hooks. Times per batch "
              "exclude nested probes. Counts are totals for the seven batches.", ""])
rows = []
for label, arm in zip("AB", arms):
    for name,row in data["controlled_probes"][arm]["probes"].items():
        rows.append([label,name,row["calls"],*fmt(row["exclusive_per_batch_ms"])])
table(["Arm","Scope in ms","Calls",*cols],rows)
rows = []
for label, arm in zip("AB", arms):
    for kind,scopes in data["controlled_probes"][arm]["model2_ms"].items():
        for name,dist in scopes.items():
            rows.append([label,kind,name,*fmt(dist)])
table(["Arm","Model 2","Adapter timing in ms",*cols],rows)
lines.extend(["## Sampled device conditions", "",
              "Samples were requested every 500 ms. The GPU counter covers the device. "
              "Short kernels and contention between processes cannot be resolved from these samples.", ""])
table(["Paced sensor","Arm",*cols],[[name,label,*fmt(row)] for label,arm in zip("AB",arms)
                                     for name,row in data["paced"][arm]["hardware"].items()])
(folder/"distributions.md").write_text("\n".join(lines), encoding="utf8")
