"""Verify the local V2 process, model inventory, dashboard and diagnostic response without starting capture."""
import csv, hashlib, json, psutil, urllib.request
from datetime import datetime, timezone
from pathlib import Path

report = Path(__file__).resolve().parent
root = Path.cwd().resolve()
server = "http://127.0.0.1:8000/"
def get(route):
    with urllib.request.urlopen(server + route, timeout=20) as response:
        return json.load(response)

listeners = {row.pid for row in psutil.net_connections("tcp")
             if row.status == 'LISTEN' and row.laddr.port == 8000 and row.laddr.ip == "127.0.0.1"}
pid, = listeners
proc = psutil.Process(pid)
assert Path(proc.cwd()).samefile(root) and proc.cmdline()[1:] == ["-m", "src.api"]
env = proc.environ()
assert not env.get("FISH_INSPECTION_DB_PATH")
db = root / "data/consolidated/inspection_history.sqlite3"
assert db.is_file()
live = get("api/status/live")
models = get("api/models")
debug = get("api/debug/live.json")
assert live["tracker_backend"] == debug["tracker"] == "ByteTrack" and not live["tracker_warning"]
assert debug["session_id"] == live["durable_session"]["session_id"]
with urllib.request.urlopen(server, timeout=10) as page:
    html = page.read().decode()
assert all('id="'+name+'-button"' in html for name in ("start", "stop", "reset"))
assert 'app.js?v=live-7' in html
data = {key:live[key] for key in ("active_model1_id","active_model1_name","active_model2_id","active_model2_name",
        "tracker_backend","tracker_warning","inspection_status","camera_status","model_status","segmenter_status",
        "session_version","durable_session")}
data.update(server_pid=pid,database=str(db),root=str(root),python=proc.exe(),ui=True,
            verified_at=datetime.now(timezone.utc).isoformat(),annotation_autotrain_paused=env.get("FISH_PAUSE_ANNOTATION_AUTOTRAIN")=="1")
with (report.parent/"live_stability_audit"/"checkpoints.csv").open(encoding="utf8") as f:
    checkpoints = {row["id"]:row for row in csv.DictReader(f)}
for i, role in enumerate(("detector", "quality"), 1):
    key = f"active_model{i}_id"
    selected = f"selected_model{i}_id"
    assert live[key] == models[key] == models[selected] == live[selected]
    info = live["model_info"][role]
    item = checkpoints[live[key]]
    with Path(item["path"]).open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    assert sha == info["checkpoint_sha256_full"] == debug["models"][role]["checkpoint_sha256_full"] == item["sha256"]
    assert info["is_loaded"] and info["status"] == "ready" and info["device"] == "cuda:0"
    assert info["image_size"] == int(item["registered_imgsz"])
    data[role] = {k:info[k] for k in ("device", "image_size", "class_names", "supports_masks", "checkpoint_sha256_full")}
    data[role]["path"] = item["path"]
    data[role]["fp16_enabled"] = info.get("diagnostics", {}).get("fp16_enabled")
data["selection"] = {k:v for k,v in models.items() if k != "models"}
(report/"served_runtime.json").write_text(json.dumps(data,indent=2),encoding="utf8")
mem = proc.memory_info()
with (report/"backend_memory.csv").open("a",newline="") as f:
    writer = csv.writer(f)
    if not f.tell():
        writer.writerow(["utc","pid","rss_mib","private_mib","system_memory_percent"])
    writer.writerow([data["verified_at"],pid,round(mem.rss/2**20,2),round(mem.private/2**20,2),psutil.virtual_memory().percent])
print("Verified",pid,live["tracker_backend"],live["active_model1_id"],live["active_model2_id"],live["inspection_status"])
