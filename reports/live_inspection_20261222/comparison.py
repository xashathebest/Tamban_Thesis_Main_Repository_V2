"""Check replay equivalence and summarize rates without treating ROIs as batches."""
import json
from pathlib import Path

import numpy as np

folder = Path(__file__).resolve().parent


def read(name):
    return json.loads((folder / f"{name}.json").read_text())


def percentiles(samples):
    values = np.percentile(list(samples), [50, 90, 95, 100])
    return {k: round(float(v), 5) for k, v in zip(("p50", "p90", "p95", "max"), values)}


def summary(run):
    counters = run["stats"]["counters"]
    records = run["events"]
    identities = [r["track"] for r in records]
    result = {
        "seconds": run["seconds"],
        "frames_per_s_including_drain": run["fps"],
        "records_per_s_including_drain": len(records) / run["seconds"],
        "record_count": len(records),
        "duplicate_record_ids": len(records) - len(set(identities)),
        "ungraded_count": sum(r["grade"] == "Ungraded" for r in records),
        "process_cpu_percent_all_cores": run["cpu_percent"],
        "gpu_percent_sampled": run["gpu_percent"],
        "peak_torch_allocated_bytes": run["peak_bytes"],
        "skips": run["skips"],
        "shared_batches": len(run["calls"]),
        "selected_parents": sum(len(ids) for _, ids in run["calls"]),
        "quality_batch_p50_ms": run["stats"]["timings"]["quality_batch"]["p50"],
        "worker": run["stats"].get("quality_worker"),
        "coalesced": counters.get("quality_coalesced"),
        "invalidated_quality_results": counters.get("invalidated_quality_results", 0)
            if "quality_worker" in run["stats"] else None,
    }
    if run["paced"]:
        result["detection_to_verdict_s"] = percentiles(run["verdict_elapsed_by_track_s"].values())
    return result


def labels(run):
    return {str(r["track"]): [r["grade"], r["head"], r["reason"]] for r in run["events"]}


fixed = {k: read(k) for k in ("fixed_before", "fixed_after", "fixed_after_repeat", "fixed_before_repeat")}
reference = fixed["fixed_before"]
fields = ["input_sha256", "model", "tracker", "active_ids_by_frame", "calls", "backends", "observations", "events"]
for name, run in fixed.items():
    assert run["fixed_feedback"] and not run["paced"]
    for field in fields:
        assert run[field] == reference[field], (name, field)
    assert len(run["observations"]) == sum(len(ids) for _, ids in run["calls"])
def paced_pair(suffix):
    before, after = read("paced_before" + suffix), read("paced_after" + suffix)
    assert before["paced"] and after["paced"]
    assert before["input_sha256"] == after["input_sha256"]
    assert labels(before) == labels(after)
    for run in (before, after):
        assert set(run["verdict_elapsed_by_track_s"]) == set(labels(run))
        assert not summary(run)["duplicate_record_ids"]
    old = summary(before)
    new = summary(after)
    return {
        "input_sha256": before["input_sha256"], "before": old, "after": new,
        "same_recorded_outcomes": labels(before),
        "detection_to_verdict_s": {key: [x["verdict_elapsed_by_track_s"][key] for x in (before, after)]
                                   for key in sorted(labels(before), key=int)},
        "p50_reduction_percent": round(100 * (1 - new["detection_to_verdict_s"]["p50"] /
                                              old["detection_to_verdict_s"]["p50"]), 2),
    }


result = {
    "unavailable_without_labels_or_ground_truth_counts":
        ["accuracy", "macro_f1", "per_class_precision_recall", "false_rejection_rate", "missed_fish"],
    "fixed": {"identical_fields": fields, "input_sha256": reference["input_sha256"],
              "runs": {name: summary(x) for name, x in fixed.items()}},
    "paced": paced_pair(""),
    "paced_repeat": paced_pair("_repeat"),
}
assert result["paced"]["input_sha256"] == result["paced_repeat"]["input_sha256"]
assert result["paced"]["same_recorded_outcomes"] == result["paced_repeat"]["same_recorded_outcomes"]
(folder / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
print("Fixed observations and records matched on all four runs.")
for name in ("paced", "paced_repeat"):
    print(name, "median latency reduction (%)", result[name]["p50_reduction_percent"])
