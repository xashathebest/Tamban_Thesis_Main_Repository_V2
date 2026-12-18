"""Exercise the actual photo API and CSV projection in temporary stores."""
import os, sys, json, hashlib, tempfile, zipfile
from time import perf_counter
from types import SimpleNamespace
from pathlib import Path

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
prior = out.parent/"11_head_anatomy"
checkpoint = prior/"anatomy_shadow.pt"
assert hashlib.sha256(checkpoint.read_bytes()).hexdigest()==json.loads((prior/"segmentation.json").read_bytes())["checkpoint_sha256"]


def load_source(pattern):
    path=next((Path.home()/"Downloads").glob(f"fish-research-dataset_{pattern}*.zip"))
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        image=z.read(next(k for k in z.namelist() if k.startswith("images/original/")))
    archived=json.loads((prior/f"{pattern}.json").read_bytes())
    assert archived["image_sha256"]==hashlib.sha256(image).hexdigest()
    return image, archived["archived"]


def analyze(client, pattern, image, mode, shadow, token=None, variant="original"):
    from src.api.export import inspection_row
    env="FISH_ANATOMY_SHADOW_CHECKPOINT"
    if shadow=="disabled":
        os.environ.pop(env,None)
    else:
        os.environ[env]=str(checkpoint if shadow=="measured" else out/"deliberately_missing.pt")
    headers={"X-Filename":"replay.jpg","X-Analysis-Profile":mode}
    if token:
        headers["X-Inspection-Token"]=token
    started=perf_counter()
    response=client.post("/api/analyze-image",content=image,headers=headers)
    response.raise_for_status()
    elapsed=perf_counter()-started
    data=response.json()
    compact=[]
    panels=[]
    for f in data["fish"]:
        a=f["analysis"]
        h=a["head_integrity"]
        v=a["anatomical_verification"]
        state=h["state"]
        code=a["verdict_reason_code"]
        assert state==v["parts"]["Head"]["state"]
        presence=(a.get("supporting_feature_fusion") or {}).get("anatomical_presence",{}).get("Head")
        if presence:
            assert presence["physically_present"] == (state=="PRESENT")
            assert presence["physically_absent"] == (state=="CONFIRMED_ABSENT")
        row=inspection_row(f)
        assert row["head_anatomical_state"]==state
        assert row["verdict_reason_code"]==code and row["verdict_reason"]==a["verdict_reason_text"]
        assert row["grade"]==f["quality"]==a["final_grade"]
        assert (state=="CONFIRMED_ABSENT") == (code=="RJ_CONFIRMED_HEAD_ABSENCE")
        if state=="CONFIRMED_ABSENT":
            assert v["automatic_rejection"] and not h["failed_rejection_gates"] and f["quality"]=="Rejected"
            assert not any(p["region"]=="Head" for p in f["parts"])
            assert a["final_support"] is None and f["quality_confidence"] is None
            assert not row["needs_review_reason"]
            assert h["endpoint_review"]["native_mask_matches"]
        retry=a.get("quality_inference",{}).get("association",{}).get("crop_recovery",{})
        verifier=retry.get("anatomy_verifier")
        if retry.get("orientation_normalized"):
            assert verifier["status"]==shadow and verifier["used_for_grading"] is False
        compact.append(dict(id=f["id"],grade=f["quality"],reason=code,state=state,support=a.get("final_support"),
                            decision=h.get("decision_reason"),gates=[g["reason"] for g in h["failed_rejection_gates"]],
                            retry=retry.get("status"),shadow=(verifier or {}).get("status"),bbox=f["bbox"],
                            parts=[p["region"] for p in f["parts"]]))
        if variant=="original" and mode=="quick" and shadow=="measured":
            keys=("head_integrity","anatomical_verification","verdict_status","verdict_reason_code","verdict_reason_text")
            panels.append(dict(id=f["id"],bbox=f["bbox"],analysis={k:a[k] for k in keys}))
    if panels:
        (out/f"{pattern}_panels.json").write_text(json.dumps(panels))
    assert compact
    runs.append(dict(archive=pattern, variant=variant, mode=mode, extension=bool(token),shadow=shadow,seconds=elapsed,fish=compact))

    print(pattern,variant,mode,shadow,round(elapsed,2),[r["state"] for r in compact],flush=True)
    return [{k:v for k,v in row.items() if k!="shadow"} for row in compact],data.get("inspection_token")


with tempfile.TemporaryDirectory() as d:
    os.environ["FISH_INSPECTION_DB_PATH"]=str(Path(d)/"temp.db")
    from fastapi.testclient import TestClient
    import cv2, torch, numpy as np
    from src.api import app as api
    from src.api.learning_store import LearningStore
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    store=LearningStore(Path(d)/"record.db",Path(d)/"media")
    api.get_learning_store=lambda:store
    api.inspection_database=SimpleNamespace(path=store.path)
    assert api.model.load() and api.quality_model.load()
    client=TestClient(api.app)
    runs=[]
    for pattern in ["20261218_035717","20261217_071233"]:
        image, archived=load_source(pattern)
        reference,token=analyze(client,pattern,image,"quick","measured")
        assert token and [(r["id"],r["grade"]) for r in reference]==[(r["id"],r["grade"]) for r in archived]
        for mode,setting,key in [("full","measured",token),("full","measured",None),("quick","disabled",None),("quick","unavailable",None)]:
            rows,_=analyze(client,pattern,image,mode,setting,key)
            assert rows==reference, (rows,reference)
    for pattern in ["20261218_035717","20261217_071233"]:
        image,_=load_source(pattern)
        source=cv2.imdecode(np.frombuffer(image,dtype=np.uint8),1)
        for name,view in [("horizontal_flip",cv2.flip(source,1)),("quarter_turn",cv2.rotate(source,cv2.ROTATE_90_CLOCKWISE))]:
            analyze(client,pattern,cv2.imencode(".png",view)[1].tobytes(),"quick","measured",variant=name)
    (out/"replay_results.json").write_text(json.dumps(runs,indent=2))
    print("Replay QA complete",len(runs))
