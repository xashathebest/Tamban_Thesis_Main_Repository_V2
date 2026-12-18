# Physical Head verification audit

18 December 2026 | Local implementation and offline evaluation | No deployment

[Interactive review](diagnostic.html) · [Ten-fish replay](20261218_035717.json) · [Four-fish regression](20261217_071233.json) · [Test controls](controls.json) · [Segmentation results](segmentation.json)

## Operational result

The December 18 source produced the same grades in Quick and Full. The two modes agreed on all ten Head states, grades and verdict codes. Seven of ten fish remained Ungraded. Two holds had a Head but insufficient grade support. Five lacked reliable Head evidence. These are diagnostic observations and do not establish accuracy. The December 17 four-fish regression retained one Class A and three confirmed absence decisions in both modes.

| Fish | Head state | Result and evidence |
|---|---|---|
| 1, 4 | PRESENT | Ungraded for low weighted support. Both have accepted Heads despite a cut-like width profile. |
| 2 | UNCERTAIN | The apparent cut is inside the frame. No accepted Tail independently resolves the polarity of the clipped opposite end. |
| 3, 9 | OCCLUDED_OR_OUT_OF_FRAME | Both have a Tail and the suspected anterior end touches the lower frame boundary. |
| 5 | OCCLUDED_OR_OUT_OF_FRAME | Boundary contact with no resolved polarity and no confirmed anterior cut. |
| 6, 7 | CONFIRMED_ABSENT | Rejected under RJ_CONFIRMED_HEAD_ABSENCE. Owned Body, posterior landmark, visible abrupt termination and absence gates agree. |
| 8 | PRESENT | Class A. A visible associated Head takes priority over general frame contact. |
| 10 | OCCLUDED_OR_OUT_OF_FRAME | A frame edge could account for the apparent termination. |

The archive reported UNCERTAIN in anatomical verification while rejecting 6 and 7 for absence. It also reported an out-of-frame integrity classification on 8 despite accepted Head presence. The final Head state now goes to the anatomical report, integrity record, part results and fusion display after temporal checks. Overall Head/Body status retains the legacy MISSING code for downstream compatibility. The individual Head uses CONFIRMED_ABSENT. No quality probability is assigned to a physical rejection. A live candidate waits for distinct frames under the existing policy.

The archive skipped recovery on 3 and 7 because of Rejected Body evidence. The revised replay ran a normalized retry and diagnostic segmentation on all seven fish without an assigned Head. None supplied a new reliable quality part. The new model did label some suspected cut pixels as Head on 7. These predictions need independent evaluation on actual endpoint crops. They cannot establish physical absence or change grades.

## Implementation

- Model 1 supplies parent detections and a separate direct quality rejection path. Direct rejections report unassessed Head anatomy and never imply removal. The existing locking and counting rules remain in force.
- The V3 Model 2 adapter retains 12 quality-part combinations. Association uses accepted assignments, parent geometry, native pixel support, rejection of ambiguous assignments and Head/Body consistency. A Rejected Head remains a Head.
- MobileSAM provides the source-bound candidate and neighbor masks. The existing head_integrity_v2 path measures head/body proportions, centerline, transverse widths, end profiles, taper, tail polarity and truncation. The mathematical verifier computes a skeleton, terminal plane, contour curvature and abrupt termination. Its existing support rules remain unchanged.
- The new endpoint review projects both ends into original coordinates and distinguishes anterior, central and posterior frame contact. A clipping exception needs a current native mask matching the complete crop, a clean anterior ownership recheck, a Tail landmark agreeing with the cut axis and exclusively posterior contact. It waives only frame contact for Head verification. It never approves complete length measurements. Crop loss, conflicting Head evidence, ambiguous ownership, source mismatch, explicit anterior occlusion, unreliable orientation and other failures remain blockers.
- Native crop recovery removes neighboring foreground while retaining real context for Model 2. The independent segmenter sees only the owned foreground on a neutral background. The principal axis is rotated to horizontal with nearest-neighbor sampling at unit scale. Predictions are mapped back through the inverse transform. Padding, foreign pixels, inappropriate endpoints and inconsistent pairs remain ineligible. Existing part predictions are retained. The live budget and cooldown remain. Still-image recovery now checks every eligible parent, which can cost extra time in crowded frames.
- Select a single fish and enable the existing association debug overlay. The cached display includes raw and associated part boxes, candidate silhouette, orientation arrow, endpoint contacts and suspected cut. The detail panel shows gate failures and final reasons. Unknown polarity leaves both ends visible without a directional arrow. A frame or parent mismatch suppresses drawing.
- Production quality weights, thresholds, active checkpoints and model registry are unchanged. The trained anatomical checkpoint is opt-in for diagnostics through FISH_ANATOMY_SHADOW_CHECKPOINT. A missing or failed verifier supplies no grading evidence. No server was restarted or deployed.

## Expert annotations and transfer learning

The prepared Model 2 V3 COCO annotations were used as expert truth for the annotated regions, as confirmed by the owner. [Conversion audit](conversion.json) records hashes, original categories and class totals. All 30,319 masks were retained. Grade labels are provenance only. Background is the fourth pixel value. No archived AI output entered training or truth.

| Split | Images or views | Source images | Provisional capture groups | Head | Body | Tail |
|---|---:|---:|---:|---:|---:|---:|
| [Train](train.parts.csv) | 1,688 | 706 | 69 | 8,079 | 9,969 | 7,868 |
| [Validation](val.parts.csv) | 154 | 154 | 20 | 714 | 944 | 706 |
| [Test](test.parts.csv) | 150 | 150 | 38 | 630 | 779 | 630 |

The prepared split manifest groups by timestamps and difference hashes. The conversion checked source IDs and the controls script checked group isolation across all three splits. Physical fish IDs are absent. Repeated photos of the same physical fish across groups cannot be ruled out. The test set was held out from decoder fitting and selection. Prior Model 2 research also used this partition.

The [968,828-parameter model](anatomy_shadow.pt) uses the first four EfficientNet V2 S feature blocks frozen from ImageNet and a trained spatial decoder. Inverse-square-root class frequency weights apply only to segmentation loss. Six epochs used training views only. Validation foreground mean IoU selected epoch 5. Test IoU at 384 x 224 was 77.32% Head, 85.56% Body and 50.81% Tail, with a three-class mean of 71.23%. Overlapping different classes were ignored at conflicting pixels. These are global semantic IoUs, not instance IoUs or severance classifier scores. Median GPU inference was 11.66 ms, P95 14.79 ms on 30 images after warmup, including resize and class-map return. The optional runtime crop diagnostic uses CPU. Full-scene evaluation does not measure its crop accuracy or timing.

## Control study and remaining limits

[Controls](controls.py) selected the first image ID per test group before inspecting predictions. Quick API replay used 960 x 540 PNG images. A reference Head matched when exactly one parent box covered more than half its annotated pixels, and only one such Head matched that parent. This evaluation-only association rule does not change production thresholds.

- 150 annotated Heads across 38 images yielded 106 unique matches. The other 44 were unmatched or ambiguous. Eight of the matches followed Model 1 direct rejection. Of the remaining 98, including five Rejected Head masks, 88 were PRESENT, five UNCERTAIN and five OCCLUDED_OR_OUT_OF_FRAME.
- **0 of 98 evaluated positive Head controls** were rejected for physical Head absence. This is conditional on matching and reaching anatomy. It excludes Model 1 and other quality-based rejections. It does not establish a zero population error rate or cover unmatched specimens.
- Of 165 parents, 42 were Ungraded (25.45%). Quick median request time was 1.78 s and P95 4.03 s for these reduced-resolution inputs. Runs were local and machine load varied. These times cannot be compared directly with native photo or conveyor latency.
- One absence rejection occurred on [image 444](control_444.jpg), parent 3. It has no matched expert Head. The reference includes a Rejected Body there, which does not certify severance. It remains unscored. The diagnostic ZIP was excluded from this study.
- None of the twelve categories explicitly certifies a severed endpoint, intact versus damaged Head, or occlusion. Missing-head precision and recall therefore remain [unmeasured](reviewed/endpoint_metrics.json). Pixel predictions, Rejected quality and missing annotations are not physical absence labels. No new endpoint subtype was claimed as manually verified.

The [review sample index](review_samples/index.json) identifies 45 native training crops with their existing expert labels and source hashes, including Head, Rejected Head, Body context and Tail. Subtypes are blank. The [review template](endpoint_reviews.template.csv) accepts severed_head, intact_head, damaged_head, occluded_head and tail_endpoint. The scorer rejects cross-split image, specimen or capture reuse, unverified labels, duplicated endpoints and unmatched decisions. Predictions require image_sha256, instance_id, grade and reason. Occluded examples are scored separately. The empty reviewed partitions record the absence of subtype truth. They are distinct from the populated segmentation splits. A real specimen register and adjudicated endpoint outcomes are required before validating a new automatic rejection threshold.

## Verification and reproduction

[Full isolated run](accepted_suite.log) passed 4,190 tests and 141 subtests with 18 skips and 12 warnings. [Final focused run](final_focus.log) passed 104 tests after adding the direct rejection diagnostic and endpoint evaluation tests. The counts overlap. [Overlay checks](overlay_test.js) exercised all ten fish and rejected wrong source, parent, frame and size. The standalone diagnostic was rendered. Full dashboard interaction and a physical conveyor run were not tested here. Earlier development logs include superseded failures and an interrupted run.

Run from the application directory with the CUDA Python environment. The converter writes new COCO metadata referencing images relative to the original datasets root. Keep source images in place. Choose a fresh output folder for retraining to preserve the supplied checkpoint.

```powershell
$d = "$HOME/Downloads/Tamban_Training/tamban_mask_comparison_400_v3/tamban_prepared_6luue6o9/prepared/datasets"
$o = "../../research_audit/11_head_anatomy"
py -3.14 -m src.evaluation.train_anatomy "$d" "$o/reproduction" --weights "$HOME/.cache/torch/hub/checkpoints/efficientnet_v2_s-dd5fe13b.pth"
py -3.14 "$o/prepare_reviews.py" "$d"
py -3.14 "$o/controls.py" "$d"
py -3.14 "$o/replay.py"
py -3.14 "$o/visual.py"
node "$o/overlay_test.js"
py -3.14 -m src.evaluation.endpoint_validation "$o/endpoint_reviews.template.csv" "$o/predictions.template.json" "$o/reviewed"
py -3.14 -B tests/run_model_free_isolated.py
```

The replay and controls scripts use temporary history stores. They write their own named reports. The reproduction training run is separate. The scripts use the checkpoint and converted metadata in the original audit directory unless redirected. [Implementation inventory](files.csv) covers this task's application and test files, including files with prior local modifications.

