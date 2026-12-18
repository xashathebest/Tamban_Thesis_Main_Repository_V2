# Benchmark protocol and interpretation

The comparison uses the local FastAPI TestClient, the same original photo bytes, actual checkpoint hashes, FP32 on the RTX 2050 (4096 MiB), Python 3.14.6, Torch 2.11.0+cu128, OpenCV 5.0.0, one OpenCV thread and six Torch CPU threads. History and source retention used temporary stores. Original source and frontend came from Git archive of ceff90b48c017d5ae71323444b26b67342b35d9f with the same local models and configuration. The CPU-only Python 3.12 environment failed during scikit-learn collection because Windows blocked a compiled module. No packages or machine-wide settings were changed.

The benchmark fences CUDA at request boundaries. Model adapters retain their device timers. The nested stage profiler tracks host elapsed time. Inclusive time contains descendants, exclusive time removes instrumented child spans, and the frame's own exclusive time contains uninstrumented work. Sum only exclusive spans within one frame. Do not add frame totals repeated per fish, segmentation child times, or the legacy feature and grading counters to those spans. Model preprocessing and lazy initialization inside an adapter are included in the corresponding prediction, without a separate kernel trace. The first-call flag marks exposure to warm-up, not an isolated warm-up duration.

API time starts before posting bytes and ends after receiving the serialized response and synchronizing, excluding client JSON parsing, browser rendering and network transport. Frame time starts after decoding and lock wait. It covers annotation, JPEG and result preparation. Retention, serialization and other endpoint overhead are outside that frame timer. See [API timings](api_timing.csv) and [nested stages](stages.csv). Each run includes one first request, then three warm samples of each alternating mode. Warm non-extension requests may reuse Model 2 parts for the identical photo. They still execute Model 1, segmentation and grading. Extension time is additional to Quick. P95 uses linear interpolation and three samples give weak tail estimates. The first-request table has only one first call per path, so the listed percentiles there equal the observation.

CPU is process CPU divided by logical processor count. GPU utilization and memory are device-wide nvidia-smi samples approximately every 250 ms. Short bursts can be missed. Torch peak is maximum allocated memory after resetting its peak for each request. No throughput or GPU saturation claim follows from these short samples.

## Reproduction

Start in `Thesis/sardinella-lemuru-ml` with the matching CUDA interpreter. Keep the archives under Downloads. The scripts replace their own named audit outputs. Run measurements sequentially without concurrent tests. The root [archive reader](../01_baseline/archives.py) also accepts a directory argument. The ten-fish source is shared by the December 6 and December 12 archives.

```powershell
$py = "$HOME/AppData/Local/Python/bin/python.exe"
$audit = "../../research_audit"
$bench = "$audit/03_performance/benchmark.py"
& $py -B "$audit/01_baseline/archives.py"
& $py -B $bench baseline_replay --baseline --profiles quick full quick full quick full quick --exports recorded full
& $py -B "$audit/03_performance/run_verification.py"
& $py -B $bench zip_quick --profiles quick --exports summary recorded full
& $py -B $bench zip_full --profiles full --exports summary recorded full
$scene = "$HOME/Downloads/fish-research-dataset_20261212_130454.zip"
& $py -B $bench difficult_baseline --source $scene --baseline --profiles quick
& $py -B $bench difficult --source $scene --profiles quick full
$clip = "results/tamban_inference/20260919_032226/camera_annotated.mp4"
& $py -B $bench camera_before --baseline --clip $clip --profiles quick full
& $py -B $bench camera_after --clip $clip --profiles quick full
& $py -B $bench static_before --baseline --static-video --profiles quick full
& $py -B $bench static_after --static-video --profiles quick full
& $py -B "$audit/04_feature_contributions/replay_policy.py"
& $py -B "$audit/05_geometry_and_masks/pixel_check.py"
& $py -B "$audit/05_geometry_and_masks/geometry_parity.py"
& $py -B "$audit/06_grading_validation/validate.py"
& $py -B "$audit/08_regression_tests/check_replays.py"
node "$audit/08_regression_tests/ui_contract.js"
& $py -B tests/run_model_free_isolated.py
& $py -B "$audit/09_before_after/summarize.py"
```

The comparison uses baseline_replay, after and standalone for latency, and baseline_replay, zip_quick and zip_full for final ZIPs. The earlier before, trace, core and extension checks are development runs. Do not pool their timings or early exports without retained source media into the comparison. The standalone Full and Quick runs have opposite first modes. No cold original Full run was available.
