# Feature calibration and learning

The supplied calibration artifacts failed their acquisition holdout criteria or lacked a demonstrated advantage over the comparator. The runtime keeps those artifacts inactive for validated grading. Experimental scoring uses explicit geometry, chromaticity, candidate shape, and normalized texture rules. The experimental rule values are engineering settings and have no scientific calibration claim.

The archive has 1,172 calibration-reference fish, 191 validation fish, and 100 held-out fish labeled at whole-fish level. It has no verified wide-body, yellowing, crack severity, or surface-condition labels in those reference rows. It also has no frozen paired Model 2 predictions for the reference fish. Paired evaluation compares the existing baseline and each feature variant without fitting on held-out data. It requires source-group and measurement-protocol binding.

| Calibration question | Evidence from this run |
|---|---|
| Does size operate independently of complete length? | Yes in experimental mode when a reliable complete Body scope exists. Visible-torso geometry is reported separately. |
| Can native crack candidates influence support? | Yes in controlled tests with owned, sufficiently specific candidates. No diagnostic fish passed the crack scoring gate. Independent defect labels are needed. |
| Do HSV and texture enter the live policy? | Both entered three experimental score calculations on the diagnostic image. The default validated run excludes unapproved feature calibrations. |
| Which ablation improved correct grading? | The six policies retained the same diagnostic grade coverage. The image provides no independent accuracy estimate. |
| Does confidence calibration support probability claims? | The system records support and reliability factors. Its values are not validated probabilities. |

The local read-only bank snapshot has 19 sources, 13 cases, and one ready Rejected case. The review-only mode reports class-reference support and rejects incompatible or unreliable descriptor entries. Automatic learning remains disabled, so reviewed labels do not enter detector weights or replace original automated results.

The [paired evaluation command](../../Thesis/sardinella-lemuru-ml/docudraft/README.md#supporting-features-in-grading) accepts frozen predictions and groups compatible observations before estimating score-loss differences. The [dataset audit](dataset_integrity_report.json) records stronger perceptual review results, checkpoint-lineage gaps, and the qualification limits of the reference cohort.
