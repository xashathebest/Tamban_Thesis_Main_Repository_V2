# Model comparison and results discussion

Evidence snapshot: December 1, 2026 (America/New_York). Numerical proportions use a 0–1 scale; percentages are stated explicitly. Blank numerical fields are unavailable, never zero.

## Study scope and evidence hierarchy

This analysis treats checkpoint bytes, executed training histories, actual annotation files and saved predictions as primary repository evidence. Narrative documents explain provenance but do not override newer checkpoints or active configuration. Synthetic unit-test fixtures, placeholder tables and smoke outputs are excluded from accuracy claims. `12_Raw_Evaluation_Data/source_fingerprints.csv` records evidence hashes; `all_weight_artifacts.csv` includes every discovered weight-like file and flags test fixtures.

The analysis contains three different evaluation scopes: fresh within-cohort development detection comparisons, historical training/development records, and historical integrated fish-level safeguard regressions. None is a prospective independent biological-quality study. Training exposure, repeated source groups, incomplete specimen identities and sparse classes constrain all generalization interpretations.

## Model 1: V1, V2 and V3

### Common-cohort comparison

All three existing YOLO26s checkpoints were evaluated on the V3 development validation membership: 332 images and 2,501 whole-fish boxes. V1's source label `item` is treated as the single parent-object class; V2/V3 use `Fish`. Evaluation uses requested image size 768, batch-one predict calls, CPU FP32, four PyTorch threads, prediction floor 0.001, fixed P/R/F1 confidence 0.70, NMS IoU 0.70 and maximum 132 detections. Matching is class-aware greedy IoU 0.50; AP averages 101 recall levels at IoU 0.50:0.05:0.95. No thresholds were optimized on these results.

| model | Precision | Recall | F1 | mAP50 | mAP50_95 |
| --- | --- | --- | --- | --- | --- |
| V1 | 0.8367 | 0.0820 | 0.1493 | 0.4259 | 0.2082 |
| V2 | 0.9570 | 0.5698 | 0.7143 | 0.8923 | 0.7013 |
| V3 | 0.9729 | 0.6449 | 0.7757 | 0.9289 | 0.7533 |


V3 retains high precision while recovering more fish than V2 at the fixed confidence. Fresh counts are V1 TP=205/FP=40/FN=2,296, V2 TP=1,425/FP=64/FN=1,076, and V3 TP=1,613/FP=45/FN=888. The common comparison therefore supports V3 over V1/V2 for this operating point and development cohort. V1's low recall at 0.70 should not be conflated with its original native validation P/R: the checkpoint, cohort and operating point differ.

The results do not establish uniform improvement. Every common-cohort image contains multiple fish, so single-fish performance is unavailable. An explicitly descriptive overlap screen divides images by whether any two truth rectangles have IoU >=0.10: V2 recall is 0.7268 and V3 recall 0.5979 on 30 low-overlap images; on the other 302 images V2 recall is 0.5566 and V3 recall 0.6489. This proxy does not measure visible occlusion severity, but it demonstrates a stratum where aggregate improvement does not carry over. A controlled independent scene study is needed before attributing the gain to overlap handling.

### Historical comparisons and the V3 selection

The earlier V1/V2 table evaluates their shared 295-image V2 validation cohort, with native mAP50–95 0.2611 and 0.8623. The later recorded V2/V3 comparison uses 332 different development images, confidence 0.70 and GPU inference-stage timing: precision 0.9570/0.9729, recall 0.5694/0.6449, F1 0.7140/0.7757 and native mAP50–95 0.6855/0.7302. Those values cannot be combined into one historical three-version ranking. Fresh AP in the common table is computed from saved predictions using the documented 101-point routine and differs from Ultralytics-native AP; it is not a newly established improvement over the historical AP implementation. Fresh V2 differs by one IoU-boundary match from the historical GPU result; V3 fixed-confidence counts agree exactly.

The historical V2/V3 record shows 189 additional true positives, 19 fewer false positives, 189 fewer misses and 0.807 ms more mean GPU inference-stage time for V3. Its capture-date table attributes most recall gain to November 6 captures. On September 2 captures, recall stays near 0.50 despite improved precision. The repository activation metadata explicitly records V3 selection and preserves V2 for rollback. Those are sufficient grounds to explain the development selection, with no claim of external superiority.

### Training and dataset evolution

V1, V2 and V3 retain 70, 241 and 29 recorded epochs in their checkpoints. Stripped checkpoint `epoch=-1` is not a training-epoch count; the embedded history is used instead. V2 configured 350 epochs and selected its best recorded validation AP near epoch 197; V3 configured 30 fine-tuning epochs from V2, with patience 10. Native objective components and version-specific validation trajectories are plotted separately. V1 `val=False` in its training arguments limits interpretation of its logged validation trajectory.

The V2 audit records 1,964 cleaned images, 23,198 whole-fish boxes and grouped train/validation/test counts 1,374/295/295. V3 has 2,258 images, 12,403 boxes and train/validation counts 1,926/332 after 13 image exclusions. This is a change in sources, density and cleanup; it is not a simple increase in independent fish observations. V1's original training membership is not locally verifiable from its Colab path. Augmentation settings and model/data paths are preserved in `checkpoint_training_provenance.csv`; realized augmentation frequencies are unavailable.

## Model 2: actual architecture and task comparison

The deployed r03 families are EfficientNetV2-M/FPN/RetinaNet, Faster R-CNN ResNet50-FPN V2 and YOLO26m. All three predict 12 combinations of grade and anatomical part. EfficientNet here is a backbone for object detection, not a standalone whole-image classifier. The retained YOLO26n segmentation experiment and unfinished EfficientDet-D3/YOLOv8n-seg canonical experiment are separate historical branches. Their `not_trained` placeholders do not describe the trained r03 checkpoints.

### Common development validation

| model | Precision | Recall | F1 | mAP50 | mAP50_95 | latency_ms | FPS_adapter |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EfficientNet | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 2624.5859 | 0.3810 |
| RCNN | 0.7223 | 0.8267 | 0.7664 | 0.7897 | 0.4292 | 2535.0121 | 0.3945 |
| YOLO | 0.7413 | 0.7991 | 0.7681 | 0.7680 | 0.3916 | 382.7569 | 2.6126 |


### Common development test

| model | Precision | Recall | F1 | mAP50 | mAP50_95 | latency_ms | FPS_adapter |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EfficientNet | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 3146.9912 | 0.3178 |
| RCNN | 0.4648 | 0.6032 | 0.5221 | 0.5679 | 0.3507 | 2772.4738 | 0.3607 |
| YOLO | 0.5047 | 0.5530 | 0.5261 | 0.5430 | 0.3144 | 390.9174 | 2.5581 |


All models use the same local export images, supplied box annotations, source-class mapping, requested 768 input setting and fixed operating confidence 0.25. Common metrics cap output at 100 detections/image. Macro metrics average only classes with ground truth; F1 is the mean of per-class F1, while support-weighted P/R/F1 are reported separately. PR/confidence curves are micro metrics and must be labeled accordingly. Class-agnostic confusion matching is a separate diagnostic from class-aware AP matching.

Production adapters retain their own internal preprocessing and postprocessing. Torchvision resizes the short side to the registry size with a maximum-side constraint; YOLO uses its own letterbox path. Faster R-CNN retains its native ROI score floor (normally 0.05), while the prediction request and other branches use a 0.001 floor; native NMS/top-k behavior also differs. Consequently this is a comparison of deployed adapter/checkpoint behavior under common reporting, not a fully normalized architecture experiment. Low-confidence PR/AP below a native filter cannot recover filtered boxes. These differences are not changed in production or silently equalized.

On test, Faster R-CNN has higher AP and recall, YOLO has slightly higher mean per-class F1 and lower measured CPU latency. The feature/part split matters: detection scores cannot be substituted for the final fish grade. Test has no Grade A and only four Grade B part annotations, so support-weighted performance is dominated by Class C and Rejected. Per-class N/A entries expose that missing evidence.

The EfficientNet checkpoint loads successfully but emits no detections at the retained adapter output floor in either split. Its embedded development record already has zero AP and TP with 2,204 missed instances, and its selected epoch is 2. This makes the present checkpoint ineffective on these cohorts. It does not determine whether the architecture could succeed with a complete, verified training run. The Faster R-CNN checkpoint stores selected epoch 30 and development AP, but neither Torchvision checkpoint stores a complete loss/time history. Selected epochs must not be mistaken for total completed epochs or duration. YOLO retains a 70-epoch training history.

The registry default Model 2 is YOLO, while `configs/active_model.json` selects Faster R-CNN. The measured AP/recall-versus-latency tradeoff makes both plausible development choices for different constraints; current records do not establish a universally optimal or independently validated final architecture. No three-way common fish-level grading study or repeated-seed uncertainty is claimed.

## Feature measurement, approval and lifecycle

The package includes both the historical 11,618 part-feature rows / 891 source-grade Body aggregates and the corrected whole-fish archive of 1,471 annotated fish instances from 337 original source images. The latter preserves annotation-inherited grades, source groups, experimental MobileSAM ownership, native geometry and normalized feature protocols. The archived study also has 12 reviewed learning examples; they are distinct from independent holdout truth. Mask correctness was not manually adjudicated, and source/physical specimen independence is unknown.

Native supported length, full-silhouette transverse width, height/width and width/length ratios, owned area, median width and profile variation are measured in pixels or dimensionless ratios. They do not establish physical centimeters. Full-silhouette width can include fins and must not be called verified Body-tissue width. Rectangle/mask area plots compare support definitions, not segmentation accuracy. The corrected normals regression uses identical masks: Fish 1 maximum width changes 1,748 to 425.5 px, and Fish 7 changes 1,390.5 to 417.5 px. Such a correction verifies metrology behavior on two cases, not population accuracy.

Yellow/brown/dark fractions, relative chromaticity, HSV/Lab and texture statistics are implemented measurements. Dark-line candidates have counts, lengths and areas, but no independent crack-cause or severity annotations. Candidate frequency is therefore not verified crack incidence. Feature distributions and Spearman correlations are descriptive; source/grade aggregation reduces repeated-instance weighting but does not remove lighting, camera, pose or source confounding. No feature-importance ranking is manufactured from correlations or configured weights.

### Current calibration decisions

| feature | records | source_groups | brier_gain | ci90_low | ci90_high | calibration_validated |
| --- | --- | --- | --- | --- | --- | --- |
| size | 49 | 19 | -0.0119 | -0.0823 | 0.0588 | False |
| crack | 77 | 21 | 0.0053 | -0.0003 | 0.0163 | False |
| color | 77 | 21 | 0.1287 | -0.0114 | 0.2335 | False |
| texture | 77 | 21 | 0.0250 | -0.0288 | 0.0795 | False |


Each 90% source-bootstrap interval includes zero. Size has a negative observed gain after the width correction. All four `enabled` and `calibration_validated` flags are false in the active artifact. Configured overall allocations are Model 2 0.70, size 0.15 and cracks/color/texture 0.05 each; those allocations are not actual applied importance. Unavailable/ineligible support is excluded and eligible support follows the implemented normalization and gates. Other independent anatomical rejection and ownership rules remain separate; a zero auxiliary contribution does not mean no anatomical rule can affect a verdict.

Internally, the Model 2 anatomical weights are Body 0.50, Head 0.30 and Tail 0.20. `tail_optional_v1` requires Body and Head; an unavailable Tail redistributes weights to 0.625/0.375/0, without inventing a Tail score. Confidence support is not calibrated physical-quality probability. Missing Tail detection does not prove an absent, intact or damaged physical Tail. Requiring Head may increase abstentions, and unobserved damaged Tails may change false acceptance; there is no independent paired accuracy study quantifying either effect.

## Integrated final grading and failure accounting

The most recent archived width-repair safeguard regression contains 100 annotation-linked fish in 17 source images: one Class B, 43 Class C and 56 Rejected, with no Class A. Dataset-owner confirmation supplies fish-grade interpretation of consistent part labels. Geometry-only matches link pipeline detections to the annotation-derived fish anchors. This authority differs from blinded independent expert adjudication; unresolved identities remain explicit.

The confusion table yields 45 correct automatic verdicts, 24 Ungraded and 31 Undetected/unresolved. Correctness over all labeled fish is 45%, matched detection coverage is 69%, and automatic grading among matched fish is 45/69 = 65.22%. Automatic grading over all truth fish is 45%. The baseline and improved safeguards have identical outcomes in this archive. There are 48 additional unmatched predictions: six Class C, five Rejected and 37 Ungraded. An unmatched prediction is an unresolved extra, not automatically a proven duplicate or a correctly graded fish.

Including grade-bearing unmatched extras as false positives yields Class C precision/recall/F1 0.7500/0.4186/0.5373 and Rejected 0.8438/0.4821/0.6136. The single Class B fish is missed and has zero recall; Class A metrics are N/A. The 100% selective correctness on the 45 truth-matched automatic verdicts omits abstentions, misses and extras, and cannot be presented as overall grading accuracy. False rejection among truth-matched nonrejected fish is zero in this small archive, but five unmatched Rejected predictions remain outside that denominator. Twenty-nine rejected truth fish do not receive a Rejected outcome; these are misses/abstentions, not necessarily false accepted grades.

The operational database separately holds 95 persisted prediction records. Its grade distribution is:

| grade | records |
| --- | --- |
| Ungraded | 93 |
| Class C | 2 |


These operational sessions may reuse development specimens; they are not independent observations or accuracy labels. One saved manual review is insufficient for expert-agreement measurement. Neither the historical pipeline confusion nor the operational history is a new live replay of the present V3 plus active Faster R-CNN configuration.

## Error analysis and computational limits

Missed detections dominate Model 1 error at confidence 0.70. Acquisition-date differences and the low-overlap stratum show nonuniform behavior. Low-confidence part filtering, crop truncation, frame clipping, shared mask pixels, ambiguous ownership and missing required Head/Body evidence are documented reasons for withheld grade support. The repository contains real-image development diagnostics for these cases; without independent ownership and defect labels, their event frequencies cannot be called association accuracy or defect sensitivity.

The fresh CPU adapter times exclude load, decode, tracking, grading, mask extraction, I/O and UI. Historical V2/V3 times are GPU inference-stage-only values and are not directly comparable to CPU wall time. File size and parameter count do not measure peak RAM/VRAM, FLOPs, energy or browser display FPS. The historical one-frame replay invokes Model 2 zero times and cannot establish end-to-end throughput. Native training durations exist for logged YOLO histories, with architecture-specific hardware and run settings; two missing Torchvision durations remain N/A.

## Ablation evidence

| comparison | status | reason |
| --- | --- | --- |
| Bounding boxes vs segmentation masks | descriptive paired areas only | No controlled common expert fish-grade evaluation with both measurement branches. |
| With/without anatomical association | unavailable | No locked, paired real-instance ownership truth and executable saved branch results. |
| Mandatory/optional Tail | implemented policy; accuracy ablation unavailable | Policy weights are executable; independent tail-visibility/condition labels and paired video results are absent. |
| With/without width and size | historical feature exclusion; accuracy effect not established | Current size calibration fails its validation gate and is disabled. |
| With/without color | historical feature exclusion; accuracy effect not established | Current color calibration fails its validation gate and is disabled. |
| With/without defects | historical feature exclusion; accuracy effect not established | Candidate dark lines have no validated defect-cause labels; feature is disabled. |
| With/without weighted grading | unavailable | No matched equal-vote versus weighted fish-level study under locked settings. |
| With/without grade locking | unavailable | No independent annotated per-specimen temporal video and matched replay. |
| Geometry normals before/after repair | recorded controlled measurement regression | Two identical saved masks; quantitative width readouts exist, no accuracy claim. |
| Whole-fish calibration before/after | recorded safeguard regression | 100 historical annotation-linked fish; results unchanged; calibration remained excluded. |


The package reports the controlled identical-mask geometry regression and the recorded unchanged calibration safeguard comparison. It does not synthesize with/without accuracy curves for missing experiments. Source validation gates explain why color, size, texture and dark-line features remain excluded. A future controlled comparison needs specimen/session separation, fixed checkpoints and predictions, matched truth, threshold locks, abstention/error accounting and representative video before changing claims about independent accuracy.

## Chapter 4 interpretation

The development sequence improved parent-fish localization and corrected a measurable geometric artifact, while retaining explicit uncertainty when anatomy or ownership was unreliable. The common validation results favor V3 at the selected parent-detection threshold; the part models show a practical accuracy/CPU-latency tradeoff rather than universal architectural superiority. The feature study supplies quantitative grounds to withhold unsupported auxiliary grading contributions. Integrated grading coverage and error accounting remain limiting: fewer than half of the historical labeled fish receive a correct automatic grade when abstentions and unresolved detections are retained. These findings support a development-results thesis with transparent limitations, and do not support independent four-grade certification or conveyor readiness.

Primary evidence: `12_Raw_Evaluation_Data/common_model1_*`, `common_model2_*`, `checkpoint_metadata.json`, `dataset_*.csv`; `Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json`; `results/qa/features1_execution_20261117`; `configs/supporting_feature_calibration.json`; `configs/grading_engine.yaml`; `configs/weighted_support.yaml`. Individual figure captions give exact source paths.
