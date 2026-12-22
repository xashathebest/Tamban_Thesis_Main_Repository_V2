# Tamban quality inspection dashboard

[Open the before-and-after gallery](comparison.html) · [Test results and 75-file manifest](test-results.txt) · [Viewport measurements](viewport-checks.json)

**The final operator suite passed 834 tests and 43 subtests.** The dashboard ran against the application backend, a copy of the inspection database, installed model weights and an HP Wide Vision HD Camera. A physical handoff between two cameras and a conveyor run with real fish remain unverified. The broader repository suite also has research dependency failures described below.

## Design audit and changes

| Area | Observed operator problem | Implemented change |
| --- | --- | --- |
| Identity and navigation | Generic fish glyph, repeated shortcuts, limited space on laptops | Original fork-tailed sardine with lateral stripe and scan corners. Navy sidebar, mint selection, compact rail, grouped Tools, keyboard help and a mobile menu. The same mark appears at startup, on the browser tab and in printable reports. |
| Live Inspection | Start and stop were both visible, camera choice was buried and the idle feed dominated the screen | Device selection, preview and the current primary action are in the first row. Grade totals precede a bounded feed and latest inspection. Setup and viewer tools expand on demand. |
| Camera operations | A missing camera could look like a missing server. Testing camera framing could affect an inspection | Backend device discovery, driver-reported modes, rotate, reconnect, preview without inference, freeze status, fullscreen, zoom, pan, reset and region capture. Device changes are blocked until the worker stops. |
| Results and evidence | Repeated exports and a large technical section competed with fish records | One results heading, count, ID search, grade and decision filters, sort and 50-row pages. Details contain anatomy, measurements and grading evidence. Feature Monitor collapses. Older records can lack images. |
| History | Operators had little batch context and no efficient way to revisit groups of fish | Session cards with grade mix, name, batch, operator, notes, session IDs, dates, sort, record filters, cross-session selection and compact list payloads. Opening a fish fetches its full record. |
| Review | Provisional support and human decisions were difficult to trace | Filter flagged fish, Ungraded records, verified records or low detector confidence. Add notes and compare the original AI verdict with a human grade and audit history. Clearing a human grade requires confirmation. |
| Analytics | Operators had to distinguish frame activity, fish counts and grading outcomes themselves | Overview, Grades, Model evidence and Performance tabs. Date presets and ranges, model combination, source, session, grade and time zone constrain the saved-record scope. Supported marks open History and expose keyboard focus and tooltip text. |
| Exports | Separate controls could imply different scopes or launch duplicate work | A single context menu per workspace carries the scope into CSV, Excel, printable PDF and research ZIP where supported. The advanced session and column picker remains available. ZIP preparation exposes evidence modes, status, cancellation and a download link with measured size. |
| Settings and monitoring | Research controls competed with frequent operator actions | Camera, Display, Inspection, Models and System groups. Model weights, availability and guarded confidence controls remain accessible. Optional thumbnails, high contrast, mask opacity, label size, overlay choices and reset are available. The health panel samples hardware on demand and while visible. |
| Recovery and session completion | Lost connections could leave stale information visible. A reset could be confused with removing saved work | The dashboard hides live values during connection loss and requires a fresh server response. Reset confirms that records are kept. Completed sessions have a summary, examples, grade rates, common reasons and actions for review, flagged fish, reports and a new run. |
| Specialist tools | Branding diverged between dashboard and linked tools | Dataset Annotation, Research Annotation and Camera Capture retain their specialized workflows. These changes concentrate on branding, entry points and visual consistency. |

## Screenshot index

All 13 comparisons were captured in the browser. Desktop captures are 1600 × 1000 pixels at a 1280 × 800 CSS viewport. Mobile captures are 488 × 1055 pixels at a 390 × 844 viewport. The isolated copy includes a QA session, a renamed batch, a flag and a manual grade. No test verdict was submitted to the original inspection database.

| Workspace or control | Before | After |
| --- | --- | --- |
| Live Inspection | [Before](before-live.png) | [After](after-live.png) |
| Inspection results | [Before](before-results.png) | [After](after-results.png) |
| Analyze Media | [Before](before-media.png) | [After](after-media.png) |
| Inspection History | [Before](before-history.png) | [After](after-history.png) |
| Review Queue | [Before](before-review.png) | [After](after-review.png) |
| Analytics | [Before](before-analytics.png) | [After](after-analytics.png) |
| Models | [Before](before-model.png) | [After](after-model.png) |
| Operator settings | [Before](before-settings.png) | [After](after-settings.png) |
| Camera calibration | [Before](before-camera.png) | [After](after-camera.png) |
| Export | [Before](before-export.png) | [After](after-export.png) |
| Dataset Annotation | [Before](before-annotations.png) | [After](after-annotations.png) |
| Research Annotation | [Before](before-research.png) | [After](after-research.png) |
| Camera Capture | [Before](before-capture.png) | [After](after-capture.png) |

The live results comparison shows the idle state. The populated results capture below uses a real image analysis. The video capture documents a test earlier in the implementation, before the final placement of media controls.

[Populated results](after-media-results.png) · [Image evidence](after-image.png) · [Video test](after-video.png)

[Session summary](after-summary.png) · [Fish evidence](after-evidence.png) · [Human review](after-verified.png)

[Research ZIP](after-zip.png) · [Camera setup](after-setup.png) · [System health](after-health.png)

[Model evidence](after-features.png) · [Performance](after-performance.png) · [Collapsed sidebar](after-collapsed.png)

[Mobile inspection](mobile-live.png) · [Mobile menu](mobile-navigation.png) · [Mobile History](mobile-history.png)

[Mobile Analytics](mobile-analytics.png) · [Keyboard help](after-help.png) · [Server offline](after-offline.png)

## Counting and metric definitions

- **Unit of analysis** — One finalized record per session ID and track ID. Repeated observations of that identity count once. Equal track IDs from different sessions remain distinct. Analytics use the original automatic grade. A human decision is retained separately.
- **Accepted** — Class A, B or C. **Rejected** is a graded outcome. **Ungraded** is withheld from the graded count. Acceptance, rejection and Ungraded rates divide the respective counts by all finalized fish in scope. Grading coverage divides accepted plus rejected by that same total.
- **Throughput** — Unique fish divided by recorded active minutes. The dashboard withholds a scope-wide rate for partial sessions or missing activity measurements. Elapsed session duration includes the time between start and end. Pause suspends counting and active time, while Freeze holds the displayed image only.
- **Processing time** — Mean milliseconds across records with a stored fish processing time. The sample count accompanies the mean. Capture FPS, processing FPS and fish per minute describe separate measurements.
- **Reasons and evidence** — Reasons, positive defect findings and applied features are counted once per type per fish. Several findings may apply to one fish. Missing masks do not establish a physical defect. Raw anatomical detections, associations and presence are distinct. Comparison defaults to sessions with fish, with an option to include empty sessions.
- **Verification** — Detector confidence and weighted support are displayed as evidence. No model accuracy, precision, recall, F1 score or confusion matrix is inferred from these values.

## Verification record

| Check | Evidence and result |
| --- | --- |
| Automated operator tests | 834 passed and 43 subtests passed across 75 files in 85.80 seconds on the final build. The file list and summary are in [test-results.txt](test-results.txt). Node syntax checks and scoped Git whitespace checks passed. |
| Wider repository run | 4,465 passed, 141 subtests passed, 10 skipped, 5 failed and 1 collection error during implementation. Windows Application Control blocked the scikit-learn `_argkmin` DLL in the color, texture and feature evaluation tests. Two body shape study tests require pandas, which is absent. The wider run preceded the final chart and reconnection fixes. Counts overlap the operator suite. |
| Camera hardware | Discovered the HP camera by name. Tested preview, a 640-pixel wide feed, 1280 × 720 at 30 FPS, freeze and zoom. Start, pause, resume and stop used the same session identity. A selection request during inspection returned HTTP 409. No physical fish were counted in this camera test. |
| Camera failure paths | Test doubles covered two nonconsecutive device indices, release before switching, reordered names, busy or inaccessible cameras, unsupported modes, driver readback failure and connection loss after a frame. The preview discarded the last frame and released the handle. |
| Real server loss | Stopped the isolated backend. The UI went through Reconnecting to Server offline, disabled Start, hid current results and exposed Retry. Switching to History preserved the offline state. Restarting the server restored the 140 saved records without a page reload. History and Analytics were also exercised with no active camera stream. |
| Session and review | Edited a saved session and located the sole match for batch QA-12. Added a flag and review note. The test reviewer recorded Class B for a Class A fish. The original AI grade, separate human decision and audit entry were checked in the copy. The review UI exposes provisional evidence and provenance. |
| Counting and analytics | The archive contained 140 finalized fish, including 24 Class A, 1 Class B, 6 Class C, 0 Rejected and 109 Ungraded. The 31 accepted fish gave 22.1% acceptance and coverage. The Class A keyboard drill-down opened 24 matching records. Automated cases cover duplicate events, repeated IDs across sessions, restricted model and source scopes, recorded durations and missing data. |
| Media processing | Ran the existing image and video pipeline on local test media. The image produced three result rows. The short video test sampled two frames and returned ten rows. These observations verify processing and display, with no ground-truth or grading accuracy claim. |
| Results at scale | A 5,003-row browser fixture showed IDs 5,003 through 4,954 on page one, 4,953 through 4,904 on page two and three records on the last page. The fixture was used only for paging tests. |
| Export integrity | Selected fish from two sessions and checked CSV and Excel contents. The filtered CSV contained three matching rows. ZIP integrity checks covered quick grade and full evidence with 8 and 66 entries respectively. Duplicate Prepare clicks issued a single job. Checked cancellation, ready status, measured size and browser download. Automated report tests checked printable markup. Native Save as PDF was not completed. |
| Keyboard and display | Checked Escape, Alt+F, Enter on a chart category and persisted overlay changes. Alt+I controls inspection, Alt+P pauses or resumes, Alt+M opens Analyze Media. Shortcuts defer to text entry and dialogs. |
| Responsive layout | Five main views at eight settings produced 40 checks without page or main workspace overflow or off-screen controls outside intentional scroll regions. Widths were 320, 390, 768, 1024, 1280, 1366, 1440 and 1920 CSS pixels. The 1366 and 1440 checks used 125% and 150% CSS zoom. [Measurements](viewport-checks.json) include the dimensions and exclusions. |

## Modified components

Paths below are relative to `Thesis/sardinella-lemuru-ml/`, except the repository root dependency file and this report folder. This inventory covers the redesign work and excludes pre-existing worktree changes.

| Files | Responsibility |
| --- | --- |
| `frontend/index.html`, `frontend/app.js` | Application shell, page routing, status recovery, control integration, media, review, printable reports and shared dialogs |
| `frontend/tamban.svg`, `frontend/tamban-light.svg`, `frontend/tamban-dark.svg` | Favicon, loading screen, expanded and compact marks, light and dark report and application assets |
| `frontend/station.css`, `frontend/desk.css` | Layout, controls, navigation, focus states, responsive tables, dialogs, charts, empty and loading states |
| `frontend/station.js`, `frontend/operator-settings.js` | Camera discovery, preview and viewport tools, status, shortcuts, preferences, diagnostics and settings |
| `frontend/operator-desk.js`, `frontend/operator-results.js`, `frontend/operator-exports.js` | Session details, filters, evidence navigation, flags, notes, summary, result paging and export scopes |
| `frontend/history-analytics.js`, `frontend/analytics-workspace.js` | Session list, saved scopes, KPIs, accessible interactive charts, session comparison and record drill-down |
| `frontend/annotations.html`, `frontend/annotation-workspace.html`, `frontend/capture-only.html`, `frontend/tool-brand.css` | Linked tool branding and entry surfaces |
| `src/api/app.py`, `src/api/camera.py`, `src/api/operator_camera.py` | Device discovery and handoff, validated format and orientation, worker barriers, preview, camera lifecycle and optional evidence thumbnails |
| `src/api/operator_api.py`, `src/api/operator_records.py`, `src/api/database.py` | Validated metadata and notes, additive persistence, health, shared filters, review provenance and history queries |
| `src/api/live_audit.py`, `src/api/presentation.py`, `src/api/saved_analytics.py` | Compact evidence payload, overlay presentation and metrics from recorded evidence |
| `src/api/export.py`, `src/api/research_jobs.py` | Workbook identity and metadata, research archive status and byte size |
| `tests/test_operator_station.py`, `tests/test_operator_recovery_ui.py`, `tests/test_upload_evidence_ui.py` | New backend and browser regressions plus an updated assertion for bounded result pages |
| Root `requirements.txt` | Added Windows DirectShow discovery dependencies pygrabber and comtypes |
| `reports/operator_redesign/` | This audit, portable gallery, 44 screenshots, measurement data and test results |

## Deployment and limits

1. Use the project environment and existing dashboard launcher. On Windows the installed environment needs the two new camera discovery dependencies from the root requirements file. The application keeps existing grading, model selection, tracking and evidence pipelines. The database migration adds operator metadata and a separate notes table. Back up the live database before deploying a schema change.
2. Only one physical camera was available. Validate two-device switching, unplugging and replugging, target driver permissions, camera orientation and sustained performance on the intended inspection station. The camera catalog only exposes reported mode combinations. Hardware that does not enumerate them retains its defaults.
3. Pause assumes the conveyor is stationary. Tracking identity is retained and queued frames from the break are discarded. A moving belt could introduce unseen fish during a pause. The adjustable region controls framing and snapshot crops. Detection and grading continue to use the full frame. Counting configuration is shown from the backend.
4. New camera thumbnails are optional. Historical images, masks and telemetry are available only if retained. Previous and Next in saved evidence follow the loaded page. A thumbnail download uses the retained crop. Continuous video recording was not introduced. Display options include normal and high contrast.
5. Exports use the browser download destination. Research archive size becomes available after preparation. PDF uses browser print. The native PDF dialog, native browser zoom, real phones, simultaneous operators, hardware throughput under sustained production load and full assistive technology testing remain unverified.
6. The final UI checks used an isolated database and local browser. Test-only names, notes and manual decisions are confined to that copy. No model weights or grading rules were changed as part of this redesign.
