# TAMBAN — ACTIVATE AND INTEGRATE SUPPORTING FEATURES INTO FISH GRADING

**Objective:** Make the existing mathematical and image-processing features actively contribute to final fish classification, instead of merely calculating measurements and displaying them.

Use all available resources in the repository, existing annotated datasets, research ZIP, verified fish labels, MobileSAM masks, calibration records, and inspection CSV exports.

## 1. Preserve the 70/30 Grading Architecture

Maintain these exact configured weights:

| Component | Weight |
|---|---:|
| Model 2 anatomical grading | 70% |
| Size and H/W analysis | 15% |
| Crack detection | 5% |
| Color / HSV analysis | 5% |
| Texture analysis | 5% |
| **Total** | **100%** |

Preserve Model 2's internal Body 50%, Head 30%, Tail 20% weighting, including optional-Tail redistribution.

Do not change the existing trained Model 1 and Model 2 weights.

## 2. Make Each Supporting Feature a Real Grading Component

**A. Size and anatomical proportions — 15%**

Use the complete MobileSAM fish silhouette to calculate:
- Anatomical length
- Maximum and median perpendicular Body width
- Width-to-length ratio
- Height-to-width ratio
- Normalized width profile
- Abnormal proportions

Fix existing width calculation errors. Ensure width is measured perpendicular to the local centerline, never along the fish's length.

Use these measurements to determine whether proportions support Class A, B, or C.

**B. Crack detection — 5%**

Use validated fish-owned pixels to identify:
- Actual cracks and splits
- Crack count and localized length
- Affected surface area
- Normalized crack density
- Damage severity

Distinguish genuine damage from natural fish texture, shadows, and anatomical boundaries.

Only validated damage evidence should influence grading.

**C. Color analysis — 5%**

Use fish-only pixels and normalized HSV measurements.

Calculate:
- Yellowing
- Browning
- Dark patches
- Discoloration coverage
- Brightness and saturation distributions

Use verified color patterns to determine whether color characteristics support each quality class.

**D. Texture analysis — 5%**

Use GLCM, LBP, entropy, contrast, homogeneity, and edge-density measurements to quantify surface characteristics.

Identify meaningful texture abnormalities and determine their relationship with annotator-provided quality grades.

## 3. Fix Calibration So Features Can Actually Be Used

The previous research export showed that the features were being calculated but excluded by calibration and measurement-protocol failures.

Investigate and resolve:
- `calibration_measurement_protocol_mismatch`
- `current_exclusive_whole_fish_source_unavailable`
- `experimental_mask_requires_ownership_validation`
- Unvalidated anatomical measurements
- Inconsistent runtime and grading evidence

Rebuild the feature calibration using compatible whole-fish measurements.

Use existing annotator-verified reference data. Audit dataset splits, duplicate specimens, and cross-role identity conflicts before calibration.

Calibrate each feature independently using class-specific reference distributions and appropriate statistical methods.

Do not assume that an arbitrary measurement automatically indicates Class A, B, or C.

## 4. Make Features Influence Actual Decisions

For each fish, generate:

- Model 2 class-support scores
- Size-based class-support scores
- Crack-based class-support scores
- Color-based class-support scores
- Texture-based class-support scores

Combine validated evidence using the configured weights.

Features must be capable of:
- Supporting an existing Model 2 classification
- Strengthening a borderline classification
- Resolving uncertainty when their combined evidence is sufficiently reliable
- Detecting quality problems that Model 2 may have overlooked

Missing or unreliable features must not automatically reduce fish quality.

Redistribute weights only across eligible evidence, and report the actual effective weights.

If Model 2 cannot establish essential anatomical evidence, do not force a grade from the supporting 30% alone without a separately validated fallback decision process.

Keep headless-fish rejection as an independent anatomical integrity decision. Supporting features must not override confirmed missing-Head evidence or create false rejection.

## 5. Use Existing Human-Verified Examples

Use the existing Ungraded-only Review & Teach database.

- Preserve original AI predictions.
- Use externally verified grades to improve mathematical calibration.
- Keep human corrections separate from AI predictions.
- Use reviewed examples for similarity-based assistance.
- Do not automatically modify already graded fish.
- Avoid using held-out test examples during calibration.

Do not retrain existing neural networks as part of this implementation.

## 6. Improve the Feature Monitor

For every fish, display:

- Raw feature measurements
- Feature reliability
- Calibration status
- Class-specific supporting scores
- Configured weight
- Effective weight
- Actual contribution to each grade
- Model-only result versus combined result
- Whether the feature changed or strengthened the final classification
- Exact reason when a feature is excluded

Ensure the UI, CSV export, and grading engine use the same authoritative evidence.

## 7. Mandatory Testing

Test the system using annotator-verified examples from Classes A, B, C, and Rejected.

Measure:
- Model-only accuracy
- Combined-system accuracy
- Precision and recall per class
- False-rejection rate
- Feature contribution frequency
- Ungraded rate
- Performance on crowded and isolated fish

Compare the 70/30 system against the original Model 2-only baseline.

A feature should remain diagnostic-only until it demonstrates reliable evidence and acceptable performance on independent validation data.

## FINAL ACCEPTANCE CRITERIA

The implementation is complete only when:

1. All four supporting features calculate actual measurements.
2. Their mathematical results pass appropriate reliability checks.
3. Their class-specific evidence is calibrated against verified examples.
4. Validated features actually contribute to final grading.
5. The Feature Monitor shows their real contributions.
6. The exported CSV confirms the same results.
7. The combined system demonstrates measurable improvement over Model 2 alone without increasing unacceptable false classifications.

**Most importantly: Do not stop at making the features calculate. Make them useful in deciding fish quality.**

Preserve all existing models, segmentation functionality, active-learning records, grading safeguards, and GPU acceleration.