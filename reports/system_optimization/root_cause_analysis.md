# Root cause analysis

## Independent rejection on live tracks

The anatomical classifier can establish physical Head absence from eligible native geometry and publish Rejected with a blank numeric support field. That is correct because no calibrated rejection score exists. The generic track lock previously rejected every verdict lacking a number. It also relied on normal temporal readiness, which requires Head classification evidence in Tail-optional mode. Those conditions were incompatible with a genuinely absent Head.

Live geometry now has its own corroboration window. Two independent qualifying source frames are required under the existing defaults. Duplicate pixels do not satisfy the second observation. A contradictory usable observation clears the window. The domain accepts the completed decision with a blank score and retains its distinct source in the dashboard and exported grade.

## Head predictions and ownership

The raw detector evidence recorded in the archive begins at 0.25. Fish 2, 4, and 7 showed no retained Head box with most of its area inside the parent rectangle. The available traces do not separate a true network miss from an output below the retained floor. The existing high-resolution retry produced no qualifying Head for fish 2 or 7. Fish 7 had boundary contact. The system preserved the existing Rejected Body evidence on fish 4 and did not turn that signal into an unsupported physical rejection.

The retry previously decided pixel ownership from the detection rectangle. Where Model 2 supplies a polygon, the updated retry measures actual owned and foreign pixels in that polygon. The shared assignment solver can consider modest box spill when the real polygon has strong exclusive support. Neither path lowers the detector threshold or fabricates a part. The sample did not establish a net gain in accepted Head detections.

## Supporting features and latency

Whole-fish clipping withholding was being mistaken for whether visible body or surface measurements were available. The scoped measurement and experimental fusion from the preceding implementation preserve that difference. In the validated default configuration, the live pipeline still computed Body, whole-fish, HSV, and texture diagnostics even though no supporting calibration could score them. These diagnostics now defer in the live profile when the policy has no usable feature model. Ownership and physical-rejection evaluation remain active.

The fusion function recursively copied every mask overlay and coordinate list before scoring. It now copies the decision and the mapping paths it modifies. Replaying the profiled archive reduced the measured fusion stage from 2,980 ms to 34 ms. Detailed native metrology remains the larger time cost.

## Data, learning, and operator reliability

Whole-fish grade labels do not verify specific defects or proportions. The held-out cohort also lacks Class A and has one Class B instance. Available training records do not certify independence for the deployed checkpoints. Geometry-only learning has one ready reference group represented by one Rejected case in the current bank, below its minimum of three independent neighbors.

The launcher documented at the application root was missing. The review-only analytics delta also treated the derived `finalized_at` field written during review as a change to grade evidence, causing unnecessary rescans. Both paths were repaired and retested. The Windows test environment still rejects the synthetic DPAPI protection calls.
