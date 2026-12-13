# 07 Ablation Study

| comparison | status | reason |
| --- | --- | --- |
| Bounding boxes vs segmentation masks | descriptive paired areas only | No controlled common expert fish-grade evaluation with both measurement branches. |
| With/without anatomical association | unavailable | No locked, paired real-instance ownership truth and executable saved branch results. |
| Mandatory/optional Tail | implemented policy; accuracy ablation unavailable | Policy weights are executable; independent tail-visibility/condition labels and paired video results are absent. |
| With/without width and size | historical feature exclusion; accuracy effect not established | Current size calibration fails its validation gate and is disabled. |
| With/without color | historical feature exclusion; accuracy effect not established | Current color calibration fails its validation gate and is disabled. |
| With/without defects | historical feature exclusion; accuracy effect not established | Candidate dark lines have no validated defect-cause labels; feature is disabled. |
| With/without weighted grading | unavailable | No matched equal-vote versus weighted fish-level study under locked settings. |
| With/without grade locking | unavailable | No independent annotated per-specimen temporal video and matched replay. |
| Geometry normals before/after repair | recorded controlled measurement regression | Two identical saved masks; quantitative width readouts exist, no accuracy claim. |
| Whole-fish calibration before/after | recorded safeguard regression | 100 historical annotation-linked fish; results unchanged; calibration remained excluded. |

The plotted identical-mask width comparison is a measurement regression. The recorded 100-fish before/after calibration safeguards show unchanged outcomes. Neither is independent accuracy evidence for optional Tail, masks, association, weights or grade locking.
