# Figure index

Each figure has a 300-DPI PNG, SVG, numerical CSV and caption. Numbered copies are in `11_Thesis_Ready_Figures`. N/A is unavailable, not zero.

## Figure 1: Historical V1 and V2 detection AP on the earlier shared validation cohort.

- Files: [historical_v1_v2_ap.png](01_Model_1_Comparison/Comparative_Graphs/historical_v1_v2_ap.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/historical_v1_v2_ap.svg), [data](01_Model_1_Comparison/Comparative_Graphs/historical_v1_v2_ap.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/notebooks/Tamban_Model1_Retrain/Model1_V1_vs_V2_Comparison/metrics/comparison_summary.csv

V2 improves both AP measures on this cohort. These values cannot be spliced into the later V2/V3 cohort as a three-version ranking.

## Figure 2: Recorded V2/V3 comparison; confidence 0.70 for P/R/F1 and IoU 0.50 for matches.

- Files: [historical_v2_v3_metrics.png](01_Model_1_Comparison/Comparative_Graphs/historical_v2_v3_metrics.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/historical_v2_v3_metrics.svg), [data](01_Model_1_Comparison/Comparative_Graphs/historical_v2_v3_metrics.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json

V3 gains 7.56 percentage points of recall and 6.17 points of F1; AP50–95 gains 4.47 points. Validation exposure limits generalization claims.

## Figure 3: Recorded true positives, false positives and missed fish in 2,501 ground-truth instances.

- Files: [model1_historical_detection_errors.png](08_Error_Analysis/model1_historical_detection_errors.png), [SVG](08_Error_Analysis/model1_historical_detection_errors.svg), [data](08_Error_Analysis/model1_historical_detection_errors.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json

V3 has 189 more matches, 19 fewer false positives, and 189 fewer misses at the fixed operating confidence.

## Figure 4: Detection matrix at confidence 0.70; background/background has no defined true-negative count.

- Files: [v2_historical_detection_matrix.png](01_Model_1_Comparison/V2/v2_historical_detection_matrix.png), [SVG](01_Model_1_Comparison/V2/v2_historical_detection_matrix.svg), [data](01_Model_1_Comparison/V2/v2_historical_detection_matrix.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json

This is a detection outcome matrix, not binary image-classification accuracy.

## Figure 5: Detection matrix at confidence 0.70; background/background has no defined true-negative count.

- Files: [v3_historical_detection_matrix.png](01_Model_1_Comparison/V3/v3_historical_detection_matrix.png), [SVG](01_Model_1_Comparison/V3/v3_historical_detection_matrix.svg), [data](01_Model_1_Comparison/V3/v3_historical_detection_matrix.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json

This is a detection outcome matrix, not binary image-classification accuracy.

## Figure 6: Recorded recall by capture date for V2 and V3.

- Files: [model1_capture_date_recall.png](08_Error_Analysis/model1_capture_date_recall.png), [SVG](08_Error_Analysis/model1_capture_date_recall.svg), [data](08_Error_Analysis/model1_capture_date_recall.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json

Most recall improvement occurs in 2026-11-06 captures; the 209 September images remain near 50% recall. The one-image November 4 stratum is too small for a general claim.

## Figure 7: Historical V1/V2 count error and exact-count agreement across recorded thresholds.

- Files: [counting_confidence_sensitivity.png](01_Model_1_Comparison/Comparative_Graphs/counting_confidence_sensitivity.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/counting_confidence_sensitivity.svg), [data](01_Model_1_Comparison/Comparative_Graphs/counting_confidence_sensitivity.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/notebooks/Tamban_Model1_Retrain/Model1_V1_vs_V2_Comparison/metrics/counting_thresholds.csv

Detection AP and correct counts measure different behavior. Threshold selection on validation is a tuning result, not independent test performance.

## Figure 8: V1 detection outcome matrix on the same 332 development images.

- Files: [v1_common_confusion.png](01_Model_1_Comparison/V1/v1_common_confusion.png), [SVG](01_Model_1_Comparison/V1/v1_common_confusion.svg), [data](01_Model_1_Comparison/V1/v1_common_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

No true-negative background count exists; detector metrics include missed and unmatched instances.

## Figure 9: V2 detection outcome matrix on the same 332 development images.

- Files: [v2_common_confusion.png](01_Model_1_Comparison/V2/v2_common_confusion.png), [SVG](01_Model_1_Comparison/V2/v2_common_confusion.svg), [data](01_Model_1_Comparison/V2/v2_common_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

No true-negative background count exists; detector metrics include missed and unmatched instances.

## Figure 10: V3 detection outcome matrix on the same 332 development images.

- Files: [v3_common_confusion.png](01_Model_1_Comparison/V3/v3_common_confusion.png), [SVG](01_Model_1_Comparison/V3/v3_common_confusion.svg), [data](01_Model_1_Comparison/V3/v3_common_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

No true-negative background count exists; detector metrics include missed and unmatched instances.

## Figure 11: Fresh V1/V2/V3 evaluation with the same 332 images, image size 768 and confidence 0.70.

- Files: [three_version_common_metrics.png](01_Model_1_Comparison/Comparative_Graphs/three_version_common_metrics.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/three_version_common_metrics.svg), [data](01_Model_1_Comparison/Comparative_Graphs/three_version_common_metrics.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

This provides a within-cohort comparison of all three versions. It remains development validation; AP uses the documented 101-point implementation.

## Figure 12: Confidence versus micro F1 at IoU 0.50 on the stated development cohort.

- Files: [model1_common_confidence_f1.png](01_Model_1_Comparison/Comparative_Graphs/model1_common_confidence_f1.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/model1_common_confidence_f1.svg), [data](01_Model_1_Comparison/Comparative_Graphs/model1_common_confidence_f1.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

Curves recompute class-aware matches from saved predictions over 101 confidence thresholds. These are micro operating curves, distinct from interpolated macro AP; choosing a threshold here would tune on this cohort.

## Figure 13: Micro precision–recall operating curve at IoU 0.50 on the stated development cohort.

- Files: [model1_common_precision_recall.png](01_Model_1_Comparison/Comparative_Graphs/model1_common_precision_recall.png), [SVG](01_Model_1_Comparison/Comparative_Graphs/model1_common_precision_recall.svg), [data](01_Model_1_Comparison/Comparative_Graphs/model1_common_precision_recall.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

Curves recompute class-aware matches from saved predictions over 101 confidence thresholds. These are micro operating curves, distinct from interpolated macro AP; choosing a threshold here would tune on this cohort.

## Figure 14: V1 loss history recovered from the checkpoint training log.

- Files: [v1_training_losses.png](01_Model_1_Comparison/V1/v1_training_losses.png), [SVG](01_Model_1_Comparison/V1/v1_training_losses.svg), [data](01_Model_1_Comparison/V1/v1_training_losses.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v1_backup.pt

Native component losses are plotted separately. Loss scales and datasets differ across runs; a lower native loss alone does not establish a better model.

## Figure 15: V1 recorded validation precision, recall and average precision by epoch.

- Files: [v1_epoch_validation.png](01_Model_1_Comparison/V1/v1_epoch_validation.png), [SVG](01_Model_1_Comparison/V1/v1_epoch_validation.svg), [data](01_Model_1_Comparison/V1/v1_epoch_validation.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v1_backup.pt

Validation curves show development convergence. Their native P/R operating point differs from fixed-confidence re-evaluation; some V1 logs were recorded with val=False and require that caveat.

## Figure 16: V2 loss history recovered from the checkpoint training log.

- Files: [v2_training_losses.png](01_Model_1_Comparison/V2/v2_training_losses.png), [SVG](01_Model_1_Comparison/V2/v2_training_losses.svg), [data](01_Model_1_Comparison/V2/v2_training_losses.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v2_yolo26s_best.pt

Native component losses are plotted separately. Loss scales and datasets differ across runs; a lower native loss alone does not establish a better model.

## Figure 17: V2 recorded validation precision, recall and average precision by epoch.

- Files: [v2_epoch_validation.png](01_Model_1_Comparison/V2/v2_epoch_validation.png), [SVG](01_Model_1_Comparison/V2/v2_epoch_validation.svg), [data](01_Model_1_Comparison/V2/v2_epoch_validation.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v2_yolo26s_best.pt

Validation curves show development convergence. Their native P/R operating point differs from fixed-confidence re-evaluation; some V1 logs were recorded with val=False and require that caveat.

## Figure 18: V3 loss history recovered from the checkpoint training log.

- Files: [v3_training_losses.png](01_Model_1_Comparison/V3/v3_training_losses.png), [SVG](01_Model_1_Comparison/V3/v3_training_losses.svg), [data](01_Model_1_Comparison/V3/v3_training_losses.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v3_finetuned_best.pt

Native component losses are plotted separately. Loss scales and datasets differ across runs; a lower native loss alone does not establish a better model.

## Figure 19: V3 recorded validation precision, recall and average precision by epoch.

- Files: [v3_epoch_validation.png](01_Model_1_Comparison/V3/v3_epoch_validation.png), [SVG](01_Model_1_Comparison/V3/v3_epoch_validation.svg), [data](01_Model_1_Comparison/V3/v3_epoch_validation.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/fish_detector/weights/model1_v3_finetuned_best.pt

Validation curves show development convergence. Their native P/R operating point differs from fixed-confidence re-evaluation; some V1 logs were recorded with val=False and require that caveat.

## Figure 20: YOLO loss history recovered from the checkpoint training log.

- Files: [yolo_training_losses.png](02_Model_2_Comparison/YOLO/yolo_training_losses.png), [SVG](02_Model_2_Comparison/YOLO/yolo_training_losses.svg), [data](02_Model_2_Comparison/YOLO/yolo_training_losses.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/yolov26/model2_tamban_yolo26m_partdet_r03_devbest.pt

Native component losses are plotted separately. Loss scales and datasets differ across runs; a lower native loss alone does not establish a better model.

## Figure 21: YOLO recorded validation precision, recall and average precision by epoch.

- Files: [yolo_epoch_validation.png](02_Model_2_Comparison/YOLO/yolo_epoch_validation.png), [SVG](02_Model_2_Comparison/YOLO/yolo_epoch_validation.svg), [data](02_Model_2_Comparison/YOLO/yolo_epoch_validation.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/models/yolov26/model2_tamban_yolo26m_partdet_r03_devbest.pt

Validation curves show development convergence. Their native P/R operating point differs from fixed-confidence re-evaluation; some V1 logs were recorded with val=False and require that caveat.

## Figure 22: Model 1 validation AP histories; each version retains its own training/validation dataset.

- Files: [model1_convergence_context.png](03_Training_Analysis/model1_convergence_context.png), [SVG](03_Training_Analysis/model1_convergence_context.svg), [data](03_Training_Analysis/model1_convergence_context.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/checkpoint_metadata.json

Different starting checkpoints and validation cohorts make these trajectories descriptive rather than a controlled architecture comparison.

## Figure 23: Serialized checkpoint file size for the six principal models.

- Files: [checkpoint_file_sizes.png](09_Computational_Performance/checkpoint_file_sizes.png), [SVG](09_Computational_Performance/checkpoint_file_sizes.svg), [data](09_Computational_Performance/checkpoint_file_sizes.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/checkpoint_metadata.json

File size is observed storage, not peak RAM/VRAM, FLOPs or computational complexity. Serialization precision and stored metadata can affect it.

## Figure 24: Class-agnostic IoU 0.50 confusion association at confidence 0.25; background accounts for unmatched detections/labels.

- Files: [efficientnet_part_confusion.png](02_Model_2_Comparison/EfficientNet/efficientnet_part_confusion.png), [SVG](02_Model_2_Comparison/EfficientNet/efficientnet_part_confusion.svg), [data](02_Model_2_Comparison/EfficientNet/efficientnet_part_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

This diagnostic measures anatomical-part labels. It does not measure final fish grades, and Grade A has no test instances.

## Figure 25: Class-agnostic IoU 0.50 confusion association at confidence 0.25; background accounts for unmatched detections/labels.

- Files: [rcnn_part_confusion.png](02_Model_2_Comparison/RCNN/rcnn_part_confusion.png), [SVG](02_Model_2_Comparison/RCNN/rcnn_part_confusion.svg), [data](02_Model_2_Comparison/RCNN/rcnn_part_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

This diagnostic measures anatomical-part labels. It does not measure final fish grades, and Grade A has no test instances.

## Figure 26: Class-agnostic IoU 0.50 confusion association at confidence 0.25; background accounts for unmatched detections/labels.

- Files: [yolo_part_confusion.png](02_Model_2_Comparison/YOLO/yolo_part_confusion.png), [SVG](02_Model_2_Comparison/YOLO/yolo_part_confusion.svg), [data](02_Model_2_Comparison/YOLO/yolo_part_confusion.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

This diagnostic measures anatomical-part labels. It does not measure final fish grades, and Grade A has no test instances.

## Figure 27: Three trained detectors on the identical local valid split, 768-pixel requested input and fixed confidence 0.25.

- Files: [model2_valid_metrics.png](02_Model_2_Comparison/Comparative_Graphs/model2_valid_metrics.png), [SVG](02_Model_2_Comparison/Comparative_Graphs/model2_valid_metrics.svg), [data](02_Model_2_Comparison/Comparative_Graphs/model2_valid_metrics.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

F1 is the mean of available per-class F1 scores; macro P/R, support-weighted metrics and micro curves remain separate. Missing ground-truth classes are excluded, never filled with zero.

## Figure 28: Three trained detectors on the identical local test split, 768-pixel requested input and fixed confidence 0.25.

- Files: [model2_test_metrics.png](02_Model_2_Comparison/Comparative_Graphs/model2_test_metrics.png), [SVG](02_Model_2_Comparison/Comparative_Graphs/model2_test_metrics.svg), [data](02_Model_2_Comparison/Comparative_Graphs/model2_test_metrics.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

F1 is the mean of available per-class F1 scores; macro P/R, support-weighted metrics and micro curves remain separate. Missing ground-truth classes are excluded, never filled with zero.

## Figure 29: Mean CPU FP32 adapter wall time after three warmups, one traversal per model; four PyTorch threads.

- Files: [model2_cpu_adapter_latency.png](09_Computational_Performance/model2_cpu_adapter_latency.png), [SVG](09_Computational_Performance/model2_cpu_adapter_latency.svg), [data](09_Computational_Performance/model2_cpu_adapter_latency.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_protocol.json; THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

Timing includes preprocessing, model forward and box conversion, and excludes decoding, load, grading, tracking and UI. It cannot be labeled end-to-end conveyor FPS.

## Figure 30: Per-class fixed-confidence F1 across the three part detectors.

- Files: [model2_per_class_f1.png](02_Model_2_Comparison/Comparative_Graphs/model2_per_class_f1.png), [SVG](02_Model_2_Comparison/Comparative_Graphs/model2_per_class_f1.svg), [data](02_Model_2_Comparison/Comparative_Graphs/model2_per_class_f1.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

A test class with no ground truth is N/A. Zero-valued scores in supported classes represent measured failure, including the EfficientNet checkpoint behavior.

## Figure 31: Confidence versus micro F1 at IoU 0.50 on the stated development cohort.

- Files: [model2_test_confidence_f1.png](02_Model_2_Comparison/Comparative_Graphs/model2_test_confidence_f1.png), [SVG](02_Model_2_Comparison/Comparative_Graphs/model2_test_confidence_f1.svg), [data](02_Model_2_Comparison/Comparative_Graphs/model2_test_confidence_f1.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

Curves recompute class-aware matches from saved predictions over 101 confidence thresholds. These are micro operating curves, distinct from interpolated macro AP; choosing a threshold here would tune on this cohort.

## Figure 32: Micro precision–recall operating curve at IoU 0.50 on the stated development cohort.

- Files: [model2_test_precision_recall.png](02_Model_2_Comparison/Comparative_Graphs/model2_test_precision_recall.png), [SVG](02_Model_2_Comparison/Comparative_Graphs/model2_test_precision_recall.svg), [data](02_Model_2_Comparison/Comparative_Graphs/model2_test_precision_recall.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

Curves recompute class-aware matches from saved predictions over 101 confidence thresholds. These are micro operating curves, distinct from interpolated macro AP; choosing a threshold here would tune on this cohort.

## Figure 33: Audited v7 train, validation and test image/part-annotation counts.

- Files: [v7_split_counts.png](05_Dataset_Analysis/v7_split_counts.png), [SVG](05_Dataset_Analysis/v7_split_counts.svg), [data](05_Dataset_Analysis/v7_split_counts.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/dataset_summary.csv

The 910 image entries comprise 861 train, 32 validation and 17 test images. Part annotations are not whole-fish counts.

## Figure 34: Part-and-grade annotation support by v7 split.

- Files: [v7_class_split_distribution.png](05_Dataset_Analysis/v7_class_split_distribution.png), [SVG](05_Dataset_Analysis/v7_class_split_distribution.svg), [data](05_Dataset_Analysis/v7_class_split_distribution.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/dataset_class_counts.csv

Test has no Grade A parts; Grade B contributes only four instances. Image-level grade frequencies cannot be inferred by summing part annotations.

## Figure 35: Image and annotation inventories of the original auto-label and corrected ZIP exports.

- Files: [recent_export_annotation_views.png](05_Dataset_Analysis/recent_export_annotation_views.png), [SVG](05_Dataset_Analysis/recent_export_annotation_views.svg), [data](05_Dataset_Analysis/recent_export_annotation_views.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/dataset_summary.csv

These are overlapping versions of the same image cohort. Annotation changes must not be described as additional unique photographs or independent test data.

## Figure 36: Recorded V2 and V3 training/validation dataset inventories.

- Files: [model1_dataset_evolution.png](05_Dataset_Analysis/model1_dataset_evolution.png), [SVG](05_Dataset_Analysis/model1_dataset_evolution.svg), [data](05_Dataset_Analysis/model1_dataset_evolution.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/notebooks/Tamban_Model1_Retrain/model1_20261101T161439Z/audit/audit_summary.json; Thesis/sardinella-lemuru-ml/notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/split_manifest.json

More V3 images do not mean more annotated fish: the cohorts differ in sources, cleanup and density, and V2 includes a test split while V3 has train/validation.

## Figure 37: Polygon availability and rectangle-like polygon areas in the v7 export.

- Files: [polygon_geometry_audit.png](05_Dataset_Analysis/polygon_geometry_audit.png), [SVG](05_Dataset_Analysis/polygon_geometry_audit.svg), [data](05_Dataset_Analysis/polygon_geometry_audit.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/dataset_annotation_geometry.csv

Polygon-area/bounding-box-area ratios near one flag rectangle-like geometry for review, not an adjudicated segmentation-quality error.

## Figure 38: Fresh SHA-256 overlap screen against Other Files/data/training_manifest.csv.

- Files: [historical_training_exposure.png](05_Dataset_Analysis/historical_training_exposure.png), [SVG](05_Dataset_Analysis/historical_training_exposure.svg), [data](05_Dataset_Analysis/historical_training_exposure.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/historical_training_exposure.csv; Other Files/data/training_manifest.csv

A nonzero exact match establishes exposure to that historical training record. Nonmatching bytes do not establish independence because augmentation, crops and shared specimens may retain lineage.

## Figure 39: Yellow-candidate pixel fraction (proxy) by recorded grade, one row per source/grade aggregate.

- Files: [yellow_candidate_ratio_by_grade.png](04_Feature_Analysis/Color_Features/yellow_candidate_ratio_by_grade.png), [SVG](04_Feature_Analysis/Color_Features/yellow_candidate_ratio_by_grade.svg), [data](04_Feature_Analysis/Color_Features/yellow_candidate_ratio_by_grade.csv)
- Evidence: historical exploratory features
- Sources: Other Files/data/body_features_per_photo.csv

These historical measurements describe image-derived associations. They do not establish biological thresholds, confirmed crack frequency, or independent fish-level feature importance; lighting and source grade can confound them.

## Figure 40: Mean Lab b* (camera-dependent) by recorded grade, one row per source/grade aggregate.

- Files: [lab_b_mean_by_grade.png](04_Feature_Analysis/Color_Features/lab_b_mean_by_grade.png), [SVG](04_Feature_Analysis/Color_Features/lab_b_mean_by_grade.svg), [data](04_Feature_Analysis/Color_Features/lab_b_mean_by_grade.csv)
- Evidence: historical exploratory features
- Sources: Other Files/data/body_features_per_photo.csv

These historical measurements describe image-derived associations. They do not establish biological thresholds, confirmed crack frequency, or independent fish-level feature importance; lighting and source grade can confound them.

## Figure 41: GLCM contrast (texture proxy) by recorded grade, one row per source/grade aggregate.

- Files: [glcm_contrast_by_grade.png](04_Feature_Analysis/Defect_Features/glcm_contrast_by_grade.png), [SVG](04_Feature_Analysis/Defect_Features/glcm_contrast_by_grade.svg), [data](04_Feature_Analysis/Defect_Features/glcm_contrast_by_grade.csv)
- Evidence: historical exploratory features
- Sources: Other Files/data/body_features_per_photo.csv

These historical measurements describe image-derived associations. They do not establish biological thresholds, confirmed crack frequency, or independent fish-level feature importance; lighting and source grade can confound them.

## Figure 42: Edge-density proxy (not verified crack severity) by recorded grade, one row per source/grade aggregate.

- Files: [edge_density_proxy_by_grade.png](04_Feature_Analysis/Defect_Features/edge_density_proxy_by_grade.png), [SVG](04_Feature_Analysis/Defect_Features/edge_density_proxy_by_grade.svg), [data](04_Feature_Analysis/Defect_Features/edge_density_proxy_by_grade.csv)
- Evidence: historical exploratory features
- Sources: Other Files/data/body_features_per_photo.csv

These historical measurements describe image-derived associations. They do not establish biological thresholds, confirmed crack frequency, or independent fish-level feature importance; lighting and source grade can confound them.

## Figure 43: Spearman feature correlations across historical source/grade records.

- Files: [historical_feature_spearman.png](04_Feature_Analysis/Feature_Correlation/historical_feature_spearman.png), [SVG](04_Feature_Analysis/Feature_Correlation/historical_feature_spearman.svg), [data](04_Feature_Analysis/Feature_Correlation/historical_feature_spearman.csv)
- Evidence: historical descriptive statistics
- Sources: Other Files/data/body_features_per_photo.csv

Correlation describes co-variation rather than causal or predictive importance. Repeated source groups and grade/lighting confounding prevent independent significance claims.

## Figure 44: Historical Body-region width, height and foreground-area proxy, aggregated per source and grade.

- Files: [historical_body_geometry.png](04_Feature_Analysis/Morphological_Features/historical_body_geometry.png), [SVG](04_Feature_Analysis/Morphological_Features/historical_body_geometry.svg), [data](04_Feature_Analysis/Morphological_Features/historical_body_geometry.csv)
- Evidence: historical exploratory morphology
- Sources: Other Files/data/part_features.csv

These pixel-based ROI measurements are not calibrated fish lengths or native whole-fish mask measurements. Resolution and pose can dominate differences.

## Figure 45: Active supporting-feature validation gains and recorded source-bootstrap intervals.

- Files: [active_feature_validation_intervals.png](04_Feature_Analysis/active_feature_validation_intervals.png), [SVG](04_Feature_Analysis/active_feature_validation_intervals.svg), [data](04_Feature_Analysis/active_feature_validation_intervals.csv)
- Evidence: source-validation evidence; no independent biological claim
- Sources: Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json

Every interval includes zero, and all enabled/validated flags are false. Configured feature weights therefore do not demonstrate actual grade influence.

## Figure 46: Recorded corrected whole-fish width/length reference quantiles by supplied grade; whiskers are 5th and 95th percentiles.

- Files: [corrected_reference_width_length.png](04_Feature_Analysis/Morphological_Features/corrected_reference_width_length.png), [SVG](04_Feature_Analysis/Morphological_Features/corrected_reference_width_length.svg), [data](04_Feature_Analysis/Morphological_Features/corrected_reference_width_length.csv)
- Evidence: reference fitting data
- Sources: Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json

These distribution summaries use the current measurement protocol. The size validation gate failed, so group separation cannot justify automatic feature grading.

## Figure 47: Configured Body/Head/Tail weights and their mathematical redistribution when Tail is unavailable.

- Files: [tail_weight_redistribution.png](04_Feature_Analysis/Anatomical_Features/tail_weight_redistribution.png), [SVG](04_Feature_Analysis/Anatomical_Features/tail_weight_redistribution.svg), [data](04_Feature_Analysis/Anatomical_Features/tail_weight_redistribution.csv)
- Evidence: implemented policy; not an experiment
- Sources: Thesis/sardinella-lemuru-ml/configs/grading_engine.yaml; Thesis/sardinella-lemuru-ml/src/inference/grading_policy.py

Both Body and Head remain mandatory. An unobserved Tail is not physical absence; this diagram shows policy arithmetic and supplies no accuracy ablation.

## Figure 48: Historical integrated-pipeline confusion matrix with Ungraded and Undetected retained.

- Files: [historical_fish_level_confusion.png](06_Final_Grading_Evaluation/historical_fish_level_confusion.png), [SVG](06_Final_Grading_Evaluation/historical_fish_level_confusion.svg), [data](06_Final_Grading_Evaluation/historical_fish_level_confusion.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/evaluation/locked_test_comparison.json

Only 45/100 annotated fish receive a correct automatic verdict; 24 abstain and 31 have unresolved/undetected matches. No Grade A labels exist, and specimen/training independence is not established.

## Figure 49: Recorded baseline and improved pipeline outcomes on the same historical fish-level cohort.

- Files: [historical_pipeline_before_after.png](06_Final_Grading_Evaluation/historical_pipeline_before_after.png), [SVG](06_Final_Grading_Evaluation/historical_pipeline_before_after.svg), [data](06_Final_Grading_Evaluation/historical_pipeline_before_after.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/evaluation/locked_test_comparison.json

The recorded outcomes are unchanged. Selective 100% correctness is restricted to 45 matched automatic verdicts and excludes extra unmatched predictions; it cannot be reported as overall 100% accuracy.

## Figure 50: Grade distributions retaining truth-linked outcomes and extra unmatched predictions separately.

- Files: [historical_grade_distributions.png](06_Final_Grading_Evaluation/historical_grade_distributions.png), [SVG](06_Final_Grading_Evaluation/historical_grade_distributions.svg), [data](06_Final_Grading_Evaluation/historical_grade_distributions.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/evaluation/locked_test_comparison.json

Extra unmatched predictions cannot be assigned to a labeled fish or silently discarded from detection-to-grading error accounting.

## Figure 51: Read-only snapshot of persisted fish grades in the local inspection database.

- Files: [operational_history_grade_distribution.png](06_Final_Grading_Evaluation/operational_history_grade_distribution.png), [SVG](06_Final_Grading_Evaluation/operational_history_grade_distribution.svg), [data](06_Final_Grading_Evaluation/operational_history_grade_distribution.csv)
- Evidence: operational observations; no accuracy claim
- Sources: Thesis/sardinella-lemuru-ml/results/inspection_history.sqlite3

These are operational predictions, potentially including development sessions. A single saved manual review does not form an independent accuracy study; session-to-session specimen reuse is unknown.

## Figure 52: Fraction of archived annotated fish records with reliable feature extraction.

- Files: [corrected_feature_availability.png](04_Feature_Analysis/corrected_feature_availability.png), [SVG](04_Feature_Analysis/corrected_feature_availability.svg), [data](04_Feature_Analysis/corrected_feature_availability.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Measurement availability is distinct from grading approval. Segmentation masks remain experimental and not manually adjudicated; reliable extraction does not establish biological validity.

## Figure 53: Native supported length (px) from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_native_size_fish_length_px.png](04_Feature_Analysis/Morphological_Features/corrected_native_size_fish_length_px.png), [SVG](04_Feature_Analysis/Morphological_Features/corrected_native_size_fish_length_px.svg), [data](04_Feature_Analysis/Morphological_Features/corrected_native_size_fish_length_px.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 54: Fin-inclusive transverse width (px) from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_native_size_max_perpendicular_width_px.png](04_Feature_Analysis/Morphological_Features/corrected_native_size_max_perpendicular_width_px.png), [SVG](04_Feature_Analysis/Morphological_Features/corrected_native_size_max_perpendicular_width_px.svg), [data](04_Feature_Analysis/Morphological_Features/corrected_native_size_max_perpendicular_width_px.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 55: Owned silhouette area (pixel²) from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_native_size_silhouette_area_px.png](04_Feature_Analysis/Morphological_Features/corrected_native_size_silhouette_area_px.png), [SVG](04_Feature_Analysis/Morphological_Features/corrected_native_size_silhouette_area_px.svg), [data](04_Feature_Analysis/Morphological_Features/corrected_native_size_silhouette_area_px.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 56: Yellow-pixel fraction (normalized proxy) from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_normalized_color_yellow_ratio_proxy.png](04_Feature_Analysis/Color_Features/corrected_normalized_color_yellow_ratio_proxy.png), [SVG](04_Feature_Analysis/Color_Features/corrected_normalized_color_yellow_ratio_proxy.svg), [data](04_Feature_Analysis/Color_Features/corrected_normalized_color_yellow_ratio_proxy.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 57: Canonical dark-line candidate count density from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_normalized_crack_normalized_crack_count_density.png](04_Feature_Analysis/Defect_Features/corrected_normalized_crack_normalized_crack_count_density.png), [SVG](04_Feature_Analysis/Defect_Features/corrected_normalized_crack_normalized_crack_count_density.svg), [data](04_Feature_Analysis/Defect_Features/corrected_normalized_crack_normalized_crack_count_density.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 58: Canonical GLCM entropy (texture proxy) from the corrected whole-fish archive, medians per train source/grade.

- Files: [corrected_normalized_texture_normalized_glcm_entropy.png](04_Feature_Analysis/Defect_Features/corrected_normalized_texture_normalized_glcm_entropy.png), [SVG](04_Feature_Analysis/Defect_Features/corrected_normalized_texture_normalized_glcm_entropy.svg), [data](04_Feature_Analysis/Defect_Features/corrected_normalized_texture_normalized_glcm_entropy.csv)
- Evidence: historical corrected measurement archive; train export only
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

Use as descriptive evidence. Annotation-inherited fish grades and experimental MobileSAM masks do not supply independent expert grade agreement or verified defect-cause labels. Native pixel lengths lack physical scale calibration.

## Figure 59: Paired parent-rectangle and owned-mask area readouts in records with reliable native size.

- Files: [bbox_vs_mask_area_readouts.png](04_Feature_Analysis/Morphological_Features/bbox_vs_mask_area_readouts.png), [SVG](04_Feature_Analysis/Morphological_Features/bbox_vs_mask_area_readouts.svg), [data](04_Feature_Analysis/Morphological_Features/bbox_vs_mask_area_readouts.csv)
- Evidence: descriptive paired measurement comparison
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json

A bounding rectangle includes background and a silhouette follows visible support. The area difference is a measurement comparison, not mask IoU accuracy or a controlled grading ablation.

## Figure 60: Paired development regression before/after correcting transverse-width normals on identical masks.

- Files: [same_mask_width_repair.png](07_Ablation_Study/same_mask_width_repair.png), [SVG](07_Ablation_Study/same_mask_width_repair.svg), [data](07_Ablation_Study/same_mask_width_repair.csv)
- Evidence: development evidence
- Sources: Thesis/sardinella-lemuru-ml/results/qa/features1_execution_20261117/csv23_saved_mask_geometry_comparison.json

The repair removes inflated longitudinal transects: Fish 1 changes from 1748 to 425.5 px, Fish 7 from 1390.5 to 417.5 px. This verifies a geometry correction on two cases and does not measure grading accuracy.

## Figure 61: Parameter counts from the loaded three Model 2 inference networks.

- Files: [model2_parameter_counts.png](09_Computational_Performance/model2_parameter_counts.png), [SVG](09_Computational_Performance/model2_parameter_counts.svg), [data](09_Computational_Performance/model2_parameter_counts.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json

Parameter count measures stored learned coefficients, not FLOPs, peak memory or measured deployment efficiency. CPU timings are reported separately.

## Figure 62: Mean model predict wall times on 332 development images, CPU FP32, four threads and three warmups.

- Files: [model1_cpu_adapter_latency.png](09_Computational_Performance/model1_cpu_adapter_latency.png), [SVG](09_Computational_Performance/model1_cpu_adapter_latency.svg), [data](09_Computational_Performance/model1_cpu_adapter_latency.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

These fresh CPU wall times differ in hardware and scope from historical GPU inference-stage means. They exclude image decode, Model 2, grading, tracking and UI.

## Figure 63: Recall stratified by whether any pair of ground-truth boxes has IoU at least 0.10.

- Files: [model1_box_overlap_proxy_recall.png](08_Error_Analysis/model1_box_overlap_proxy_recall.png), [SVG](08_Error_Analysis/model1_box_overlap_proxy_recall.svg), [data](08_Error_Analysis/model1_box_overlap_proxy_recall.csv)
- Evidence: development evidence
- Sources: THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_truth.json; THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json

This is an analysis-defined rectangle-overlap screen, not adjudicated physical overlap severity. Single-fish strata exist only when supported by actual labels.

