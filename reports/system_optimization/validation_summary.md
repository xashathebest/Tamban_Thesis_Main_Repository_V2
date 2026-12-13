# Validation summary

## What was verified

- The native archived image was matched one-to-one by parent geometry using the original Model 1 V4 and YOLO26 V3 segmentation checkpoints. All six scoring configurations preserved the same coverage. Fish 5 had Class C support rise from 0.254 to about 0.288, below the 0.50 gate.
- Unit and integration tests exercise experimental support and grade changes, current-frame polygon ownership, loss of a previously ambiguous Head, true anatomical rejection without a score, stale frame and duplicate-pixel gates, clipping, count locking, Model 2 retries, and previous-grade preservation. They also cover late Model 1 direct rejection and manual review separation.
- The final model-free suite recorded 2,781 main tests passing, 12 skipped, and 137 passing subtests. Three Drive OAuth tests failed because this Windows execution account could not use DPAPI protected storage. The machine-readable results identify all three cases.
- Two additional validation-source images from different acquisition families ran through CPU fallback and produced bounded structured outputs. Their training independence is unknown, and they were used as execution checks without consulting their grades.

| Scenario coverage | Example automated suites |
|---|---|
| Rotated, curved, wide, partially visible, and clipped geometry | `test_fish_geometry.py`, `test_body_feature_measurements.py`, `test_whole_fish_measurements.py` |
| Close, overlapping, or contaminated fish and missing or optional anatomy | `test_crowded_segmentation.py`, `test_crowded_head_integrity_pipeline.py`, `test_whole_fish_strategy.py` |
| Low support, yellowing, crack candidates, texture, and missing features | `test_experimental_supporting_features.py`, `test_supporting_feature_fusion.py`, `test_damage_reliability.py` |
| Rejection locking, crossings, occlusion, transient candidates, and tracker continuity | `test_system_optimization.py`, `test_model1_direct_rejection.py`, `test_candidate_verification.py`, `test_bytetrack_detection_evidence.py` |
| Model failures, CUDA decoder fallback, durable review, and export consistency | `test_runtime_diagnostics.py`, `test_mobilesam_service_regression.py`, `test_history_performance_qa.py`, `test_research_export.py` |

## Measurement scope

| Measure | Before / control | Updated |
|---|---:|---:|
| Native upload wall time under cProfile | 45.83 s | 43.77 s |
| Supporting fusion in that upload | 2,980 ms | 34 ms |
| Fish-bearing realtime playback | 0.48 published FPS | 3.37 published FPS |
| Realtime queue replacements | 177 / 180 | 159 / 180 |
| Realtime p95 capture to JPEG while loaded | 5,064 ms | 423 ms |
| Realtime Torch peak allocator reserved while loaded | 314 MiB | 374 MiB |

The profiled uploads and paced motion runs were separate runs on this workstation. The result describes observed throughput and latency of these runs. Stage durations include overlapping work. Short-run p95 values, especially those from three frames, have limited precision.

The performance CSV also reports archive image decoding, SQLite writes and reads, JSON serialization, and research ZIP generation from a disposable database. Those timings cover backend work and exclude browser rendering and network delivery.

Independent ground truth is insufficient for final grading accuracy, confusion matrices, precision, recall, F1, balanced accuracy, rejection sensitivity, or false-positive rates. Anatomical mAP, association accuracy, mask IoU/Dice, physical counting accuracy, ID-switch rates, and conveyor throughput are also unavailable. The diagnostic graphs show observed counts and support rather than substituting them for those metrics.

## Reproducibility

Run these commands from the application directory using the same checkpoint files and archive. The `--output` paths are examples for the derived evidence.

```powershell
python -m cProfile -o native.prof -m src.evaluation.replay_supporting_features PATH_TO_ARCHIVE --device cuda:0 --output native.json
python -m src.evaluation.system_optimization_replay PATH_TO_ARCHIVE --source-kind synthetic_motion --start 0 --frames 180 --fps 30 --device cuda:0 --output loaded.json
python -B tests/run_model_free_isolated.py
```

The full evidence JSON includes the exact source hashes, per-fish scores, stage timings, and playback settings used here. The stored before run was collected before the optimization changes. The original zipped image, stored review data, and trained checkpoint weights were preserved.
