# Dried Tamban inspection audit

**18 December 2026 · Local Windows replay · NVIDIA GeForce RTX 2050, 4 GB**

The four-fish regression case retained **one Class A at 72.35% weighted support, three confirmed-head-absence rejections and zero Ungraded**. No percentage is assigned to the three rule decisions. Both photos' source archives contain the same image, so this represents four observations of interest, not eight independent specimens. The tests establish agreement with the recorded system. Independent accuracy remains unmeasured.

## Performance

| Warm API request | Original median / P95 | Revised median / P95 | Median reduction |
|---|---:|---:|---:|
| Quick Grade | 20.70 / 20.71 s | 9.02 / 9.05 s | 56.4% |
| Standalone Full Evidence | 23.38 / 23.64 s | 16.87 / 17.39 s | 27.8% |
| Add Full to a matching Quick | — | 8.76 / 9.74 s additional | — |

[Graph](../09_before_after/comparison.html) · [Warm measurements](../09_before_after/warm.csv) · [First requests](../09_before_after/first_request.csv) · [Reproduction and timing definitions](../03_performance/README.md)

Each warm row contains three repeated identical inputs. P95 is descriptive. Both standalone medians exceed the engineering targets of 3 and 15 seconds. Full alone is preferable when all diagnostics are needed immediately. Extension gives an earlier Quick decision and avoids repeating detection, segmentation and grading. It still incurs another upload, decode, research pass, retention and serialization.

The first API call took 23.35 s for original Quick, 10.47 s for revised Quick and 18.80 s for revised Full. Application import including Model 2 took 2.28 s in the revised Quick run. Explicit Model 1 load took another 0.168 s outside the first request. Model 2 load was 1.80 s within import. The first request includes lazy warm-up and MobileSAM startup. Warm Quick responses shrank from 16.91 to 7.25 MB. Standalone Full remained 29.62 MB.

Warm revised Quick averaged 8.25% process CPU normalized to the machine and 0.67% sampled device GPU utilization. Full averaged 8.32% and 0.89%. Both peaked at 1,006 MiB sampled device usage and 503.08 MiB allocated by Torch, versus 1,027 and 503.08 MiB originally. Different GPU sampling phases can miss short inference bursts. Timings are dominated by CPU-side work on this input.

## Confirmed causes and changes

- **Profiles.** The original Quick path selected research whenever scoring families were active. Both saved inspections had already computed the same measurement sets. Complete export added large artifacts. The requested mode survived. The [execution trace](../02_execution_profiles/README.md) details the new shared policy, calibration-dependent exceptions, single-use extension and per-field provenance.
- **Latency.** The historic 72.00 and 67.71 seconds include 67.11 and 65.07 seconds inside grading and association. The old feature counter is nested in grading. The original Quick CPU trace includes six head assessments taking 6.72 s cumulatively, four visible inspections taking 5.40 s and four whole-fish analyses taking 4.12 s. These overlap other counters. Repeated full-resolution processing, legacy diagnostics and native overlays explain substantial cost. The matched original build ran faster locally than the archived timings, so the percentage gains above use the local baseline.
- **Timing correctness.** The visible inspection overwrote the supporting measurement timer. Separate stage records now distinguish nested work, mask ownership, actual inference, cached parts, cached core, extension, serialization and ZIP generation. The archived Full Model 2 zero was a recorded cache hit. Startup is separate from first prediction. The old 14,267.911 ms Fish 1 color outlier did not recur. The old timer enclosed more than the new native color stage. Revised warm Fish 1 native color ranged from 179 to 225 ms for Quick and 186 to 217 ms for standalone Full. No evidence isolates disk I/O, repeated calibration loading, OS contention or GPU stalls as the historical cause.
- **Optimization.** Quick omits redundant optional visible and legacy processing under the assisted plan. The pipeline retains scoring texture, damage, body fallback and independent anatomy. Geometry uses bounded batches of native normal rays, skeleton thinning uses neighborhood lookup, and masks use compact row runs. The head configuration parser caches frozen settings by file contents. Optional research works on owned samples. The original model checkpoints, grading weights, thresholds, optional tail, track locking, counting and override rules remain intact.
- **Remaining cost.** Median warm Quick exclusive head assessment was 3.85 s across the frame. Preliminary crop-retry screening and final anatomical assessment can have different candidate lists, coordinates and vetoes. Reusing their verdicts as interchangeable would risk false rejection. Full also spends about 1.92 s in masked damage and 1.50 s in visible inspection exclusive work. Further work should profile reusable geometric primitives independently of decision gates, then test fresh photos and sustained streams.

## Measurements and grading

[Feature trace and ablations](../04_feature_contributions/README.md) · [Geometry, masks, brightness and damage](../05_geometry_and_masks/README.md) · [Coverage](../09_before_after/coverage.csv)

Fish 1's valid body-only geometry explains the size contribution despite unreliable whole extent. Its reliable 1356.80 × 375.50 px body contributed 12.87%. Color contributed 3.36%, texture 2.61%, Model 2 81.16% and crack zero. The single strong line fell below the existing crack density threshold. No arbitrary reweighting was justified. The original and revised cases agree on applied weights and rejection reasons. Recorded and recomputed brightness agreed at 38.72%, 35.70%, 31.95% and 28.66%. Quick previously deferred the separate surface pass read by the overlay. The new projection exposes the already measured exclusive mean. Whole extent is withheld on Fish 1 due to clipping and on Fish 2–4 due to missing heads. Their visible dimensions are separately reported.

The harder ten-fish photo retained six Class A grades and four holds in both modes, with identical support, reasons and weights. All four holds had missing evidence, insufficient regions, low support and uncertain anatomy. Three touched the border and one of those also had fragmented or merged foreground. All four lacked required head evidence. Eight of ten failed engineering mask checks. The other two passed but were not manually verified. Forcing a rejection or quality grade would require evidence the image does not supply. Across that image, six fish used size and color, five used texture and one used crack. No reduction in the Ungraded rate or improvement in mask accuracy was demonstrated.

## Video, live behavior and export

The uploaded-video path retained four identities through all 12 sampled frames of a reduced-resolution MJPEG repetition of the audit photo. Both modes preserved one A and three rejections. Quick took 9.02 s originally and 6.50 s after revision. Full took 9.57 and 8.71 s. This is one controlled stability check. The separate camera processing replay retained identical track observations, with zero line crossings as expected for a static image. Its median frame time changed from 169 to 108 ms and P95 from 2,503 to 2,278 ms including startup. The cold-inclusive average was 1.72 versus 1.85 processed frames/s. The 39-frame repository camera clip yielded zero detections on both builds and cannot validate grading throughput. ByteTrack's lap dependency was unavailable, so these tests used the existing IoU fallback. Physical conveyor throughput, identity switches under movement and live capture latency remain unverified.

The expandable UI shows applied class contributions, independent rule decisions, exclusions, geometry scope and measurement quality. Summary, Standard and Complete background exports separate original AI decisions from post-inspection and export-derived measurements. The [ZIP audit](../07_export_optimization/README.md) covers contents, timing, size, identity and integrity. The final Quick export sizes were 7.29 kB, 10.82 MB and 40.51 MB respectively.

## Validation and scope

See the [test record](../08_regression_tests/README.md), [validation protocol](../06_grading_validation/README.md), [paired metrics](../06_grading_validation/metrics.json) and [changed-file inventory with SHA-256](changed_files.csv). The inventory covers application and test files relative to the baseline. The ten audit folders contain the additional scripts, evidence, comparison and report.

There are no eligible paired, independently adjudicated whole-fish references for these inputs. Accuracy, precision, recall, macro F1, confusion counts, false acceptance and false rejection remain null. Historical calibration metadata conflicts with the documented part-label scope, and its disabled reference models do not establish validation gains. No models were retrained. No trained weights, datasets, source archives or unrelated user documents were replaced. Prioritize acquisition-disjoint human review, fresh-input timing, expert masks on touching fish and tools, and a real conveyor run before making deployment or thesis accuracy claims.
