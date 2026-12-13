# Model 2: three-checkpoint mask comparison

## Scope and principal findings

The actual three supplied checkpoints were evaluated on the same 150 prepared test images with 2,039 annotated instances. This is a **provisional common test split**, not a verified independent test. The source grouping is explicitly provisional, and complete original training membership and specimen identity for all models are unavailable. The prepared train/validation/test files have no identical SHA-256 image bytes across splits, but this does not exclude shared fish, altered photographs or earlier training exposure.

At confidence 0.25 and mask IoU 0.50, the highest measured F1 is YOLO26, highest precision is YOLO26, and highest recall is ResNet50. The highest COCO mask AP50–95 is YOLO26; the fastest observed CPU image processing wall time in this particular sequential run is YOLO26. These describe this split and protocol, not an independently established deployment winner. A real-time recommendation requires a representative conveyor replay, measured end-to-end latency and a verified independent test.

## Common dataset, mappings, and methodology

The test has 12 grade/part combinations: Grade A, Grade B, Grade C and Rejected, each with Body, Head and Tail. All checkpoints' class names were verified. EfficientNet and ResNet are Torchvision state dictionaries restored with their saved Mask R-CNN architecture definitions; YOLO is an Ultralytics segmentation model. R-CNN labels 1–12 and YOLO labels 0–11 were mapped to identical COCO category IDs 1–12. The provided files were loaded without training or changing their bytes.

Every checkpoint processed the same original images at a requested 1024-pixel setting with batch one on CPU. The architecture-specific resize/letterbox and output filtering are retained. Model output was saved from confidence 0.001, with a maximum of 100 detections and NMS setting 0.70. The fixed operating-point counts use confidence ≥0.25, mask IoU ≥0.50 and greedy score-ordered one-to-one matching. Masks use original-image coordinates and binarization at probability >0.5 for Torchvision. These are raw instance masks, not bounding boxes.

COCO mask AP uses class-aware matching and IoU thresholds 0.50 through 0.95, 101 recall points and up to 100 detections. Box AP is evaluated separately. Precision, recall, F1 and rates are class-aware micro metrics at the fixed threshold. Mean matched IoU and Dice are averages over correctly classified, matched predictions at that threshold; they exclude misses and false positives, so they are conditional localization measures rather than full-set segmentation accuracy. No classification accuracy or true-negative count is reported: the space of possible background masks is not finite in this detector task.

| Model | Precision | Recall | F1 | Mask AP50 | Mask AP75 | Mask AP50–95 | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| YOLO26 | 0.7489 | 0.8014 | 0.7742 | 0.6917 | 0.5783 | 0.5147 | 1,634 | 548 | 405 |
| ResNet50 | 0.4785 | 0.8038 | 0.5999 | 0.6349 | 0.5256 | 0.4606 | 1,639 | 1,786 | 400 |
| EfficientNet | 0.5570 | 0.7504 | 0.6394 | 0.6189 | 0.4863 | 0.4348 | 1,530 | 1,217 | 509 |


False detection rate is FP/(TP+FP); missed detection rate is FN/(TP+FN). The raw workbook includes both rates, per-class precision, recall, F1, support and mask AP, box AP, and confidence curves. Scores are proportions. Differences are descriptive, not estimates of generalization to new fish or locations. Source-specific resizing, candidate generation, native NMS, and the shared 100-detection limit remain possible sources of difference.

## Confusion matrices and errors

The matrices use **class-agnostic** one-to-one matching by mask IoU, in descending confidence order. Rows are ground-truth classes; columns are predicted classes. A matched mask with a different grade/part becomes an off-diagonal count. Unmatched ground truth maps to the Background prediction column; unmatched predictions map to the Background actual row. The Background/Background cell is undefined. In normalized matrices each actual class row sums to 100%; the background row is deliberately N/A because a true-negative denominator is undefined. All versions share color scales. Matrix diagonal values can differ from the class-aware TP counts in the performance table: the two matching rules answer different questions.

- **YOLO26:** 1,597 diagonal associations, 328 off-diagonal associations, 257 unmatched predictions, and 114 unmatched truth masks. Most common off-diagonal associations: Grade_B_Body → Grade_C_Body (28), Grade_B_Head → Grade_C_Head (24), Grade_B_Tail → Grade_C_Tail (23).
- **ResNet50:** 1,380 diagonal associations, 559 off-diagonal associations, 1,486 unmatched predictions, and 100 unmatched truth masks. Most common off-diagonal associations: Grade_A_Head → Grade_C_Head (66), Grade_A_Tail → Grade_B_Tail (54), Grade_A_Tail → Grade_C_Tail (40).
- **EfficientNet:** 1,407 diagonal associations, 551 off-diagonal associations, 789 unmatched predictions, and 81 unmatched truth masks. Most common off-diagonal associations: Grade_C_Head → Grade_A_Head (82), Grade_B_Head → Grade_A_Head (68), Grade_C_Body → Grade_A_Body (62).

An unmatched prediction is a false positive relative to the supplied annotations; it may reflect a duplicate, a wrong or incomplete annotation, or a nonmatching predicted mask. An off-diagonal association is a localization-based class confusion, not independent proof that the predicted quality grade is biologically wrong. The raw confusion CSVs preserve every class pair and the background row/column.

## Per-class analysis

- **YOLO26:** strongest measured class F1 is Grade_A_Head (0.893); lowest class recall is Rejected_Head (0.259, support 27). Its fixed-threshold counts are 1,634 TP, 548 FP and 405 FN.
- **ResNet50:** strongest measured class F1 is Grade_A_Body (0.744); lowest class recall is Rejected_Head (0.222, support 27). Its fixed-threshold counts are 1,639 TP, 1,786 FP and 400 FN.
- **EfficientNet:** strongest measured class F1 is Grade_A_Body (0.730); lowest class recall is Grade_C_Head (0.321, support 137). Its fixed-threshold counts are 1,530 TP, 1,217 FP and 509 FN.

Per-class bar graphs show class-specific precision, recall, F1 and COCO mask AP50–95. Review class support before interpreting rankings: the data do not establish equal class difficulty or equal uncertainty. Parts and grades co-occur, so per-class AP/F1 alone cannot isolate the cause of an error. The supplied masks, not an external expert boundary study, are the reference.

## Computing, training and suitability

The checkpoint sizes are 138.396 MB for YOLO26, 184.142 MB for ResNet50 and 166.608 MB for EfficientNet. The corresponding parameter counts are 11,444,396; 45,939,613; and 41,428,909. CPU wall time includes image decoding, model prediction, mask pasting and RLE encoding; the first saved image was run separately and no controlled warmup or idle-machine guarantee was made. The recorded speed is not camera-to-display latency, GPU latency, or proven conveyor FPS. Separate preprocessing/forward/postprocessing time, peak RAM/VRAM, utilization and energy were not measured. User training was not stopped or moved, so contention can affect timing. Performance may change on target hardware.

The EfficientNet checkpoint identifies best epoch 14 and the ResNet50 checkpoint best epoch 2; the YOLO checkpoint records best epoch 17. They are best snapshots by their saved validation policies, not necessarily the latest training epoch or completed training runs. Their validation and training histories have different provenance and cannot establish a fair convergence comparison. Historical validation metrics remain in `checkpoint_audit.json` and are not substituted for test results. Complete comparable training durations and losses are N/A.

The model with highest F1 here, **YOLO26**, is the leading candidate for this particular threshold and provisional dataset. The AP leader **YOLO26** is the mask-ranking leader across thresholds, and the observed CPU time leader **YOLO26** is the speed candidate in this run. These may differ. The evidence does not justify asserting a final deployment winner, best overlap performance, or best model for real-time rejection grading. Select a candidate after independent specimen/session-separated testing, threshold selection on separate validation data, and repeated end-to-end conveyor benchmarks that include grading and UI.

## Graphs and examples

Metric bars show fixed-threshold P/R/F1 and distinct mask/box AP; the IoU and Dice graphs apply only to correctly matched masks. TP, FP, FN and rate graphs show the error tradeoff. Curves show the effect of confidence without tuning an operating threshold on the test split. Individual and side-by-side confusion matrices show localization-based cross-class associations and background errors. Per-class bars display scores and support is recorded in the workbook. CPU wall time and reciprocal throughput include decoding and RLE; file size and parameter graphs show footprint rather than RAM or VRAM.

The four segmentation panels are selected deterministically from the two lowest and two highest mean per-image model F1 scores, rather than by visual preference. Each shows original image, ground truth and all three predicted mask overlays. Colors and numeric class IDs identify categories, and predicted labels include confidence. These examples illustrate both success and failure; they are not a statistical study of lighting, pose, object overlap or fish quality. No independently annotated condition strata were provided, so claims about those specific conditions are N/A.

## Reproducibility and limitations

`12_Evaluation_Scripts` contains the checkpoint inventory, exact-byte split audit, CPU prediction and evaluation scripts. Original checkpoints and datasets were preserved. Full original-pixel RLE predictions, operating-point tables, per-class and per-image metrics, and matrix CSVs are saved in `11_Raw_CSV_Data`. The three input checkpoints' SHA-256 hashes are recorded in `checkpoint_audit.json`; verification after evaluation is in the validation receipt. Source models' class mapping, reference dimensions, package versions and the 150-image membership must remain fixed to reproduce these results. This analysis cannot establish specimen independence, rejection-grade ground-truth validity, or live conveyor suitability.
