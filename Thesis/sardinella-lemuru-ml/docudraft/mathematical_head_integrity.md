# Mathematical mask head-integrity analysis

Source: `WIN_20261105_13_41_33_Pro.jpg`; IDs below are the inspection viewer IDs, not left-to-right positions. Existing Faster R-CNN, parent detector and MobileSAM checkpoints were used with unchanged detection thresholds and GPU settings.

No independently verified labels exist. The new engineering score is explicitly provisional, not a probability or a calibrated anatomical classifier. Precision, recall and false-rejection rate remain unavailable. No image filename, displayed fish ID or manually assigned outcome enters the algorithm.

## Latest-image investigation

| Viewer ID | Result | Integrity decision | Every failed rejection gate |
|---|---|---|---|
| #1 | Ungraded | ungraded_overlapping | mask_ownership: frame_clipped; no_mask_contamination: overlapping_fish; native_frame_complete: head_may_be_outside_frame; analysis_crop_complete: analysis_crop_truncates_silhouette; no_unassigned_head: unassigned_head_overlaps_silhouette; body_evidence: body_silhouette_missing; anterior_truncation: severed_end_not_confirmed |
| #2 | Ungraded | ungraded_out_of_frame | mask_ownership: frame_clipped; native_frame_complete: head_may_be_outside_frame; analysis_crop_complete: analysis_crop_truncates_silhouette; independent_head_endpoint: head_endpoint_not_independently_clear; body_evidence: body_silhouette_missing |
| #3 | Rejected | confirmed_absent | None |
| #4 | Ungraded | ungraded_out_of_frame | mask_ownership: frame_clipped; native_frame_complete: head_may_be_outside_frame; no_unassigned_head: unassigned_head_overlaps_silhouette; tail_polarity: tail_landmark_contradicts_orientation |
| #5 | Class B | ungraded_out_of_frame | mask_ownership: frame_clipped; native_frame_complete: head_may_be_outside_frame; no_owned_head: owned_head_evidence_present; anterior_truncation: severed_end_not_confirmed |
| #6 | Ungraded | unverified_nondetection | anterior_truncation: severed_end_not_confirmed |
| #7 | Ungraded | unverified_endpoint_ownership | mask_ownership: anatomical_association_ambiguous; independent_head_endpoint: head_endpoint_not_independently_clear; no_foreign_head: foreign_head_overlap |

Fish #3 was already Rejected before this change and remains Rejected using existing silhouette evidence. Its irregular/slanted endpoint does not pass the new stricter plane test; the existing successful path is preserved.

Fish #4 is a separate parent instance. It has Body/Tail detections, unassigned Head evidence intersects its own silhouette, and the fish reaches the image boundary. Tail and cut-end polarity also disagree. These conditions continue to prevent a headless rejection. The new mask shape score cannot override them.

Fish #6 passes the existing source, ownership, Head-evidence, Body, orientation, clipping and centerline checks. Its only existing rejection blocker is an unconfirmed severed anterior end. The new native-mask endpoint is tapered and nonplanar; the stricter independent measurement also withholds. This unresolved case has not been relabeled to satisfy a requested outcome.

Fish #1 has contamination/frame/crop and unassigned-Head conflicts; #2 has frame/crop and Body-evidence gaps; #7 has unresolved Body association, unclear endpoint ownership and foreign Head intersection. Fish #5 retains Class B. No safeguard is waived for these fish.

## Per-fish mathematical measurements

Values use native owned-mask pixels. Centerline extraction alone uses a bounded, recorded working resolution. The first endpoint is anatomical anterior only when polarity can be established. Missing orientation-dependent values remain null.

| ID | Anterior/Body width | Anterior taper | Front-line residual / Body width | Contour curvature | Occupancy jump | Ideal-shape deviation | Provisional score |
|---|---|---|---|---|---|---|---|
| #1 | unavailable | unavailable | unavailable | unavailable | unavailable | unavailable | unavailable |
| #2 | 0.317610 | 0.582692 | 0.452952 | 0.709359 | 0.053571 | 0.193833 | 0.166667 |
| #3 | 0.151882 | 0.206581 | 0.241132 | 2.233948 | 0.098361 | 0.188690 | 0.333333 |
| #4 | 0.228261 | 0.257443 | 0.252478 | 1.187681 | 0.098361 | 0.091355 | 0.333333 |
| #5 | 0.235070 | 0.329768 | 0.295758 | 1.335329 | 0.131148 | 0.044765 | 0.166667 |
| #6 | 0.286550 | 0.408333 | 0.314910 | 1.158785 | 0.114754 | 0.074790 | 0.333333 |
| #7 | 0.172414 | 0.246781 | 0.319702 | 1.802330 | 0.081967 | 0.136471 | 0.333333 |

## Algorithm and conservative limits

Zhang-Suen skeletonization and a weighted geodesic diameter yield a centerline. PCA checks elongation and assists polarity consistency. Owned Model 2 Tail evidence establishes posterior; no fixed image direction is used. A silhouette-only polarity estimate can supply diagnostics, but the new rejection route requires an owned Tail. Perpendicular rays on the native mask measure 101 normalized widths. Component fragmentation, holes, unresolved branching, a centerline leaving the mask, accepted Head evidence and unresolved orientation prevent new mathematical support.

The terminal contour is sampled on native pixels across the central 90% of Body width. A fitted line permits slanted planes; normalized RMS residual measures flatness, dimensionless planar curvature describes the contour, and occupancy immediately before/after the plane measures abrupt termination. Shape deviation compares the anterior profile to an ideal smooth ellipse, explicitly a geometric surrogate rather than a verified intact-fish distribution.

The score is the fraction of six passed conditions: front coverage >= 0.90, normalized front-line residual <= 0.025, foreground occupancy jump >= 0.90, posterior/Body width <= 0.62, anterior/Body width >= 0.65, and anterior taper ratio >= 0.85. All six must pass, plus mask-quality and polarity checks. These are provisional conservative limits; none were tuned to make Fish #3/#4/#6 reject. Strongly irregular or slanted cuts can remain unresolved. Full thresholds, sampling positions, widths, skeleton coordinates, measurements and exact blockers are attached to each fish under `analysis.head_integrity.mathematical_geometry`.

This can supply an additional severed-end confirmation only after all existing source, ownership, neighboring Head, clipping, occlusion, Body, orientation and geometry gates pass. Existing successful detections retain their original decision source. A numerical failure withholds the new evidence and leaves the original path intact. Neither mask pixels nor anatomical ownership are modified.

## Future reference calibration

Use `python -m src.evaluation.head_geometry_reference --template PATH` to create an empty manifest. Reviewers supply verified labels, mask ownership, orientation, six measurements and specimen/image/capture-session identities. Reference, calibration and test groups must be disjoint; duplicates and unverified records are rejected. There must be at least five specimens of each label in each split; this is a workflow minimum, not statistical sufficiency.

Run `python -m src.evaluation.head_geometry_reference --manifest PATH --output REPORT`. The offline workflow computes reference medians/IQRs, standardized distances, a threshold from calibration data only, and held-out precision/recall/false-rejection rate. It never automatically activates a runtime rule. Empty input returns unavailable metrics, not fabricated zero error. Geometry-only metrics do not establish end-to-end pipeline accuracy.

## Validation

Validation artifacts are under `results/qa/mathematical_head_integrity/`: original API baseline, seven-fish output, both-checkpoint regression run, untouched native masks/ownership evidence and empty-reference status. See the completion notes below for final test and regression counts.

Final relevant regression suite: **472 tests and 21 subtests passed**. The last polarity-diagnostic refinement also passed all 65 targeted tests: unresolved orientation now leaves every anterior feature unavailable, and the profile explicitly records unresolved polarity. The skeleton method is recorded as a two-sweep weighted geodesic path; it is not claimed to find the exact diameter of every possible cyclic skeleton.

Real inference validation covered seven scenes with each of the existing Faster R-CNN and YOLO26m part checkpoints (14 runs). All 12 comparable prior regression outcomes were identical, including intact, rotated, overlapping, clipped, four-fish and six-fish cases. All 12 saved native masks in the six-fish comparison were byte-identical. Checkpoint hashes and active model selection were unchanged. The latest seven-fish scene produced the same grade for every fish before/after; this change has **not demonstrated additional real-image headless recall**. Tests establish behavior and preserved development regressions, not population accuracy.

The actual Analyze Media API also returned the new mathematical measurements for all seven fish with the existing selected Faster R-CNN model on GPU. Fish #3 remained Rejected, #4 remained Ungraded, #5 retained Class B, and the other four uncertain fish were not forced into Rejected. One initial API artifact predates the final diagnostic-only polarity refinement; its grades and other measurements are unchanged.

The final backend was reloaded while idle and verified healthy with Model 1 and Model 2 on `cuda:0`, with thresholds 0.50/0.25 unchanged. `after_api_final.json` confirms the final diagnostics: Fish #1 has unresolved polarity and all six anterior features are null; all seven grades match the original API baseline. Analyze Media is running with the final code.
