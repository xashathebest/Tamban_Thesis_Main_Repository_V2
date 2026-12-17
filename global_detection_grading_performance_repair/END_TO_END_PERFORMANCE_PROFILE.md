# End-to-end performance profile

The supplied report measured 358.223 seconds to the browser result. On the local CPU, the repaired upload took 28.749 seconds on the first Quick Grade run, 40.938 seconds in Full Evidence, and 22.784 seconds on the repeated Quick Grade request. The source SHA-256 matches the archived image. The local figures include request and response handling through FastAPI TestClient. They exclude network and browser rendering. The supplied historical time has different measurement boundaries and a different execution environment.

| Local upload | HTTP wall seconds | Response MiB | JSON parse seconds | Research retention seconds |
|---|---:|---:|---:|---:|
| Quick Grade, first request | 28.749 | 18.45 | 0.407 | 2.318 |
| Full Evidence, warmed models | 40.938 | 31.48 | 0.463 | 2.758 |
| Quick Grade, repeated request | 22.784 | 18.45 | 0.255 | 0.135 |

The local run loaded Model 1 V4 and ResNet50 Mask R-CNN V3 on CPU, with six PyTorch threads and one OpenCV thread. Explicit loading of these two models took 0.256 seconds in the test process. SAM initialization occurs during analysis. Standard and complete ZIP preparation took 2.455 and 6.188 seconds through the synchronous HTTP compatibility path using the same saved Full Evidence results.

The earlier local profile of the same photo found 41.9 seconds under `cProfile` in the old Full Evidence analyzer. Four Model 2 adapter calls consumed 16.2 seconds cumulatively, grading per fish consumed 16.7 seconds cumulatively, and debug part serialization alone took 2.1 seconds. The repaired replay records 9.2 to 10.3 seconds for targeted crop retries. Grading, association, and any content-dependent recovery still dominate Quick Grade. Repeated upload retention avoids reconstructing an existing immutable observation.

The historical timings, local timing scopes, and Python profile should be read independently. The profile's inner calls overlap. The `exclusive_wall_ms` record groups nonoverlapping work within the frame analyzer. Live conveyor throughput, peak RAM, VRAM, browser transfer, and browser rendering were not measured in this replay. See the [raw timing record](photo_replay.json).

## Additional input checks

The first 3840 × 2160 replay matched all ten verdicts across profiles, with six Class A and four Ungraded in each. Quick Grade took 31.808 seconds. Full Evidence took 154.138 seconds, including 92.486 seconds in supplementary native surface analysis and 21.307 seconds preparing result evidence. The larger full run and concurrent local checks contribute to runtime variation. The scope counters identify the dominant work within that run. See the [4K replay](photo_4k_replay.json).

The surface optimization scans each skeleton in its own component bounds, reuses the distance map, and limits each dilation to the area it can affect. Three synthetic fixtures produced identical candidate records and masks before and after optimization. These check measurement preservation, while labeled field data is needed for defect accuracy. See the [surface equivalence results](surface_equivalence.json).

A rerun of the 4K Full Evidence case after this optimization took 104.617 seconds, with 43.502 seconds spent on the supplementary surface stage. Its ten per-fish verdicts, support values, and reason codes matched the earlier Quick Grade run. Local system load differed between the 4K runs. See the [optimized 4K run](photo_4k_surface_optimized_replay.json).

An archived four-frame camera excerpt exercised the no-detection path. A positive two-frame video derived from the ten-fish photo exercised the real video worker, codec, and track selection, with identical grading and selected evidence frames in both profiles. Neither run measures conveyor throughput. See the [camera excerpt](video_replay.json) and [positive video replay](video_positive_replay.json).

A local photograph with one detected fish also produced the same verdict and reason in both modes. The CPU frame analyzer took 5.953 seconds in Quick Grade and 6.545 seconds in Full Evidence. See the [single-fish replay](single_fish_replay.json).
