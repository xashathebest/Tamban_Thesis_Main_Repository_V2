# Tamban grading and anatomical verification audit

19 December 2026 · Windows · NVIDIA GeForce RTX 2050 4 GB · local checkpoints

## Outcome

The paired still-image runs produced **10 finalized and 17 Ungraded detections out of 27** both before and after this work. The six-fish image retained its six provisional predictions and holds. The December 17 control retained one Class A and three independently confirmed missing-Head rejections. No threshold, trained weight, grade budget or optional-Tail requirement changed in this audit.

A two-frame lossless video reproduced a fault that a still-image comparison missed. On its second frame the native verifier was deferred. The previously disputed Head was then treated as usable and a provisional Class B became final. After the repair, the selected observation retains the native hold and all six tracks match the image, including their primary reason codes. A fresh corroborating observation can still finalize the track. This is a consistency repair. Its effect on actual grading accuracy is unknown.

[Per-fish comparison](comparison.csv) · [Feature contributions](feature_contributions.csv) · [Recorded measurements](archive_measurements.csv) · [Support chart](evidence.html) · [Metrics](metrics.json) · [Calibration procedure](CALIBRATION.md) · [Verification and code map](VERIFICATION.md)

## What the six archived records establish

The original JPEG is 3840 × 2160. The SHA-256 begins `de17486dc737`. ZIP CRC checks passed. The independent replay matched all six recorded boxes, final grades, provisional classes, scores and primary holds. Model 1 predicted Fish on all six at 87.22–92.30% detector confidence. No Model 1 Rejected vote occurred. Model 2 was EfficientNet Mask R-CNN V3. The recorded checkpoint ID prefixes are `4c2cdd158cc4` for Model 1 and `058d894a8f9d` for Model 2. Detector thresholds were 0.48 and 0.25.

The final verdict in each row is Ungraded. The diagnostic column uses only eligible classified regions for the same provisional class. It does not authorize acceptance or rejection.

| Fish | Recorded provisional | Diagnostic | Required present | Why the final verdict was withheld |
|---|---|---:|---:|---|
| 1 | A 49.80% | 49.80% | 2/2 | Body A at 99.61% carries half the weight. Head favors Rejected at 87.70% and Tail favors B. The 50.27% candidate A mixture cannot overrule the required-region conflict. |
| 2 | B 61.90% | 59.66% | 1/2 | The proposed Head scored 68.61% and its shape favored Head. Its owned pixels favored Tail, the assigned Tail was at the same end, and the Head contour did not contact Body. There is insufficient evidence of either a correct Head or a severance. |
| 3 | A 49.88% | 49.88% | 2/2 | Body A at 99.77% competes with Head and Tail B. Recorded B support was 44.87%. The candidate mixture gives A 52.23% and B 51.31%. The A corroboration rule was unsatisfied. |
| 4 | B 49.01% | 65.35% | 1/2 | Body and Tail are classified. The Head may be outside the frame. Normalization cannot resolve its identity. |
| 5 | Rejected 40.17% | 53.56% | 1/2 | Body favors Rejected, Tail favors A, and Head visibility is uncertain at the edge. No independent rejection rule passed. |
| 6 | Rejected 49.44% | 98.89% | 1/2 | Only Body is classified. Required Head evidence and the minimum region count are missing. |

The more precise provisional support for Fish 6 is 49.4449586%. Fish 1 and 3 already have all configured region weights. Normalization leaves them unchanged. Fish 1's margin is 27.88 percentage points and Fish 3's is 5.01 points. They face different conflicts despite similar leading scores. A global rounding exception would conceal both.

For Fish 2, the native scene classifier assigned 18,932 of 35,719 owned pixels to Tail, 15,007 to Head, 938 to Body and 842 to background. The proposed Head projects to 0.769 along the principal axis and the assigned Tail to 0.925. Those checks provide a reason to withhold the decision. They do not establish physical absence or a human label. [Recorded component evidence](archive_decisions.json) and [final replay](final.json) keep the two sources separate.

## Confirmed causes and changes

**What counted.** The shipping assisted profile in this workspace uses 60% Model 2, 18% color, 12% texture, 6% crack and 4% size before reliability adjustment. This differs from the historical December 17 export. Within Model 2 the configured shares are Body 50%, Head 25% and Tail 25%. When Head and Body are available and Tail alone is absent, the existing policy already redistributes the two required shares to two thirds and one third. Missing Head or Body does not earn the remaining region full authority. The optional trained-part rejection override threshold is unset in this run.

**Separate evidence quantities.** The ledger records the sum of each region's configured weight times its class evidence, the sum of eligible weights, available-region support divided by that eligible mass, required-region presence, the weighted mean of available presence confidences, and the top-to-runner-up gap. Individual votes may support competing classes. Their sum need not be one. Presence confidence is a detector diagnostic, not calibrated correctness. A confirmed absence counts as anatomically resolved for evaluation but not present for acceptance.

**Why reliable features could be unused.** The candidate mixture normalizes eligible weight times reliability and preserves the existing shared surface budget for correlated texture and crack signals. Actual weighted contributions are recorded only for adopted numerical decisions. On the latest six, color, texture and crack were candidate-eligible on all six, size on five. No secondary family received positive applied weight. All six had a veto or failed corroboration. The new breakdown displays measurement scope, reliability, configured, candidate and applied weights, class vectors, decision rules, exclusions and recorded leave-one-feature-out effects. A scoreless rule can be decisive at zero numeric weight.

**Two fusion defects.** Previously, adding an unrelated experimental input could require provisional corroboration even if the independently validated subset already cleared the threshold. The revised recovery path requires a score-only hold, existing anatomy and identity gates, a clear Body winner, concordant validated evidence and an acceptable score and margin after every experimental input is removed. A fully calibrated subset could also bypass a conflicting required-region Rejected vote. The same conflict check now applies before that recovery. The new positive path is tested with synthetic calibration and was not activated on the archive.

**Anatomical verification.** The review checks confidence, owned native pixels, principal-axis endpoint, proportions, contour contact, opposite Tail, foreign ownership and appearance. A limited fallback for an inconclusive background vote needs independent corroboration and a reliable orientation. A missing Tail alone never vetoes an otherwise accepted Head. Deferred video or live frames cannot silently resolve a prior native identity dispute. The video tracker retains the selected evidence frame and counts eligible region observations separately during unambiguous matches. It favors more complete unresolved observations and never constructs a fish from parts on different frames. Existing live stabilization and final locks remain in force. An independently authorized, threshold-qualified, owned Body override survives a disputed Head. A disputed Head cannot supply that override.

**Cracks and other defects.** The native detector already checks original RGB contrast, usable interior support, elongation and skeleton coherence. The repair excludes explicitly contested, foreign, clipped, shadow, specular, background or boundary candidates and exact duplicate locations. It keeps original candidate numbers, region coordinates, estimated line width, normalized width, span, density and area fraction. The width estimate is candidate area divided by skeleton length. These are surface-line proxies. The larger raw detector candidate counts and the retained scoring counts use different filters.

The deployed experimental cap uses one candidate spanning at least 25% of a reliable width to limit an otherwise eligible A to B. Fish 2, 3 and 6 met the size criterion at 33.67%, 35.04% and 40.06%. They had no eligible A to limit. Fish 5 lacked a reliable width. The rule cannot create a B from an abstention or establish physical rejection. The same cap did affect one separate image. Its precision remains unverified. The newly supported named severe-defect contracts are disabled pending independent validation and a source-bound producer. See [the protocol](CALIBRATION.md).

**Appearance and shape.** Brightness on the six visible exclusive masks was 34.68%, 36.98%, 37.17%, 31.62%, 31.05% and 29.99% mean HSV V. Whole-visible-mask brightness and the Body HSV measurements used by the candidate color family have different scopes. Warmth, brown/dark ratios, yellow coverage and highlights are related inputs to one family. They receive no additional independent weights. Shine is a reflectance proxy. It does not measure oil or moisture. No validated separation of natural yellow tissue from spoilage or of deformity from pose is established here. Orientation is an integrity check. Shape and proportion evidence remains scoped to the measured Body where appropriate.

## Before and after

Four unique source hashes came from five archives. The two December 17 downloads share pixels and count once. Detections were paired by exact source digest and bounding box, with checkpoint and policy trace equality asserted. There is no register proving 27 distinct physical specimens. These are diagnostic observations and are excluded from calibration and test accuracy.

| Metric | Before | After |
|---|---:|---:|
| Final A / B / C / Rejected | 3 / 2 / 0 / 5 | 3 / 2 / 0 / 5 |
| Finalized coverage | 10/27 · 37.04% | 10/27 · 37.04% |
| Abstention | 17/27 · 62.96% | 17/27 · 62.96% |
| Head and Body resolved, including confirmed absence | 15/27 · 55.56% | 15/27 · 55.56% |
| Numerical supplementary contribution | 4/27 · 14.81% | 4/27 · 14.81% |
| Size / color / texture / crack with positive weight | 3 / 4 / 4 / 4 | 3 / 4 / 4 / 4 |
| Primary missing part / low support / disputed Head / Head not visible | 10 / 5 / 1 / 1 | 10 / 5 / 1 / 1 |

Overlapping blocker counts include 13 low-support, 10 missing-part, 10 anatomy-uncertain and 5 insufficient-region codes. Their sum exceeds the 17 holds. Weighted contributions above exclude the additional experimental crack cap. Two older December 18 archives differed from the current pre-edit engine. The ten-fish image's eighth result had already changed from A to B under the experimental cap. The seven-fish image's third had already changed from C to Ungraded after a Head/Tail challenge. Neither change resulted from this revision.

**No accuracy claim.** The latest archive has zero signed reference records in every partition. The local learning database contains 457 observations across 19 sources and 18 groups, all assigned to training. Its 13 verified cases comprise nine B and four Rejected, one marked ready. Three human-verified workspace images contain five fish without an assigned whole-fish quality grade. Another database contains 1,255 manually verified annotation documents, largely part labels. The generic Whole fish region is not a grade. No independent four-class specimen-linked validation or held-out cohort was found. Accuracy, selective accuracy, precision, recall, macro F1, confusion matrix, false acceptance and false rejection are unavailable. New evaluation code reports both coverage and abstention-aware outcomes when suitable references are supplied.

The legacy whole-fish calibration artifact is absent. The separate normalized reference file has all four families disabled for insufficient validation evidence. A different Body reference file enables color and texture under its own older protocol. It cannot authorize the new owned-polygon protocol and paired 60/40 policy. Size references describe proportions. They do not validate a grade. [Inventory and artifact hashes](reference_inventory.json).

## Performance

Times are local API wall seconds with models explicitly loaded before requests. The first request includes lazy initialization. The final run recorded about 0.224 s Model 1 load, 2.121 s Model 2 load and 0.106 s configuration and calibration load outside the frame. These are small diagnostic samples, not a production latency distribution.

| Six-fish image | Before | After |
|---|---:|---:|
| First Quick request | 25.572 | 20.200 |
| Two warm Quick requests, median | 15.153 | 14.862 |
| Warm Quick interpolated P95, n=2 | 15.303 | 14.921 |
| Full Evidence after Quick, n=1 | 27.690 | 28.390 |
| Mean first Quick across four distinct images | 21.373 | 22.571 |

No reliable speedup can be inferred. The final seven-fish request overlapped software tests and took 40.10 s with mean host CPU 62.9%. The intermediate seven-fish run took 22.01 s. Both targets remain unmet. The final warm six-fish requests spent 5.74–6.12 s in supporting measurements and 11–12 ms in supporting fusion. These timings are nested and must not be summed with frame totals. Model 2 reported cached parts and zero inference on warm requests. Full Evidence performed additional research with the same operational grade policy. Summary ZIP creation took 0.714 s and produced 43,927 bytes. Integrity and original-verdict checks passed.

The first six-fish request averaged 27.8% host CPU and 5.1% device GPU where samples were available. Peak sampled GPU memory across the run was 1,201 MiB and peak PyTorch allocated memory was 662 MiB. NVML missed one warm run. Host and device samples include other processes. The original pre-edit harness did not collect equivalent utilization data.

The lossless two-frame video took 32.10 s before the deferred-review guard and 36.57 s afterward. A seven-frame repeated-still camera test processed 0.053 frames/s including two expensive native observations, with simulated capture times and scheduler cooldown. Its seventh frame preserved the unresolved dispute from frame four. Optional ByteTrack dependency `lap` was unavailable and the IoU fallback ran. These figures do not measure a moving conveyor, physical camera FPS or identity performance during real crossings. No additional inference pass was introduced by the audit.

## Evidence files

* [Original frozen baseline](before.json), [intermediate replay](after.json) and [final measured replay](final.json). The two later runs are retained to expose timing variability.
* [Raw uncorrected video selection](video_before_guard.json), [corrected video selection](video.json), [camera observations](live.json) and [extended camera check](live_refresh.json).
* [Measurement and calibration protocol](CALIBRATION.md), [empty V2 manifest](calibration_template.json) and [test evidence](VERIFICATION.md).
