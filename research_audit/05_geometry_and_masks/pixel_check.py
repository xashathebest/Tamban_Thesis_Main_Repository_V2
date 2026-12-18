"""Independent check from the PNGs and original image, without any grading code."""
import csv
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile
import cv2
import numpy as np

folder = Path(__file__).resolve().parent
exports = json.loads((folder.parent/"01_baseline/archives.json").read_text())
with (folder/"masks.csv").open() as f:
    expected = list(csv.DictReader(f))
rows, digests = [], {}
for info in exports:
    with ZipFile((Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/"Downloads")/info["archive"]) as z:
        def decode(key, mode):
            return cv2.imdecode(np.frombuffer(z.read(key),np.uint8), mode)
        source, = [k for k in z.namelist() if k.startswith("images/original/")]
        bgr = decode(source, cv2.IMREAD_COLOR)
        counts = np.zeros(bgr.shape[:2],np.uint8)
        masks = []
        for member in z.namelist():
            if member.endswith("/exclusive_feature_sample.png"):
                mask = decode(member, cv2.IMREAD_GRAYSCALE) > 0
                counts += mask
                masks.append(mask)
        assert len(masks)==len(expected)
        for mask in masks:
            n = int(mask.sum())
            # Counts uniquely identify the four samples in this diagnostic pair.
            match, = [r for r in expected if int(r["owned_pixels"])==n]
            fish = match["fish"]
            digest = hashlib.sha256(mask.tobytes()).hexdigest()
            assert digests.setdefault(fish,digest)==digest
            overlap = int((counts[mask]>1).sum())
            brightness = float(bgr[mask].max(axis=1).mean()*100/255)
            assert overlap == 0 and abs(brightness-float(match["brightness_pct"])) < 1e-7
            rows.append(dict(profile=info["profile"],fish=fish,n=n,shared_pixels=overlap,
                             brightness_pct=brightness,binary_mask_sha256=digest))
with (folder/"pixel_check.csv").open("w",newline="") as f:
    out = csv.DictWriter(f, fieldnames=list(rows[0]))
    out.writeheader()
    out.writerows(rows)
print("Verified", len(rows), "mask observations, paired hashes, disjoint pixels and HSV V means")
