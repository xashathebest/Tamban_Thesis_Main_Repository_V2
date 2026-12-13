"""Write evidence-linked thesis narratives and a request coverage ledger."""
from __future__ import annotations
import importlib.metadata
import json
from pathlib import Path
import sys
import pandas as pd
from audit_repository import ROOT,OUT,RAW

T=OUT/'10_Summary_Tables'
PROJECT=ROOT/'Thesis/sardinella-lemuru-ml'

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def md(df):
    def fmt(v):
        if pd.isna(v):return 'N/A'
        if isinstance(v,float):return f'{v:.4f}'
        return str(v).replace('|','/').replace('\n',' ')
    return '| '+' | '.join(df.columns)+' |\n| '+' | '.join(['---']*len(df.columns))+' |\n'+''.join('| '+' | '.join(fmt(v) for v in row)+' |\n' for row in df.itertuples(index=False,name=None))
def write(name,text):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text.strip()+'\n',encoding='utf-8')

def coverage():
    entries=[]
    def add(section,items,status,evidence,limit=''):
        for item in items.split(';'):entries.append({'section':section,'requested_output':item,'status':status,'evidence_or_output':evidence,'limitation':limit})
    add('Model 1','Precision / recall / F1;mAP@50 and mAP@50-95;Training / validation losses;Epoch performance;Precision-recall curves;Confidence-F1 curves;Confusion matrices;False positives / false negatives;Inference speed / FPS','generated',
        '01_Model_1_Comparison; 03_Training_Analysis; 08_Error_Analysis; 09_Computational_Performance','Development cohorts; no independent specimen-level test.')
    add('Model 1','Model size / computational efficiency;Dataset size / distribution','partial','checkpoint_training_provenance.csv; model1_dataset_evolution.csv','File sizes, parameter counts and CPU timing exist; FLOPs/peak memory and V1 dataset membership are unverified.')
    add('Model 1','Single-fish detection','unavailable','model1_scene_strata.csv','All 332 common-holdout images contain multiple annotated fish.')
    add('Model 1','Multiple-fish detection','generated','model1_scene_strata.csv','332 multi-fish scenes; independence unknown.')
    add('Model 1','Overlapping conditions','partial','model1_box_overlap_proxy_recall figure','Bounding-box IoU proxy only; physical overlap/occlusion severity is not adjudicated.')
    add('Model 2','Classification accuracy','not applicable','MODEL_COMPARISON_REPORT.md','All three current r03 architectures are part detectors; EfficientNet is a RetinaNet backbone.')
    add('Model 2','Precision / recall / F1;Macro / weighted averages;Common detection mAP;Per-class performance;Confusion matrices;Inference speed','generated','model2_common_development.csv; model2_per_class.csv; 02_Model_2_Comparison','Same 32 validation / 17 test images; non-independent and severely imbalanced.')
    add('Model 2','Training / validation loss;Training convergence;Training duration','partial','YOLO training figures and checkpoint metadata','YOLO has 70 recorded epochs. Other two checkpoints retain selected epoch/development metrics, not full curves or duration.')
    add('Model 2','Resource requirements','partial','Parameter-count, file-size and CPU-latency figures','Peak RAM/VRAM, FLOPs, power and GPU comparative benchmarks unavailable.')
    add('Model 2','Overfitting / generalization','partial','Historical curves and data-exposure audit','Training/test exposure prevents independent generalization claims.')
    add('Model 2','Final grading performance on a common fish-level set','unavailable','DATA_AVAILABILITY_REPORT.md','No independent, adjudicated, common three-architecture fish-level study exists.')
    add('Features','Head / Body / Tail detection;Fish width and height;Width-to-length ratio;Size and segmented area;Feature distributions by grade;Feature correlation;Bounding-box vs mask readouts;Tail-optional weight redistribution','generated','04_Feature_Analysis; corrected_whole_fish_feature_records.csv','Physical scale and biological validity are not established; mask measurements remain experimental.')
    add('Features','Yellowing intensity / distribution;Crack severity / frequency','partial','Color/texture/dark-line proxy plots','Implemented proxies and candidate counts are measured; verified yellowing or crack-cause/severity labels are absent.')
    add('Features','Anatomical completeness;Missing / deformed parts;Body-part association performance','partial','feature_and_experiment_lifecycle.csv; 08_Error_Analysis/README.md','Conditional geometry/ownership diagnostics and development regressions exist; independent truth is absent.')
    add('Features','Predictive feature importance','unavailable','active_feature_validation.csv','No validated final feature model with a suitable independent importance experiment; weights and correlations are not importance.')
    add('Features','Tail-optional effect on grading accuracy','unavailable','tail_optional_weights.csv; ablation_evidence_status.csv','Executable policy arithmetic exists; independent visibility/condition labels and paired accuracy results do not.')
    add('Datasets','Dataset sizes;Development-version inventories;Train / validation / test counts;Class distributions;Class imbalance;Part annotation distributions;Grade annotation distributions;Bounding-box / polygon counts;Annotation completeness;Exact duplicates / potential leakage','generated','05_Dataset_Analysis; 12_Raw_Evaluation_Data/dataset_*.csv','No global sum across overlapping exports; source-grade and physical-fish counts remain distinct.')
    add('Datasets','Augmentation distribution;Original vs augmented counts','partial','Training augmentation configurations and filename lineage groups','Roboflow filenames alone do not prove augmentation; complete realized transform histories and original/variant mappings are unavailable for every export.')
    add('Final pipeline','Overall accuracy;Confusion matrix;Per-grade precision / recall / F1;Truth / predicted distribution;Misclassification rates;Rejected / Ungraded rates;Detection-to-grading success;Before / after improvements','generated historical regression only','06_Final_Grading_Evaluation; historical_fish_per_grade.csv','100 historical annotation-linked fish. Includes extra unmatched predictions, abstentions and unresolved matches; no independent certification.')
    add('Final pipeline','Consistency across video frames;End-to-end inference time / FPS','unavailable','09_Computational_Performance/README.md','One-frame exploratory smoke had zero Model 2 invocations; no representative annotated video benchmark.')
    add('Final pipeline','Overlapping fish;Incomplete / damaged fish','partial','Qualitative diagnostic records and rectangle-overlap proxy','No independently adjudicated integrated-pipeline strata for these conditions.')
    ab=pd.read_csv(T/'ablation_evidence_status.csv')
    for row in ab.itertuples(index=False):entries.append({'section':'Ablation','requested_output':row.comparison,'status':row.status,'evidence_or_output':'07_Ablation_Study; ablation_evidence_status.csv','limitation':row.reason})
    df=pd.DataFrame(entries);df.to_csv(T/'requested_output_coverage.csv',index=False,encoding='utf-8-sig');return df

def main():
    figures=pd.read_csv(OUT/'FIGURE_INDEX.csv');m1=pd.read_csv(T/'model1_common_development.csv');m2=pd.read_csv(T/'model2_common_development.csv');test=m2[m2.split=='test'];valid=m2[m2.split=='valid']
    feature=pd.read_csv(T/'active_feature_validation.csv');history=pd.read_csv(T/'operational_history_grade_counts.csv');train=pd.read_csv(T/'checkpoint_training_provenance.csv');cov=coverage()
    m1cols=['model','Precision','Recall','F1','mAP50','mAP50_95']
    m2cols=['model','Precision','Recall','F1','mAP50','mAP50_95','latency_ms','FPS_adapter']
    artifacts=pd.read_csv(RAW/'all_weight_artifacts.csv');inv=pd.read_csv(RAW/'repository_inventory.csv')
    ab=pd.read_csv(T/'ablation_evidence_status.csv')
    executive=f'''
# Executive summary

Analysis snapshot: **December 1, 2026 (America/New_York)**. All generated material is isolated in `THESIS_MODEL_ANALYSIS`.

The repository supports quantitative development comparisons and extensive measurement analysis. It does **not** establish independent four-grade fish-level accuracy or deployment-video performance. This distinction must remain in Chapter 4 and the defense slides.

## Delivered evidence

- {len(figures)} figure sets: 300-DPI PNG, vector SVG, numerical CSV and a source-linked caption/interpretation; numbered copies in `11_Thesis_Ready_Figures`.
- A multi-sheet [Excel workbook](10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx), comparison CSV tables and [figure index](FIGURE_INDEX.md).
- Fresh evaluation of V1/V2/V3 on the same **332 images / 2,501 whole-fish boxes**; three Model 2 detectors on identical **32 validation and 17 test images**. Existing checkpoints were reused; no training was performed.
- Dataset/ZIP annotation audits, image SHA-256 exposure checks, checkpoint fingerprints, notebook execution inventory, historical integrated-grading outcomes, and corrected native/normalized feature measurements.

## Main findings

**Model 1.** On the common development cohort at confidence 0.70 and matching IoU 0.50, F1 is **0.1493 for V1, 0.7143 for V2 and 0.7757 for V3**. V3 recall is 0.6449 and precision is 0.9729. This supports the recorded V3 selection for this development setting. It still misses **888/2,501 fish**, and V2 has higher recall in the 30-image low-box-overlap stratum. The historic V2/V3 GPU results and newly computed CPU/custom-AP results are kept separate.

**Model 2.** The actual EfficientNet implementation is **EfficientNetV2-M + RetinaNet**, a detector. On the common 17-image development test, Faster R-CNN has mAP50–95 **0.3507**, YOLO26m **0.3144**, and the supplied EfficientNet checkpoint **0.0000**. Macro F1 is 0.5221, 0.5261 and 0.0000 respectively. YOLO's mean CPU adapter latency is approximately **391 ms**, versus **2,772 ms** for Faster R-CNN and **3,147 ms** for EfficientNet. This is a checkpoint/cohort tradeoff; zero EfficientNet detections do not prove an architecture-wide limitation. The saved active Model 2 selection is Faster R-CNN; the registry default is YOLO.

**Dataset independence.** Fresh byte hashing reproduces **29/32 validation and 15/17 test** matches to the historical training manifest. The v7 test has **no Grade A parts**, only **four Grade B parts**, and no independent expert fish-level study. The source v4 COCO export also has 11 cross-split filename-lineage candidate groups; that raw export is different from the later grouped V2 training cohort.

**Integrated grading.** The latest archived 100-fish safeguard regression has **45 correct automatic verdicts, 24 Ungraded, and 31 Undetected/unresolved**. Thus correctness over all labeled fish and automatic coverage are both **45%**. The often tempting 100% figure applies only to the 45 matched automatic verdicts; **48 unmatched extra predictions** (including 11 grade predictions) must also be disclosed. There are no Grade A truth instances and only one Class B fish. These are historical regression results, not current independent accuracy.

**Features and selection.** Current size, crack, color and texture calibration flags are all false: every recorded 90% source-bootstrap Brier-gain interval crosses zero. Their exclusion from final grading is evidence-based. Configured 70/15/5/5/5 weights are design allocations, not observed feature importance. Optional-tail arithmetic changes anatomical weights from 50/30/20 to **62.5/37.5/0** only when Body and Head are reliable; no independent accuracy gain is established. Two identical-mask regressions confirm the transverse-width repair, without proving grading improvement.

The strongest defensible thesis conclusion is that development improved detection and measurement integrity while exposing unresolved independence, class coverage, association and abstention limitations. [MODEL_COMPARISON_REPORT.md](MODEL_COMPARISON_REPORT.md) supplies the results/discussion prose; [DATA_AVAILABILITY_REPORT.md](DATA_AVAILABILITY_REPORT.md) records every unavailable claim.
'''
    write('EXECUTIVE_SUMMARY.md',executive)
    report=f'''
# Model comparison and results discussion

Evidence snapshot: December 1, 2026 (America/New_York). Numerical proportions use a 0–1 scale; percentages are stated explicitly. Blank numerical fields are unavailable, never zero.

## Study scope and evidence hierarchy

This analysis treats checkpoint bytes, executed training histories, actual annotation files and saved predictions as primary repository evidence. Narrative documents explain provenance but do not override newer checkpoints or active configuration. Synthetic unit-test fixtures, placeholder tables and smoke outputs are excluded from accuracy claims. `12_Raw_Evaluation_Data/source_fingerprints.csv` records evidence hashes; `all_weight_artifacts.csv` includes every discovered weight-like file and flags test fixtures.

The analysis contains three different evaluation scopes: fresh within-cohort development detection comparisons, historical training/development records, and historical integrated fish-level safeguard regressions. None is a prospective independent biological-quality study. Training exposure, repeated source groups, incomplete specimen identities and sparse classes constrain all generalization interpretations.

## Model 1: V1, V2 and V3

### Common-cohort comparison

All three existing YOLO26s checkpoints were evaluated on the V3 development validation membership: 332 images and 2,501 whole-fish boxes. V1's source label `item` is treated as the single parent-object class; V2/V3 use `Fish`. Evaluation uses requested image size 768, batch-one predict calls, CPU FP32, four PyTorch threads, prediction floor 0.001, fixed P/R/F1 confidence 0.70, NMS IoU 0.70 and maximum 132 detections. Matching is class-aware greedy IoU 0.50; AP averages 101 recall levels at IoU 0.50:0.05:0.95. No thresholds were optimized on these results.

{md(m1[m1cols])}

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

{md(valid[m2cols])}

### Common development test

{md(test[m2cols])}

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

{md(feature[['feature','records','source_groups','brier_gain','ci90_low','ci90_high','calibration_validated']])}

Each 90% source-bootstrap interval includes zero. Size has a negative observed gain after the width correction. All four `enabled` and `calibration_validated` flags are false in the active artifact. Configured overall allocations are Model 2 0.70, size 0.15 and cracks/color/texture 0.05 each; those allocations are not actual applied importance. Unavailable/ineligible support is excluded and eligible support follows the implemented normalization and gates. Other independent anatomical rejection and ownership rules remain separate; a zero auxiliary contribution does not mean no anatomical rule can affect a verdict.

Internally, the Model 2 anatomical weights are Body 0.50, Head 0.30 and Tail 0.20. `tail_optional_v1` requires Body and Head; an unavailable Tail redistributes weights to 0.625/0.375/0, without inventing a Tail score. Confidence support is not calibrated physical-quality probability. Missing Tail detection does not prove an absent, intact or damaged physical Tail. Requiring Head may increase abstentions, and unobserved damaged Tails may change false acceptance; there is no independent paired accuracy study quantifying either effect.

## Integrated final grading and failure accounting

The most recent archived width-repair safeguard regression contains 100 annotation-linked fish in 17 source images: one Class B, 43 Class C and 56 Rejected, with no Class A. Dataset-owner confirmation supplies fish-grade interpretation of consistent part labels. Geometry-only matches link pipeline detections to the annotation-derived fish anchors. This authority differs from blinded independent expert adjudication; unresolved identities remain explicit.

The confusion table yields 45 correct automatic verdicts, 24 Ungraded and 31 Undetected/unresolved. Correctness over all labeled fish is 45%, matched detection coverage is 69%, and automatic grading among matched fish is 45/69 = 65.22%. Automatic grading over all truth fish is 45%. The baseline and improved safeguards have identical outcomes in this archive. There are 48 additional unmatched predictions: six Class C, five Rejected and 37 Ungraded. An unmatched prediction is an unresolved extra, not automatically a proven duplicate or a correctly graded fish.

Including grade-bearing unmatched extras as false positives yields Class C precision/recall/F1 0.7500/0.4186/0.5373 and Rejected 0.8438/0.4821/0.6136. The single Class B fish is missed and has zero recall; Class A metrics are N/A. The 100% selective correctness on the 45 truth-matched automatic verdicts omits abstentions, misses and extras, and cannot be presented as overall grading accuracy. False rejection among truth-matched nonrejected fish is zero in this small archive, but five unmatched Rejected predictions remain outside that denominator. Twenty-nine rejected truth fish do not receive a Rejected outcome; these are misses/abstentions, not necessarily false accepted grades.

The operational database separately holds {int(history.records.sum())} persisted prediction records. Its grade distribution is:

{md(history)}

These operational sessions may reuse development specimens; they are not independent observations or accuracy labels. One saved manual review is insufficient for expert-agreement measurement. Neither the historical pipeline confusion nor the operational history is a new live replay of the present V3 plus active Faster R-CNN configuration.

## Error analysis and computational limits

Missed detections dominate Model 1 error at confidence 0.70. Acquisition-date differences and the low-overlap stratum show nonuniform behavior. Low-confidence part filtering, crop truncation, frame clipping, shared mask pixels, ambiguous ownership and missing required Head/Body evidence are documented reasons for withheld grade support. The repository contains real-image development diagnostics for these cases; without independent ownership and defect labels, their event frequencies cannot be called association accuracy or defect sensitivity.

The fresh CPU adapter times exclude load, decode, tracking, grading, mask extraction, I/O and UI. Historical V2/V3 times are GPU inference-stage-only values and are not directly comparable to CPU wall time. File size and parameter count do not measure peak RAM/VRAM, FLOPs, energy or browser display FPS. The historical one-frame replay invokes Model 2 zero times and cannot establish end-to-end throughput. Native training durations exist for logged YOLO histories, with architecture-specific hardware and run settings; two missing Torchvision durations remain N/A.

## Ablation evidence

{md(ab)}

The package reports the controlled identical-mask geometry regression and the recorded unchanged calibration safeguard comparison. It does not synthesize with/without accuracy curves for missing experiments. Source validation gates explain why color, size, texture and dark-line features remain excluded. A future controlled comparison needs specimen/session separation, fixed checkpoints and predictions, matched truth, threshold locks, abstention/error accounting and representative video before changing claims about independent accuracy.

## Chapter 4 interpretation

The development sequence improved parent-fish localization and corrected a measurable geometric artifact, while retaining explicit uncertainty when anatomy or ownership was unreliable. The common validation results favor V3 at the selected parent-detection threshold; the part models show a practical accuracy/CPU-latency tradeoff rather than universal architectural superiority. The feature study supplies quantitative grounds to withhold unsupported auxiliary grading contributions. Integrated grading coverage and error accounting remain limiting: fewer than half of the historical labeled fish receive a correct automatic grade when abstentions and unresolved detections are retained. These findings support a development-results thesis with transparent limitations, and do not support independent four-grade certification or conveyor readiness.

Primary evidence: `12_Raw_Evaluation_Data/common_model1_*`, `common_model2_*`, `checkpoint_metadata.json`, `dataset_*.csv`; `Thesis/sardinella-lemuru-ml/models/fish_detector/comparison_v2_v3/summary.json`; `results/qa/features1_execution_20261117`; `configs/supporting_feature_calibration.json`; `configs/grading_engine.yaml`; `configs/weighted_support.yaml`. Individual figure captions give exact source paths.
'''
    write('MODEL_COMPARISON_REPORT.md',report)
    availability=f'''
# Data availability and validity report

## Audit boundary

The read-only inventory covers {len(inv):,} files totaling {inv.bytes.sum()/1e9:.2f} GB, excluding `.git`, virtual environments, dependency trees, caches, private runtime settings and this output folder. All other discovered paths are listed, including archived QA and temporary fixture trees. {len(artifacts):,} files have weight-like extensions; many are deliberately tiny synthetic test files or repeated training checkpoints, not separate experimental models. See `all_weight_artifacts.csv` for hashes and classifications. Credentials/private runtime folders were not copied into evidence.

Principal checkpoint metadata, actual byte sizes and hashes are in `checkpoint_metadata.json` and `checkpoint_training_provenance.csv`. All six requested principal checkpoints were reused and hash-checked after inference. The retained segmentation, MobileSAM, Body classifier, pretrained-base, intermediate and duplicate artifacts remain inventoried; their existence is not a completed accuracy experiment. Ten notebook files were inventoried. The active all-in-one training notebook has no stored executed outputs; its research configuration and benchmark protocol do not prove completed training. Two local benchmark output folders likewise contain preparation/inspection records rather than completed three-family test results.

## Dataset versions and units

- v7 export: 910 image entries, with 861/32/17 train/validation/test images and 9,099/399/225 anatomical-part annotations. Three train images have no annotations; six train annotations lack polygon segmentation. Image files resolved for every audited image entry.
- Source Model 1 v4 COCO: 1,970 image entries and separate anatomy/whole-fish source categories; the downstream V2 whole-fish audit has 1,964 usable images. Raw source split labels are not the final grouped split assignments.
- V3 deduplicated whole-fish cohort: 2,258 images and 12,403 boxes; 13 images / 85 boxes excluded by its existing manifest. Train/validation are 1,926/332; no independent test split is supplied for V3.
- Both recent COCO ZIPs contain the same 1,089 image cohort with 870/146/73 source split entries and 16,394 annotations. They are different annotation versions; image bytes, categories and geometry must be considered separately. These counts do not establish 2,178 independent original images. The notebook's later grouped membership must not be inferred from the ZIP's original splits.
- `Fish_Annotations_Cleaned.zip` has overlapping `master_all_annotations` and `clean_segmentation` views of 345 images / 4,867 annotations. Duplicate view membership is not data leakage or additional data. Other annotation views in that archive are empty.

The audit reports image entries, exact unique bytes, source-name lineage candidates, anatomical annotations, and whole-fish anchors separately. Augmentation status is explicitly unverified when only an export filename is available. Realized augmentation frequencies, complete original/variant mapping and physical-specimen totals are not recoverable for every version. Configured training transforms are available in checkpoint arguments, but are not a histogram of actual generated images.

## Leakage and independence

New SHA-256 checks reproduce 100/861 v7 training images, 29/32 validation images and 15/17 test images matching the historical training manifest. A match proves exposure to that record. The manifest is a historical neural-training record and cannot by itself identify every r03 architecture's complete membership. Lack of an exact match does not prove absence of exposure via transformed images or shared fish.

Within the inspected v7 export, source-filename candidate groups do not cross current splits, but that does not undo historical-training exposure. Eleven source-filename candidate groups cross the raw Model 1 v4 source splits. This does not prove the later grouped V2 cohort leaked; raw and final memberships differ. The older 2026-09-22 independence report recorded 39 train/validation and 38 train/test connected-lineage overlaps for its own combined study/training inventory. Those historical figures are retained as context, not substituted for a new count of the present ZIPs.

Exact-byte and normalized filename-lineage screens were executed for audited COCO image memberships, including ZIP streams. Existing perceptual-duplicate reports are inventoried, but no new exhaustive perceptual/temporal/specimen similarity audit was run. Rectangle-like segmentation geometry is a review flag, not expert-confirmed mask quality. Missing-file and invalid/orphan/nonpositive-box checks found no such issues in the selected real COCO sources; this limited structural check does not prove complete or correct annotations.

## Metrics that remain unavailable

There is no independent blinded four-grade fish-level test cohort across the three architectures; no adjudicated ownership/physical-overlap severity labels; no representative independently annotated temporal video; no complete multi-seed controlled architecture search; no validated biological crack/defect severity truth; no complete EfficientNet/Faster R-CNN training histories or durations; no peak memory/FLOPs/energy study; and no defensible end-to-end deployment FPS from the one-frame smoke.

The common Model 1 cohort has only multiple-fish scenes. The v7 test has zero Grade A part support and four Grade B parts; its historical fish anchors have zero Class A and one Class B. Missing classes are N/A, while supported classes with no true positives have measured zeros. A true-negative background count is undefined in detection confusion matrices. Original classification accuracy is not applicable to these detector outputs.

## Request-by-request coverage

[requested_output_coverage.csv](10_Summary_Tables/requested_output_coverage.csv) records {len(cov)} requested analyses, their generated/partial/unavailable status, evidence paths and limitations. [ablation_evidence_status.csv](10_Summary_Tables/ablation_evidence_status.csv) documents the component comparisons. Unavailable entries are deliberately not plotted as zero or filled by simulated curves. Numeric results in the Excel workbook and CSVs are measured, historically recorded, or explicitly identified policy arithmetic.

## Reproducibility and execution environment

The project virtual environment could not import its NumPy random extension because Windows Application Control blocked a local DLL. The existing base Python 3.14.6 environment imported the required scientific packages successfully and was used for analysis, without changing that policy or modifying the project environment. The inference scripts record CPU FP32/four-thread settings; global package versions are captured in `13_Reproducible_Scripts/environment.json`.

No neural model was retrained, no checkpoint was overwritten, no dataset split/label was edited, and no production selection/configuration was changed by this analysis. Database access used SQLite `mode=ro`. Generated data and runtime settings remain inside the dedicated folder. The worktree already contained unrelated edits/deletions at task start; these were preserved. Verification receipts distinguish source fingerprints from output hashes.
'''
    write('DATA_AVAILABILITY_REPORT.md',availability)
    write('README.md',f'''
# Thesis model analysis

Generated on December 1, 2026 (America/New_York), in a dedicated folder. Original checkpoints, datasets and production files were preserved.

Start with [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md), then [MODEL_COMPARISON_REPORT.md](MODEL_COMPARISON_REPORT.md). Consult [DATA_AVAILABILITY_REPORT.md](DATA_AVAILABILITY_REPORT.md) before using a number as an independent test result.

- [Figure index and interpretations](FIGURE_INDEX.md): {len(figures)} figure sets.
- [Chapter/defense figure copies](11_Thesis_Ready_Figures): numbered PNG/SVG, each with data CSV and caption.
- [Numerical workbook](10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx): figure data and core numerical tables; CSV copies are alongside it.
- [Requested-output coverage](10_Summary_Tables/requested_output_coverage.csv): transparent missing-evidence ledger.
- [Raw evidence](12_Raw_Evaluation_Data): predictions, truth membership, protocols, checkpoint metadata, dataset geometry/hash audits and source fingerprints. Large inventories and detector outputs stay in their CSV/JSON files; the workbook contains analysis tables and all figure data.
- [Scripts](13_Reproducible_Scripts): executable audit, existing-model inference, metric calculation, plotting, report and validation scripts. No placeholder training or invented data.

## Regenerate

Use an existing Python environment with `requirements-analysis.txt`. On this computer, the working interpreter is `C:/Users/User/AppData/Local/Python/pythoncore-3.14-64/python.exe`; the project's virtual environment currently has a blocked NumPy DLL.

From the repository root:

```powershell
& ./THESIS_MODEL_ANALYSIS/13_Reproducible_Scripts/run_analysis.ps1
```

The default audits source evidence and rebuilds figures/reports from the saved real predictions. To repeat inference with the existing checkpoints, use `-RunInference`; this executes all 996 Model 1 image/model predictions and all 147 Model 2 image/model predictions, plus warmups. No training is run. New timings will differ with hardware/load; metrics can differ slightly at numerical matching boundaries.

All requested section folders are present, from `01_Model_1_Comparison` through `13_Reproducible_Scripts`. Each section has a short README or concrete figure/table outputs. Missing experiments are documented, not represented by placeholder graphs. The full request is preserved as `12_Raw_Evaluation_Data/ANALYSIS_REQUEST.txt`.
''')
    sections={
        '01_Model_1_Comparison':'Fresh three-version common development metrics, historical pairwise comparisons, epoch losses/scores and confidence curves. All 332 common images contain multiple fish. Native historical AP and fresh custom AP remain distinct.',
        '02_Model_2_Comparison':'Actual r03 detectors: EfficientNetV2-M RetinaNet, Faster R-CNN ResNet50-FPN V2 and YOLO26m. Common part-detection results are development evidence. The EfficientNet measured zero is a checkpoint outcome, not missing data.',
        '03_Training_Analysis':'Version-specific native convergence. Four principal YOLO checkpoint histories are available; full EfficientNet/Faster R-CNN histories and durations are unavailable. Native losses are not comparable classification/detection objectives.',
        '04_Feature_Analysis':'Historical feature CSVs and corrected whole-fish measurements are separate. All auxiliary calibration flags are false. Correlations/weights are not predictive importance, and crack candidates are not confirmed damage.',
        '05_Dataset_Analysis':'Audited COCO/ZIP counts, class/split support, polygon support and historical image-byte exposure. Image entries, annotations, augmentation variants and physical fish use different denominators. Overlapping exports must not be added.',
        '06_Final_Grading_Evaluation':'Historical 100-fish safeguard regression and a separate read-only operational prediction snapshot. Independent final four-grade accuracy and common three-architecture fish-level performance remain unavailable.',
        '07_Ablation_Study':md(ab)+'\nThe plotted identical-mask width comparison is a measurement regression. The recorded 100-fish before/after calibration safeguards show unchanged outcomes. Neither is independent accuracy evidence for optional Tail, masks, association, weights or grade locking.',
        '08_Error_Analysis':'Quantified parent-detection TP/FP/FN, acquisition-date effects and an explicit box-overlap proxy are available. All fresh common scenes contain multiple fish. Ownership conflicts, clipping, crop truncation and missing Head/Body are documented development failure modes, not independently measured association error rates. Historical integrated results include 48 extra unmatched predictions; their identity is unresolved, so they are not automatically labeled duplicates.',
        '09_Computational_Performance':'Fresh CPU FP32/four-thread adapter wall times, checkpoint storage and parameter counts are available. Historical GPU means measure only the model inference stage. Peak RAM/VRAM, FLOPs, energy, browser FPS, representative video speed and full pipeline latency are unavailable. The old one-frame replay has zero Model 2 invocations and is unsuitable for throughput or scheduling-ablation claims.',
        '10_Summary_Tables':'CSV summary tables and THESIS_NUMERICAL_RESULTS.xlsx. N/A is an unavailable/undefined measurement; zero is measured failure only where supported by truth.',
        '11_Thesis_Ready_Figures':'Numbered copies of all graph artifacts. Each stem has PNG (300 DPI), SVG, CSV and caption.md. Use the companion caption and evidence scope in Chapter 4.',
        '12_Raw_Evaluation_Data':'Read-only evidence extracts, raw predictions/truth, protocols, inventories and hashes. Source paths refer to the repository root. Fixture inventories are not experimental results.',
        '13_Reproducible_Scripts':'Run run_analysis.ps1 for audit/replot, or add -RunInference to repeat evaluation of existing checkpoints. All generated output stays in THESIS_MODEL_ANALYSIS. No training stage exists in this workflow.'}
    for folder,content in sections.items():write(folder+'/README.md','# '+folder.replace('_',' ')+'\n\n'+content)
    for group,names in [('01_Model_1_Comparison',['V1','V2','V3','Comparative_Graphs']),('02_Model_2_Comparison',['EfficientNet','RCNN','YOLO','Comparative_Graphs'])]:
        for name in names:write(group+'/'+name+'/README.md',f'# {name}\n\nSee the parent section README, the figure captions, and the root comparison report. All available outputs in this directory are actual recorded or recomputed evidence. Missing metrics are covered in DATA_AVAILABILITY_REPORT.md.\n')
    versions={}
    for pkg in ['numpy','pandas','matplotlib','openpyxl','Pillow','PyYAML','torch','torchvision','ultralytics','opencv-python']:
        try:versions[pkg]=importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:versions[pkg]=None
    write('13_Reproducible_Scripts/requirements-analysis.txt','\n'.join(f'{k}=={v}' for k,v in versions.items() if v))
    write('13_Reproducible_Scripts/environment.json',json.dumps({'python':sys.version,'executable':sys.executable,'packages':versions,'user_facing_snapshot_date':'2026-12-01','timezone':'America/New_York'},indent=2))
    with pd.ExcelWriter(T/'THESIS_NUMERICAL_RESULTS.xlsx',engine='openpyxl',mode='a',if_sheet_exists='replace') as writer:
        cov.to_excel(writer,sheet_name='Request_Coverage',index=False)
    print(f'Wrote reports and {len(cov)} request coverage rows.')

if __name__=='__main__':main()
