# Test coverage and interpretation

## Requested scenarios

The table maps the requested cases to executable checks in `Thesis/sardinella-lemuru-ml/tests` or the report folder. The worker tests use a controllable camera, a deliberately blocked model, the application state and a real temporary SQLite database. The generated trajectory tests control time and detections. The paced video run exercises actual CUDA inference. None of these is a labeled physical conveyor trial.

| Cases | Evidence and boundary |
|---|---|
| 1, 4, 5, 31 | `test_live_stability_audit.py` perturbs a stationary box for 60 simulated seconds with changing native IDs. It covers a stop, jitter, all supported directions and near-identical boxes. Zero stationary completions. |
| 2, 9, 10 | The same suite exercises one ordinary crossing, a fast two-sample crossing, slow movement, wrong direction, ROI filtering and startup downstream. |
| 3, 6, 7, 8 | Occlusion, native ID changes, following specimens, overlap and simultaneous lanes exercise independent ownership. The 100-trajectory soak also includes periodic short gaps. |
| 11, 12 | Five simulated empty minutes and one transient detection, plus the first five minutes of the wall-clock synthetic run. These tests bypass the detector. No real empty-belt false-positive rate is inferred. |
| 13 | `test_live_worker_integration.py` and `test_camera_lifecycle_repair.py` exercise failure, reopen, release, time accounting and a long gap. The recorded-video source also fails one read deliberately. |
| 14, 15 | Worker TestClient detach/reattach, hidden/resumed Chrome tab, a new client during replay and repeated MJPEG subscription cycles. The production stream is MJPEG with HTTP status polling. A WebSocket disconnect test would not exercise this application's transport. |
| 16, 17 | Deliberately blocked quality job, slow continuous inference vs a long interruption, stale capture times, latest-frame replacement, and real GPU workload. |
| 18, 19, 20 | Concurrent live reset, blocked evidence drain, stale status HTTP 409, stale event delivery, one reserved ID when stopped, repeated Start and Stop, release, new Fish #1 and Chrome cancel/confirm. |
| 21 | Confirmed crossing before any quality result counts once. The delayed eligible decision updates the same row and quality histogram. |
| 22, 23, 24 | Existing grading engine, anatomical verification, ownership and temporal suites exercise optional tail, missing detection, partial anatomy and confirmed physical damage. |
| 25 | `test_model1_direct_rejection.py` covers corroboration, weak/occluded predictions, conflicting late prediction, overlays and lock consistency in storage. |
| 26 | `test_live_feature_grading.py` and fusion suites cover owned pixels, absent measurements, mismatched calibration, old frames, controlled crack intervention and all four eligible feature families. |
| 27 | Model selection, model switch safety and live runtime identity checks verify selection, loaded instance and saved configuration. Real supported checkpoints were exercised without retraining. |
| 28 | Tracker backend tests simulate absent LAP. The installed LAP also initialized real BYTETracker and retained a single runtime instance across consecutive updates. |
| 29, 30 | Empty and populated current/history scopes, duplicate session IDs, multi-run CSV, Excel row mapping and both ZIP modes. [HTTP verification](exports.csv) reopens exported data and verifies IDs. Worker, synthetic and recorded runs check counters against SQLite. |
| 32 | Duplicate writes and stale retries, accepted FIFO drain, reviewed grades, Ungraded update and locked final state. |
| 33 | Explicit old-checkout overrides for model and database are rejected. A separate temporary database is accepted. Historical metadata stays intact. |

## Performance method

- [Replay](replay.py) selected 24 frames from each of three local BESTCASE recordings. The same 72 decoded and resized frames were presented to each synchronous configuration, with a first warm-up frame excluded. See [comparison.csv](comparison.csv) and the matching per-frame files. Timings combine model work, cadence, association and evidence. Baseline capture included startup contention. The old IoU tracker, native memory state and other system work differ between runs. The samples do not isolate a causal percentage for any single optimization. Do not infer physical throughput by taking the reciprocal of the synchronous mean.
- [Paced replay](paced_replay.py) uses a looping portion of `WIN_20261105_13_31_44_Pro.mp4`, 640 by 360 at a nominal 30 FPS. The real service, CUDA models, ByteTrack, latest-frame buffer, asynchronous grading, status, stream generator, writer and reset fences run against a temporary database. Repeated passages through recorded frames can repeat the same physical specimen. Wrapper capture latency includes pacing. Raw preview rate counts distinct encoded versions sampled in memory. MJPEG delivery uses an in-process consumer. Neither measures a remote browser's displayed frame rate. A separate Chrome smoke test measures stopped-state render handler duration and layouts.
- [Latency](latency.csv) lists sample counts, mean, p50, p95 and maximum milliseconds. Stage scopes include model calls, per-fish work, whole frames, persistence, request/serialization and stream timings. Nested stages overlap. A zero standalone HSV or texture timer does not establish zero computation. Supporting measurement can include these operations. The 65-second run collected a wide sample window. The 30-minute GPU run uses a bounded last 600 observations per stage and whole-run cumulative counters. Read the latter in [throughput.csv](throughput.csv). Queue take and completed processing can differ by a frame in flight. A software drop is a replaced pending frame. Sensor losses cannot be inferred.
- The GPU endurance run overlapped regression tests, Chrome activity and the shutdown of an earlier idle backend. This included severe host memory pressure. Its results reflect that contention. The model and pipeline loaded at the start of the run predate final diagnostic projection, timer, overlay and maintenance refinements. Those refinements have separate tests. The synthetic endurance run [soak.py](soak.py) uses known trajectories, real LAP and ByteTrack, a one-slot frame queue and a bounded persistence worker. [Progress](soak_progress.csv) samples every 30 seconds.
- A mid-audit suite reported a test-thread warning even though the test completed. The simulated Start status callback had an outdated signature. The corrected model-switch test verifies the response in the main thread. The final suite turns every unhandled thread exception into a test failure.
- The first browser instrumentation trial failed on an obsolete hook. Later trials exposed waits that assumed fixed request times during competing activity. Final tests wait for actual save and page-state changes. Only successful verified timings are used for the revised dashboard. The five stopped-state JS samples are a small diagnostic comparison and exclude layout paint and JPEG decoding. See [render_verified.json](render_verified.json).
- Repeated export timings include successful historical requests only. Rejected empty requests are in the raw CSV. [Decision sample](replay_decision_sample.csv) is an intermediate snapshot of the running temporary database. Later decisions can upgrade it. Use the post-drain event table for final distributions.

## Reproducibility

Run from the V2 application directory in a separate PowerShell. Stop any production inspection before heavy benchmarks. Use the exact GPU interpreter in [the local procedure](LIVE_CAMERA.md). Use a different tag for each new video run to preserve evidence. The original baseline needs the original revision and pre-repair environment. Do not overwrite the baseline by passing `before` to the repaired application.

```powershell
$py = 'C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe'
$audit = '..\..\reports\live_stability_audit'
$env:FISH_PAUSE_ANNOTATION_AUTOTRAIN = '1'
$env:FISH_INSPECTION_DB_PATH = Join-Path $env:TEMP ("tamban_qa_" + [guid]::NewGuid().ToString('N') + '.sqlite3')
$env:RUN_REAL_MODEL_TESTS = '1'
$env:RUN_CHECKPOINT_SMOKE = '1'
& $py -m pytest tests -q -rs --tb=short -W error::pytest.PytestUnhandledThreadExceptionWarning
& $py tests/dashboard_status_smoke.py
& $py "$audit\replay.py" repeat_yolo yolo26_v3_seg 24
& $py "$audit\paced_replay.py" 1800 repeat_gpu
```

`verify_runtime.py` makes read-only HTTP checks of the standard active server. `forensics.py` reads the named local Downloads and databases. `verify_exports.py` posts read-only export requests against the saved historical scenario. They write local report artifacts. To preserve this evidence, copy the report folder before repeating the scripts that use fixed output names, including `soak.py` and `summarize.py`. No test requires training.

