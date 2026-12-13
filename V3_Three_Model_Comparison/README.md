# V3 model comparison and verdict

## Verdict
YOLO26 has the highest mask AP50–95 on this test split; YOLO26 has the highest F1 at the fixed operating threshold. YOLO26 is the overall accuracy candidate because it leads both measures.
This is a provisional accuracy verdict for the available split, not proof of deployment superiority. Independence of specimens and prior training exposure is not established. Runtime and hardware efficiency require a separate controlled benchmark.

## Checkpoints and identity
All checkpoint files are under `Models _matrix`. SHA-256 hashes were recalculated for this comparison.
- YOLO26: `YOLO26_Model2_V3.pt`, 138,395,929 bytes; SHA-256 `f23802b869871043cefccbc1914fa21ea8135e5bf094d18fcef8307b15d70d3c`; 150 image records.
- ResNet50: `resnet50_maskrcnn_v3.pt`, 184,142,367 bytes; SHA-256 `483f7b850588dd04d0c89b94ff1de4faf7017662886b7b09843399528ab7a7b1`; 150 image records.
- EfficientNet: `efficientnet_maskrcnn_v3.pt`, 166,608,335 bytes; SHA-256 `058d894a8f9d456903169d458ded68cc0b97596a64aaa4022ddf0fccebe318bc`; 150 image records.

## Evaluation method
The same 150 prepared test images and 2,039 annotated instances were used, covering 12 grade/part classes. Source: `C:/Users/User/Downloads/Tamban_Training/tamban_mask_comparison_400_v3/tamban_prepared_6luue6o9/prepared/datasets/test.coco.json`. Categories are aligned to IDs 1–12. COCO AP uses class-aware matching across mask IoUs 0.50–0.95; precision, recall and F1 use confidence 0.25 and mask IoU 0.50. Candidate threshold 0.001, maximum 100 detections, NMS IoU 0.7; Mask R-CNN masks are thresholded at 0.5. Model-specific preprocessing remains in place.
The exact YOLO26 file was evaluated previously on CPU and its stored predictions reused; the two exact V3 Mask R-CNN files were evaluated for this report on an NVIDIA RTX 2050 GPU. Differences in hardware and execution time mean the stored time columns cannot support a speed ranking. No model training was performed.

| Model | Precision | Recall | F1 | Mask AP50 | Mask AP50–95 | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| YOLO26 | 0.7489 | 0.8014 | 0.7742 | 0.6917 | 0.5147 | 1634 | 548 | 405 |
| ResNet50 | 0.5375 | 0.7661 | 0.6317 | 0.6475 | 0.4709 | 1562 | 1344 | 477 |
| EfficientNet | 0.6274 | 0.7391 | 0.6787 | 0.6245 | 0.4470 | 1507 | 895 | 532 |

Precision measures the share of predicted instances that match the correct class; recall measures the share of reference instances recovered. F1 balances both. AP summarizes ranking across confidence levels; AP50–95 also tests progressively stricter mask overlap. TP/FP/FN depend on the fixed confidence and IoU.

## Per-class checks
- YOLO26: lowest recall is Rejected_Head (0.259; support 27); highest F1 is Grade_A_Head (0.893).
- ResNet50: lowest recall is Rejected_Head (0.407; support 27); highest F1 is Grade_B_Head (0.695).
- EfficientNet: lowest recall is Rejected_Head (0.296; support 27); highest F1 is Grade_A_Body (0.769).

Per-class scores and support are in `11_Raw_CSV_Data/per_class_metrics.csv`. Confusion matrices use class-agnostic mask matching and therefore differ from the class-aware TP counts. Low-support class estimates can be unstable.

## Limits and follow-up
- The split is provisional: no identical image bytes across prepared splits were reported in the earlier audit, but that does not prove distinct fish, sessions, altered photos, or absence of previous model exposure.
- Thresholds and preprocessing are fixed from the existing protocol; no confidence intervals or statistical significance tests were calculated. AP depends on the supplied annotations and category mappings.
- The two files named `*_best.pt` are different checkpoints and their results must not be substituted for the requested V3 weights.
- For a deployment decision, evaluate a new specimen/session-separated test set, select thresholds on validation data, inspect rejected-grade mistakes, and repeat a standardized end-to-end latency and resource benchmark on the target hardware.

## Files and reproducibility
`11_Raw_CSV_Data` contains predictions, metrics, per-image counts and confusion matrices. `01_Performance_Metrics`, `03_Per_Class_Analysis` and `08_Error_Analysis` contain figures. `12_Evaluation_Scripts/predict_v3.py` and `analyze_v3.py` are adapted from the prior comparison; they require the original source script and prepared dataset at the absolute paths in the scripts, Python packages from the original environment, and CUDA for the V3 runs. Prediction JSONL is resumable by image ID.
The YOLO prediction file was reused from `Model_2_Comparative_Analysis/11_Raw_CSV_Data/yolo_predictions.jsonl`. Its checkpoint hash matches the prior `checkpoint_audit.json`; the comparison protocol is documented in the prior `evaluation_protocol.json`.

## Folder guide

- `02_Confusion_Matrices`: individual and side-by-side counts and normalized matrices, with an interpretation guide.
- `04_Training_Comparison`: saved checkpoint metadata and limits of training comparisons.
- `05_Precision_Recall_Curves`: confidence and precision-recall plots.
- `06_Computational_Performance`: checkpoint file sizes and timing limitations.
- `07_Segmentation_Comparison`: four original, ground-truth and model prediction panels.
- `10_Final_Model_Recommendation`: provisional verdict and metric leaders.
- `V3_Comparison_Data.xlsx`: comparison tables, class scores, confusion matrices and checkpoint metadata.

A/B/C/Rejected grade matrices for each model and all three side by side are in `02_Confusion_Matrices/ABCR_Grade_Matrices`. They aggregate part instances, not whole fish; see that folder?s guide.
