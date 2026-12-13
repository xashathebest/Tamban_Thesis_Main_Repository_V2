# Live saved-inspection analytics

The previous view fetched data only on its first visit, loaded up to 1,000 sessions into a native dropdown, displayed individual times without seconds, and ordered mixed-offset timestamps as text. Event enrichment could overwrite the original completion timestamp. These issues are corrected in the existing app.

The existing Analytics view now polls `/api/analytics/sync` every 1.5 seconds while visible. It uses the transactional inspection-change journal, not camera frames or preliminary predictions. An unchanged cursor returns a small response without reading fish history or redrawing charts. A changed cursor returns summaries and the newest 15 inspections from one SQLite read transaction. These changed snapshots stream saved records in batches; their cost still grows with the selected history. Eight recent snapshots are cached. Polling pauses when navigating away or hiding the page, aborts superseded requests, and retries failed requests with backoff. Saved results remain visible during outages. A new server epoch forces synchronization after restart.

The persistence key remains `(session_id, track_id)`. The real tracker and existing finalization/enrichment rules still determine when records are created or updated. No model weights, grading thresholds, or classification rules change. Late updates replace an inspection's evidence and grade without changing its original completion timestamp. An additive timestamp-order index is the only schema addition; reading history does not rewrite old timestamps.

New completion timestamps use UTC with microseconds. Analytics defaults to Asia/Manila and offers UTC and the browser's timezone; a choice is retained locally. Dates, individual times with seconds, filters, history drill-downs, and filtered CSV/Excel exports share that timezone. Old timestamps with offsets retain their original source values. Legacy timestamps without an offset have no recoverable timezone and are interpreted using the server's configured operator timezone (Asia/Manila by default), consistently across display zones; this assumption is exposed in API scope metadata. `FISH_OPERATOR_TIMEZONE` configures the server fallback. Windows can use Manila and UTC without an installed IANA database; other zones require `tzdata`.

The six total cards use unique saved inspections and the existing original AI final grade, including Ungraded. Human reviews remain separate. Current Session Inspections counts the current session within the selected filters; Completed Inspection Events equals the selected total. Inspection Rate uses recorded active capture minutes and is unavailable for partial scopes or missing active-time telemetry. Processing time uses recorded per-fish durations. Missing confidence, parts, thumbnails, or performance values are not estimated.

Live activity shows 60 minute buckets, including known zero buckets; total cards still include all records in the selected scope. Hourly, daily, weekly and monthly activity and grade trends share filters. Session selection is searchable by identifier or local ISO date and paginated in batches of 25. Refresh preserves grade/date/session choices. The latest table opens existing saved evidence; View All opens filtered history. Filtered CSV requires one session to preserve its grading-rule context; Excel supports multiple sessions. Existing history session exports continue to export the complete saved run, as their controls state.

## Verification

Run model-free checks from the project root:

```powershell
python -m pytest -p no:cacheprovider tests/test_live_analytics_sync.py tests/test_database.py tests/test_saved_analytics_dashboard.py tests/test_session_history_analytics.py tests/test_analytics_workspace_ui.py tests/test_session_workspace_ui.py tests/test_event_persistence.py tests/test_event_persistence_integration.py tests/test_tracking_confirmation_domain.py tests/test_session_lifecycle_qa.py tests/test_historical_export_qa.py tests/test_export_selection_qa.py -q
python tests/analytics_live_browser_smoke.py
```

The browser smoke test requires Chrome and Python `websockets`. It starts an isolated server and temporary SQLite database, drives real `TrackingManager` line crossings through the application's ordered persistence listener, and verifies the actual Analytics view. It checks repeated frames, all grades, timestamp ties, session/grade filters, bounded search, evidence, camera-status changes, server outages/restart, reload persistence, and mobile table layout. Artifacts are written to `Thesis/tmp/analytics_live_smoke/`. Test-only endpoints live exclusively in `tests/analytics_live_browser_server.py`.

This verifies the tracking-to-browser integration with fixture grading results. It does not run YOLO inference or a physical camera. Restart a previously running dashboard backend to load these Python changes; then reopen Analytics.

## Implementation map

- `src/api/domain.py` and `inspection_time.py`: completion timestamps and timezone conversion.
- `src/api/database.py`: timestamp preservation, precise ordering, scoped revision synchronization and bounded session search.
- `src/api/app.py` and `saved_analytics.py`: synchronization API, grade/metric definitions, activity windows and filtered exports.
- `frontend/analytics-workspace.js` and `.css`: existing Analytics view, polling, latest table, filters and responsive charts.
- `frontend/app.js` and `session-workspace.js`: existing live-status integration, saved evidence and history drill-downs.
- `tests/test_live_analytics_sync.py`, `analytics_live_browser_server.py` and `analytics_live_browser_smoke.py`: persistence/API regression coverage and isolated tracking-to-browser verification.
