from pathlib import Path
import json,pandas as pd,numpy as np
O=Path(__file__).resolve().parents[1];D=O/'11_Raw_CSV_Data';metrics=pd.read_csv(D/'overall_metrics.csv').set_index('model');pc=pd.read_csv(D/'per_class_metrics.csv');audit=json.loads((O/'12_Evaluation_Scripts/checkpoint_audit.json').read_text(encoding='utf8'));split=json.loads((O/'12_Evaluation_Scripts/split_audit.json').read_text(encoding='utf8'))
fmt=lambda x:f'{x:.4f}'
table='| Model | Precision | Recall | F1 | Mask AP50 | Mask AP75 | Mask AP50–95 | TP | FP | FN |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n'
for model,r in metrics.iterrows():table+=f'| {model} | {fmt(r.precision)} | {fmt(r.recall)} | {fmt(r.F1)} | {fmt(r.mask_mAP50)} | {fmt(r.mask_mAP75)} | {fmt(r.mask_mAP50_95)} | {int(r.TP):,} | {int(r.FP):,} | {int(r.FN):,} |\n'
best={k:metrics[k].idxmax() for k in ['precision','recall','F1','mask_mAP50','mask_mAP75','mask_mAP50_95','mean_matched_mask_IoU']};fast=metrics['mean_wall_seconds_decode_and_RLE'].idxmin()
details=[]
for model in metrics.index:
    x=pc[pc.model==model];weak=x.sort_values('recall').iloc[0];strong=x.sort_values('F1',ascending=False).iloc[0]
    details.append(f"- **{model}:** strongest measured class F1 is {strong['class']} ({strong.F1:.3f}); lowest class recall is {weak['class']} ({weak.recall:.3f}, support {int(weak.support)}). Its fixed-threshold counts are {int(metrics.loc[model,'TP']):,} TP, {int(metrics.loc[model,'FP']):,} FP and {int(metrics.loc[model,'FN']):,} FN.")
matrix_text=[]
for key,label in [('yolo','YOLO26'),('resnet','ResNet50'),('efficientnet','EfficientNet')]:
    m=pd.read_csv(D/f'{key}_confusion_counts.csv',index_col=0);m=m.loc[m.index,m.index];diag=sum(m.iloc[i,i] for i in range(12));off=m.iloc[:12,:12].to_numpy().sum()-diag
    pairs=[]
    for i in range(12):
        for j in range(12):
            if i!=j and m.iloc[i,j]>0:pairs.append((int(m.iloc[i,j]),m.index[i],m.columns[j]))
    pairs.sort(reverse=True);summary=', '.join(f'{a} → {b} ({n})' for n,a,b in pairs[:3]) if pairs else 'none'
    matrix_text.append(f'- **{label}:** {diag:,} diagonal associations, {off:,} off-diagonal associations, {int(m.iloc[12,:12].sum()):,} unmatched predictions, and {int(m.iloc[:12,12].sum()):,} unmatched truth masks. Most common off-diagonal associations: {summary}.')
report=f'''# Model 2: three-checkpoint mask comparison

## Scope and principal findings

The actual three supplied checkpoints were evaluated on the same 150 prepared test images with 2,039 annotated instances. This is a **provisional common test split**, not a verified independent test. The source grouping is explicitly provisional, and complete original training membership and specimen identity for all models are unavailable. The prepared train/validation/test files have no identical SHA-256 image bytes across splits, but this does not exclude shared fish, altered photographs or earlier training exposure.

At confidence 0.25 and mask IoU 0.50, the highest measured F1 is {best['F1']}, highest precision is {best['precision']}, and highest recall is {best['recall']}. The highest COCO mask AP50–95 is {best['mask_mAP50_95']}; the fastest observed CPU image processing wall time in this particular sequential run is {fast}. These describe this split and protocol, not an independently established deployment winner. A real-time recommendation requires a representative conveyor replay, measured end-to-end latency and a verified independent test.

## Common dataset, mappings, and methodology

The test has 12 grade/part combinations: Grade A, Grade B, Grade C and Rejected, each with Body, Head and Tail. All checkpoints' class names were verified. EfficientNet and ResNet are Torchvision state dictionaries restored with their saved Mask R-CNN architecture definitions; YOLO is an Ultralytics segmentation model. R-CNN labels 1–12 and YOLO labels 0–11 were mapped to identical COCO category IDs 1–12. The provided files were loaded without training or changing their bytes.

Every checkpoint processed the same original images at a requested 1024-pixel setting with batch one on CPU. The architecture-specific resize/letterbox and output filtering are retained. Model output was saved from confidence 0.001, with a maximum of 100 detections and NMS setting 0.70. The fixed operating-point counts use confidence ≥0.25, mask IoU ≥0.50 and greedy score-ordered one-to-one matching. Masks use original-image coordinates and binarization at probability >0.5 for Torchvision. These are raw instance masks, not bounding boxes.

COCO mask AP uses class-aware matching and IoU thresholds 0.50 through 0.95, 101 recall points and up to 100 detections. Box AP is evaluated separately. Precision, recall, F1 and rates are class-aware micro metrics at the fixed threshold. Mean matched IoU and Dice are averages over correctly classified, matched predictions at that threshold; they exclude misses and false positives, so they are conditional localization measures rather than full-set segmentation accuracy. No classification accuracy or true-negative count is reported: the space of possible background masks is not finite in this detector task.

{table}

False detection rate is FP/(TP+FP); missed detection rate is FN/(TP+FN). The raw workbook includes both rates, per-class precision, recall, F1, support and mask AP, box AP, and confidence curves. Scores are proportions. Differences are descriptive, not estimates of generalization to new fish or locations. Source-specific resizing, candidate generation, native NMS, and the shared 100-detection limit remain possible sources of difference.

## Confusion matrices and errors

The matrices use **class-agnostic** one-to-one matching by mask IoU, in descending confidence order. Rows are ground-truth classes; columns are predicted classes. A matched mask with a different grade/part becomes an off-diagonal count. Unmatched ground truth maps to the Background prediction column; unmatched predictions map to the Background actual row. The Background/Background cell is undefined. In normalized matrices each actual class row sums to 100%; the background row is deliberately N/A because a true-negative denominator is undefined. All versions share color scales. Matrix diagonal values can differ from the class-aware TP counts in the performance table: the two matching rules answer different questions.

{chr(10).join(matrix_text)}

An unmatched prediction is a false positive relative to the supplied annotations; it may reflect a duplicate, a wrong or incomplete annotation, or a nonmatching predicted mask. An off-diagonal association is a localization-based class confusion, not independent proof that the predicted quality grade is biologically wrong. The raw confusion CSVs preserve every class pair and the background row/column.

## Per-class analysis

{chr(10).join(details)}

Per-class bar graphs show class-specific precision, recall, F1 and COCO mask AP50–95. Review class support before interpreting rankings: the data do not establish equal class difficulty or equal uncertainty. Parts and grades co-occur, so per-class AP/F1 alone cannot isolate the cause of an error. The supplied masks, not an external expert boundary study, are the reference.

## Computing, training and suitability

The checkpoint sizes are 138.396 MB for YOLO26, 184.142 MB for ResNet50 and 166.608 MB for EfficientNet. The corresponding parameter counts are 11,444,396; 45,939,613; and 41,428,909. CPU wall time includes image decoding, model prediction, mask pasting and RLE encoding; the first saved image was run separately and no controlled warmup or idle-machine guarantee was made. The recorded speed is not camera-to-display latency, GPU latency, or proven conveyor FPS. Separate preprocessing/forward/postprocessing time, peak RAM/VRAM, utilization and energy were not measured. User training was not stopped or moved, so contention can affect timing. Performance may change on target hardware.

The EfficientNet checkpoint identifies best epoch 14 and the ResNet50 checkpoint best epoch 2; the YOLO checkpoint records best epoch 17. They are best snapshots by their saved validation policies, not necessarily the latest training epoch or completed training runs. Their validation and training histories have different provenance and cannot establish a fair convergence comparison. Historical validation metrics remain in `checkpoint_audit.json` and are not substituted for test results. Complete comparable training durations and losses are N/A.

The model with highest F1 here, **{best['F1']}**, is the leading candidate for this particular threshold and provisional dataset. The AP leader **{best['mask_mAP50_95']}** is the mask-ranking leader across thresholds, and the observed CPU time leader **{fast}** is the speed candidate in this run. These may differ. The evidence does not justify asserting a final deployment winner, best overlap performance, or best model for real-time rejection grading. Select a candidate after independent specimen/session-separated testing, threshold selection on separate validation data, and repeated end-to-end conveyor benchmarks that include grading and UI.

## Graphs and examples

Metric bars show fixed-threshold P/R/F1 and distinct mask/box AP; the IoU and Dice graphs apply only to correctly matched masks. TP, FP, FN and rate graphs show the error tradeoff. Curves show the effect of confidence without tuning an operating threshold on the test split. Individual and side-by-side confusion matrices show localization-based cross-class associations and background errors. Per-class bars display scores and support is recorded in the workbook. CPU wall time and reciprocal throughput include decoding and RLE; file size and parameter graphs show footprint rather than RAM or VRAM.

The four segmentation panels are selected deterministically from the two lowest and two highest mean per-image model F1 scores, rather than by visual preference. Each shows original image, ground truth and all three predicted mask overlays. Colors and numeric class IDs identify categories, and predicted labels include confidence. These examples illustrate both success and failure; they are not a statistical study of lighting, pose, object overlap or fish quality. No independently annotated condition strata were provided, so claims about those specific conditions are N/A.

## Reproducibility and limitations

`12_Evaluation_Scripts` contains the checkpoint inventory, exact-byte split audit, CPU prediction and evaluation scripts. Original checkpoints and datasets were preserved. Full original-pixel RLE predictions, operating-point tables, per-class and per-image metrics, and matrix CSVs are saved in `11_Raw_CSV_Data`. The three input checkpoints' SHA-256 hashes are recorded in `checkpoint_audit.json`; verification after evaluation is in the validation receipt. Source models' class mapping, reference dimensions, package versions and the 150-image membership must remain fixed to reproduce these results. This analysis cannot establish specimen independence, rejection-grade ground-truth validity, or live conveyor suitability.
'''
(O/'Model_2_Analysis_Report.md').write_text(report,encoding='utf8')
readme='''# Model 2 comparative analysis

Start with `Model_2_Analysis_Report.md`, `Model_2_Comparison.xlsx`, and the graphs in the numbered folders. Each graph is provided as a 300-DPI PNG and SVG. The confusion matrix uses actual rows and predicted columns, class-agnostic one-to-one mask matching at 0.50 IoU, confidence 0.25, and an undefined true-negative background cell. The test split is provisional, not established independent.

Predictions are saved as original-resolution COCO RLE in `11_Raw_CSV_Data`. The exact checkpoint and split audits, CPU-only inference, analysis and visualization scripts are in `12_Evaluation_Scripts`. Re-run with Python 3.14, PyTorch, Torchvision, Ultralytics 8.4.223, pycocotools, OpenCV, pandas, matplotlib and openpyxl. `run_all.py` performs inference without training, followed by `analyze.py`, `visualize_examples.py`, `write_report.py`, and `verify.py`. The original weights and datasets are never overwritten.
'''
(O/'README.md').write_text(readme,encoding='utf8');print('Report written')
