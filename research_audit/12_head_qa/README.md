# Tamban Head verification QA

18 December 2026 | Local tests with isolated inspection stores | **Hold deployment**

The software safety checks passed. The two archive photos showed material sensitivity to camera orientation. A separate expert endpoint test set is still needed to measure physical absence precision and recall. The active models, registry, quality weights and production score thresholds were left unchanged. No running service was restarted.

## Evidence and results

- [Final control metrics](metrics.json) cover 150 V3 test images from 38 disjoint capture groups, using 960 x 540 PNG inputs to the Quick API. This is a QA rerun after inspecting these cases. Capture groups do not certify unique specimens. These examples cannot establish specimen-independent generalization.
- The source contains 630 annotated Heads. Exactly one detected fish box covered over half of the mask pixels for 405 Heads with a unique one-to-one match. Of these, 30 followed direct Model 1 rejection. The remaining 375 passed through anatomy verification. The other 225 annotations were unmatched or ambiguous. The matching rule is for evaluation only.
- **0 of 375** matched Head controls were rejected for physical absence. Of those 375, 311 were reported present, 43 occluded or out of frame and 21 uncertain. Nine were expert Rejected-quality Heads. Eight were reported present and one had unresolved visibility. Ordinary quality rejections are excluded from the physical absence error count. This is a conditional control result. It cannot establish a zero error rate for all fish.
- [Final API results](final.json) contain 676 fish detections. There were no contradictions in the checked state, reason, part and compulsory rejection fields. 208 were Ungraded (30.77%). Median Quick request duration was 2.19 s and p95 was 4.64 s. These are wall times on this computer with other tests running. They include image handling and API work. No conveyor throughput claim is made.
- [Mask QA](segmentation.json) verified all 30,319 original masks against converted class, image, annotation ID and segmentation data. All 596 Rejected-quality Heads remained Heads. The CPU verifier on all 150 resized full scenes achieved Head IoU 77.34%, Body 85.56%, Tail 50.82% and foreground mean 71.24%. This measures global semantic segmentation, not instance ownership, crop performance or severance recognition.
- The remaining automatic absence rejection, image 444 fish 3, had a Rejected Body annotation and no matched Head. The Body label is valid quality evidence. It does not verify the condition of the head end. This prediction remains unscored. Four parents with a Rejected Body ran crop recovery, including this one. None yielded a reliable new part.

## Safety defects reproduced and fixed

1. A stale, missing, shifted or mismatched supplied native mask could support an unclipped rejection. Native ownership, parent and exact foreground must now agree. A frame that changes after crop extraction also fails the source check. See the [negative controls](before.log) and the [late frame mutation reproduction](mutation_before.log).
2. Reused frame digests, invalid hashes and old frame numbers could supply or reuse live confirmation. New votes require a fresh SHA-256 digest and a strictly increasing integer frame number. An invalid observation cannot inherit a prior confirmation.
3. Rotation used pixel-center coordinates for bounding box edges. [Quarter-turn tests](rotation_before.log) reproduced a one-pixel offset and a dropped boundary box. The inverse transform now distinguishes pixel edges from centers.
4. The support panel could retain an earlier anatomical state. The published Head status now updates the panel and accepts both legacy and current confirmed absence values.
5. A dark obstruction can look like an abrupt cut inside the camera frame. The [source detail](occlusion.jpg) and [reduced-resolution detail](margin.jpg) show the concern on image 338 fish 2. A single new visibility safeguard checks exterior pixels from the suspected anterior tip to a nearby outward frame edge, within half a measured Body width and over one Body width across. It reuses the existing exposure rule. The 31-pixel bottom gap had a 90th percentile brightness of 15/255 (0.059), below 0.08. The system now withholds the absence rejection with `UG_HEAD_NOT_VISIBLE`. A dark background can also trigger a conservative hold. A dark posterior margin alone has no effect. An independent Model 2 quality rejection remains in force. This check cannot create a rejection.

Comparing the [first run](controls.json) and [rerun](final.json), image 338 fish 2 was the only change to grade, Head state, accepted parts, verdict code or retry status. The test image motivated the safeguard. This is a regression example. The [native-resolution check](native.json) at 1920 x 1080 reproduced the same two endpoint decisions. Image 338 fish 2 had a dark 60-pixel margin (14/255) and remained Ungraded. Image 444 fish 3 had a brighter 100-pixel margin (46/255) and remained Rejected. Neither image certifies the physical Head condition.

## Real model regression and orientation

The [archive replay](replay_results.json) uses the source bytes from the December 18 and December 17 ZIPs. It checks archive integrity, image and anatomy checkpoint hashes, then exercises Quick, Full from Quick, independent Full, disabled verifier and unavailable verifier. It also tests mirrored and clockwise quarter-turn PNGs. The 14 requests produced 97 fish records. The API and CSV projection agreed on each grade, Head state, reason text and code. The independent verifier remained diagnostic only. All five original-view paths agreed for each archive.

| Source | Original decisions |
|---|---|
| December 18, 10 fish | Fish 6 and 7 rejected for confirmed absence, fish 8 Class A, seven Ungraded |
| December 17, 4 fish | Fish 1 Class A, fish 2, 3 and 4 rejected for confirmed absence |

The [orientation check](transformations.json) maps transformed boxes back to original coordinates and uses reciprocal best IoU of at least 0.5. IDs may change between views. All matched IoUs exceeded 0.77. These observations measure repeatability only. No archive prediction was used as a label.

| View | Matched detections | Same Head state | Same grade | Original absence rejections retained |
|---|---:|---:|---:|---:|
| Mirrored | 14/14 | 14/14 | 13/14 | 5/5 |
| Rotated clockwise 90 degrees | 13/14 | 8/13 | 7/13 | 2/5 |

The quarter-turn lost the December 18 detection for fish 10. Fish 6 changed to occluded because the mask overlap check failed. Fish 7 acquired an accepted Head. December 17 fish 2 became uncertain because an unassigned Head overlapped its silhouette. All three changed from Rejected to Ungraded. There were no new absence rejections in the matched transformed views. Rotating the recovery crop does not make upstream fish detection, part association or segmentation rotation-invariant. An accepted Head cannot be erased solely by changing the shape interpretation. Additional expert-labeled views are needed before changing the inference policy.

## Verification coverage

- [Isolated suite](final_suite.log) passed 4,226 tests and 141 subtests, with 18 skips and 12 warnings. The [focused run](final_focus.log) passed 387 tests after the additional late frame mutation fix. These counts overlap. The 150-image rerun included the visibility safeguard. The final display synchronization and late frame check were verified separately in the focused tests and archive replay.
- [Chrome checks](ui.log) ran the actual panel and canvas functions on 15 saved results, including the visibility hold. They verified 30 endpoint markers and suppressed drawing for 60 invalid source, parent, frame and size contexts. This was an isolated DOM test. The full interactive dashboard and a physical conveyor were not exercised. The local environment reported that ByteTrack's optional lap dependency was unavailable. Live tests used controlled frame sequences.
- [Regression tests](../../Thesis/sardinella-lemuru-ml/tests/test_head_safety_qa.py) cover stale native evidence, replayed votes, frame mutation, crop geometry, visibility holds and support-panel consistency. Earlier failure logs are retained for reproduction.

## Reproduction

Run from the application directory in the configured CUDA Python environment, with the original archives in Downloads and the prior anatomy audit in place. Run the model workloads serially. The Chrome harness uses a temporary browser profile. The scripts overwrite their own derived reports and leave the first-run control baseline in place.

```powershell
$d = "$HOME/Downloads/Tamban_Training/tamban_mask_comparison_400_v3/tamban_prepared_6luue6o9/prepared/datasets"
$o = "../../research_audit/12_head_qa"
py -3.14 -B tests/run_model_free_isolated.py
py -3.14 "$o/segmentation_qa.py" "$d"
py -3.14 "$o/controls.py" "$d"
py -3.14 "$o/controls.py" "$d" --native
py -3.14 "$o/replay_qa.py"
py -3.14 "$o/ui_qa.py"
py -3.14 "$o/summarize.py"
node --check frontend/app.js
py -3.14 "$o/inventory.py"
```

[File hashes](sha256.csv) identify the code and evidence used in the audit. The existing [endpoint validation protocol](../11_head_anatomy/README.md) describes the missing expert endpoint and specimen information.
