# Threshold sensitivity and ablation

The newest research ZIP contains zero independently verified whole-fish labels. Existing supporting-feature admission records show zero verified physical specimens admitted to whole-fish fitting for calibration, validation and held-out roles. The historic V7 annotations are regional. They cannot label whole-fish threshold correctness. [Admission inventory](../supporting_feature_contribution_analysis/split_admission.json)

No confidence threshold was tuned for the archived image. The active final support threshold stayed at 0.50 and the minimum margin at zero with a unique-winner requirement. The separately configurable Model 2 override remains disabled.

The Quick and Full comparison is a workflow comparison. It changes segmentation and observable evidence. It is also unlabeled. Earlier feature ablation records show inactive whole-fish size, color, texture and crack calibrations and lack independent evidence of statistical improvement. [Existing ablation](../supporting_feature_contribution_analysis/ablation_results.csv)

For a prospective study, blind the grader to the AI result, label one row per stable physical specimen and freeze camera and model settings. Group by specimen and acquisition before splitting. Use the validation split for threshold sweeps and one-factor ablations of ownership, regional gates and validated features. Evaluate the frozen policy once on held-out batches and report coverage alongside error, especially false acceptance and Rejected-to-Class-A. No threshold sweep using predictions as truth is reported here.
