# Model 1: v2 versus v3

Model 1 **v3 is now the application default**, activated at the user's request on November 24, 2026. The completed deduplicated fine-tuning run improves aggregate whole-fish detection on the existing internal validation set, with slightly slower inference. V2 remains available locally for rollback.

This report reuses the completed November 23 comparison. Checkpoint hashes, evaluation-image membership, per-image totals, and native inference were checked before activation. Training and the full 332-image benchmark were not repeated for this update.

## Checkpoints and shared behavior

| Property | V2 | V3 |
| --- | --- | --- |
| Checkpoint | [model1_v2_yolo26s_best.pt](weights/model1_v2_yolo26s_best.pt) | [model1_v3_finetuned_best.pt](weights/model1_v3_finetuned_best.pt) |
| Architecture / task | YOLO26s / detection | YOLO26s / detection |
| Class mapping | `0: Fish` | `0: Fish` |
| Image size | 768 px | 768 px |
| File size | 20,360,325 bytes | 20,299,013 bytes |
| Role | Previous default and rollback | Current default |
| Training origin | Previously trained v2 checkpoint | Fine-tuned directly from v2; all 708 initial tensors matched v2 |

V3 comes from `model1_v3_deduplicated_20261123T074613Z/model1_v3_finetuned_best.pt`. It is the completed run's selected `best.pt`. The smoke run and the superseded dataset run were excluded from selection. Fine-tuning used AdamW, learning rate 0.0001, batch 1, up to 30 epochs, patience 10, and `resume=False`.

Both checkpoints use the existing `YoloFishDetector` interface and supply whole-fish boxes to tracking and Model 2. Model 2, class mappings, association rules, and grading policy remain the same. Different parent boxes can still affect downstream fish counts, part association, and resulting grades.

Full SHA-256 fingerprints:

```text
v2 c79f597c2ed51b45ac2911cdbc744f8d2a4bea2411efc6a6ec0d4bcab35901e2
v3 b5b9032f48b95b72385ada7242d0ecc604b45195e817ce458b9f5d89c5b3d4fc
```

## Matched evaluation

The prepared dataset contains 2,258 images and 12,403 boxes after excluding 13 duplicate frames and their 85 boxes. The split retains 1,926 training images / 9,902 boxes and **332 validation images / 2,501 boxes**, using seed 42. Both models were evaluated on the same validation images at 768 px, with NMS IoU 0.70 and maximum 132 detections.

Precision, recall, F1, true positives, false positives, and missed fish use **confidence 0.70 and matching IoU 0.50**. AP uses confidence 0.001 to measure across confidence thresholds. AP and fixed-threshold recall therefore answer different questions. The application retains detection confidence 0.50 and counting confidence 0.70; these benchmark precision/recall values describe the 0.70 operating point.

| Metric | V2 | V3 | V3 change |
| --- | ---: | ---: | ---: |
| Precision | 95.70% | 97.29% | +1.59 percentage points |
| Recall | 56.94% | 64.49% | +7.56 percentage points |
| F1 | 71.40% | 77.57% | +6.17 percentage points |
| mAP@50 | 88.63% | 89.74% | +1.11 percentage points |
| mAP@50:95 | 68.55% | 73.02% | +4.47 percentage points |
| True-positive detections | 1,424 | 1,613 | +189 |
| False positives | 64 | 45 | -19 (29.69% fewer) |
| Missed fish | 1,077 | 888 | -189 (17.55% fewer) |
| Mean inference time / image | 20.57 ms | 21.37 ms | +0.81 ms (3.92% slower) |

Timing is the Ultralytics inference stage after one warm-up image per model in the local RTX 2050 environment. It excludes preprocessing, postprocessing, Model 2, tracking, camera capture, and UI work. It is a single benchmark's mean, not a repeated latency study or application FPS measurement.

V3 has better aggregate precision, recall, F1, and AP. It still misses 888 labeled fish at confidence 0.70. Gains are uneven across filename capture-date groups:

| Filename date | Images / labeled fish | V2 recall | V3 recall | V2 / V3 false positives |
| --- | ---: | ---: | ---: | ---: |
| 2026-09-02 | 209 / 1,652 | 50.36% | 50.48% | 60 / 42 |
| 2026-11-04 | 1 / 10 | 80.00% | 80.00% | 0 / 0 |
| 2026-11-06 | 122 / 839 | 69.61% | 91.90% | 4 / 3 |

Of the 189 additional true-positive detections, 187 come from the November 6 group; the September 2 group's recall is nearly unchanged. Comparing each frame's total false positives plus missed fish, v3 improves 173 frames, ties 82, and worsens 77. Aggregate improvement does not mean every frame improves. The single November 4 image is too small a group for broad conclusions.

### Confidence distribution

Counts include detections at confidence 0.70 or higher; these are confidence scores, not calibrated probabilities of correct detection.

| Confidence range | V2 detections | V3 detections |
| --- | ---: | ---: |
| 0.70 to below 0.80 | 334 | 224 |
| 0.80 to below 0.90 | 885 | 673 |
| 0.90 through 1.00 | 269 | 761 |
| Total | 1,488 | 1,658 |

## Saved evidence and visual comparison

- [Summary and deltas](comparison_v2_v3/summary.json): portable checkpoint paths, settings, capture-date groups, and source fingerprints.
- [Original comparison](comparison_v2_v3/comparison.json): complete recorded v2/v3 metrics and all per-image counts. Its absolute paths and `production_promoted: false` describe the original pre-activation comparison and are preserved as historical evidence.
- [Per-image comparison CSV](comparison_v2_v3/per_image_comparison.csv): true positives, false positives, misses, and changes for all 332 frames.
- [V2 PR curve](comparison_v2_v3/v2/BoxPR_curve.png) and [V3 PR curve](comparison_v2_v3/v3/BoxPR_curve.png); each model folder also contains F1 curves, confusion matrices, and validation examples.
- [September example](comparison_v2_v3/side_by_side/WIN_20260902_18_39_47_Pro.jpg) and [November example](comparison_v2_v3/side_by_side/WIN_20261106_17_11_33_Pro.jpg).
- [All 12 side-by-side images](comparison_v2_v3/side_by_side/): v2 on the left, v3 on the right. These are the original comparison's first 12 validation examples, not a representative scenario study.
- [Deployment metadata](weights/model1_deployment_metadata.json): activation, source run, hashes, and retained v1/v2 provenance.
- [Activation verification](comparison_v2_v3/runtime_verification.json): copied checkpoint loaded under strict SHA-256 checking, successful real-image inference, registry/resolver agreement, status API checkpoint/name checks, and 67 passing regression checks, including real Model 1/Model 2 inference. The isolated status check verifies metadata without starting the application lifecycle or a camera; its lifecycle status remains `checking`. All 37 original comparison files and retained v1/v2 fingerprints were verified.

Review the prediction images for overlapping fish, partial fish, backgrounds, and lighting. The dataset has no verified scenario tags for those conditions, so this comparison does not quantify improvement for any particular condition or non-fish-only negative set.

## Evaluation limits

These are **internal development validation results**, not independent test performance. Prior v2 exposure and physical specimen independence are unknown. Capture-date grouping reduces scene leakage but does not establish independent generalization. The validation set also influenced v3 checkpoint selection. Previously saved v2 training/test metrics used different evaluation data/settings and should not be compared directly with these numbers.

Use unseen, expert-reviewed capture sessions, including non-fish negatives, to assess generalization and forgetting. The subgroup and per-frame results above expose remaining regressions; they do not replace that evaluation.

## Activation and rollback

The registry entry `fish_parent_detector` now points to the v3 file and verified fingerprint. The runtime resolver prefers v3, then v2 if v3 is absent. Explicit `FISH_DETECTOR_MODEL_PATH` overrides retain priority. Runtime labels identify the checkpoint actually selected. Internal validation results are recorded here and in the summary; the registry's `test_metrics` remains empty to avoid presenting them as independent test results.

Restart the API process to load the new default; an already-running process retains its loaded checkpoint. Check `/api/status` for `model_info.detector` and the checkpoint name.

For a temporary local rollback, set this before starting the application from the project directory:

```powershell
$env:FISH_DETECTOR_MODEL_PATH = 'models/fish_detector/weights/model1_v2_yolo26s_best.pt'
```

Remove that override to use v3 again. If strict model integrity is enabled, the override alone is rejected because strict mode requires the registered path and hash. Restore the v2 name, path, SHA-256, size, and version in the `fish_parent_detector` registry entry before restarting in that case.

The original v2 and v1 files and the notebook's training/comparison artifacts were preserved.
