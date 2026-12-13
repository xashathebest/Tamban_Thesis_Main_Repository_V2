# TAMBAN — IMPROVE GRADING INTELLIGENCE AND FEATURE VISUALIZATION

Use the entire repository, existing models, MobileSAM, annotated datasets, human-verified classifications, and `fish-inspection-upload-all (23).csv` to improve the current grading pipeline.

## 1. Fix mathematical measurement errors

Investigate incorrect width calculations. In CSV #23, Fish #1 has an original estimated width of 424 px but a new feature width of 1748 px. Fish #7 also has an abnormally large calculated width.

- Fix centerline tangent and normal vector calculations.
- Ensure width is measured perpendicular to the local anatomical centerline.
- Verify coordinate transformations and mask intersection calculations.
- Calculate the full longitudinal width profile, maximum width, median width, H/W, W/L, area, and anatomical proportions.
- Distinguish fin-inclusive silhouette width from actual Body width.
- Prevent longitudinal distances from being incorrectly interpreted as width.
- Validate calculations using rotated, curved, crowded, and synthetic test masks.

## 2. Improve feature visualization

Make every feature visually distinct and easy to inspect.

- MobileSAM: subtle full-fish outline with minimal transparency fill.
- Cracks: bright red localized lines and contours.
- Length: cyan anatomical centerline with endpoint markers.
- Width: yellow perpendicular measurement lines with endpoint markers.
- Color: orange/yellow localized discoloration heatmap.
- Texture: purple surface-irregularity heatmap.
- Add individual opacity controls, legends, measurement labels, and feature-specific visibility toggles.
- Avoid overlapping text, unnecessary bounding boxes, and opaque masks.
- Ensure every overlay represents actual calculated evidence, not decorative or fabricated regions.

## 3. Improve mathematical feature intelligence

Use complete fish-owned MobileSAM pixels as the primary feature source.

- Size: analyze normalized width profiles, abnormal proportions, and anatomical shape deviation.
- Cracks: calculate candidate density, normalized length, affected area, and validated severity.
- Color: analyze HSV distributions, discoloration coverage, yellowing, browning, and dark patches.
- Texture: analyze GLCM, LBP, contrast, homogeneity, entropy, and surface irregularities.

Use class-specific reference distributions derived from annotator-verified fish.

## 4. Rebuild whole-fish calibration

Replace incompatible Body-only calibration references with properly validated whole-fish measurement references.

Resolve calibration_measurement_protocol_mismatch.

Use the existing annotated datasets and verified examples from Review & Teach. Recalculate historical features using the corrected whole-fish extraction protocol where original images and verified instance labels are available.

Do not fabricate reference data or reuse held-out test examples for calibration.

## 5. Improve Model 2 reliability

When essential anatomical evidence is missing or confidence is insufficient:

- Perform targeted secondary inference using isolated, padded MobileSAM fish crops.
- Improve Head, Body, and Tail associations.
- Investigate missed headless fish and distinguish anterior clipping from posterior clipping.
- Preserve independent headless rejection.
- Do not mistake a severed Tail for a missing Head.

Avoid unnecessary repeated inference when the initial result is reliable.

## 6. Implement intelligent weighted grading

Maintain the following weights:

- Model 2: 70%
- Size: 15%
- Cracks: 5%
- Color: 5%
- Texture: 5%

Calculate class-specific support for each feature and combine reliable evidence mathematically.

Use supporting features to resolve uncertain or borderline classifications when validated. Do not blindly lower confidence thresholds or treat unavailable features as poor quality.

Preserve Model 2's internal anatomical weights and existing safeguards.

## 7. Use incremental learning

Continue using the existing Ungraded-only Review & Teach mechanism.

Use annotator-verified examples to update compatible mathematical reference distributions and case-based similarity matching without retraining existing neural networks.

Preserve original AI grades separately from human-verified and learning-assisted grades.

## 8. Validate and optimize

Compare the updated system against CSV #23 and previously successful and failed images.

Measure feature accuracy, grading accuracy, headless recall, false rejection, Ungraded rate, feature contributions, and processing latency.

Ensure the UI, backend calculations, grading engine, and CSV exports remain consistent.

Do not declare completion until the mathematical errors are resolved and actual feature contributions are demonstrated on eligible fish.

Preserve all existing models, functionality, and GPU acceleration.

**FINAL GOAL:** Deliver an accurate, visually clear, mathematically explainable hybrid fish grading system that uses the full MobileSAM silhouette and meaningful supporting features to improve classification reliability without unnecessary model retraining.