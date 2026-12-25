# Tamban crack and belly inspection

The inspection view now separates large dark patches, split-like lines and uniform line marks. Each is a reason to inspect the original fish. A dark patch can also be a shadow, stained tissue, a natural seam or a segmentation error. No example in the available archives has independent crack annotations.

## Reviewing one fish

Open the fish's crack panel and expand **Adjust experimental crack preview**, or use **Individual fish · pixel inspection**. Choose **Belly review · original** to locate a patch outlined in orange. Choose **Belly review · black and white** to see its exact pixels in black. White is the rest of the owned fish and gray is outside the mask. This requires a cached observation. Older records may lack these fields or the original pixels.

The upload crack comparison shows linear candidates in red and large dark patches in orange. Its binary mode shows the union in white. In the individual preview, **Combined inspection** retains the broader structural damage layer. **Export pixel inspection ZIP** saves separate white-on-black `body_opening_mask.png` and `linear_crack_mask.png` alongside the existing owned, accepted and uncertain masks. The candidate masks may overlap. Do not add their areas. The pixel preview does not rerun the models or change a recorded verdict.

## Diagnosis and changes

- The old linear detector could accept a long, high-contrast gradual shadow or closed outline. It also merged strong ridges with weak connected texture. In the upload view the general damage mask was shown as a crack mask, including regions with no line evidence.
- In `src/features/crack_structure.py`, `assess_structure` takes at most 96 perpendicular profiles on the centerline and checks the continuity and sharpness of both visible banks. An open fork or varying width supplies extra evidence. A uniform line stays reviewable. Gradual bands, closed contours and unreliable profiles have explicit reasons. `src/features/fish_surface.py` rechecks at most three localized cores of a tangled component within the original candidate budget. The first pass lost the simulated split in one textured case. The bounded recheck recovered it.
- A broad opening can be dark throughout its interior, where a local contrast filter has little response. In `src/features/masked_damage.py`, `_body_openings` uses grayscale relative to the current owned Body median and upper quartile, suppresses small specks and requires size, interior depth, nearby contrast and an abrupt visible rim. It excludes head and disputed pixels and skips camera-cut patches. The margin test is independent of image rotation. The masks do not identify the ventral side, so this is a location cue only. Missing Body support remains unavailable. These engineering settings are experimental.
- `analyze_masked_damage` keeps the broad damage mask and grading inputs separate from these diagnostic masks. The existing Body analysis of voids in segmentation remains separate. A geometric void alone cannot establish what is visible in a dark region.
- `src/inference/crack_screen.py` binds original native support runs to the source frame, ownership mask and track. The model adapter and still-image research path attach this evidence to the existing measurements. The decision audit, live summaries, candidate exports and frontend retain reasons. The live summary omits masks and contours. `src/api/inspection_preview.py` adds the two mask exports.
- `configs/weighted_support.yaml` keeps `require_crack_structure: false`. The existing 60/40 weights, 6% crack allocation, reliability adjustment, quarter-width size criterion and independent anatomical rejection stay active. The new patches never cast an extra vote. A pre-existing grading rule may still downgrade a mark flagged for review. For offline comparison, enabling the option requires source-matched split-like structure for provisional native crack evidence and consistent line geometry for the direct size override. The option is implemented in `supporting_feature_fusion.py` and `experimental_support_policy.py`. The optional corroboration study in `crack_shadow.py` also checks any supplied profile evidence.
- The December 22 export contains four size-rule changes to Class B on tracks 93, 46, 26 and 15. Three lack consistent line geometry and all four have unverified causes. Neither the archive nor the two annotation sets supplies independent crack labels for adjudication. The new screen cannot reconstruct missing source pixels.

## Validation

The reference revision is `573facc2a21bae2042858f0a2d52188872f0b94d`. Tests use native masks and pixel coordinates. No trained weights or calibration files changed.

| Check | Result |
|---|---|
| 48 controlled line scenes | The previous overlay marked all 12 gradual bands and all 12 closed outlines. The revised overlay marked none of those. It retained at least 90% of the target pixels on all 12 tapered splits and all 12 uniform lines and distinguished the two shapes. |
| 25 annotated Body textures, injected line | Both versions covered at least half of the target in all 25 cases. Median pixels outside the injected target fell from 7,293 to 633. Their real causes are unknown. |
| Same textures, simulated line-shaped shadow | Target overlap of at least half fell from 25 cases to one. The revised line screen still found split-like shapes somewhere on 18 of 25 **unaltered** patches. The component budget was reached on 23 of 25 unaltered crops. |
| Separate broad patch test | The new dark-patch mask covered at least half of the injected area in 25 of 25 cases. The old line mask did so in zero. At the same location the new mask reached this overlap in zero of 25 soft-shadow controls and zero of 25 originals. Marks elsewhere occurred on five original crops and one shadow crop. |
| Grading input comparison | Across all 75 broad-patch inputs the general damage mask, area, accepted count, coverage and reliability fields matched the reference exactly. |
| Real upload smoke | Model 1, Model 2 and MobileSAM returned seven detections. Five had measurable surface pixels. Four had sufficient Body support. Fish 1, 3 and 4 had patches for review. Ownership, mask area, candidate CSV round-trip and checkpoint hashes passed. Four additional synthetic wide-split checks exercised review thresholds and CSV/XLSX export. |
| GPU regression | RTX 2050, FP32, two warmups. Fixed, single and dense replays matched the existing reference for 43 track/frame observations, active identities, source frames, masks, verdicts, anatomical states, reasons and record creation. The three workloads created 2, 0 and 3 records respectively with no duplicate IDs. No speed or physical accuracy claim follows from this comparison. |

The injected patches are deliberately dark. Performance on real, faint, irregular, occluded or partly segmented tears remains unknown. For validation, retain the source photo, owner mask and both candidate masks. Have reviewers independently mark actual openings and similar normal tissue, label uncertain cases separately and keep all frames of a given fish together when splitting evaluation data. Review missed areas as well as flagged areas before changing the grading option.

## Reproduction

Run from `Thesis/sardinella-lemuru-ml` in the installed Python environment. Validation uses the local `Fish_Annotations_Cleaned.zip`, the checked-in test photographs and the reference Git object. GPU replay uses the same local recordings and dependencies as `reports/tamban_batch_profile`. That benchmark restores the historical sources in a temporary directory so the later diagnostics cannot contaminate the reference.

```powershell
python -m pytest tests/test_crack_structure.py tests/test_crack_structure_ui.py tests/test_visible_inspection.py -q
python tests/verify_crack_runtime.py --output "$env:TEMP/tamban-crack-smoke"
python ../../reports/crack_detection/validate.py
python ../../reports/crack_detection/dark_patches.py
python ../../reports/crack_detection/photo_check.py
python ../../reports/crack_detection/replay.py
node tests/provisional_display.js
```

See `validation.json` for line cases, `first_pass.json` for the intermediate result, `dark_patches.json` for the broad patch controls, `upload.json` and `photo_check.json` for upload checks, and `inspection.json` and `replay_summary.json` for replay evidence.
