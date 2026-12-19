# Verification and code map

See [the main report](README.md), [recorded test summaries](test_results.json) and [calibration procedure](CALIBRATION.md). All application paths below are relative to `Thesis/sardinella-lemuru-ml`. The checkout contained earlier work. This list describes the latest grading audit and does not attribute the whole working-tree diff to it.

## Code changes

| Path | Functions and scope |
|---|---|
| `src/inference/decision_audit.py` | New read-only `decision_audit`, `region_status`, `ranking` and `unit`. Observed, eligible and policy weights remain distinct. |
| `src/inference/inspection_evidence.py` | `sync_inspection_evidence` projects the audit and the actual decision measurement source. It separates preview geometry from a different recorded size protocol. |
| `src/inference/supporting_feature_fusion.py` | `apply_supporting_fusion`, `_trusted_score_recovery`, `_required_rejection_conflict` and `validate_reference` cover corroboration, required-region disagreement, leave-one-out consistency, units and identity checks. |
| `src/inference/anatomy_segmenter.py`, `yolo_quality_model.py` | `_landmark_checks`, `review_head` and `_apply_head_integrity` use already associated polygons and existing endpoint evidence. Contact is computed in a bounded local rectangle. |
| `src/inference/head_state.py`, `head_integrity.py` | `challenge_head`, `withhold_deferred_head` and `apply_head_integrity` preserve additional blockers, distinguish an unresolved identity from physical absence and protect an authorized Body rejection. |
| `src/inference/experimental_support_policy.py` | `_surface_locations` and `crack_hypothesis` filter flagged or duplicate lines, retain source location and add geometric descriptors. |
| `src/inference/feature_fusion.py`, `anatomical_resolution.py` | `StructuralFusionConfig`, `assess_structural_evidence`, `integrate_structural_support` and `assess_physical_rejection` bind severe consequences to reviewed rule, source and identity. |
| `src/api/domain.py`, `camera.py`, `image_analysis.py` | `deferred_head_review`, `_record_quality_observation`, `StillImageAnalyzer.analyze`, `VideoUploadAnalyzer.analyze`, `_observation_rank` and `_finalize_track` preserve track-specific disputes through skipped reviews, record sampling and separate selection from counting. |
| `src/api/export.py`, `research_export.py` | `inspection_row`, `_summary`, `_fish_diagnostics`, component columns and per-fish decision JSON carry recorded diagnostics. Historical inspections without this ledger remain unchanged. |
| `src/evaluation/calibrate_decision_fusion.py` | `validate_records`, `training_guard`, `fit_calibration`, `evaluate_calibration` and CLI add training provenance, automatic-label exclusion, disjointness checks, per-class F1, false acceptance and abstention rates. |
| `frontend/provisional.js`, `provisional.css` | Shared identity checks, required-region completeness, lazy expandable decision sections and responsive styles. Values come from the current observation. |
| `frontend/app.js`, `viewer-ui.js` | `renderLatest`, `appendResultCard`, `mergeResultEvidence`, `resultExportRecord`, export field selection and viewer grading show recorded evidence without client-side predictions. |
| `tests/test_decision_audit.py`, `test_video_counting.py`, `test_provisional_display.py`, `provisional_browser_smoke.py` | New contracts and extensions for the archive, browser, calibrated and experimental mechanisms, exports and tracking. |

## Test runs

* Isolated source copy without checkpoints, 4,379 passed, 20 skipped, 141 subtests passed, 12 warnings, 316.36 s. The runner deliberately omits training data, databases and weights. Warnings involved Starlette and pycocotools deprecations, synthetic single-class classification and the duplicate-member ZIP test. Skips are not passes.
* Final targeted run against the local checkout, 217 passed in 39.30 s. It included the extra Head background-tie case and unit labeling change added after the isolated copy was taken. Results from overlapping runs must not be added together.
* Separate 47-test display and ledger run included the real December 19 ZIP. CSV and Excel round-tripped the audit. All three research ZIP tiers preserved the original decision. A real Full Evidence API result also passed summary ZIP integrity and final-verdict assertions.
* The offline Chrome harness passed 22 checks at each of 1366 and 412 CSS pixels. The harness uses actual application HTML, JavaScript, CSS and handlers with network polling disabled. It tests live updates, missing evidence, badge colors, hold details, overlay placement, lock and reset, history, identity mismatch and the expanded evidence panel. Node display tests also passed.
* A synthetic V2 CLI fit accepted disjoint identities and withheld an artifact that failed the improvement test. Reusing a training identity triggered the partition leakage error. No artifact was installed.
* The two-frame video comparison used a lossless FFV1 encode and the actual upload analyzer. The seven-frame camera run used the production processing method, simulated clocks and corner-pixel changes. It reached a native refresh and a later geometry-only observation. The disputed fish retained Class B at 61.90% as provisional, remained unlocked and recorded frame four as the source of the dispute. Actual live capture, a moving conveyor and ByteTrack were not exercised.
* The final measured photo replay verified equality of all 27 final verdicts, primary reasons, provisional classes and provisional scores by source SHA-256 and box against the pre-edit rerun. The three Quick calls and one Full call for the six-fish image agreed exactly. The read-only original ZIP check matched its six records. All 274 numeric archived feature measurements have unit labels. No inspection database was rewritten.
* `git diff --check` returned zero, with Windows line-ending conversion notices. The scripts keep the pre-edit baseline frozen. The selected models and saved grading configuration were left in place.

## Scenario coverage

| Concern | Evidence |
|---|---|
| Complete A, B, C, Rejected and optional Tail | `test_decision_audit.py` exercises the shared policy with each class and both Tail states. |
| Confirmed missing Head and Body, uncertain or clipped Head, overlap, foreign parts | `test_anatomical_verification.py`, `test_head_integrity.py`, `test_fusion_profiles.py`, `test_association.py` and the four-fish replay. |
| Conflicting regional predictions, sub-threshold scores and ineligible evidence | `test_decision_audit.py`, `test_fusion_score_recovery.py`, `test_fusion_ties.py`, `test_supporting_feature_fusion.py` and the six-fish replay. |
| Reliable and unreliable structural evidence, yellowing, reflection, exposure, texture and geometry | `test_structural_feature_fusion.py`, `test_crack_hypothesis.py`, `test_assisted_feature_grading.py`, `test_body_width.py` and synthetic named-rule tests. These verify decision contracts, not lesion-detection sensitivity. |
| Transient detections, duplicate counting, provisional updates and grade locks | `test_grade_locking.py`, `test_video_counting.py`, `test_live_feature_grading.py`, `test_provisional_display.py` and repeated-frame replays. |
| Calibration leakage, frozen deployment evidence, confidence and review metrics | `test_decision_fusion.py`, `test_feature_classification_qa.py`, `test_decision_audit.py` and CLI checks. |
| Current UI and archived rows | `provisional_display.js`, `provisional_browser_smoke.py`, `test_provisional_display.py` and `test_research_export.py`. |

## Reproduction

Use PowerShell in the application directory. Local archive replays need the original downloads in Downloads or the repository root, and the original model files. Duplicate-download suffixes are accepted. The first video check also uses the existing camera harness from the preceding fusion audit. These commands regenerate diagnostic output in this directory. They do not reproduce a historical pre-edit run from changed code.

```powershell
py -3.14 -B tests/run_model_free_isolated.py
py -3.14 -B -m pytest -p no:cacheprovider -q --tb=short tests/test_decision_audit.py tests/test_provisional_display.py tests/test_fusion_profiles.py tests/test_video_counting.py tests/test_live_feature_grading.py tests/test_grade_locking.py tests/test_structural_feature_fusion.py
node tests/provisional_display.js
py -3.14 -B tests/provisional_browser_smoke.py
py -3.14 -B ../../research_audit/15_grading/replay.py final
py -3.14 -B ../../research_audit/15_grading/evaluate.py
py -3.14 -B ../../research_audit/15_grading/archive_detail.py
py -3.14 -B ../../research_audit/15_grading/media_check.py --video-only
py -3.14 -B ../../research_audit/15_grading/live_refresh_check.py
py -3.14 -B ../../research_audit/15_grading/plot.py
```

The replay uses one OpenCV thread and six Torch CPU threads. Warm and initial timings are kept separate. The Full request is independent, with part-cache reuse where recorded. A cached part stage with zero inference time is an explicit cache event. No latency is attributed to the implicit act of reading an archive.
