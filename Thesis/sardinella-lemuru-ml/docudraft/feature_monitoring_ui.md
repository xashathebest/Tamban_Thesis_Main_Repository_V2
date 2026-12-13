# Analyze Media feature monitoring

The results dashboard now includes a compact six-feature overview and a per-fish monitor. It uses existing backend diagnostic records; it does not run inference, recalculate grades, modify thresholds or write reviews. Refresh the dashboard to load the new assets.

The overview counts all fish in the selected source, independently of the grade filter. Each feature shows how many fish calculated it, passed validation and actually used it. Expand a fish to see a stage matrix, model-only versus final AI results, and expandable measurements for Model 2, size/H-W ratio, surface patterns, HSV, texture and MobileSAM. Configuration alone never establishes successful operation.

## Stage and status semantics

- **Calculated:** numerical measurements or Model 2 evidence are recorded. Zero surface candidates is a calculated result, not missing data. Partial or failed calculations can remain visible without becoming eligible.
- **Validated:** the matching feature protocol passed the scoring engine's eligibility checks. Model 2 requires its essential anatomical evidence. This is an operational check, not a claim of biological accuracy or comprehensive dataset validation.
- **Applied to grading:** the engine recorded use of the weighted mixture and this component's effective weight/contribution. A validated feature can remain unapplied because anatomy is uncertain. Model-only scoring is shown separately, with Model 2's actual 100% weight when appropriate.
- **Active:** recorded evidence passed the applicable checks. **Unavailable:** evidence was not retained or could not be calculated. **Unreliable:** measurements exist but did not pass eligibility/calibration. **Disabled:** an explicit runtime policy/producer state disables the feature. **Error:** a reported error or contradictory diagnostic state exists. Unknown historical stages say **Not recorded**.

An inconsistent application is labeled **Reported**, with an error explanation, and is excluded from successful-use counts. Raw backend values remain visible. Checks cover ineligible weighted evidence, failed calibration receiving eligibility, contradictory measurement-producer reliability, missing weights/class vectors, incorrect weight-times-evidence products, contradictory actual-use flags, actual contributions on an unapplied mixture, weight totals and component-sum disagreement.

## Mask scope and visual evidence

Mask approval has three separate scopes: reviewed whole-fish pixels, exclusive Body-window engineering checks, and independent Head-integrity geometry checks. Approval of one does not approve the others. For example, ambiguous Body ownership can block quality features while the backend's independent Head-integrity checks still validly reject a fish. Stale masks and recorded owner mismatches do not pass the monitor's scope checks.

Body-window texture is matched to its own producer, rather than to an older whole-fish texture record. Thus a measured Body-window feature is not falsely flagged just because a separate legacy extractor was unavailable.

Diagnostics display raw metrics, configured/eligible/applied weights, class vectors, actual weighted contributions, calibration results/reference ranges, source scope, exact exclusion reasons and recorded counterfactual influence. Color meters use actual recorded pixel fractions. Geometry diagrams use retained backend silhouettes/centerlines/width axes and label their estimation/scope. They do not reconstruct missing tissue or certify segmentation.

Mask, anatomical-measurement and surface-candidate buttons open the existing source-aware viewer with the relevant layer selected. A crack overlay is unavailable when no localized candidate was retained. Native surface overlays and canonical Body-window scoring have distinct protocols; neither is presented as verified crack causation.

## Updates and performance

Image/video completion and existing live-camera polling already feed the shared result renderer. The monitor updates from those same observations without new polling or inference calls. It reflects returned diagnostic snapshots, not speculative progress through backend stages. Expanded feature sections survive refreshes within the same source scope. New/empty analyses replace old counters. Details and visualizations are built lazily when expanded.

The module presents raw AI decisions. A saved operator correction is not attributed to supporting-feature influence. Model-only/final results and grade-change counts are taken from the recorded scoring decision; no new classification is computed in JavaScript.

## Verification

Artifacts are under `results/qa/feature_monitor_20261112/`:

- `software_checks.xml`: full regression run **2,398 passed, 6 skipped, 127 subtests passed**.
- `active_policy_checks.xml`: **86 focused checks** for monitor states, active weighting and existing UI/export contracts, including the final Head-integrity scope regression.
- `anatomical_debug_browser.json`: **25 Chrome checks**, including visible desktop/mobile layouts, stage separation, lazy details, raw weights, geometry/color visuals, overlay actions, automatic image/video/live refresh paths, disclosure preservation, empty-state clearing and inconsistent-use warnings. The fixture is synthetic and writes no reviews; it tests UI behavior, not model accuracy.
- `anatomical_debug_desktop.png` and `anatomical_debug_mobile.png`: rendered UI captures. The stage matrix retains visible headers and horizontal scrolling on narrow screens.
- `real_response_audit.json`: read-only replay of actual backend responses. The nine-fish live response has five calculated/eligible color and texture results, but only three applied mixtures; size and surface measurements do not pass calibration. Three other reviewed-photo responses cover 18 fish with no unexplained monitoring contradictions after separating Head-integrity and Body-quality mask scopes. No neural models were rerun for this UI replay.

The existing limitation remains visible: size and surface grading calibration failed validation and is excluded. The monitor does not enable those features or claim the complete 70/30 mixture is validated.

Reproduce the focused selector checks and browser smoke:

```powershell
python -m pytest tests/test_feature_monitor.py -q
python tests/feature_monitor_browser_smoke.py
```
