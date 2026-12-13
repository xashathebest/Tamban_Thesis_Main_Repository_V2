This report records the initial whole-fish calibration. The later
[features1 execution and width repair](features1_execution_20261117.md) contains
the current geometry protocol, replacement calibration and latest verification.
The measurements and statistics below remain evidence of the earlier run.

The whole-fish calibration was rebuilt on 2026-11-17 using the annotation
classes as the supplied whole-fish grades, following the dataset owner's
confirmation. The active artifact now matches the full MobileSAM measurement
protocol. It no longer rejects these measurements because they were calibrated
on Body-only pixels. **None of the four supporting features passed the separate
source validation gate, so none is currently allowed to change a grade.**

The subsequent [QA and fixes](whole_fish_strategy_qa_20261117.md) correct crop
coordinate handling, synthetic-padding acceptance and validation weighting in
mixed-class photographs. The active artifact and intervals below use that
corrected validation. Earlier artifacts remain available as historical runs.

The implementation preserves the configured weights: Model 2 **70%**, size
**15%**, cracks **5%**, color **5%**, texture **5%**. Eligible components retain
the existing renormalization policy when other components are unavailable.
Existing Model 1, Model 2 and MobileSAM checkpoints were retained; no neural
weights were trained. Independent headless rejection and the original required
anatomical evidence gates remain in force.

The reference collection contains **1,471 annotated fish instances from 337
original images**, plus **12 unique verified Human-in-the-Loop examples** from
three source groups. There were 1,475 Body annotation anchors; four instances
with conflicting or unresolved associated labels were excluded. A total of
573 augmentation variants were deduplicated. The learning database was read
without changing its reviews, splits or observations.

Anatomical parts are associated using geometry without consulting their grade.
Only a consistently labelled instance supplies a whole-fish class. Annotation
rectangles anchor collection; they do not restrict the measured pixels to Body.
MobileSAM supplies the individual silhouette, with existing ownership checks
and shared-pixel exclusions. Human class verification does **not** imply human
approval of the resulting segmentation or of the cause of a surface mark.
Records retain `mask_manually_verified: false` where appropriate.

| Cohort | Class A | Class B | Class C | Rejected | Original image/source groups |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference fitting | 186 | 385 | 222 | 391 | 273 |
| Acquisition/source validation | 14 | 25 | 67 | 93 | 42 |
| Official test | 0 | 1 | 43 | 56 | 17 |

Reference fitting uses the training WIN sources and declared learning-training
reviews. Phone-gallery training images and official validation images form
the validation cohort. Official test images never enter fitting, feature
selection, bin selection or calibration approval. Source hashes and declared
groups cannot cross these cohorts. A group here is an original image or a
declared learning source; independent physical fish identities across adjacent
photographs are unknown. Phone-gallery training images may have been seen by
the frozen neural models, so that cohort is a feature-calibration holdout,
not a claim of unseen neural-network evaluation.

All features use the full exclusive native silhouette independently of Head,
Body or Tail availability. Native brightness, HSV values, texture and localized
surface overlays remain available separately from the normalized descriptors.
Body measurements remain supplementary evidence. Rejected and Ungraded fish
receive the same extraction attempt and individual unavailability reasons.

| Measurement | Mathematical protocol | Important limits |
| --- | --- | --- |
| Size | Native supported centerline length between longitudinal silhouette extrema; maximum transect normal to the local centerline; H/W = length/maximum width, W/L = maximum width/length | Includes visible fins. Complete size is withheld for clipping, excluded ownership pixels, fragmentation or unresolved geometry. Length is a 2D image estimate, without a physical scale. H/W and W/L are reciprocal descriptors, not independent evidence. |
| Exposure and HSV | All owned pixels; V90 as exposure reference, V/V90, relative dark fraction below 0.45, relative value IQR, saturation and circular hue sine/cosine | Removes a scalar exposure gain. It cannot recover clipped highlights, heavy underexposure or an unknown illumination color cast. |
| Chromaticity | RGB divided by R+G+B; medians of log((r+0.01)/(g+0.01)) and log((b+0.01)/(g+0.01)) | No inferred per-fish white balance, which would erase possible discoloration. Discoloration descriptors are not independently verified freshness measurements. |
| Crack candidates | PCA-aligned whole visible silhouette at a canonical 128 px longitudinal extent; candidate area/fish area, candidate length/sqrt(fish area), candidate count*128^2/fish area | Existing original-color, interior, natural-boundary, repeated-texture and shape filters remain. Candidates are suspected marks, without expert crack-cause labels. |
| Texture | Exposure-normalized canonical owned interior; GLCM contrast/homogeneity/entropy, LBP nonuniform fraction, gradient and edge summaries | Masked neighborhoods and pairs only. Native lengths below 128 px are not upsampled into calibration evidence. |

Canonical resampling uses premultiplied alpha to avoid interpolation from the
background and erodes the accepted support by one canonical pixel. Native
measurements and native overlay coordinates remain intact. Normalized surface
measurements may use a valid visible partial region; complete size does not.
A visibility scope can influence grading only when that scope has A/B/C
coverage in its separate validation cohort. Severe exposure failure, stale
sources, ambiguous ownership and values outside reference support remain
explicit exclusions.

The annotated collection yielded reliable native/normalized producers for
701 size, 1,157 crack, 1,191 color and 1,162 texture records. These are
measurement availability counts, not counts of approved grading evidence.
Collection and learning audits retain all exclusions.

Class-specific distributions are stored for **A, B, C and Rejected** for every
configured metric: minimum, maximum, mean, standard deviation and 5th, 25th,
50th, 75th and 95th percentiles, with fish and original-source counts. Equal
source mass prevents crowded photographs dominating a class. For A/B/C
prediction, total mass is also equal across classes. Rejected distributions
are descriptive; supporting features cannot create or reverse an anatomical
rejection.

![Whole-fish class distributions](../results/qa/whole_fish_calibration_20261117/whole_fish_class_distributions.png)

This plot uses one median per reference source and class. The overlapping size
and texture distributions do not establish universal grade cutoffs. Crack
candidate density is especially sparse: nonzero reference measurements occur
in 22/172 A, 78/305 B, 39/181 C and 41/279 Rejected usable records. The zero
source medians in the plot do not mean the crack extractor was skipped.
Color differences can also reflect class-specific acquisition conditions;
Rejected photographs have a different capture date in this dataset.

The calibration compares transparent quantile histograms with 2, 4 or 8 bins
and a diagonal Gaussian class-density model. Gaussian variances are shrunk
toward pooled variance; temperature reduces excessive confidence. Parameters
are selected only using five folds grouped by original reference source.
The size density uses one ratio because the two size ratios are reciprocals.
No test labels or validation labels select the candidate. The selected
candidate then faces separate validation against a uniform class prior using
class/source-balanced Brier loss and 500 source-group bootstrap resamples.
Approval requires positive validation gain and a positive lower bound of the
90% gain interval, as well as class, scope, provenance and protocol checks.

| Feature | Selected reference model | Validation fish/groups (A/B/C) | Brier gain over prior | 90% source-bootstrap interval | Approved |
| --- | --- | --- | ---: | --- | --- |
| Size | W/L, 4 bins | 49/19 (7/10/32) | 0.06863 | [-0.00756, 0.15359] | No |
| Cracks | Normalized candidate count density, 8 bins | 77/21 (8/19/50) | 0.00531 | [-0.00031, 0.01628] | No |
| Color | Seven-dimensional Gaussian, pooling 0.25, temperature 2 | 77/21 (8/19/50) | 0.12868 | [-0.01137, 0.23349] | No |
| Texture | Canonical GLCM entropy, 8 bins | 77/21 (8/19/50) | 0.02496 | [-0.02880, 0.07949] | No |

The active `configs/supporting_feature_calibration.json` contains these actual
whole-fish references with `enabled: false` and `calibration_validated: false`.
Runtime exclusion is now
`class_calibration_failed_acquisition_holdout_validation`, with the statistical
failure available in the monitor. The old Body artifact is preserved at
`configs/body_feature_calibration_reference.json`. Changing flags alone cannot
pass the validator. An approved future calibration can resolve borderline
support/margin cases through the existing weighted fusion, subject to anatomy,
ownership, visibility, source and out-of-support gates. A deterministic
synthetic test verifies that route; it is not an observed accuracy gain.

Missing required parts now trigger one Model 2 inference retry on a padded
native crop of the individual fish. Real background remains; only known
neighbor fish pixels are suppressed. Synthetic padding never supplies accepted
part pixels. The same checkpoint and confidence floor are used. A 1024 px
input is requested; the installed backend transform remains authoritative.
Ownership, endpoint position, opposite-Tail consistency and competing-class
margin checks must pass. Original detections are never overwritten or boosted.
Existing Rejected Body evidence and independently established headless rejection
prevent a Head retry from erasing rejection. Live processing allows two crop
retries per frame; still-image analysis attempts all eligible fish.

Whole-fish frame contact, Head-side contact and Tail-side contact are recorded
separately. Head/Tail polarity must come from owned anatomical evidence;
otherwise the affected side is unknown. Tail-side clipping does not suppress
valid surface extraction elsewhere. These diagnostic fields do not relax the
existing independent headless rejection gates or infer a missing Head from
detector silence.

CSV #21 is reproduced from its retained source image and source hashes. All
six fish still have valid whole-fish crack, color and texture calculations;
none has trustworthy complete size because of clipping or excluded ownership
pixels. Four eligible crop retries produced no new reliable Head. One fish
already had Head and Body; the remaining fish's Head retry was withheld to
preserve existing Rejected Body evidence.

| CSV fish | Owned surface pixels | Head-side frame contact | Why complete size is unavailable | Remaining grade limitation |
| --- | ---: | --- | --- | --- |
| 1 | 545,410 | No native frame contact | Excluded ownership pixels | Head not reliably detected; silhouette does not prove severing |
| 2 | 603,930 | No; Tail-side contact confirmed | Frame clipping | Model 2 support 49.61%, below 50%; supporting calibrations failed validation |
| 3 | 353,956 | Unknown polarity | Frame clipping and excluded ownership pixels | Missing Head and insufficient reliable regions; Rejected Body alone is preserved as evidence |
| 4 | 335,055 | Yes | Frame clipping | Missing Head and low grade support |
| 5 | 588,099 | Unknown polarity | Frame clipping | Missing Head, insufficient regions and low support |
| 6 | 375,115 | Yes; Tail side also contacts frame | Frame clipping | Missing Head and low grade support |

CSV #21 remains **six Ungraded before and after**. It has no independent human
labels for these six detections, so it cannot supply an accuracy estimate.
The updated export explains unavailable measurements and excluded contributions
instead of fabricating scores to reduce the Ungraded count.

The final paired regression used 17 official test images with 100 annotated
fish: 1 B, 43 C and 56 Rejected, with no A. Geometry matching is strictly
one-to-one; ambiguous matches are withheld. Before and after both have 45
correct automatic verdicts (18 C, 27 Rejected), 24 matched Ungraded fish and
31 unresolved/undetected annotation instances. There were no wrong automatic
verdicts among those 45 matched decisions. That selective result does not
include unmatched predictions and is not 100% overall accuracy: overall
correct coverage is **45/100**. There are also 48 unmatched predictions,
including six Class C, five Rejected and 37 Ungraded outputs, whose correctness
is unresolved by the one-to-one annotation matching. Their counts are reported
per image separately. Grade counts on every test image are unchanged.

This test was repeated while repairing crop-retry safeguards. Its labels were
excluded from feature fitting and selection, but the final comparison is a
regression check, not a pristine prospective accuracy study. The missing A
test class, single B example, unknown repeated-fish identities and lack of
expert mask/crack labels prevent a broad accuracy claim. **No improvement in
accuracy or automatic grading coverage was demonstrated by this run.**

Validation completed with **2,565 passing tests**, six skips and 127 passing
subtests, plus **41 passing Chrome checks**, including actual class-reference
tables, statistical exclusions, normalization context, overlays and mobile
layout. The follow-up coordinate, head-integrity and fusion run passed 88
focused tests, and the actual six-fish source-pixel audit passed nine checks.
Weights, masks, independent rejection and saved-source checks have regression
coverage.

The next approval run needs additional untouched source groups with supplied
whole-fish labels, especially A and B, across lighting conditions and visible
region scopes. Record physical fish identities to separate repeated views,
and verify individual masks and anatomical conditions. For this calibration,
the problem is validation uncertainty and acquisition confounding, rather than
missing permission to use the existing annotation classes. Enabling the 30%
despite these results would bypass the requested safeguards.

Implementation and evidence:

- [Reference collector](../src/evaluation/collect_whole_fish_references.py), [normalization](../src/inference/whole_fish_normalization.py), [distribution fitting](../src/inference/whole_fish_distributions.py), [calibration builder](../src/evaluation/build_whole_fish_calibration.py).
- [Crop recovery](../src/inference/model2_crop_recovery.py), [anatomical clipping](../src/inference/anatomical_clipping.py), [fusion](../src/inference/supporting_feature_fusion.py).
- [Current calibration report](../results/qa/whole_fish_strategy_qa_20261117/calibration/whole_fish_calibration_report.json), [SVG distributions](../results/qa/whole_fish_calibration_20261117/whole_fish_class_distributions.svg), [collection audit](../results/qa/whole_fish_calibration_20261117/collection_audit.json), [learning audit](../results/qa/whole_fish_calibration_20261117/learning_collection_audit.json).
- [Final CSV comparison](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/csv21_comparison.json), [updated CSV](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/csv21_after.csv), [final test comparison](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/locked_test_comparison.json).
- [Validation summary](../results/qa/whole_fish_strategy_qa_20261117/validation_summary.json), [pytest output](../results/qa/whole_fish_strategy_qa_20261117/pytest-complete.log), [Chrome checks](../results/qa/whole_fish_strategy_qa_20261117/browser/anatomical_debug_browser.json).

Run from `Thesis/sardinella-lemuru-ml` with the existing environment:

```powershell
.venv/Scripts/python.exe -m src.evaluation.collect_whole_fish_references --output results/qa/whole_fish_calibration_20261117
.venv/Scripts/python.exe -m src.evaluation.evaluate_whole_fish_strategy --collect-learning --skip-csv --output results/qa/whole_fish_calibration_20261117
.venv/Scripts/python.exe -m src.evaluation.build_whole_fish_calibration --records results/qa/whole_fish_calibration_20261117/whole_fish_reference_records.json --learning-records results/qa/whole_fish_calibration_20261117/learning_reference_records.json --output results/qa/whole_fish_calibration_20261117
.venv/Scripts/python.exe -m src.evaluation.evaluate_whole_fish_strategy --test --calibration configs/supporting_feature_calibration.json --output results/qa/whole_fish_calibration_20261117/final_evaluation
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=tmp/whole_strategy_verification
.venv/Scripts/python.exe tests/whole_fish_calibration_browser_smoke.py
```

Calibration output is a proposal. Enable contributions only after the full
validator accepts the supporting evidence. The present active artifact is the
matching, statistically excluded proposal described above. Running the backend
requires reloading these modules and reanalyzing media; historical inspections
are not rewritten by calibration collection or validation.
