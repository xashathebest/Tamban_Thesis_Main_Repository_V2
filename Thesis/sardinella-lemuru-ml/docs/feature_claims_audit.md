# Grading evidence and image feature claims

This describes the supplied implementation, not independent validation of the models or grading policy. Active configuration 4.2 uses the owner-approved Body 60%, Head 25% and Tail 15%. Optional Tail absence renormalizes Body and Head to 70.59% and 29.41%. Historical configuration snapshots retain their original weights.

Runtime repair, 2026-12-11: crop-mode Model 2 detections now revalidate the existing current-frame SAM candidates against all visible parents. This recovers usable feature masks without repeating SAM inference. Live crop and full-frame modes share adaptive sampling. During an explicitly recorded stable-geometry sampling gap, experimental Body scoring can reuse a same-fish measurement still inside the active temporal evidence window. Its original frame ID, candidate index and source are preserved in `frame_quality.body_feature_scoring_observation`; the latest frame continues to report its own unavailable mask. A new sampling attempt or changed source/geometry ends earlier reuse, including when that attempt has insufficient regional evidence. Ownership/inference uncertainty clears the existing track evidence as before. Duplicate frames cannot add observations. Dashboard evidence identifies the measurement's original frame, and complete exports retain the inputs needed for exact replay.

Uploaded video selection now ranks accepted grading evidence before Model 1 confidence, so a later higher-confidence Ungraded frame cannot erase a recorded grade and its supporting features. This repair preserves configured scoring weights, thresholds, required anatomy and uncertainty safeguards; zero-weight or unvalidated features do not gain scoring authority. Focused tests exercise actual pixel extraction, contribution arithmetic, observation retention/expiry, crop ownership, video selection, display and exported replay. Final checkpoint-free regression: **2,999 passed, 17 skipped, 131 subtests passed**, with no failures, using `tests/run_model_free_isolated.py`. A fresh temporary source copy avoids this machine's inaccessible default pytest temp directory. `node --check frontend/app.js` and `git diff --check` also pass.

The CPU checkpoint smoke in [the recorded QA results](../qa/feature_reuse_cpu_20261211.json) covers two existing dataset images in both inference modes. One eligible full-frame fish receives experimental feature points; crowded or incomplete observations remain excluded with recorded reasons. Saved regional decisions replay with matching grades and numeric scores. These are operational checks on existing data, not independent accuracy or real-camera validation. The smoke used the existing IoU tracker fallback because `lap` is unavailable in its Python environment; real-camera tracking and performance remain pending.

Update, 2026-12-07: the owner explicitly requested annotation-trained feature points in final grading. `configs/body_feature_scoring.json` enables an **experimental** Body-only score pool in configuration 4.2. Grouped training selected color and texture; size and dark-region candidates received zero weight. This stage changes Body scores before the existing anatomical grading policy. It preserves Head/Tail evidence, mandatory rejection, association and source-identity gates. It does not claim validated accuracy improvement, verified belly-hole detection, or calibrated probabilities. The whole-fish calibrated fusion path below still has no validated artifact. See `supporting_feature_contribution_analysis/active_body_scoring/report.html` at the repository root for measurements, operational QA and limitations.

Runtime update, 2026-11-23: [calibrated decision fusion](intelligent_decision_fusion.md)
is implemented for size, cracks, color/brightness and texture. No reference
calibration is installed in that path; its supporting features have zero
effective scoring weight. The later experimental Body path is described above. Native-mask integration tests establish software
contribution behavior only; they do not establish improved fish-grading accuracy.

Grading QA, 2026-11-23: configuration 4.1 requires a unique winning score,
including when the configured minimum margin is zero. Exact anatomical or fused
ties and differences within floating-point roundoff require review. Optional
geometry/structural score transfers that would create a tie are withheld; tied
remaining grades after a structural eligibility restriction require review.
Unavailable inference and rejected
frame-quality evidence remain holds even with retained scores; offline replay
preserves unavailable flags from saved nested fields. A configured Rejected
override reports weighted Rejected support separately from the provisional
winner and the part's confidence. Previous calibrated artifacts require refitting
under `whole_fish_feature_validation_v4`. The existing weights and numerical
acceptance thresholds are retained.

| Category | Fields and present use | Limits |
| --- | --- | --- |
| ACTIVE grading evidence | Model 2 region/class evidence and its weighted support, coverage and configured acceptance gates (`src/inference/grading_engine.py`, `src/inference/grading_policy.py`). Model 1 detection confidence selects detections and tracks; it is not a grade score. | Support scores are not measured accuracy or calibrated probabilities. Model 2's Rejected region classes are model evidence, not a named crack or belly-hole detector. |
| DIAGNOSTIC ONLY | Per-region and whole-fish hue, saturation, HSV value, yellow, dark-patch and highlight proxies (`src/inference/grading_engine.py` and `src/features/color.py`); camera grayscale brightness and contrast (`CameraService._update_image_statistics`). | Grading uses no HSV or defect adjustment, even if those configuration switches are set. Runtime colour measurements use rectangular regions that can include background; highlight is not validated shininess, and yellow is not a diagnosed defect. Camera brightness is a grayscale mean in the 0–255 image range, distinct from HSV value. |
| DIAGNOSTIC ONLY / optionally configured gate | Sharpness and representative-frame scores help review; explicitly configured frame-quality filtering can exclude evidence before grading (`GradingConfig`). | Default sharpness filtering is disabled. Representative-frame selection itself does not change the grade. |
| OFFLINE RESEARCH | Mask-based colour, texture, morphology and structural feature extraction (`src/features/handcrafted.py`, `texture.py`, `morphology.py`, `structure.py`). | These offline features do not supply a live grade. A generic edge-density proxy does not establish a crack, belly hole, or any validated anatomical defect. |
| CALIBRATION-GATED | The implemented 70/15/5/5/5 Model 2/size/cracks/color/texture fusion, with per-feature reliability, numeric score contributions and review safeguards. | Requires verified source-bound measurements and specimen-separated calibration/validation. The installed default contributes no supporting feature weight. Candidate dark-line extraction is not validated structural defect detection. |
| PLANNED / UNVALIDATED | Independently validated belly-defect and crack detection. | Current detectors do not provide trained named belly-defect or crack classes. No grading-accuracy claim follows from candidate image processing or research scripts. |

`configs/grading_engine.yaml` leaves HSV and defect adjustments disabled. The current engine contains no validated adjustment rule even if a switch is enabled. Changing that behavior requires a separately authorized, independently evaluated policy; this document is not approval to change it. Historical exports retain their recorded data, and diagnostic headers describe the present implementation rather than proving an unknown historical model's behavior.
