# Provisional feature contributions to the final verdict

**Superseded:** the active policy is now the calibrated [70/15/5/5/5 overall evidence policy](weighted_support_70_30.md). Provisional transfers are disabled. This document records the earlier development implementation and its verification.

The user explicitly authorized provisional development grading on November 11–12, 2026. Analyze Media photo uploads now evaluate color, anatomical width/length and localized surface-line evidence **after** the existing Model 2, reviewed-support and Head-integrity decisions. Contributions update the actual final class and support, annotated-image labels, counters, inspection viewer and CSV; they are not merely displayed diagnostics.

This is an engineering development policy, not independently validated biological grading. Existing calibration approvals remain false. Model 1, Model 2, MobileSAM, the original Body/Head/Tail weights, headless rejection rules and anatomical acceptance gates are unchanged. Live camera and uploaded-video grading retain their existing behavior.

## Enabled rule

`configs/development_feature_support.yaml` enables the separate stage. Each feature can transfer at most **0.03 of normalized support**, and the stage total is capped at **0.09**. Support sums to one after an active transfer. These support shares are not calibrated probabilities, and normalization can change the numerical scale relative to the original raw anatomical confidence; both original and final scores are logged.

| Feature | Provisional measurement | Transfer starts / reaches its cap | Supported class | Additional safeguards |
|---|---|---|---|---|
| Color | Maximum of fish-owned Body yellow/brown coverage proxies | 0.05 / 0.25 coverage | B, using A support | Assigned Body foreground; dark exposure alone is not used; shared neighbor pixels excluded |
| Width | Perpendicular Body width / anatomical fish length | 0.24 / 0.40 | C, using A/B support | Complete usable geometry; the existing configured independent Model 2 Body C evidence requirement is retained |
| Surface | Candidate dark-line extent / anatomical fish length | 0.02 / 0.10 | C, using A/B support | Existing RGB-supported/localized candidate detector; reliable source-owned pixels and usable length; no confirmed-crack/severity claim |

Between the two limits, support increases linearly and is capped. **These limits are provisional software choices; they were not estimated from verified fish labels, scientifically validated, or fitted to force an outcome on a particular image.** Thresholds, measurements, requested shifts, applied shifts and every withholding reason are recorded under `analysis.feature_fusion.development_support`.

The stage operates only on an already accepted A/B/C fish with current exclusive MobileSAM support. It cannot rescue Ungraded, change an existing Rejected verdict, establish a new Rejected verdict, improve a grade, restore a class excluded by reviewed structural eligibility, or fill missing Head/Body evidence. Native clipping, partial silhouette crops, uncertain ownership and unusable geometry remain blockers. The same feature cannot contribute again if its independently validated stage already scored it. Final support and margin gates still apply; a failing candidate preserves the original verdict and logs its candidate scores.

## Final result and saved reviews

The final observation is updated before image annotation and per-grade counting. Its `quality`, `quality_confidence`, final-score aliases, weighted vector and `feature_fusion.final_grade/final_support` agree. Original anatomical weights and part contributions stay available for comparison. Details include each provisional feature contribution; exports carry the mode, total shift, reason and full contribution record.

Saved Ungraded review cases retain their original source/pipeline identity because this stage cannot promote Ungraded. An actually supplemented graded observation has an additional development-policy/source fingerprint, preventing reuse of a different immutable original result. No saved operator correction is rewritten and no provisional prediction becomes a verified training label.

Disable the stage with `enabled: false` in its configuration, or start the backend with `FISH_DEVELOPMENT_FEATURE_SUPPORT=0`. Restart the backend after changing this setting. `FISH_DEVELOPMENT_FEATURE_SUPPORT=1` explicitly enables it. The normal reviewed calibration configurations remain unchanged.

## Verification and practical limits

`tests/test_development_feature_support.py` proves that each feature can independently change a final classification, that all three can contribute together, and that raw anatomy weights remain unchanged. The combined synthetic control changes A to C with final normalized support 0.51. An end-to-end Analyze Media control changes A to B and verifies final confidence, counters and exported grade/support. These are software controls, not fish-accuracy measurements.

Fresh real HTTP uploads covered **24 fish in four existing photographs** using the unchanged active Faster R-CNN part checkpoint and MobileSAM. All returned the enabled provisional policy and consistent final grade/score fields. **No real fish received a nonzero contribution in this set:** existing Ungraded/Rejected decisions were protected, and other fish lacked the current exclusive pixel support required for scoring. Those outcomes were not forced merely to demonstrate a grade change.

Evidence is in `results/qa/development_feature_support_20261111/`: `final_verdict_contributions.csv`, `real_image_checks.json`, full per-image API JSON, the test report, and `verify_development.py`. This real-image check establishes that the enabled pathway runs and respects safeguards; it does not establish crack precision, grading accuracy or validated thresholds. Independently labeled examples are still needed to replace this development policy with a defensible calibrated grading standard.

The final relevant suite passed **508 tests and 5 subtests**, and the real Chrome desktop/mobile workflow passed **21 checks**. Frontend checks confirm that the actual final feature grade and support reach the inspection explanation, and existing Review & Teach corrections still reappear on reruns. No real labels were submitted by these tests.

The normal dashboard backend was started on `http://127.0.0.1:8000` with provisional support explicitly enabled. Read-only fingerprints before and after startup confirmed all **12 saved review cases** were byte-for-byte unchanged at the database-record level. Runtime readiness and review fingerprints are saved beside the verification evidence. The isolated test backend was stopped.
