# Regression test results

## Targeted software checks

- The grading, anatomy, structural fusion, tracking, model rejection, export and media controls selection passed 558 tests and five subtests.
- A follow-up selection passed 138 tests covering the new crop retry defaults, mandatory rejection preservation during fusion, fallback color and texture provenance, model registry behavior and offline rules.
- The final video locking, grading, research export and provenance selection passed 168 tests and five subtests. The selections overlap.
- The scenarios use synthetic fixtures for reviewed missing anatomy, severe structural rules, out-of-order frames, temporary misses, competing scores, uncertain ownership and duplicate detections. Synthetic fixtures verify code branches and recorded provenance. They cannot measure field accuracy.

## Broader repository suite

The repository-wide run recorded 4,001 passes, 13 skips, 28 failures and 38 fixture errors while the follow-up fixes were in progress. Of its 66 non-passing cases, 60 reproduced on the untouched baseline. The 38 errors came from the same pre-existing Node export fixture. The other six cases passed after restoring explicit diagnostic scope and updating the rejection and crop-retry regressions for the revised policy.

This is a targeted verification result with a non-green broader suite. The historic browser test failures and model-switch fixtures remain documented separately from the live browser checks.

## Real inputs

- Before/after replay retained matching input hashes and verified the V4 and ResNet50 Mask R-CNN V3 checkpoint fingerprints. The latest archive overlay represents ten detected fish from one photo. [Replay outcomes](BEFORE_AFTER_EVALUATION.csv)
- All 11 supported checkpoints completed CPU inference on the same unlabeled photo. [Checkpoint audit](checkpoint_runtime_audit.json)
- The real browser photo upload returned three fish and downloaded a three-row CSV. Its research ZIP passed an integrity check and contained one original image and three fish decisions. [Responsive checks](UI_IMPROVEMENTS.md)
- The API accepted a three-frame MP4 generated from the local real image, finalized three distinct Ungraded tracks, and returned an intact three-row research ZIP with job runtime and track evidence.
- A labeled hardware conveyor run and independent whole-fish evaluation remain outstanding. The test environment used the IoU tracker fallback because the optional ByteTrack dependency was unavailable for the CPU runtime.
