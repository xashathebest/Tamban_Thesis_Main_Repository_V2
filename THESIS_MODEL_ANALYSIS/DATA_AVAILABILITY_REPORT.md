# Data availability and validity report

## Audit boundary

The read-only inventory covers 53,071 files totaling 28.67 GB, excluding `.git`, virtual environments, dependency trees, caches, private runtime settings and this output folder. All other discovered paths are listed, including archived QA and temporary fixture trees. 3,403 files have weight-like extensions; many are deliberately tiny synthetic test files or repeated training checkpoints, not separate experimental models. See `all_weight_artifacts.csv` for hashes and classifications. Credentials/private runtime folders were not copied into evidence.

Principal checkpoint metadata, actual byte sizes and hashes are in `checkpoint_metadata.json` and `checkpoint_training_provenance.csv`. All six requested principal checkpoints were reused and hash-checked after inference. The retained segmentation, MobileSAM, Body classifier, pretrained-base, intermediate and duplicate artifacts remain inventoried; their existence is not a completed accuracy experiment. Ten notebook files were inventoried. The active all-in-one training notebook has no stored executed outputs; its research configuration and benchmark protocol do not prove completed training. Two local benchmark output folders likewise contain preparation/inspection records rather than completed three-family test results.

## Dataset versions and units

- v7 export: 910 image entries, with 861/32/17 train/validation/test images and 9,099/399/225 anatomical-part annotations. Three train images have no annotations; six train annotations lack polygon segmentation. Image files resolved for every audited image entry.
- Source Model 1 v4 COCO: 1,970 image entries and separate anatomy/whole-fish source categories; the downstream V2 whole-fish audit has 1,964 usable images. Raw source split labels are not the final grouped split assignments.
- V3 deduplicated whole-fish cohort: 2,258 images and 12,403 boxes; 13 images / 85 boxes excluded by its existing manifest. Train/validation are 1,926/332; no independent test split is supplied for V3.
- Both recent COCO ZIPs contain the same 1,089 image cohort with 870/146/73 source split entries and 16,394 annotations. They are different annotation versions; image bytes, categories and geometry must be considered separately. These counts do not establish 2,178 independent original images. The notebook's later grouped membership must not be inferred from the ZIP's original splits.
- `Fish_Annotations_Cleaned.zip` has overlapping `master_all_annotations` and `clean_segmentation` views of 345 images / 4,867 annotations. Duplicate view membership is not data leakage or additional data. Other annotation views in that archive are empty.

The audit reports image entries, exact unique bytes, source-name lineage candidates, anatomical annotations, and whole-fish anchors separately. Augmentation status is explicitly unverified when only an export filename is available. Realized augmentation frequencies, complete original/variant mapping and physical-specimen totals are not recoverable for every version. Configured training transforms are available in checkpoint arguments, but are not a histogram of actual generated images.

## Leakage and independence

New SHA-256 checks reproduce 100/861 v7 training images, 29/32 validation images and 15/17 test images matching the historical training manifest. A match proves exposure to that record. The manifest is a historical neural-training record and cannot by itself identify every r03 architecture's complete membership. Lack of an exact match does not prove absence of exposure via transformed images or shared fish.

Within the inspected v7 export, source-filename candidate groups do not cross current splits, but that does not undo historical-training exposure. Eleven source-filename candidate groups cross the raw Model 1 v4 source splits. This does not prove the later grouped V2 cohort leaked; raw and final memberships differ. The older 2026-09-22 independence report recorded 39 train/validation and 38 train/test connected-lineage overlaps for its own combined study/training inventory. Those historical figures are retained as context, not substituted for a new count of the present ZIPs.

Exact-byte and normalized filename-lineage screens were executed for audited COCO image memberships, including ZIP streams. Existing perceptual-duplicate reports are inventoried, but no new exhaustive perceptual/temporal/specimen similarity audit was run. Rectangle-like segmentation geometry is a review flag, not expert-confirmed mask quality. Missing-file and invalid/orphan/nonpositive-box checks found no such issues in the selected real COCO sources; this limited structural check does not prove complete or correct annotations.

## Metrics that remain unavailable

There is no independent blinded four-grade fish-level test cohort across the three architectures; no adjudicated ownership/physical-overlap severity labels; no representative independently annotated temporal video; no complete multi-seed controlled architecture search; no validated biological crack/defect severity truth; no complete EfficientNet/Faster R-CNN training histories or durations; no peak memory/FLOPs/energy study; and no defensible end-to-end deployment FPS from the one-frame smoke.

The common Model 1 cohort has only multiple-fish scenes. The v7 test has zero Grade A part support and four Grade B parts; its historical fish anchors have zero Class A and one Class B. Missing classes are N/A, while supported classes with no true positives have measured zeros. A true-negative background count is undefined in detection confusion matrices. Original classification accuracy is not applicable to these detector outputs.

## Request-by-request coverage

[requested_output_coverage.csv](10_Summary_Tables/requested_output_coverage.csv) records 76 requested analyses, their generated/partial/unavailable status, evidence paths and limitations. [ablation_evidence_status.csv](10_Summary_Tables/ablation_evidence_status.csv) documents the component comparisons. Unavailable entries are deliberately not plotted as zero or filled by simulated curves. Numeric results in the Excel workbook and CSVs are measured, historically recorded, or explicitly identified policy arithmetic.

## Reproducibility and execution environment

The project virtual environment could not import its NumPy random extension because Windows Application Control blocked a local DLL. The existing base Python 3.14.6 environment imported the required scientific packages successfully and was used for analysis, without changing that policy or modifying the project environment. The inference scripts record CPU FP32/four-thread settings; global package versions are captured in `13_Reproducible_Scripts/environment.json`.

No neural model was retrained, no checkpoint was overwritten, no dataset split/label was edited, and no production selection/configuration was changed by this analysis. Database access used SQLite `mode=ro`. Generated data and runtime settings remain inside the dedicated folder. The worktree already contained unrelated edits/deletions at task start; these were preserved. Verification receipts distinguish source fingerprints from output hashes.
