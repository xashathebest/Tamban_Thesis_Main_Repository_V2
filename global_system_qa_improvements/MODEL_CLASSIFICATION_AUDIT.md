# Model classification audit

## Model 1

| Registry model | Native labels | Supported production capability |
|---|---|---|
| `fish_parent_detector` (V4) | Fish, Rejected | Parent fish plus dedicated Rejected route |
| `fish_parent_detector_v3` | Fish | Parent fish feeding Model 2 |
| `fish_parent_detector_v2` | Fish | Parent fish feeding Model 2 |
| `fish_parent_detector_v1` | item | The existing one-class adapter maps item to Fish |

The published repository comparison reports pooled whole-fish detection F1 of 0.149, 0.714, 0.776 and 0.822 for V1 to V4 respectively. These detection scores do not measure Rejected recall. The replay used V4 and validated its checkpoint fingerprint. [Archived comparison](../Model_1_Four_Version_Comparison/comparison.csv)

## Model 2

The supported YOLO alternatives are `yolo26m_partdet`, `last_pt`, `yolo26n_seg_exp4` and `yolo26_v3_seg`. The supported torchvision alternatives are `fasterrcnn_r50fpn_v2`, `resnet50_maskrcnn_v3` and `efficientnet_maskrcnn_v3`. The registry marks `effnetv2m_retinanet` incompatible with grading. Each registered Model 2 label set defines 12 regional classes from four grades crossed with Body, Head and Tail. The adapters map native labels before shared association and grading. [Registry](../Thesis/sardinella-lemuru-ml/models/MODEL_REGISTRY.json)

All 11 available checkpoints loaded and completed a CPU inference call on one unlabeled local image. Their SHA-256 values matched the registry. V1 exposed the native class name `item`. The registry now records that name and the existing runtime keeps its Fish interpretation. All seven available Model 2 native class maps matched their declarations. [Checkpoint smoke audit](checkpoint_runtime_audit.json)

ResNet50 Mask R-CNN V3 was the active local choice during the before/after replay. The archived V3 comparison reports regional F1 approximately 0.774 for YOLO26, 0.632 for ResNet50 and 0.679 for EfficientNet. Its labels support regional evaluation. They cannot certify whole-fish acceptance or justify changing the active model. [V3 regional comparison](../V3_Three_Model_Comparison/11_Raw_CSV_Data/overall_metrics.csv)

The critical annotation distinction is independent region scope. A confidently clean Body cannot label a physically headless fish Class A. Whole-fish performance requires a separately verified decision per physical specimen. Existing results cannot isolate training error from mixed visibility, source conditions and association failure. No checkpoint was retrained or switched for this audit.
