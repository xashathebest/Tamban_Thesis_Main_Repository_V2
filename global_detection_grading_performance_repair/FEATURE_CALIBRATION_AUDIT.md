# Feature calibration audit

The configured weighted model uses 70% Model 2, 15% size, and 5% each for crack, color, and texture. A measurement needs the matching protocol, eligible source and ownership, and independently supported calibration before it receives a production contribution. Effective weights depend on the evidence available for each fish. With all four weighted families excluded, the applicable Model 2 and independent rejection paths remain available.

| Whole-fish family | Reference rows | Validation rows | 90% source-group bootstrap interval for Brier improvement | Recorded approval |
|---|---:|---:|---:|---|
| Size | 380 | 49 | −0.0823 to 0.0588 | Failed prior comparison and interval gate |
| Crack | 658 | 77 | −0.00031 to 0.0163 | Failed interval gate |
| Color | 664 | 76 | −0.0114 to 0.2335 | Failed interval gate |
| Texture | 660 | 77 | −0.0288 to 0.0795 | Failed interval gate |

These are the recorded statistics from the repository artifact. Each interval includes zero. Body-only color and texture artifacts have a different label and pixel scope. They do not approve whole-fish fusion. Any contribution from the experimental Body model is identified by its recorded decision mode. Its candidate evidence cannot turn an otherwise supported verdict into an abstention.

To reevaluate the 70/30 policy, collect independent acquisition groups with whole-fish grade, verified Head and Body state, and defect instance masks with severity. Color references need controlled or recorded illumination and verified yellowing across grades. Size references need reliable complete silhouettes and separate partial observations. Texture comparisons must account for crack overlap. The split needs paired Model 2 predictions on the same observations to test performance relative to the Model 2 baseline. See the [calibration artifact](../Thesis/sardinella-lemuru-ml/configs/supporting_feature_calibration.json).
