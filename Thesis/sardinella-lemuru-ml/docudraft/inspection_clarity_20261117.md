Crack inspection now has four explicit display modes, source-matched overlays,
clear measurement availability, and additional grading-readiness checks. The
changes preserve full-MobileSAM sampling, existing checkpoints, independent
headless rejection and the configured **70/15/5/5/5** weights.

Click **Crack Detection**, select a fish and use **Crack view**:

| View | Behavior | Actual-image screenshot |
| --- | --- | --- |
| Original | Original pixels without feature overlays | [Original](../results/qa/inspection_clarity_20261117/real_browser/inspection_original.png) |
| Crack mask | Selected fish in grayscale; background and other fish dimmed; localized bright red candidates | [Crack mask](../results/qa/inspection_clarity_20261117/real_browser/inspection_mask.png) |
| Crack candidates only | Dark background with candidate marks; fish texture, measurements and other feature layers suppressed | [Candidates only](../results/qa/inspection_clarity_20261117/real_browser/inspection_candidates.png) |
| Compare original vs crack overlay | Original on the left and processed inspection on the right; adjustable comparison split | [Compare](../results/qa/inspection_clarity_20261117/real_browser/inspection_compare.png) |

The selected fish defaults to one instance when enabling a feature; explicitly
selecting All remains supported. A real-image test found that automatic fish
selection could redraw the old checkbox state and undo the first click. The
handler now retains the requested toggle state across that redraw.

All grayscale/dimming work uses an offscreen display image. Original RGB pixels,
masks, measurements, predictions and grades are unchanged by view selection.
Crack strokes are clipped to both the owning fish and recorded candidate
support. Suspected candidates remain dashed red, validated candidates solid red
only with recorded provenance, and reviewed rejected candidates gray. A saved
location box without precise support is not promoted into a precise crack
trace in the inspection modes. Source-frame/owner mismatches withhold overlays.

Detailed evidence and candidate selection now sit in the existing right-hand
results panel. No detailed crack labels are drawn across fish. The panel
retains candidate extent, heuristic strength, validation, severity when
independently validated, raw measurements, exclusions and actual contributions.
Valid zero-candidate observations now say no retained candidates; they do not
claim unavailable evidence or prove crack absence.

Length/height follows the anatomical centerline in cyan; maximum transverse
width is yellow. Contrasting under-strokes and endpoint markers improve
visibility. Labels are placed in clear image background, with candidate
locations checked against all visible fish support and other labels. When
space is crowded, the colored length/width values remain in the side panel.
The UI distinguishes fin-inclusive silhouette width from supplementary Body
tissue evidence. Both photo and source-matched snapshot inspectors use the same
native coordinates. Live view choices open a frozen inspection snapshot;
physical-camera operation was not part of this verification.

Unavailable measurements are explicit in the panel and toolbar:

| Condition | Explanation and behavior |
| --- | --- |
| Clipped fish or incomplete analysis crop | Full endpoint-to-endpoint extent cannot be established. Reframe the complete fish. |
| Shared ownership pixels excluded | Full dimensions are withheld; valid visible-region surface features remain independent. |
| Overlapping/merged fish or failed ownership | The individual silhouette is uncertain. Neighboring pixels are not reassigned. Overlapping detector boxes alone do not invalidate an otherwise exclusive mask. |
| Per-fish segmentation unavailable | No individual MobileSAM source was recorded. Reanalyze with segmentation available. |
| Exclusive original source unavailable or stale | Matching frame, ownership and source pixels are required; the UI does not substitute bounding-box dimensions. |
| Unresolved profile or invalid geometry | Dimensions are withheld with the recorded profile or mathematical failure reason. |
| Retired whole-fish width method | Saved results from `whole_fish_native_centerline_normals_v1` require reanalysis; their known unreliable widths are not presented as current measurements. |

The current smooth-spine width method from the earlier repair remains the
numerical producer. The new readiness validator checks finite positive
dimensions, reciprocal H/W and W/L, median-versus-maximum consistency, width
against the recorded native transect (`endpoint distance + 1 pixel`), and
perpendicularity to the recorded unit spine tangent. Invalid size evidence is
excluded from grading even when a producer marked it reliable. Raw diagnostic
evidence remains traceable; a failed check does not fabricate a replacement.

Another safeguard prevents saved producer protocols being silently relabelled
as the active calibration protocol. Current source-bound methods pass; missing
or mismatched provenance cannot become grading evidence merely because the
configuration expects a newer method. Other valid features remain independent
when size fails.

Current calibration already matches the corrected whole-fish protocols. No
sampling formula or calibration reference data changed in this UI/readiness
update. Fresh CSV #21 and #23 analyses pass protocol, pixel, export and monitor
checks. Supporting features remain excluded for
`class_calibration_failed_acquisition_holdout_validation`, rather than a current
protocol mismatch. The existing whole-fish calibration built from 1,471
annotated fish and 12 verified learning examples still fails held-out approval:
size does not improve over its prior, and the crack/color/texture confidence
intervals include zero. Correct metrology alone does not approve grading.

An approved compatible calibration can use the existing weighted fusion to
resolve borderline support/margin cases. The positive fusion regression fits
an explicitly synthetic reference fixture and verifies this path, source
checks and preserved rejection; it is not an observed accuracy result.
No approval flag or score was forced in the real system.

Verification completed:

- **2,589 tests passed**, six skipped and 127 subtests passed.
- **58 browser fixture checks** passed, including pixel-exact Original,
  selected grayscale, dimmed neighbors, localized red pixels, comparison split,
  zoom/pan/fullscreen, safe label placement, retired-width suppression and
  explicit clipped-measurement messages.
- **14 real-image Chrome checks** passed on the retained 3840×2160 CSV #23
  source, including first-click activation, distinct modes, repaired widths,
  frozen-snapshot coordinates, unchanged grades, mobile layout and clearing
  stale results. This inspection required no additional inference requests.
- A readiness audit covers **29 real fish records** across five scenes. All
  **six available complete sizes** pass the consistency checks; all unavailable
  sizes have UI reasons. Native/normalized reliability agrees and failed
  calibrations remain excluded.
- Fresh inference on CSV #23 and CSV #21 passes eleven source-pixel/export/
  monitor checks per scene. CSV #23 remains two Class B, one Rejected and four
  Ungraded; CSV #21 remains six Ungraded. This update adds no supporting-grade
  contribution and makes no accuracy claim for those unlabelled inspections.

Fresh CSV #23 widths remain **425.5 px** and **417.5 px** for original fish 1
and 7. Their older 1,748/1,390.5 px values belong to the retired protocol.
Comparison screenshots use real fish pixels and recorded candidate locations;
they do not establish crack cause, severity or human grade correctness.

The idle local API was reloaded using its existing launch arguments and
environment after verification. Health, current served UI assets and the
inspection-history database were checked. Refresh the browser and reanalyze
results that used the retired width method. Historical records are not
rewritten into new measurements.

Evidence:

- [Validation summary](../results/qa/inspection_clarity_20261117/validation_summary.json), [pytest output](../results/qa/inspection_clarity_20261117/pytest-complete.log).
- [Browser fixture results](../results/qa/inspection_clarity_20261117/browser/anatomical_debug_browser.json), [real-image browser results](../results/qa/inspection_clarity_20261117/real_browser/anatomical_debug_browser.json).
- [Readiness audit with per-fish reasons](../results/qa/inspection_clarity_20261117/readiness_audit.json), [CSV #23 pixel audit](../results/qa/inspection_clarity_20261117/evaluation/csv23_pixel_qa.json), [CSV #21 pixel audit](../results/qa/inspection_clarity_20261117/evaluation/csv21_pixel_qa.json).
- [API reload verification](../results/qa/inspection_clarity_20261117/api_reload.json).

Reproduce from the project directory:

```powershell
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=tmp/inspection_clarity_verify
.venv/Scripts/python.exe tests/inspection_clarity_browser_smoke.py
.venv/Scripts/python.exe tests/inspection_clarity_real_browser_smoke.py
.venv/Scripts/python.exe -m src.evaluation.audit_inspection_readiness --output results/qa/inspection_clarity_20261117
```
