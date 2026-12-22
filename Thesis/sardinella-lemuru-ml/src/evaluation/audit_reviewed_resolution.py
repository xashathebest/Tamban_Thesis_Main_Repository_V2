"""Read-only review cohort replay. Never promote a fitted artifact or change a split."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from src.evaluation.collect_whole_fish_references import collect_learning
from src.evaluation.build_whole_fish_calibration import build
from src.inference.grading_policy import FishGradingInput, grade_fish


def summarize(rows, policy):
    """Weight comparisons use the same observed regions with no feature adjustments."""
    def metrics(pairs):
        return dict(count=len(pairs), correct=sum(g == p for g,p in pairs),
                    ungraded=sum(p == "Ungraded" for _,p in pairs),
                    false_rejection=sum(g != "Rejected" and p == "Rejected" for g,p in pairs),
                    false_acceptance=sum(g == "Rejected" and p in ("Class A","Class B","Class C") for g,p in pairs))

    fixed, adaptive = [], []
    for row in rows:
        audit = row["decision_audit"]
        regions = {k:v for k,v in audit.get("regions", {}).items() if v["eligible"]}
        if not {"Head","Body"} <= regions.keys() or audit.get("physical_assessment") in (
                "confirmed_physical_head_absence", "validated_severe_damage"):
            continue
        presence = {r: data["presence_confidence"] for r,data in regions.items()}
        if not all(presence.values()):
            continue
        inputs = FishGradingInput(part_scores=row["region_scores"], presence_confidence=presence)
        # A diagnostic alternative only. Reweight available regions by measured
        # reliability, without dropping a dissenting Tail or selecting by grade.
        mass = {r:policy.weight(r)*p for r,p in presence.items()}
        total = sum(mass.values())
        alternative = replace(policy, **{r.lower()+"_weight":mass.get(r,0.)/total for r in ("Head","Body","Tail")})
        for output, setting in ((fixed,policy),(adaptive,alternative)):
            output.append((row["grade"],grade_fish(inputs, setting).final_grade or "Ungraded"))
    return dict(grade_counts=dict(Counter(r["grade"] for r in rows)),
                capture_groups=len({r["capture_group"] for r in rows}),
                before_fusion=metrics([(r["grade"],r["pre_fusion_grade"]) for r in rows]),
                after_fusion=metrics([(r["grade"],r["original_ai_grade"]) for r in rows]),
                fixed_complete_pair=metrics(fixed), reliability_weighted_complete_pair=metrics(adaptive),
                review_only=sum(bool(r["decision_audit"].get("review_recommendation")) for r in rows))


def main():
    from src.evaluation.replay_supporting_features import (StillImageAnalyzer, YoloFishDetector, YoloQualityModel,
        resolve_yolo_fish_detector_model_path, resolve_yolo_quality_model_path)
    import cv2
    import torch
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("media", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--deployment", action="store_true",
                        help="Use the dashboard's configured detector, quality model and full photo pipeline")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    torch.set_num_threads(3)
    cv2.setNumThreads(1)
    if args.deployment:
        from src.api import app
        detector, quality, analyzer = app.model, app.quality_model, app.image_analyzer
    else:
        detector = YoloFishDetector(resolve_yolo_fish_detector_model_path(root), device="cpu", image_size=768)
        quality = YoloQualityModel(resolve_yolo_quality_model_path(root), device="cpu", image_size=768,
                                   quality_inference_mode="full_frame")
        analyzer = StillImageAnalyzer(detector, quality)
    if (detector.model is None and not detector.load()) or (quality.model is None and not quality.load()):
        raise RuntimeError(detector.error or quality.error)
    rows, _ = collect_learning(args.database, args.media, args.output, analyzer,
                               analysis_profile="full" if args.deployment else None)
    _, calibration = build(rows, args.output)
    policy = quality._grading_engine.config.to_policy()
    result = {"scope":"Paired comparison to pre-fusion grades. Independence from training is not established.",
              "deployment":args.deployment, "detector_size":detector.image_size, "quality_size":quality.image_size,
              "model2":quality.checkpoint_sha256_full, "policy":policy.to_dict(),
              "calibration":{k:v["accepted"] for k,v in calibration["features"].items()},
              "splits":{split:summarize([r for r in rows if r["source_split"] == split],policy)
                        for split in sorted({r["source_split"] for r in rows})}}
    (args.output/"review_comparison.json").write_text(json.dumps(result, indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
