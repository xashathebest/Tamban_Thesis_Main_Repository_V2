# A/B/C/Rejected confusion matrices

The folder contains an individual matrix for each of the three models and a side-by-side comparison. A, B, C and Rejected combine body, head and tail classes from the existing 12-class matrices. Each observation is an annotated or predicted **part**, not a fish. An A-head matched to an A-tail contributes to the A/A cell: part identity is intentionally collapsed.

- `counts`: 5 × 5 matrix includes Background. Actual rows and predicted columns; the Background column is missed annotations and the Background row is unmatched predictions. Background/background is undefined.
- `percent`: each actual grade row is divided by its total including missed annotations; the Background row has no meaningful denominator.
- `matched`: 4 × 4 grade matrix excludes unmatched annotations and predictions, so it does not show misses or extra detections.
- CSV files contain the 5 × 5 counts and row percentages.

All matrices reuse class-agnostic, score-ordered, one-to-one mask matching at confidence 0.25 and IoU 0.50. Aggregating matched parts by grade does not recompute matching after grade collapse.

**Whole-fish grades are not established here.** The available reference annotations identify part classes but contain no verified fish identity linking the body, head and tail, nor an independent whole-fish grade. A valid whole-fish matrix needs fish-level reference grades and part-to-fish associations (or separately annotated fish crops) evaluated with a defined grading rule.
