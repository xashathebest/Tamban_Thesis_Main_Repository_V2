"""Hash the QA artifacts and relevant application files after the final checks."""
from pathlib import Path
import csv
import hashlib
from urllib.parse import unquote
import re

out = Path(__file__).resolve().parent
root = out.parents[1]
app = root / "Thesis/sardinella-lemuru-ml"
prior = out.parent / "11_head_anatomy"
for href in re.findall(r"\]\(([^)]+)\)", (out / "README.md").read_text(encoding="utf8")):
    if href != "sha256.csv":
        assert (out / unquote(href)).is_file(), href
files = [p for p in out.iterdir() if p.is_file() and p.name != "sha256.csv"]
files += [prior / name for name in ["anatomy_shadow.pt", "conversion.json", "segmentation.json", "test.parts.csv",
                                   "train.anatomy.coco.json", "val.anatomy.coco.json", "test.anatomy.coco.json"]]
files += [app / name for name in ["frontend/app.js", "tests/test_head_safety_qa.py", "src/api/export.py"]]
files += [app / "src/inference" / f"{mod}.py" for mod in [
    "anatomy_segmenter", "anatomical_verification", "endpoint_crop", "endpoint_review", "head_state", "head_integrity",
    "head_endpoint_ownership", "inspection_policy", "inspection_evidence", "whole_fish_normalization",
    "model2_crop_recovery", "yolo_quality_model", "yolo_fish_detector", "grading_engine"]]
with (out / "sha256.csv").open("w", encoding="utf8", newline="") as fd:
    writer = csv.writer(fd)
    writer.writerow(["repository_path", "sha256"])
    for path in sorted(files):
        with path.open("rb") as src:
            digest = hashlib.file_digest(src, "sha256").hexdigest()
        writer.writerow([path.relative_to(root).as_posix(), digest])
print(f"Checked report links and recorded {len(files)} file hashes")
