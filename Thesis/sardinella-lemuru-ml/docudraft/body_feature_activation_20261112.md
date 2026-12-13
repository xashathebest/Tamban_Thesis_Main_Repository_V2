# Empirical feature activation — 12 November 2026

**Partial activation, with real contributions demonstrated.** Color and texture now influence final grading evidence in Analyze Media. Size and surface patterns are measured, but their grade calibrations failed validation and remain excluded. The complete 70/15/5/5/5 mixture cannot honestly be declared validated with the available annotations.

## Root causes and fixes

1. The previous calibration artifact was empty. The configured weights alone could not produce supporting evidence. References are now fitted from existing annotated Body-quality labels, with source-balanced empirical class frequencies, reference-only bin selection and a separate acquisition-family validation cohort. No neural model is trained or introduced.
2. Whole-fish frame clipping was suppressing complete, visible Body observations. A narrow pathway now permits an entirely visible, exclusively owned Body window even if another part touches the frame. It preserves whole-fish length, clipping and Head-integrity vetoes. Body ambiguity, unavailable neighbor masks, excessive shared pixels, stale sources and clipped Body windows still block use.
3. The polynomial Body centerline could leave the observed mask. Body metrology now constrains its path to native foreground and measures perpendicular local transects. It reports native Body length, maximum width, reciprocal ratios, profile variability and coverage. A Body observation window is explicitly distinct from independently segmented Body tissue or complete fish length. Physical size in centimeters remains unavailable without a scale reference.
4. Texture and surface scale varied with upload resolution. They now use a fixed 128-pixel Body-length protocol, never upsample insufficient native detail, and use premultiplied-alpha resampling plus interior support to prevent background/neighbor color bleed. HSV remains measured on native exclusive pixels.
5. Calibration validation incorrectly prohibited multiple annotated fish from the same reference image. It now allows distinct annotation IDs while preventing reference/validation image/group leakage and balancing source groups.
6. Diagnostics expose raw values, method/scope, mask reliability, class-reference ranges, statistical validation, eligible weights, actual weighted contributions and counterfactual influence. Protected anatomical decisions have zero **actual** feature contribution even when an eligible mixture can be computed.

Native SAM arrays, checkpoints, canonical part associations, Model 2 internal Body50/Head30/Tail20 weights, optional-Tail redistribution and independent rejection rules remain unchanged. A runtime protocol fingerprint prevents references from silently surviving changes to their measurement implementation.

## Data and calibration

Collection used one deterministic augmentation per original source: **337 images**, 1,475 annotated Body candidates, **1,437 accepted Body windows**. Ten windows failed shared/insufficient foreground checks; 28 Body boxes touched a source boundary. Most COCO segmentations are rectangular part-box proxies, so they were **not** treated as verified tissue masks.

There were 98 genuine polygon comparisons: Class A n=1, median IoU .922; Class C n=20, median .800; Rejected n=77, median .773. There are no Class B polygon checks. These incomplete outline checks are not comprehensive segmentation validation.

Reference fitting used WIN capture sources in the training split, five source-group folds and candidate quantile-bin counts 2/4/8. The ten non-WIN phone-gallery training images were excluded from fitting and used as acquisition-family validation. They contain A/B/C Body labels; physical-fish independence is unknown, and Model 2 previously saw the training split. The original COCO test split was excluded from feature selection.

Acceptance requires reference CV improvement over the class prior, all three Body classes in the acquisition holdout, and a positive lower bound of a 90% source-group bootstrap interval for class-balanced Brier improvement. This is a statistical predictive check, not an invented biological grade boundary. It is limited evidence, not production certification. The final bootstrap implementation preserves multiplicity when a source group is sampled repeatedly.

| Feature | Selected metric | Holdout Brier / prior | Improvement 90% interval | Active |
|---|---|---|---|---|
| Size 15% | Body width / Body length | .71012 / .71019 | −.08841 to .01273 | No |
| Surface 5% | Candidate extent / Body length | .69563 / .71276 | −.04401 to .05874 | No |
| Color 5% | Brown HSV proxy | .58357 / .71281 | .08617 to .18636 | Yes |
| Texture 5% | GLCM contrast | .48982 / .71276 | .17687 to .28465 | Yes |

These are class-specific evidence distributions, not arbitrary numeric grades. Color and texture alone do not correctly separate every class: neither selected standalone argmax predicts Class C on the small phone holdout. They remain supporting evidence under the existing Model 2 decision thresholds. Out-of-reference values are excluded rather than extrapolated.

No crack/non-crack labels exist, as confirmed by the user. Surface-line extraction is functional but cannot be certified as crack diagnosis. Existing quality labels also do not establish normal versus abnormal anatomical proportions: the empirical size-quality association failed validation. Verified abnormal-proportion and damage-cause examples are needed before those contributions can be responsibly activated.

## End-to-end evidence

Fresh inference ran unchanged Model 1 and Faster R-CNN Model 2 on GPU, with the existing MobileSAM checkpoint and configured CPU decoder. No labels or saved correction lookup entered inference. No neural weights, annotations or grading thresholds were modified.

- **Development:** 10 images, 18 detected fish with actual color/texture contributions. Body-label comparison: 14 correct automatic outcomes, 1 incorrect automatic outcome, 24 Ungraded and 8 unresolved annotation-to-fish matches; final classes unchanged before/after.
- **Original held-out test:** 17 images, 24 fish with actual feature contributions. Body-label comparison: 48 correct automatic outcomes, 1 incorrect automatic outcome, 28 Ungraded and 23 unresolved matches out of 100 annotated Bodies; final classes unchanged. Coverage is 49%, selective agreement 48/49, total agreement counting abstentions/unresolved as incorrect 48/100. False rejections 0/44 non-Rejected Body labels; 31/56 Rejected labels were missed, including abstentions/unresolved matches. Test labels contain no A and only one B. **This is a Body-label proxy comparison, not independently verified whole-fish accuracy.**
- **Existing saved reviews:** all 12 selected reviewed targets across three original photos still Ungraded. Their unmet anatomical/ownership safeguards were preserved; calibration did not solve those cases. Existing independent Rejected fish remained Rejected.
- **Original `fish-inspection-upload-all (15).csv`:** the six-fish source was rerun and compared in `original_export_15_comparison.csv` (24 feature rows). Fish #2/#3/#5 now expose complete local Body measurements despite other anatomy touching the frame. Fish #1/#6 still have ambiguous Body ownership. All six grades are unchanged; no quality mixture is applied in this specific scene because anatomical/integrity decisions take precedence. Improved measurement availability is not misreported as final scoring influence.
- **Live Analyze Media API:** `1000094984_jpg.rf.083c047101df62435ccf3184566b0560.jpg` produced three applied mixtures. Fish #5 support changed .7154754 → .7130499; Fish #8 .5498616 → .5562772. Fish #3's mixed evidence remained uncertain, so its final support is unavailable and its result remains Ungraded. This is genuine scoring influence even when a class does not change. All 12 saved review rows retained exactly the same SHA-256 before/after the live check.

With color and texture available, effective weights are **87.5% Model 2 / 6.25% color / 6.25% texture**. If only color is available, they are 93.3333% / 6.6667%. The configured weights remain 70/15/5/5/5. Size and surface are excluded, never scored as poor quality. An integrity-protected result does not apply the computed quality mixture.

An actual Class B example in the development responses changes support .890546 → .855595: Model 2 contributes .779228, color .048578 and texture .027790. Their sum is .855595. Removing color changes final-class support by −.005224; removing texture by −.027397. Per-image raw metrics and vectors are saved in the CSVs below.

## Artifacts and checks

All paths below are under `results/qa/body_calibration_20261112/`:

- `native_body_v2/collection_audit.json`, `body_reference_records.json`: source hashes, annotation references, mask checks and raw measurements.
- `calibration/calibration_report.json`, `calibration_proposal.json`: candidates, CV, holdout distributions and provenance.
- `pipeline_development/` and `pipeline_test/`: real per-image responses, `before_after.csv`, `feature_contributions.csv`, and `summary.json`.
- `reviewed_pipeline/annotator_comparison.csv` and raw source responses: unchanged difficult-case comparison.
- `live_api/api_export.csv`, `before_after.csv`, `response.json`, `audit.json`: actual API grading, measurements, contributions and unchanged review hashes.
- `calibration_revision_audit.json`: the corrected repeated-cluster bootstrap changed only uncertainty intervals. Acceptance flags, reference records, bins and all inference/evidence inputs are identical to the artifact used for the frozen test run; no retuning on test outcomes occurred.
- `active_policy_checks.xml`: **150 passed** with the real policy enabled, including native background invariance, reciprocal/rotation geometry, no texture upsampling, local clipping, shared/missing-neighbor exclusion, reference leakage/fingerprint gates and exact synthetic all-five-source arithmetic.
- `software_checks.xml`: initial broader run **2,367 passed, 6 failed, 6 skipped, 127 subtests passed**. Failures concerned three expert-library fixture paths, legacy unchanged-score explanatory text, the upload JavaScript harness, and model-switch response equality with learning-source metadata. The continuation corrected these fixtures/expectations while preserving production access restrictions and additive learning metadata.
- `continuation_software_checks.xml`: final full regression run **2,381 passed, 6 skipped, 127 subtests passed; zero failures**. This run isolates its database and disables the new policy for legacy-policy tests; explicit weighted-policy tests inject their intended configurations. The prior 150-check active-policy run remains separately recorded.
- `live_api/applied_evidence.csv` and `applied_evidence.xlsx`: exports generated from the actual nine-fish live response. Three fish applied the mixture; six did not. All six have zero applied mixture weights and actual contributions. The Excel file contains 45 component evidence rows and retains long JSON in Extended Evidence. Legacy exports without weighted reports keep their original sheet layout. Analyze Media CSV and details now expose the same eligible/applied distinction.

The full 70/30 mixture is demonstrated only with software fixtures, not validated real examples. No measured improvement in final-class accuracy is claimed. Remaining work is obtaining verified abnormal-size and damage-cause labels, stronger per-instance mask ground truth, and a representative independently verified whole-fish test cohort.

Reproduce collection and reference fitting:

```powershell
python -m src.evaluation.collect_body_references --output results/qa/body_calibration_20261112/native_body_v2
python -m src.evaluation.build_body_calibration --records results/qa/body_calibration_20261112/native_body_v2/body_reference_records.json --output results/qa/body_calibration_20261112/calibration
python -m src.evaluation.evaluate_body_feature_pipeline --calibration configs/supporting_feature_calibration.json --cohort test --output results/qa/body_calibration_20261112/reproduced_test
```

The collection caches SAM masks; only the initial collection needs new SAM inference. Use the installed CUDA-enabled Python interpreter for the pipeline evaluation.
