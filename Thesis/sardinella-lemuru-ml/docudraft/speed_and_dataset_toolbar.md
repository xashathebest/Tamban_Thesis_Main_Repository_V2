# Analyze Media speed and dataset toolbar

November 12, 2026.

The selected-media toolbar now assigns Dataset options its own grid slot beside Run analysis. Previously, every other control had a slot and the details element was auto-placed. Loading text and the extra control could create another row. Action widths and the status slot are now reserved. Tablet and phone layouts explicitly use a metadata row and a four-action row. Dataset fields open in a separate panel with larger controls, and hover/focus styling matches the inspection UI.

## Performance changes

Profiling identified repeated full-image hashes during source-current checks and repeated full-array temporary calculations during skeletonization. The improvements retain the same source, models, resolution, thresholds, and grading rules:

- Still-image analysis owns a snapshot backed by immutable bytes. Its pixel digest is computed once and reused for that exact array. Merely marking a view read-only does not enable this optimization: writable backing arrays and live contexts still check for edits. Replacing the source also triggers a new digest.
- Zhang-Suen thinning evaluates the same deletion rules with an exhaustive eight-neighbor lookup table on boundary pixels. Interior pixels cannot satisfy the deletion rule. Subiteration order, retained border pixels, convergence status, and iteration counts remain unchanged. This does not reduce skeleton resolution or stop it early.

The alternating benchmark used warmed models and the same process, with two runs of each implementation per source. Observed median processing times:

| Photo | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| Nine-fish annotated photo | 4.60 s | 4.18 s | 9.1% |
| Six-fish high-resolution crowded photo | 30.85 s | 16.64 s | 46.1% |

These are local observations, not latency guarantees. Part of the crowded comparison overlapped the regression suite, so the machine was under additional CPU load. Times include analysis, annotation, and encoding but exclude upload/network. Small sample size and system load limit generalization. Separate actual API timings are saved under `results/qa/speed_layout_20261112/live_api` after reloading the service.

After the regression suite finished, fresh requests to the reloaded API measured **5.792 seconds** for the nine-fish photo and **13.075 seconds** for the high-resolution crowded photo. Both calls preserved all 15 grades and confidence values, including both crowded Rejected fish. These are processing times rather than complete browser latency; high-resolution crowded analysis still takes seconds. See `live_api/timings.json` and `live_api/audit.json`. The three eligible weighted quality decisions passed arithmetic checks and the feature monitor reported no inconsistencies. The 12 saved review records remained unchanged.

`results/qa/speed_layout_20261112/benchmark.json` records every run. The comparison asserted identical detected boxes, part detections, grades, confidence values, head-integrity decisions, mathematical geometry, four raw feature dictionaries, and weighted scoring reports (excluding runtime timings). Both previously Rejected crowded fish stayed Rejected. No results were reused across requests.

## Validation and scope

- Scalar-rule differential tests verify skeleton pixels, iteration counts, and convergence; mutable alias and replaced-source tests verify source safety. The targeted numerical/head-integrity suite passed 57 tests.
- Real Chrome checked 28 UI conditions, including the original pixel/overlay tests and dataset-button alignment, stable picker height, popup positioning, usability, and desktop/mobile layout during loading. Screenshots and checks: `results/qa/speed_layout_20261112/ui`.
- The full suite with the deployed 70/30 policy produced 15 legacy-policy expectation failures (2,428 tests passed). These tests expect the earlier standalone geometric/development shifts, or their old mask call counts. The legacy suite is also run with `FISH_WEIGHTED_SUPPORT=0` in that test process only, to isolate the earlier grading path. Explicit weighted-fusion tests and the enabled-policy real-photo benchmark provide separate coverage of the current pipeline. Production keeps 70/30 enabled.
- With that legacy-policy isolation, the full suite passed **2,443 tests and 127 subtests**, with six skips. Both full-run XML reports are retained in `results/qa/speed_layout_20261112`; no failing report was replaced with a passing report. A fresh workspace-local temporary directory was needed because the shared Windows pytest temporary directory was inaccessible.
- The original saved review content checksum is unchanged. No training, new model, confidence reduction, forced classification, or calibration override is part of these changes.

Physical live-camera capture was not exercised. The current models continue on CUDA; MobileSAM retains its existing CPU configuration. Reliable feature availability and calibration exclusions remain explicit in the UI.
