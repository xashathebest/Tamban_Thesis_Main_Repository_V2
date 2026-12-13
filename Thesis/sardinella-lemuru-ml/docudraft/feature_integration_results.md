# Crack, anatomical-ratio and fish-only color integration

**Current grading policy:** [70% Model 2 + 30% calibrated supporting evidence](weighted_support_70_30.md). The provisional transfer stage described in later development work is now disabled; this report preserves the extraction-repair history and its original validation evidence.

Measurement/extraction defects are repaired and the graded-support paths are connected. **No independently validated biological thresholds or crack labels are installed**, so independently calibrated feature contributions remain zero. The user subsequently authorized a separate enabled provisional development grading stage; see [provisional_feature_grading.md](provisional_feature_grading.md) for its actual final-verdict effects, safeguards and limitations. The validated-only results below record the earlier verification. Dark-line candidates are not confirmed damage, inferred Body pixels are not reviewed anatomy, and manually saved grade corrections are not threshold validation.

## Root causes and repairs

| Finding | Repair |
|---|---|
| `RuntimeMaskContext.experimental_fish_mask()` and `experimental_body_mask()` called methods missing from `ExperimentalFrameSegmentation` | Implemented both methods with current-frame checks, explicit ownership blockers and immutable source masks. |
| Normal SAM mask access requires detected Head/Body evidence, withholding clean headless silhouettes from diagnostics | Separate diagnostic access permits missing Head/Body labels alone, without waiving geometry, clipping, ambiguous association, foreign anatomy or source errors. |
| Part HSV summaries used rectangular detection boxes and could include background | Whole-fish and regional summaries use the fish's mask. SAM mode never falls back to rectangular background statistics when its owned mask is unavailable. |
| Touching masks could share pixels used by features | Derived diagnostic masks exclude every shared neighbor pixel. Native SAM masks, prompts, ownership thresholds and anatomical assignments are not edited or reassigned. |
| Box overlap blocked local surface analysis even with separate silhouettes | A current, geometrically checked exclusive mask resolves box-only overlap for surface diagnostics. Genuine ambiguity/occlusion remains blocked. |
| Damage crops used the detector box, which can omit a few native fish pixels | Local surface evidence can inspect the safe interior of a partial crop. Partial crop status stays explicit and cannot validate whole-fish geometry. Boundary exclusion prevents crop edges becoming crack candidates. |
| A detector box meeting the frame was treated as a physically clipped fish | The upload path records box contact separately. Current native mask evidence must show no frame contact before that box-only restriction can be resolved. Explicit clipping remains a blocker. |
| Geometry width could be limited by a Body detector box's transverse boundary | Detector boxes localize longitudinal Body sections only. Full SAM section widths are retained; only independently reviewed Body pixels may replace the anatomical boundary. |
| Reference catalogs approve `body_mask_validated`, but downstream code expected `body_region_validated` | Normalize the existing explicit Body-mask approval after source/mask artifact verification. Explicit contradictory region approval is rejected. |
| HSV adjustment was a switch without an operational calibrated rule | Added source-bound color support before structural eligibility. It requires reviewed reference boundaries, specimens, provenance, capture context and reviewed fish/Body mask pixels. |
| Temporal hue averages could put 359° and 1° near 180° | Hue means now aggregate circularly. Other descriptive statistics retain their definitions. |

## Anatomical measurements

The existing PCA-aligned centerline/profile measures native silhouette sections. Rotation does not decide anatomical Head/Tail polarity, and rotated bounding-box height/width is not substituted for anatomy. Elongation, profile continuity, curvature, association, clipping and sampling-quality checks remain active.

Two explicit Body-based ratios are exposed:

- `anatomical_height_to_width_ratio`: longitudinal fish centerline length / maximum perpendicular Body width.
- `anatomical_width_to_length_ratio`: maximum perpendicular Body width / longitudinal fish centerline length.

They are reciprocal, dimensionless ratios; “height” here follows the longitudinal anatomy rather than the image's vertical axis. A 2D image does not establish physical 3D body thickness. Whole-fish oriented aspect ratio and Body-width/Body-length remain separate existing diagnostics. A missing owned Body region leaves Body-specific values unavailable. Estimated geometry stays in `candidate_measurements`; its appearance in the UI/CSV does not approve it for scoring or physical centimeter calibration.

## Color and crack interpretation

Regional HSV uses exclusive fish foreground intersected with an assigned part ROI. That ROI is **not** a validated anatomical part segmentation. Reviewed Body-mask pixels are used directly when available, and a Body color rule cannot activate using only a detection rectangle. Circular mean hue, saturation/value and existing discoloration/specular proxies remain descriptive until a policy is approved for the acquisition context.

Surface analysis uses a reviewed Body mask where installed, otherwise a checked exclusive diagnostic Body ROI or fish interior. The existing original-RGB contrast, dark-ridge response, geometry filters, boundary exclusion, skeleton and repeated-texture checks remain. Diagnostic lines remain `suspected`; no candidate establishes its biological cause, severity or absence of cracks. Unreliable masks remain unavailable. Reviewed crack findings still enter the existing source-bound structural stage independently of these automatic candidates.

## Grading stages and activation requirements

The original Model 2 Body/Head/Tail weights and evidence gates are unchanged. Existing headless Rejected decisions and genuine Ungraded results are preserved. Supporting evidence never fills missing required anatomy or promotes a failed baseline evidence decision.

1. Original anatomical grading and existing geometric support.
2. Reviewed color support, if enabled and source-bound validation passes.
3. Existing reviewed structural support/eligibility, so color cannot restore Class A after a validated major-crack restriction.
4. Existing independent head-integrity safeguards.

`configs/body_width.yaml` and `configs/structural_features.yaml` retain their existing settings. New `configs/color_support.yaml` contains **no invented thresholds**, no approved sample IDs and a zero default contribution. To activate color support, both `grading_engine.yaml`'s HSV switch and the reviewed color policy must be enabled. The policy requires valid reviewed reference boundaries, unique reference specimen IDs, distribution, reviewer/policy/reference provenance and matching acquisition source. Its support mapping and cap must be explicitly reviewed; the 0.10 hard maximum is a software guard, not a biological threshold. Runtime evidence must include reviewed ownership, measurement approval, native pixel hash matching, and reviewed Body pixels for a Body rule.

Color support transfers bounded A/B support toward the approved B/C target using the reviewed reference-excess mapping; it does not change the anatomical part weights or their original contributions. It cannot force Rejected, replace an existing Rejected result, pass an Ungraded baseline, ignore source mismatch or bypass score/margin gates. Crack and anatomical-width support retain their independently reviewed-policy requirements.

Current per-fish `feature_fusion` contains geometric, color and structural contribution amounts and exact withholding reasons. Default actual-image contributions are **0**, because the installed calibrations are unvalidated. Software tests demonstrate nonzero approved-policy plumbing, including a synthetic color control changing A to C with a 0.10 normalized shift while original anatomical weights/contributions remain intact. This is a software test, not a validated fish-grade claim.

Required before biological activation: reviewed native whole-fish/Body masks, true damage and nuisance-pattern negatives, independent anatomical reference measurements, acquisition-controlled color/grade labels, an explicitly approved support rule, and separate validation data. Existing Review & Teach grades do not validate masks, severity or thresholds. Untouched held-out evaluation sources must remain outside calibration.

## Real-image and CSV evidence

Both existing Faster R-CNN and YOLO26m part checkpoints were run with unchanged Model 1, MobileSAM and device settings on seven development scenes: latest seven fish, six crowded fish, previous four fish, isolated control, rotated isolated control, natural overlap and clipping. These are **14 model/scene runs and 52 fish observations**, not 52 independently labeled specimens.

- All 14 matching baseline comparisons preserved original grades, support scores, effective weights and head-integrity decisions.
- All **52 native masks were byte-identical** to the baseline. Exclusive derived feature masks do not alter them.
- Fish-only HSV was available for **18 observations**; ambiguous/clipped/conflicting evidence remained unavailable in 34.
- Body-specific ratio estimates were available for **10 observations**, with independent validation still pending.
- Surface analysis produced 10 observations with suspected candidates and 8 with no retained line candidates; 34 remained unavailable. These counts do not measure true crack precision/recall or establish absence of damage.
- All checkpoint hashes and active model selection were unchanged.

Selected Faster R-CNN examples, taken directly from the new CSV:

| Scene / viewer ID | Original grade | Fish-only hue mean | Estimated L / Body width | Estimated Body width / L | Surface result | Feature grade shifts |
|---|---|---:|---:|---:|---|---|
| Latest #3 | Rejected | 233.519° | unavailable (no owned Body region) | unavailable | 1 suspected candidate | 0 |
| Latest #6 | Ungraded | 213.691° | 5.038883 | 0.198457 | 2 suspected candidates | 0 |
| Rotated isolated #1 | Ungraded | 52.176° | 5.473347 | 0.182704 | 1 suspected candidate | 0 |

The ratio for Latest #6 remains an estimate with overlap/curvature/review blockers; it is not forced into grading. Latest #1/#2/#4/#5/#7 remain withheld for their specific ownership, source, clipping or association conditions, rather than being assigned fabricated values. Silver-fish hue can be influenced by reflections and low saturation; it is not itself a grade or accuracy measurement.

Evidence directory: `results/qa/feature_integration_20261111/`.

- `pipeline_final.json`: saved real model responses and source/checkpoint fingerprints.
- `feature_measurements.csv`: readable per-fish HSV, ratios, surface candidates, validation, contribution amounts and blockers.
- `feature_audit.json`: counts and exact baseline comparison results; accuracy/precision/recall intentionally null.
- Fourteen `*.standard.csv` files produced through the application's actual exporter; all original grade rows survived export.
- `native_and_csv_validation.json`: byte-identical mask count, checkpoint/selection preservation and CSV checks.
- `actual_api_final.json`: verified deployed Analyze Media response with measured HSV for latest Fish #3/#6 and estimated anatomical ratios for #6; the original grades remain unchanged.

Reproduce the compact evidence export without rerunning models:

```powershell
python -m src.evaluation.feature_integration_audit --results results/qa/feature_integration_20261111/pipeline_final.json --baseline results/qa/mathematical_head_integrity/regression_pipeline.json --csv results/qa/feature_integration_20261111/feature_measurements.csv --report results/qa/feature_integration_20261111/feature_audit.json
```

The final relevant suite passed **600 tests and 9 subtests**. The Analyze Media browser workflow passed **21 desktop/mobile checks**. Software controls cover native-pixel background exclusion, touching-mask exclusion without mutation, partial crop handling, rotation/reciprocal ratios, hue wrap, reviewed catalog compatibility, source-bound calibrated support, anatomical/Rejected/Ungraded preservation, and CSV serialization. No independently labeled real-fish accuracy metrics have been invented.

The backend was reloaded only after checking that inspection/camera activity was stopped and persistence drained. Both neural models remain on `cuda:0`, all 12 existing saved case revisions were retained, and the actual API check completed successfully. Refresh Analyze Media to load the new CSV/evidence fields.

## Additional functional verification, November 11

A fresh isolated Analyze Media backend was exercised over HTTP on the latest seven-fish, six-crowded-fish and previous four-fish source images. Its database and media were isolated from saved operator corrections. All **17 fish** retained their baseline AI grade, confidence, anatomical weights, score distribution and head-integrity decision. The standard application CSV exporter retained every row and its evidence.

- Six fish produced fish-only HSV. An independent OpenCV conversion of source pixels selected by saved native masks, with every shared neighbor pixel removed, matched all six reported measurements. Maximum hue difference was below 0.0001 degrees; saturation and value differences were below 0.000001. These are numerical checks, not grade-accuracy estimates.
- Five fish produced reciprocal anatomical ratio estimates. Six synthetic rotations also verify the measured dimensions against known ellipse geometry, rather than image-axis bounding boxes.
- Two fish produced three suspected surface lines. All **546 retained skeleton points** were inside exclusive fish-owned support. Synthetic end-to-end controls detected a line on the intended fish and withheld identical lines on its neighbor/background. Additional controls cover shadows, scale patterns, broad bands, highlights and mask edges. None establishes real crack cause or severity.
- The final combined software suite passed **435 tests and 5 subtests**, including active grading contributions under explicitly synthetic approved-policy controls for all three features, unchanged anatomical weights, source/ownership safeguards and CSV exports.

This verification also repaired two color issues: temporal summaries cannot acquire approval from only the latest reviewed frame when earlier contributing pixels were unreviewed or belonged to a different source; approved color contributions now report their actual score shift and explanation instead of claiming HSV was inactive. Repeated identical reviewed source pixels remain eligible under an approved policy.

Fresh artifacts are in `results/qa/feature_verification_20261111/`: `live_verification.json`, `independent_pixel_verification.json`, `software_checks.xml`, per-scene API JSON, readable measurement CSVs and standard application CSVs. `verify_live.py` reproduces the HTTP checks against an isolated backend on port 8001; `verify_pixels.py` independently recomputes the color and surface-support checks. The verification server is stopped after use.

**Functional scope:** extraction, localization, display/export payloads and approved-policy grading integration work. Biological calibration is still absent, so production score shifts stay zero. Suspected lines are not confirmed cracks, image ratios are not physical 3D dimensions, and descriptive HSV is not a validated freshness grade. No calibration approvals, labels or accuracy claims were invented to make these features appear active.
