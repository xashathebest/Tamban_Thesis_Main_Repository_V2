# Remaining limitations

- The latest archive has no independently verified whole-fish targets. Overall accuracy, balanced accuracy, precision, recall, macro F1, per-grade F1, a valid whole-fish confusion matrix, false acceptance, false rejection, Rejected precision and recall, Rejected-to-Class-A error, and anatomy accuracy are unavailable for this change.
- Six Class A outputs on the Full archived replay are additional coverage. Their correctness remains unknown. A separate expert review must establish which are correct and whether a remaining acceptance rule is too permissive.
- No validated site-wide automatic rejection rule supports yellowing, reflectance, length, width, curvature or deformation. Existing experimental Body scoring continues to have regional annotation provenance and lacks held-out whole-fish validation.
- Uploaded video keeps the strongest recorded source observation instead of fusing complementary parts across sampled frames. Physical data to verify identity through hard crossings and long occlusions was unavailable. No live belt run establishes hardware FPS, latency or counts under production conditions.
- One-image load and inference smoke checks covered the 11 available checkpoints. Before/after grading replay covered the active pair. Cross-checkpoint performance across acquisition conditions and backends remains unmeasured.
- Missing specimen IDs leave cross-capture identity uncertain. Export split guards reduce known leakage, but a source digest and job-local ID do not prove physical specimen uniqueness.
- Targeted software evidence can verify routing, gating and export integrity. Only independently labeled, batch-separated real specimens can verify generalization.
