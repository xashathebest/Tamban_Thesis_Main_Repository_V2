# Confidence curves

Curves use the same test predictions and class-aware mask matching at IoU 0.50. Each point uses a different prediction confidence threshold. The precision-recall curve is a micro-average at these thresholds, not the COCO AP curve. Avoid choosing an operating threshold on the test set; tune on independent validation data.
