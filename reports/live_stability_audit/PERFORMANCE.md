# Measured pipeline performance

Tests ran on this laptop with the RTX 2050 and CUDA in FP32. These are local engineering measurements. Camera read/decode in the replay uses a local file, and stream delivery was observed in-process. The test did not measure USB driver or Wi-Fi latency.

## Matched synchronous samples

Each configuration saw the same 72 samples, 24 per local recording at 640 by 360. Times are milliseconds per processed frame. Model input sizes are independent of capture size. The first row is the original deployment configuration. The others use ByteTrack. Workload and caching differ across runs, including competing profiling on the initial baseline. These are full-pipeline samples with the quality step executed inline. They do not rank classification accuracy.

| Quality model | Input | Mean | p50 | p95 | Max |
|---|---:|---:|---:|---:|---:|
| EfficientNet Mask R-CNN before | 1024 | 1016.56 | 418.09 | 4147.58 | 12798.80 |
| EfficientNet Mask R-CNN after | 1024 | 542.47 | 267.02 | 2862.96 | 3894.61 |
| ResNet50 Mask R-CNN after | 1024 | 531.11 | 259.88 | 3297.40 | 4120.84 |
| YOLO26s V3 segmentation after | 1024 | 386.40 | 70.75 | 2131.77 | 3645.50 |
| YOLO26m parts, boxes only | 768 | 169.56 | 62.96 | 1066.18 | 1605.23 |

[Raw comparison](comparison.csv) includes snapshot sizes. The internal state serialized for each frame averaged 6,077,089 bytes before and 37,333 bytes in the compact YOLO run. It is a separately collected state projection. The actual HTTP status response includes other fields. The snapshot JSON mean declined from 135.76 ms to 0.73 ms. Event processing averaged 167.99 ms before and 1.31 ms in the YOLO run. The [CPU profile](test_results/cpu_profile.txt) identifies recursive copying, native segmentation preparation and parent surface work as major contributors beyond the two neural inference calls.

## Paced live path

The [65-second replay](paced.json) completed 821 model frames at 12.63 FPS and observed 1,881 distinct raw preview updates at 28.94 FPS. Source capture delivered 1,910 frames. The one-slot buffer replaced 1,087 and one frame was in flight. Capture to publication averaged 84.89 ms, p50 71.65, p95 169.77, max 3,872.64. This includes a startup stall. There were 34 asynchronous Model 2 jobs. The competing 60-second trial achieved only 9.35 processing FPS and 24.87 preview FPS. Throughput varies with load.

A full-frame quality batch in the 65-second run averaged 1,515.62 ms with p50 182.44 and p95 4,633.29. Model 2 inference itself averaged 95.45 ms. A batch may measure multiple fish, associate every neighbor, evaluate exclusive native masks and run surface analysis. Dense or difficult views can still defer the next observation for seconds. The detector can continue counting during this time. A missed sampling opportunity remains possible even when the preview looks smooth. The [whole-run throughput](throughput.csv), [stage distributions](latency.csv) and [bounded telemetry](gpu_soak.json) record the longer trial. The [QA notes](QA.md) specify each denominator.

Five stopped-state Chrome handler timings dropped from an exploratory mean of 41.64 ms under contention to 0.56 ms in the verified trial after unchanged rendering was reduced. These measurements exclude browser paint. The final Chrome smoke run checks control bounds, normal/fullscreen preview and horizontal overflow at 1440, 390 and 360 CSS pixels wide. [Test details](test_results/chrome.txt) and [profile](test_results/chrome_profile.txt).

## Windows resource incident

The previous audit server, PID 3076, had no camera, clients or undrained events before its requested shutdown. Uvicorn reported application shutdown complete and closed its listener. The interpreter remained in teardown at about 12,809 MiB of private memory while Windows reported 99.9% system memory use. After rechecking the exact PID, creation time, command, working directory, children and absence of SQLite handles, I ended that residual process. No active inspection was terminated.

The annotation reference preparer can load every cached feature record and decode examples on a cold cache. This is one plausible source of pressure. The captured process information does not establish which allocations accounted for the peak. With `FISH_PAUSE_ANNOTATION_AUTOTRAIN=1` the service avoids starting the eager reference build and automated schedules. On-demand reference access and normal workflows remain available. [Short post-restart samples](backend_memory.csv) are insufficient to establish that multi-hour process growth is resolved. GPU replay working set also changes with OS paging. The trial did not establish a VRAM leak or prove an original USB disconnection cause.

