# Tamban quality batch performance pass

**Keep the experiments off by default.** The retained candidate processed crowded batches faster and reached a pooled paced verdict median of 5.71 s. The 3–5 s target remains unmet. Its longest verdict was slower. Different capture times changed which fish had enough evidence by the end of the replay, so the release check failed even though every shared record agreed. The service retains the audited defaults and now tolerates missing optional timings in its audit callback.

[Full distributions](distributions.md) · [Machine-readable results](summary.json) · [Method, functions, switches and reproduction](method.md)

## Results on the RTX 2050

Eight isolated processes ran in ABBA ABBA order, each with two warmups and four workloads. Each arm used the same checkpoints, FP32 configuration, decoded inputs, clocks for controlled tests, and database implementation. Hardware load varied. All comparisons below exclude the withdrawn body-geometry change. IQR measures the width of the middle 50%. Each cell lists the **median / IQR / P90 / maximum**.

| Metric | Audited baseline | Retained candidate |
|---|---:|---:|
| One fish, batch ms, 8 per arm | 427 / 706 / 1,173 / 1,260 | 364 / 379 / 660 / 749 |
| Fixed, batch ms, 32 per arm | 1,089 / 874 / 1,865 / 2,481 | 899 / 621 / 1,492 / 1,660 |
| Crowded, batch ms, 8 per arm | 2,281 / 699 / 3,040 / 3,162 | 1,904 / 191 / 2,232 / 2,382 |
| Paced, all batches ms, 11 vs 18 | 2,862 / 1,304 / 4,373 / 4,633 | 1,649 / 1,102 / 2,917 / 3,283 |
| Paced, MobileSAM batches ms, 10 vs 14 | 3,095 / 990 / 4,399 / 4,633 | 2,217 / 1,120 / 2,952 / 3,283 |
| Detection to verdict s, 11 vs 15 records | 7.25 / 2.80 / 8.75 / 8.79 | 5.71 / 2.48 / 6.98 / 9.47 |
| Detection to verdict s, 10 common record pairs | 7.38 / 2.10 / 8.75 / 8.79 | 5.20 / 2.42 / 7.36 / 9.47 |

The aggregate paced median mixes one geometry-only batch in A with four in B. **The full 42% difference between aggregate medians cannot be attributed to the code changes.** MobileSAM batch medians differed by 28%, with different frame content and host load. Fixed and crowded inputs had identical selected observations and improved by 17.4% and 16.5% respectively. The single-fish case supplied two distinct observations but no final record in either arm.

Nine of ten paired records arrived earlier. The median of the within-pair latency changes was −0.54 s. Subtracting separate population medians answers a different question. The median of four per-run verdict medians moved from 7.16 to 5.51 s. Only one candidate run had a median in the target range. The samples cover one clip and do not establish a general speedup.

## What determined the result

1. **Work per batch dominated submission delay.** A fixed baseline batch selected 3.13 fish on average and made 0.50 crop recovery calls. A paced baseline batch selected 5.82 and made 1.82 recoveries. The pipeline still shared one full-frame call. Of 64 selected paced baseline observations, 62 had overlap flags. Fixed replay waits every two frames. Paced replay overlaps detector work, tracking, optional analysis and persistence and can select different parents. In the controlled eight-fish segment, 56 of 64 selected observations per arm had overlap flags.
2. **Full and recovery inference were the largest combined cost.** On the baseline, these averaged 348 + 117 ms for fixed and 597 + 656 ms for paced batches. In the paced candidate they averaged 446 + 454 ms. No retries, ownership checks, rejection checks or required observations were removed. A full-frame Model 2 timing alone omits the crop work.
3. **There was real redundant work.** Each MobileSAM image paid for a fresh command-line GPU capacity check. An alternating standalone probe with two warmups and 20 measured samples per method took 59.31 / 69.95 / 76.95 ms at median / P90 / maximum for the CLI and 13.84 / 17.76 / 25.04 ms through in-process NVML. The device monitor already held an NVML session during the replays. The encoder also normalized and uploaded an input that was then prepared again for the decoder. The candidate reuses that exact tensor only until the image changes, then keeps one owned CPU mask copy. It never recycles an observation.
4. **Head transects scanned beyond the first edge.** Blocked sampling preserves the original radius grid and first exit. Across [120 masks](geometry.json), full numerical and visualization outputs agreed. Head computation median fell from 17.31 to 6.93 ms, P90 from 24.78 to 12.06 ms and maximum from 34.63 to 18.92 ms. Body geometry remains unchanged because its source is calibration-bound.
5. **Optional diagnostics could move onto the mandatory worker.** The old saturation branch executed supplemental surface work inline when two jobs were outstanding. The candidate uses bounded admission at result delivery and lowers the optional thread's scheduling priority. A saturated queue yields an explicit unavailable reason. No measured trial reached the shedding path. A forced-pressure test verified grade lock and exactly one durable record while both optional futures were held. Worker priority is advisory and does not govern every native library thread.

### Mean wall milliseconds per shared paced batch

| Exclusive stage group | Baseline | Candidate |
|---|---:|---:|
| Full Model 2 including conversion | 597.4 | 446.2 |
| Recovery Model 2 calls | 656.5 | 453.6 |
| GPU memory preflight | 164.9 | 0.1 |
| MobileSAM image setup and encoder | 121.7 | 47.4 |
| All prompt decodes | 235.1 | 195.4 |
| Mask ownership and exclusive pixels | 42.8 | 29.0 |
| Association | 25.5 | 20.0 |
| Refinement | 30.2 | 19.0 |
| Independent head verification | 364.7 | 181.2 |
| Other geometry | 208.6 | 141.2 |
| Color / texture | 113.2 / 12.6 | 88.3 / 8.1 |
| Normalization / mandatory crack | 36.8 / 20.6 | 22.8 / 10.5 |
| Supporting fusion / grade policy | 14.9 / 14.9 | 10.9 / 10.3 |
| Remaining setup, screening, inline surface and host work | 207.4 | 127.4 |
| **Mean total** | **2,868.1** | **1,811.4** |

The groups account for elapsed worker time once. Per-batch means include zero when skipped. Do not add supplemental, persistence or separate transfer-probe timings. The smaller population of costly baseline batches and differing memory conditions affect all stage comparisons, including unchanged code. Fixed prompt decoding actually rose from 76.6 to 117.9 ms on average.

### Transfers and synchronization

A separate synchronized probe replayed seven identical batches per arm. Both ran seven full calls, 12 recovery calls, six image encodes and 39 prompt decodes. The candidate removed six of 31 observed host-to-CUDA moves, exactly one per encoded image. Both arms made 160 observed CPU calls and 272 explicit fences. Median observed transfer scope per batch changed from 36.63 to 2.48 ms for uploads and 3.65 to 4.49 ms for CPU calls. Explicit synchronization rose from 22.64 to 67.13 ms. Some waiting moved between scopes. These counts support eliminating the redundant input preparation. They cannot establish a net GPU execution gain.

Synchronized median full-frame inference was 374.2 vs 352.9 ms and mask projection 95.9 vs 68.0 ms. Median recovery inference was 272.5 vs 300.3 ms per call. [The tables](distributions.md) include adapter preprocessing, postprocessing and variance. The unmodified live throughput path has no added CUDA fences.

## The earlier throughput reversal

In the [previous before repeat](../live_inspection_20261222/paced_before_repeat.json) and [after repeat](../live_inspection_20261222/paced_after_repeat.json), 64 frames took 12.781 vs 15.760 s. Summed non-overlapping quality service across three batches **fell** from 10.734 to 10.406 s. Time outside those batches grew from 2.047 to 5.354 s. This accounts for the 18.9% drop in drained FPS despite earlier verdicts. Published means are rounded.

Database callback service grew from 1.649 s for 12 writes to 4.463 s for 16. Extra enrichment writes were updates to the four inspection records. The after repeat also logged 4.542 s of background surface work. Both lanes overlap the worker. The old logs do not allow a precise split of the additional 3.307 s between drain, concurrent scheduling, active processing and hardware delays.

The new benchmark captures job start and end times plus non-overlapping session phases. The table gives medians across four runs per arm. The medians need not sum to the median total. Individual run rows in [distributions.md](distributions.md) reconcile exactly before rounding.

| Paced interval in seconds | Baseline | Candidate |
|---|---:|---:|
| Feed through final input, including cadence waits | 7.962 | 8.154 |
| Remaining quality work | 0.451 | 0.841 |
| Remaining optional work | 1.031 | 0.485 |
| Evidence retirement | 0.256 | 0.110 |
| Remaining persistence backlog | 0.773 | 0.668 |
| Total | 10.603 | 10.116 |

The candidate delivered a median 6.33 fps through drain vs 6.04 fps for baseline, with gains in two of four pairs. Feed throughput was 7.85 vs 8.04 fps. Median completed records per second were 0.371 vs 0.248, affected by unequal record sets. Median optional service per run was 4.09 vs 3.41 s, including 3.00 vs 2.23 s concurrent with quality work. Structural damage cost 1.05 vs 1.20 s per supplemental batch at the median. Median DB service was 1.61 vs 1.47 s. A larger amount of background work can finish during active inspection.

Pair 4 illustrates the end-of-clip effect under relatively similar memory conditions. All three common verdicts arrived 0.35–0.57 s earlier in B4. B4 started a fifth batch on frame 63 and spent 1.165 s finishing quality after input ended. A4 ran four batches and waited 0.010 s. B4 finished at 6.26 fps vs A4 at 6.62 fps, despite its faster shared verdicts. Both had more than 2 GiB of available host memory at the median. Cancelling the last batch unconditionally could drop required evidence.

Across four paced runs per arm, track-level worker-busy counts changed from 1,737 to 1,563, of which 1,645 and 1,443 were coalesced. Worker utilization was 76.6% vs 79.3% at the median. Median per-run submission-to-start delay was 15.69 vs 1.47 ms. Long service and many eligible parents produce repeated busy signals even without a large queue. A busy signal does not imply a lost model execution.

**Host conditions limit attribution.** Across paced samples, median available memory was 19 MiB in A and 1,137 MiB in B. A2 and A3 had median available memory of 15 and 9.5 MiB and minimum sampled GPU clocks of 277 and 210 MHz. They ran only two batches. Both arms had a median clock of 1,717 MHz. Median GPU samples were 6% and 7%, while process CPU medians were 244% and 317% across cores. Half-second samples include waits and drains and can miss bursts. They cannot establish paging, GPU starvation or thermal throttling. Peak PyTorch allocation medians were about 615 and 630 MiB. The run order reduced ordering bias but could not equalize background system pressure.

## Record and tracking checks

* All 12 paired controlled workloads passed. Per arm they covered 48 shared batches and 172 distinct frame/track observations across four repetitions of each of three workloads. The fixed and dense clips recorded two and three fish per run. The sparse segment remained incomplete. Selected parents, source frames, native detection and active track histories, mask hashes, measurements, applied weights, anatomy, reasons, grade confidence and records agreed. No pending supplemental status, duplicate record, duplicate observation or stale result was accepted.
* Across the four freely paced pairs, native ID and box histories agreed. Active track histories differed in all four as verdicts and records became available on different frames. There were 11 baseline and 15 candidate records. All ten common paired records agreed on grade, head state, reason and trigger. Pair 1 recorded track 2 only in A. Pairs 2 and 3 recorded tracks 8 and 10 only in B. Pair 4 recorded track 2 only in B. Each run had one database row per creation and no duplicate IDs. These are within-run checks, with no independent count of physical fish.
* **Track 2 separated scheduling from classification.** Forcing source frames 1, 14, 35 and 59 produced pending confirmation, overlapping anatomy, pending confirmation and unavailable head evidence in both versions. Neither created a row for track 2. Forcing 1, 16 and 41 produced confirmed head absence on 16 and a Rejected record with `RJ_CONFIRMED_HEAD_ABSENCE` in both. Each matched the archived source sequence, including measurement hashes. B2 eventually confirmed on frame 61 and took 9.47 s. No timeout, recycled observation or weaker anatomical rule was introduced.
* The live release check remains closed. Earlier processing can move the next sample onto a less informative frame. Equal outcomes given identical evidence are necessary but do not guarantee equal record creation during unscripted delivery.

## Changes and validation

The four independent switches cover head transects, same-image MobileSAM preprocessing, in-process memory checks and optional worker admission. [The implementation map](method.md) gives exact files, functions, test commands and rollback. The only unconditional runtime behavior change beyond configuration reporting is a defensive audit read when optional performance telemetry is missing. Neither checkpoint, tracker, inference resolution, grading threshold, 60:40 policy, reliability redistribution, rejection authority, inspection line, lock nor database policy changed.

The initial full test run exposed an implementation fingerprint mismatch in the body-geometry experiment. That change was reverted byte-for-byte, the original calibration test passed, and every trial above was rerun. No calibration artifact or integrity rule changed. The [withdrawn measurements](withdrawn/README.md) are excluded.

The [candidate suite](candidate-tests.txt) passed 4,552 tests and 144 subtests with four skips and 12 warnings. Three opt-in image smoke tests lacked their environment inputs and a canonical model-comparison dataset was absent. The measured replays exercised the active checkpoints on CUDA independently. The [default configuration](default-tests.txt) passed 296 focused tests, including the calibration, worker and persistence paths. The [calibration rerun](calibration-tests.txt) passed 58 tests after restoration. These test selections overlap. The Node provisional-display test passed its grade lock, review, export, count, overlay and refresh checks. Both baseline restorations passed. There are no independently verified labels or physical fish counts, so no accuracy or missed-fish claim follows.

## Next validation

Run each switch individually on longer, independently counted clips with representative exits and a full conveyor pass. Hold host memory headroom and power mode stable, repeat paired trials and retain every incomplete track. Compare end-of-clip censoring separately from fish that physically exit. In particular, verify whether a newly available inference opportunity can preserve all anatomically useful observations on the same track. Retain the current evidence policy until that test passes. Investigate recovery call cost with a CUDA stream trace before changing synchronization. Keep the current thresholds, precision and image sizes.
