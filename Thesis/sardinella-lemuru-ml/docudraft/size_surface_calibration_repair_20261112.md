# Size and surface calibration repair — 12 November 2026

**Calculation defects are repaired and deployed. Size/surface grading calibration still does not pass validation.** These outcomes must remain separate: improving measurements does not establish that those measurements predict the supplied quality labels.

## Defects fixed

### Body geometry

The former Body centerline was forced toward the mask's projected corners. At skewed ROI endpoints this made the local tangent unstable; a supposed perpendicular width ray could point along the Body. In an actual cached SAM window, it reported maximum width **113.5 px**, length **156.6995 px**, W/L **.724316**. The native transverse silhouette profile was only approximately 61 px wide.

The new `body_size_geometry.py` uses the existing width-weighted smooth cubic anatomical axis, trims projected corner samples outside owned pixels, and intersects the smooth local tangent with native boundaries. Perpendicular rays use that smooth axis. The same example now measures **61 px** maximum width and **127.6656 px** anatomical window length, W/L **.477811**. This is an assigned Body observation-window measurement, not complete fish length or a physical centimeter measurement.

The method does not snap through missing foreground. Internal centerline gaps, inadequate transverse coverage, fragmented masks and the existing axis/profile checks withhold size evidence. No grade threshold, ownership rule or Head-integrity rule was relaxed. An analytic skewed-parallelogram control checks measured width and length against known geometric dimensions.

### Surface extraction

Surface-pattern analysis previously depended on a 128-pixel texture view and was withheld whenever the texture-resolution requirement failed. That view could also discard native line detail.

Surface extraction now uses native exclusive Body pixels and the existing original-RGB two-sided contrast, boundary exclusion, broad-band, scale/parallel-texture and localization checks. It records candidate count, candidate area/Body area, maximum extent/validated Body length and total candidate skeleton/validated Body length. Length-normalized measurements remain unavailable when anatomical geometry is unreliable; native area/count measurements have their own valid scope. No insufficient image detail is upsampled.

A controlled 81-pixel-long Body window now retains a supported surface line while texture correctly remains unavailable at its 128-pixel sampling requirement. This demonstrates functioning native extraction, not verified crack diagnosis. Actual crack cause/severity still needs independently reviewed labels.

### Calibration selection

Candidate selection formerly minimized raw cross-validation loss even when metrics were available on different cohorts. Length-normalized metrics can exclude fish whose native area/count measurements are valid. Different cohorts have different class priors, so smallest raw loss can select less predictive evidence.

Selection now compares **paired cross-validation improvement over each cohort's class prior**, with simpler binning preferred for equal skill. Bin selection uses reference sources, not validation outcomes. The same statistical acceptance requirements remain. Failure reasons and the additional evidence required are now exposed in backend diagnostics and the Feature Monitor.

## Rebuilt references

All **1,437 accepted windows from 337 source images** were recomputed using cached MobileSAM masks. No model was trained or replaced, and no SAM masks were changed. Color and texture outputs were **identical on every reference window**; their established sampling protocol remains unchanged and distinct from corrected size metrology. References include the new geometry implementation fingerprint.

| Feature | Selected reference metric | Development Brier / prior | Improvement 90% source-group interval | Grade calibration |
|---|---|---|---|---|
| Size | Corrected Body W/L | .706246 / .704434 | −.040843 to .124431 | Not passed |
| Surface | Native candidate area / Body area | .694279 / .712805 | −.027770 to .033434 | Not passed |

The size comparison has 22 usable examples from seven source groups, including only two Class A examples. Surface area uses 44 examples from ten groups. These phone-gallery sources were previously examined during development; they are source-disjoint from reference fitting, **not a newly independent accuracy test**. Physical-fish independence is unknown. Original COCO test labels were not used for candidate selection.

An exploratory two-measurement histogram check also failed to establish improvement. Neither gate was lowered, neither feature was marked validated, and no score was manufactured to activate its configured weight.

## Fresh API verification

The running API uses Model 1 and Model 2 on **cuda:0**, with the existing MobileSAM checkpoint and configured decoder. Fresh inference on the annotated phone image and the six-fish crowded source produced **15 fish**, including four with retained native surface candidates. Surface candidates remain suspected patterns rather than confirmed damage.

The annotated photo retained two Class B and seven Ungraded fish. The crowded photo retained two Rejected and four Ungraded fish. All 15 grades and supports were preserved against the prior API results (support tolerance 1e-6), and all 12 saved review rows retained their original SHA-256. Color/texture still genuinely contribute on three quality decisions; size and surface are excluded from grading. The monitor reports no runtime/scoring contradictions.

The full regression suite passed **2,404 tests**, with six skipped and 127 subtests passed. A separate active-policy run passed **103 checks**, and the desktop/mobile Chrome monitor smoke passed all 25 checks. The new tests cover skewed ROI endpoints, missing centerline pixels, native surface extraction without texture upsampling, and fair calibration-candidate selection.

## Remaining requirement

The current part/grade annotations do not independently verify abnormal Body proportions or distinguish actual cracks from nuisance surface lines. Their measured relationships to quality remain insufficient for the requested scoring contributions. Activation needs verified examples paired with quality grades, with disjoint validation captures, or an approved feature-to-grade rubric that can itself be evaluated. An existing quality label alone does not establish a crack cause or an abnormal anatomical proportion.

`results/qa/size_surface_calibration_20261112/feature_review_template.csv` contains existing source paths, annotation references, source Body grades and corrected measurements. The feature-specific condition, ownership confirmation, reviewer and review-reference columns are deliberately blank. It creates no verified labels or approved calibration by itself.

Artifacts under `results/qa/size_surface_calibration_20261112/`:

- `calibration_v3/calibration_report.json`, `calibration_proposal.json`: rebuilt references and failed acceptance requirements.
- `width_probe.json`: the original unstable endpoint transects and smooth-tangent comparison.
- `joint_probe.json`: exploratory joint-histogram results; not used to activate grading.
- `preserved_features.json`: exact color/texture equivalence across 1,437 windows.
- `live_api/audit.json`, `feature_checks.csv`, two fresh response files and `before_after_preservation.json`: actual scoring/measurement checks and preserved reviews/verdicts.
- `software_checks.xml`, `active_policy_checks.xml`: regression results.

New native measurements are in `results/qa/body_calibration_20261112/native_body_v3/`. The production calibration artifact contains the matching protocols, statistical failure reasons and preserved validated color/texture references. The full 70/30 mixture remains incomplete.
