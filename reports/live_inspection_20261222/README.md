# Tamban live inspection audit · 22 December 2026

The updated pipeline produced the same 25 observation summaries and two final records in four controlled FP32 runs. In two paced comparisons on the same clip, median first detection to verdict fell from 7.57 to 6.35 seconds and from 8.96 to 8.58 seconds. Every paced run created four distinct records with matching grades and anatomical outcomes. The 3–5 second target and a large reduction in worker contention remain unproven. The second pair took longer to finish all background work. These measurements cover one replay clip on this RTX 2050.

The code, tests and report are local. No production inspection or model was replaced. The archived session and the replay use different fish. Neither provides independent grade labels.

## 1. Evidence and baseline

The baseline is the working tree at audit start, including in-progress lifecycle changes. It differs from Git HEAD `db40a42`. [Source hashes](baseline.sha256) and incremental patches preserve that distinction. The initial focused baseline passed 228 tests with one skip. [audit.py](audit.py) read `fish-research-dataset_20261222_032135.zip`, recorded its SHA-256, selected session `ddcf92d8e5804aaf9da27d5f9c37f04a` and joined 422 retained local quality-result entries by session and track. Two of the ZIP's 52 records belong to another session. See [session.json](session.json) for the input hash, weights, selected timing populations, available per-track log history and crack candidates.

| Archived measure | Count | Median | P90 | P95 | Max |
|---|---:|---:|---:|---:|---:|
| Detection to recording trigger, s | 50 | 9.19 | 14.92 | 16.32 | 48.65 |
| Detection to Model 2 grade receipt, s | 37 | 10.57 | 15.21 | 16.02 | 16.77 |
| Capture to evidence, s | 38 | 4.16 | 6.60 | 12.78 | 15.41 |
| Model 2, selected records, ms | 38 | 381.85 | 442.48 | 496.71 | 534.24 |
| Segmentation, selected records, ms | 38 | 352.21 | 462.18 | 857.35 | 3453.53 |
| Structural diagnostics, ms | 38 | 344.86 | 572.48 | 640.76 | 795.76 |

Percentiles here use linear interpolation. Nearest rank gives the supplied recording P90 of 14.8218 s. Excluding the four zero segmentation entries gives 367.70 ms. Median grading computation was 3.07 ms. The selected Model 2 records cover 28 distinct source frames, with a median of 361.21 ms for Model 2 when grouped by frame. This subset cannot reconstruct total GPU calls. Prompt retries, segmentation, damage and capture-to-evidence intervals overlap. Adding them or multiplying a shared operation by the fish count would overstate the cost.

There were 8 A, 6 B, 11 C, 24 Rejected and 1 Ungraded. The recorded Ungraded rate was 2%. Twelve direct Model 1 rejections lack the same Model 2 receipt clock. Of 50 unique session/track records, 47 were created on a final verdict and three at a directional crossing. Tracks 83 and 154 crossed at 3.889 and 4.619 s and received grades at 7.493 and 9.778 s. Track 14's long interval ended in a review record. The ZIP cannot establish the exact browser display time or database commit time.

### Where the time went

| Track | What the available evidence establishes |
|---|---|
| 19 | First complete frame 530 had support 0.496875 and both temporal and support holds. Frame 623 was accepted as A at 0.523456 after eight complete observations. The intermediate log rotated out. The precise earliest passing frame is unknown. |
| 48 | Frame 2000 began at 0.498250. Frames 2040, 2075, 2078, 2093 and 2096 explicitly reported `UG_LOW_GRADE_SUPPORT`. Observation 7 at frame 2099 first passed at 0.530526 and locked A. |
| 76 | Frame 3184 began at 0.495015. Frames 3187, 3200, 3203, 3206, 3221, 3224 and 3227 reported low support. Observation 9 at frame 3242 first passed at 0.518686 and locked A. |
| 14 | 415 detector observations, 381 busy opportunities, 34 attempts and 34 results, 21 ambiguity events, one retained complete observation at frame 507 with support 0.499259. It lacked distinct evidence and adequate support. Its 48.65 s trigger was crossing, with no accepted quality grade. |

A complete observation can still fail the support gate. The surviving logs show no missed earlier eligible verdict on 48 or 76. A required-region conflict, parent uncertainty or Model 2 outage clears the grading engine's usable and partial windows. An assignment can cover all three regions and still have contested ownership. All 34 crop outcomes on 14 were `not_needed`. Crop recovery targeted missing assignments. Re-running it indiscriminately would not prove ownership. The archive cannot identify the exact geometry of each disputed frame, how many earlier observations were cleared, or whether another native check would have rescued this fish.

## 2. Scheduling, state and persistence

* The older committed `TrackingManager.update` guarded record creation with a crossing and required both counted and locked for Finalized. That permits a locked grade without a numbered record. The working tree already contained the immediate-verdict path when this audit started. The 47 verdict-triggered records confirm that path ran in this session. There is no retained browser trace proving that a particular latest-session grade stayed on screen as Analyzing.
* The single full-frame worker already shared inference and woke its tracking owner on completion. Previously every occupied track-frame was charged as busy before checking whether sampling was due. The 2,823 busy entries therefore measure opportunities. The 12,502 finalized skips are avoided work. In the first updated paced run the median wait from submission to worker execution was 2.85 ms, while a deferred request waited 1.95 s for fresh sampling. The expensive interval was getting a worker opportunity and processing a shared batch. No accumulating FIFO of camera frames was found.
* In `src/api/camera.py`, `process_frame` now checks eligibility first and coalesces one outstanding sampling intent per identity. A free opportunity uses current pixels and includes all eligible fish. Every visible neighbor remains an ownership constraint. The limited crop budget rotates by oldest retry, then favors approaching decisions and a one-observation deficit. Busy time never earns temporal credit. An experiment bypassing the stride changed the rejection set and was removed.
* `_finish_quality` and `_consume_quality` validate generation, original identity, source frame, lifetime, sequence and lock before publication. Stale work and old failures are logged and cannot replace a newer lock. Already-launched native inference can finish. A valid in-flight result may settle a previously eligible fish after exit without reviving its track. The owner still consumes results when capture pauses. No extra camera frame is required to unlock an eligible result.
* In `src/api/domain.py`, `accept_evidence`, `_apply_grade` and `_create_inspection` retain one number and one creation per persistent fish. A confirmed valid verdict locks immediately. A qualifying crossing first can create Ungraded and later promote that same row. A crossing after lock adds timing only. Unconfirmed detections cannot acquire a record from elapsed time. Tracking continues after lock, with no repeat grading. Rejected anatomical verdicts retain their independent authority.
* `src/api/app.py`, `database.py` and `live_audit.py` keep the ordered writer and existing session/track identity. A write now has a separate pending, committed or failed receipt. SQLite BUSY/LOCKED retries the same queued snapshot twice after 25 and 50 ms. Other failures surface and retain the failed head. Drain failure prevents a successful close or rotation. Reset now settles quality, supplementary work and retirement under the old session before rotation. There is one logical row, with updates for promotion and metadata. An abrupt process or power loss before SQLite commit can still lose in-memory work.
* `frontend/app.js` and `frontend/operator-results.js` distinguish collecting evidence, provisional, locked, needs review and save state. A locked result stays visible while saving. A visible animation-frame callback sends a deduplicated session/track/grade acknowledgement. This measures a render opportunity plus transport delay. Physical display time remains unknown. Hidden clients and rows never rendered have no acknowledgement. Server-side timing uses one monotonic clock.

## 3. Evidence, measurements and instrumentation

The existing two-distinct-observation rule, confidence gates and anatomical safety checks remain in force. `src/api/live_evidence.py` keeps a bounded 32-entry history per track, first detection, attempts, results, candidate and retained evidence counts, blocker codes, selected feature source and current observation disposition. `WeightedGradingEngine.evaluate` now reports duplicate, cleared, rejected, complete, partial, pooled or unusable observations. It does not modify the window to produce the diagnostic. A cached prediction cannot count as a new frame.

`configs/live_evidence.yaml` accepts a measured `inspection_distance_mm` and `conveyor_speed_mm_s` together. The deadline is first visibility plus distance divided by speed. Scheduling accounts for the most recent measured capture-to-result cost and motion toward the line. A sample already in flight is allowed to settle. A confirmed fish still short of evidence enters `UG_INSPECTION_DISTANCE_EXHAUSTED` review without a fabricated class or an upstream count. Both inputs default to null, since no measured conveyor calibration was supplied. In this mode the existing crossing, exit and session-end policy applies. A stationary fish can continue collecting evidence until one of those events. No arbitrary timeout was applied.

`QualityBatch.run` in `src/api/live_quality.py` uses a single immutable source snapshot per batch and the frame's mask context. The existing MobileSAM embedding and prompt caches remain source-bound. `experimental_segmentation.py` instruments encoder, prompt, ownership and refinement separately. The existing feature policy can retain a complete measurement frame while identity, measurement validity and agreement hold. Tests verify a change in agreement selects the current frame. There is no new persistent cache that might reuse a mask or score across reassociation, configuration changes or new pixels.

In realtime MobileSAM operation only supplementary parent-surface analysis, brightness and oiliness move to a separate CPU worker. Required native crack, color, texture, size, anatomical and ownership checks remain on the verdict path. Two supplementary jobs may be outstanding. Saturation falls back to inline computation to preserve research fields. `TrackingManager.attach_surface` accepts a late update only for the same source and identity. An optional failed analysis is reported unavailable. Explicit overlays that require the original image still use synchronous rendering. Full research calculations remain available.

| Instrumented stage | Scope | Median, ms | Samples |
|---|---|---:|---:|
| Embedding | First controlled updated run, SAM frames | 96.7 | 6 |
| Prompt decoding | Same | 68.2 | 6 |
| Ownership | Same | 6.9 | 6 |
| Refinement including retries | Same | 23.2 | 6 |
| Geometry | Per selected parent | 0.8 | 25 |
| Feature normalization | Applicable parents | 6.0 | 17 |
| Background surface | Deferred parents | 132.6 | 19 |
| Inline surface | Remaining parents | 0.4 | 6 |
| Grading engine | Per selected parent | 1.7 | 25 |

The table comes from [fixed_after.json](fixed_after.json). These are overlapping scopes. The six inline measurements are excluded from the deferred median. Runtime summaries in `src/api/runtime_diagnostics.py` include sample counts, median, P90, P95, maximum, completed batches per second, worker occupancy and counters for deferred, coalesced, failed and invalidated work.

### How to trace an individual fish

Use durable session ID plus persistent track ID. `/api/debug/live.json` and the bounded rotating `data/consolidated/live_diagnostics/live.jsonl` stream report verdict status, confidence gate, remaining regional requirements, identity, in-flight status, blockers, lock, creation and delivery. The existing research records retain `analysis.live_evidence`, `quality_trace`, authority, head verification, original grades, selected feature frame and configured and applied weights. Session metadata includes acquisition and model settings, calibration information and the live scheduling policy. Read the actual recorded fields when an older session lacks a value.

* `captured`, `submitted`, `worker_started`, `model2_finished`, `masks_finished` and `required_features_finished` describe the selected source. Queue delay excludes time spent waiting to select fresh pixels.
* `evidence_accepted` identifies an observation entering the engine's evidence window. That can precede completion of supporting feature fusion. `result_received` and `gates_satisfied` are owner-side milestones. `verdict_established` and `grade_locked` coincide at authoritative publication. Direct Model 1 decisions have no Model 2 or SAM timestamps.
* `line_crossed` and `inspection_created` are separate. `record_persisted` is the first committed creation, `verdict_persisted` the locked grade's commit, and `display_acknowledged` the server's receipt of the display callback. Later milestones join the record on subsequent metadata or retirement updates. Live receipts and logs cover the intervening time. Missing milestones remain absent.
* `retained_frame_slots` defaults to zero. Values 1–256 enable a bounded local ring in `results/live_validation`. `SelectedFrames` writes selected native BGR frames and available engineering-checked masks as NPZ on one background job. Busy offers are counted and skipped. These files are local validation aids, separate from the ZIP. Only enable them under an appropriate image retention policy.

## 4. Anatomy, feature fusion and cracks

One extra native ownership check may be requested for a confirmed, unclipped fish after two successive required-region ambiguity results. The request is bounded to one per unresolved episode. Resolution resets it. This does not change assignment thresholds or make a missing detection proof of physical absence. The normal neighbor, occlusion, clipping, endpoint and independent head checks still apply. There are no source images to rerun track 14 itself. Its recovery benefit remains unmeasured.

The configured contributions remain 60% Model 2, 18% color, 12% texture, 6% crack and 4% size. The model weight actually applied was strictly between zero and one for 17 records. The legacy `decision_fusion` field was `model2_only` for all 38 Model 2 records and absent for 12 direct decisions. `YoloQualityModel._grade_parts` selects the calibrated legacy path separately from supporting-feature fusion. There was no active second 70:30 pass. Reliability redistribution and anatomical precedence remain unchanged.

The four A-to-B crack size adjustments were discrete decisions. Their presence does not imply a second additive crack weight. [The diagnostic experiment](../../Thesis/sardinella-lemuru-ml/src/inference/crack_shadow.py) uses the selected native mask and candidate skeleton, relative width and span, source identity, ownership, reliability, independent frames and source-bound manual review. `crack_shadow` defaults to false. Even when enabled the output is diagnostic only.

| Track | Continuity | Line geometry | Independent confirmation |
|---|---:|---|---|
| 15 | 1.000 | Consistent | None |
| 26 | 0.964 | Inconsistent | None |
| 46 | 0.477 | Inconsistent | None |
| 93 | 0.236 | Inconsistent | None |

All four would be withheld by the experimental screen on the exported evidence. None has a verified cause. Mask images alone cannot discriminate a crack from a shadow, scale or tissue edge. Synthetic review tests verify candidate binding, corroboration and negative annotations. They do not validate crack sensitivity or specificity. The production downgrade rule is unchanged.

## 5. Precision and resolution experiments

[GPU experiment data](gpu.json) covers 16 identical decoded inputs on the NVIDIA GeForce RTX 2050 with 4 GB. Fresh processes isolated live variants. The microbenchmark synchronized CUDA only for timing and compared detections using IoU of at least 0.5. The reference Model 2 transform used 1024. Changing the adapter's nominal image-size argument alone would not resize this Torchvision model, so the test changed the transform in the test process.

| Variant | Median ms | Detections | Same-label matches to FP32 | Frames with unchanged label sets and counts | Max confidence difference on matches |
|---|---:|---:|---:|---:|---:|
| Model 1 FP32 | 17.34 | 91 | 91 | 16/16 | 0 |
| Model 1 FP16 | 18.40 | 91 | 91 | 16/16 | 0.004 |
| Model 2 FP32 1024 | 222.70 | 289 | 289 | 16/16 | 0 |
| Model 2 AMP 1024 | 139.70 | 291 | 288 | 13/16 | 0.273 |
| Model 2 FP32 832 | 187.36 | 274 | 136 | 0/16 | 0.711 |

Model 1 FP16 did not improve median speed. In separate end-to-end trials Model 2 AMP omitted the baseline track 8 rejection, and 832 produced additional B outcomes while omitting that rejection. Scheduling can also change these outcomes. Neither option cleared equivalence. FP32 and existing resolutions remain active.

Four-frame FP32 stage profiling measured median preprocessing of 1.93 ms, forward execution 196.41 ms, postprocessing 0.80 ms and mask projection 9.98 ms. The adapter converts CPU image layout and values, transfers one image tensor and returns boxes, labels, scores and masks to CPU consumers. The evidence did not justify reworking transfers or adding a second CUDA worker. Model preparation and first-call costs are logged separately from warmed timings. GPU samples are device-wide, CPU samples are process utilization over all cores, and Torch peak allocation excludes other applications and driver memory.

## 6. Regression results and reproducibility

### Controlled and paced runs

[replay.py](replay.py) ran the installed Model 1, ByteTrack, EfficientNet Mask R-CNN V3, the production adaptive MobileSAM schedule and the normal grading and persistence code against `NEW  DATASET/BESTCASE/video/WIN_20261105_13_28_18_Pro.mp4`. Decoding starts 45 frames before the 42% point, uses every third frame at 640 × 360 and hashes the decoded pixels. The script uses a temporary SQLite database, checks one creation per recorded identity, checks history against counters and verifies that supplementary work drains.

**Controlled.** Two baseline and two updated runs used 16 detector frames and eight shared opportunities. Logical capture time advanced 50 ms per frame. Each second detector frame allowed the quality job to settle. Fixed feedback from the archive isolated adaptive scheduling from machine load. All four matched on 25 per-parent grade, support, reason, head, assignment and weight summaries, active identities per frame, selected batches and segmentation backends. Track 1 locked C at frame 5 with support 0.633434. Track 8 was independently rejected for confirmed head absence at frame 15. Total run times were 9.84 and 16.99 s before, 9.04 and 11.57 s after. These are controlled workload times, unsuitable as live belt latency.

**Paced.** There were 64 detector inputs per run at a maximum of 8 per second without a barrier between detector frames. Each pair used the same inputs. The first pair ran baseline then updated, the second ran updated then baseline. The first updated run preceded the final telemetry and session-drain corrections. The repeat included them. Each run completed three shared batches and 18 selected parents. Both pairs recorded track 1 C, tracks 2 and 8 Rejected for confirmed head absence, and track 10 A. Timing-dependent sample positions and numeric support varied.

| Paced run | P50 s | P90 s | P95 s | Max s | Busy opportunities | Frames/s incl. drain | Process CPU | GPU | Peak Torch MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pair 1 before | 7.566 | 8.955 | 8.999 | 9.044 | 429 | 5.59 | 246.5% | 25.9% | 642 |
| Pair 1 after | 6.345 | 7.761 | 7.834 | 7.908 | 411 | 5.69 | 270.7% | 17.0% | 640 |
| Pair 2 before | 8.962 | 10.380 | 10.424 | 10.468 | 451 | 5.01 | 232.0% | 23.3% | 652 |
| Pair 2 after | 8.578 | 9.984 | 10.030 | 10.075 | 445 | 4.06 | 204.2% | 22.3% | 641 |

The updated worker coalesced 387 repeated requests behind 24 initial deferrals and 420 behind 25 in the repeat. Occupancy was 71.6% and 64.4% over the measured intervals including drain. Median worker queue times were 2.85 and 2.80 ms. Median sampling waits were 1.95 and 2.70 s. No invalidated quality results were recorded in these updated runs. The raw busy indicator moved only 4.2% and 1.3%, with a change in when the counter is incremented. It does not measure GPU utilization. The number of full-frame calls stayed the same.

Detection-to-verdict medians fell 16.13% and 4.28%. Wall time including drain moved from 11.45 to 11.24 s and from 12.78 to 15.76 s. Background work can outlive the last verdict. Throughput therefore showed mixed results. Neither the sample size nor run-to-run variation supports a general speed guarantee. [comparison.json](comparison.json) includes individual latencies and [comparison.py](comparison.py) asserts consistency.

**Sensitivity.** The first exploratory stride bypass admitted an extra rejection on track 2 in [phase3.json](phase3.json). Restoring the stride brought back the original two outcomes in [phase3_corrected.json](phase3_corrected.json). Even the original adaptive baseline changed which rejection completed in one short run with unconstrained scheduling feedback. The controlled comparison separates this sensitivity from numerical grading changes. The test does not establish full equivalence over other clips.

**Limits.** Each paced run committed 4 of 4 created records, with zero duplicate track records and zero Ungraded among the four. There are no independently labeled counts of real fish moving through the scene. Misses, real-world duplicate identities, true grade accuracy, macro F1, per-class precision and recall, false rejection rate and crack validity cannot be inferred from agreement or saved records. No camera-to-browser physical latency or new full-belt session was measured.

### Validation and rollback

* Phase 2 passed 235 tests and 36 subtests with one skip. Phase 3 exposed a wall-clock-dependent sampling test. The corrected fixture uses explicit capture times and its recheck passed 19 tests and 32 subtests. Phase 4 passed 715 tests with one skip. The targeted lifecycle and inference recheck passed 147 tests. See the phase logs in this directory.
* The repository virtual environment encountered Windows application control blocking a scikit-learn binary and lacked pandas. No system policy was changed. Python 3.14 with PyTorch 2.11 CUDA completed the suite including the local real-model and checkpoint options. The [final full run](complete-tests.txt) passed **4,545 tests and 144 subtests**, with four skips and 12 warnings in 270.53 s. Three optional legacy detector/segmenter image tests lacked their smoke-image inputs. The fourth needs a separate canonical comparison dataset. The real CUDA pipeline ran independently in the replays.
* `tests/provisional_display.js` passed under Node. `test_live_trace.py` covers stale identity, sequence, previous generations, high worker load, receipts and failed writes. `test_live_worker_integration.py` exercises pause, exit, crossed-before-ready, reset, physical deadline with sufficient and insufficient in-flight evidence, and session isolation. `test_live_measurement_work.py` covers bounded retention, ownership, retirement and source binding. `test_live_association_shadow.py` covers targeted recovery and crack checks. Existing grading, association, overlapping fish, head integrity, endpoint ownership, clipping, reversed orientation, missing-part and rejected-anatomy suites ran unchanged. These include synthetic and recorded cases. No new physical headless or damaged-head labels were collected.
* Source changes are separated in `phase2.patch`, `phase3.patch`, `phase4.patch`, `phase6.patch`, `phase6b.patch`, `phase6c.patch` and test-only `phase6d.patch`. The later patches depend on earlier interfaces. [baseline_modules.py](baseline_modules.py) reverses them in a temporary directory and verifies audited hashes with line-ending normalization. It leaves existing unrelated work intact. For selective rollback, verify each reverse patch against a copy first, in reverse dependency order. Do not reset the working tree or regenerate the baseline over it.

### Reproduce

Run from `Thesis/sardinella-lemuru-ml` with the local model assets, the original clip and a CUDA-capable Python. [audit.py](audit.py) expects the supplied ZIP in Downloads. It preserves previously captured log excerpts for the same archive if local rotation has since removed them. The replay commands below use new result names so the published measurements stay intact.

```powershell
$report = "../../reports/live_inspection_20261222"
$python = "$HOME/AppData/Local/Python/pythoncore-3.14-64/python.exe"
& $python "$report/baseline_modules.py"
& $python "$report/audit.py"
& $python "$report/replay.py" rerun_before fixed_baseline
& $python "$report/replay.py" rerun_after fixed_production
& $python "$report/replay.py" rerun_paced_before paced_baseline
& $python "$report/replay.py" rerun_paced_after paced_production
& $python "$report/comparison.py"
node tests/provisional_display.js
$env:FISH_INSPECTION_DB_PATH = Join-Path $env:TEMP ("tamban-tests-" + [guid]::NewGuid().ToString() + "/history.sqlite3")
$env:RUN_CHECKPOINT_SMOKE = "1"
$env:RUN_REAL_MODEL_TESTS = "1"
$env:TAMBAN_RESOLUTION_ARCHIVE = "$HOME/Downloads/fish-research-dataset_20261220_190625.zip"
& $python -m pytest tests -q --disable-warnings --tb=short -ra
```

The comparison command checks the published files. To regenerate both pairs in a copy, use the published names `fixed_before`, `fixed_after`, `fixed_after_repeat`, `fixed_before_repeat`, `paced_before`, `paced_after`, `paced_after_repeat` and `paced_before_repeat` with their corresponding modes. [gpu_experiments.py](gpu_experiments.py) rewrites `gpu.json` and checks against the archived decoded-input hash.

### Next validation

1. Measure visible inspection distance and belt speed before enabling the physical deadline. Record a full session with known fish counts and a small bounded evidence ring. Check the distribution of sampling wait, last verdict to drain time, and time spent in the inline fallback.
2. Repeat matched clips at multiple occupancy levels with stable GPU power and background load. Preserve the FP32 reference, the two-frame requirement and all existing ownership gates. Evaluate the 3–5 s target on detection-to-verdict time separately from line and commit times.
3. Have reviewers independently label complete, headless, damaged, occluded and reversed fish, crack causes and difficult negatives on the original pixels. Compare the diagnostic screen against verified annotations before allowing it to affect decisions.
