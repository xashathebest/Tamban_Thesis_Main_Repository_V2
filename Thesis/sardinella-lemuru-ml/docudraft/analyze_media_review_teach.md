# Analyze Media: grade once, remember on rerun

**Current simplified UI:** Dataset options is a floating dropdown with larger controls and does not expand the upload bar. Review & Teach now asks for grade, Head condition and reviewer; annotation source/reference inputs and both confirmation checkboxes are removed. The backend generates `RT-<observation_id>` references. Save records reviewer confirmation automatically; the audit uses `verification_basis=reviewer_selection` and does not claim an external annotation was inspected. Existing external-label records remain intact. Result labels show the grade/available score without Human-Verified badges; separate original/corrected provenance remains in storage and exports. The workflow description below records the initial interface and should be read with these changes in mind.

The simplified interface passed 55 focused tests and 21 desktop/mobile browser checks, including unchanged header height, visible dropdown controls, one-save review, remembered grades, and unchanged original AI fields.

The implemented scope follows the user's clarification: prioritize **Analyze Media images** and a simple correction workflow. Live inspection and video tracking are unchanged.

## Using it

1. Analyze an image and select an originally **Ungraded** fish in the viewer or expand its results card.
2. Click **Review & Teach**. Inspect the retained original crop, optional MobileSAM candidate contour, parts and geometry evidence.
3. Choose the annotator's grade, enter reviewer, annotation source and label reference, and confirm that it matches the external label. Head condition is separate and defaults to **obscured/uncertain**. Selecting intact/missing requires its own annotation confirmation.
4. Click **Save verified grade**. The viewer, grade groups and counts immediately use the correction, visibly marked **Human-Verified**. The original AI grade stays available in the evidence and exports.
5. Rerun the same image: the server restores the saved grade for that exact retained source/fish observation, including after a server restart. Renaming an identical file does not change its content identity. Reviewer/source fields are remembered locally; label references are remembered for that source image to reduce repeated entry.

Use **Edit verified grade** to correct or exclude a label, inspect change history, or delete the correction. A stale edit cannot silently overwrite a newer revision. Deletion removes its retrieval influence and future display; audit history and original evidence remain. An uncertain or disputed label is saved for review only and is not displayed as a Human-Verified Grade.

Originally Class A/B/C/Rejected fish have no teaching action and the server rejects attempts to review them through this feature. Their autonomous grades remain unchanged.

## What “remembered” means

For the same image and fish observation, this is reuse of an external-label-confirmed human correction. It is **not** a new autonomous Model 2 prediction and is not evidence of neural-network learning or generalization. The stored `quality`, `analysis.final_grade`, original confidences, grading counters and model predictions remain unchanged. Separate `learning.human_verified_grade`, `learning.learning_assisted`, `learning.display_grade` and `learning.display_grade_source` fields explain the displayed result. The rerun preview explicitly labels corrected fish Human-Verified; the original AI preview is retained separately.

Observation identity includes the source content hash, original-frame parent box/instance and pipeline fingerprint. The feature does not transfer a label merely because another upload displays the same Fish #. A different source, changed fish geometry/identity or incompatible pipeline does not silently inherit an exact correction.

A fish with ambiguous segmentation may receive a direct human correction for that exact image, but its case remains **review-only** for retrieval when mask ownership, orientation, source evidence, clipping or occlusion checks fail. Human confirmation of a grade does not validate generated masks or boxes: those have separate annotation flags.

## Similarity on new images

Reliable verified learning/train cases become available to the next analysis without retraining. The versioned bank is a SQLite-backed exact nearest-neighbor search over available normalized anatomical ratios and width-profile positions. Missing values stay null and are excluded from distance calculations; no zero imputation occurs. Each assessment records contributing features, distances, class agreement, margin, policy and bank version. Model/pipeline fingerprints must match and the query's own source group is excluded. Multiple cases from one capture group count as only one vote.

Engineering scales and similarity thresholds are explicitly provisional. The default requires at least three independent neighbors, adequate common features, close distances, limited spread, class agreement, a dissenting-class distance margin and reliable owned anatomy. It also preserves all anatomical/source safeguards. A missing Head detection alone does not establish headlessness.

**Automatic grading of new images is disabled pending independent validation.** Geometry alone does not establish a freshness grade. New images receive suggested reference matches for review rather than an ordinary AI grade or invented confidence. A learning-assisted result can never insert itself into the verified bank. Only external annotation-confirmed reviews can teach.

## Dataset discipline and future training

Open **Dataset options** before analyzing to select learning/train, validation, or held-out test and optionally supply a capture/root group. Split assignment is locked before retrieval. All fish from a source share its group/split. Exact content hashes, decoded-pixel hashes and provisional rotation/reflection-aware perceptual hashes detect duplicates and near duplicates. Cross-split conflicts withhold the learning workflow explicitly; they never fall back to training lookup. Perceptual grouping is a conservative heuristic and does not prove specimen independence: use capture groups for frames, repeated specimens and derivatives.

Held-out images cannot be reviewed into the bank or queried through online assistance. Validation examples can be stored separately but never become retrieval/training cases. Neither group is included in the future-training export. No held-out results were used to set thresholds. No precision/recall/false-Rejected or generalization claim is made without independent labels.

**Export verified labels** downloads a training-ready JSON manifest of eligible verified learning/train examples with original-image URI/hash, source group, fish box, contour encoding, separate mask/box validation flags, grade, Head condition, annotation provenance, review revision, descriptors and pipeline identity. A future training job must be deliberate and separate; saving a correction never starts one. Source images remain reusable for that later job.

## Persistence and API

The existing inspection SQLite database (`results/inspection_history.sqlite3`, or `FISH_INSPECTION_DB_PATH`) receives additive tables lazily:

- `learning_sources`: content/pixel/perceptual hashes, source group, locked split, original image URI and provenance.
- `learning_observations`: immutable original AI JSON, parent coordinates, descriptors and pipeline fingerprint.
- `learning_cases`: the current independently confirmed correction, annotation flags, revision, exclusion/deletion and learning readiness.
- `learning_case_audit`: append-only before/after snapshots and actor/timestamp for each actual change.
- `learning_bank`: monotonic version and explicit provisional policy.
- `learning_assessments`: source-bound retrieval outcomes, neighbors, distances, blockers and bank version.

Original image bytes live under `results/learning_media/<sha256>.source`. Candidate masks are retained as original-frame contour encodings in the AI snapshot; these are approximations, not pixel-exact mask ground truth. Crops/overlays are generated from the retained original source. No model weights are written.

Endpoints follow the existing LAN role/CSRF guard: operator access for mutations, viewer access for reads; local-only mode retains the existing trusted-local-user convention.

| Operation | Endpoint |
|---|---|
| Read original evidence/current correction | `GET /api/learning/observations/{id}` |
| Original crop / candidate contour | `GET /api/learning/observations/{id}/crop?overlay=true` |
| Confirm, edit, exclude or reverify | `POST /api/learning/observations/{id}/review` |
| Reassess against current bank | `POST /api/learning/observations/{id}/assist` |
| List corrections | `GET /api/learning/cases?offset=0&limit=100` |
| Delete correction, retain audit | `DELETE /api/learning/cases/{id}` |
| Change history | `GET /api/learning/cases/{id}/audit` |
| Future training manifest | `GET /api/learning/export` |

## Validation

The relevant regression suite passed **208 tests plus 9 subtests**. The final complete Analyze Media → review API → rerun path also passed all **18 workflow tests** in isolated temporary databases. Real Chrome passed **15 desktop/mobile checks**, including confirmation, initial empty grade selection, immutable AI fields, immediate viewer/contour grade updates, preserved already-graded fish, restored corrections, separate CSV fields, direct inspection-viewer access and edit/delete controls. Screenshot/report artifacts are under `results/qa/case_learning/ui/`.

Synthetic demonstration, not an anatomical accuracy result:

| Stage | Original AI | Human-Verified | Display |
|---|---|---|---|
| First analysis | Ungraded | none | Ungraded |
| Annotator-confirmed save | Ungraded | Rejected | Rejected · Human-Verified |
| Same image rerun / store reopened | Ungraded | Rejected | Rejected · Human-Verified |
| Correction excluded/deleted | Ungraded | withheld | Ungraded |
| New source without validated automatic rules | Ungraded | none | Ungraded, suggestions only |

The UI test uses simulated API responses; separate SQLite and FastAPI integration tests verify actual persistence, idempotency, restart, audits, exclusion/deletion, split isolation and the HTTP round trip. No fabricated human labels are inserted into the user's real learning bank.

Persistence/feature search adds CPU/disk work to still-image requests: content/pixel hashing, original image retention, JSON snapshots and linear candidate search. There is no added network model or weight update. Identical sources reuse their retained image file. The live camera path is unchanged. Raw AI model timings remain separate from this additional request overhead; no FPS improvement is claimed. The bank is intended initially for the collection scale in this project; large collections may need a dedicated index without changing provenance rules.

The deployed Analyze Media API was also checked with `WIN_20261105_13_41_33_Pro.jpg` using the actual selected Faster R-CNN model, Model 1 and MobileSAM. All seven original grades matched the prior saved baseline; Fish #3 remained Rejected, #5 remained Class B, and only the other five originally Ungraded fish were eligible for teaching. No human labels were fabricated for this check. The measured request took 55.14 seconds including neural inference and response handling; this is not an isolated measurement of learning overhead. All three checkpoint hashes and active model selection remained unchanged. The idle backend was reloaded and verified healthy with both neural models on `cuda:0`.
