"""Run from the application directory. No file writes to the image archives."""
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import json
import subprocess
import sys
import types

import cv2
import numpy as np

sys.path[:0] = [str(Path.cwd()), str(Path("tests").resolve())]
from src.features.fish_surface import analyze_owned_surface
from test_crack_structure import pattern

folder = Path(__file__).resolve().parent
revision = "573facc2a21bae2042858f0a2d52188872f0b94d"
baseline = types.ModuleType("original_surface")
code = subprocess.check_output(["git", "show", f"{revision}:./src/features/fish_surface.py"])
exec(compile(code, "original_surface", "exec"), baseline.__dict__)


def detect(image, mask):
    for detector in (baseline.analyze_owned_surface, analyze_owned_surface):
        result = detector(image, mask, metadata={"parent_track_id": 1})
        pixels = result["overlay_mask"] != 0
        assert not np.any(pixels & ~mask)
        assert result["confirmed_count"] == 0 and not result["used_for_grading"]
        yield pixels, result


def patterns():
    for kind in ("shadow", "ring", "split", "uniform"):
        for angle in (0, 15, 25, 45, 65, 90):
            for contrast in (45, 100):
                image, mask, truth = pattern(kind, angle, contrast)
                yield kind, image, mask, truth


def bodies():
    # Sample one large annotated body per image. Polygon annotations establish
    # the test surface only. They say nothing about cracks in the photograph.
    with ZipFile("../../Fish_Annotations_Cleaned.zip") as archive:
        data = json.loads(archive.read("clean_segmentation.json"))
        body_ids = {c["id"] for c in data["categories"] if c["name"].endswith("_Body")}
        for image in data["images"][::14]:
            regions = [r for r in data["annotations"] if r["image_id"] == image["id"]
                       and r["category_id"] in body_ids and r["segmentation"]]
            if not regions:
                continue
            rgb = cv2.imdecode(np.frombuffer(archive.read(image["file_name"]), np.uint8), cv2.IMREAD_COLOR)
            owner = np.zeros(rgb.shape[:2], np.uint8)
            biggest = max(regions, key=lambda r: r["area"])
            for row in [biggest] + [r for r in regions if r is not biggest]:
                parts = [np.rint(np.asarray(poly).reshape(-1, 2)).astype(np.int32) for poly in row["segmentation"]]
                cv2.fillPoly(owner, parts, int(row is biggest))
            x, y, w, h = cv2.boundingRect(owner)
            if min(w,h) < 64:
                continue
            # A native crop centered on a deeply interior body pixel.
            distances = cv2.distanceTransform(np.pad(owner[y:y+h, x:x+w], 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
            _, radius, _, (cx, cy) = cv2.minMaxLoc(distances)
            if radius < 45:
                continue
            x0, y0 = x+cx, y+cy
            region = np.s_[max(0,y0-120):y0+120, max(0,x0-120):x0+120]
            mask = owner[region].astype(bool)
            patch = rgb[region][..., ::-1].copy()
            v, u = np.indices(mask.shape)
            v -= min(y0,120)
            u -= min(x0,120)
            radius = min(92, .9*radius)
            split = (np.abs(u) <= radius) & (np.abs(v) <= 5-4*np.abs(u)/radius)
            assert np.all(mask[split])
            yield image["id"], patch, mask, split, v


def metrics(pixels, truth):
    return dict(coverage=round(int(np.count_nonzero(pixels & truth))/max(1, int(truth.sum())), 4),
                extras=int(np.count_nonzero(pixels & ~truth)))


def evaluate():
    cv2.setNumThreads(1)
    scores = {}
    for kind, image, mask, truth in patterns():
        rows = scores.setdefault(kind, Counter())
        rows["cases"] += 1
        for arm, (pixels, result) in zip(("before", "after"), detect(image, mask)):
            rows[arm+"_any_overlay"] += int(pixels.any())
            rows[arm+"_coverage90"] += int(metrics(pixels, truth)["coverage"] >= .9)
            if arm == "after":
                rows["split_shape"] += int(result["structure_counts"]["split_like"] > 0)
                rows["uniform_shape"] += int(result["structure_counts"]["line_only"] > 0)
    real = []
    for image_id, patch, mask, split, v in bodies():
        # Controlled in-memory perturbations on the same texture. Original
        # surface damage remains unknown. None of these images are saved.
        simulated = patch.copy()
        simulated[split] = (simulated[split]*.12).astype(np.uint8)
        shadow = np.rint(patch*(1-.65*np.exp(-.5*(v/5)**2))[..., None]).astype(np.uint8)
        row = {"image_id":image_id}
        for name, image in (("original",patch), ("simulated",simulated), ("shadow",shadow)):
            for arm, (pixels, result) in zip(("before","after"),detect(image,mask)):
                row[name+"_"+arm] = dict(**metrics(pixels,split),
                    candidates=len(result["locations"]), omitted=result["candidates_omitted"],
                    shapes=result.get("structure_counts"))
        real.append(row)
    summary = {}
    for arm in ("before","after"):
        for name in ("original","simulated","shadow"):
            rows = [item[name+"_"+arm] for item in real]
            summary[name+"_"+arm] = dict(patches=len(rows), cases_covering_half=int(sum(r["coverage"]>=.5 for r in rows)),
                median_overlap=float(np.median([r["coverage"]for r in rows])), candidate_limit_hit=sum(r["omitted"]>0 for r in rows),
                split_like=sum(bool((r["shapes"] or {}).get("split_like"))for r in rows) if arm=="after" else None)
    return dict(baseline=revision, generated=scores, textured=summary, cases=real)


if __name__=="__main__":
    result=evaluate()
    (folder/"validation.json").write_text(json.dumps(result,indent=2,default=lambda n:n.item()))
    print(json.dumps({k:v for k,v in result.items() if k!="cases"}, indent=1,default=lambda n:n.item()))
