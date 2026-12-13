# Camera and Analyze Media feature controls

Updated November 15, 2026. Restart the backend, refresh the app, then analyze the photo again to populate the new source-bound overlay fields. Historical results without those fields cannot reconstruct native candidate locations. See [the feature repair report](features1_implementation_20261115.md) for current verification; the November 12 verification below is historical.

## Using the viewer

Both the camera and Analyze Photo viewers contain a compact toolbar:

- **Crack Detection:** thin amber dashed outlines show suspected surface candidates. Reviewed validated damage uses red; reviewed rejected candidates use gray. **Display settings** offers an optional subtle support tint. Native candidate pixels and the fish's Body mask clip the overlay. Select candidates on the image or in the evidence panel; details remain outside the fish.
- **Measurements:** draws available anatomical axes and displays Body observation-window length, perpendicular width, and H/W ratio. Values are pixels and dimensionless ratios, not physical measurements. Existing whole-fish measurements remain available where supported.
- **Brightness / Color:** a subtle teal tint identifies the exact reliable Body sample. Optional settings show an HSV V heatmap or the existing yellow/brown/dark color proxies. Full-resolution, lossless source pixels retain the fish texture and mask holes. Proxy colors do not establish abnormality or freshness.
- **Texture:** outlines the original Body source region for the separate masked 128-pixel interior sampling protocol. Its raw measurements and resolution/validation reasons appear in the evidence panel. It does not depict scale defects or invent native detail by upsampling.
- **Fish selector:** limits evidence to one fish or all fish. Enabling the first feature selects one fish unless all fish was explicitly chosen. **Compare original** retains the image's current zoom and pan while hiding annotations.
- **Inspect snapshot** in the camera toolbar opens the selected observation with the requested layers. Live overlays require an exact frame and fish-owner match. Latest-observation readouts remain available between analyzed frames, with a caption explaining their timing.

Photo layer switches reuse the automatic segmentation preview and recorded measurements. They do not start another model inference or alter grading. The collapsible **Feature evidence and grading** panel sits outside the image and exposes raw values, calculation/validation reasons, configured/effective/applied weights, and actual contributions. Camera switches update backend display settings; current-frame rendering rejects stale or incorrectly owned evidence. Camera **Compare snapshot** opens an original-pixel observation; photo color modes and opacity apply to stable photo/snapshot views.

## Supplied visual guides

The settings gallery includes all eight example triplets from `feature_mask_examples`: original crops, proxy foreground masks, and `lines_NOT_CRACKS` maps. The 24 PNG files are copied unchanged into `frontend/feature-guides` so the app can serve them. Their labels explicitly distinguish texture lines from crack annotations. These guides aid visual interpretation; they are not used as verified crack labels, training data, or a reason to relax damage filters.

The native feature extractor's retained locations now reach the viewer directly. Previously, surface summary measurements and legacy display evidence could come from different extractors. Presentation coordinates are translated from the padded Body window through its parent crop into the original image. Incomplete, clipped, stale, or ownership-blocked Body windows are withheld. Geometry and brightness use the same reliable observation window.

## Verification

- Software suite: **2,424 passed, 6 skipped, 127 subtests passed** (`results/qa/viewer_features_20261112/software_checks.xml`).
- Chrome desktop/mobile smoke test: **23 checks passed**, including real canvas pixels, fish-only HSV brightness, mask versus outline, visible camera controls, source changes, guide loading, distinguishing missing crack evidence from a reliable empty observation, and no extra inference or grade mutation. Evidence: `results/qa/viewer_features_20261112/anatomical_debug_browser.json` and desktop/mobile screenshots alongside it.
- Fresh CUDA end-to-end analysis: two actual photos, **15 fish**, nine published reliable Body masks, eight Body geometry overlays, and four retained surface candidates. Grades and confidence values match the prior run exactly, including the two crowded-scene Rejected fish. Arithmetic and feature-monitor checks passed with no inconsistencies. Evidence: `results/qa/viewer_features_20261112/live_api/{audit.json,overlay_audit.json,feature_checks.csv}` and saved API responses.
- All four numerical feature dictionaries are unchanged across **1,437** cached reference masks. Only additive presentation data and the associated implementation fingerprint changed. See `results/qa/viewer_features_20261112/measurement_equivalence.json`.
- All three camera display flags were accepted by the running settings API and restored to their previous values. No physical camera capture was started. Current-frame live drawing is covered by synthetic source/frame/owner tests; hardware capture remains untested in this check.
- The 12 saved review records retain the same content checksum. Models, weights, headless decisions, measurement safeguards, and calibration eligibility remain intact.

## Limits

Follow-up reliability fixes: numerical readouts now verify the original fish owner (including renumbered source IDs), context reliability, unclipped observation windows, and frame freshness. Missing or mismatched evidence reports its specific reason. Choosing a new source clears prior fish readouts and candidate summaries. Targeted regression tests for this follow-up: **69 passed**.

Surface candidates are **not confirmed biological cracks**. Existing part/grade annotations do not identify damage causes. Size and crack grading calibration still fail their statistical validation gates and remain excluded from automatic contributions; drawing their reliable raw measurements does not change that. Color/texture eligibility and actual contributions remain visible in Feature Monitoring. No new crack accuracy or grading accuracy claim is made here.
