# Tamban system optimization

This report covers the inspection pipeline, verification on the RTX 2050, and the limits of the available research data. The seven-fish export of December 10, 2026 supplies the diagnostic image and original verdicts.

The live profile published 21 of 180 frames on the fish-bearing motion workload, up from three before optional measurement deferral. This corresponds to 3.37 versus 0.48 published frames per second. The queue still replaced 159 frames after the change. The workload uses a translated still and does not establish physical conveyor throughput.

The diagnostic replay retained two Class B, one Rejected, and four Ungraded. Experimental size, color, and texture participated in three decisions. The physically absent Head remained a separate rejection pathway. Complete or scoped geometry was available for all seven fish.

| Topic | Report |
|---|---|
| Execution paths and source evidence | [System audit](system_audit.md) |
| Diagnoses and verified regressions | [Root cause analysis](root_cause_analysis.md) |
| Code changes and measurements | [Implementation changes](implementation_changes.md) |
| Pipeline structure and operating profiles | [Architecture](architecture_before_after.md) |
| Decision rules and grade locks | [Grading policy](grading_policy.md) |
| Calibration and learning eligibility | [Feature calibration](feature_calibration_report.md) |
| Dataset provenance and duplicate screening | [Integrity audit](dataset_integrity_report.json) and [split distribution](dataset_distribution.csv) |
| Grades, feature use, and timing | [Grading](grading_before_after.csv), [feature utilization](feature_utilization_report.csv), [performance](performance_before_after.csv), and [full replay](measured_replay.json) |
| Test results and scope of claims | [Regression results](regression_test_results.json), [validation](validation_summary.md), and [known limitations](known_limitations.md) |

The [graphs](graphs/) summarize actual recorded values. The [loaded playback graph](graphs/fps_and_drops.png) shows publication and replacements. The [feature ablation graph](graphs/feature_ablation.png) shows coverage for six policies on the diagnostic image.
