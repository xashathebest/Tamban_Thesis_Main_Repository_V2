# Calibration and annotation protocol

This audit did not install an artifact. The records in this directory are AI observations, including when several models agree. The generated [blank manifest](calibration_template.json) contains no labels.

## Which data can be used

* Register a stable physical specimen ID at acquisition. Record source and duplicate groups, the original image SHA-256, the decoded frame pixel SHA-256 and the camera and lighting profile. Keep every view, augmentation, near duplicate and recording of a fish together. A track number is local to a session.
* Freeze an inventory of the actual model training set in `training_identities`. Each entry needs `specimen_id`, `capture_group_id`, `duplicate_group_id`, `image_sha256` and a nested `source.frame_pixels_sha256`. Document how inventory completeness was established. The software can check only the identities supplied.
* Reserve disjoint calibration, validation and sealed test cohorts before tuning. Record the reviewer, signed review ID and a whole-fish grade under the existing criteria. Reconcile disagreements independently. Do not fill an unknown physical ID with an image ID. The V2 manifest requires `physical_specimen_identity_verified` and `annotator_verified` to be true and an explicit human `label_source` such as `manual_review`. A program cannot authenticate the truthfulness of an attestation.
* Preserve the original model-only verdict and native measurements including ownership, fish, frame, source, extractor version, checkpoint and policy fingerprints. Use one representative per physical specimen. Fit each measurement protocol and acquisition domain separately. Never substitute an AI provisional grade, a part label or a majority of part labels for the signed whole-fish reference.
* Include examples near 50% support, close runners-up, partial visibility, missing required regions, normal dried flesh, scales, highlights, yellowing, severe browning, genuine tears, touching fish, clipping and utensils. Review endpoint identity, physical absence, occlusion and foreign ownership separately. Mark the usable mask and affected tissue. For a crack, trace its centerline, width and surface extent. Mark absent, suspected, unassessable and verified damage separately. Record how the reference width is defined.
* The existing fitter requires at least five independent specimens per class in both calibration and validation and checks eligible examples by feature. Those are software minima. Determine statistical power from independent acquisition groups before claiming improvement. Test must contain all target classes to estimate class-specific performance.

## Fit, compare and freeze

From the application directory, use a new output path for each candidate. Example commands use placeholder paths for the signed manifest and new results.

```powershell
py -3.14 -m src.evaluation.calibrate_decision_fusion template --output records-empty.json
py -3.14 -m src.evaluation.calibrate_decision_fusion fit --manifest signed-records.json --output candidate.json
py -3.14 -m src.evaluation.calibrate_decision_fusion evaluate --manifest signed-records.json --artifact candidate.json --output sealed-test.json
```

The command-line fitter withholds deployment eligibility when the training inventory is absent. The programmatic legacy V1 API retains its existing three-partition interface and marks missing training inventory explicitly. Use V2 for new work. An inventory fingerprint binds the fit to subsequent evaluation. The existing fit uses the calibration cohort for distributions and validation for selection. Inspect the paired capture-group bootstrap, coverage, macro F1, Rejected recall and false rejection rate. This command evaluates the decision-fusion artifact. It does not enable a different supporting-feature policy.

For assisted fusion, use the existing paired comparison in [the fusion audit](../13_fusion/) and require the exact measurement protocol, checkpoint, policy, independent source groups and frozen held-out reference. Measure Model 2 alone, anatomical overrides, one supplementary family at a time, the existing mixture and the candidate separately. A changed label without a signed reference is a disagreement. Do not select a policy on test outcomes. The existing [part-label pilot](../14_calibration/PROTOCOL.md) describes why that material alone cannot approve a whole-fish change.

Report the four true classes against five decision columns, including Ungraded. Overall accuracy divides correct predictions by all specimens. Selective accuracy divides by finalized specimens. Report coverage alongside both. Recall includes abstentions in the denominator. False acceptance counts a true Rejected fish assigned A, B or C. False rejection counts a true A, B or C assigned Rejected. Keep abstentions separate. An undefined conditional rate is unavailable.

## Severe defect consequence

The default reviewed structural policy remains disabled. New optional `defect_rejection_rules` accept discoloration, split, tear or deformity independently of crack calibration. A reviewed rule specifies its metric, measurement protocol, reviewed reference set, validation reference, grade Rejected and a validated minimum normalized ratio. No production threshold was supplied or invented. A rule alone is insufficient. A trusted automatic producer must provide matching current fish, frame, source, original-pixel digest, Body mask digest, bounded original-frame locations, confirmed Body ownership and measurement review. A clipped or contested defect region fails even if the whole specimen has a strong model vote. An unrelated obscured Head does not veto a source-bound rule. The current surface detector produces candidates and no such validated severe-damage feed is installed.

Require an independently reviewed confusion matrix and coverage impact for each named consequence before enabling it. Review the existing experimental A-to-B line-size cap separately. A line meeting the width criterion is not a certified crack or a severe-damage rejection.
