# Thesis model analysis

Generated on December 1, 2026 (America/New_York), in a dedicated folder. Original checkpoints, datasets and production files were preserved.

Start with [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md), then [MODEL_COMPARISON_REPORT.md](MODEL_COMPARISON_REPORT.md). Consult [DATA_AVAILABILITY_REPORT.md](DATA_AVAILABILITY_REPORT.md) before using a number as an independent test result.

- [Figure index and interpretations](FIGURE_INDEX.md): 63 figure sets.
- [Chapter/defense figure copies](11_Thesis_Ready_Figures): numbered PNG/SVG, each with data CSV and caption.
- [Numerical workbook](10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx): figure data and core numerical tables; CSV copies are alongside it.
- [Requested-output coverage](10_Summary_Tables/requested_output_coverage.csv): transparent missing-evidence ledger.
- [Raw evidence](12_Raw_Evaluation_Data): predictions, truth membership, protocols, checkpoint metadata, dataset geometry/hash audits and source fingerprints. Large inventories and detector outputs stay in their CSV/JSON files; the workbook contains analysis tables and all figure data.
- [Scripts](13_Reproducible_Scripts): executable audit, existing-model inference, metric calculation, plotting, report and validation scripts. No placeholder training or invented data.

## Regenerate

Use an existing Python environment with `requirements-analysis.txt`. On this computer, the working interpreter is `C:/Users/User/AppData/Local/Python/pythoncore-3.14-64/python.exe`; the project's virtual environment currently has a blocked NumPy DLL.

From the repository root:

```powershell
& ./THESIS_MODEL_ANALYSIS/13_Reproducible_Scripts/run_analysis.ps1
```

The default audits source evidence and rebuilds figures/reports from the saved real predictions. To repeat inference with the existing checkpoints, use `-RunInference`; this executes all 996 Model 1 image/model predictions and all 147 Model 2 image/model predictions, plus warmups. No training is run. New timings will differ with hardware/load; metrics can differ slightly at numerical matching boundaries.

All requested section folders are present, from `01_Model_1_Comparison` through `13_Reproducible_Scripts`. Each section has a short README or concrete figure/table outputs. Missing experiments are documented, not represented by placeholder graphs. The full request is preserved as `12_Raw_Evaluation_Data/ANALYSIS_REQUEST.txt`.
