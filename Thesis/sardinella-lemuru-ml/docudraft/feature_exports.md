# Feature exports

Analyze Media CSV and PDF exports now include explicit feature measurements and scoring evidence for Model 2, size/H-W, crack candidates, HSV/color, and texture. History CSV/Excel exports include the same fields through **Include feature measurements and grading evidence**, checked by default. Uncheck it to export only your individually selected fields; **Export all evidence columns** includes feature fields automatically.

Each feature exports its recorded raw measurements, calculation and validation status, configured/effective/applied weights, actual class contributions, exclusion reason, method, and measurement scope. Readable columns include native length/width and both ratios, candidate count/extent/area, hue/saturation/brightness and color proxies, and GLCM/LBP/edge statistics. Complete raw feature dictionaries retain additional measurements.

Excel also includes a filterable **Feature Measurements** sheet with one measurement per row. PDF includes a **Feature Measurements and Grading Contributions** section for every fish. Existing grading, selection/filter behavior, formula-safe spreadsheet handling, and trailing diagnostic columns are preserved.

Exports use recorded evidence without re-running models or changing grades. Missing measurements remain blank with an unavailable status; a measured zero remains zero. Failed size/crack calibration does not remove their raw measurements or give them grading weight. Candidate extent is not labeled confirmed fracture length. Body-window dimensions and whole-fish dimensions retain their distinct measurement scopes.

Examples generated from the saved nine-fish annotated-photo inspection:

- [CSV](../results/qa/feature_exports_20261115/example-features.csv)
- [Excel](../results/qa/feature_exports_20261115/example-features.xlsx)
- [Example audit](../results/qa/feature_exports_20261115/example-audit.json)

Validation includes numeric CSV/XLSX roundtrips, frontend/backend field parity, zero/missing/protected/diagnostic-only cases, consistent ratio denominators, and the actual Analyze Media CSV/PDF handlers in desktop/mobile Chrome. Browser export checks made no inference/history requests and preserved the original grade evidence. The historical export dialog was also checked in Chrome, including default feature selection and custom-field opt-out. Results: [browser checks](../results/qa/feature_exports_20261115/browser/anatomical_debug_browser.json), [full regression suite](../results/qa/feature_exports_20261115/full_suite.xml).

The full suite passed **2,468 tests**, with **6 skipped** and **127 subtests passed**. All **12 browser export checks** passed. The real nine-fish examples contain 76 columns, including 74 feature fields; color contributes on three decisions, while unvalidated size/crack measurements retain zero grading use.

Restart the backend and refresh the page to load the new export fields. Existing saved inspections export whatever feature evidence they contain; missing historical measurements are not reconstructed.
