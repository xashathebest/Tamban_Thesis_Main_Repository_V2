# Experimental grading and anatomical verification

The application now defaults to 60/40 for new configurations. Existing explicitly saved weight selections take precedence. Stop inspection to select the Model 2 / supporting feature profile in settings. The settings API accepts `feature_weight_profile` with one of the IDs below. Switching resets track evidence so a track cannot inherit feature votes from a different policy. The same quality engine serves photo, recorded video and live inspections.

| Profile | Model 2 | Color | Texture | Crack | Size |
|---|---:|---:|---:|---:|---:|
| `100_0` baseline | 100% | 0% | 0% | 0% | 0% |
| `70_30` historical | 70% | 5% | 5% | 5% | 15% |
| `60_40` experimental | 60% | 18% | 12% | 6% | 4% |
| `50_50` experimental | 50% | 22.5% | 15% | 7.5% | 5% |

The Body-grade experiments motivated giving color and texture the largest shares. Both new weighted profiles allocate 45%, 30%, 15% and 10% of the supporting budget to color, texture, crack and size respectively. These are experimental budgets. The 70/30 comparison retains its original distribution, whole-fish-first measurement order and historical appearance rules. The shared safety checks apply to all profiles. Model 2 keeps its existing internal Head, Body and Tail weights and decision thresholds.

## What actually affects a grade

1. Retain the original Model 2 decision, regional support and associations. A Rejected-quality Head is still anatomical evidence of a Head.
2. Check ownership, source frame, exposure, visibility, contamination, scope and method. Use reviewed native Body pixels first. For the new assisted profiles, an owned Body polygon can refine the exclusive Body window if a majority of its native pixels map to semantic Body. Keep the whole-fish record and original geometry protocol. A changed mask method disables the old calibration. In validated-only mode, use only the exact approved measurement protocol.
3. Evaluate color with HSV coverage, exposure, saturation, discoloration and specular evidence. Texture uses edge and gradient variation, GLCM contrast, homogeneity, entropy and energy when available. The surface detector filters line candidates. Overlapping provisional crack and texture signals share a capped weight as described below. Width and proportions use the matching reference and distinguish visible torso from complete Body. A missing measurement supplies no evidence.
4. For component i, compute `effective_i = configured_i * reliability_i / sum(configured_j * reliability_j)` over eligible components. For each of A, B, C and Rejected, accumulate `effective_i * support_i(class)`. A model-only numeric decision applies 100% Model 2. A withheld verdict or independent rule can have no applied mixture and zero numeric contributions. Do not normalize such overrides to an invented score. These are support scores, not calibrated probabilities.
5. A change made by the weighted scores under the new profiles must still win with the required support and margin after removing provisional evidence. Every contributing validated feature must agree on that winner. Matching source, checkpoint, measurement protocol and policy validation are required. New policies use validation results only, leaving the evaluation split sealed. Existing historical rules stay restricted to 70/30. Corroborating provisional evidence can adjust support or resolve a score-only hold. It cannot repair an anatomical hold. No checked-in reference currently authorizes a calibrated whole-fish grade change for 60/40.
6. In the two experimental profiles, the single-crack rule below can limit Class A to Class B even when Model 2 strongly supports A. It does not require a second Class B vote.
7. Confirmed physical absence takes priority and produces `RJ_CONFIRMED_HEAD_ABSENCE` without a confidence score. Live updates require the existing temporal confirmation before a physical rejection can supersede a locked quality grade.

The UI and CSV/ZIP exports record the original, assisted and final decisions separately. Inspect `grade_trace`, `supporting_feature_fusion.components`, `summary/grading_components.csv` and `provenance/grading_policy.json`. Components distinguish candidate effective weights from weights actually used, with raw measurements, eligibility reasons, class-specific evidence and actual contributions. A mixed or unknown archive has no single manifest weight vector.

## Provisional crack calculation

The 60/40 and 50/50 assisted and experimental profiles use `native_crack_hypothesis_v1`. The 70/30 profile retains the original strict rule. The model-only baseline and validated-only mode never use a provisional crack score.

Only accepted native candidates on current, reliably owned pixels are considered. The original detector still filters shadows, repeated scale patterns, broad bands and boundary edges. In particular, it requires contrast on both sides in the original image. Missing observations or an empty candidate set supply no quality vote. The grade trace distinguishes a hypothesis from a verified defect.

For a line with straight extent L, skeleton length S, elongation E, original RGB support fraction R and two-sided contrast C on the 0-255 scale, the proposed score uses

```
coherence = min(1, S / (0.75 L), 1.65 L / S)
likeness  = coherence × min(1, E/6) × min(1, R/0.75) × min(1, C/18)
extent    = min(L, S)
density   = sum(likeness × extent) / sqrt(owned pixel count)
score     = min(sum(likeness × extent) / sum(extent), density / 0.12)
severity  = min(1, density / 0.85)
reliability before pooling = 0.58 × score
```

The two density settings are read from the existing policy. Short lines contribute gradually. Branches cannot inflate the measured extent above the straight-line span. The class support rule stays directional. Class A receives 0.22, Class B receives 0.61 + 0.34 × severity, and Class C receives the same as B only when complete width and yellowing also agree, otherwise 0.53. Rejected receives no support from this hypothesis. The score scales the influence of these values. These are experimental support units, not probabilities or measured fracture severity.

If both provisional texture and crack evidence can describe the same pixels, compute their respective configured weight times reliability. Multiply both masses by the larger mass divided by their sum, then normalize across all eligible features. The combined surface weight before normalization therefore cannot exceed the larger individual mass. Validated texture takes precedence over a provisional crack if their pixels may overlap. Soft crack support alone cannot rescue an Ungraded decision, replace an accepted grade or establish physical rejection. The strict structural signal remains separate for corroboration.

The per-fish `crack_hypothesis` record gives candidate count, bounded and weighted extent, density, score, severity support and pre-pooling reliability. The grade trace includes the shared factor, actual applied weight and any exclusion reason. Class contributions are in `summary/grading_components.csv`.

### Experimental Class A to B limit

The working hypothesis is that one credible line spanning **at least 25% of the measured body width** is large enough to disqualify an otherwise Class A fish from A. The fraction is a starting point for testing. It has no expert-validated boundary yet. Using a fraction makes the test independent of photo magnification. A 120 px body width gives a 30 px cutoff. A single 30 px span qualifies. Three separate 10 px spans do not.

1. Use the same retained lines as the provisional calculation. For each candidate, take the smaller of its straight-line extent and its skeleton length. Take the longest of these individual spans. The total extent across all candidates affects the soft calculation only.
2. Use a reliable native width for this fish and observation. A scoped Body or visible torso uses the 85th percentile of its interior widths, which reduces the influence of isolated wide cross sections. A whole-fish measurement uses its maximum perpendicular width. The export identifies the metric. The width acts as a length reference even when the separate size grade has no calibration. Missing or unreliable width disables the limit and leaves any eligible soft support available.
3. Compare the unrounded span with `crack_class_b_width_fraction * reference_width_px`. The fraction is set in [weighted_support.yaml](../../Thesis/sardinella-lemuru-ml/configs/weighted_support.yaml). Apply the limit only to an eligible Class A with current owned measurements. An independent rejection, a held decision or an already lower grade takes priority. A validated weighted downgrade can stand on its own. An uploaded video can use a matching frame with the crack when the highest numeric grade selected for that track was A. Live tracking still requires temporal readiness and respects existing locks.
4. An applied limit records `GR_LARGE_CRACK_CLASS_B` and `experimental_single_crack_class_b_v1`. Inspect `crack_hypothesis` for the source candidate number, span, width, ratio, threshold and comparison result. The combined scores remain available for comparison. The numeric contributions to a rule verdict are zero and final support is empty. The component's decision rule and utilization fields record its actual effect. Calibration-only mode, 100/0 and historical 70/30 skip the experimental rule.

## Endpoint verification

The existing [three-class anatomical segmenter](../11_head_anatomy/README.md) provides scene evidence from the expert-annotated V3 Head, Body and Tail masks pooled across grades. The native mask and assigned part polygon determine which scene labels belong to the candidate. Endpoint position, size relative to the Body, contour shape, orientation, frame contact and occlusion checks remain separate from quality support. The semantic map corroborates the native region. The map does not replace native measurement pixels.

The small logistic regression in [train_endpoint_shape.py](../../Thesis/sardinella-lemuru-ml/src/evaluation/train_endpoint_shape.py) uses five dimensionless contour features. Training used 8,079 Head and 7,868 Tail masks, doubled the weight of 554 Tail errors from a first training pass and included 952 model-confusing synthetic chipped Tail variants. Synthetic damage is a stress case. It provides no new expert label of physical damage or absence. The unmodified source-separated validation masks gave the following counts.

| True mask | Predicted Head | Predicted Tail |
|---|---:|---:|
| Head | 649 | 65 |
| Tail | 42 | 664 |

This measures contour classification on annotated masks only. It cannot measure detection, headless-fish recall or whole-fish grading. Physical specimen independence has not been established for these views. To refit, run `py -3.14 -B -m src.evaluation.train_endpoint_shape` in the ML application directory with the existing converted training and validation annotations. The saved model includes training IDs and the expected segmentation checkpoint hash.

A strong, already associated box-only candidate may include background or Body inside its rectangle. For such detections, majority ownership and endpoint location are checked before treating an inconclusive appearance as no independent conflict. Positive Tail evidence still blocks the Head assignment. This fallback does not claim that a box is a verified tissue mask. Weak candidates and segmented Heads under active verification are withheld if the independent model fails.

A conflicting Head is retained as detector evidence but excluded from grading. A Tail-shaped candidate with independent Tail appearance can trigger a fresh evaluation of the opposite end. Every physical gate must still pass and the verified cut must be at that opposite end. A visible posterior alone cannot prove absence. Clipping or occlusion of the suspected anterior produces `OCCLUDED_OR_OUT_OF_FRAME`, while unresolved appearance produces `UNCERTAIN`. A verified posterior-only clip does not invalidate a separately visible anterior. Reviewed Head presence is protected.

## Diagnostic replay

Run `py -3.14 -B replay.py` in this directory with the three source ZIPs in Downloads, the application checkpoints available, and a compatible environment. The script uses the actual image API with an isolated learning store. It compares Quick inspections under all four policies and Full inspections under 60/40. The checks match source hashes and bounding boxes, compare anatomy across profiles, check applied totals and class arithmetic, and verify CSV and compact research ZIP records against each response. The per-photo times measure the API request before the additional export checks. The script reads only the original image of each ZIP as input.

| Original export | Fish | Diagnostic observation |
|---|---:|---|
| 20261218_184137 | 7 | Fish 3 had a 27.89% Head candidate at a Tail. Of 33,241 owned candidate pixels, 32,321 mapped to Tail and none to Head. The opposite end touched the frame. The archived Class C became Ungraded with `UG_HEAD_NOT_VISIBLE`. |
| 20261218_035717 | 10 | Two confirmed-absence decisions, including prior crop-recovery cases. |
| 20261217_071233 | 4 | Three confirmed-absence decisions. |

[Replay records](replay.json) and [paired diagnostics](metrics.json) cover 21 detections across three original photos. The 100/0 and historical 70/30 profiles produced four Class A, one Class B, five Rejected and eleven Ungraded. Both experimental profiles produced three Class A, two Class B, five Rejected and eleven Ungraded. No profile produced a Class C. The ungraded rate was 52.38%. Across 105 repeated decisions, the anatomical states, source images, detection boxes and original Model 2 grades matched the previous replay. All scores and applied weights were unchanged for the 100/0 and 70/30 profiles.

The [paired crack comparison](crack_comparison.json) separates the strict detector screen, provisional score and new Class B limit. The 60/40 Quick replay retained 26 candidates across five graded fish. Four used numeric supporting evidence. One used the size rule. Each row below uses only the longest retained span. Ratios are rounded for display.

| Export | Fish | Span | Width | Span / width | Grade before and after limit |
|---|---:|---:|---:|---:|---|
| 20261218_184137 | 4 | 108.71 px | 468.375 px | 23.21% | A stayed A |
| 20261218_184137 | 5 | 78.32 px | 271.625 px | 28.83% | B stayed B |
| 20261218_184137 | 7 | 94.45 px | 391.75 px | 24.11% | A stayed A |
| 20261218_035717 | 8 | 44.96 px | 132 px | 34.06% | A changed to B |
| 20261217_071233 | 1 | 69.75 px | 367.125 px | 19.00% | A stayed A |

Fish 8 had a 33 px cutoff. The same decision occurred in 60/40 Quick, 60/40 Full and 50/50 Quick. These are repeated observations of one fish. The exported photos provide diagnostic evidence only. They cannot establish that the candidate is a true crack, that the grade change was correct, or that the cutoff improves accuracy. The five confirmed-absence rejections remained intact. The change from the archived Fish 3 decision is due to anatomy, shared by every profile.

## Live camera verification

Live inspection and Analyze Media share the grading engine, weight selection, size references, anatomical checks, provisional appearance calculations and crack limit. Live measurements keep the camera identifier, such as `camera:1`. The settings panel shows the effective live measurement profile, segmentation backend and camera-matched calibration candidates. Each fish still has its own eligibility checks. The live monitor and research export retain the capture source, calibration source, exclusion reason, scoring basis and applied weights.

The checked-in whole-fish calibration file contains uploaded-photo references. None of its four feature calibrations is approved for this 60/40 camera run. The assisted profile uses eligible provisional signals and the scoped size reference. Validated-only mode cannot substitute a provisional measurement. A synthetic matching-camera reference exercised the validated path in tests. It was never saved as a production calibration. The historical 70/30 appearance pilot remains photo-only.

In realtime mode the camera normally samples MobileSAM adaptively. A stable scene could otherwise reach the live grade lock during a skipped segmentation frame. For the new weighted profiles, the camera now requests a fresh native mask when the track is one evidence-bearing observation short of confirmation. A pending physical absence also requests confirmation. This can bypass the normal segmentation cooldown once per track. All visible neighbors remain in the shared ownership calculation. A stale mask cannot activate the size rule. Camera, model checkpoint, policy and calibration changes isolate the retained feature evidence. Changing settings while stopped or resetting the session clears the sampling schedule. The explicit camera calibration preview still produces no grading events.

Run `py -3.14 -B live_replay.py` with the three archives in Downloads and the 60/40 assisted realtime configuration. Run `py -3.14 -B live_replay.py --check` to verify the [saved camera results](live_replay.json) against the [Quick photo results](replay.json) without repeating inference. The replay used the real detector, tracker, Model 2, MobileSAM and camera processing code with an isolated inspection state. It fed each still through four frames, varying one corner pixel to exercise distinct-frame handling. The scheduler clock stayed fixed so time alone could not unlock a mask refresh. This tests software behavior on repeated inputs. It does not supply independent views of a fish.

All 21 final observations matched the photo run by image hash and bounding box on original grade, final grade, head state, decision code and applied weights. All ten locked grades also matched on final support. Two Ungraded observations differed in intermediate support by less than 0.00001. The five physical rejections remained separate from the quality score. Three of the four numeric mixtures included color, texture, crack and size. One lacked a compatible size reference for its visible region. The other graded fish used the single-crack rule to move from A to B. Eleven remained Ungraded.

Fresh measurement frames took 27.7 to 76.4 seconds on this workstation under concurrent QA load. These high-resolution replays used the IoU fallback because the optional ByteTrack dependency was unavailable. The capture times were simulated. No physical camera, conveyor deadline or sustained live throughput was verified. A separate synthetic line-crossing test verified that a pending counted event received the subsequent crack verdict without a duplicate count.

## Independent ablation

The [manifest](verified.csv) is intentionally header-only. The expert labels identify part grades. The reviewed endpoint data and recent ZIPs contain no qualifying held-out whole-fish cohort. The [reference inventory](reference_inventory.json) covers 12 exported ZIPs. Seven have empty held-out reference lists. The other five repeat the same 100 image/annotation pairs with zero verified physical identities. Although the older export metadata called these whole-fish grades, the [owner annotation audit](../../supporting_feature_contribution_analysis/annotation_target_audit.json) establishes that these are independently graded parts. Local learning cases are training records. None was silently promoted into test truth. Null metrics mean unavailable, never zero.

Use one manifest containing the complete training, calibration_reference, validation and held_out_test inventories. Provide verified physical specimen identity, source group and SHA-256 for every row. Repeated views may share a split. Use a single prespecified view per test specimen. Human whole-fish grades must be blinded to the model predictions and carry reviewer identity, `human_verified=true` and `label_scope=annotator_verified_whole_fish_grade`. Freeze settings before opening test labels. Record the four final decisions for that same view and each assisted profile's `feature_changed_grade` flag as lowercase true or false. Leave prediction and truth columns blank on inventory-only rows. The manifest author must supply the complete inventories. A CSV cannot detect omitted records or prove identity claims.

Run `py -3.14 -B ablation.py --manifest verified.csv --replay replay.json --output metrics.json` and `py -3.14 -B -m pytest -q test_ablation.py`. The scorer refuses missing pairs, unverified labels or identity, cross-partition specimen/group/hash collisions, duplicate test specimens and inconsistent attribution. It reuses the existing whole-fish validation metrics. The four-by-five confusion matrix includes Ungraded as a prediction. Accuracy counts abstentions as missed decisions. Macro F1 is unavailable if a truth class is absent. False rejection divides incorrectly Rejected cases by all non-Rejected truth cases. A changed final decision is counted correct when it matches verified truth and incorrect otherwise. The historical profile must be frozen independently of this new test cohort.

No threshold tuning, production deployment, or accuracy claim follows from this replay.


## QA record

- After the live integration, 280 focused tests passed, including camera settings, live acquisition, full-frame and crop scoring, source isolation, track updates, monitor display and research exports. This run covers the final changes to clear old preview evidence and retry after failed inference, plus the synthetic crossing test added after starting the isolated suite. The suites overlap.

- The isolated application suite (`py -3.14 -B tests/run_model_free_isolated.py`) finished with 4,332 passed, 18 skipped, 12 warnings and 141 passing subtests. This suite intentionally excludes binary checkpoints. All 23 separate ablation checks passed. The 43 crack hypothesis tests cover proportional support, branched contours, line eligibility, Body versus whole-fish scope, export trace, shared weighting, protected grades and historical behavior. The new boundary tests cover changes just below and at the cutoff, different magnifications, fragmented lines, unavailable widths, stale observations and live temporal gates. The detector controls also cover shadow steps, repeated bands, scales, fish boundaries and bright lines.
- The three real source images produced 15 inspection requests and 105 fish records across repeated profiles and modes. CSV and compact research ZIP checks passed, including equal per-profile weights and matching decisions. A subsequent 250-test focused run passed after the export and display changes. It includes separate checks for the unscored crack limit and a calibrated class change across summary, recorded, standard and full ZIPs. The focused suite overlaps with the isolated suite.
- The local 60/40 Quick photo requests took 30.0, 16.9 and 12.4 seconds, respectively. These measurements include processing every fish on the photo. They do not establish real-time conveyor throughput.
- The photo environment used the IoU fallback because the optional `lap` library was unavailable there. A separate Python 3.12 check used the pinned ByteTrack dependency in a temporary directory. Ninety-eight focused tests passed with 39 passing subtests. The real ByteTrack adapter retained two distinct stable identities across 15 synthetic moving frames. No physical conveyor was exercised.
- JavaScript syntax checks, the inspection pixel UI test and `git diff --check` passed.
