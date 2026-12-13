Figure 29. Mean CPU FP32 adapter wall time after three warmups, one traversal per model; four PyTorch threads.

Interpretation: Timing includes preprocessing, model forward and box conversion, and excludes decoding, load, grading, tracking and UI. It cannot be labeled end-to-end conveyor FPS.

Evidence scope: development evidence.

Sources:
- `THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_protocol.json`
- `THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model2_results.json`
