"""Read-only export requests against the running V2 dashboard. No creation or reset."""
from pathlib import Path
from time import perf_counter
import json, urllib.request, urllib.error, io, csv, zipfile
from openpyxl import load_workbook

root = Path(__file__).resolve().parent
base = "http://127.0.0.1:8000/api/"
def get(route):
    with urllib.request.urlopen(base+route,timeout=15) as response:
        return json.load(response)
def post(route,payload):
    start=perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(base+route,data=json.dumps(payload).encode(),
                headers={"Content-Type":"application/json"}),timeout=150) as response:
            status,body=response.status,response.read()
    except urllib.error.HTTPError as exc:
        status,body=exc.code,exc.read()
    return status,body,round((perf_counter()-start)*1000,3)

session_data=get("export/sessions")
runs=session_data["items"]
with (root.parent/"live_stability_audit"/"forensic_exports.csv").open(encoding="utf8") as f:
    historical=next(r["session_ids"] for r in csv.DictReader(f) if r["session_ids"])
selected=next(r for r in runs if r["session_id"]==historical)
empty=next(r for r in runs if r["event_count"]==0 and r["ended_at"])
rows=get("history?session_id="+historical)["items"]
assert len(rows)==selected["event_count"]==3
numbers={r["track_id"]:r["fish_number"] for r in rows}
assert sorted(numbers.values())==list(range(1,len(rows)+1))
assert all(r["fish_label"]==f"Fish #{r['fish_number']}" for r in rows)
for track,number in numbers.items():
    found=get("history?session_id="+historical+"&search=Fish%20%23"+str(number))["items"]
    assert [r["track_id"] for r in found]==[track]
print("Session numbers verified",numbers)
results=[]
for mode in ("csv","xlsx","summary","full"):
    data={"fields":["fish_id","physical_id","grade","model2_sha256"],"format":mode} if mode in ("csv","xlsx") else {"detail":mode}
    route="export" if "format" in data else "export/research"
    for scope in ("empty","historical","current","latest_completed"):
        if scope=="current" and session_data["current_session_id"]: continue
        if scope=="latest_completed" and session_data["latest_completed_id"]!=empty["session_id"]: continue
        key={"empty":empty["session_id"],"historical":historical}.get(scope)
        payload={**data,**({"session_id":key} if key else {"range":"current_session" if scope=="current" else scope})}
        for _ in range(3 if scope=="historical" else 1):
            status,body,ms=post(route,payload)
            count=0
            if scope=="historical":
                assert status==200,(mode,status,body[:200])
                if mode=="csv":
                    records=list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
                    assert {int(row["Persistent Track ID"]) for row in records}=={r["track_id"] for r in rows}
                    assert all(row["Model 2 SHA-256"] for row in records)
                    assert all(row["Fish ID"]==f"Fish #{numbers[int(row['Persistent Track ID'])]}" for row in records)
                elif mode=="xlsx":
                    book=load_workbook(io.BytesIO(body),read_only=True,data_only=True)
                    records=list(book["Fish Inspections"].values)[1:]
                    assert {int(row[1]) for row in records}=={r["track_id"] for r in rows}
                    assert all(row[0]==f"Fish #{numbers[int(row[1])]}" for row in records)
                    book.close()
                else:
                    with zipfile.ZipFile(io.BytesIO(body)) as archive:
                        records=list(csv.DictReader(io.StringIO(archive.read("summary/fish.csv").decode("utf-8-sig"))))
                        assert {r["session_id"] for r in records}=={historical}
                        assert {int(r["track_id"]):int(r["fish_number"]) for r in records}==numbers
                        assert {int(r["track_id"]) for r in records}=={r["track_id"] for r in rows}
                count=len(records)
                assert count==len(rows)
            else:
                assert status==422,(mode,scope,status,body[:120])
            results.append([mode,scope,key or "",count,status,ms,len(body)])
    print(mode,"ok",flush=True)
with (root/"exports.csv").open("w",newline="") as handle:
    writer=csv.writer(handle)
    writer.writerow(["format","scope","session_id","fish","http","ms","bytes"])
    writer.writerows(results)

