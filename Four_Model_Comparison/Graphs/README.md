# Model-pair graphs

Open [YOLO vs YOLO](yolo_vs_yolo.svg) and [R-CNN vs R-CNN](rcnn_vs_rcnn.svg). Each panel uses the metrics recorded for that checkpoint on its own test set. Higher scores are better within a metric, but the panels **cannot establish a winner**: the V3 tests contain 150 images and use pooled class-aware counts, while the r03 tests contain 17 images and report macro scores. Box AP was also calculated by separate protocols. The test cohorts and prediction tasks differ, and training exposure has not been ruled out.

R-CNN V3 is Mask R-CNN; r03 is Faster R-CNN. Neither graph measures fish-level Ungraded. More directly comparable measurements require evaluating each pair on the same data with the same matching and aggregation, then running the fish-level grading pipeline. Source values and further limitations are in [the comparison report](../README.md).
