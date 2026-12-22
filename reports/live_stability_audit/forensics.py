"""Read-only local evidence inventory. Run from Thesis/sardinella-lemuru-ml."""
import csv, json, sqlite3, io, zipfile, itertools, hashlib
from pathlib import Path
from openpyxl import load_workbook
out=Path(__file__).resolve().parent
downloads=Path.home()/"Downloads"
root=Path.cwd()
def save(name,rows):
    with (out/name).open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
sources=[]
for path in sorted(downloads.glob("fish-research-dataset_20261219_22*.zip")):
    with zipfile.ZipFile(path) as archive:
        rows=list(csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig"))))
        sessions=json.loads(archive.read("provenance/sessions.json"))
        sources.append(dict(name=path.name,sha256=digest(path),observations=len(rows),
                            session_ids="|".join(x["session_id"] for x in sessions)))
        if rows:
            sid=sessions[0]["session_id"]
            ids=sorted(json.loads(archive.read(n))["track_id"] for n in archive.namelist() if n.endswith("recorded_ai_event.json"))
path=downloads/"sardinella_inspection_20261219_223212.xlsx"
wb=load_workbook(path,read_only=True,data_only=True)
values=list(wb["Fish Inspections"].values)[1:]
assert sorted(int(str(row[0]).split("#")[-1]) for row in values)==ids
assert any(str(value)==sid for row in wb["Session Configuration"].values for value in row)
sources.append(dict(name=path.name,sha256=digest(path),observations=len(values),session_ids=sid))
wb.close()
save("forensic_exports.csv",sources)
databases=[root/"data/consolidated/inspection_history.sqlite3", root/"results/inspection_history.sqlite3",
    downloads/"Tamban_Thesis_Main_Repository/Thesis/sardinella-lemuru-ml/results/inspection_history.sqlite3"]
runs=[]
inventory=[]
for path in databases:
    if not path.exists(): continue
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    summary=db.execute("SELECT COUNT(*) AS n,MAX(timestamp) AS latest FROM fish_inspections").fetchone()
    inventory.append(dict(database=str(path),observations=summary["n"],latest_event=summary["latest"]))
    if path==databases[0]:
        for row in db.execute("""SELECT session_id,started_at,ended_at,activity_status,active_seconds,
            tracker_backend,model1_path,model2_path,
            (SELECT COUNT(*) FROM fish_inspections f WHERE f.session_id=s.session_id) AS fish
            FROM inspection_sessions s WHERE started_at LIKE '2026-12-19%' OR s.session_id=? ORDER BY started_at""",(sid,)):
            runs.append(dict(row))
        events=[json.loads(r[0]) for r in db.execute("SELECT event_json FROM fish_inspections WHERE session_id=? ORDER BY track_id",(sid,))]
    db.close()
assert [e["track_id"] for e in events]==ids
save("forensic_sessions.csv",runs)
save("databases.csv",inventory)
table=[]
features=[]
for e in events:
    a=e["analysis"]
    m=a.get("fish_mask") or {}
    fusion=a.get("supporting_feature_fusion") or {}
    table.append(dict(track=e["track_id"],timestamp=e["timestamp"],bbox=e["bbox"],grade=e["quality"],
              detection=e["final_confidence"],observations=a.get("observation_count"),regions=a.get("observed_regions"),
              decision_ms=a["conveyor_timing"].get("first_detection_to_decision_ms"),processing_ms=e["processing_time_ms"],
              frame_ms=a["frame_performance"].get("total_processing_ms"),
              model1_ms=a["frame_performance"].get("model1_inference_ms"),
              model2_ms=a["performance"].get("model2_inference_ms"),backend=m.get("backend"),
              validated=m.get("measurement_validated"),reason=m.get("projection_rejection_reason"),
              mode=a.get("grading_evidence_mode"),native_pixels=a["mask_context"].get("native_pixels_processed")))
    for name,comp in fusion["components"].items():
        features.append(dict(track=e["track_id"],feature=name,**{k:comp.get(k) for k in
            ("calculation_status","measurement_reliable","configured_weight","effective_weight","applied_weight",
             "exclusion_reason","actual_weighted_contribution","calibration_enabled","calibration_failure_reasons")}))
save("forensic_fish.csv",table)
save("historical_feature_weights.csv",features)
def iou(a,b):
    area=lambda r:(r[2]-r[0])*(r[3]-r[1])
    i=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return i/(area(a)+area(b)-i)
save("overlaps.csv",[dict(first=a["track_id"],second=b["track_id"],iou=round(iou(a["bbox"],b["bbox"]),6))
                     for a,b in itertools.combinations(events,2)])
registry=json.loads(Path("models/MODEL_REGISTRY.json").read_text(encoding="utf8"))
models=[]
for row in registry["models"]:
    if row["id"] not in ("fish_parent_detector","yolo26_v3_seg","yolo26m_partdet","resnet50_maskrcnn_v3","efficientnet_maskrcnn_v3"):continue
    path=Path(row["path"]).resolve()
    checksum=digest(path)
    assert checksum==row["sha256"]
    models.append(dict(id=row["id"],path=str(path),sha256=checksum,registered_imgsz=row["input_size"],
                       architecture=row.get("architecture"),display=row.get("display_name")))
save("checkpoints.csv",models)
print(len(models),"registry hashes verified",len(events),"historical events",len(runs),"runs")

