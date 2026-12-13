# TAMBAN — FIX FEATURE CALCULATIONS, VALIDATION & VISUAL OVERLAYS

Investigate and fully repair the existing MobileSAM-based feature analysis and grading pipeline, including the visual evidence overlays in Analyze Media.

**Current problems:**
- Crack overlays are cluttered and sometimes cover or obscure fish.
- Suspected cracks are difficult to distinguish from actual damage.
- Body height/width measurements are not clearly represented on the fish.
- Brightness and HSV analysis display numerical values but lack meaningful visual evidence.
- MobileSAM masks frequently fail validation.
- Size and crack calibration remain unsuccessful.
- Features are calculated but often excluded from the final 70/30 grading system.
- Runtime evidence, grading contributions, and UI statuses sometimes disagree.

## 1. Fix MobileSAM and Feature Calculations

- Improve individual fish segmentation, Body-region isolation, and mask ownership.
- Separate Body measurement validity from missing Head detection.
- Resolve unnecessary mask validation failures without bypassing genuine safeguards.
- Fix orientation-independent anatomical length, width, H/W ratio, crack detection, HSV color, and texture calculations.
- Use actual fish-owned pixels, excluding background and neighboring fish.
- Use verified reference data for feature calibration wherever available.
- Maintain accurate source coordinates between the image, masks, measurements, and overlays.

## 2. Redesign Crack Detection Overlay

The current crack overlay is cluttered and may obscure fish surfaces.

- Highlight only detected crack candidates, not the entire fish.
- Draw precise, thin crack contours or centerlines with subtle transparency.
- Restrict each crack overlay to its assigned fish's valid Body mask.
- Prevent masks from spilling into neighboring fish.
- Differentiate suspected, validated, and rejected crack candidates.
- Remove overlapping text labels directly on the fish.
- Display crack count, length, severity when validated, confidence, and status in a separate evidence panel.
- Allow individual crack candidates to be selected and inspected.
- Never display a suspected crack as confirmed damage.

## 3. Improve Height/Width Measurement Visualization

Make anatomical measurements clearly visible on the image.

- Display a thin longitudinal centerline representing fish length.
- Display a perpendicular measurement line showing actual Body width.
- Mark the anatomical endpoints and measurement locations.
- Show Body length, width, H/W ratio, and width-to-length ratio.
- Support horizontal, vertical, and diagonal fish.
- Keep measurement lines thin, readable, and non-obstructive.
- Show whether measurements are Estimated, Validated, or Applied.
- Display why measurements are unavailable when the Body profile cannot be resolved.

## 4. Improve Brightness and Color Overlays

Make HSV and discoloration analysis visually interpretable.

- Highlight the actual fish-owned region used for HSV analysis.
- Provide an optional subtle brightness/discoloration heatmap.
- Display representative color measurements and HSV values in the evidence panel.
- Show abnormal yellowing, browning, and discoloration regions when supported by measurements.
- Exclude backgrounds, shadows, and neighboring fish from sampled regions.
- Avoid covering the original fish texture with opaque overlays.
- Clearly indicate whether brightness is measured, validated, and contributing to grading.

## 5. Redesign Overlay Controls and Evidence UI

Create a clean and professional inspection visualization.

- Separate toggles for Crack Detection, Measurements, Brightness/Color, and Texture.
- Allow selecting one fish or all fish.
- Default to highlighting only the selected fish's evidence to avoid clutter.
- Use consistent colors and an understandable legend.
- Move detailed measurements and candidate descriptions into a collapsible side panel.
- Prevent overlapping labels and text covering fish.
- Provide opacity controls and a clean original-image comparison.
- Keep overlays synchronized with zoom, pan, resizing, and fullscreen.
- Render all annotations using the same source coordinates and instance IDs.
- Ensure overlays update correctly after each inspection.

## 6. Fix Feature-to-Grading Integration

Preserve the existing grading distribution:

- Model 2: 70%
- Size/H-W analysis: 15%
- Crack detection: 5%
- Color analysis: 5%
- Texture analysis: 5%

Ensure the backend, CSV export, grading engine, and UI all use the same authoritative feature evidence.

Display for every feature:
- Raw measurement
- Calculation status
- Validation status
- Configured weight
- Effective weight
- Actual grading contribution
- Reason for exclusion when unavailable

Do not apply unvalidated measurements, force grades, or fabricate evidence.

Preserve the independent headless-rejection pathway and all existing grading safeguards.

## 7. Verify Actual Functionality

Use the existing repository, models, MobileSAM, annotated images, previous inspection CSVs, and available computational resources.

Test both isolated and crowded fish scenes.

Verify:
- Crack overlays accurately follow their fish-owned pixels.
- Crack candidates are distinguishable from genuine validated damage.
- Length and width lines correspond to actual anatomical measurements.
- Brightness overlays show the exact sampled regions.
- Overlays remain correctly aligned while zooming.
- Reliable features contribute to grading when calibrated.
- Unreliable features remain excluded with clear explanations.
- CSV values, visual evidence, and scoring results are consistent.

Compare before-and-after results and provide actual evidence of improvements.

**FINAL GOAL:** Make all existing mathematical and image-processing features reliable, visually understandable, and correctly integrated into grading.

The user must be able to click any fish and immediately understand WHAT was detected, WHERE it was measured, HOW the result was calculated, whether it is reliable, and HOW it contributed to the final grade.

Do not merely redesign the UI or enable disabled scoring flags. Fix the actual underlying calculations, evidence validation, and overlay rendering while preserving existing models and functionality.