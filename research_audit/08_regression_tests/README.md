# Regression record

| Check | Result |
|---|---|
| [Baseline isolated suite](../01_baseline/isolated.log) | 4,085 passed, 26 failed, 38 setup errors, 18 skipped |
| [Initial implementation, same tests plus audit cases](final_isolated.log) | 4,111 passed, same 26 failed and 38 errors by test ID, 18 skipped |
| [Final isolated suite](accepted_isolated.log) | **4,179 passed, 141 subtests passed, 18 skipped, 12 warnings, no failures or errors**, 189.54 s |
| [Focused ZIP and audit tests](zip_integrity.log) | 53 passed, including conflicting source hashes and sample counts |
| [Real model and ZIP checks](replays.log) | 23 same-photo requests and 14 ZIP inventories across development and acceptance, plus ten-fish and video checks |
| [UI contract](ui.log) | Node checks of the actual brightness, disclosure and CSV helpers passed |
| [Geometry parity](../05_geometry_and_masks/parity.log) | All 64 original-versus-batched comparisons passed |
| [Pixel cross-check](../05_geometry_and_masks/pixel_check.csv) | Eight masks independently matched, no shared samples |
| [Policy replay](../04_feature_contributions/policy_replay.csv) | 28 evaluations across frozen per-fish inputs, all production decisions reproduced |

Counts overlap. Do not add focused runs to the isolated total. The isolated runner copies source without model checkpoints and excludes opt-in model runs. The GPU replay is separate. The UI checks exercise actual JavaScript in Node with a minimal DOM. They do not establish pixel-perfect layouts, browser download behavior or real camera operation. Node syntax checks and Git whitespace checks passed.

## Why the test results changed

The first rerun retained the baseline failures. Several Node fixtures extracted individual functions from the frontend but omitted current dependencies. The damage fixture alone produced 38 setup errors from an undefined verdictReason. The fixtures now include the required event, status and region helpers. The history test follows the click through fishHistoryCell. Model-selection tests patch the registry at the upload endpoint's actual lookup site and verify performance and preview-token fields. The annotation review router now honors its supplied learning service while displaying an item, avoiding accidental use of a second service and missing checkpoint in isolated review.

The association replay now checks the active 0.25 / 0.50 / 0.25 head/body/tail policy and its optional-tail renormalization. The export test explicitly constructs the historical 0.25 / 0.60 / 0.15 policy for its existing 63% numerical example. Production weights were not altered to satisfy the tests. No tests were deleted or newly skipped.

## Coverage and limitations

New cases cover token, session, frame, model, threshold, ROI, calibration, protocol and mask invalidation, mutation isolation, cache timing, partial geometry, appearance under local and extensive yellow and reflections, damage uncertainty, archive levels and track identity. Existing tests exercise grading A/B/C, missing head or body, optional tail, verified major damage, visibility, neighboring masks, foreign support, occlusion, duplicate tracking, lock stability and selection safety. The synthetic inputs test the software rules. They cannot establish a real-world error rate for severe yellowing, cracks, scissors, reflective scales or occluded fish.

The old CPU environment encountered a DLL policy error during scikit-learn collection. The comparable baseline and final runs used the installed 3.14 interpreter. The warnings include third-party deprecations and intentional invalid-input tests. The earlier logs are retained for diagnosis. The acceptance result is in accepted_isolated.log.
