# Continue Model 1 from v2

Deployment update (November 24, 2026): the completed deduplicated v3 checkpoint was copied to `models/fish_detector/weights/model1_v3_finetuned_best.pt` and activated separately at the user's request. See [the v2/v3 comparison](../models/fish_detector/MODEL1_V2_V3_COMPARISON.md) for results, saved prediction images, limitations, and rollback instructions. The training/comparison workflow below still does not promote models automatically.

Open `Model1_Retraining.ipynb` and run only the section **MODEL 1 RETRAINING BENCHMARK WITH NEW IMGS 2.2k**. The explicit start cell launches a persistent workflow that recovers every original image, validates all pixels/labels, then starts fine-tuning and comparison. Native ML operations use the existing project `.venv`. Re-run the progress cell to read the PID, current phase and logs. Keep the laptop awake during recovery and training.

The starting checkpoint is `../models/fish_detector/weights/model1_v2_yolo26s_best.pt`. The original `annotate.ndjson` and all source images stay unchanged. Following the requested duplicate removal, `configs/model1_v3_exclusions.json` excludes 13 extra frames and their 85 boxes, retaining one representative per detected group. The active dataset has **2,258 images and 12,403 boxes**: **1,926 train images / 9,902 boxes** and **332 validation images / 2,501 boxes**. Capture-date assignments and seed 42 are preserved. Retained coordinates stay unchanged.

The original run was stopped and its saved `best.pt`/`last.pt` remain in the original run directory. The dataset changed, so the cleaned run intentionally starts from the original trained v2 checkpoint with a fresh optimizer; it does not resume the superseded run's optimizer state. The active profile in `notebooks/Tamban_Model1_Retrain/model1_v3/active_dataset.json` selects the cleaned output directory automatically. The versioned exclusion manifest also applies by default when using the original annotation export, even if that local profile is absent.

Run terminal commands from `Thesis/sardinella-lemuru-ml` in Windows PowerShell:

```powershell
# Readiness only: no image download or training.
& '.venv/Scripts/python.exe' -m src.training.finetune_model1 preflight --dry-run

# Audit annotations and check every remote reference using HTTP headers.
& '.venv/Scripts/python.exe' -m src.training.finetune_model1 audit --check-urls

# Explicitly recover original images, about 2.7 GB if not cached.
& '.venv/Scripts/python.exe' -m src.training.finetune_model1 prepare --allow-download --download-backend urllib

# Explicitly start a NEW fine-tune from v2, with automatic comparison on completion.
& '.venv/Scripts/python.exe' -u -m src.training.finetune_model1 train --epochs 30 --batch 1 --compare-after

# Resume an INTERRUPTED v3 run with its optimizer/scheduler state.
& '.venv/Scripts/python.exe' -u -m src.training.finetune_model1 train --resume 'notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/runs/<run>/weights/last.pt' --compare-after
```

The notebook launches the complete pipeline with the `workflow` action. The equivalent command for this machine, including recovery, is:

```powershell
& 'C:/Users/User/AppData/Local/Python/bin/python.exe' -u -m src.training.finetune_model1 workflow --training-python '.venv/Scripts/python.exe' --allow-download --download-backend urllib --epochs 30 --batch 1 --compare-after
```

Do not start a second preparation or training command while the notebook worker is active. New fine-tuning uses `resume=False`, 768 px, batch 1, AdamW at `0.0001`, early stopping after 10 epochs without improvement, checkpoint saving and validation. The original run used 768 px and AdamW at `0.001`. No package upgrade is necessary. Use the project interpreter for native ML: this machine's system Python failed to load its PyTorch CUDA DLL under Windows Application Control.

Add `--local-images 'D:/original-images'` to preparation to use images with their original exported filenames. Existing pixels are cached. Downloads never substitute synthetic or unrelated images. Failures stop preparation rather than reducing the dataset. `--dry-run` on any action stops before downloading or training. To use a different seed/split, call `plan_split` from the notebook with a new output directory; an existing manifest cannot silently change.

Active outputs are under `notebooks/Tamban_Model1_Retrain/model1_v3/deduplicated/`. The older full-dataset run remains under the parent `model1_v3/` directory:

- `source_annotation_audit.json`, `annotation_audit.json`, `image_availability.json`, `split_manifest.json`, `checkpoint_inspection.json`, `prepared_validation.json`: source/retained counts, applied exclusions and validation evidence.
- `dataset/data.yaml`: verified selected YOLO dataset, original filenames and unchanged retained label values; excluded images/labels are absent from this copy.
- `.private/`: private derivative NDJSON, official converter cache and local settings; never commit it.
- `training_process.json`, `workflow_status.json`, `download_progress.json`, `training_progress.json`, and the displayed `.log`: process, phase, image recovery and epoch monitoring.
- `runs/<run>/weights/{best,last}.pt`, `initial_weight_verification.json`, `args.yaml`, `results.csv`: checkpoints, proof of v2 initialization and effective settings.
- `runs/<run>/model1_v3_finetuned_best.pt`, `finetuning_summary.json`, `latest_candidate.json`: completed candidate and provenance.
- `comparisons/<run>/comparison.json`, model validation plots and `side_by_side/`: actual v2/v3 results after training.

A stripped/completed `last.pt` cannot resume optimizer state. Historical v1/v2 `last.pt` files describe a different dataset; this workflow does not resume them. Retain v2 for rollback. Training and comparison never change `MODEL_REGISTRY.json`, the application default, Model 2 or grading rules. The existing application adapter is exercised against both checkpoints during comparison.

Precision, recall, F1, false positives and missed fish use the same confidence 0.70 and matching IoU 0.50. AP uses confidence 0.001 for both models. Inference timings use matching preprocessing and one warm-up image; confidence histograms cover detections at the fixed operating threshold. Side-by-side images need manual review for overlap, partial fish and lighting issues.

These are **internal development metrics**. Capture grouping does not prove physical specimen independence or absence of prior v2 exposure. The old validation set already influenced v2 selection. Use truly unseen, expert-reviewed capture sessions for thesis generalization claims and review non-fish-only negatives before promotion. Never claim an improvement until comparison results exist. Consider a separate comparison on the older validation dataset to check for forgetting.

The [official Ultralytics NDJSON converter](https://docs.ultralytics.com/reference/data/converter/) was tried first. Its 128 concurrent requests timed out on this connection. The notebook therefore selects the `urllib` fallback with eight workers and reuses successfully cached official assets. Omit `--download-backend urllib` to try the official converter. Both routes verify grouping, every image and every unchanged label before training.
