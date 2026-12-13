# Model 2 comparative analysis

Start with `Model_2_Analysis_Report.md`, `Model_2_Comparison.xlsx`, and the graphs in the numbered folders. Each graph is provided as a 300-DPI PNG and SVG. The confusion matrix uses actual rows and predicted columns, class-agnostic one-to-one mask matching at 0.50 IoU, confidence 0.25, and an undefined true-negative background cell. The test split is provisional, not established independent.

Predictions are saved as original-resolution COCO RLE in `11_Raw_CSV_Data`. The exact checkpoint and split audits, CPU-only inference, analysis and visualization scripts are in `12_Evaluation_Scripts`. Re-run with Python 3.14, PyTorch, Torchvision, Ultralytics 8.4.223, pycocotools, OpenCV, pandas, matplotlib and openpyxl. `run_all.py` performs inference without training, followed by `analyze.py`, `visualize_examples.py`, `write_report.py`, and `verify.py`. The original weights and datasets are never overwritten.
