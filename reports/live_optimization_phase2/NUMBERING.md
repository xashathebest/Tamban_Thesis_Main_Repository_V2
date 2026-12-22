# Why Fish #700 could appear after a few passes

The number beside a fish must describe its completed inspection within one session. A tracker also needs temporary keys for every candidate, including one-frame detections, uncertain assignments and fish that never cross the counting line. The candidate verifier increments its private key at creation. A stop or camera calibration can reserve another range to prevent collisions. Neither operation represents an inspection.

## What was actually reproduced

| Evidence | Completed | Highest internal key | Operator numbers |
|---|---:|---:|---|
| Historical December 12 session | 3 | 705 | 1 through 3 derived in recorded order |
| Fresh 30-minute baseline | 58 | 2,790 | 1 through 58 stored |
| One-hour recorded-video replay | 109 | 5,576 | 1 through 109 stored |
| Synthetic 750 transient detections plus 30 crossings | 30 | 780 | 1 through 30 stored |

The replay's live total, grade counts and SQLite rows agreed. Every saved number occurred once and matched its label. The video loops, so this checks numbering consistency. Only the controlled trials have a known number of crossings.

The snapshot selector used the track key from `fishZoomId` as its label. It refreshed only when the keys changed, so the wrong label could persist after a crossing. The zoom detail row, secondary viewer, diagnostic messages and some export and history views also displayed track keys as fish numbers. Some archived records already contained those labels. The available records do not establish how many crossings the scanner saved during the reported 30-fish trial.

A read-only check of the consolidated database verified consecutive labels for all 140 inspections across 32 sessions. The running dashboard returned Fish #1, #2 and #3 for tracks 669, 692 and 705 in the December 12 session.

## Repair and verification

- Live selection, lookup, mask ownership, durable review, diagnostic references and retry deduplication retain their technical keys. Labels use the assigned `fish_number`. A pending fish says Analyzing. The picker invalidates on a label change even if the selection key stays constant.
- The live manager confirms a directional crossing with the configured hysteresis and confidence before allocating one number. A brief loss, a redraw, a late grade or a retry does not allocate another. Reset Session starts again at 1. Stop Inspection closes the session. Starting a new inspection also starts a new sequence.
- For older sessions lacking a number, a read-only view orders all completed rows by UTC time and then track key for ties. Existing numbers are reserved. The projection is marked `fish_number_source=legacy_session_order`. Filters, pages and single-record selections use the same numbering. Manual review keeps the original unnumbered source label in SQLite. Raw keys remain accessible separately in technical exports.
- The old three records remain three historical records. Their box similarity alone cannot establish whether they depict one specimen. There is no retroactive merging or deletion.
- Analyze Video now numbers the confirmed set once after dropping tentative tracks. Playback boxes, snapshot owners and part parents use the same mapping. Candidate and source detection IDs remain in the evidence. This mode estimates unique fish in sampled frames and does not claim a conveyor count.

`tests/test_operator_numbering.py` sends each crossing twice to an isolated SQLite database, reads compact history, CSV, XLSX and both ZIP formats, and resets while the identity generator is still above 700. The test also checks mixed legacy records and a reviewed record. `tests/provisional_browser_smoke.py` checks the actual desktop and phone DOM at 1366 and 412 CSS pixels. It keeps key 1487 selected when the text changes from Analyzing to Fish #1, then exercises 30 large keys and clears the picker. `exports.csv` records HTTP checks on the V2 backend.

If a browser tab predates the repair, refresh it. Start a new evaluation with **Reset Session**, confirm the reset, and use **Start Inspection**. Verify the completed total against the grade buckets and the saved session. If the completed total itself rises without crossings, retain that session ID and the lightweight diagnostics. That would be a different failure from the label defect reproduced here.
