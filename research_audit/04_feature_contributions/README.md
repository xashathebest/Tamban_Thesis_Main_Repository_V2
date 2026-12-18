# Feature contribution and calibration audit

[Components](components.csv) contains one row per fish and input, from raw values, method, scope, reliability and approval through eligibility, weights, class-specific evidence, actual contributions, exclusions and leave-one-out influence. These are bounded class supports. They need not sum to one across grades.

## Fish 1

| Component | Budget | Reliability factor | Applied | Contribution to A |
|---|---:|---:|---:|---:|
| Model 2 | 70% | 1.0000 | 81.1596% | 0.608276 |
| Body geometry | 15% | 0.7400 | 12.8696% | 0.086226 |
| Color | 5% | 0.5800 | 3.3621% | 0.014121 |
| Texture | 5% | 0.4500 | 2.6087% | 0.014877 |
| Crack | 5% | excluded | 0% | 0 |

The eligible mass is 0.70 + 0.15 × 0.74 + 0.05 × 0.579962 + 0.05 × 0.45. Normalizing these products yields the applied weights. The top-level combination applies the reliability factor once. Each weight then multiplies that input's class support. The sum for A is 0.7234996777. An unavailable family adds no negative observation. The three head-absence decisions supersede all weighted contributions, even when candidate scores are available for review.

Size has three times the configured budget of each other supporting feature. Its scope factor exceeds those of texture and color on this fish. Color reliability is reduced for regional variation in yellow coverage. Texture is provisional and deliberately weak. The three features lower A support slightly without changing the class. In particular, the color vector favors B and still has a measurable effect. This case cannot establish that those penalties are optimal or excessive. Joint size and color rules can affect the same class. Strong crack evidence suppresses correlated surface texture unless candidate pixels were excluded. Further independence or generalization cannot be inferred from two photos.

## Counterfactuals

Two calculations answer different questions. [Frozen score ablations](ablations.csv) renormalize stored component values and apply the saved score threshold and, where specified, the anatomical override. They hold interactions fixed. [Policy replay](policy_replay.csv) captures pre-fusion observations once, changes the permitted family set and reruns the production combiner and physical rejection checks, including feature interactions. The extra validated-only alternative is a sensitivity check. It is not enabled. The proposed execution improvements deliberately preserve the existing mixture.

| Configuration | Fish 1 A support | Fish 2–4 |
|---|---:|---|
| Model 2 scores only, threshold 0.50 | 74.9481% | Three below threshold |
| Model 2 plus anatomy | 74.9481% | Three independent rejections |
| Plus size alone | 73.8602% | Same |
| Plus color alone | 73.6375% | Same |
| Plus texture alone | 74.3900% | Same |
| Plus crack alone | 74.9481% | Same |
| Original and optimized assisted fusion | 72.3500% | Same |
| Only validated supplementary features | 74.9481% | Same |

The score-only case is an offline counterfactual, never an inspection mode. The top supports on Fish 2–4 are 0.495003, 0.487433 and 0.499914. A missing detector output alone is insufficient to prove absence.

## Calibration evidence

All four saved normalized reference families are disabled and unvalidated. [Historical calibration](historical_calibration.csv) shows that each stored 90% bootstrap interval for Brier improvement includes zero. Size also has a negative point improvement. The historical color record includes 76 saved validation entries for a reported denominator of 77. The reported validation class counts do not include Rejected. These are archived feature-level diagnostics, not paired grading results for this implementation.

The earlier collector assigns a common grade to geometry-matched agreeing part labels under a recorded owner statement. Later project documentation describes individually graded parts and the lack of adjudicated whole-fish identities. All four historical validation lists use COCO identifiers. Neither record set supplies a verified one-to-one crosswalk to the fish evaluated here. Resolve that provenance conflict before using those records for whole-fish claims. See the [collector](../../Thesis/sardinella-lemuru-ml/src/evaluation/collect_whole_fish_references.py), [end-to-end limitations](../../Thesis/sardinella-lemuru-ml/docs/runtime_e2e_api_ui.md), and [independent validation workflow](../06_grading_validation/README.md). No weights were fitted or activated.
