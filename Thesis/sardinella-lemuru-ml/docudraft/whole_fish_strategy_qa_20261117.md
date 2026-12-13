The subsequent [features1 execution](features1_execution_20261117.md) repairs
whole-fish width normals and replaces the calibration with freshly measured
references. This report preserves the earlier QA findings and their evidence.

QA found and fixed three defects in the whole-fish grading strategy. Each was
reproduced by a failing regression test before correction. The fixes preserve
the 70/15/5/5/5 weights, neural checkpoints, mask ownership and independent
headless rejection.

1. Clipping diagnostics compared native part centers with crop-local silhouette
   coordinates. The clipping helper now declares the part coordinate space.
   Whole-fish calls use original-frame coordinates; head-integrity calls use
   their already translated mask-local coordinates. Native, offset-crop and
   actual head-integrity paths are checked for identical side classification.
   This changes diagnostic fields and does not waive a rejection gate.
2. Crop-retry boxes were checked against the original frame, allowing synthetic
   padding that mapped to a valid original-frame position. Boxes must now stay
   entirely inside the real crop bounds. A regression reproduces an otherwise
   owned Head candidate crossing one pixel into padding and confirms rejection.
3. Validation inherited Body-era weighting that downweighted a class's evidence
   when the same source contained more fish of another class. Whole-fish fitting
   and validation now both give each class equal mass and each source equal mass
   within that class. Adding B fish cannot change the weight of A evidence.
   The protocol is recorded as
   `equal_class_equal_source_within_class_v1`; approved whole-fish artifacts
   using the old weighting cannot pass the runtime validator.

The first coordinate correction also needed an integration fix because
head-integrity already translates its parts. That caller contract is now
explicit, and the final regression includes it. Intermediate evaluations are
retained under `evaluation`; **`final_evaluation` is authoritative**.

Reference fitting was repeated using the same 1,471 annotated instances and 12
verified learning examples. No measurements, labels or dataset splits were
invented or moved. All four selected candidates remain the same. The corrected
cross-validation losses and unified bootstrap evaluation are recorded in the
[new calibration report](../results/qa/whole_fish_strategy_qa_20261117/calibration/whole_fish_calibration_report.json).

| Feature | Validation Brier gain | Corrected 90% source-bootstrap interval | Grading contribution |
| --- | ---: | --- | --- |
| Size | 0.06863 | [-0.00756, 0.15359] | Excluded |
| Cracks | 0.00531 | [-0.00031, 0.01628] | Excluded |
| Color | 0.12868 | [-0.01137, 0.23349] | Excluded |
| Texture | 0.02496 | [-0.02880, 0.07949] | Excluded |

Every interval includes zero. The active configuration matches the corrected
whole-fish proposal, with all four statistical approval flags still false.
Its exclusion reason remains
`class_calibration_failed_acquisition_holdout_validation`, rather than a
measurement protocol mismatch. The prior active artifact is archived in
`results/qa/whole_fish_strategy_qa_20261117/calibration_before_qa.json`.

The real CSV #21 source was reanalyzed with the existing Faster R-CNN Model 2
checkpoint. The six-fish pixel audit checks sample/overlay counts, shared pixel
exclusion, exact native brightness, normalized chromaticity and exposure against
the source, crack candidate containment, overlay containment, source hashes,
matching calibration protocols and consistent native/crop clipping diagnostics.

| Fish | Exclusive sampled pixels | Crack/color/texture extraction | Complete size | Final grade |
| --- | ---: | --- | --- | --- |
| 1 | 545,410 | Available | Unavailable: ownership pixels excluded | Ungraded |
| 2 | 603,930 | Available | Unavailable: frame clipping | Ungraded |
| 3 | 353,956 | Available | Unavailable: clipping and ownership exclusions | Ungraded |
| 4 | 335,055 | Available | Unavailable: frame clipping | Ungraded |
| 5 | 588,099 | Available | Unavailable: frame clipping | Ungraded |
| 6 | 375,115 | Available | Unavailable: frame clipping | Ungraded |

Four eligible crop retries produced no accepted new part. One fish already
had Head/Body; another Head retry was withheld to preserve Rejected Body
evidence. Fish 2 remains the borderline example at 49.61% Model 2 support,
below the existing 50% threshold. The other fish lack reliable required
anatomical evidence and/or sufficient support. Failed feature calibrations
cannot safely supply the missing support. Per-fish reasons are retained in
the [pixel QA report](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/csv21_pixel_qa.json)
and [updated CSV](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/csv21_after.csv).

![Localized whole-fish candidates](../results/qa/whole_fish_strategy_qa_20261117/final_evaluation/csv21_whole_fish_candidates.preview.png)

Red regions are localized suspected candidates. Pixel containment is verified;
crack-cause precision, including confusion with internal anatomical lines such
as gill boundaries, is not established without expert surface annotations.
These candidates remain excluded from grading. Neither this overlay nor the
pixel audit establishes crack absence or verified physical damage.

The paired 17-image regression remains class imbalanced: no A, one B, 43 C
and 56 Rejected annotations. Before and after both produce 45 correct matched
automatic verdicts, 24 matched Ungraded outcomes and 31 unresolved/undetected
annotations. Additional unmatched predictions are reported separately, without
assigning them correctness. This repeated safeguard regression demonstrates no
accuracy or automatic-coverage gain; it is not a prospective validation on
independent physical fish.

The [validation summary](../results/qa/whole_fish_strategy_qa_20261117/validation_summary.json),
[full pytest output](../results/qa/whole_fish_strategy_qa_20261117/pytest-complete.log)
and [41 Chrome checks](../results/qa/whole_fish_strategy_qa_20261117/browser/anatomical_debug_browser.json)
record the completed checks. Chrome covers overlays, zoom/pan/fullscreen, actual
class-reference distributions, failed calibration explanations and mobile layout.

Final results: **2,565 tests passed**, six skipped, 127 subtests passed;
**41 Chrome checks** and **nine source-pixel QA checks** passed. The focused
coordinate, head-integrity and fusion run also passed all 88 tests. The final
17-image regression exactly matches the earlier recorded grade metrics.

Reproduce the pixel audit after source inference:

```powershell
.venv/Scripts/python.exe -m src.evaluation.evaluate_whole_fish_strategy --test --calibration configs/supporting_feature_calibration.json --output results/qa/whole_fish_strategy_qa_20261117/final_evaluation
.venv/Scripts/python.exe -m src.evaluation.verify_whole_fish_strategy_qa --directory results/qa/whole_fish_strategy_qa_20261117/final_evaluation
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=tmp/whole_strategy_qa_verification
```

The [strategy report](whole_fish_grading_strategy_20261117.md) describes the
reference provenance, normalization mathematics and remaining validation needs.
