# Analyze Media: full-fish overlay context — 2026-11-16

The behavior below describes the earlier display-only repair. Primary pixel
extraction and numerical measurements now follow
[Whole-fish feature extraction — 2026-11-17](whole_fish_feature_extraction.md).
Body measurements remain supplementary; the original verification below is a
historical record.

The entire visible MobileSAM instance is now the default visual region for selection, brightness/color preview, texture preview and feature context. The Body sampling polygon is available through **Display settings → Color evidence → Exact graded Body sample**; it is no longer the default colored region.

The full visual mask is subtle: normal selection uses the opacity control, capped at 18%, and feature color previews are capped at 20%. The native fish image remains visible underneath. Texture preview outlines the full fish rather than shading an interior polygon. The brightness heatmap uses original RGB pixels within the full mask; the numeric brightness readout explicitly remains the recorded **Body** measurement.

Crack Detection renders only localized candidate support. Suspected cracks use light dashed red; validated cracks use stronger solid red. Rejected candidates remain gray. Enabling Crack Detection alone does not fill the fish. Candidate selection may emphasize its local line, but never paints a full-fish damage region. Strong validated styling still requires the existing recorded validation gates; the renderer does not promote suspected evidence.

Length centerlines and perpendicular width lines retain their recorded source coordinates. **Body H/W** and **W/L** labels appear beside the controls, outside the anatomy. The sampled Body window is not presented as complete fish length.

## Source ownership and grading consistency

The backend publishes exact native row runs in `segmentation.mask_overlay`, with `scope: whole_fish_sam_visual_context`, `display_only: true`, pixel counts and excluded-pixel diagnostics. Shared pixels from neighboring SAM candidates are removed. When a neighbor mask is unavailable, its overlapping detector box is withheld from the visual support. Original SAM candidates, Body samples and grading inputs are not modified.

The whole region remains an experimental visual context, not an ownership or measurement approval. Native masks preserve holes. Selection, color, texture, measurements and cracks are clipped to the selected source fish; source/frame, owner and dimension mismatches are withheld. Older exports without exclusive native support remain outline-only until reanalysis supplies the new evidence.

CSV evidence retains both the whole visual mask and the independent feature measurement scopes. The seven actual API fish have identical feature dictionaries and grades to the previous verified API response. The original AI, human-reviewed and learning-assisted grade populations remain separate. Calibration approvals and all grading safeguards are unchanged.

## Actual-image verification

The exact CSV20 photograph was analyzed through an isolated API and copied database. All seven fish received full visual contexts, with no shared visual pixels. On the selected fish, the full region covers **532,169** pixels versus **229,699** sampled Body pixels. At native display resolution:

- Full selection and color preview changed pixels across the whole silhouette, including 302,470 pixels beyond the Body sample, with **zero changes outside the selected fish**.
- Crack-only mode changed **578 localized pixels**, all inside recorded candidate support, with no whole-fish tint.
- Texture and measurement layers also changed **zero pixels outside the selected fish**.
- Clicking the full fish beyond the Body window selects the correct fish. Native holes and neighbor exclusions remain unselectable.
- A separate presentation fixture verifies strong solid-red styling for validated evidence; it does not assert verified cracks in this photo.

The complete suite passed **2,517 tests**, with six skipped and 127 subtests passed. Actual Chrome checks cover mask scope, opacity, red styles, selection, labels, grade provenance, CSV/PDF output and mobile layout. All **518 feature cells** agree between browser and backend CSVs, and all **290 Excel measurement rows** match.

Evidence:

- [Full-fish screenshot](../results/qa/whole_fish_overlays_20261116/browser/inspection_overlay.png) and [Feature Monitor](../results/qa/whole_fish_overlays_20261116/browser/anatomical_debug_desktop.png).
- [Native Chrome pixel checks](../results/qa/whole_fish_overlays_20261116/browser/anatomical_debug_browser.json), [unchanged measurements and grades](../results/qa/whole_fish_overlays_20261116/overlay_measurement_verification.json), [export parity](../results/qa/whole_fish_overlays_20261116/export_verification.json).
- [New browser CSV](../results/qa/whole_fish_overlays_20261116/browser/actual_browser_export.csv) and [Excel workbook](../results/qa/whole_fish_overlays_20261116/repaired/fresh_features.xlsx).
- [Regression results](../results/qa/whole_fish_overlays_20261116/pytest-complete.log), [running backend and database checks](../results/qa/whole_fish_overlays_20261116/live_verification.json).

The main backend has been restarted with these changes and remains ready with the existing model selection. Production database tables were unchanged by restart; verification used isolated copies. Refresh Analyze Media and reanalyze the image to obtain the full native mask evidence.
