# Complete-anatomy grading audit

## Outcome

The two reported holds now have review recommendations. All ten automatic outcomes were preserved. These fish have no verified labels in the supplied archive. Neither the replay nor the available learning cases demonstrate a reduction in incorrect decisions or automatic abstentions.

The replay verified 426 archived files and used recorded measurements, scores, and source identities. It did not run a new detector over the image. See [archive_replay.json](archive_replay.json) for per-fish evidence.

| Fish | Body / Head / Tail | Baseline A support | Candidate A / B support | Result |
|---|---|---:|---:|---|
| 1 | A / B / Rejected | 49.97% | 49.98% / 39.47% | Review A |
| 4 | A / B / Rejected | 48.08% | 48.12% / 39.34% | Review B |
| 8 | A / B / unobserved | 66.57% | 63.77% / 43.33% | Existing experimental B limit |

Presence confidence is separate from quality support. The original mixture was already computed for both holds. Its Class A recovery path required agreement from Head and Body. The existing experimental size limit ran only after a supported A. Fish 4 had two candidate lines. The longest spanned 79.97 px against a cutoff of 50.50 px, a quarter of the measured 202 px width. No line met the strict independent damage corroboration check. The Class B Head and the size criterion support a review of B. Its 39.34% candidate support is below threshold. Neither the size criterion nor a quality label verifies a fracture. The pre-existing experimental A-to-B rule on fish 8 remains an experimental automated decision with an unverified damage cause.

## Decision handling

- Confirmed physical rejection has priority. Reviewed severity, ownership, frame and source binding, and a validated consequence are required for an independent structural rejection.
- The current policy uses Body 50%, Head 25%, and Tail 25%. Without Tail, Body and Head receive two thirds and one third. An optional Tail retains its grade contributions and cannot independently force a rejection override.
- Only low support and low margin can be reconsidered. Current reviewed measurements may transfer bounded support without rescaling a weak baseline to unity. A calibrated mixture can resolve a conflict when it independently passes the support and unique-margin requirements and agrees with a required region. Provisional evidence cannot be counted toward that calibrated result.
- Exposure, discoloration, yellow coverage, highlights, texture, proportions and surface candidate metrics remain subject to measurement and ownership gates. Shine is an optical proxy. No chemical oil measurement is implied.
- Live evidence can accumulate before temporal readiness. Video ranks a complete, reviewable observation ahead of an equally complete unresolved observation. Neither path combines different fish or promotes a recommendation into a locked verdict.
- Recommendations have separate weights, support and rationale. Final counts, automatic support and verdicts exclude them.

## Human review and calibration

[review_comparison.json](review_comparison.json) compares pre-fusion and post-fusion grades on the same new inference run. This is a development diagnostic. It does not compare two independently validated software releases.

The read-only learning store contained 13 verified reviews across three training captures. Deduplication left 12 instances. Two failed geometry matching. The 10 matched instances comprised six B and four Rejected. Six remained Ungraded, one Class B fish was rejected, and no rejected fish was accepted in either arm. The two correct post-fusion classifications came from the existing experimental crack limit. Only four fish had an eligible required pair. Reweighting by presence confidence produced no gain on that subset. No alternative was deployed.

The archived four calibrations failed acquisition validation, had a stale implementation fingerprint and used independent part labels as whole-fish truth. The new fitting run used current normalized measurements from reviewed fish. There were three usable size measurements and nine each for color, crack and texture. Reference class coverage and source groups were insufficient, and no eligible validation records existed. No calibration was enabled. Independent evaluation requires disjoint verified whole-fish cohorts across A/B/C and Rejected, linked to specimens, acquisitions and checkpoint exposure. Damage cause and severity require their own reviewed evidence.

## Reproduction

From the application root with its Python dependencies installed, run the following in PowerShell. The review audit command uses the local read-only learning store and writes a separate proposal under tmp.

```powershell
$env:TAMBAN_RESOLUTION_ARCHIVE = "$HOME/Downloads/fish-research-dataset_20261220_190625.zip"
python -m src.evaluation.replay_grade_resolution $env:TAMBAN_RESOLUTION_ARCHIVE
python -m src.evaluation.audit_reviewed_resolution data/consolidated/inspection_history.sqlite3 data/consolidated/learning_media tmp/resolution_comparison
python -m pytest tests/test_complete_anatomy_resolution.py -q
node tests/provisional_display.js
```
