# Independent whole-fish collection and evaluation

Run these commands from `Thesis/sardinella-lemuru-ml` in the application Python environment. All review and fitting commands write separate files. They do not edit the learning bank, training roles, deployed coefficients or calibration configuration.

## Prepare the cohort before grading

Use [the source manifest header](sources-template.csv). Each row names an original still image relative to the CSV, a capture group, a derivative family, a source split, training exposure and an auditable acquisition log reference. Use one preselected image per fish. Keep frames of a batch, related media and derivatives together. Give every actual specimen a stable tag independent of the detector's track number.

* `calibration_reference` is for fitting. Existing bank captures must keep their original group and `learning_train` role. Set training exposure to `development` for previously used sources.
* `validation` and `held_out_test` require documented `unseen` exposure. Use separate acquisitions and physical specimens with no prior exposure to detector training, grading training or tuning. Reserve test for a frozen policy.
* Recruit all grades, including genuine rejections, across independent groups. The existing fitter requires at least 15 distinct quality reference groups and A/B/C for each eligible measurement. The paired policy check also needs independent validation groups. Include enough near-threshold holds to measure actual rescues and mistakes. A group count alone does not establish reliability.

The preflight compares original bytes and decoded pixels, capture groups, derivative families, physical IDs, and rotation/reflection difference hashes at Hamming distance four or less. It checks the learning bank and screens incoming holdouts against all 910 images in the local v7 segmentation corpus. Perceptual matching is conservative, and missed duplicates remain possible. The acquisition log must establish separation from other training media. Resolve any collision from source records before collecting labels.

```powershell
python -m src.evaluation.blind_grade_review prepare captures.csv tmp/batch01
```

For subsequent batches pass `--prior-registry tmp/admitted01/registry.json`. Each registry includes earlier identities and no grade labels. It protects against reusing earlier held-out fish. Supply registries for any other separate collection branches. Keep the private packet and original media for audit.

## Review without model grades

Give the reviewer only the generated `review` folder, including its PNG images. Open `index.html` locally. All detected fish appear regardless of the automated outcome. Reviewers can inspect the full frame, zoom to the highlighted detection and inspect the exact sampled pixels. They select a grade or withhold, record the specimen ID, and independently assess integrity, cracks and mask ownership. The page requires a reviewer, log reference and explicit independent-assessment confirmation. It downloads the completed JSON locally. Keep the tab open until downloading. An attestation is a recorded claim and should be checked against the human review log.

The supplied regression image is already prepared in `tmp/coverage_review/review`. It belongs to the training bank. Its reviews can inform development, never independent validation. Keep the private `packet.json` away from the reviewer. The packet binds observation IDs, images, model output, measurements and role assignments to a SHA-256 digest.

```powershell
python -m src.evaluation.blind_grade_review assemble tmp/batch01/packet.json answers.json tmp/admitted01
```

Assembly checks for mismatched packets, changed pixels, unknown answers, incomplete review, duplicate specimen IDs and cross-role identities. A withheld observation stays in `withheld.json`. A human grade on a fish with an unusable or unchecked mask remains eligible for comparing automatic decisions. Its measurements cannot enter the blind calibration fit. Changing a mask review cannot override measurement reliability, exposure or ownership checks. Uncertain damage is never assumed present. Missed detections require a separate detection audit. These coverage rates concern detected fish.

## Fit and compare without opening the test file

```powershell
python -m src.evaluation.build_whole_fish_calibration --records tmp/admitted01/reference.json --learning-records tmp/admitted01/validation.json --output tmp/fit01
python -m src.evaluation.coverage_study tmp/admitted01/reference.json tmp/admitted01/validation.json --output tmp/fit01/comparison.json
```

The fitter respects the source split in each row. The second input flag accepts additional records without changing their split. The model study uses one identified Model 2 checkpoint and the canonical optional-Tail policy. Never combine grades from different checkpoints in a paired comparison. Keep `test.json` sealed during development. Feature fitting produces a proposal only. Its statistical checks and the separate checkpoint-specific paired validation in the deployed fusion loader still apply. The study has no activation path.

## Reproduce the audit

```powershell
python -m src.evaluation.audit_reviewed_resolution data/consolidated/inspection_history.sqlite3 data/consolidated/learning_media tmp/study --deployment
python -m src.evaluation.audit_whole_fish_sources tmp/study/learning_reference_records.json tmp/study/sources.json
python -m src.evaluation.coverage_study tmp/study/learning_reference_records.json --archive "$HOME/Downloads/fish-research-dataset_20261220_190625.zip" --output tmp/study/comparison.json
python -m pytest tests/test_coverage_study.py -q
```

The source inventory uses the current app databases, workspaces and configurations. Its archive directory defaults to Downloads and accepts `--downloads`. Archived AI events enter the separate unlabelled comparison only. The classifier never learns from a recommendation.
