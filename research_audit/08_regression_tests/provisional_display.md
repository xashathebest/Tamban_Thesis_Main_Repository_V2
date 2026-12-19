# Ungraded verdict display checks

19 December 2026

The primary verdict stays **Ungraded**. A smaller badge shows the recorded class and its weighted support to two decimals. Operators can open the fish details for the recorded primary reason and any other blocking codes. The display reports **Provisional grade unavailable.** when the grade or score is missing, the score is invalid, or the evidence belongs to a different identity. A recorded zero is valid. The display never ranks class scores to construct a prediction.

The live tracker replaces the provisional fields together on a fresh grading observation. A new session, a reassigned identity, or a locked verdict cannot inherit an earlier suggestion. Uploaded video replay uses the saved decision for the confirmed track and the position of that track in each sampled frame. This is a track summary, not an independent prediction for every frame. The grade control hides the secondary label with the primary grade. Research records retain the original evidence.

## Verification

| Run | Outcome |
| --- | --- |
| Checkpoint-free isolated suite | 4,355 passed, 19 skipped, 141 subtests passed, 12 warnings |
| Focused application suites, including the final UI adjustments | 918 passed, 47 subtests passed, one deprecation warning |
| Provisional display suite in the working repository | 22 passed, including the optional recorded-archive test |
| Offline headless Chrome | All 19 checks passed at each verified viewport width of 1,366 and 412 CSS pixels |
| JavaScript syntax and Git whitespace checks | Passed. Git reported line-ending normalization warnings for two existing files. |

The runs overlap. The isolated runner copies source without checkpoints and without the supplemental research archive. The working-repository test compared all seven recorded Ungraded observations from the December 6 archive ending in `095544` against the browser display and tabular export. A separate read-only check of both December 17 archives ending in `071233` and `071541` found one Class A, three confirmed missing-head rejections and no provisional badges on the four finalized observations in each archive. These are the same four fish.

Tests exercise all four provisional classes, unavailable or malformed evidence, low and zero support, uncertain head identity, additional reasons, live updates, session resets, locks, single counting, swapped video detection order, overlay visibility, and export round trips for CSV, Excel and all three research ZIP levels. Chrome exercised the application DOM and CSS with fixtures. The camera overlay was tested with OpenCV fixtures. No physical camera or conveyor was operated for this change. Archive agreement does not establish grading accuracy against human labels.

## Reproduce

From `Thesis/sardinella-lemuru-ml` with Python 3.14, Node.js and Chrome installed, run the following commands.

```powershell
py -3.14 -B -m pytest -p no:cacheprovider -q tests/test_provisional_display.py
py -3.14 -B tests/provisional_browser_smoke.py
py -3.14 -B tests/run_model_free_isolated.py
```
