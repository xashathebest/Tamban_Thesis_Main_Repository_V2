# CSV20 live API and review-restoration verification — 2026-11-16

The repaired backend is running at `http://localhost:8000` with the existing Faster R-CNN Model 2 selection. Inspection remains stopped and the camera disconnected. The served JavaScript/CSS bytes match the workspace files, and the page requests the versioned review-restoration assets. Refresh Analyze Media and rerun the upload to display the updated results.

## Additional defect found through the actual upload endpoint

Immutable inspection IDs include the pipeline, detector ID and exact box coordinates. A code update, detector ordering change or small coordinate difference can create a new observation. The old implementation looked up reviews only by that new observation ID. The real CSV20 upload therefore returned **zero human labels**, even though the saved reviews remained in the database. The earlier direct-inference audit had restored its comparison labels separately and did not exercise this lookup.

`LearningStore.attach` now restores a historical human label only from the identical encoded source and a box with IoU at least 0.99. A unique matching review can be restored. Multiple matching reviews must all be active, verified and agree on grade; the latest agreeing record supplies the editable review. Conflicting grades, deleted/excluded/disputed reviews, changed source pixels, materially changed boxes and held-out lookup remain blocked. The real source contains two agreeing Class B reviews for one fish; that fish is counted once.

The current `observation_id` still identifies the immutable current AI result. A separate `review_observation_id` identifies the saved review. The browser opens, crops and edits that historical review, and explains its scope. It never copies a case into the new pipeline, transfers mask/Head validation, enables cross-pipeline learning or replaces the automatic grade. A prior human grade can also be displayed beside a newly accepted AI grade without making the new graded observation eligible for teaching.

## Results from the real API

The exact original CSV20 photo was posted to `/api/analyze-image` on an isolated API with a database copy. No human labels were injected into the response or browser fixture.

| Population | Result |
| --- | --- |
| Original AI Grade | Six Ungraded, one Rejected |
| Human-Verified Grade | Three Class B, three Rejected |
| Learning-Assisted Grade | Zero accepted grades |
| Reliable Body size measurements | Five of five usable assigned Body windows |

HSV and texture retain their validated contribution paths. Size/crack statistical calibration still fails the existing validation gate, so their grading flags remain disabled. No thresholds or calibration approvals were relaxed.

The production inspection history, saved reviews, source records, original observation snapshots and case audit are unchanged. All existing database rows are preserved. Verification appended five suggestion-only assessment logs with no accepted grade; these do not increase classification success or learning-assisted counts. A database backup was retained before restart.

## Verification and artifacts

- Full project suite: **2,506 passed**, six skipped, 127 subtests passed. [Log](../results/qa/csv20_live_20261116/pytest-full.log).
- Actual-photo Chrome checks: **20 passed**, including separate grade populations, source-bound measurements, readable overlays, browser CSV, PDF and mobile layout. [Results](../results/qa/csv20_live_20261116/browser/anatomical_debug_browser.json).
- Review-workflow Chrome checks: **23 passed**, including editing the historical observation after the current observation ID changes. [Results](../results/qa/case_learning/ui/anatomical_debug_browser.json).
- New browser/API CSVs agree across all **518 feature cells** in 74 columns. All **290 Excel measurement rows** match. [Export verification](../results/qa/csv20_live_20261116/export_verification.json).
- [Actual upload verification](../results/qa/csv20_live_20261116/actual_api_verification.json), [database integrity](../results/qa/csv20_live_20261116/production_database_integrity.json), [running backend and served assets](../results/qa/csv20_live_20261116/live_status_verification.json).
- [Actual browser CSV](../results/qa/csv20_live_20261116/browser/actual_browser_export.csv), [backend CSV](../results/qa/csv20_live_20261116/repaired/fresh_original_ai.csv), [Excel workbook](../results/qa/csv20_live_20261116/repaired/fresh_features.xlsx).
- [Feature Monitor with the actual photo](../results/qa/csv20_live_20261116/browser/anatomical_debug_desktop.png) and [measurement overlay](../results/qa/csv20_live_20261116/browser/inspection_overlay.png). The displayed source anatomy and grade populations were visually inspected.

The isolated QA server was stopped after verification. The main backend remains running with the verified code and the original model selection.
