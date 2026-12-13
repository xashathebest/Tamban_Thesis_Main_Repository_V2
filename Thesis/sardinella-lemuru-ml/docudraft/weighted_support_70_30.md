# Overall grading evidence: 70% Model 2, 30% supporting features

The active policy is `configs/weighted_support.yaml`: Model 2 **70%**, anatomical size/ratios **15%**, surface evidence **5%**, HSV **5%**, texture **5%**. The weights sum to one. The previous provisional score transfers are disabled and cannot stack on this policy. Existing reviewed major-damage class-eligibility restrictions and independent Head-integrity decisions remain safeguards.

Model 2's internal Body 0.50, Head 0.30 and Tail 0.20 weights are unchanged. Tail-optional inference still redistributes an unavailable Tail proportionally to Body 0.625 and Head 0.375. Original anatomical class scores, internal weights and per-part contributions remain recorded.

For reliable, calibrated components `V`, the calculation is:

`effective_weight[i] = configured_weight[i] / sum(configured_weight[j] for j in V)`

`final_support[class] = sum(effective_weight[i] * class_evidence[i][class] for i in V)`

With all features valid, Model 2 contributes exactly 70%. If only Model 2 and size are valid, their effective weights are 82.3529% and 17.6471%. If all supporting features are excluded, Model 2 contributes 100%; its original grade, score scale and uncertainty are preserved. Missing features never receive a default poor class or zero-quality penalty.

**Score semantics:** Model 2 emits independent detection-derived anatomical support, not a calibrated whole-fish probability distribution. Its raw internally weighted class values are retained rather than silently normalized into higher confidence. Feature vectors are empirical class frequencies from reviewed reference bins. Overall weights sum to 100%; competing class support values need not sum to 100% when the original Model 2 vector does not. Final support is explicitly labeled evidence support, not validated accuracy or a probability of correctness.

## Measurements and calibration

All four feature families use current, source-bound fish-owned MobileSAM pixels. Shared neighbor pixels are removed from derived support without modifying native masks or model ownership assignments. Ownership conflicts, incomplete crops, native clipping, stale source pixels and unusable anatomical geometry exclude affected measurements.

- **Size:** anatomical centerline length and perpendicular Body widths; width/length, reciprocal length/width, Body width/Body length and width-profile variability. Six-angle geometry tests retain orientation independence. Absolute pixel length is display-only and cannot define a biological size-grade reference. Centimeter features require validated physical calibration.
- **Surface:** RGB-supported localized dark-line candidates, count, normalized line extent and candidate area/fish area. A missing candidate is not a declaration of no damage. Candidates are never renamed confirmed cracks merely because they enter a calibrated quality-evidence mapping.
- **HSV:** exclusive Body foreground intersected with its owned part region, with saturation-weighted circular hue and existing HSV proxies. Rectangular background statistics cannot substitute for missing masks.
- **Texture:** exclusive foreground GLCM, LBP and interior gradients. The runtime now uses the diagnostic fish-owned mask for these measurements as well as color. Reviewed mask validation metadata is retained correctly; extraction does not validate itself.

`configs/supporting_feature_calibration.json` now enables **color and texture Body-quality references** derived from the existing COCO part/grade annotations. Size and surface-pattern calibration failed the acquisition holdout gate and remain excluded. See [the empirical activation report](body_feature_activation_20261112.md) for actual images, CSV exports, limits and reproducible validation. No crack-cause annotations exist.

An approved feature entry requires:

1. `enabled: true`, `calibration_validated: true`, a nonempty `calibration_id`, matching `source_id`, and the exact versioned `measurement_method` listed in `src/inference/supporting_feature_fusion.py`.
2. `review_provenance` with `reviewer`, `review_reference` and `validation_report`.
3. `bins`: explicit reviewed half-open measurement ranges, e.g. a mapping from an approved ratio metric to `[lower, upper]`. No numeric biological boundaries are invented by the loader. Bins must be disjoint and each must contain reference specimens.
4. `reference_records` and separate `validation_records`. Each record has `specimen_id`, original `image_sha256`, `capture_group`, annotator `grade`, numeric `metrics`, `reviewer`, `annotation_reference`, and true `annotation_verified`, `measurement_validated`, and `ownership_validated` flags. Duplicate specimen IDs and reference/validation image or capture-group leakage are rejected. Multiple separately annotated fish in one image are allowed; source balancing prevents them being counted as independent captures. Engineering mask checks do not imply manually verified tissue outlines.

For a new measurement inside exactly one approved bin, class evidence is the observed A/B/C class frequency among its reference specimens. Out-of-reference measurements and capture-context/method mismatches are excluded. No regression model, extra neural network or handpicked numeric grade is introduced. Rejected reference classes are not used to teach visual quality proxies the independent missing-Head rule.

## Verdict safeguards and explanations

The weighted stage runs after existing Head-integrity verification. A confirmed missing Head still independently produces Rejected. Existing Model 2 rejection/override decisions remain protected. Essential Head/Body evidence, ownership, frame/temporal acceptance and uncertainty safeguards cannot be replaced by feature measurements. Accepted calibrated evidence may resolve a purely low-support/low-margin quality decision; conflicting evidence may instead leave the final grade Ungraded. Final support and margin gates remain unchanged.

`analysis.supporting_feature_fusion` records each component's raw measurements, measurement reliability, exclusion reason, calibration/reference provenance, class vector, configured/effective weight and weighted class contribution. Actual influence is measured by removing that feature and recomputing the remaining valid mixture: the record shows the resulting grade and final-class support difference. The original Model 2 decision remains alongside the final one.

Analyze Media details and CSV exports expose these records. Final grade, support, component sum, image labels and counters use the same result. The status endpoint exposes the overall policy and calibration availability. Saved review cases retain their original identity when no supporting component is used; applied feature results receive a separate policy, calibration and measurement-code fingerprint. Reviews are not rewritten or reused as calibration approvals.

The November 15 repair adds explicit calculation/validation status, applied weight, and original Model 2 fallback evidence. When every supporting component is excluded, `original_model2_decision` records the original Model 2 vector and its actual 100% decision weight while `contribution_applied` remains false for the unused supporting mixture. CSV/XLSX and the viewer distinguish this from a protected decision with no applied mixture. The CSV field key `overall_applied_weights` is stable; its standalone header now says **Overall Applied Decision Weights (JSON)**. See [the repair and verification report](features1_implementation_20261115.md).

## Actual annotation evaluation

Fresh inference used the unchanged Faster R-CNN part checkpoint, Model 1 and MobileSAM on three original stored photos (**18 detected fish**). The evaluation read existing annotations only for comparison, passed no labels to inference, performed no saved-grade lookup, fitted no thresholds and opened the annotation database read-only.

Twelve distinct examples were externally verified in the saved review records: **nine Class B and three Rejected**, all from `learning_train`. None had manually verified masks. They were selected for review because their original AI result was Ungraded, so this is **not an independent held-out accuracy cohort**.

| Verified grade | Raw updated result | Count |
|---|---|---:|
| Class B | Ungraded | 9 |
| Rejected | Ungraded | 3 |

All 12 matched their current detected instance by original-source bounding box; there were no unresolved matches, duplicate labels or label conflicts. Automatic coverage was **0/12**. Accuracy counting abstentions as incorrect was **0/12** on this selected set. Selective automatic accuracy is undefined because no automatic classifications were issued. There were no false automatic classifications/rejections, but that is not evidence of accuracy at zero coverage; all three annotated Rejected cases remained missed through abstention. Other independently rejected fish in the source images retained their Rejected decisions.

These particular annotation failures are **not solved by installing weights**. A fresh rerun after color/texture activation still leaves these 12 reviewed cases Ungraded through the preserved essential-anatomy/ownership safeguards. Their labels were not used to fit references, certify masks, relax anatomy gates or force a desired class. Other photos now have genuine feature contributions; see the activation report.

Software controls demonstrate genuine feature influence: all four active calibrated components produce final C support **0.615** for a synthetic Model 2 A=0.55/C=0.45 example, and each component can independently change a borderline class. A full Analyze Media test verifies all four effective weights, final class/support, counters and CSV with source-owned native masks. These controls prove implementation, not biological accuracy.

Artifacts: `results/qa/weighted_support_20261112/annotator_comparison.json`, `annotator_comparison.csv`, three source-hash `*.prediction.json` responses, `runtime.json`, and `software_checks.xml`.

Reproduce fresh raw-model evaluation:

```powershell
$env:FISH_WEIGHTED_SUPPORT='1'
$env:FISH_DEVELOPMENT_FEATURE_SUPPORT='0'
python -m src.evaluation.evaluate_weighted_grading --output results/qa/weighted_support_20261112
```

Use `--reuse-predictions` to reproduce matching and metrics from saved responses without rerunning models. A representative, independently held-out annotated cohort with verified masks/measurements is required before claiming validated final-grade accuracy or activating all four feature calibrations.

The completed regression suite passed **582 tests and 5 subtests**. An additional **82 checks passed with the shipped policy enabled**, and the Chrome desktop/mobile Analyze Media workflow passed **21 checks**. The deployed API and CSV were verified on the six-fish crowded source; its original grades, support values, anatomy weights and independent Head-integrity decisions matched the earlier baseline exactly. Read-only review-bank fingerprints confirmed all **12 saved review cases** remained unchanged.

The normal dashboard backend has been reloaded with the weighted policy enabled and provisional transfers disabled. Color and texture can contribute when their current exclusive Body windows pass checks and fall within fitted reference support. With both available, effective weights are Model 2 87.5%, color 6.25%, texture 6.25%. With only color, they are 93.3333% and 6.6667%. Anatomy/integrity decisions still take precedence; diagnostics distinguish a computed mixture from an applied decision. Refresh Analyze Media for the updated explanations. The full 70/30 mixture is **not validated or fully activated** because size and surface evidence did not pass validation.
