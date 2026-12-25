"""Run the local test photo set through the upload API in an isolated CPU process."""
from collections import Counter
import csv
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path[:0] = [str(Path.cwd()), str(Path("tests").resolve())]


def inspect(folder):
    os.environ.update(FISH_INSPECTION_DB_PATH=str(folder/"history.sqlite3"),
        FISH_ANNOTATION_ROOT=str(folder/"annotations"), FISH_DETECTOR_DEVICE="cpu",
        FISH_QUALITY_DEVICE="cpu", MOBILESAM_DEVICE="cpu", SEGMENTATION_BACKEND="mobilesam_experimental",
        FISH_STRICT_MODEL_INTEGRITY="1", CUDA_VISIBLE_DEVICES="", YOLO_CONFIG_DIR=str(folder),
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    import cv2
    import torch
    from fastapi.testclient import TestClient
    from verify_crack_runtime import check_surface
    torch.set_num_threads(1)
    cv2.setNumThreads(1)
    csv.field_size_limit(16*1024*1024)
    app = importlib.import_module("src.api.app")
    assert app.model.load() and app.quality_model.model is not None
    client = TestClient(app.app)
    records = []
    counts = Counter()
    try:
        images = sorted(Path("Dried Fish Quality Grading.v7i.coco-segmentation/test").glob("*.jpg"))
        for image in images:
            data = image.read_bytes()
            response = client.post("/api/analyze-image", content=data, headers={"x-filename":image.name})
            assert response.status_code == 200, response.text[:300]
            fish = response.json()["fish"]
            summary = dict(image=image.name, sha256=hashlib.sha256(data).hexdigest(), detections=len(fish),
                           results=[], unavailable=[])
            counts["photos"] += 1
            counts["detections"] += len(fish)
            for item in fish:
                analysis = item["analysis"]
                damage = analysis.get("surface_damage") or {}
                if not damage.get("calculated"):
                    assert not damage.get("locations")
                    detail = dict(fish_id=item["id"], status=damage.get("status","not_measured"),
                                  reason=damage.get("reason"), verdict=analysis.get("verdict_reason_code"),
                                  inspection=analysis.get("inspection_evidence",{}).get("crack",{}).get("status"))
                    summary["unavailable"].append(detail)
                    if not damage:
                        assert detail["verdict"] == "MODEL1_DIRECT_REJECTION", detail
                        counts["direct_rejection_without_surface"] += 1
                    else:
                        counts["surface_unavailable"] += 1
                    continue
                row = check_surface(item)
                summary["results"].append(row)
                counts[row["opening_status"]] += 1
                counts["patches"] += len(row["large_body_patches"])
                counts["near_margin"] += sum(c["near_body_margin"] for c in row["large_body_patches"])
            records.append(summary)
            print(image.name, len(fish), flush=True)
    finally:
        client.close()
    assert records and not torch.cuda.is_initialized()
    print(counts)
    Path(__file__).with_suffix(".json").write_text(json.dumps(dict(counts=counts, records=records), indent=2))


if __name__ == "__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        inspect(Path(temp))
