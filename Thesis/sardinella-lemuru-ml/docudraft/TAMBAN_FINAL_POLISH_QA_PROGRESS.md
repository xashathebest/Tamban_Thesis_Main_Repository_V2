

## Continuation dependency review

Read `continuee.md`, reviewed phase 11's performance documentation and tests, and read prompts 12–21 in numerical order. Reran the phase 11 model-free suite: 56 passed, 48 subtests (`qa/final/11_continuation_review.log`). Added `qa/final/continuation_dependency_review.md` with prompt-by-prompt technical and empirical dependencies. The user explicitly authorized skipping phase 11 for now and continuing software-only work. Phase 11 remains blocked; this permission does not constitute empirical acceptance.

## 12 — Separate optional raw preview

The existing browser stream followed AI processing despite a separate capture thread. Added a startup-flagged, subscriber-aware raw JPEG preview with a one-frame queue and a separate encoder shared across clients; it never carries AI overlays. The processed feed stays the default. The interface identifies the mode, labels AI processing FPS, and states that browser preview FPS and latency are unmeasured. Added `src/api/raw_preview.py`, integrated camera/API/frontend, documented `FISH_RAW_PREVIEW_ENABLED`, and added model-free lifecycle/security/queue tests. Focused run: 57 passed, 36 subtests, one warning (`qa/final/12_preview_tests.log`); `node --check frontend/app.js` passed. An initial sandboxed run had 12 temp-directory permission errors; rerun with access passed. Actual display FPS, latency, overhead, camera release and multi-client field behavior remain BLOCKED pending hardware. See `qa/final/12_preview.md` for trace and rollback.

## 13 — Navigation and dashboard

Desktop duplicated Settings and Export between the header and sidebar; mobile needed the header because the sidebar actions are hidden. Hid the desktop header duplicates while preserving mobile access and existing IDs/handlers. Kept the single visible feed-overlay controls in the Live disclosure and labeled Analytics as a Live destination. Focused dashboard, status, history and export tests: 53 passed, 4 subtests, one warning (`qa/final/13_navigation_tests.log`); existing dashboard browser smoke passed. Added keyboard and 390/1280 px headless navigation smoke and screenshots; the final run passed (`qa/final/13_navigation_smoke.log`). Initial harness import and synthetic key-event issues were corrected before the successful run. No backend API changed. Physical devices and assistive technology remain untested. See `qa/final/13_navigation.md`.

## 14 — Live operator states

Reviewed lifecycle feedback, model/camera status, controls, grade reasons and upload separation. Corrected an errored worker being described as a camera failure regardless of backend cause, and disabled repeated Stop while already stopping. Included backend message and raw-preview availability in the camera render key so changed errors and stream mode are reflected. Focused simulated lifecycle, upload and grade tests: 62 passed, 16 subtests (`qa/final/14_live_tests.log`). Headless browser checks simulated stopped, starting, running, stopping and error controls (`qa/final/14_state_browser.log`; state table in `14_synthetic_states.json`). Real camera, dropped signal, multiple fish and long-running workflows remain pending; screenshots from phase 13 are stopped synthetic-data views. See `qa/final/14_live_states.md`.

## 15 — History, settings and exports

Reviewed session-aware history, review, settings and selected-column exports. Export failures previously appeared behind the modal; added in-dialog feedback and disabled submission for no fields or reversed dates, retaining open-ended ranges. No API or historical data changed. Focused history/review/export/settings/model-switch suite: 76 passed, one warning (`qa/final/15_workflow_tests.log`); browser export validation/error and cross-session review smokes passed. Prior dashboard smoke exercised pagination and stale response handling. Some 422 and keyboard-only end-to-end cases remain untested; see `qa/final/15_secondary_workflows.md`.

## 16 — Responsive layout and accessibility

Inspected semantic labels, focus outlines, dialogs, reduced-motion CSS and contained video sizing. Extended headless keyboard and horizontal-overflow checks to 390×844, 1280×900, 1366×768 and 1920×1080 (`qa/final/16_responsive_browser.log`). Reviewed the stopped laptop and mobile screenshots; wide screenshot also saved. No additional CSS rewrite was warranted. Real video overlay alignment, browser zoom, console audit, physical devices, contrast tooling and assistive-technology testing remain pending. See `qa/final/16_responsive.md`.

## 17 — Resource stability

Reviewed bounded frame queues, capture/finalizer cleanup, stream subscriber lifecycle, frontend request aborts and historical database paths. Added a read-only, optional-psutil local process/status monitor and a 20-cycle preview encoder cleanup test. Focused suite: 30 passed (`qa/final/17_stability_tests.log`); monitor help passed. Actual 30–60-minute camera/AI soak, CPU/memory/handle trend, hundreds of uploads and interrupted-write recovery are BLOCKED pending a supervised target setup. No datasets or historic files were removed. See `qa/final/stability_maintenance.md` for procedure and limitations.

## 18 — Comprehensive QA matrix

Ran the isolated checkpoint-free suite: 588 passed, 6 skipped, 92 subtests, 7 warnings in 18.72 seconds (`qa/final/18_full_model_free.log`). Created `qa/final/qa_test_matrix.md`, `test_summary.md` and `test_summary.json`, linking software checks and preserving field and scientific blockers. Browser smoke and focused results from phases 12–17 are included. Python 3.14.6, CPU-only PyTorch, incompatible installed OpenCV/Ultralytics versions and missing optional tracker dependency remain environment risks. This is not final release acceptance.

## 19 — Independent science and demo

Reviewed readiness JSON, historical split audit, preflight and development part metrics. The historical audit reports 39 train/validation and 38 train/test overlapping lineage groups; its near-duplicate scan was incomplete. The inspected 17-image test preflight has no Class A part annotations. No independent labels or clips are available. Added `qa/final/scientific_readiness.md`, `demo_script.md` and `hardware_checklist.md` with separate claim scopes and planned walkthrough. No accuracy, expert agreement, live timing, or rehearsal result was invented. Independent evaluation and defense-machine rehearsal remain BLOCKED.

## 20 — Final release review

Prepared the six named report artifacts under `qa/final/`. Actual registered-model CPU compatibility and reference-image tests passed: 2 (`20_checkpoint_tests.log`); this is not independent accuracy. The latest complete isolated model-free run remains 588 passed, 6 skipped, 92 subtests, seven warnings. The only release decision is **NOT READY** because independent science, target-camera measurement, long soak and rehearsal are absent and the installed dependencies are outside declared ranges. Reference Git HEAD is `eb1e252618967b7dbce458be9ced8f3519d7bedd`, but the working tree contains extensive uncommitted changes and is not represented by that hash. Phase 21 optional-library review is the remaining numbered phase; no commit, deployment or schema migration was performed.

## 21 — Optional expert consultation library

Inspected the existing default-disabled read-only library, empty schema template and consent/access documentation. No additional media, quotes, identity claims or implementation were added. Existing synthetic access, missing-media and metadata tests passed: 5, one warning (`qa/final/21_expert_library_tests.log`); headless navigation into Expert and back to Live passed. Real consented playback, source-link design, timestamp verification and expert approval remain blocked. See `qa/final/21_expert_library.md`.

## Final regression after phase 21

`python -B tests/run_model_free_isolated.py`: 588 passed, 6 skipped, 92 subtests, 7 warnings in 19.53 seconds (`qa/final/21_final_model_free.log`). Final headless navigation/state smoke passed at all four selected widths (`qa/final/21_final_browser.log`), as did JavaScript syntax and the scoped whitespace check (one line-ending notice). The six release-report artifacts exist and their local Markdown links resolve. The final decision remains **NOT READY**; the post-phase-18 checks do not resolve phase 11, target-hardware validation or independent science.

## Independent fixbody runtime repair

The separate user-requested `fixbody.md` audit is documented in
[docs/fixbody_audit.md](docs/fixbody_audit.md). Its frozen baseline, controlled
software and actual-checkpoint CUDA comparisons, seven-record replay, browser
checks, and final regression evidence are under `results/qa/fixbody/`.
Shared masks, original-frame overlays, conservative damage evidence, lazy
diagnostic rendering, and bounded video jobs preserve the existing weighted
grading and checkpoints. Retraining notebooks were ignored.

The continuation isolates optional mask errors from weighted grading, rejects
malformed damage localization in UI/CSV/XLSX/PDF interpretation, and repairs all
eleven stale tests with actual registry/renderer contracts. Final regression:
1,199 passed, 12 skipped, zero failures, and 127 subtests. Raw records and original
seven-fish grading are preserved.

Software validation does not establish real-fish dimensional accuracy, crack
accuracy, calibrated width grades, representative live-camera throughput, or
expert policy approval. Phase 11 and the final NOT READY decision remain
unchanged.

## Independent qualitycheck optimization

The separate `qualitycheck.md` implementation is documented in
[docs/qualitycheck_audit.md](docs/qualitycheck_audit.md). Final CPU regression:
1,282 passed, 12 skipped, zero failures, and 127 subtests. The isolated browser,
52-page evidence PDF, and original-column export comparisons passed. The
matched one-parent recorded-output CPU replay improved 5.56x; this is not a
full original-inspection or real-camera throughput claim. Sampled geometry is
explicitly estimated and excluded from physical/width-grading claims.

This audit left Model 1, training, checkpoints, and operating grading policy
untouched and preserved concurrent Model 1/association edits. One ownership
test fixture was clarified while retaining its assertions. The audit did not
reload the GPU backend. These software
results do not resolve the existing independent science, calibration, expert,
or release-readiness requirements.
