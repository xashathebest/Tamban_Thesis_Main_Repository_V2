# Visible measurements and pixel damage inspection

Implemented in `C:\Users\User\Tamban_Thesis_Main_Repository_V2\Thesis\sardinella-lemuru-ml`. The Downloads checkout and `fish-research-dataset_20261212_130454.zip` are references. The requested grayscale reference is the existing upload **Cracks** view. This task did not retrain models, change checkpoints or introduce another neural model. Concurrent repository consolidation imported newer checkpoints and supporting workflows; those changes were preserved. Checkpoint IDs and hashes in benchmark artifacts identify what each run actually tested.

## What changed

The authoritative record is now `analysis.inspection_evidence`. Geometry producers, grading, Feature Monitor, individual inspection, image/camera results, persisted analysis JSON, CSV/XLSX fields and pixel exports share this record. It carries measured values separately from `calculated`, `partial`, `eligible`, `applied`, `excluded` and `unavailable`. Historical records can expose their existing scoped measurements without changing their recorded verdict.

Uploaded fish can display useful measurements from exclusively owned pixels even when the head or tail is clipped. Centerline length, perpendicular widths, width distribution, H/W and W/H, silhouette/Body areas, rotated rectangle and measurement scope are retained. The centerline is trimmed to a continuous in-mask segment; excluded pixels are not bridged to invent complete anatomy. Complete whole-fish, complete anatomical Body and partial visible protocols remain separate. A detector rectangle can supply anatomical context within a valid mask, but cannot establish a complete anatomical Body. Pixel dimensions do not establish centimeters.

The crack pipeline uses native masked grayscale, mask-normalized local brightness estimates, multiple analysis scales, local contrast/noise thresholds, connected components, contour geometry and skeleton measurements. It preserves irregular Body and edge-connected dark structures as well as thin candidates. Background and conflicting pixels do not enter the intensity statistics or coverage denominator. Head/eye/gill context and repeated parallel texture reduce confidence. Candidate counts, accepted linear-crack pixels, accepted damage pixels, uncertain pixels, areas, lengths, widths, coverage and regional distribution remain separate. Candidate confidence is a heuristic, not a calibrated probability.

Experimental grading preserves the 70/15/5/5/5 budgets, reliability scaling and independent rejection. Reliable suspected damage can support Class B or withhold a contradictory Class A; candidates cannot establish confirmed severe damage. Class C requires yellowing plus an explicitly approved matching size criterion. Current provisional reference data do **not** authorize that criterion. Reviewed anatomical presence is distinct from a successful Head quality prediction. Tail remains optional under the existing policy. Existing calibrated fusion and explicit measurement-only mode retain their decisions.

Live observations accumulate the best available geometry and separately retain reliable positive damage from another source-matched observation. Finalized measurements are cached and locked with existing grade finalization. Existing scheduled inference, track pruning and exactly-once counting remain in place. This is not a claim of verified production conveyor throughput.

## Root causes

| Problem | Evidence and correction |
|---|---|
| “Measurements unavailable” despite calculated size | The archive has zero legacy whole-fish measurements but eight records with `scoped_body_geometry.raw_measurements`; the monitor counted seven. UI paths consulted legacy whole-fish fields and availability flags. Canonical scoped values now take precedence, with completeness and grading use reported independently. |
| Clipping erased useful geometry | Complete endpoint claims and visible measurement availability were conflated. Native owned-mask geometry now survives clipping, with partial labels and explicit limitations. |
| Nine calculated crack assessments, one eligible | Eight archive records report `insufficient_specific_native_crack_support`; fish 5 reports `current_exclusive_whole_fish_source_unavailable`. The old support rule did not accommodate the required irregular damage evidence. The replacement computes localized linear and irregular candidates with anatomical/ownership safeguards, and distinguishes usable negative assessments from insufficient visibility. |
| Contradictory A/C decisions | Weighted support could dominate attribute contradictions. The added policy checks regional defects, suspected damage, yellowing and approved width criteria before finalizing a class. Unresolved contradictions become Ungraded. |
| Feature and final-grade telemetry diverged | Availability, eligibility and decision use were inferred in different consumers. Canonical utilization records now carry actual weighted contributions and evidence-source frames; independent rejection synchronizes final labels. |
| Slow native processing | Profiling showed repeated Python deep copies, native color calculations, repeated frame identity hashing and surface analysis/serialization. Changes share surface calculations, use immutable pixel coordinates, avoid duplicated legacy color work in the experimental path, bound texture resolution and defer preview images. A later memory failure also exposed a full three-channel float64 sharpness copy; it is now computed in row chunks with identical numeric results. |

## Diagnostic before and after

The following is a **frozen-mask replay** of the ten archived fish. Model 1, Model 2 and MobileSAM were not rerun. It is a behavior/integration demonstration, not independent validation or a count of correct decisions.

| Component | Before calculated / eligible / applied | After calculated / eligible / applied |
|---|---:|---:|
| Model 2 | 10 / 6 / 6 | 10 / 6 / 6 |
| Size / H-W | 7 / 7 / 5 | 9 / 0 / 0 |
| Crack detection | 9 / 1 / 1 | 9 / 9 / 6 |
| Color / HSV | 9 / 9 / 6 | 9 / 9 / 6 |
| Texture | 9 / 8 / 5 | 9 / 0 / 0 |
| MobileSAM mask support | 10 / 9 / 6 | 10 / 9 / 6 |

Before values reproduce the supplied monitor. Raw archive Model 2 component eligibility was 10, exposing another distinction between component and final evidence gates. After values are generated from the shared contract. “Applied” means entered the grading calculation, including a calculation that ultimately produced Ungraded.

**Measurement availability:** zero complete whole-fish measurements before; eight hidden scoped records before; nine visible partial measurements after; one unavailable due to the recorded fragmented/merged mask. The nine centerline fits retain only continuous owned segments, so none is promoted to a complete-body claim. Their ratios remain displayable but have no matching partial-body grading reference. Size eligibility therefore decreases deliberately. Texture remains measured but is withheld where existing texture support would duplicate the same suspected structural damage; uncalibrated descriptive texture does not receive invented class support.

| Fish | Visible body length | Maximum width | Recorded grade → replay |
|---|---:|---:|---|
| 1 | 1257.7 px | 369.0 px | Ungraded → Ungraded |
| 2 | 1211.9 px | 351.0 px | Ungraded → Ungraded |
| 3 | 1185.2 px | 362.5 px | Class C → Ungraded |
| 4 | 984.1 px | 346.0 px | Class A → Ungraded |
| 5 | Unavailable | Unavailable | Ungraded → Ungraded |
| 6 | 1065.9 px | 331.5 px | Ungraded → Ungraded |
| 7 | 1016.3 px | 339.0 px | Class B → Class B |
| 8 | 846.9 px | 236.0 px | Ungraded → Ungraded |
| 9 | 782.8 px | 340.0 px | Ungraded → Ungraded |
| 10 | 982.4 px | 317.5 px | Ungraded → Ungraded |

Fish 3 no longer receives C without the approved combined attributes; fish 4 no longer receives A despite conflicting defect evidence. These are policy corrections, not verified accuracy gains.

The successful V2 checkpoint run before consolidation is a different experiment: its registered Model 2 provides detector rectangles, whereas the archive includes anatomical polygons. That run displayed seven partial geometries and withheld three; crack/color assessments were calculated and eligible for seven and applied to two. Do not substitute its counts for the frozen-mask replay or for the consolidated checkout's selected checkpoints.

Artifacts: [comparison JSON](../qa/visible_inspection_20261212/comparison.json), [replayed records](../qa/visible_inspection_20261212/replayed_events.json), [interactive gallery](../qa/visible_inspection_20261212/gallery.html), [fish 3 grayscale](../qa/visible_inspection_20261212/fish_03_grayscale.png), [fish 3 red damage](../qa/visible_inspection_20261212/fish_03_damage.png), [fish 3 partial geometry](../qa/visible_inspection_20261212/fish_03_geometry.png). PNG examples exist for all ten fish. Red masks/contours derive from actual candidate pixels, not illustrative rectangles.

## Processing measurements and limits

| Measurement | Startup | Warmed | Scope |
|---|---:|---:|---|
| Supplied archive | 52.75 s total | Not recorded | Different checkout and model configuration |
| V2 original quality/surface components from `8f647b0`, latest successful run | 42.80 s | 18.26 s | Registered V2 checkpoints, CUDA, shared current plumbing |
| V2 updated components, earlier successful run | 21.28 s | 19.23 s | Same registered checkpoint IDs; before final telemetry/sharpness refinements |
| Final updated reruns | Failed | Not reached | CUDA allocation error, then host-memory allocation failure |

The earlier original-component run measured 26.29/22.32 s, while other tests were running. Variation, different load conditions and the subsequent registry consolidation prevent a defensible repeatable speedup claim. The warmed successful updated run is still too slow to establish real-time conveyor performance. The archive’s 52.75 s must not be presented as a directly comparable baseline. Later benchmark invocations resolve the current registry; compare checkpoint hashes before interpreting them as paired measurements.

Successful updated CUDA processing used one MobileSAM embedding and ten prompts; warmed segmentation was approximately 513 ms. Process GPU peak allocation was about 581 MB, with about 700 MB reserved, below 4 GB; this excludes other processes. CPU work, repeated identity checks and result handling remain substantial. The profiling run recorded 15.43 s cumulative deep-copy work with profiling overhead; this motivated immutable row-run/contour data and shared intermediates. Profiling timings are not interchangeable with unprofiled timings.

The diagnostic pixel-only replay took 7.90 s for feature extraction and 16.86 s including replay bookkeeping/visualization. It excludes neural inference, ownership validation, database writes and browser work. The archive recorded 11.42 s supporting measurement, but the algorithms and measurement scopes differ. Final code reports separate color/texture timings rather than coarse zero-duration buckets.

The benchmark records JSON serialization separately; the latest successful original-component first response was approximately 3.10 MB and took 12.35 ms to serialize. Database and HTTP/browser latency have not been isolated on a production conveyor. No production database was modified for benchmarking.

The final rerun initially failed with CUDA “unknown error” following a memory-allocation failure. A fresh CUDA tensor test passed. A second run failed allocating a 39 MB float64 BGR copy for sharpness; native sharpness now uses bounded row temporaries with bit-identical luminance values. Other long-running processes were left untouched. A new full checkpoint timing after this last fix remains unverified.

See [original-component runtime](../qa/visible_inspection_20261212/runtime_baseline/runtime.json), [successful updated runtime](../qa/visible_inspection_20261212/runtime_optimized/runtime.json), [profile](../qa/visible_inspection_20261212/runtime/profile_1.txt) and [rerun failures](../qa/visible_inspection_20261212/runtime_recheck.json).

## Individual inspection and controls

After restarting the local backend and refreshing the page, upload an image and open a fish’s **Individual fish · pixel inspection** panel. The existing **Cracks** view shows grayscale pixels with red candidate overlays. The detailed panel offers original, segmentation, geometry, grayscale, red mask, contours, enclosing boundaries, combined, color and texture views. Length, width, transects, boundary, candidate labels/confidence/measurements and uncertain regions toggle independently.

Advanced controls include sensitivity, local darkness, candidate area, contrast, noise, analysis window, morphology, structural sensitivity and opacity. Pixel previews reuse cached masks and images; they do not invoke either model or MobileSAM. Opacity is browser-only. Reset and experimental configuration save/load are available. “Restore validated” is disabled because no validated configuration exists. Adjusted previews never rewrite recorded grades. Export includes original/grayscale images, owned/accepted/uncertain masks, parameters and provenance in a diagnostic ZIP.

The cache has a 128 MB array budget and a 30-minute lifetime. Historical records retain numeric evidence after cache expiry, but pixel controls require a current source-image analysis. Metadata overhead is additional to the array budget. Displayed contours and coverage may be lower bounds if the candidate-processing budget was reached; that condition cannot establish defect absence.

## Regression results

The broad regression run before the concurrent consolidation completed with **3,037 passed, 7 failed, 12 skipped and 131 subtests passed**. One additional module could not collect because Windows Application Control blocked scikit-learn’s `_isfinite` DLL.

Three actionable failures were subsequently corrected and retested: the optional-SAM invariance test now explicitly selects measurement-only mode; the report test supplies its grade callback; the UI preserves the support-versus-probability explanation. The focused rerun passed **57 tests**. Four broad-run failures remain blocked by the same Windows DLL policy (color evaluation, two feature-evaluation tests and fusion comparison). No security policy was bypassed.

The final targeted run on the consolidated checkout passed **68 tests**, including chunked sharpness, live deferral without pixel extraction and comparison-policy provenance. An extended supporting-fusion, anatomy, grade-locking and conveyor integration run passed **437 tests** and exposed one missing UI contribution helper after consolidation. The helper was restored and connected to the evidence panel; the follow-up run passed **51 tests**, including that failed case. These runs overlap and must not be added into a unique test count. Results are recorded in [regression results](../qa/visible_inspection_20261212/regression_results.json). The Node harness passed scope labels, exact red pixel rendering, cached sensitivity requests, opacity-only updates and experimental configuration behavior; both frontend JavaScript files passed syntax checks.

Behavioral coverage includes whole/partial Body geometry, clipped head/tail, rotation, curves, overlaps/ownership conflicts, visible geometry with complete geometry unavailable, dark-background exclusion, thin/irregular/edge damage, scales/shadows/head context, exact contour/mask pixels, preview API/ZIP/settings, canonical utilization, A/C conflicts, independent rejection, reviewed Head presence, live recovery/locking, CPU masks and CUDA-to-CPU mask parity. Existing tracking, counting, database, export and API tests participated in the broad run. CUDA model execution succeeded in the earlier checkpoint runs; this does not mean the pixel algorithms themselves run on the GPU. No physical conveyor acceptance trial was performed.

## Calibration and research validity

[Protocol reference configuration](../configs/visible_geometry_references.json) contains 506 complete anatomical Body mask measurements from 226 acquisition groups. It excludes the diagnostic image/hash, duplicate acquisition groups and held-out acquisition/hash overlap. It is a provisional distribution, not reviewed independent ground truth: physical specimen independence and mask correctness are not established. The width criterion for Class C remains unapproved. Complete whole-fish and partial torso protocols have no matched validated reference and are not mixed with Body ratios.

The archive reports **four split conflicts and 24 quarantined records**. Quarantine is preserved; no uncertain split was silently reassigned. The ablation runner rejects calibration overlap, quarantine/conflicting splits, missing verified specimen identities and manual corrections without original automatic snapshots. All ten diagnostic examples are excluded from independent evaluation. [Ablation audit](../qa/visible_inspection_20261212/ablation_audit.json) therefore reports null accuracy and missing held-out representation for A, B, C and Rejected. Representative reviewed fish and crack-localization annotations are still required. No accuracy improvement is claimed.

Natural dark scales, bones, strong shadows and boundary segmentation errors can still produce suspected candidates. Belly location is reported as an unoriented Body-edge candidate when anatomy does not identify the ventral side. Severe folded/branched masks can remain unmeasurable. Unclassified Head quality is accepted only when presence is independently established under the policy; clipping is not physical absence. Broad damage and severe discoloration cannot autonomously reject a fish without approved evidence/criteria. Optional CLAHE/bilateral enhancement and texture heatmaps were not added: native local normalization and descriptive texture metrics supply the current implementation.

## Files changed for this work

| Area | Files |
|---|---|
| Native algorithms | `src/features/scoped_geometry.py`, `masked_damage.py`, `pixel_records.py` |
| Shared evidence, policy and runtime | `src/inference/inspection_evidence.py`, `inspection_policy.py`, `inspection_runtime.py` |
| Existing inference integration | `src/inference/yolo_quality_model.py`, `grading_engine.py`, `surface_evidence.py`, `preprocessing.py`, `mobilesam_backend.py`, `yolo_fish_detector.py`, `anatomical_verification.py`, `structural_evidence.py`, `frame_quality.py` |
| API, normalized records and exports | `src/api/inspection_preview.py`, `inspection_results.py`, `export.py`, `app.py`, `camera.py`, `image_analysis.py`, `domain.py` |
| Individual UI and existing views | `frontend/inspection.js`, `inspection.css`, `app.js`, `index.html` |
| Reproducible evaluation | `src/evaluation/visible_inspection_calibration.py`, `replay_visible_inspection.py`, `benchmark_visible_inspection.py`, `visible_inspection_ablation.py`, `visible_inspection_gallery.py` |
| References and artifacts | `configs/visible_geometry_references.json`, `qa/visible_inspection_20261212/`, this report |
| New behavioral tests | `tests/test_visible_inspection.py`, `tests/inspection_pixel_ui_test.cjs` |
| Existing regression fixtures updated for explicit measurement-only behavior, live deferral or current UI dependencies | `tests/test_sam_features_runtime.py`, `test_fish_geometry_integration.py`, `test_feature_contribution_integration.py`, `test_runtime_mask_context.py`, `test_fixbody_pipeline.py`, `test_mask_failure_isolation.py`, `test_mobilesam_camera_compatibility.py`, `test_video_counting_ui.py`, `test_quality_camera_stages.py` |

Other interface work already present in the shared checkout is preserved. Model/checkpoint files, original annotations, learning-bank labels and production database records were not edited by this task.

## Reproduction

Run from the project root with the existing `C:/Users/User/tamban_env/Scripts/python.exe` environment:

```powershell
python -m src.evaluation.replay_visible_inspection C:/Users/User/Downloads/fish-research-dataset_20261212_130454.zip qa/visible_inspection_20261212
python -m src.evaluation.visible_inspection_ablation qa/visible_inspection_20261212/replayed_events.json qa/visible_inspection_20261212/ablation_audit.json
python -m src.evaluation.visible_inspection_gallery qa/visible_inspection_20261212
python -m src.evaluation.benchmark_visible_inspection C:/Users/User/Downloads/fish-research-dataset_20261212_130454.zip qa/visible_inspection_20261212/runtime_baseline --baseline --baseline-ref 8f647b0 --device cuda:0
python -m src.evaluation.benchmark_visible_inspection C:/Users/User/Downloads/fish-research-dataset_20261212_130454.zip qa/visible_inspection_20261212/runtime_optimized --device cuda:0
python -m pytest tests/test_visible_inspection.py tests/test_frame_quality.py -q --basetemp=C:/Users/User/tamban-test-runs/new-unique-run
node tests/inspection_pixel_ui_test.cjs
```

Use a fresh writable test temporary directory outside the repository for expert-library tests. `TAMBAN_SUPPORTING_MODE=measure_only` retains original grading while displaying measurements; default experimental mode applies the disclosed supporting policy. Validated fusion remains governed by its existing approval/configuration path. Explicit imported comparison/development experiments retain their configured scoring protocol; canonical utilization identifies that protocol's recorded values separately from the visible-pixel preview, allowing reproducible comparison without falsely attributing an applied contribution to a different measurement.
