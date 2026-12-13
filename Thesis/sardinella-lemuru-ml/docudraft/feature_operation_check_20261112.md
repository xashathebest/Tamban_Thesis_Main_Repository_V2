# Fresh feature-operation check — 12 November 2026

Two fresh requests went through the running Analyze Media API using the existing annotated phone photo `1000094984.jpg` and the crowded `WIN_20261105_14_14_54_Pro.jpg` source. They produced 9 and 6 fish respectively. This checks operational behavior and grading arithmetic, not accuracy on a new labeled test set.

| Feature | Calculated | Passed applicable checks | Actually applied |
|---|---:|---:|---:|
| Model 2 evidence | 14 | 4 | 3 weighted quality decisions |
| Size / H-W ratio | 9 | 0 scoring-eligible | 0 |
| Surface pattern / crack candidates | 9 | 0 scoring-eligible | 0 |
| Color / HSV | 9 | 9 | 3 |
| Texture | 9 | 8 | 3 |
| MobileSAM / mask support | 15 | 11 scoped mask checks | 5 decisions |

Mask checks can approve reviewed whole-fish support, an exclusive Body window, or independent Head-integrity geometry; they do not imply that all 11 masks have independently verified full-fish tissue outlines. Mask use includes three weighted quality decisions and the two independent Rejected decisions in the crowded photo.

The annotated photo returned two Class B fish and seven Ungraded. The crowded photo retained two Rejected and four Ungraded. The three applied quality mixtures used effective weights Model 2 **87.5%**, color **6.25%**, texture **6.25%**. Final classes did not change; feature evidence changed support values and could retain uncertainty. No labels or thresholds were changed to force a result.

The audit independently verified:

- Running calibration hash and configured 70/15/5/5/5 weights match the current artifact.
- Effective weights renormalize only eligible components and sum to one.
- Every actual component contribution equals its effective weight times its class evidence; component sums match recorded combined scores and accepted final support.
- Protected/unapplied mixtures have zero actual supporting contributions.
- Body W/L and H/W are reciprocal and agree with native width/length measurements.
- HSV fractions remain in range; eligible masks belong to the correct fish and have complete, exclusive Body windows.
- Texture has valid GLCM pairs/LBP pixels and uses no upsampling of insufficient native detail.
- Surface candidate extraction reports measurements without claiming verified crack causation.
- The frontend monitor agrees with the backend records, with **zero diagnostic inconsistencies** across the 15 fresh fish.
- All 12 saved review rows retained the same count and SHA-256.

**Remaining limitation:** size and surface features calculate measurements, but their class calibration failed validation and they remain excluded from scoring. One measured texture example is outside the fitted reference support and is correctly excluded. The complete 70/30 mixture is not active on these photos. There are no crack-cause annotations, so successful surface extraction/tests do not establish biological crack-detection accuracy.

Targeted verification passed **246 tests**: 75 calculation/monitor/fusion checks plus 171 damage localization/reliability, mask-ownership and texture tests. These tests include software positive/negative controls and do not substitute for annotated biological evaluation. No grading or model code was changed during this check.

Evidence under `results/qa/feature_operation_20261112/`:

- `audit.json`: source results, actual monitor counts, consistency assertions and unchanged review hash.
- `feature_checks.csv`: per-fish raw measurements, reliability, eligibility, exclusions, effective weights, actual contributions and before/after grades/support.
- `annotated_photo.response.json`, `crowded_photo.response.json`: fresh API responses.
- `software_checks.xml`, `extraction_checks.xml`: the 246 passing targeted tests.
