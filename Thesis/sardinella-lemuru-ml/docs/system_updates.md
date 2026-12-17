# TAMBAN system updates

## Grading and fish association

- The active Model 2 selection is EfficientNet Mask R-CNN V3 with an EfficientNetV2-S backbone. YOLO26 V3 Segmentation and ResNet-50 Mask R-CNN V3 use the same grading and feature policy through their shared part detection interface. Checkpoint identity and Model 2 part evidence remain visible in inspection records. [Model registry](../models/MODEL_REGISTRY.json) · [Active model](../configs/active_model.json)
- Each fish is graded from its assigned Head, Body, and optional Tail. Model 2 weights are 25% Head, 50% Body, and 25% Tail. A missing or unusable Tail gives Body two thirds and Head one third. The detector and part evidence cutoffs are 0.25. A normal weighted verdict needs support of at least 0.50 and a unique winner. [Grading configuration](../configs/grading_engine.yaml)
- Part association checks native silhouette ownership and preserves ambiguous assignments for review. Still-image recovery can recheck a missing region within its parent crop. Clipping or missing detections can lead to Ungraded. An independently confirmed absent Head can lead to Rejected. Model 1 direct rejection and independently established physical rejection retain their own provenance. [Association and recovery](../src/inference/instance_association.py) · [Physical rejection checks](../src/inference/anatomical_resolution.py)
- Size, color, crack, and texture have configured weights of 15%, 5%, 5%, and 5%, with Model 2 at 70%. Eligible measurements are weighted by reliability and normalized for the individual fish. Evidence includes measured values, exclusions, applied weights, actual contributions, and the grade obtained when a feature is removed. The configured reference distributions still need independent whole-fish calibration. [Feature settings](../configs/weighted_support.yaml) · [Fusion and counterfactuals](../src/inference/supporting_feature_fusion.py)

## Class C appearance

The provisional photo rule can promote a Model 2 Class B verdict to Class C. The fish must have eligible Head and Body evidence, reliable complete fish visibility, and a complete Body contour whose measured pixels belong to that fish. The measurements must come from the current image. Physical rejection and visibility checks take precedence. The rule applies to still-image uploads in assisted mode. The YAML flag can disable it.

| Measurement | Required value |
| --- | --- |
| Body brightness contrast | At least 0.26, measured as interior brightness V99 divided by diffuse Body V90, minus one |
| Yellow coverage | At least 38% of diffuse Body pixels |
| Diffuse Body warmth | At least 0.06, measured as the median of `(R − B) / (R + G + B)` over non-specular Body interior pixels |
| Diffuse exposure | Body V90 from 0.30 through 0.60 |

The inspection record retains Model 2’s original B verdict and scores. The appearance rule provides a separate Class C decision with the measurements, thresholds, and verdict reason. Its grade has a rule-based explanation and no numeric final support. Body shine is measured and exported alongside the other color metrics. Absolute shine remains unsuitable as a standalone B-to-C trigger on the studied captures. [Appearance code](../src/inference/class_c_appearance.py) · [Owned Body measurements](../src/inference/owned_color_profile.py) · [Settings](../configs/weighted_support.yaml)

### Appearance study

The screen used 1,190 B/C Body annotations from 229 mixed-grade native photos in the local unaugmented COCO archive, with 472 C annotations and 718 B annotations. Models did not supply the pixel masks for this screen. The archive can contain repeated specimens and auto-generated labels. This study measures which labeled Body regions pass an appearance threshold. The upload rule additionally requires a reliable, otherwise graded fish.

| Appearance criterion | C annotations flagged | B annotations flagged |
| --- | ---: | ---: |
| At least 7% absolute shine | 0 | 0 |
| Diffuse warmth at least 0.06 | 186 | 71 |
| Brightness contrast 0.26 and yellow coverage 38% | 40 | 9 |
| Brightness contrast 0.26, yellow coverage 38%, and diffuse warmth 0.06 | 27 | 4 |

The three-measurement rule flagged 2 of 7 C and 0 of 31 B annotations on seven mixed-grade validation and test photos. The native upload stress cases exercised the real mask and grading path. No eligible B-to-C promotion was observed in the three selected YOLO pilot replays. A controlled upload fixture with owned Body pixels verifies that the rule can return Class C through Quick Grade and Full Evidence when the thresholds pass. Field promotion accuracy remains unverified.

## Analyze Media and runtime

- Quick Grade and Full Evidence share grading inputs, mask selection, and deterministic video sampling. Both sample up to 90 video frames. Full Evidence adds masks, overlays, and supplementary measurements. Repeated photo inference can reuse matching Model 2 results when source pixels, checkpoint, and inference settings match. [Upload analysis](../src/api/image_analysis.py)
- Mask R-CNN decodes masks within the affected rectangles. Segmentation and crop recovery retain native ownership and reuse compatible contexts. Surface analysis limits per-candidate work to local regions while preserving the saved measurement protocol. [Model adapters](../src/inference/model_adapters.py) · [Surface analysis](../src/features/fish_surface.py)
- Runtime records separate model inference, grading, annotation, evidence preparation, and export work. The [performance replays](../../../global_detection_grading_performance_repair/END_TO_END_PERFORMANCE_PROFILE.md) describe earlier matched inputs and measurement boundaries. Local upload timings are separate from browser, network, and conveyor throughput.

## Downloads and research records

- Analyze Media keeps routine downloads together and moves dataset annotation into its own workspace. The standard grading CSV uses a fixed schema and records per-fish grade reasons, evidence, and timings. The technical CSV remains available for expanded fields. [CSV fields](../src/api/feature_export.py)
- Standard Research ZIP packages the saved decision evidence and original media when retained. Complete Research ZIP adds retained pixel-level artifacts. Shared evidence is stored by content hash. The dashboard uses a background job with progress, cancellation, and a streamed download. [Research export](../src/api/research_export.py) · [Background jobs](../src/api/research_jobs.py) · [Archive format and measurements](../../../global_detection_grading_performance_repair/RESEARCH_EXPORT_OPTIMIZATION.md)
- Upload observations retain source identity, image hashes, pipeline settings, and original AI decisions. Reviewed corrections and dataset roles remain separately traceable. Repeated identical observations can reuse the already-saved snapshot. [Learning and evidence storage](../src/api/learning_store.py) · [Split provenance](../src/api/research_provenance.py)

## Evaluation and current limits

| Check | Result |
| --- | --- |
| Part detection and segmentation on 150 images | YOLO26 V3 led part F1 at 77.4%. EfficientNetV2-S scored 67.9% and ResNet-50 scored 63.2%. |
| Harder part detection at confidence 0.25 | YOLO26 found 4 of 43 C bodies, EfficientNet found 2, and ResNet-50 found 0. |
| Whole-fish development replay on 100 annotation-derived references | EfficientNet assigned 37 correct grades and 13 incorrect grades. YOLO assigned 35 correct grades and 10 incorrect grades. Both had 33 unmatched references at parent-box IoU 0.50. |
| Weighted feature ablation on the same 17 photos | Features changed support on 18 EfficientNet detections and 14 YOLO detections. The final grades matched the model-plus-integrity baseline. |
| YOLO detector cutoff 0.25 versus 0.30 | Both gave the same 47 reference decisions across eight validation photos, including 15 correct grades. |

The whole-fish references use part-derived boxes. The evaluation still needs independently reviewed fish, verified specimen identities, representative A/B/C/Rejected coverage, and original camera images. Class C Body detection and correct parent association remain major bottlenecks. [150-image protocol](../../../V3_Three_Model_Comparison/README.md) · [Paired grader evaluation](../src/evaluation/evaluate_grading_calibration.py)

For a local replay, run the following from the application directory with a local research archive and its matching image data. The explicit model selection in the upload replay is local to the evaluation process.

```powershell
python -m src.evaluation.replay_upload_grading path/to/photo.jpg tmp/upload_replay.json --model-id yolo26_v3_seg --profiles quick full
python -m src.evaluation.evaluate_grading_calibration path/to/research.zip path/to/local_coco_dataset tmp/grading_replay.jsonl
python -m pytest tests/test_assisted_feature_grading.py tests/test_feature_exports.py tests/test_evaluate_grading_calibration.py tests/test_research_jobs.py -q
```
