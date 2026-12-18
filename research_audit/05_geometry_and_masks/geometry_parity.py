"""Compare the original scalar normal traversal with the batched implementation."""
from pathlib import Path
from zipfile import ZipFile
import json
import subprocess
import sys
import cv2
import numpy as np

AUDIT = Path(__file__).resolve().parents[1]
PROJECT = AUDIT.parent/"Thesis"/"sardinella-lemuru-ml"
sys.path.insert(0, str(PROJECT))
from src.inference.whole_fish_measurements import silhouette_geometry

base = "ceff90b48c017d5ae71323444b26b67342b35d9f"
old = {}
exec(subprocess.check_output(["git","show",base+":Thesis/sardinella-lemuru-ml/src/inference/whole_fish_measurements.py"],cwd=PROJECT), old)
cv2.setNumThreads(1)
counts = {"saved_samples":0, "generated":0, "resolved":0, "withheld":0}


def compare(mask, name):
    x,y,w,h = cv2.boundingRect(mask)
    native = np.pad(mask[y:y+h,x:x+w]>0,2)
    before = old["silhouette_geometry"](native)
    after = silhouette_geometry(native)
    assert before[0] == after[0] and before[3] == after[3], (name, "validity")
    assert before[1] == after[1], (name, "measurements")
    if before[0]:
        assert before[2]["width_profile"]["widths_px"] == after[2]["width_profile"]["widths_px"]
        for key in ("width_axis", "centerline"):
            np.testing.assert_allclose(before[2][key], after[2][key], atol=1e-9, rtol=0)
    counts["resolved" if after[0] else "withheld"] += 1


source = json.loads((AUDIT/"01_baseline/archives.json").read_text())[0]
with ZipFile(Path.home()/"Downloads"/source["archive"]) as z:
    for member in z.namelist():
        if member.endswith("/exclusive_feature_sample.png"):
            mask=cv2.imdecode(np.frombuffer(z.read(member),np.uint8),cv2.IMREAD_GRAYSCALE)
            compare(mask, member)
            counts["saved_samples"] += 1
assert counts["saved_samples"] == 4
rng = np.random.default_rng(49816)
for n in range(60):
    m = np.zeros((310,340), np.uint8)
    a, b = rng.integers(65,139), rng.integers(14,50)
    angle = float(rng.uniform(-90,90))
    cv2.ellipse(m,(170,155),(int(a),int(b)),angle,0,360,255,-1)
    if n%3==0:
        cv2.circle(m,(170,145),6,0,-1)
    if n%4==0:
        m[:,190:193]=0
    compare(m,n)
    counts["generated"] += 1
print(json.dumps({"baseline_commit":base,"checks":"status, reason, raw record, widths and axes",**counts},indent=2))
