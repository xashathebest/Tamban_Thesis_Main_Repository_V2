"""Render the offline interactive report from measured tables. No telemetry network calls."""
from events import out, read,prev
import json

def table(path,keys=None):
    if not (out/path).exists():return []
    return [{k:v for k,v in row.items() if not keys or k in keys} for row in read(out/path)]

data={k:table(v+".csv") for k,v in dict(summary="BEFORE_AFTER_COMPARISON",series="SERIES",density="DENSITY",
     features="FEATURE_SUMMARY",ablations="FEATURE_ABLATION_RESULTS",models="MODEL_BENCHMARKS",reasons="REASONS",
     confusion="MODEL2_CONFUSION",synthetic="synthetic_passes",stage="STAGE_LATENCY",matches="fresh_event_alignment").items()}
data["events"]={r["run"]:table(r["run"]+"_audit.csv",("number","physical_track","grade","primary","usable",
        "regions","head_views","body_views","tail_views","attempts","provisional","support","detected_frames","any_positive",
        "missing","skips","recovered_regions")) for r in data['summary']}
assert all(len(data["events"][r["run"]])==int(r["saved"]) for r in data["summary"])
template=(out/'report.template.html').read_text(encoding="utf8")
(out/'index.html').write_text(template.replace('/*ROWS*/',json.dumps(data,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')),encoding="utf8")

