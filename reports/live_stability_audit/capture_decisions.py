"""Copy decision metadata only from an in-flight replay database before its temporary folder closes."""
import sys,sqlite3,csv,json
from pathlib import Path
out=Path(__file__).resolve().parent
path=Path(sys.argv[1]).resolve()
assert path.name=="paced.sqlite3"
db=sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)
data=[json.loads(x[0]) for x in db.execute("SELECT event_json FROM fish_inspections ORDER BY timestamp")]
db.close()
assert data
with (out/"replay_decision_sample.csv").open("w",encoding="utf8",newline="") as f:
    writer=csv.writer(f)
    fields=["primary","secondary","provisional_grade","provisional_score","second_grade","second_support",
            "grade_margin","observed_regions","missing_required_regions","model2_observations","coverage",
            "association","track_seconds","conveyor_timing","failed_gates","gate_details","features"]
    writer.writerow(["operator_number","persistent_id","quality"]+fields)
    for event in data:
        audit=event["analysis"]["inspection_audit"]
        values=[audit.get(k) for k in fields]
        writer.writerow([event["fish_number"],event["track_id"],event.get("quality") or "Ungraded"]+
                        [json.dumps(v) if isinstance(v,(list,dict)) else v for v in values])
print(len(data),"in-flight audit records")
