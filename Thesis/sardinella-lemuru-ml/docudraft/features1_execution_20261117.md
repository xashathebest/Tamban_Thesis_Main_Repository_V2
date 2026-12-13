The later [inspection clarity and readiness update](inspection_clarity_20261117.md)
adds four crack views, stronger metrology display, explicit missing-measurement
messages and additional mathematical/protocol guards. This report preserves
the width-repair and recalibration evidence that update builds on.

Executed [features1.md](features1.md) against the current full-MobileSAM
pipeline on November 17, 2026. The Body-only references in the older brief
remain supplementary, consistent with the later whole-fish sampling request.
The open [feature2.md](feature2.md) and CSV #23 identified a reproducible width
error that the original ellipse-only geometry controls had missed.

**The actual width calculations are repaired.** The old algorithm differentiated
centerline points after snapping them onto native foreground pixels. At a
slanted tip, fork or jagged edge, that projection can abruptly move sideways.
Its derivative then sends a supposed width transect longitudinally along the
fish. Normals now come from the smooth, width-weighted cubic anatomical spine
before support projection. Actual native owned intersections still determine
their endpoints. No Model 2 rectangle restricts the longitudinal search.

| Original CSV #23 fish ID | Old full-silhouette width | Corrected width | Median width | Native supported length |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1,748 px | 425.5 px | 270.5 px | 2,059.35 px |
| 7 | 1,390.5 px | 417.5 px | 317.5 px | 1,938.63 px |

These differences were first reproduced on the **identical saved masks**, then
confirmed by fresh model inference on the retained source image. The maximum
width vectors have dot products with their recorded unit tangents below
`3e-14`, consistent with perpendicularity. The earlier roughly 425 px
diagnostic was not used as a target or substituted for the computed width.

![Before width repair](../results/qa/features1_execution_20261117/evaluation/csv23_geometry_before.preview.png)

![After width repair](../results/qa/features1_execution_20261117/evaluation/csv23_geometry_after.preview.png)

Geometry now records the full longitudinal width profile, maximum and median
width, profile variation, owned area, normalized area, median-width/length,
H/W and W/L. Each width uses a native local-normal transect across the complete
exclusive silhouette. This is a fin-inclusive silhouette width; it is not
silently called verified Body tissue width. Body-only measurements remain
available separately. The UI now explains that distinction and displays median
width and area. Cyan and gold overlays use the same recorded centerline and
maximum-width endpoints, with source frame and owner checks intact.

The native size method is versioned as
`whole_fish_native_centerline_normals_v2`; normalized size is
`whole_fish_normalized_size_v3`. Eleven independent geometry controls cover
seven rectangle orientations, a forked terminal region and curved tubes at
three orientations. The oblique and curved controls reproduced the old
inflation before the fix. They now verify plausible transverse dimensions,
full profile coverage, ratios, area and perpendicularity. Native supported
centerline length remains an estimated 2D pixel arc, without physical scale.

Additional evidence/UI repairs:

- Texture outlines require a reliable recorded texture producer and the exact
  source-matched sample support. A visual SAM context mask can no longer make
  unavailable texture appear measured.
- The latest feature summary reads brightness from the primary whole-fish
  producer. It does not display an older aggregate when primary measurement is
  unavailable.
- Surface summaries do not fall back to Body candidates when a primary
  whole-fish record exists but its ownership or surface extraction was withheld.
- CSV validation reads the same producer and locations as the viewer. A
  source-pixel audit checks widths, brightness, normalized chromaticity,
  source hashes, exclusive samples, candidate/overlay containment and monitor
  contradictions on actual observations.

Existing separate feature controls, individual fish/candidate inspection,
thin localized crack marks, original-image comparison, optional HSV/proxy
heatmaps, endpoint markers, off-image details, opacity settings and zoom/pan/
fullscreen synchronization were retained and exercised in Chrome. Suspected
marks remain distinct from independently validated damage. Dark owned pixels
stay in the color protocol: identifying and deleting presumed shadows without
verified illumination evidence could erase real discoloration. Scalar exposure
normalization and explicit exposure failure reasons remain in place.

All reference measurements were recalculated after the implementation
fingerprint changed: **1,471 annotated instances from 337 original images**
and **12 unique verified learning examples**. The annotation grades are used
as the supplied whole-fish classes, following the dataset owner's confirmation.
Four contradictory/unresolved annotation instances remain excluded. No AI
prediction becomes a reference grade. Learning reviews and dataset splits were
read without modification, and the neural checkpoints were not retrained.

Reference distributions now include the corrected size ratios, normalized area,
median proportion and width-profile variation. Reference-only grouped
cross-validation selects the candidate; separate source validation determines
approval. Reciprocal H/W and W/L do not both enter the size Gaussian as
independent dimensions. Test labels do not select or approve calibration.

| Feature | Selected candidate | Validation Brier gain | 90% source-bootstrap interval | Grading approval |
| --- | --- | ---: | --- | --- |
| Size | Owned area/length², 2 bins | -0.01186 | [-0.08232, 0.05885] | Failed |
| Cracks | Canonical count density, 8 bins | 0.00531 | [-0.00031, 0.01628] | Failed |
| Color | Seven-dimensional chromaticity/HSV Gaussian | 0.12868 | [-0.01137, 0.23349] | Failed |
| Texture | Canonical GLCM entropy, 8 bins | 0.02496 | [-0.02880, 0.07949] | Failed |

Correcting width removed a measurement artifact; it did not establish that
size reliably separates A/B/C grades. The active calibration artifact now
matches the new measurements, with all failed candidates excluded. The old
artifact is archived under `calibration_before_width_fix.json`. No statistical
approval flag was forced. Model 2 **70%**, size **15%**, cracks **5%**, color
**5%** and texture **5%**, the internal anatomical policy, independent headless
rejection and source/ownership safeguards remain unchanged.

Actual photographs and retained CSVs were processed with the installed
checkpoints:

| Scene | Detections / feature records | Reliable surface analysis | Complete size |
| --- | --- | ---: | ---: |
| CSV #23 | 7 / 7 | 7 | 2 |
| CSV #21 | 6 / 6 | 6 | 0 |
| Annotated photograph | 9 / 9 | 6 | 3 |
| Crowded photograph | 6 / 6 | 4 | 0 |
| Isolated photographic crop | 1 / 1 | 1 | 1 |

All **29 detections** receive explicit feature records. Five withhold surface
sampling for genuine ownership, neighboring anatomy or merged/fragmented-mask
failures. Other size failures retain valid surface extraction while explaining
clipping or excluded ownership pixels. Missing Head/Body alone does not suppress
whole-fish sampling. Native/crop clipping comparisons are made only where both
source-matched masks exist; an unavailable feature mask is not falsely compared
with the separate head-integrity mask.

CSV #23 changes from **one Rejected and six Ungraded** to **one Rejected,
two Class B and four Ungraded**. Targeted inference recovers a Body at 0.3466
confidence for original CSV fish 4 and a Head at 0.3140 for original fish 5,
using the same checkpoint and unchanged 0.25 part floor. Their existing
required parts then permit Model 2 decisions. Tail-side clipping is recorded
separately from Head-side visibility. The Rejected fish stays Rejected.
The [paired crop-retry comparison](../results/qa/features1_execution_20261117/evaluation/csv23_crop_retry_comparison.json)
records retry-off versus retry-on results. These are automatic coverage changes
on an unlabelled inspection, not proof that the new Class B grades are correct.
Original CSV IDs and new display IDs are explicitly mapped because detection
ordering can change.

CSV #21 remains six Ungraded. Across the 29 development observations, supporting
feature mixtures remain unapplied because every calibration failed approval.
The two additional Class B decisions come from real Model 2 part recovery,
not a fabricated supporting score or lowered quality threshold.

The 17-image official test remains a repeated safeguard regression with no A,
one B, 43 C and 56 Rejected annotations. It is not a prospective study of
independent physical fish; repeated-fish identities are unknown. Unmatched
predictions and unresolved annotation matches are reported separately. No broad
accuracy or crack-cause claim is made from these images or the unlabelled CSVs.

**2,578 tests passed**, six skipped and 127 subtests passed. All **44 Chrome
checks** passed, including median/fin-scope labels, width-profile/scalar agreement
and unavailable texture suppression. Each development scene also passes eleven
source-pixel/export/monitor checks. Processing was 34.30 seconds for the seven
CSV #23 fish, including 1.00 second of crop retries, and 26.26 seconds for
CSV #21. These are single local observations, not a controlled speed benchmark.
Model 1/2 ran on CUDA; MobileSAM retained its existing CPU configuration.

Evidence and reproduction:

- [Verification summary](../results/qa/features1_execution_20261117/validation_summary.json), [full pytest output](../results/qa/features1_execution_20261117/pytest-complete.log), [Chrome results](../results/qa/features1_execution_20261117/browser/anatomical_debug_browser.json).
- [CSV #23 comparison](../results/qa/features1_execution_20261117/evaluation/csv23_comparison.json), [updated CSV](../results/qa/features1_execution_20261117/evaluation/csv23_after.csv), [exact saved-mask comparison](../results/qa/features1_execution_20261117/csv23_saved_mask_geometry_comparison.json).
- [Calibration report](../results/qa/features1_execution_20261117/reference/whole_fish_calibration_report.json), [class distributions](../results/qa/features1_execution_20261117/reference/whole_fish_class_distributions.png), [source/learning collection audit](../results/qa/features1_execution_20261117/reference/collection_audit.json).
- [Real-scene audit](../results/qa/features1_execution_20261117/evaluation/features1_verification.json), [test regression](../results/qa/features1_execution_20261117/evaluation/locked_test_comparison.json).

```powershell
.venv/Scripts/python.exe -m src.evaluation.collect_whole_fish_references --output results/qa/features1_execution_20261117/reference
.venv/Scripts/python.exe -m src.evaluation.evaluate_whole_fish_strategy --collect-learning --skip-csv --output results/qa/features1_execution_20261117/reference
.venv/Scripts/python.exe -m src.evaluation.build_whole_fish_calibration --records results/qa/features1_execution_20261117/reference/whole_fish_reference_records.json --learning-records results/qa/features1_execution_20261117/reference/learning_reference_records.json --output results/qa/features1_execution_20261117/reference
.venv/Scripts/python.exe -m src.evaluation.execute_features1_verification --output results/qa/features1_execution_20261117/evaluation
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=tmp/features1_execution_verify
.venv/Scripts/python.exe tests/features1_execution_browser_smoke.py
```

Reload the backend and reanalyze media to populate the new protocol in the app.
The verification did not rewrite historical inspections or publish a deployment.
Additional independent A/B/C capture groups and expert mask/anatomical/surface
labels are still needed to approve supporting grading and verify crack cause.
