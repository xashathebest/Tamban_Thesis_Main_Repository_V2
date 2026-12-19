"""Exercise real local camera processing and video decoding on repeated archive pixels."""
import json, os, sys, tempfile, time
from pathlib import Path

import cv2
import numpy as np
import torch

from replay import OUT, inputs
sys.path.insert(0, str(OUT.parent / "13_fusion"))
import live_replay


def main():
    cv2.setNumThreads(1)
    torch.set_num_threads(6)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(tmp) / "isolated.db")
        from src.api import app
        from src.api.export import inspection_row
        from src.api.image_analysis import VideoUploadAnalyzer
        assert app.model.load() and app.quality_model.load()
        data = inputs()
        label, image, archive = next(data)
        suffix = Path(archive.filename).stem.removeprefix("fish-research-dataset_")
        if "--video-only" not in sys.argv:
            live = live_replay.replay(app, suffix, tmp)
            live["effective_fps"] = len(live["frames"])/sum(r["seconds"] for r in live["frames"])
            live["scope"] = "Repeated still, corner pixel varied, simulated SAM scheduling clock"
            (OUT/"live.json").write_text(json.dumps(live, indent=2, allow_nan=False))
        # Lossless identical frames exercise decoding, assignment and session counting.
        frame = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
        path = Path(tmp)/"frames.avi"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"FFV1"), 10, frame.shape[1::-1])
        assert writer.isOpened()
        for _ in range(2):
            writer.write(frame)
        writer.release()
        app.model.reset_tracker()
        app.quality_model.reset_tracks()
        started = time.perf_counter()
        result = VideoUploadAnalyzer(app.image_analyzer).analyze(path, lambda *args: None, analysis_profile="quick")
        video = dict(seconds=time.perf_counter()-started, source=label, counts=result["quality_counters"],
                     scope="Two FFV1 repeats of one frame without motion", fish=[])
        for f in result["fish"]:
            a = f["analysis"]
            row = inspection_row(f)
            assert row["grade"] == f["quality"] == a["decision_audit"]["final_grade"]
            assert a["inspection_source"]["video_track_id"] == f["id"]
            assert a["video_tracking"]["matched_sample_count"] == 2
            video["fish"].append(dict(track=f["id"], grade=f["quality"], provisional=a.get("provisional_grade"),
                                      support=a.get("provisional_score"), tracking=a["video_tracking"]))
        assert len(video["fish"]) == len(set(r["track"] for r in video["fish"])) > 0
        (OUT/"video.json").write_text(json.dumps(video, indent=2, allow_nan=False))
        print(video["seconds"],video["counts"])
        reference = next(r for r in json.loads((OUT/"after.json").read_text())
                         if r["label"] == label and r["mode"] == "quick")
        # Box agreement is only appropriate for lossless repeats of identical pixels.
        assert len(reference["fish"]) == len(result["fish"])
        for f in result["fish"]:
            match, = [r for r in reference["fish"] if np.allclose(r["bbox"],f["bbox"],atol=.01,rtol=0.)]
            assert (f["quality"],f["analysis"]["verdict_reason_code"]) == (match["grade"],match["verdict_reason_code"])


if __name__ == "__main__":
    main()
