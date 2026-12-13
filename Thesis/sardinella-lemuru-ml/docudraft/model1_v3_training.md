# CODEX PROMPT: Reuse Existing YOLO26s Model Weights and NDJSON Annotations for Model 1

## PROJECT CONTEXT

I am developing an automated dried tamban (Sardinella lemuru) fish inspection and grading system using computer vision and machine learning.

The system contains two primary models:

- **Model 1:** Detects whole dried fish using bounding boxes.
- **Model 2:** Detects individual fish parts (Head, Body, Tail) and provides evidence for quality grading.

The full system uses detection, part association, tracking, grading, and reporting to classify fish as Class A, Class B, Class C, or Rejected.

Currently, I already have a trained Model 1 checkpoint and an annotated dataset.

**Existing files:**

- `model1_v2_yolo26s_best.pt` — previously trained YOLO26s object detection checkpoint.
- `annotate.ndjson` — exported Ultralytics object detection annotations.

**IMPORTANT: I do not want to start training or annotation from zero.**

My primary objective is to retain all the knowledge learned by the previous Model 1 checkpoint and reuse all existing annotations for additional fine-tuning.

Do not recreate the dataset manually, discard existing annotations, initialize a fresh model, or unnecessarily retrain the entire system.

## 1. Inspect the Existing Project First

Before implementing anything:

1. Inspect the complete repository structure.
2. Find the existing Model 1 weights and training configuration.
3. Locate the `annotate.ndjson` file.
4. Identify existing training, validation, dataset-processing, and inference scripts.
5. Determine the installed Ultralytics and PyTorch versions.
6. Identify how Model 1 is currently loaded by the application.
7. Check whether the project already has training utilities that can be reused.

Do not create duplicate scripts if the project already has suitable implementations.

Preserve compatibility with the existing application, Model 2, grading engine, tracking pipeline, database, exports, and UI.

## 2. Verify Existing Model Weights

Load the file:

`model1_v2_yolo26s_best.pt`

Perform a compatibility inspection.

Check:

- Whether the file is a valid Ultralytics checkpoint.
- Whether the architecture is YOLO26s.
- Whether its task is object detection.
- The existing class names and class IDs.
- The input image size used during training, if available.
- The saved training metadata, if available.
- Compatibility with the installed Ultralytics version.
- Whether the checkpoint can perform inference successfully.

The annotation dataset contains one class:

`0: Fish`

Verify that the checkpoint has a compatible class definition.

Do not silently reset, replace, or reinitialize the model's learned weights.

If the class mapping or architecture is incompatible, explain the issue and stop before training.

If there is an existing `last.pt` file, determine whether it can resume the original interrupted training session. Otherwise, use `best.pt` to initialize a new fine-tuning session.

**A new fine-tuning run initialized from best.pt is the preferred method. Do not confuse it with resuming optimizer and scheduler state from last.pt.**

## 3. Inspect and Reuse annotate.ndjson

The provided NDJSON contains the following dataset information:

- Task: Object detection
- Dataset name: annotate
- Number of images: 2,271
- Number of bounding boxes: 12,488
- Class count: 1
- Class name: Fish
- Class ID: 0
- Image dimensions: 3840 × 2160
- Existing split: train

The file includes a dataset metadata record followed by individual image records.

Each image record contains the filename, image URL, dimensions, dataset split, and normalized YOLO bounding boxes.

**Your responsibility is to reuse every valid existing annotation without asking me to manually relabel the images.**

Implement a dataset inspection and validation utility that:

1. Reads the complete NDJSON file.
2. Validates the JSON structure and records.
3. Checks bounding-box coordinates, dimensions, and class IDs.
4. Detects duplicate or missing image references.
5. Reports corrupted or invalid records without silently deleting annotations.
6. Verifies whether the original images are accessible.
7. Preserves the exact class mapping.
8. Produces a dataset validation report.

Do not treat NDJSON as an image archive. The annotation file references the original image files but does not contain their pixel data.

## 4. Recover and Preserve the Original Images

Investigate the dataset's image sources.

The exported NDJSON contains Ultralytics-hosted image URLs.

Implement support for loading the original images through supported Ultralytics NDJSON dataset handling or from existing local image directories.

Prioritize using the official Ultralytics dataset-loading functionality.

If the installed version supports direct NDJSON training, use it rather than adding unnecessary custom conversion.

If the environment requires conversion, implement a reproducible conversion procedure that produces standard YOLO image and label directories.

Requirements:

- Preserve original image filenames where possible.
- Preserve all valid bounding boxes.
- Preserve original coordinate values and class IDs.
- Ensure each image has its corresponding annotation file.
- Support local image caching.
- Detect missing or inaccessible image URLs.
- Do not download duplicate images unnecessarily.
- Do not silently skip failed downloads.
- Do not expose signed URLs or access credentials in logs or public Git commits.

If the image URLs have expired, report the issue and support refreshing the dataset export or using locally downloaded images.

Do not generate synthetic images or substitute unrelated fish photographs for missing source images.

## 5. Prepare Training and Validation Data

Currently, all 2,271 images in the NDJSON are assigned to the training split.

Before training, inspect whether the repository already has a legitimate validation dataset.

If a validation split does not exist, implement a reproducible dataset split with a configurable random seed.

Prefer a group-aware split when images come from related capture sessions, videos, or nearly identical scenes, to reduce data leakage.

Suggested internal split:

- Training: 85%
- Validation: 15%

However, this is only a fallback.

**Important:** Because the existing Model 1 checkpoint may already have seen some or all of these images, creating a new validation subset does not automatically make it an independent evaluation dataset.

Record this limitation clearly.

If truly unseen validation images are available, use those instead.

Never describe validation on images previously seen during model training as independent generalization performance.

Make the split reproducible and preserve the original NDJSON unchanged.

## 6. Implement Fine-Tuning Instead of Training From Scratch

This is the most important requirement.

Use the existing checkpoint:

`model1_v2_yolo26s_best.pt`

Load its trained parameters using Ultralytics.

Conceptual implementation:

```python
from ultralytics import YOLO

model = YOLO("model1_v2_yolo26s_best.pt")

results = model.train(
    data="path/to/validated_dataset",
    epochs=30,
    imgsz=768,
    project="runs/model1",
    name="model1_v3_finetuned",
    resume=False
)
```

This is only a reference implementation. Adapt the parameters after examining the original model, current training configuration, dataset, and available hardware.

Requirements:

1. Initialize training from the existing weights.
2. Retain compatible learned parameters.
3. Use a conservative learning rate appropriate for fine-tuning.
4. Preserve the whole-fish detection task.
5. Keep the Fish class mapping consistent.
6. Avoid unintentionally replacing the checkpoint with an untrained model.
7. Use the original image size if appropriate and supported by available hardware.
8. Enable checkpoint saving, training logs, and validation.
9. Record effective training hyperparameters.
10. Allow fine-tuning to be restarted safely if interrupted.

Suggested initial fine-tuning experiment:

- Epochs: 15–30
- Image size: 768, subject to original training configuration and GPU memory
- Optimizer: AdamW, if appropriate
- Learning rate: conservative, selected after reviewing original settings
- Batch size: determined from available memory
- Early stopping: enabled

Do not assume these settings are optimal.

Determine the available CUDA GPU, VRAM, CPU, and RAM before selecting training parameters.

The application must not trigger training automatically when it starts.

Training should be an explicit command or action.

## 7. Preserve the Original Model

Do not overwrite:

`model1_v2_yolo26s_best.pt`

Save fine-tuned weights separately, preferably as:

`model1_v3_finetuned_best.pt`

Keep separate directories for training logs, validation reports, predictions, and model checkpoints.

The original model must remain available for comparison and rollback.

Do not automatically replace the production model with the fine-tuned checkpoint.

Only promote the new checkpoint after successful compatibility testing and evaluation.

## 8. Compare Original and Fine-Tuned Models

Implement a reproducible comparison utility.

Evaluate the original and fine-tuned models using the same evaluation images and preprocessing settings.

Compare:

- Precision
- Recall
- F1-score
- mAP@50
- mAP@50:95
- False-positive detections
- Missed fish
- Inference time
- Confidence-score distribution

Generate side-by-side prediction images showing the outputs of both models.

Focus on real problems from the dried tamban conveyor inspection system:

- Missing fish detections
- Overlapping fish
- Multiple fish in one frame
- Dark or wet backgrounds
- False detections on non-fish objects
- Partially visible fish
- Differences in lighting and camera exposure

If the fine-tuned model performs worse, do not automatically promote it.

Clearly report the evaluation dataset's independence limitations.

## 9. Maintain Compatibility With the Existing Thesis System

Ensure the new Model 1 remains compatible with:

- Existing Model 1 inference interfaces
- Model 2 part detection
- Whole-fish to part association
- Fish tracking
- Grading engine
- Camera and conveyor processing
- Analyze Image functionality
- Detection visualization
- Session counting
- CSV and Excel export

Do not modify Model 2's trained weights or label definitions.

Do not change the A/B/C/Rejected grading rules unless a verified interface incompatibility requires a minimal correction.

Model 1 should continue detecting whole fish only.

It must not suddenly be configured to detect Head, Body, Tail, cracks, yellowing, or grades without corresponding trained classes and evidence.

If the application already supports model switching, make the new Model 1 checkpoint discoverable through the existing selection mechanism.

Keep the original model available.

Do not make the fine-tuned model the default until validation is complete.

## 10. Implement Safe, User-Friendly Training Utilities

Create or reuse command-line tools to:

- Inspect an existing checkpoint
- Inspect NDJSON annotations
- Check image availability
- Prepare or verify dataset splits
- Validate the dataset
- Start fine-tuning
- Resume an interrupted run, where supported
- Compare model versions
- Export training reports

Use clear error messages.

If inputs are missing, print the exact file or directory that is required.

Do not silently download multi-gigabyte datasets or launch expensive training merely to validate a configuration.

Support a dry-run mode that checks readiness without beginning training.

Include a simple README explaining exactly how I can continue training from my existing files in VS Code on Windows.

## 11. Testing and Quality Assurance

Before declaring success, verify:

- The original model loads correctly.
- The NDJSON is parsed accurately.
- The annotation count remains intact unless invalid entries are reported.
- The class mapping is correct.
- The image sources are available.
- The training split is valid.
- The checkpoint weights are actually loaded for fine-tuning.
- The fine-tuned checkpoint is saved to a new location.
- The original checkpoint remains unchanged.
- New and old Model 1 checkpoints both work with the application.
- Model 2 and the grading pipeline are unaffected.
- Existing regression tests still pass.

Add focused automated tests where appropriate.

Never claim that fine-tuning improved accuracy without actual validation results.

## 12. Execution Instructions

Follow this implementation order:

**Phase 1 — Inspection**

Inspect the repository, checkpoint, and dataset. Identify compatibility concerns and missing resources.

**Phase 2 — Dataset validation**

Validate the NDJSON, original image availability, class mapping, and train/validation split.

**Phase 3 — Fine-tuning implementation**

Implement a reusable training workflow initialized from the existing Model 1 weights.

**Phase 4 — Verification**

Run lightweight compatibility tests and a small inference or training smoke test when possible.

**Phase 5 — Full fine-tuning**

Provide an explicit command to start training. Execute full training only when the required images, compatible dependencies, and compute environment are available and the training command is intentionally invoked.

**Phase 6 — Evaluation and application integration**

Compare checkpoints, confirm application compatibility, and retain rollback support.

## 13. Final Deliverables

When finished, report:

1. Files inspected and files changed.
2. Whether the existing checkpoint is compatible.
3. Number of annotations successfully preserved.
4. Number of source images available.
5. Training and validation split details.
6. Whether fine-tuning is ready, started, completed, or blocked.
7. Exact commands for future fine-tuning.
8. Locations of the original and new checkpoints.
9. Model comparison metrics, if evaluation was executed.
10. Remaining limitations and recommended next steps.

Distinguish between implemented code, successful tests, and actual completed model training.

## NON-NEGOTIABLE REQUIREMENTS

- DO NOT train a new YOLO model from random initialization.
- DO NOT erase or overwrite existing Model 1 weights.
- DO NOT discard or redo existing annotations.
- DO NOT assume the NDJSON contains the images.
- DO NOT silently change class mappings.
- DO NOT alter Model 2 or grading behavior unnecessarily.
- DO NOT claim unbiased validation results using previously seen images.
- DO NOT automatically deploy an unvalidated checkpoint.
- DO NOT invent model performance metrics.
- REUSE existing project infrastructure whenever possible.
- PRESERVE compatibility with the complete thesis application.

**FINAL OBJECTIVE**

Build a reliable and reproducible fine-tuning workflow that uses `model1_v2_yolo26s_best.pt` as the trained starting point and `annotate.ndjson` as the existing annotation source.

I want to improve my current whole-fish detector without losing previous training progress, manually annotating thousands of fish again, or disrupting the existing dried tamban inspection system.

Inspect the actual files, implement the necessary changes, and verify that everything works together.
