# Tamban grading reliability audit

**Decision.** Keep the current model checkpoints and grade threshold. Use one recorded verdict per inspection. Keep the rebuilt feature references disabled pending validation. The supplied archive demonstrates differences between candidate scores and decisions. It cannot establish grade accuracy.

## Evidence and scope

The December 20 export `fish-research-dataset_20261220_190625.zip` contains **one 2048 × 1152 image and ten fish**. All 426 payload hashes matched the manifest. The archive SHA-256 is `ca46549b6ad5a5a1a89e3ff965cbeb7acb1154b48aaccc79ec9fa81c4c1ca09c`. All ten records lack a separate verified grade. They belong to the learning split. Treating exported AI predictions, review suggestions or individual part grades as whole-fish truth would make the assessment circular.

I ran three different checks. The [recorded replay](audit.json) used the saved evidence and current policy. [Fresh inference](fresh_inference.json) ran the decoded pixels through the configured full photo analyzer with MobileSAM, Model 1 V4 at 768 and EfficientNet Mask R-CNN V3 at 1024. The [pixel stress test](pixel_stress.json) held the owned masks fixed and changed exposure, blur, compression or resolution. The stress test measures extraction sensitivity. It does not measure detector robustness or biological damage.

The archive, replay and fresh run gave **seven Ungraded, two Rejected and one Class B**. The fresh run checked the event, CSV AI grade, top-level result, grade trace, both fusion reports, inspection evidence, decision audit and recomputed counters. The scores below are bounded support values. They do not form a probability distribution.

| Fish | Disposition | Evidence and limiting decision |
| --- | --- | --- |
| 1 | Ungraded | Body A, Head B, Tail Rejected. Model A support 0.49974, candidate A 0.49982 and B 0.39466. A is a review suggestion. Rounding for display cannot clear 0.50. |
| 2 | Ungraded | Head unverified, with unresolved orientation. No eligible Head proposal. |
| 3, 5, 9 | Ungraded | The Head region was occluded or out of frame. Crop recovery found no reliable extra parts. |
| 4 | Ungraded | Same regional disagreement as 1. Model A 0.48082, candidate A 0.48124 and B 0.39340. The 79.97 px line exceeded 50.5 px, but lacked strong structural corroboration. B is a review suggestion only. |
| 6, 7 | Rejected | The anatomical rule classified the Head as physically absent. This is an automated finding without independent human confirmation in this export. |
| 8 | Class B, experimental | Baseline A 0.66570. Candidate A 0.63774 and B 0.43331. The separate single-line rule limited A to B. The verdict carries no numeric grade confidence. |
| 10 | Ungraded | A 57 px line exceeded 26 px. The Head was occluded or outside the frame. Line size cannot resolve missing anatomy. |

### Anatomy, ownership and tracking

All ten associations were marked `VALID`. This checks the consistency of assigned parts. It does not guarantee every required part was detected. The full scene had three Head proposals. Fish 1, 4 and 8 each had one eligible proposal. The other seven had none after containment, center and association checks. Crop recovery found no reliable replacement. Reassigning a nearby Head would risk borrowing another fish's anatomy.

For measurement, the parent identity, source frame, pixel digest, mask validity and visibility scope travel with the sample. Neighbor pixels and ambiguous ownership are excluded. A stable frame skipped by the live scheduler can retain a bounded prior observation under the existing continuity rules. A retained line cannot trigger the current-frame grade limit. Saved verdicts and locked track decisions survive display and export normalization. A single still cannot measure track fragmentation, identity switches, duplicate crossings or numbering across conveyor passes. Those require a labeled sequence with persistent identities and crossing times.

## Decision architecture

The original ambiguity had three causes. Multiple stages exposed fields called final grade. A combined vector could be calculated even when the evidence was ineligible to change the decision. Provisional measurements shared a candidate mixture with validated measurements, so a weak observation could dilute a valid change or push a candidate across a threshold. Independent overrides could also leave stale contribution flags or a stale score in a downstream view.

The [publication boundary](../../Thesis/sardinella-lemuru-ml/src/inference/final_verdict.py) commits `analysis.final_verdict` with grade, support, status, reason and authority. The scoring stages supply evidence and proposed decisions. The reader projects the committed result, including its original authority when the detailed stage was omitted. An existing track lock wins over a later observation. Historical records without this schema retain compatibility fallbacks. Manual reviews and accepted assistance remain separate from the original AI result.

1. **Identify the fish.** Model 1 supplies detection and tracking evidence. An explicit trained Rejected decision has its own authority. Detector confidence is distinct from quality-grade support.
2. **Establish anatomy.** Model 2 assigns parts to a parent. In the configured optional-Tail mode, Body and Head are required. Body, Head and Tail weights are 0.50, 0.25 and 0.25. Without Tail, the two remaining weights become 2/3 and 1/3. A Tail vote alone cannot prove physical rejection. Identity, visibility, temporal readiness, association and anatomy holds remain binding.
3. **Compute the baseline.** Weighted support uses the eligible regions at full precision. The threshold is 0.50. Reviewed structural, geometry and color rules can apply subject to their individual provenance and safety gates. An already applied correction is protected against a second pass. The alternative calibrated fusion and visible inspection policies are mutually gated with the supporting stage.
4. **Evaluate support.** The active 60/40 profile allocates 60% to Model 2, 4% to size, 6% to crack, 18% to color and 12% to texture before reliability adjustment. Eligible weights are renormalized. Crack and texture share a limited surface budget. A feature can be measured, eligible for exploration, used in a numeric vote or used by a discrete rule. These states are recorded independently.
5. **Resolve the grade.** Evaluate Model 2 plus only matching validated evidence separately from the exploratory mixture. A change needs a unique permitted winner, sufficient support and margin, and agreement among the contributing validated features. Score-only Ungraded cases additionally need an owned, verified pair and corroboration by a required region. Required-region Rejected conflicts stay out of quality recovery. An experimental suggestion cannot bypass these checks for a validated change.
6. **Apply independent decisions and publish once.** Physical rejection is assessed after quality evidence, with pending temporal confirmation preserved. A superseding decision clears displaced votes, saves the earlier prediction and leaves scoreless decisions without fabricated confidence. The same recorded AI grade feeds the operator views, history, analytics, counts and exports. Reading a result cannot rerun grading from repaired geometry.

### What can change a grade

| Proposed result | Evidence that can support it | Limits |
| --- | --- | --- |
| Class A | A validated Class A winner can contradict B or C. Experimental score recovery requires clear A anatomy and adequate clean diffuse color evidence. | Absence of a detected crack alone cannot establish A. Reviewed severity restrictions still apply. |
| Class B | Matching validated B evidence can resolve a score hold or change an eligible grade. Reviewed damage can shift support toward B. Strong structural or yellowing evidence can corroborate the appropriate Body vote. | The historical single-line A-to-B limit is a separate experimental rule. A size threshold alone cannot choose B from an unresolved conflict. |
| Class C | Matching validated C evidence or reviewed severity support can contradict a higher grade. The provisional path requires corroborating appearance evidence, such as complete broadness with yellowing or qualifying highlights with anatomical support. | A visible torso cannot establish whole-body broadness. Shine is a proxy. |
| Rejected | Explicit trained rejection, qualifying anatomical rejection, eligible model grade evidence or a source-bound validated mandatory physical rule. The legacy corroborated color route requires its own policy and agreement from both required regions. | A suspected line, raw feature vector, dark shadow or missing detection alone cannot establish rejection. Ordinary quality references cannot manufacture this class. |
| Ungraded | A hold can be resolved when the issue is low support or margin and the remaining checks pass. | Missing anatomy, ownership conflicts, weak temporal evidence and unresolved rejection conflicts remain review cases. |

The [regression tests](../../Thesis/sardinella-lemuru-ml/tests/test_grading_reliability.py) exercise controlled changes from A to C, B to A, C to B and B to C, plus record consistency, contrast artifacts, duplicate lines and incompatible polygon references. These demonstrate decision behavior under controlled inputs. They do not establish how often the changes are correct in real fish.

## Calibration findings and rebuild

The sample definition changed in several places. A detector rectangle includes water, tray, neighboring fish and empty corners. An exclusive MobileSAM silhouette samples assigned fish pixels. A Model 2 Body polygon with semantic agreement selects a different tissue distribution again. A visible torso is a local section. Native line lengths are in image pixels, while canonical crack density is computed at a normalized 128 px scale. Using one set of thresholds across these protocols silently changes what the feature means.

| Archived exclusion | Finding and action |
| --- | --- |
| `independent_body_polygon_requires_separate_calibration` | Eight color and eight texture measurements used the independent Body polygon. An ordinary Body window or whole-fish reference cannot validate that mask. Require the matching polygon source and implementation fingerprint in addition to the ordinary calibration checks. |
| `calibration_measurement_protocol_mismatch` | All ten native surface observations were compared with a normalized crack reference. Preserve native detection for localization and experimental review. Use the corresponding producer for a validated reference. |
| `class_calibration_failed_acquisition_holdout_validation` | Four complete size measurements, two whole-fish color and two whole-fish texture measurements reached a failed archived calibration. Keep their descriptive values. |
| `validation_improvement_not_statistically_demonstrated` | All four archived group-bootstrap intervals include zero. The data do not establish better predictions than the class prior. |
| `no_validation_improvement_over_class_prior` | Size also had a negative point estimate, so its average balanced Brier score was worse than the prior. |

The remaining size measurements comprised four exclusive Body centerlines, one visible torso and one incomplete whole extent. The first five lacked eligible references for their own scope. The last could not provide a reliable full length. Across the archived verdicts, size, color and texture were each applied zero times. One crack candidate triggered a discrete rule with zero additive weight. A nonzero candidate score therefore cannot be interpreted as final influence.

### Archived calibration evidence

Improvement is the balanced Brier score of the prior minus that of the calibrated estimate. Larger is better. These values come from the archived validation metadata, separate from this one-image audit. Old implementation fingerprints differ from the current implementation. The historical COCO part annotations also cannot independently establish a whole-fish grade. Legacy part-only records are excluded from whole-fish reference fitting.

| Family | Records | Acquisition groups | Improvement | 90% group bootstrap interval |
| --- | ---: | ---: | ---: | ---: |
| Size | 49 | 19 | −0.01186 | −0.08232 to +0.05885 |
| Crack | 77 | 21 | +0.00531 | −0.00031 to +0.01628 |
| Color | 77 | 21 | +0.12868 | −0.01137 to +0.23349 |
| Texture | 77 | 21 | +0.02496 | −0.02880 to +0.07949 |

### Rebuilt references

The deployment replay uses the application's registered photo analyzer and full measurement path, replacing a fixed 768/768 comparison setup for this audit. It reads the verified learning store without changing records or splits. The [collection audit](learning_collection_audit.json) shows ten matched specimens and two withheld ambiguous matches. The ten matches came from **three learning captures, six Class B and four Rejected**. There were no verified A or C examples and no independent validation or test captures.

The [deployment ranges](deployment_ranges.json) separate reliable observations by method, scope, polygon origin, split and grade. These comprise seven polygon color and seven polygon texture measurements, nine native surface measurements, two normalized whole-fish color and two normalized texture measurements, three complete size measurements, four Body centerlines and two visible torso measurements. Counts overlap across families. The ranges are descriptive. A minimum or maximum from this cohort is unsuitable as a grade boundary.

The [normalized calibration report](whole_fish_calibration_report.json) and [disabled proposal](whole_fish_calibration_proposal.json) retain the fit failures. No family passed. No production reference, model weight, database label or split was replaced. The same reviewed sample had zero correct grades before supporting fusion and two afterwards. Both changes were experimental A-to-B limits. Six remained Ungraded, including all four reviewed Rejected fish. One reviewed B was graded C and **one reviewed B was falsely rejected** by the existing model evidence pathway (`RJ_GRADE_EVIDENCE`). This small training cohort does not establish an accuracy improvement or a safe rejection rate.

## Measurement audit

The following assessment covers the raw measurements, derived descriptors and their shared evidence sources. The [deployment ranges](deployment_ranges.json) enumerate the available scalar measurements per protocol. A useful physical observation can still lack evidence for automatic grading.

| Measurements | What they measure and how to use them |
| --- | --- |
| Length, arc length, silhouette area, native pixel count and orientation | Meaningful image geometry for a fully visible, owned silhouette. Camera scale and pose affect pixel units. Orientation is a control variable. Pixel lengths alone cannot give physical length. |
| Maximum, median and 85th-percentile widths, perpendicular transects, section count, gaps and coverage | Meaningful geometry when sampled across the centerline normal. Curvature and projected corner exclusions matter. Fins can inflate a maximum. Robust widths are useful for comparison within the same scope. Gaps and coverage diagnose measurement quality. |
| Width/length, height/width, area/length², profile axis ratio, residuals, width variation, centerline deviation and tortuosity | Experimental shape descriptors with correlated or reciprocal terms. They should share one geometry vote. Neither a complete Body ratio nor a partial torso ratio substitutes for whole length. Size lacks demonstrated grade discrimination. |
| Hue, saturation, HSV value summaries, circular hue, RGB chromaticity, channel log ratios and hue histograms | Descriptive color statistics. Circular hue handles wraparound. Low saturation, white balance and exposure affect interpretation. Several summarize the same pixels. Keep them in one color family. |
| Diffuse median brightness, relative median, V90, relative interquartile range, clipping and shadow fractions | Exposure and sample-quality controls. A one-pixel eroded interior excludes boundaries. Diffuse estimates filter highlights, clipping and deep relative shadows. Brightness alone is unsuitable for grading. |
| Yellow and brown fractions, relative darkness, patch and discoloration coverage, warmth and regional variation | Experimentally useful appearance proxies. The active provisional color path uses the diffuse sample where available. It suppresses dark-patch and aggregate discoloration votes there. Uneven pigmentation, light color and natural coloration remain confounders. Apply white balance only with a source reference. No claim of confirmed spoilage. |
| Specular fraction, highlight contrast and apparent oiliness | Reflection is measurable. It depends on angle, wetness and lighting. This is unsuitable as an independent oil-content estimate. Highlight and yellow cues share the color budget. |
| Native line count, position, endpoints, orientation, local area, span, skeleton length, median and area-derived width, branching, contrast, support, density and severity | Experimental damage evidence. Test ownership, frame, original RGB contrast, local geometry and available artifact flags. Capped span and coherence limit inflation by branches. Merge near-collinear overlapping detections, including reversed endpoints, while retaining crossing lines. A candidate score describes line evidence. No labeled defect masks establish its cause. |
| Normalized crack length, count density and area fraction | Scale-controlled descriptors for separately fitted references. They differ from native counts and cannot validate the native single-line rule. |
| Gradient mean, standard deviation, upper percentile, edge density, local variance, GLCM contrast, energy, entropy, correlation and homogeneity, LBP bins, entropy and nonuniformity | Experimental texture descriptors. Canonical scale, interior samples and valid pixel pairs improve comparability. Many describe the same edges. Quality flags suppress unreliable provisional texture. Residual sensitivity to focus and resolution makes standalone grading unsuitable. |
| Pixel, pair, contour and sample counts, valid-mask fraction and agreement | Reliability diagnostics. They establish measurement coverage and ownership. They carry no independent grade direction. |

### Perturbation results

The test crops each fixed exclusive mask with eight pixels of context and applies one perturbation at a time. The half-scale mask uses nearest-neighbor resampling. Observations from one photograph share illumination and acquisition conditions.

* Reducing pixel values to 75% changed diffuse median brightness by a median 0.09412 on a 0–1 scale. The median change was 0.00741 after relative normalization and 0.00129 for diffuse yellow fraction. Relative exposure helps with gain. It cannot remove arbitrary color casts.
* Within this image, brightness and yellow fraction had Pearson correlation −0.627. Specular fraction had zero variance, so its correlations are undefined. Edge density versus line count was 0.065. Ten fish in one image cannot establish feature independence.
* Native candidate counts changed for 3/10 under lower gain, 3/10 under JPEG quality 60, 5/10 under Gaussian blur with sigma 2 and 5/10 at half resolution. Fish 8 lost its only candidate under blur, JPEG and downsampling.
* Fish 4, 8 and 10 had leading skeleton-to-span ratios of 2.17, 2.71 and 2.03, with 59, 42 and 36 branch pixels. All exceed the strict coherence limit of 1.65. Fish 8's 44.96 px span exceeded 25% of the 132 px Body reference width. Its median line width was 5.20 px. The retained experimental limit uses size, while the stronger score-recovery rule requires structural corroboration. **The Class B outcome for fish 8 warrants manual inspection.** Scale edges, fins, skeleton, wrinkles, texture and shadows can still resemble damage when no explicit artifact label is available.
* Normalized GLCM contrast changed by a median 0.47586 under blur, 0.19566 at half resolution and 0.02318 under JPEG. Only four samples had assessable full silhouette ratios. Their half-resolution median absolute width/length change was 0.00249, with maximum 0.01127. Repeatability of geometry does not prove a grade relationship.

## Release criteria and reproduction

For the next calibration, use verified whole-fish A, B and C labels and separately adjudicated Rejected cases. Include reviewed defect locations, scale, curvature, occlusion, natural coloration, lighting and camera changes. Deduplicate specimens and split by independent acquisition before fitting. The current builder requires at least 15 independent reference groups and all three quality classes. It also requires usable, disjoint validation data. Freeze the measurement protocol, weight profile and Model 2 checkpoint. Validate the feature against the prior and compare the paired final engine with the frozen baseline, including grade-specific errors, coverage, abstentions and false rejection. Reserve an untouched test cohort. Validate video tracking separately on labeled passes.

Run from `Thesis/sardinella-lemuru-ml` with the registered models, verified local media and Python environment available. The first command that runs Python reads the reviewed database in read-only mode. Generated intermediate records stay in the temporary fit directory.

```powershell
$env:FISH_INSPECTION_DB_PATH = "$PWD/tmp/grading-audit.sqlite3"
$env:FISH_PAUSE_ANNOTATION_AUTOTRAIN = "1"
$env:TAMBAN_RESOLUTION_ARCHIVE = "$HOME/Downloads/fish-research-dataset_20261220_190625.zip"
python -m src.evaluation.audit_reviewed_resolution data/consolidated/inspection_history.sqlite3 data/consolidated/learning_media tmp/reliability_fit --deployment
python -m src.evaluation.audit_grading_reliability $env:TAMBAN_RESOLUTION_ARCHIVE ../../reports/grading_reliability tmp/reliability_fit --infer
python -m pytest tests/test_grading_reliability.py tests/test_complete_anatomy_resolution.py tests/test_fusion_profiles.py -q
```

## Verification record

The full CPU run passed 4,467 tests and 141 subtests, skipped eight and identified one obsolete camera selector assertion. That assertion expected the previous direct API call. It now checks the selector delegation and selected device payload. All 68 focused checks passed on rerun, including the corrected assertion, grade changes, archive replay, numbering and verdict projection. The complete suite was not repeated after this test-only correction.

The offline Chrome exercise passed at widths of 1366 and 412 CSS pixels. It checked 30 consecutive operator numbers with nonconsecutive track identities, provisional labels, locked results, history, overlays and session reset. The fixture now preserves existing attributes on the application body. The test uses simulated tracks. The photo inference above used the real registered checkpoints.
