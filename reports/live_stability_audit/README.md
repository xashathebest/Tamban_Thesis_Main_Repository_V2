# Tamban live stability audit

**20 December 2026 | V2 | Engineering verification complete for the available hardware and recordings. Physical acceptance remains open.**

The repaired [local dashboard](http://127.0.0.1:8000/) was left stopped with the camera released. [Runtime verification](served_runtime.json) checks the V2 working directory, CUDA interpreter, default and loaded models, full SHA-256 values, tracker and controls. The USB conveyor camera was unavailable. Use the [Windows camera procedure](LIVE_CAMERA.md) before the thesis trial.

## Findings that affect the evaluation

- Operator labels previously exposed internal identities. The three historical inspections had high internal numbers and 93-98% box overlap. The gaps between those events prevent a reliable conclusion about whether they were the same specimen. December 19 had six recorded V2 sessions and zero saved completed events. The audit recovered no additional completed rows. Counts now advance only on confirmed directional crossings. A reset creates a new session and restarts operator numbers at 1.
- The actual backend used IoU fallback because LAP was missing. LAP 0.5.14 is installed and pinned. ByteTrack is now verified at runtime and retained across the video and client interruption tests. The service uses HTTP and MJPEG.
- Historical December 12 data used the original checkout's ResNet50. V2 was configured for EfficientNet. No verified YOLO26m segmentation checkpoint at 768 was found. The available YOLO26m at that resolution is detection-only. I selected the verified YOLO26s segmentation checkpoint at its trained 1024 resolution. Both active models use FP32 on CUDA. [Model paths and SHA-256 values](checkpoints.csv) and [runtime classes](served_runtime.json).
- The old 70/30 records had box evidence but no eligible native ownership. The current assisted 60/40 policy is experimental. It applied positive supporting weights in eight completed replay events. A separate crack rule affected 21. Statistical grading accuracy remains unvalidated.
- Quality jobs can still take multiple seconds. **30 of 59 replay events remained Ungraded.** Insufficient observations and missing parts explained 26 of those. No unsupported provisional grade was promoted. This replay includes repeated, unlabeled footage. It cannot measure the requested error rate for independently verified gradable specimens.

## Acceptance evidence

The [final pytest run](test_results/pytest.txt) completed in 235.03 seconds with **4,425 passed, 144 subtests passed, 4 skipped and 12 warnings**. Unhandled thread exceptions were treated as errors. Three optional RF-DETR image checks lacked their local inputs and the canonical comparison dataset was absent. The supported real-checkpoint tests were enabled. The [33 model switch checks](test_results/model_switch.txt) also passed separately. Node syntax checks, pip dependency checks and Git whitespace checks passed.

| Check | Result | Scope |
|---|---|---|
| Known trajectory count | 100 of 100, 100 unique numbers, 100 SQLite rows | [30-minute generated trajectories](soak.json), real ByteTrack and software frame drops |
| Stationary jitter and empty input | Zero false completions | 60 simulated stationary seconds and five minutes with no detections |
| Real GPU runtime | 1,800.003 s, 24,980 completed frame passes, 52,017 captures, 27,035 replaced | [30-minute looped video](gpu_soak.json), CUDA, one-slot buffer, concurrent system load |
| Throughput | 13.88 processing FPS and 28.18 sampled raw preview updates/s | [Whole runs](throughput.csv). The shorter competing trial reached 9.35 processed FPS. |
| Reconnection | One injected read interruption recovered, client refresh and 506 stream closures, one continuous session | Same tracker and loaded model objects, no worker error or diagnostic queue loss |
| Saved event consistency | 59 dashboard completions, 59 unique identities, operator numbers 1-59, 59 saved rows | [Post-drain decisions](completed_decisions.csv). Database idempotence does not establish specimen uniqueness. |
| Grades | 8 A, 21 B, 0 C, 0 Rejected, 30 Ungraded | [Reason distribution](completed_reasons.csv) and [applied weights](applied_weights.csv) |
| Reset | Confirm/cancel, active reset during blocked quality, stale delivery, prior save and next #1 passed | [Worker regressions](test_results/focused.txt) and [Chrome](test_results/chrome.txt) |
| Exports | 12 nonempty HTTP checks matched three historical rows, 12 empty cases returned 422 | [Requests](exports.csv), plus isolated multi-run CSV, Excel and both research ZIP modes |
| Hardware acceptance | Open | 100 independently counted fish, duplicate rate, labeled accuracy and Ungraded target, physical USB reconnect and extended RAM behavior |

The 30 ungraded events break down into 15 with insufficient temporal evidence, 11 missing part evidence, two low support, one head not visible and one pending anatomical rejection. Twelve had zero usable observations and 15 had one. Eighteen retained a provisional grade. Provisional support is separate from final confidence. Eight decisions used weighted evidence. Applied weights were 14.36-15.16% for color, 4.39-5.03% for texture, and 1.80-2.31% for cracks. Size contributed 3.67-3.71% in seven. The controlled same-anatomy test changed the eligible native pixels and observed A versus B. Read [the interim decision audit](replay_decision_sample.csv) for failed gates and [final normalized records](completed_decisions.csv) for outcomes. The raw event CSV retains nullable model output on abstention.

## What to read

1. [Root cause, forensics, policy and open questions](INVESTIGATION.md)
2. [Implementation map by file](CHANGES.md)
3. [Performance and Windows memory incident](PERFORMANCE.md), [chart](measurements.html), [model comparison](comparison.csv) and [stage latency distributions](latency.csv)
4. [QA matrix and reproduction](QA.md), [test results](test_results/pytest.txt) and [CPU profile](test_results/cpu_profile.txt)
5. [Physical conveyor verification](LIVE_CAMERA.md)

[Environment and history check](test_results/environment.txt) confirms the three databases retained their event counts and last timestamps. The smoke and replay data are isolated from production history. Existing analyses, annotation and training workflows remain available. Automatic annotation training and eager reference preparation were paused for the audit server. No training was run. The earlier audit process was ended only after verified application shutdown, closed database handles and extreme memory pressure. Its exact allocation source remains unproven.

