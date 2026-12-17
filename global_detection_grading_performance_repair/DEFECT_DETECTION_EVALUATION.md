# Defect evidence evaluation

The submitted surface CSV contains 875 candidate rows and 2 rows without candidates. The supplied inspection includes no independently confirmed cracks or verified whole-fish grades. The candidate counts therefore cannot estimate crack precision, recall, or severity accuracy. The same limitation applies to the two automatic Head-absence rejections in the new replay.

The workflow retains owned candidate area, connected components, longest span, skeleton length, and source identity when available. Area comes from the union of retained candidate pixels. The review record can be deferred or unavailable and keeps its interpretation separate from severity approval. The compact grading CSV includes candidate summary fields without duplicating each pixel run. The detailed surface export continues to retain candidate records.

The current detector filters noise using ownership, original-pixel contrast, continuity, and repeated parallel texture. Known ambiguous regions remain candidates for review. An expert-labeled dataset of genuine cracks, splits, belly damage, and hard negatives such as gills, scales, folds, and shadows is needed to test discrimination. A dedicated defect detector and its deployment remain unevaluated.

Brightness and specular highlights can describe the acquisition and surface. An independent physical oil measurement would be needed to establish a relationship to oil content. The selected export's zero highlights alone provide no evidence for changing the thresholds.
