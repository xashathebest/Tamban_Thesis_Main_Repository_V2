# Research dataset export

Use **Export Research Dataset** above the inspection results to export the
current source and grade filter. The same button in the inspection export
dialog uses its saved-session/date selection. Photo exports resolve immutable
learning observation IDs; video exports resolve completed server-side jobs;
history exports drain pending persistence and snapshot the selected records.
Expired video jobs require reanalysis. Client-supplied grades, measurements and
filesystem paths are not accepted.

The ZIP is built without model inference, calibration fitting, learning-bank
updates, or changes to AI grades. The Ungraded-only Review & Teach restriction,
independent Head rejection, and configured 70/15/5/5/5 architecture remain
unchanged. Export does not approve a calibration or enable excluded features.

## Archive layout

| Location | Contents |
| --- | --- |
| `manifest.json`, `README.txt` | Schema, algorithms, implementation hashes, runtime versions, counts and interpretation |
| `summary/fish.csv` | One row per fish: stable instance ID, original AI grade, source identity, split and principal dimensions |
| `summary/features.csv` | One row per scalar measurement, with scope, method, reliability and reason |
| `summary/grading_components.csv` | Configured, effective and applied weights, class evidence, contributions and exclusions |
| `summary/calibration.csv` | Protocols, sample counts, validation status and failure reasons |
| `summary/ground_truth_index.csv` | Annotation availability and partition index; labels remain in their role directories |
| `fish/<id>/` | Recorded AI event, mathematical measurements, predictions, decision trace, clipping, Head/orientation evidence, learning assessments and matched neighbors |
| `fish/<id>/recorded_geometry.json` | Exact recorded centerline, endpoints, maximum width and width profile |
| `fish/<id>/derived_geometry.json`, `width_transects.csv` | Recomputed complete centerline, smooth tangents/normals, every perpendicular transect, contour hierarchy and a comparison with recorded dimensions |
| `fish/<id>/pixel_distributions.json` | All-pixel HSV/RGB histograms, joint HS distribution, masked GLCM matrix/settings/statistics and LBP histogram |
| `fish/<id>/pixel_values.npz` | Every owned pixel's original x/y, RGB bytes and float64 HSV; load with `numpy.load(..., allow_pickle=False)` |
| `images/original/` | Original encoded bytes, once per content hash, with a recognized image extension |
| `images/decoded/` | Lossless decoded source pixels used by the feature pipeline |
| `images/crops/` | Original Model 1 parent crops with explicit bounds |
| `images/silhouette_crops/` | Crops spanning all retained silhouette extrema, independent of Model 1/Model 2 rectangles |
| `masks/<id>/` | Separate unedited SAM candidate, exclusive sample, visual context, supplementary Body sample, color proxies, anatomical predictions and localized crack candidate PNGs where retained |
| `calibration/snapshots/` | Exact current server calibration/configuration/report snapshots; recorded per-fish/session rules remain authoritative for historical decisions |
| `ground_truth/<role>/` | External annotation references, review labels, verification status and neighbor/case records, separated by role |
| `provenance/` | Source hashes, identities, acquisition sessions and transitive split audit |
| `artifact_manifest.json`, `summary/artifacts.csv` | SHA-256/size/provenance of each artifact; explicit reasons for every unavailable artifact |

PNG masks are original-frame, single-channel 0/255 images. Crop bounds use
half-open x1/y1/x2/y2 coordinates. Raw SAM output and exclusive owned pixels
are different evidence: conflicts are preserved in the former and excluded
according to the existing ownership rules in the latter. Bounding boxes are
never substituted for anatomical pixel masks. Crack masks describe localized
candidates, not verified cracks or severity labels.

Derived geometry reproduces the producer's tight native crop and two-pixel
zero padding. Width follows the smooth anatomical spine's normal, with a
pixel-center span plus one convention. Differences from recorded dimensions
are exposed rather than overwritten. This allows obsolete width calculations
to be investigated without rewriting inspection history. Derived artifacts
are not measurement validation, grading contributions, or expert annotation.

## Annotation and split safeguards

`configs/research_export.json` names the retained calibration evidence and the
external annotation directory. Missing reference files are reported explicitly.
External sidecars under `results/external_ground_truth/*.json` use:

```json
{"schema_version": "external_fish_ground_truth_v1", "records": []}
```

Each actual record should carry its source byte/pixel hash, `parent_bbox`,
`capture_group`, declared `source_split`, annotation source/reference and
verification status. Include `grade` and
`label_scope: "annotator_verified_whole_fish_grade"` only when supported by
the annotator. Head condition, crack severity and abnormal proportions require
their own explicit verification flags. Unknown physical specimen IDs remain
null. Legacy `coco:` and `hitl:` specimen fields identify annotation instances,
not independently verified physical fish.

Labels match inspection instances only through exact source hashes and
unambiguous bounding-box overlap, never appearance similarity or AI agreement.
Conflicting verified instance labels are withheld and quarantined. Source
byte hashes, pixel hashes, capture groups and known physical specimen IDs are
unioned transitively; cross-role groups are quarantined without moving their
historical splits. Check both `split_guard` and `annotation_eligibility` before
reuse. Historical calibration snapshots preserve prior overlap for auditing;
they are not a declaration of a clean training dataset. Validation and held-out
test labels must never fit calibration or enter learning.

Unknown specimens and unregistered near-duplicates cannot prove prospective
independence. The exporter exposes that limit. No automatic split assignment,
label verification or calibration fitting occurs during export.

## Evidence availability and validation

New still-image and sampled-video analyses retain unedited SAM candidate row
runs in their result records. Older observations cannot supply an unretained
raw mask. Live history or video results without retained original frame pixels
cannot acquire those pixels retroactively; their recorded masks and metrics
remain exportable, with original-image/pixel-recomputation limitations listed.
Expert anatomical masks, physical specimen IDs and feature-specific labels
are absent unless they were actually provided. A fish-grade annotation never
implies verified Head, crack, proportion or pixel labels.

The CSV #23 audit exports all seven recorded fish independently, including
Rejected/Ungraded fish. It verifies 4,138,417 owned pixels against their retained
source, preserves all seven AI events, and reproduces both available complete
geometries across 3,825 perpendicular transects. The other five complete-size
measurements retain their original unavailability explanations. Four historical
linked source groups spanning learning/calibration roles are quarantined.

Reproduce the pixel/math audit with
`.venv/Scripts/python.exe tests/verify_research_export_real.py`, and the Chrome
button/download check with
`.venv/Scripts/python.exe tests/research_export_browser_smoke.py`. Generated
archives and reports are under `results/qa/research_export_20261117/`. These
checks verify exported evidence, not improved grading accuracy or a newly
passed feature calibration.
