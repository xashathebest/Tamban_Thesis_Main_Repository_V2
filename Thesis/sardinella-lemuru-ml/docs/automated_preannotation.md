# Automatic pre-annotation and review

Run `./run_annotations.ps1` from the project directory and open
`http://127.0.0.1:8001/annotations`. Choose **NEW DATASET** and **Start / Resume
review**. Preparation runs in a separate persistent worker. The default target
buffer is 30 images (configurable from 20 to 200). The initial buffer must fill;
saved predictions are reused after restart. The worker continues through all
4,675 registered source images. Closing the browser does not stop preparation.

Enter approves, durably saves, and opens the next prepared image. A/B/C/D set
Grade A/B/C/Rejected; 1/2/3 set Head/Body/Tail. Shift-click selects multiple
masks; **Apply to associated parts** grades an established fish group. R refines,
Delete removes, S flags and skips, and Ctrl+Z undoes. Correction tools include
positive/negative points, single-click or rough-box additions, brush/eraser,
split and merge. Zero-mask failures remain accessible in **Difficult / skipped**.

## Model and data behavior

`Fish_Annotations_Cleaned.zip` is the primary reference: 345 images and 4,867
part annotations. Its original category mapping, images and annotations are
preserved. Model classes absent from its examples do not suppress geometry.

Pipeline version 4 uses the separately validated cleaned-baseline checkpoint
for anatomical geometry and the retained grading model for editable quality
suggestions. Grade uncertainty does not veto masks. Full-frame predictions are
followed by batched crop recovery only for missing regions; contained crop
fragments cannot duplicate existing anatomy. SAM 2.1 uses GPU inference when
available and caches image embeddings. Dark-background proposals supply
additional recovery prompts. Unknown recovered regions require anatomical
assignment, never invented Head/Body/Tail partitions. Pixel masks are stored
losslessly as RLE and PNG, including holes and disconnected areas.

Uncovered recovery pixels are calculated independently of uncertain fish
ownership, preventing complete anatomy from also appearing as a whole-fish
duplicate. Low-confidence grades and unresolved geometry remain reviewable.
Approved and manually corrected images are protected from background refresh.

The original zero-detection example had predictions below the old confidence
threshold. A second blocker was NumPy-valued association evidence failing JSON
serialization. Both are covered by the resumed implementation and tests.

## Validation and limits

On December 1, 2026, the geometry checkpoint passed the independent 45-image
original validation split for all three anatomical regions. Evidence and hashes:
`results/qa/automated_reviewer/anatomy_validation_20261201.json`. Evaluation uses
immutable revision 1 labels and does not promote the checkpoint's quality grades.

The final six-image GPU acceptance run covers B, worst-case damage, rejected,
best-case, mixed rejected, and the previously empty multiclass image. It checks
actual nonrectangular masks, saved PNG equivalence, reopen persistence, real
SAM positive/negative refinement, grade-only geometry preservation, approval
receipts, and verified export in an isolated QA workspace. Evidence:
`results/qa/hybrid_acceptance_20261201/report.json` and `checks.json`.
Production approvals were not created by QA. The annotation regression suite
and primary-baseline regression run passed 309 tests; the added concurrent-read
check also passed. Separate association tests passed. Transactional SQLite
listing summaries keep masks out of gallery and queue requests, and independent
WAL readers prevent background learning scans from blocking navigation.

Predictions still need human verification, especially damaged or overlapping
fish. These smoke tests prove functionality, not target-dataset accuracy.
Full-dataset processing continues in the background; its duration depends on
image complexity and hardware. Progress and measured ETA appear in the app.

Automatic graded-model learning remains gated: the primary validation set lacks
Grade B, Grade C and Rejected coverage. New verified training examples are kept
separate from predictions, but automatic graded-checkpoint promotion cannot be
validated until independent validation examples cover those classes. The
separate anatomical validation does not relax that gate. See
`annotation_active_learning.md` for the dataset and promotion safeguards.
