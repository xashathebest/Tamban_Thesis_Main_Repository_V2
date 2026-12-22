# Implementation map

Paths below are relative to `Thesis/sardinella-lemuru-ml/` unless indicated. Git baseline `db40a42`. The training data, trained weights, historical event payloads, annotation assets and original checkout remain in place.

## Launch, checkpoints and dependencies

| File | Change |
|---|---|
| `../../requirements.txt` | Install the tested LAP wheel with ordinary runtime dependencies. |
| `requirements-bytetrack.txt` | Match LAP 0.5.14 in the tracker-specific installation. |
| `run_dashboard.ps1` | Show the working directory, actual interpreter, CUDA availability and LAP discovery. Preserve explicit environment selection. |
| `configs/active_model.json` | Select the verified YOLO26s V3 segmenter in place of the persisted EfficientNet selection. |
| `models/MODEL_REGISTRY.json` | Correct architecture and display name for the trained segmentation checkpoint. |
| `src/api/__main__.py` | Enforce one standard Windows dashboard launcher per database even on different ports. Respect existing LAN and TLS safeguards. |
| `src/api/annotation_review.py` | Support an inspection-only pause for auto-scheduling and eager reference preparation. Preserve annotation saving, on-demand access and normal training paths. |
| `src/inference/model_registry.py` | Report stale or incompatible selection state. |
| `src/inference/yolo_quality_model.py` | Avoid unrelated checkpoint substitution. Omit redundant live debug mask serialization while preserving grading and source evidence. |

## Tracking, live pipeline and persistence

| File | Change |
|---|---|
| `src/inference/yolo_fish_detector.py` | Expose frame detection index and native tracker identity to the physical identity layer. |
| `src/inference/candidate_verification.py` | Reject stale times, recover short losses, distinguish continuous capture from outages, confirm directed travel and retain source-bound corroboration. |
| `src/api/domain.py` | Separate logical identity, tentative/active/lost state and operator sequence. Arm crossings, update one event on late evidence, lock final grades, pause active time during interruptions and construct decision audits. |
| `src/api/camera.py` | Warm models, handle reopen and recovery on one acquisition owner, preserve the tracker, prioritize eligible observations, consume source-bound results, fence reset, retain strong evidence and synchronize overlays. |
| `src/api/live_quality.py` | Run a single full-frame quality batch on original pixels with all association neighbors. Return measurements to the state owner. |
| `src/inference/frame_diagnostics.py` | Allow one-use native surface evidence in the live worker. |
| `src/inference/surface_evidence.py` | Avoid an unnecessary cache deep copy when only one consumer needs the result. |
| `src/api/raw_preview.py` | Pace the shared latest-frame preview and clear stale state. |
| `src/api/runtime_diagnostics.py` | Reset per-session frame counters without adding an unbounded buffer. |
| `src/api/live_audit.py` | Add compact live evidence and structured rotating JSONL diagnostics. Bound the queue at 256, recent messages at 120 and file size at 4 MiB plus four backups. |
| `src/api/app.py` | Enforce V2 paths, expose loaded and selected identities, serialize control actions, drain and rotate sessions, guard stale status, provide diagnostics, preview/pin export selection and offload expensive file generation. |
| `src/api/database.py` | Guard retries, grade locks and operator numbers. Record the prepared session configuration and expose historical choices including empty sessions. |
| `src/api/export.py` | Carry operator and persistent identifiers, decision evidence and executed configuration into CSV and Excel. |
| `src/api/research_export.py` | Add session-aware operator numbers, audit and execution metadata to research records. |

## Dashboard

| File | Change |
|---|---|
| `frontend/index.html` | Add Start, Stop, confirmed Reset, active models, tracker warning, session, performance download and export scope controls. |
| `frontend/app.js` | Protect UI state across reset and reconnect, avoid expensive unchanged rendering, use current measurements and pinned session IDs and bound stream reconnects. |
| `frontend/operator-results.js` | Distinguish analyzing, provisional and completed data, counts, labels and grade detail. |
| `frontend/session-workspace.js` | Preserve the operator label when printing the saved PDF. |
| `frontend/workspace.css` | Wrap controls and session context in the existing blue dashboard, including narrow displays. |

## Tests and audit assets

| File under `tests/` | Coverage or expectation changed |
|---|---|
| `test_live_stability_audit.py` | Synthetic motion, real ByteTrack, stale capture, generation boundaries, event replay, historical scopes and checkout isolation. |
| `test_live_worker_integration.py` | Real worker loop with controllable camera/model, blocked grading, camera reopen, session rotation, owner release, timer, measurements and diagnostics. |
| `dashboard_status_smoke.py` | Isolated Chrome, actual status polling, cancellation, confirmed reset, stale replies, pagination, manual review, repeated views, render timing and six viewport checks. |
| `test_annotation_review.py` | Test both enabled and paused scheduling with a mocked learning service and retry after a competing writer. |
| `test_camera_lifecycle_repair.py` | Bounded camera recovery, release and owner lifecycle. |
| `test_dashboard_launcher.py` | Match dependency pins while preserving explicit launch choices. |
| `test_feature_monitor.py` | Live feature readout and measured component reporting. |
| `test_grade_locking.py` | Preserve automatic grade locks and supported update paths. |
| `test_historical_export_qa.py` | Verify explicit saved-run export selection and identifiers. |
| `test_live_feature_grading.py` | Paired same-anatomy live frames isolate the effect of eligible native crack evidence. |
| `test_live_overlay_presentation.py` | Verify analyzing versus assigned numbers and finalized display. |
| `test_model_switch_safety.py` | Make the simulated status response support the live control signature and verify the starter thread returns successfully. |
| `test_model1_direct_rejection.py` | Protect locked grades in intermediate rejection overlays, counters and SQLite. |
| `test_provisional_display.py` | Provisional support and operator label behavior. |
| `test_session_lifecycle_qa.py` | Session start, stop and rotation response contracts. |
| `test_session_totals_ui.py` | Completed totals stay separate from active detections. |
| `test_stop_timeout_qa.py` | Control response and pending persistence safety. |
| `test_tracker_backend_qa.py` | Real LAP pin and backend state. |
| `test_tracker_warning_ui.py` | Actual backend and visible warning, including fallback reason. |
| `test_upload_control_ux.py` | Live controls remain reachable alongside upload workflows. |

The repository-root `reports/live_stability_audit/` contains the scripts, frozen measurements, comparison tables, test evidence and procedure described in [the audit](README.md). No training, data migration or cleanup script was run.

