# Model 1: four-version comparison

Version 4 is selected for whole-fish detection because it has the highest F1, recall, mAP50 and mAP50–95 on this common development set. Version 3 has higher precision. The application defaults to V4; V3 remains in the weights folder for rollback.

| Version | Precision | Recall | F1 | mAP50 | mAP50–95 |
|---|---:|---:|---:|---:|---:|
| V1 | 0.837 | 0.082 | 0.149 | 0.426 | 0.208 |
| V2 | 0.957 | 0.570 | 0.714 | 0.892 | 0.701 |
| V3 | 0.973 | 0.645 | 0.776 | 0.929 | 0.753 |
| V4 | 0.939 | 0.731 | 0.822 | 0.933 | 0.780 |

All four were assessed on the same 332 development validation images and 2,501 fish boxes at image size 768, confidence 0.70, matching IoU 0.50, NMS IoU 0.70 and maximum 132 detections. AP uses the existing custom evaluator with 101 recall points. The V1–V3 predictions and metrics are from `THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data`; V4 was evaluated using the same truth and evaluator, after checking image hashes. V4 has Fish and Rejected labels: both are mapped to the single whole-fish ground-truth class, and class-agnostic NMS prevents duplicate cross-class detections. This comparison does not evaluate quality grading or distinguish rejected fish.

This is an internal development set, not an independent test. Prior training exposure and specimen independence are unknown; V3 was fine-tuned on the associated dataset. A separate specimen-independent test is needed before claiming generalization. Differences in training data and model size also prevent attributing the result to architecture alone. The CPU timing values in the CSV were measured in separate runs and should not be treated as controlled speed benchmarks.

`comparison.csv` contains unrounded results and checkpoint hashes. `v4_predictions.json` and `v4_results.json` contain the new evaluation; `evaluate_v4.py` reproduces it using the project Python environment and the existing data. For example, from the repository root run `Thesis/sardinella-lemuru-ml/.venv/Scripts/python.exe Model_1_Four_Version_Comparison/evaluate_v4.py`. Rerunning replaces V4 results in this folder. The V4 source checkpoint is `YOLO26 Model 1 Version 4.pt`; its deployed copy is `Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v4_best.pt`.

The `Graphs` folder contains PNG and editable SVG figures comparing detection scores, F1 across confidence thresholds, and matched, missed, and false detections. These use the same internal development set and evaluation settings described above. Run `create_graphs.py` with the project Python environment to regenerate them from the saved results.
