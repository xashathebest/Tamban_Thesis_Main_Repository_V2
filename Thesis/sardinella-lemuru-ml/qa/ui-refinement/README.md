# TAMBAN interface refinement

## Before and after

| Workspace | Before | After |
| --- | --- | --- |
| Live Inspection at 1366×768 | [Before](before-live-1366.png) | [After](after-live-1366.png) |
| Live Inspection at 1920×1080 | [Before](before-live-1920.png) | [After](after-live-1920.png) |
| Analyze Media at 1366×768 | | [Analyzed image and evidence inspector](after-media-1366.png) |
| Inspection History at 1366×768 | | [Saved sessions and fish records](after-history-1366.png) |
| Analytics at 1366×768 | | [Saved inspection analytics](after-analytics-1366.png) |
| Dataset Annotation at 1440 px | | [Annotation dashboard](after-annotation-1440.png) |

The baseline was captured from the working frontend before the redesign. Live and History screenshots used a local service with a copy of the inspection database. The Annotate screenshot used synthetic review records. The media screenshot shows a processed fish photograph.

## Operator changes

- Compact navigation remembers its collapsed state. One system status popover contains server, camera, model, and device details.
- Live Inspection groups controls above the camera. The automatic grade strip filters the results table. The latest fish shows its grade, support, and decision reason.
- Analyze Media has a file bar, a proportion-preserving viewer, and a resizable evidence inspector. Overview, Anatomy, Geometry, Surface, Color, Texture, and Grading tabs load the relevant evidence. Geometry distinguishes measurement scope, calculated values, and grading use.
- The Feature Monitor shows configured policy weights, calculated and eligible counts, and utilization. Expanded component details show recorded effective weights, contributions, calibration, and exclusions when available.
- History uses a session list and a records table with a docked inspector. Analytics uses saved observations for grade distribution, completion trends, processing latency, utilization, and Ungraded reasons. Automatic grading coverage is automatically graded fish divided by completed inspections.
- Model cards distinguish configured checkpoints from loaded models. The annotation library shares the green palette and compact control sizes. Reloading a saved annotation after a version conflict now fetches the current revision.

## Removed or relocated

| Previous presentation | Current location |
| --- | --- |
| Permanently visible server, camera, model, and device badges | Header status popover |
| Repeated grade totals and grouped result containers | One automatic grade strip and a filterable fish table |
| Manual grade labels and repeated provenance copy in the normal inspection readout | Review Queue, Advanced Research, and existing evidence exports |
| Long evidence blocks on the main surface | Seven inspector tabs, technical disclosures, and snapshot details |
| Separate research and diagnostic controls in the inspection flow | Feature Monitor details, Advanced Research, and Runtime diagnostics |
| Long history evidence lists and repeated export controls | Selected-fish inspector and session export menu |

## Modified files

| Area | Files |
| --- | --- |
| Shared tokens and workspace | `frontend/design-tokens.css`, `frontend/styles.css`, `frontend/workspace.css`, `frontend/index.html`, `frontend/app.js` |
| Results and Feature Monitor | `frontend/operator-results.js`, `frontend/operator-results.css` |
| Viewer and evidence | `frontend/viewer-ui.js`, `frontend/viewer-ui.css`, `frontend/inspection.js` |
| History and Analytics | `frontend/history-analytics.js`, `frontend/history-analytics.css`, `src/api/app.py`, `src/api/database.py` |
| Dataset Annotation | `frontend/annotations.html`, `frontend/annotations.js`, `frontend/annotation-workspace.css` |
| Browser regression coverage | `tests/navigation_qa_smoke.py`, `tests/body_width_browser_smoke.py`, `tests/annotation_library_browser_smoke.py` |
| Automated regression coverage | `tests/test_anatomical_debug_ui.py`, `tests/test_anatomical_verification_ui_export.py`, `tests/test_history_performance_qa.py`, `tests/test_main_view_mask_toggle.py`, `tests/test_model_selector_ui.py`, `tests/test_sam_features_ui.py`, `tests/test_session_totals_ui.py`, `tests/test_upload_evidence_ui.py` |

The redesign uses existing inspection, model, annotation, and export paths. History and Analytics have additive, read-only API response fields for session counts and saved chart data. Existing workspace backend and research changes were retained.

## Verification

| Check | Result |
| --- | --- |
| Focused Python test suites | 247 passed, including camera lifecycle, session totals, evidence, model selection, and export tests. Four subtests passed. |
| JavaScript syntax and Git whitespace | Passed. |
| Navigation, Settings, and layout | Chrome passed keyboard navigation, modal access, camera control states, and page-level overflow checks at six viewport sizes. |
| Physical camera and model selection | An isolated CPU run opened the camera, decoded the processed live feed in Chrome, stopped cleanly, and loaded the Faster R-CNN checkpoint through the Model page. A separate GPU-configured start exited during camera acquisition. |
| Live results and Feature Monitor | 16 Chrome checks passed for automatic grade counts, filtering, search, sorting, lazy evidence, viewport selection, and utilization. |
| Real image analysis | Nine fish returned. Verified inspector tabs, fish selection, masks, zoom, crack comparison, snapshot inspection, collapse, and fullscreen. Deterministic tests also verify original-frame evidence gating. |
| Real video upload | A three-frame MP4 completed in the browser. The sample returned zero detected fish. |
| History, analytics, and inspection exports | Passed browser checks for session search and filtering, automatic-grade PDF provenance, CSV selection, and saved analytic trends. A separate width-evidence fixture produced CSV and a printable 60-page PDF. |
| Annotation and research exports | All 12 isolated Chrome checks passed, including editing, zoom, object approval, undo and redo, polygon editing, conflict recovery, saved versions, JSON, and training ZIP downloads. |

## Remaining UI constraints

- Live color, texture, and detailed geometry use the snapshot inspector. Texture shows recorded values.
- Overlays require frame-aligned evidence with matching fish ownership. Older records can have measurements without drawable overlays, or omit thumbnails and utilization records.
- Saved charts use up to 500 timestamped observations. Session search and date filtering cover the 1,000 most recent sessions exposed by the existing API limit.
- Operating throughput is available while the runtime reports it. Saved records may lack active operating duration.
- End-to-end conveyor tracking and sustained frame rate depend on camera setup, footage, and the installed checkpoints. The verification exercises representative workflows and bounded samples.
