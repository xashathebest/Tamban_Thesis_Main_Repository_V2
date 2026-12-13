# CSV #20 and Feature Monitor audit — 2026-11-15

The audit uses the exact retained `SAME FISHESarrg.jpg` pixels (3840 × 2160), not a resized screenshot or reconstructed image. The encoded source SHA-256 is `82a2c691ac2845959e417e5b6d68d65b1df7e2d55d0e7e3a6dea406a87e2eda1`; the decoded native-pixel SHA-256 is `a5e832e34799fae5399a5d7c685c4d1f15ba4ec46a7c0807757db290263c798a`. Source lookup reads the inspection database without modifying history, saved reviews, or learning records.

## Grade provenance

CSV #20 contained seven fish and six human corrections. Its previous mixed “Final classification” distribution was three Class B and four Rejected. That distribution was not automatic classification performance.

| Population | Class A | Class B | Class C | Rejected | Ungraded |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original AI Grade | 0 | 0 | 0 | 1 | 6 |
| Human-Verified Grade | 0 | 3 | 0 | 3 | — |
| Learning-Assisted Grade, accepted only | 0 | 0 | 0 | 0 | — |

Results grouping, viewer colors, grade counts and the exported final AI classification now use the Original AI Grade. Cards, zoom details, PDF reports, CSV/Excel exports and the Feature Monitor show the three grade sources separately. Reviewed labels require a current, verified, non-excluded case. Learning suggestions require explicit acceptance before they count as Learning-Assisted Grades. Neither population increases automatic classifications or establishes automatic accuracy.

Human reviews no longer repaint the image with manual grades next to AI confidence values. Reviewed labels also stay out of saved original-AI snapshots. The review workflow still saves, edits, deletes and restores human labels on rerun.

## Body measurements and ownership

The five usable Body boxes are short observation windows on long fish. Their own principal-axis ratios were below the standalone silhouette orientation gate. Treating those windows as complete elongated fish caused all five size measurements to fail.

The repaired protocol can orient a Body window using its current parent’s exclusive native foreground. Parent/frame identity, connectedness, parent-axis elongation and unit-vector checks must pass. Neighbor pixels are excluded. The unsigned orientation establishes neither head/tail polarity nor complete fish length. Standalone windows retain the original orientation gates. A complete, exclusive Body observation can remain measurable when other anatomy is frame-clipped; full-fish and Head safeguards remain in force.

Normal and reviewed Body paths now publish their frame IDs consistently. Supporting Body evidence requires an exact native frame-pixel hash, parent identity, complete unclipped Body window, unchanged native pixels, and no ownership/context blockers. The monitor distinguishes checked Body windows, Head geometry and independently reviewed whole-fish masks.

| CSV #20 fish | New detector ID | Body length, px | Maximum width, px | Width/length |
| --- | --- | ---: | ---: | ---: |
| 1 | 1 | 691.376 | 436.5 | 0.631 |
| 2 | 2 | 864.054 | 432.0 | 0.500 |
| 3 | 4 | 385.372 | 445.0 | 1.155 |
| 5 | 5 | 630.832 | 412.5 | 0.654 |
| 6 | 6 | 716.424 | 469.0 | 0.655 |

These describe the assigned Body observation, not whole-fish dimensions or physical size. A short Body window can be wider than its longitudinal length. The other two fish still have no independently assigned Body; their measurements remain unavailable. Detector rank changed for fish 3/4 between environments, so retained reviews are matched by identical source pixels and unique bounding-box IoU above 0.99, not by rank.

Crack candidates now have a supported Body-length denominator on all five usable windows. Native support, candidate count, extent, area and normalized measurements remain separate from verified damage cause or severity.

## Calibration and configured 70/30 integration

All 1,437 accepted reference windows from 337 source images were remeasured. HSV and texture feature dictionaries were identical across every old/new reference. Reference selection, acquisition-family holdout and source-group resampling remain unchanged. No CSV #20 human review was added to calibration.

| Feature | Holdout Brier improvement | 90% source-group improvement interval | Grading status |
| --- | ---: | --- | --- |
| Size | 0.02019 | [-0.03447, 0.03469] | Excluded: statistical gate failed |
| Surface/crack pattern | 0.01853 | [-0.02777, 0.03343] | Excluded: statistical gate failed |
| HSV | 0.12924 | [0.08617, 0.18636] | Eligible within reviewed support |
| Texture | 0.22294 | [0.17687, 0.28465] | Eligible within reviewed support |

The rebuilt calibration artifact records the current measurement methods and implementation fingerprint. Size and crack flags remain disabled because their intervals cross zero. The supplied Body-quality annotations do not independently establish crack cause, mask pixel truth, or whole-fish grading accuracy. Enabling those flags without new supporting validation remains an error.

The engine supports the configured weights: Model 2 70%, size 15%, surface/crack pattern 5%, HSV 5%, texture 5%. Only available, source-bound, reliable, calibrated and in-support evidence enters the mixture. Missing components are excluded and remaining weights normalized. Essential anatomy, uncertainty, rejection and head-integrity safeguards still govern the final decision. Tests cover all availability subsets, each component’s possible influence, exact 70/30 arithmetic, protected decisions and actual Analyze Media integration.

On this source, texture contributes to one insufficient-support result; the result correctly stays Ungraded. HSV is eligible on four fish but remains unapplied because final-decision safeguards withhold the mixture. A diagnostic calculation or eligible feature is not counted as an applied contribution or a successful classification.

## Overlays

Normal inspection images keep grade, identity and part names in adjacent controls/cards. Thin boxes and exact measurement paths remain on the image. Whole-mask opacity is capped at 18% and full-mask fills are suppressed when feature layers are active. Camera mask opacity is reduced to 12%. Cyan longitudinal paths, gold width transects and endpoints mark exact locations. Crack support and HSV/texture regions retain their original-frame pixel coordinates.

Every published centerline/width sample and retained crack support in the new CSV20 inspection was checked against the exact native Body pixels. Chrome checks confirm no normal canvas text labels, transparent masks, outline-only feature views, all three grade populations, separate review persistence, CSV/PDF output and mobile layout. The screenshots were visually inspected against the actual source anatomy.

## Evidence and reproduction

- [New actual browser CSV](../results/qa/csv20_audit/browser/actual_browser_export.csv): seven fish, 10,693 columns, all three grade sources and feature evidence.
- [New backend CSV](../results/qa/csv20_audit/repaired/fresh_original_ai.csv) and [Excel workbook](../results/qa/csv20_audit/repaired/fresh_features.xlsx).
- [Export verification](../results/qa/csv20_audit/export_verification.json): all 518 feature cells across 74 columns match between browser/backend CSVs; all 290 Excel measurement rows match.
- [Native measurement verification](../results/qa/csv20_audit/repaired/verification.json) and [reference protocol parity](../results/qa/csv20_audit/reference_protocol_parity.json).
- [Feature Monitor and actual photo](../results/qa/csv20_audit/browser/anatomical_debug_desktop.png), [overlay view](../results/qa/csv20_audit/browser/inspection_overlay.png), [native measurement image](../results/qa/csv20_audit/repaired/measurements.png).
- [Calibration report](../results/qa/csv20_audit/calibration/calibration_report.json) and [16-fish regression evidence](../results/qa/csv20_audit/regression_images/audit.json) across three image cases (annotated photograph, crowded photograph, isolated crop). The 15 comparable prior grades remain unchanged; three valid HSV/texture mixtures still apply.
- [Full regression log](../results/qa/csv20_audit/pytest-complete.log): 2,494 passed, six skipped, 127 subtests passed. [Actual-photo Chrome checks](../results/qa/csv20_audit/browser/anatomical_debug_browser.json): 20 passed. [Review-workflow Chrome checks](../results/qa/case_learning/ui/anatomical_debug_browser.json) also pass.

Run from the project root with the installed environment:

```powershell
./.venv/Scripts/python.exe -B -m src.evaluation.audit_csv20 --output results/qa/csv20_audit/repaired --infer
./.venv/Scripts/python.exe -B tests/csv20_browser_smoke.py
./.venv/Scripts/python.exe -B -m src.evaluation.verify_csv20_exports
./.venv/Scripts/python.exe -B tests/learning_analyze_media_browser_smoke.py
./.venv/Scripts/python.exe -B -m src.evaluation.verify_feature_evidence --output results/qa/csv20_audit/regression_images
```

The 2026-11-16 continuation restarted the backend, verified the real upload endpoint and repaired durable review restoration across observation changes. See the [live API verification](csv20_live_verification_20261116.md) for the updated results and current running state. Refresh the browser to load the latest assets.
