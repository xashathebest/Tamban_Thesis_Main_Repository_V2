"""Checkpoint-backed operational QA on admitted calibration images, not accuracy."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from time import perf_counter
import cv2
import pandas as pd

from src.api.image_analysis import StillImageAnalyzer
from src.inference.model_registry import ModelRegistry
from src.inference.yolo_fish_detector import YoloFishDetector
from src.inference.yolo_quality_model import YoloQualityModel
from src.preprocessing.dataset_utils import project_root
from src.evaluation.fish_level_validation import EvaluationRules, recompute_final_verdict, FishLevelValidationError
import numpy as np


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--source",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--device",default="cpu");args=parser.parse_args()
    frame=pd.read_csv(args.source/"body_measurements.csv")
    train=frame[(frame.role=="calibration_reference") & frame.comparison_eligible.eq(True)]
    examples=train.sort_values("body_grade").drop_duplicates("body_grade")
    root=project_root();registry=ModelRegistry(root)
    detector=YoloFishDetector(registry.resolve_checkpoint_path(registry.get_default_model1_id()),confidence_threshold=.5,device=args.device,image_size=768)
    model_id=registry.get_default_model2_id();entry=registry.get_model(model_id)
    quality=YoloQualityModel(registry.resolve_checkpoint_path(model_id),model_id=model_id,confidence_threshold=.25,device=args.device,image_size=entry.input_size,quality_inference_mode="full_frame")
    if not detector.load():raise RuntimeError(detector.error)
    if not quality.load():raise RuntimeError(quality.error)
    analyzer=StillImageAnalyzer(detector,quality);records=[]
    args.output.mkdir(parents=True,exist_ok=True)
    for row in examples.to_dict("records"):
        image=cv2.imread(row["source_image"]);start=perf_counter();result=analyzer.analyze(image,segmentation_backend="mobilesam_experimental")
        latency_ms=(perf_counter()-start)*1000
        fish=[]
        for event in result.get("fish",[]):
            analysis=event.get("analysis",{});scoring=analysis.get("feature_fusion",{}).get("experimental_body_features",{})
            body=analysis.get("frame_quality",{}).get("latest",{}).get("body_feature_evidence",{})
            replay_status=None
            try:
                replay=recompute_final_verdict(event,EvaluationRules.from_mapping(analysis["grading_config"]))
            except FishLevelValidationError as error:
                if "Recorded regional evidence is required" not in str(error):raise
                replay_status="unavailable_no_recorded_regional_evidence"
            else:
                if replay["final_grade"]!=analysis["final_grade"]:
                    raise AssertionError("Recorded decision replay differs")
                for grade,value in analysis["weighted_scores"].items():
                    if not np.isclose(replay["weighted_scores"][grade],value):
                        raise AssertionError("Recorded score replay differs")
                replay_status="matches"
            fish.append({"fish_id":event.get("id",event.get("track_id")),"final_grade":analysis.get("final_grade"),
                "replay_status":replay_status,
                "scoring":scoring,"body_measurement_status":body.get("status"),"body_pixels":body.get("body_pixel_count"),
                "largest_body_component_fraction":body.get("largest_body_component_fraction"),"body_metadata":body.get("metadata",{}),
                "body_values":body.get("values",{}),"anatomy":analysis.get("anatomical_verification",{})})
        records.append({"source_image":row["source_image"],"purpose":"operational QA on calibration source; no accuracy inference",
            "latency_ms":latency_ms,"fish_detected":result.get("fish_detected"),"fish":fish})
        (args.output/"real_pipeline_qa.json").write_text(json.dumps(records,indent=2,allow_nan=False),encoding="utf-8")
        print(json.dumps({"source_grade_example":row["body_grade"],"fish":len(fish),"contributing":sum(f["scoring"].get("used_for_grading",False) for f in fish),"replays_verified":sum(f["replay_status"]=="matches" for f in fish)}),flush=True)


if __name__=="__main__":main()
