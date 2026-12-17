# Model and Head recall analysis

The active replay used Model 1 V4 and Model 2 `resnet50_maskrcnn_v3`. Model 1 V4 exposes Fish and Rejected. The two new rejections came from the native Head integrity path, as shown by `RJ_CONFIRMED_HEAD_ABSENCE`. These are software decisions on an unlabeled source. The five remaining Ungraded cases still carried missing or ambiguous required anatomy, with low support also present in one case.

The repository's earlier regional benchmark reports F1 near 0.774 for YOLO26, 0.632 for ResNet50, and 0.679 for EfficientNet under that benchmark's dataset and protocol. The checkpoint audit confirms compatible label maps and CPU inference. Those results cannot identify this photograph's Head recall or estimate Rejected recall across capture groups. The repair retains the selected checkpoint and its confidence thresholds. See the [existing checkpoint and model comparison audit](../global_system_qa_improvements/MODEL_CLASSIFICATION_AUDIT.md).

A per-specimen Head recall study needs verified Head coordinates, a separate physically absent label, capture groups, and visibility or occlusion categories. This provides a denominator for separating detector misses from real absence and association failures. The supplied image had no such independent annotations.
