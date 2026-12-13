# features1.md implementation and verification — November 15, 2026

This is the historical Body-sampling implementation. See the
[November 17 execution report](features1_execution_20261117.md) for current
full-fish measurements, the CSV #23 width repair, recalibration and verification.

Implemented the software/evidence repairs in [features1.md](features1.md). **Size and crack quality calibration still fail the installed holdout requirements and remain excluded from grading.** Existing part-quality annotations cannot establish crack cause, severity, or abnormal anatomical proportions. No approval flags, reference labels, quality thresholds, model weights, or headless-rejection rules were changed to make these features appear active.

## Repairs

| Problem | Resulting behavior |
|---|---|
| Body diagnostics depended on the 70/30 scoring switch | Native Body measurement runs independently of scoring. Missing support records a reason for every feature. An optional extraction failure retains the anatomical verdict and excludes failed measurements. |
| Reviewed Body support could be incomplete because it was compared with the wrong source-mask path | Crop completeness uses the full reviewed Body pixel count, with original frame identity, dimensions, digest, and ownership provenance retained. Missing Head alone does not invalidate owned Body pixels. |
| Display contours could lose holes or disappear at their vertex budget | Lossless half-open native row runs encode exact Body sampling support, color-proxy support, and each retained RGB-supported surface candidate. Invalid/stale/foreign support is withheld. Native SAM masks remain unchanged. |
| JPEG/downscaled previews changed sampled color and native detail | Segmentation previews use full-resolution, lossless PNG source pixels. The browser applies one common image/annotation transform for zoom and pan. |
| Crack fill and text obscured the fish | Default thin amber dashed candidate outlines are clipped to both candidate pixels and their assigned Body support. Optional low-opacity tint remains available. Detail text is outside the fish. Suspected candidates are never promoted by unvalidated severity. |
| Body measurements could show a different whole-fish producer when the scoring Body profile failed | The viewer uses the matching Body observation-window geometry, or reports why that profile is unavailable. Thin cyan length and gold width lines have endpoint markers; L, W, H/W and W/L appear outside the image. |
| Brightness replaced original texture with opaque grayscale | A subtle sample tint is the default. Optional HSV V heatmap and yellow/brown/dark proxy modes preserve the original texture and exclude background/neighbor pixels using exact sample support. |
| Feature inspection was cluttered | Four separate feature controls, explicit one/all fish selection, candidate dropdown/click inspection, collapsible off-image evidence, a legend, opacity settings, and original-image comparison. New inspections clear prior candidates/readouts. |
| CSV surface fields used a different extractor from the viewer | CSV surface locations, counts/status and extent use the same Body producer, with a legacy fallback for old results. The complete supporting report remains the source of raw scoring evidence. |
| Body scoring use was asserted on unrelated legacy producers | Application metadata is written to the matching Body feature/overlay. Calculation status, grade validation, exclusion reason, configured/effective/applied weight, actual class contributions, and original Model 2 fallback use are explicit. |

Texture shows the **Body source region for its masked 128-pixel interior resample**, rather than claiming a native per-pixel defect map. Dark pixels inside the fish remain in the established calibrated color protocol; the system cannot identify and silently remove genuine shadows without a different, independently validated protocol.

## Calculations and grading

The existing smooth anatomical-axis/native-boundary implementation remains the numerical measurement protocol. Native Body geometry, color summaries, texture extraction, and surface-candidate metrics were not replaced, so their installed implementation-bound calibration references remain valid. New controls test Body geometry at 0°, 30°, 60°, 90° and 135°, reciprocal ratios, native pixel ownership, mask holes, fragmented Body windows, missing Head, failure handling, and texture-resolution abstention.

Configured weights remain Model 2 **70%**, size **15%**, surface **5%**, color **5%**, texture **5%**. Only reliable calibrated components receive effective weights. Existing color/texture calibration genuinely contributes; size/surface validation remains failed. Model 2's internal 50/30/20 anatomy weighting and the independent Head-integrity pathway remain unchanged. Original Model 2 decisions, protected rejection, missing anatomy and uncertainty retain their safeguards.

## Actual photographic evidence

Ran the registered Model 1, selected Faster R-CNN Model 2 (`6e6f30d2aaa03feb6514e6b2de0308a47add518d9a17d9a4062e643d67184339`), and existing MobileSAM on CUDA. Source files are verified against the original saved SHA-256 identities. No inspection history or saved human review was used as a calibration label.

| Scene | Fish detected | Exact Body sample regions | Retained surface candidates | Supporting mixtures applied | Verdicts |
|---|---:|---:|---:|---:|---|
| Retained annotated photograph | 9 | 5 | 1 | 3 | 2 Class B, 7 Ungraded |
| Retained crowded photograph | 6 | 4 | 3 | 0 | 2 Rejected, 4 Ungraded |
| Natural isolated photographic crop, original bounds [0, 150, 210, 500] | 1 | 1 | 1 | 0 | 1 Ungraded |

All 15 verdicts in the two prior photographs were preserved. Support differences from the saved November 12 run were at most **0.0002490878**; the comparison does not claim bitwise equality or independently measured accuracy. Color/texture still influence three quality decisions. The feature monitor reports **zero contradictions across all 16 observations**.

The isolated crop has assigned Body evidence without an assigned Head. Its native color and surface measurements remain available; size abstains because its profile is unresolved, texture abstains because native sampling resolution is insufficient, and the final decision stays Ungraded. No unsupported measurement was manufactured to avoid that outcome. Synthetic orientation controls separately verify resolved anatomical dimensions.

The prior 640×640 JPEG preview changed **158,517 source pixels**. Its replacement PNG is pixel-exact. The crowded source formerly displayed at **1280×720** now retains the original **3840×2160** pixels. Native candidate areas, exact support membership, color proxy coverage, scoring arithmetic, CSV fields and monitor statuses were checked on the actual outputs.

Artifacts:

- [Real-model audit](../results/qa/features1_20261115/real/audit.json), [feature measurements and contributions CSV](../results/qa/features1_20261115/real/feature_evidence.csv).
- [Annotated-photo overlays](../results/qa/features1_20261115/real/annotated_photo.overlays.png), [original](../results/qa/features1_20261115/real/annotated_photo.original.png).
- [Crowded-photo overlays](../results/qa/features1_20261115/real/crowded_photo.overlays.png), [original](../results/qa/features1_20261115/real/crowded_photo.original.png).
- [Isolated-photo overlays](../results/qa/features1_20261115/real/isolated_photo_crop.overlays.png).
- Per-scene JSON responses and CSV exports are alongside those files.

## Software and browser verification

The full regression run passed **2,460 tests**, with **6 skipped** and **127 subtests passed**; results are recorded in [full_suite.xml](../results/qa/features1_20261115/full_suite.xml), including the new native-pixel and export regressions. Historical width/provisional/structural test modules explicitly select the historical policy they test; production policy settings remain unchanged and the active 70/30 path has separate regression and real-checkpoint coverage.

All **32 Chrome desktop/mobile checks** pass: native candidate pixels, unobscured texture, exact sample scope, transparent heatmap, candidate selection/status, measurement lines, zoom/pan/browser-fullscreen alignment, original comparison, mobile overflow, no additional inference/grade mutation, and clearing new-inspection evidence. [Browser results](../results/qa/features1_20261115/browser/anatomical_debug_browser.json), [desktop screenshot](../results/qa/features1_20261115/browser/anatomical_debug_desktop.png), [mobile screenshot](../results/qa/features1_20261115/browser/anatomical_debug_mobile.png). Physical-camera capture was not part of this verification.

Reproduce from the project root:

```powershell
python -B -m pytest -q tests --basetemp results/qa/features1_recheck
python -B -m src.evaluation.verify_feature_evidence --output results/qa/features1_recheck_real
python -B tests/viewer_features_browser_smoke.py
```

The photographic verifier requires the existing checkpoint/source files; it does not download replacements or modify the calibration artifact. Restart the backend and re-analyze media to populate new evidence fields. Historical measurements without native source support remain unavailable for these overlays.
