"""Re-evaluate interacting evidence on identical pre-fusion observations, outside timing runs."""
import csv
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Thesis/sardinella-lemuru-ml"))


def run():
    from src.api import app as api
    from src.inference.supporting_feature_fusion import apply_supporting_fusion
    from src.inference.anatomical_resolution import apply_physical_rejection
    assert api.model.load() and api.quality_model.load()
    model = api.quality_model
    config = model._grading_engine.supporting_fusion_config
    policy = model._grading_engine.config.to_policy()
    saved = {}
    original = model._fuse_supporting_evidence

    def capture(observation, damage, metadata, source, *, stabilize):
        assert not stabilize
        saved[observation.track_id] = deepcopy((observation, damage, metadata, source))
        return original(observation, damage, metadata, source, stabilize=stabilize)

    model._fuse_supporting_evidence = capture
    archive = json.loads((HERE.parent/"01_baseline/archives.json").read_text())[0]
    with ZipFile(Path.home()/"Downloads"/archive["archive"]) as z:
        member, = [n for n in z.namelist() if n.startswith("images/original/")]
        frame = cv2.imdecode(np.frombuffer(z.read(member), np.uint8), cv2.IMREAD_COLOR)
    cv2.setNumThreads(1)
    try:
        result = api.image_analyzer.analyze(frame, analysis_profile="quick",
                                            segmentation_backend="mobilesam_experimental")
    finally:
        model._fuse_supporting_evidence = original
    rows = []
    assert len(saved) == len(result["fish"]) == 4
    for fish in result["fish"]:
        variants = {"anatomy": replace(config, mode="baseline", comparison_features=()),
                    **{name: replace(config, comparison_features=(name,)) for name in ("size","color","texture","crack")},
                    "existing": config, "validated_only_sensitivity": replace(config, mode="validated")}
        for name, selected in variants.items():
            obs, damage, metadata, source = deepcopy(saved[fish["id"]])
            fused = apply_supporting_fusion(obs, damage, metadata, selected, policy, source_context=source)
            final = apply_physical_rejection(fused, policy, source=source)
            report = final.analysis["supporting_feature_fusion"]
            if name == "existing":
                assert final.quality == fish["quality"] and final.quality_confidence == fish["quality_confidence"]
            rows.append(dict(fish=fish["id"], variant=name, grade=final.quality or "Ungraded",
                             support=final.quality_confidence, reasons="|".join(final.analysis["reason_codes"]),
                             fusion_reason=report.get("reason"),
                             **{k: v["applied_weight"] for k,v in report["components"].items()}))
    with (HERE/"policy_replay.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "policy evaluations. Production decisions reproduced.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["FISH_INSPECTION_DB_PATH"] = str(Path(temp)/"inspection.db")
        run()
