2# Tamban Thesis — Ungraded-Only Human-Verified Incremental Learning

## Implementation request

Implement a **Human-in-the-Loop, Ungraded-Only Incremental Learning** feature in the existing Tamban fish inspection system. The goal is to let the system benefit immediately from **annotator-verified corrections of Ungraded fish**, **without retraining or changing Model 1, Model 2, or MobileSAM**. The same verified images and labels must remain reusable for future model retraining after more labeled images are collected.

**Important distinction:** This is incremental *case-based learning* and mathematical reference calibration, **not online neural-network weight updates**. Never claim the neural networks have learned or been retrained when only a retrieval database has changed.

## Non-negotiable rules

1. **Eligibility is based on the original AI result.** Only fish with original result `Ungraded` can show **Review & Teach** or enter the learning workflow. Original `Class A`, `Class B`, `Class C`, and `Rejected` predictions are **not editable through this feature** and must not be overwritten by learned cases.
2. Corrections must be **confirmed against the annotators' fish-grade labels**. Store the label source, reviewer, timestamp, and verification status. Do not infer verified labels from AI predictions.
3. Keep the original AI prediction immutable. Save any annotator-verified grade and subsequent learning-assisted outcome as **separate fields**, preserving provenance and an audit trail.
4. **No retraining, replacing, or modifying weights** of Model 1 (YOLO), Model 2 (Head/Body/Tail grading), or MobileSAM in this task. Preserve existing detection, segmentation, grading weights and thresholds, head-integrity safeguards, GPU/CPU fallback, and current inspection functionality.
5. The system may assist on **new fish whose original AI decision is still Ungraded only**. Never silently promote uncertain or poorly segmented fish to a final grade. Do not blindly copy a label from the nearest stored example.
6. Persist all learning data across application/server restarts. Do not train on a held-out test set or use it for similarity lookup, threshold tuning, or debugging-driven changes.

## 1. Review & Teach UI

- On each fish that was **originally Ungraded**, add a **Review & Teach** action in its existing inspection details/evidence panel. Hide this action for AI-graded fish.
- Show the original image crop, fish ID, MobileSAM mask overlay, current head/body/tail evidence, why the fish was Ungraded, and available geometry measurements.
- Allow selection of **Class A, Class B, Class C, or Rejected**, plus a separate **Head condition** (`intact`, `missing`, `obscured/uncertain`) where supported by the annotation. Do not force anatomical certainty merely because a grade is known.
- Require confirmation that the selected grade matches the **external annotator-provided label**; let reviewer attach annotation reference/notes and flag uncertain or disputed labels for exclusion from learning.
- On save, show a distinct **Human-Verified Grade**; do **not** rewrite the historical original AI verdict. A manually verified grade is not proof of autonomous AI performance.
- Support authorized edit, correction, exclusion, and deletion of reviewed examples, with audit history and appropriate database/index updates. Guard against accidental duplicate submissions.

## 2. Persist each verified learning case

Create or extend storage using the project's existing database conventions. Use stable IDs and avoid duplicate/leaked cases. Store at minimum:

- Source image ID and content hash; original image path/URI; image provenance and annotation source.
- Parent fish instance ID, parent bounding box, crop location, and original-image coordinates.
- Original AI result (`Ungraded`), original per-model predictions/confidences, reasons for Ungraded, and model/pipeline versions.
- Reviewer-confirmed grade, Head condition if verified, reviewer/date, annotation reference, notes, verification status, and change history.
- MobileSAM mask path/encoding and quality/ownership metrics; do **not** treat masks as independently verified ground truth unless manually checked.
- Normalized geometric descriptors: centerline length, width profile, anterior-to-Body width ratio, endpoint flatness/curvature, taper, Body termination, part association, orientation reliability, and occlusion/clipping flags. Store `unavailable` for unmeasurable features, not fabricated values.
- Optional stable visual embeddings from an existing frozen feature extractor **if already available**; otherwise implement geometry-only similarity first rather than introducing a heavy new model.
- Dataset group/split (`learning/train`, `validation`, `held-out test`) and a flag indicating whether the case is allowed in retrieval and calibration.

Do not permanently bind a case solely to an unstable display fish number such as `Fish #3`; use persistent unique identifiers.

## 3. Incremental learning without retraining

After a verified eligible case is saved:

1. Validate its provenance, annotation consistency, mask reliability, and required geometry; mark unreliable cases as review-only rather than learning-ready.
2. Insert/update the case in a **versioned searchable reference bank** (e.g., k-nearest neighbors) using normalized anatomical features; index updates should become usable by subsequent inspections without neural-network retraining.
3. Compare only like-for-like reliable features, handling missing values rather than substituting zeros. Use normalization and distance metrics appropriate to feature scales; log which features contributed.
4. On a **future originally Ungraded fish**, calculate its features, retrieve similar independently verified cases, and measure nearest-neighbor similarity, class agreement, distance margin, segmentation quality, and anatomical orientation reliability.
5. Apply a **conservative learning-assisted decision** only when validated acceptance rules pass. Prefer multiple agreeing verified neighbors, reliable fish-owned mask evidence, and consistency with anatomical/head-integrity safeguards. A missing Model 2 Head prediction alone must never prove that a Head is absent.
6. Otherwise preserve `Ungraded`, show suggested matches as review assistance, and allow the reviewer to teach the new fish.
7. Display the outcome as **Learning-Assisted Grade**, not an ordinary Model 2 prediction. Record neighbor references, similarity measures, eligibility checks, decision reason, and learning-bank version.
8. Never automatically feed a learning-assisted prediction back into the verified case bank. **Only external annotator-confirmed corrections can teach the system.**

Initial similarity thresholds/weights should be clearly marked **provisional** and conservative. Do not invent validated confidence, accuracy, or threshold values. Add a calibration/configuration mechanism for later labeled development data.

## 4. SAM-based and anatomical requirements

- Use **Model 1** for individual fish detection, **MobileSAM** for individual fish masks, and **Model 2** for anatomical part evidence when available.
- Use each fish's **own** mask/part evidence, not nearby fish pixels or another fish's Head. Handle touching/crowded fish with mask ownership checks and optional targeted mask refinement.
- Make geometry orientation-independent via centerline/skeleton analysis plus PCA as appropriate; determine anterior/posterior using trustworthy Body/Tail/Head evidence, not image top/left/right.
- Compute normalized mask descriptors of the Head-side endpoint, width distribution, taper and blunt/abrupt Body termination. Do not treat endpoint flatness alone as proof of headlessness.
- Separate `Head present`, `Head missing`, `Head not detected`, and `Head obscured/unknown` states.
- If segmentation, ownership, anatomical orientation, frame clipping, or occlusion is genuinely ambiguous, preserve `Ungraded` unless independently sufficient, validated evidence resolves it.
- Use a human-verified `Rejected` example as support, not an instruction to reject all visually similar fish. Include verified intact/Class A–C cases among the learning examples to reduce one-class bias.

## 5. Future retraining readiness and dataset discipline

These **same images may be used now in the learning/reference bank and later in model training or fine-tuning**. They do **not** need to be discarded after use.

However, enforce strict experiment separation:

- Reserve an untouched **held-out test set before learning**. Neither whole images nor fish crops from a held-out source image may enter reference retrieval, calibration, or later retraining if that test set will be used for the final reported evaluation.
- Keep all fish/crops/augmented variants from the **same original source image** in one split. Check for duplicate and near-duplicate original images across splits to avoid leakage.
- Use the learning/train pool for today's verified-case bank and for future model training. Use a separate validation set for calibration/hyperparameters. Reevaluate any changed split or experimental protocol explicitly.
- Export a future training-ready manifest with **original images, verified fish grade, verified Head condition if available, fish box, validated mask if available, annotation provenance, and source grouping**. Human verification of grade does not magically validate generated masks or bounding boxes; flag each annotation type's status separately.
- Keep original annotator labels and corrections versioned. Later retraining must be a separate deliberate action, never triggered by saving a Review & Teach case.
- You can start collecting and learning with fewer than 1,000 images; 1,000 is the current collection goal, not a technical prerequisite for implementing retrieval-based learning.

## 6. Evaluation and scientific reporting

Create a reproducible baseline-vs-incremental comparison on **held-out, unseen** fish:

- Baseline: frozen current models and grading pipeline **without** learned case assistance.
- Learning-assisted: same frozen models **with** verified-case retrieval/calibration enabled.
- Track **Ungraded rate**, coverage of learning-assisted decisions, overall accuracy on all evaluable fish, precision/recall per class, **false Rejected rate for intact fish**, confusion matrix, headless detection metrics, crowded vs isolated performance, and latency/FPS.
- Include errors and abstentions: reducing Ungraded counts is not an improvement if incorrect classifications rise.
- Evaluate growth in learning-bank size (e.g., 0 / 25 / 50 / 100 verified examples, when available) using the same untouched test set, without tuning to its results.
- Display original AI result vs human-verified result vs learning-assisted result as three distinct categories in logs, exports, UI, and thesis tables.

## 7. Implementation and acceptance criteria

Before changing code, inspect the existing repository and trace the current **Ungraded** decision path, existing fish IDs, image/mask persistence, and grading result schemas. Reuse current architecture and API conventions; avoid unnecessary new dependencies.

Implement database migration/model, backend review/save/list/edit/delete operations, feature extraction and retrieval/indexing, inference integration, UI review control, provenance/audit logging, and automated tests.

**Demonstrate:**

1. An originally Ungraded fish can be confirmed against an annotator label and stored; an already graded fish cannot enter Review & Teach.
2. The case persists after a restart and is available for the next qualifying, originally Ungraded fish.
3. New fish with weak similarity, contaminated masks, or uncertain orientation **remain Ungraded**.
4. Existing Class A/B/C/Rejected decisions and existing grading/headless safeguards remain unchanged.
5. Deleting or excluding a case removes its influence from retrieval.
6. No model weights or original predictions are silently altered.
7. Case reuse for later training is possible via a documented export, while held-out evaluation images remain isolated.
8. Provide tests, before/after sample results, performance implications, and a brief technical explanation of the retrieval/calibration algorithm and where each datum is stored.

**Priority:** Build reliable annotator-verified incremental learning for **Ungraded fish only**, preserve existing autonomous grades, and make every saved example reusable for future retraining without compromising evaluation validity.
