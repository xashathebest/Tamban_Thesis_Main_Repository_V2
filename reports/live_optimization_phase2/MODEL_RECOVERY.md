# Model identity and recovery

## Findings

The historical clues refer to two separate training runs. `verified_weights.json` records direct inspection of trusted local model objects after SHA-256 verification. The historical mask metrics agree with the registered **YOLO26s segmentation at 1024**. The 768 medium checkpoint is a box detector. No compatible YOLO26m segmentation checkpoint was verified.

| Role | File relative to the V2 app | Identity | SHA-256 |
|---|---|---|---|
| Whole-fish detector | `models/fish_detector/weights/model1_v4_best.pt` | YOLO26n Detect, Fish and Rejected, trained 640, runtime 768 | `4c2cdd158cc459e9052ec18305e14e4eedafacecb2bc9a82cc3d8a4e501f6648` |
| Historical medium | `models/yolov26/model2_tamban_yolo26m_partdet_r03_devbest.pt` | DetectionModel, Detect, 12 anatomical labels, 768, no mask prototypes | `f74cd336b6ba9274f3bbbad845f64d03d0d4cc78e79cf1c0392d0b07d1d53222` |
| Baseline and endurance | `models/model2_v3/YOLO26_Model2_V3.pt` | SegmentationModel, Segment26, scale s, mask prototypes, 11,444,396 parameters, 1024 | `f23802b869871043cefccbc1914fa21ea8135e5bf094d18fcef8307b15d70d3c` |
| Dashboard selection observed after restart | `models/model2_v3/efficientnet_maskrcnn_v3.pt` | EfficientNet Mask R-CNN V3, 1024 | `058d894a8f9d456903169d458ded68cc0b97596a64aaa4022ddf0fccebe318bc` |

Both 12-class YOLO part models order Body, Head, Tail within Grade A, Grade B, Grade C and Rejected. Having the same class names does not make their outputs interchangeable. The segmentation experiment uses the `tamban_mask_comparison_400_v3` dataset. The local `Model_2_Comparative_Analysis/12_Evaluation_Scripts/checkpoint_audit.json` associates YOLO26s with epoch 17, shared AP 0.569074319550492, run `8d5d2709-0ee3-48b8-937e-b844dc9dcb08` and fingerprint `60416454495fa306cc753c45f9ac8322d31eacdeccbce0971dbebb9880900dab`. Checkpoint epoch 16 is zero-based. The historical `YOLO26_Model2_V3_Analysis.zip` reports precision 81.50%, recall 73.00%, mAP50 80.80%, mAP50-95 58.20%, F1 77.02%. These are archived mask results. They cannot certify final fish grades.

## Search and recovery trail

`recover_models.py` inventoried 711 checkpoint paths and 81 distinct hashes across V2, Downloads including the original repo and Tamban_Training, Desktop, Documents, OneDrive, a consolidation backup and the local test-runs directory. `inventory_summary.json`, `checkpoint_inventory.csv`, `training_clues.csv` and `archives.csv` preserve scope and candidate details. Nine search errors and invalid 14-byte archives limit completeness. No mounted local Drive copy supplied a verified medium segmentation file. Unsynchronized remote storage was outside this local search. No unknown pickle was executed.

- The standalone r03 notebook and archived training arguments point to `/content/drive/MyDrive/Dried_Fish_Models/model2_r03_three_model_comparison/yolo26m_training/model2_tamban_yolo26m_partdet_r03`. This is the 768 detection run.
- For the mask metrics, inspect `/content/drive/MyDrive/Tamban_Training/tamban_mask_comparison_400_v3/models/yolo26_seg` and the native `models/yolo_native/weights` directory. A genuinely separate medium run would need its own mask head, provenance, training arguments and validation evidence.
- The service originally reported YOLO26s, then received a dashboard model selection request during testing. `served_before_operator_selection.json` and `served_runtime.json` show each verified runtime. Benchmark processes use isolated environment overrides. No weight, registry default, persisted operator selection or precision setting was changed by the benchmarks. Alternatives remain selectable. FP32 is retained. There is no validated FP16 equivalence claim.
