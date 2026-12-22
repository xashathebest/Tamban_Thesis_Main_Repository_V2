# Automatic grading coverage study

**Keep the deployed policy unchanged.** The matched development sample has no examples where complete anatomy and a score hold coincide. The regression image has two such examples and no human grades. It shows the potential effect of a lower threshold or heavier Body weight. It cannot measure the error cost.

[Source inventory](sources.json) ? [All candidate results, denominators and changed fish](comparison.json) ? [Collection and review instructions](collection.md)

## Matched replay

The configured full photo pipeline ran on retained originals with MobileSAM, Model 1 at 768 and Model 2 EfficientNet Mask R-CNN V3 at 1024. The Model 2 checkpoint SHA-256 was `058d894a8f9d456903169d458ded68cc0b97596a64aaa4022ddf0fccebe318bc`. Exact source bytes, decoded pixels and the instance match were checked. A match requires at least 0.90 IoU and separation of at least 0.05 from the next candidate. Thirteen verified reviews yielded 12 unique source boxes. Two failed instance matching. The remaining 10 fish came from three learning groups. Six are Class B and four are Rejected. There are no independent validation or test grades.

Every row below uses all ten matched fish, including the six withheld by anatomy or association checks. Only four have eligible Head and Body, and only one has all three regions. All four are human Class B. Accuracy among automatic grades divides exact grade matches by the number graded. Incorrect acceptance divides quality grades on human Rejected fish by all human Rejected fish. Incorrect rejection divides automated Rejected verdicts on human quality fish by all human quality fish.

| Development comparison | Automatic | Exact among graded | Correct per fish | Incorrect acceptance | Incorrect rejection | Ungraded |
|---|---:|---:|---:|---:|---:|---:|
| Model before fusion, all 16 arms | 4/10 | 0/4 | 0/10 | 0/4 | 1/6 | 6/10 |
| Published deployment | 4/10 | 2/4 | 2/10 | 0/4 | 1/6 | 6/10 |
| Published plus eligible fallback, all 16 arms | 4/10 | 2/4 | 2/10 | 0/4 | 1/6 | 6/10 |

The current experimental single-line crack rule changed two Class A decisions to Class B. Both agree with the reviewers. Neither added coverage. One Class B fish was assigned Class C and another was rejected by model evidence. There were no incorrect acceptances because all four human Rejected fish remained Ungraded. The two reviewed missing heads had unresolved ownership or nondetection. No independent physical rejection was confirmed on those two. These are selected review cases and cannot estimate deployment error rates.

## Weight and threshold sensitivity

The canonical grade function ran with Body, Head, Tail in the order shown. Adaptive weighting multiplies each baseline weight by measured presence confidence and renormalizes over eligible parts. Presence is a reliability proxy and can correlate with the grade score. Missing Tail retains the existing two-region policy. The exploratory lower floor applies only to all three observed regions, a recoverable quality score hold, and a winner at least 0.15 ahead of the runner-up. Neither the margin nor the candidate thresholds are approved operating points.

Each value is the simulated number automatically graded out of ten in `fish-research-dataset_20261220_190625.zip`. Held grades, disagreements, effective weights, support and margins are available in the comparison JSON. Accuracy and both error rates are null for this image.

| Body / Head / Tail | 50% floor | 49% | 47.5% | 45% |
|---|---:|---:|---:|---:|
| 50 / 25 / 25 | 3 | 4 | 5 | 5 |
| 60 / 25 / 15 | 5 | 5 | 5 | 5 |
| 70 / 20 / 10 | 5 | 5 | 5 | 5 |
| Adaptive | 4 | 4 | 4 | 5 |

The model arm replays the scoring policy without feature adjustments. The fallback arm retains every published verdict and changes only a recoverable Ungraded decision into a quality grade. It cannot create a rejection. Five essential holds and two physical rejections stay fixed on this image. Fish 1 and 4 have support 0.49974 and 0.48082 with margins about 0.250 and 0.231. The 60% Body arm would assign both Class A. The competing Tail rejection and the unverified crack on fish 4 remain reasons to obtain independent review. Neither fish was used to fit a feature reference.

## Source eligibility

* Both inspection databases contain a combined 217 inspection rows. One operator grade has no recorded reviewer. It provides no independent whole-fish validation. The capture database has no eligible grades. The learning bank contains 486 observations from 19 training sources. Thirteen verification actions and two corrections produced the 13 current reviews.
* The first annotation workspace has 4,604 documents and 5,139 history entries. All five human-verified fish have an Ungraded whole-fish label. The other workspace has 3,329 documents and 5,814 revisions. Its 1,255 manually verified images contain part annotations. All 92 whole-fish objects are unreviewed. The revision histories contain no additional graded human fish.
* Sixteen research archive snapshots contain 110 summary rows, including repeated observations, and no verified summary grades. Each repeats the same 13 learning cases. Five earlier snapshots also contain 1,471 part-derived references and 12 previously known learning references each. Repeated exports do not increase sample size.
* V7 COCO has 861 train, 32 validation and 17 test images. Its 9,723 annotations identify anatomical parts. The YOLO export and cleaned part annotations have the same label limitation. The cleaned Model 1 training pool supplies Fish detections. The v4 and v5 defect exports mix detection and rejection categories and lack independent ordinal whole-fish grades. The corrected and auto-label notebook exports, derived whole-fish tables and policy-generated parent CSVs supply no independently verified cohort.
* The class folders and Tamban ABC analysis contain image categories or proxy measurements. The ABC summary represents 440 unique images. Neither source supplies verified per-instance grades bound to the current masks. They can be remeasured and reviewed as development data if provenance and ownership are established.
* Of 2,641 supporting calibration entries, 2,620 identify COCO annotations and 21 repeat learning cases across feature families. The Body reference file contains 2,903 COCO entries, the scoped size file has 185 COCO entries and the 506 visible geometry entries use Body labels. An old whole-fish scope string cannot convert these part labels into whole-fish truth.

## Feature calibration

The optimized full-photo path skipped normalized crack measurements while crack calibration was disabled. The offline collector now reconstructs the exact retained sample from native row runs and checks the source frame, parent, dimensions, pixel count, blockers and unmodified pixels. It calls the full measurement protocol without changing the deployed verdict. Nine usable normalized crack records were recovered from the ten matched fish, up from zero. This measures surface candidates. Genuine damage and its cause still require independent evidence.

| Current normalized family | Usable records | Groups | Reviewed classes |
|---|---:|---:|---|
| Color and relative brightness | 9 | 3 | 5 B, 4 Rejected |
| Crack area, length density and count density | 9 | 3 | 5 B, 4 Rejected |
| Size and shape, including width profiles and proportions | 3 | 2 | 3 Rejected |
| Texture | 9 | 3 | 5 B, 4 Rejected |

The fit failed for all four families. None has the required A/B/C coverage, 15 independent quality reference groups or eligible validation measurements. Independent physical evidence remains a separate rejection path. Current calibration objects also fail provenance and implementation checks. No validated feature-assisted accuracy estimate is available. The experimental rule's two matches cannot establish the reliability of a learned fusion rule.

Before any activation, freeze a candidate using development evidence and evaluate matched decisions on independently acquired, blinded fish, including difficult complete-anatomy holds, optional-Tail fish, intact and damaged specimens and all four grades. Compare coverage, exact grades, both harm rates and group-level uncertainty. Keep the final test sealed during selection. No weights, thresholds, calibrations, locks or tracking settings were changed by this study.

## Verification

The application test suite completed with 4,507 passed, 8 skipped, 12 warnings and 141 passing subtests. The added controls cover all 16 arms, rejection and association gates, optional Tail, unknown outcome metrics, source overlap, mask binding, withheld grades and blind review import. Two fresh deployment replays produced byte-identical comparison JSON. The offline page passed a JavaScript syntax check and an in-memory navigation and download check. The reviewer archive contains only the page and anonymized image. All ten mask counts and the decoded image digest matched the private packet. No simulated responses were saved as reviews.
