# Benchmark method and rollback

## Scope and safety

The baseline is the working tree after the first live-inspection audit, including its existing local changes. It differs from the repository's last commit. The file manifest in [baseline.sha256](baseline.sha256) and the phase patches preserve this boundary. [baseline_modules.py](baseline_modules.py) applies the reverse patches in an empty temporary tree, checks the original source hashes with LF/CRLF handling, then imports those modules with production asset paths. The older audit's baseline loader also restores this intermediate boundary before applying its own patches. Neither path checks out the working tree.

The benchmark initializes an isolated temporary SQLite history, verifies the path before database initialization, starts a separate session for every workload and shuts down workers at exit. It uses the recorded clip and local checkpoints. It does not start a camera, overwrite a calibration or write a production inspection. Raw JSON contains hashes and performance metadata, without source images or masks.

## Run the comparison

From the repository root in Windows PowerShell, supply the CUDA Python installation that can load both checkpoints and MobileSAM.

```powershell
$python = "$HOME/AppData/Local/Python/pythoncore-3.14-64/python.exe"
& ./reports/tamban_batch_profile/run_trials.ps1 -Python $python
```

The wrapper creates a unique results directory in the system temporary folder, prints its location and stops on a failed assertion. A difference between arms makes the wrapper report a failed equivalence check after it writes the tables. Use `-Options none` to compare current defaults with the audited baseline or supply an individual candidate such as `-Options sam_input`. All four options together reproduce the retained candidate. The script runs sequentially. Keep other GPU and CPU workloads, power mode, software versions and cooling conditions as similar as possible.

To regenerate only the tables from the saved measurements, run the following from the same repository root.

```powershell
& $python ./reports/tamban_batch_profile/summarize.py
& $python ./reports/tamban_batch_profile/tables.py
```

## Measurement boundaries

* Each of the eight fresh processes prepared the same FP32 detectors and ran two four-frame warmups before measuring fixed, paced, single and dense input, in that order. Baseline and candidate order was A1 B1 B2 A2 A3 B3 B4 A4. Both arms used an RTX 2050, CPython 3.14.6, Torch 2.11.0+cu128, OpenCV 5.0.0 and one OpenCV thread. Exact checkpoint and decoded input hashes are in each JSON file. Benchmark code asserts EfficientNet Mask R-CNN V3, ByteTrack, MobileSAM and FP32 at startup.
* The fixture is `NEW  DATASET/BESTCASE/video/WIN_20261105_13_28_18_Pro.mp4`. The benchmark reused the previous replay's 640 × 360 decoded test frames, taking every third frame. Neither inference resolution changed. The 16-frame and 64-frame input hashes match the supplied fixed and paced replays. The single and dense segments start at frames 619 and 1547 and use six frames each. Counts refer to tracked detections. There are no independent count labels.
* Controlled workloads wait for any pending quality result after every two frames. They use deterministic capture and adaptive refresh clocks and the same simulated service feedback for both arms. These runs compare work on the same observations. Their elapsed time has no live verdict interpretation.
* The paced mode uses the production quality worker and a fresh adaptive schedule. It targets eight delivered frames per second, consumes finished work during cadence waits, then processes any late frame when possible. It uses actual capture and execution timing. Frames are predecoded, with no physical camera or network display in this loop. Time to verdict begins at first persistent detection and ends at publication of the first terminal graded event. The distribution includes recorded verdicts only. A missing record has no latency sample.
* The quality worker has one execution lane. Each batch includes all selected parents, one shared full-frame call, eligible recovery crops and grading. Context-local nested timing subtracts child durations from their parent and checks the sum against batch elapsed time within 0.01 ms. The full and recovery groups use whole subtrees exactly once. Uninstrumented work stays in the residual. This is host wall time and includes waits. Independent CPU, CUDA, persistence and diagnostic durations may overlap.
* Session wall time is partitioned at last input, mandatory drain, supplementary drain, evidence retirement and persistence drain. The first interval includes cadence waits and already-completed work on concurrent lanes. Persistence service spans include the application callback and audit work. The final database wait only covers the remaining dispatcher backlog. Supplemental work includes optional damage, brightness and oiliness. Required crack measurements stay on the mandatory path.
* The additional transfer probes deliberately synchronize Model 2 and time Python-visible tensor moves, CPU copies and explicit CUDA fences. They hold completion at two previously observed frame boundaries. No waits are inserted into production code or measured throughput trials by this probe. The archive used for the frame-14 and frame-16 comparisons is the first two baseline runs in [withdrawn](withdrawn/), before a body-geometry experiment was removed. The matching check records any difference from those historical outcomes separately.
* The probes observe host calls. Asynchronous work may finish during a later copy or fence. A timer around a copy cannot be interpreted as pure PCIe bandwidth. The 500 ms GPU samples are device-wide. Process CPU may exceed 100% on multiple cores. Peak allocated PyTorch bytes exclude non-PyTorch allocations. No samples establish thermal throttling or memory paging on their own.
* [summarize.py](summarize.py) checks the paired software, checkpoints and input hashes. It checks unique event IDs against actual persisted records, unique frame and track observations, matching native detection and active track hashes, selected masks, part geometry, measurement hashes, grade confidence, applied weights, anatomy and final event reasons. Every controlled arm must also match selected frame IDs, track lists and backends. A paced difference is preserved in the report, even when recorded grades agree. The supplied data cannot measure accuracy, F1, false rejection or missed physical fish.

## Code and independent switches

The service reads `FISH_EXPERIMENTAL_BATCH_OPTIONS` once at startup. The default is empty. The value is a comma-separated subset of the following names. Remove an option and restart the process to roll that experiment back. The actual choices are recorded by `src/api/app.py::_session_metadata`. Production defaults retain the original grade, sampling and persistence behavior.

| Option | Code relative to Thesis/sardinella-lemuru-ml | Scope |
|---|---|---|
| transects | src/inference/native_transects.py and mathematical_head_geometry.py, first_exit_radii and measure_mathematical_head_geometry | Batch the existing native head transects in blocks of 64 radii. Use the same radius grid, nearest-even rounding, first gap, clipping and scalar norm. |
| sam_input | src/inference/mobilesam_backend.py, _UltralyticsEngine.set_image and predict | Reuse the normalized input seen by the encoder for this image only. Reset at image changes and fall back to preprocessing if the hook supplied no tensor. Take one owned CPU mask copy at MobileSamFrame.predict after validation. |
| nvml | src/inference/mobilesam_backend.py, MobileSamService and _gpu_free_memory | Query the same device's free memory afresh through optional NVML. Retain the command-line probe on failure, missing bindings or within 1 MiB of the decision boundary. No cached capacity or reduced memory budget. |
| surface | src/api/live_quality.py, configure_surface_worker and src/api/camera.py, process_frame and _consume_quality | Lower only the optional worker's thread priority where supported. Check capacity at delivery. With two outstanding batches, mark optional results unavailable with supplementary_queue_full and count surface_skipped_busy. Keep required measures unchanged. |

A separate guard in `_consume_quality` tolerates an absent optional timing dictionary. A synthetic pressure test reproduced a KeyError in audit logging with a valid grade. This guard is active for every configuration. The new tests are in [test_live_batch_performance.py](../../Thesis/sardinella-lemuru-ml/tests/test_live_batch_performance.py).

## Withdrawn experiment

The first version also vectorized native body transects. A full-suite test rejected the changed implementation fingerprint for existing canonical body calibrations, even though 120 numerical comparisons matched. The calibrated file was restored byte-for-byte to SHA-256 `48320c414b68827e379a896253e8b1fd904914c4ab2caa01791bbd743745a515`. No hash was added to an allowlist. The calibration validator and historical artifacts are unchanged. Phase 8 records the restoration. The withdrawn results are separate from the final distributions. The patch sequence is a reconstruction aid. Enabling the withdrawn code would invalidate calibration compatibility.
