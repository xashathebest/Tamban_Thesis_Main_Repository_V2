# Global grading policy

1. Model 1 establishes the fish parent, source identity and geometry. Live counting requires tracker confirmation and crossing of the configured virtual line.
2. Model 2 part assignment establishes regional ownership. The full-frame path compares all visible parents. Native instance ownership can refine a contested assignment. A bounding box touching another box is insufficient on its own to assign shared pixels.
3. Independently authoritative rejection overrides a quality grade. Model 1 V4’s trained Rejected output follows its own gate. Source-bound reviewed Head or Body absence carries no weighted grade confidence. A validated severe structural rule uses its own reviewed calibration and source checks.
4. Head and Body presence are evaluated separately from their grade scores. Review may confirm presence while classification remains unavailable. Tail is optional under the active policy. Historical strict and alternate modes retain their own coverage rules.
5. Missing required regions can use existing silhouettes and selectively retry a crop. A native crop must preserve identity and exclude foreign pixels. Shape and failed detection alone leave anatomy uncertain.
6. Model 2 provides weighted support. The current operating weights are Body 0.60, Head 0.25 and Tail 0.15. The per-part confidence floor is 0.25 and final weighted threshold is 0.50. Unavailable region weight remains unallocated. Support denotes configured evidence, with no calibrated probability interpretation.
7. Reviewed feature policies require their own applicability and provenance. Unvalidated image features remain available to research. The historical visible-attribute experiment can be explicitly enabled with `TAMBAN_SUPPORTING_MODE=experimental`.
8. A finished photo returns one decision per detected fish. Live tracks require distinct eligible evidence and publish Pending while collecting before the count line. Once locked, the grade and provenance are retained. The existing verified Model 1 direct rejection can supersede an earlier lock. An already counted unresolved track may receive a supported result while it remains active.
9. Uploaded video applies the same regional grade policy and chooses the strongest eligible frame by precedence and evidence. Job-local tracking groups frames and filters unconfirmed observations. It does not replay the same temporal aggregation as a continuous live track.

No detector confidence threshold, part weights, grade thresholds, model weights or expert grade definitions changed as part of this work.
