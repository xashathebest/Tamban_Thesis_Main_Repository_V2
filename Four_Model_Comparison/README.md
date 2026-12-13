# Four requested Model 2 checkpoints: comparison

## Decision

**Provisional segmentation choice: YOLO26_Model2_V3.pt.** On the existing common V3 mask test it outperformed resnet50_maskrcnn_v3.pt in mask AP, F1, precision and recall. Among the two r03 box detectors, Faster R-CNN has higher test recall and mAP, while YOLO26m has slightly higher macro F1 and much lower measured CPU adapter latency. Their test cohort is very small and has known historical training exposure.

**A four-way winner or a model with the fewest fish marked Ungraded cannot be determined from these results.** The V3 and r03 results use different images, evaluation procedures and prediction types. Ungraded is an outcome of the complete fish-level grading pipeline, and is not the same as a missed part, false negative, or low detector recall. Fewer Ungraded outputs alone also does not guarantee more correct grades. No four-model, matched fish-level grading evaluation has been found. No model was copied as a definitive winner, and no new inference was performed.

## Requested checkpoints and verified identity

The SHA-256 of each current checkpoint matches the hash recorded in its respective archived evaluation. See checkpoint_hashes.csv for full paths, sizes and hashes. The two comparisons below report *different datasets* and should not be ranked directly against each other.

## V3 segmentation pair

150 images, 2,039 annotated part instances, 12 part-grade classes; confidence 0.25, class-aware mask matching at IoU 0.50 for precision, recall and F1. Mask AP uses IoU 0.50:0.95. Prior training exposure and specimen/session independence were not established.

| Checkpoint | Precision | Recall | F1 | Mask AP50 | Mask AP50?95 | Missed reference parts (FN) |
|---|---:|---:|---:|---:|---:|---:|
| YOLO26_Model2_V3.pt | 0.7489 | 0.8014 | 0.7742 | 0.6917 | 0.5147 | 405 |
| resnet50_maskrcnn_v3.pt | 0.5375 | 0.7661 | 0.6317 | 0.6475 | 0.4709 | 477 |

The missed part counts are class-aware part-detection errors, not Ungraded fish counts. See v3_mask_metrics.csv and ../V3_Three_Model_Comparison/README.md. In particular, the existing measurements were made on different hardware and do not establish a speed comparison.

## r03 detection pair

The common development test used 17 images, confidence 0.25, bounding-box matching at IoU 0.50, and 12 part-grade classes. Precision, recall and F1 below are macro averages across supported classes. CPU timing is adapter prediction time and excludes image loading, metrics and grading.

| Checkpoint | Macro precision | Macro recall | Macro F1 | Box mAP50 | Box mAP50?95 | CPU adapter ms/image |
|---|---:|---:|---:|---:|---:|---:|
| model2_tamban_yolo26m_partdet_r03_devbest.pt | 0.5047 | 0.5530 | 0.5261 | 0.5430 | 0.3144 | 391 |
| model2_tamban_fasterrcnn_r50fpn_v2_partdet_r03_devbest.pth | 0.4648 | 0.6032 | 0.5221 | 0.5679 | 0.3507 | 2,772 |

Faster R-CNN recovered more annotated parts on this test by macro recall; this does not demonstrate fewer Ungraded fish. The test has no Grade A parts and just four Grade B parts; 15 of 17 test images matched the historical training manifest by byte hash. See r03_box_metrics.csv, ../THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_protocol.json and ../THESIS_MODEL_ANALYSIS/EXECUTIVE_SUMMARY.md.

## What is needed to answer the Ungraded question

Run each exact checkpoint through a compatible complete fish-detection, part-association and grading pipeline on the same labeled, specimen/session-separated images, with the same evaluation protocol and thresholds fixed using validation data. Record matched fish, correct grades, incorrect grades, Ungraded, undetected fish and unmatched extra predictions, with per-grade results and confidence intervals. Confirm that each checkpoint's output format is supported by the pipeline first. A separate historical pipeline regression exists but does not compare these four checkpoints and cannot identify their relative Ungraded rates.

## Files

- checkpoint_hashes.csv: independently recomputed identities matched to archived checkpoint hashes.
- v3_mask_metrics.csv: requested V3 rows copied from the archived comparison.
- r03_box_metrics.csv: requested r03 validation and test rows copied from the archived comparison.

Analysis assembled from existing repository results; no weights or existing results were modified. The active default Python does not have PyTorch installed, and no new common four-model evaluation was run.

## Graphs for the requested pairs

See [YOLO vs YOLO](Graphs/yolo_vs_yolo.svg) and [R-CNN vs R-CNN](Graphs/rcnn_vs_rcnn.svg). The panels show separate test results and cannot establish a winner across checkpoints because their datasets and scoring methods differ. [Graph guide](Graphs/README.md).
