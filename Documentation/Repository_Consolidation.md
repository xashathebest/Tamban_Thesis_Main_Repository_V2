# TAMBAN repository consolidation

`Tamban_Thesis_Main_Repository_V2` is the main checkout for the application, model deployment, and future thesis work. The application is in `Thesis/sardinella-lemuru-ml`.

## Git history and recovery

| Checkout | Starting state |
| --- | --- |
| Older checkout under Downloads | `feat/dataset-camera-capture` at `d4fdacff`, seven commits ahead of the hosted feature branch, with additional local comparison material |
| V2 checkout under the user profile | `main` at `7cfe9f9`, initially matching the hosted main branch |
| Additional V2 work found on resumption | 37 backed-up paths committed as `4d218b7`, including revised visible geometry, app and UI fixes, and the ablation audit |
| Older historical backup branch | `refs/heads/backup-before-clean-push` at `ef4dac45`, preserved with its research and cache directories in the source snapshot |

Both original checkouts pointed to `xashathebest/Tamban_Thesis_Main_Repository_V2` on GitHub. Their main lines diverged at `85b668b0`. The hosted branch heads were `7cfe9f9` for main and `1f71447` for the capture feature branch.

The consolidation imports the source change set from the common ancestor before merging into V2, preserving original source history in the recovery snapshot. The unreleased source history contains 13 ordinary Git blobs above the hosting limit, including videos, dataset archives, and inspection databases. The prepared import retains original V2 paths for moved documentation, notebooks, test inputs, and dependencies. Large data and live state are provisioned locally.

The recovery directory under the user profile is `Tamban_Consolidation_Backup_20261212_202021`. Its `RECOVERY.md` describes the verified Git bundle, both working snapshots, manifests, and independent copies of the subsequent V2 edits. Large files use same-volume hardlinks where needed to fit the available disk. Windows denied access to ten generated source QA and dependency directories, recorded in `source-backup.log`.

V2 also hosts an independent bare Git archive at `.research-artifacts/source-history.git` with the original source references, 35 LFS objects, and all reachable original Git files. This includes the historical Model 1 training workspace from the source backup branch. Use `git --git-dir=.research-artifacts/source-history.git branch -avv` to inspect the archived refs.

## Application integration

| Area | Resolution |
| --- | --- |
| Inspection dashboard | Kept V2’s main photo, video, live-camera, and per-fish evidence workflows. Added entry points for collection and research annotations, camera exposure controls, source metadata, and research exports. |
| Annotation | V2 annotation and review use `/annotations` and `/api/annotations`. The source canvas, pilot workflow, revisions, and dataset exports use `/annotation-workspace` and `/api/annotation-datasets`, with a separate store. |
| Dataset capture | Preserved checkpoint-free capture mode, quality gates, capture ownership, metadata, and Google Drive queue support. The main app keeps inspection camera ownership distinct from separately launched capture hardware. |
| Tracking and grades | Retained V2’s counting, association, and accepted-evidence rules. Integrated the source candidate confirmation and direct rejection evidence, retaining explicit ungraded and human review states. |
| Models and segmentation | Integrated the retrained Model 1 and Model 2 adapters. Kept native masks, visible evidence ownership, the prior registry candidates, and the explicit legacy checkpoint rollback. |
| Grading experiments | Kept V2’s default policy and experiment configuration. Source weighted scoring and supporting evidence remain available for explicit experimental use. |
| History, analytics, and exports | Preserved V2’s counts, review evidence, and session configuration exports. Added source session paging, activity time, analytics synchronization, learning, and research ZIP exports. |
| Requirements and setup | Kept app-relative test and CUDA requirements, root dependency entry points, and strict-integrity startup. The Windows launcher accepts an existing interpreter via `-PythonPath`. |

Git reported 23 initial conflicts. They affected the frontend shell and styles, two annotation stores sharing a module name, API lifecycle and persistence, upload and export evidence, grading and frame diagnostics, both inference entry points, and five test files. The store and route split keeps both annotation schemas usable. Shared analysis, export, and tracking contracts were reconciled at the field and workflow level.

## Checkpoints and research data

| Purpose | Selected or preserved checkpoint |
| --- | --- |
| Default parent detector | Model 1 V4, `model1_v4_best.pt`, SHA-256 `4c2cdd158cc459e9052ec18305e14e4eedafacecb2bc9a82cc3d8a4e501f6648` |
| Default quality model | YOLO26 Model 2 V3 segmentation, `yolo26_v3_seg`, SHA-256 `f23802b869871043cefccbc1914fa21ea8135e5bf094d18fcef8307b15d70d3c` |
| Additional Model 2 V3 candidates | ResNet50 and EfficientNet Mask R-CNN, preserved as registry options |
| Rollback and legacy models | Model 1 V1, V2, and V3; Model 2 YOLO26m part detection, Faster R-CNN, and EfficientNet RetinaNet; separate experimental and annotation models |

The official deployment checkpoints are Git LFS pointers. Local training runs and weight aliases are indexed by SHA-256 under `.research-artifacts`, including checkpoints that were ignored in the old checkout. Distinct bytes under similar checkpoint names remain identifiable in the inventory. No model was retrained during consolidation.

The local inventory contains 70 distinct checkpoint hashes across both checkouts. The source’s four-model development comparison reported an F1 of 0.822 for V4 against 0.776 for V3, with lower measured precision for V4. The selected V4 reflects the retrained deployment requested for V2 and the available development evidence.

Imported research includes the four-version Model 1 comparison and locally generated figures, Model 2 comparative analyses, the three-model V3 results, calibration and ablation reports, notebooks for Model 1 and Model 2 training, COCO archives, raw captures, and annotation records. Local assets are indexed in `.research-artifacts/import-manifest.jsonl`. Baseline and raw annotation datasets can be used from V2, including the local `NEW  DATASET` directory. Where Git recorded different bytes from a working archive, both copies are identified.

The local import recorded 24,376 paths covering about 29.7 GB of logical file content. Existing and duplicated datasets share verified copies or hardlinks where possible. The original research annotation store was copied and checked, and all 4,675 registered image references resolve after rebasing local paths.

The consolidated local inspection database contains 190 sessions and 140 fish records. All 77 V2 fish records matched the source records. Fourteen shared session metadata rows use the V2 values. The source learning tables retain 13 cases, 282 observations and 487 assessments. Both pre-merge databases remain recoverable. The two annotation databases stay separate.

## Validation

Validation results are recorded after promotion in the verification section below. Checkpoint inference demonstrates compatibility with the saved models. The checked-in reference image is not an independent generalization study.

## Open and run in VS Code

```powershell
code "$env:USERPROFILE\Tamban_Thesis_Main_Repository_V2"
Set-Location "$env:USERPROFILE\Tamban_Thesis_Main_Repository_V2\Thesis\sardinella-lemuru-ml"
.\run_dashboard.ps1 -PythonPath "$env:USERPROFILE\tamban_env\Scripts\python.exe"
```
