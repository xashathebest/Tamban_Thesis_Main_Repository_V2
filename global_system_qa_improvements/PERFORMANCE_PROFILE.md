# Performance profile

Warm replay used verified Model 1 V4 and ResNet50 Mask R-CNN V3 on CPU, PyTorch 2.10.0+cpu with eight threads and OpenCV 4.14 with one thread. It used the same input hashes for both variants. Two samples per input and profile are recorded in [baseline replay](baseline_replay.json) and [current replay](current_replay.json). The stopwatch covers in-process image analysis, annotation and JPEG production. HTTP upload, retention and download latency are outside that measurement.

| Input | Mode | Baseline median | Current median |
|---|---|---:|---:|
| Archived 4K image, ten fish | Quick | 11.322 s | 5.290 s |
| Archived 4K image, ten fish | Full | 63.626 s | 60.930 s |
| Local three-fish image | Quick | 3.100 s | 2.684 s |
| Local three-fish image | Full | 4.764 s | 6.650 s |

Quick grade reduced median time for the archived image by 53.3%. Diagnostic color time went from 5.32 seconds median to effectively zero in those runs. Model 2 still took about 2.53 seconds. CPU load and Full evidence processing varied substantially. The data establishes a Quick improvement for these inputs. It does not establish a Full speedup.

The runtime now avoids research-only diagnostics when no active family requires them, avoids re-evaluating identical grade inputs, uses bounded targeted recovery, caches source-bound anatomy catalog parsing, tracks advancing frame IDs in bounded state, and reuses the last decoded source image while building a research ZIP. Video jobs keep the model selection guard for the job and acquire the shared frame lock only while analyzing each selected frame. Full mode still performs segmentation, native feature work and richer serialization. The recorded totals leave residual time outside individual stages. Several displayed timings are nested and must not be added to compute the total.

Full mode is still expensive on CPU. The file's input FPS describes recording cadence. A hardware throughput and end-to-end p50/p95 study needs the real conveyor with its tracker, camera settings and model device.
