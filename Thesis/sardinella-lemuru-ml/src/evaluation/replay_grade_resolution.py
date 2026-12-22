"""Replay recorded still-image fusion inputs without treating predictions as labels."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from src.inference.final_verdict import finalize_observation
from src.inference.decision_audit import decision_audit
from src.inference.grading_engine import load_grading_config
from src.inference.grading_policy import LARGE_CRACK_RULE
from src.inference.supporting_feature_fusion import apply_supporting_fusion, load_supporting_fusion_config
from src.inference.yolo_quality_model import FishQualityObservation


def expand(archive, item):
    if isinstance(item, list):
        return [expand(archive, value) for value in item]
    if not isinstance(item, dict):
        return item
    if "$tamban_ref" in item:
        data = archive.read(item["$tamban_ref"])
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Recorded evidence hash mismatch")
        return expand(archive, json.loads(data))
    return {k: expand(archive, v) for k, v in item.items()}


def replay(event, config, policy):
    a = dict(event["analysis"])
    old = a.pop("supporting_feature_fusion")
    before = a["final_grade"]
    original = old["original_grade"]
    latest = a["frame_quality"]["latest"]
    source = {**latest["source_context"], "frame_id": latest["frame_id"],
              "model2_checkpoint_sha256": latest.get("fusion_checkpoint_sha256")}
    scores = old["original_model2_scores"]
    if (old.get("configuration", {}).get("policy_id") != config.policy_id
            or a["grading_config"]["part_weights"] != {r: policy.weight(r) for r in ("Head", "Body", "Tail")}):
        raise ValueError("Replay requires matching policies")
    if a.get("grading_evidence_mode") == LARGE_CRACK_RULE:
        a.update(override=None, reason_codes=["GR_CONFIDENT"], verdict_reason_code="GR_CONFIDENT")
    elif before != original:
        raise ValueError("Cannot reconstruct pre-override evidence for this decision")
    a.update(weighted_scores=scores, final_grade=original, ai_final_grade=original)
    observation = FishQualityObservation(a["fish_id"], None if original == "Ungraded" else original,
                                         old.get("original_support"), (), scores, a)
    result = apply_supporting_fusion(observation, {}, {}, config, policy, source_context=source)
    result = finalize_observation(result, policy, source=source)
    audit = decision_audit(result.analysis)
    return dict(fish=a["fish_id"], before=before, after=result.quality or "Ungraded",
                method=audit["decision_method"], model_support=scores,
                candidate_support=audit["candidate_support"], crack_size_met=audit["crack_size_met"],
                crack_verified=audit["crack_verified"], recommendation=audit["review_recommendation"],
                gate=audit["gate"])


def replay_archive(path):
    config = load_supporting_fusion_config()
    policy = load_grading_config().to_policy()
    with ZipFile(path) as archive:
        return [replay(expand(archive, json.loads(archive.read(name))), config, policy)
                for name in archive.namelist() if name.endswith("/recorded_ai_event.json")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay_archive(args.archive), indent=2, allow_nan=False))
