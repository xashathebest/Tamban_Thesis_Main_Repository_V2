# Whole-fish feature extraction — 2026-11-17

MobileSAM's exclusive native instance mask is now the primary feature source.
`analysis.whole_fish_feature_measurements` records size, color/brightness,
texture, and localized surface candidates independently for each detected
fish. `analysis.body_feature_measurements` remains supplementary anatomical
evidence and is available in the viewer's supplementary Body disclosure.

The earlier full-fish overlay change only expanded the display context. Its
numeric producer still intersected the SAM silhouette with exactly one assigned
Model 2 Body box. Missing or ambiguous Body predictions, incomplete Body
windows, and Body-profile failures could therefore remove every feature
overlay. The new producer does not require Head, Body, or Tail predictions and
does not filter fish by their grade. It also runs when Model 2 is unavailable
or the analyzer has no quality-model object.

Extraction requests the native frame support rather than the Model 2 inference
crop, then computes on a tight, lossless bounding region of the actual mask.
Neither detector-box dimensions nor enlarged overlay polygons select the
measurement pixels. A failed neighboring SAM prompt only affects foreground
that actually overlaps its unresolved box; it no longer suppresses a spatially
separate fish during full-frame lookup.

| Feature | Primary calculation |
| --- | --- |
| Length | Native supported centerline between the two longitudinal silhouette extrema, including both endpoint sections. Endpoint direction is not labeled Head/Tail without independent evidence. |
| Maximum width | Every supported centerline section is searched. Each transect follows the local perpendicular and spans the outermost owned intersections. Includes visible fins; does not use the Body box. |
| H/W | Longitudinal centerline length divided by maximum perpendicular width. This is an image-plane proportion, not three-dimensional thickness. |
| W/L | Maximum perpendicular width divided by centerline length; reciprocal of H/W. |
| Brightness, HSV and discoloration proxies | Original RGB-derived HSV across every exclusive foreground pixel, with circular hue aggregation. Background, neighboring support and holes are excluded. Shadows and highlights are retained as observations, not inferred away. |
| Texture | Native masked GLCM pairs and fully owned LBP/gradient neighborhoods across the visible silhouette. No 128-pixel Body normalization or background interpolation. Sampling counts are recorded. |
| Surface candidates | Full visible mask, with silhouette/hole boundary and thin-fin margins, original-RGB two-sided support, geometric filters and repeated-texture rejection. Candidate minimum length is bounded at native resolution, so a small localized line need not cover 5% of a long fish. |

Lengths and widths use pixel-center spans plus one pixel. Width can span a
natural notch or hole between owned outer intersections; the hole contributes
no color, texture or crack pixels. Unresolved orientation, missing centerline
support, major fragmentation or excessive centerline irregularity withhold
size. No centimeter measurements are invented without physical calibration.

The new records are descriptive engineering estimates. Natural interior
markings cannot all be conclusively distinguished from cracks by image
processing alone. Retained lines are **suspected surface candidates**, with
unassessed severity and no inferred damage cause. Only their localized support
is highlighted in red; the whole silhouette is never rendered as a crack.

Source-frame identity, source pixels, parent identity, native dimensions,
ownership geometry and contamination checks remain enforced. Missing Model 2
parts alone are permitted for descriptive extraction. Foreign anatomical
evidence, true ambiguous ownership, merged masks, provenance mismatches and
excessive overlaps still withhold feature sampling. Shared pixels and unknown
neighbor-box pixels are never reassigned. Native masks and ownership verdicts
are unchanged.

Clipping and excluded ownership pixels make full endpoint-to-endpoint extent
uncertain. These fish still receive brightness/color, texture and local surface
analysis on valid visible pixels; complete size and its ratios are explicitly
unavailable. Each feature retains its own reason, so a size failure cannot
suppress usable surface evidence. The viewer does not silently substitute a
short Body window when a whole-fish size record is unavailable.

`whole_fish_mask_overlay` contains lossless row runs for the exact sample and
its HSV proxy regions. `whole_fish_geometry_overlay` and
`whole_fish_surface_damage` use original-frame coordinates and matching source
owners. Browser and server rendering select these primary records. The
default readouts, Feature Monitor and feature CSV/Excel columns select the same
producer; older saved analyses retain their legacy scope. New whole-fish
records take effect on reanalysis, after the backend has loaded the changes.

Model 2 and independent Head-integrity safeguards remain in place. Configured
weights remain **70/15/5/5/5**. Whole-fish methods have separate protocol IDs,
an implementation fingerprint, source checks and held-out calibration gates.
The original Body calibration artifacts were incompatible with these new
pixel populations and produced `calibration_measurement_protocol_mismatch`.
The subsequent [whole-fish calibration rebuild](whole_fish_grading_strategy_20261117.md)
uses the annotation classes and verified learning examples with a matching,
normalized whole-fish protocol. Its four candidates failed the separate
statistical validation gate and remain excluded for
`class_calibration_failed_acquisition_holdout_validation`. The Body reference
artifact remains archived. Independently approved whole-fish calibrations can
use the existing weighted fusion, while rejected/withheld anatomical decisions
remain protected. The verification results below describe the original
extraction audit; the calibration report contains the later grading evaluation.

Verification artifacts are in
[`results/qa/whole_fish_measurements_20261117`](../results/qa/whole_fish_measurements_20261117).
The local existing checkpoints were run on retained annotated and crowded
photographs and an isolated crop: **16 detections received 16 independent
feature records**. Eleven had sufficient exclusive surface evidence; five
retained explicit ownership/contamination withholding reasons. The crowded
Rejected fish #4 received surface analysis over **556,930 pixels**, compared
with **220,102** supplementary Body pixels. The isolated Ungraded fish used
**10,469 pixels**, compared with **4,049** Body pixels.

| Real scene | Detections / feature records | Usable surface analysis | Complete size |
| --- | --- | --- | --- |
| Annotated photograph | 9 / 9 | 6 | 3 |
| Crowded photograph | 6 / 6 | 4 | 0 |
| Isolated crop | 1 / 1 | 1 | 1 |

The isolated crop demonstrates changes to the actual calculations, beyond
display expansion:

| Measurement | Supplementary Body sample | Primary whole-fish sample |
| --- | --- | --- |
| Sampled pixels | 4,049 | 10,469 |
| Length (px, estimated) | 99.98 | 291.74 |
| Mean brightness (HSV V) | 0.60236 | 0.52431 |

In the annotated photograph, fish #4 fails overlapping-mask ownership, #6
contains neighboring anatomical evidence, and #7 fails fragmentation/overlap
checks. Crowded fish #1 and #6 have ambiguous anatomical ownership. Those five
receive explicit unavailable feature records rather than another fish's
pixels. Complete size is additionally withheld for annotated fish #3, #8 and
#9 because 23, 984 and 14 ownership-conflicting pixels were excluded. Crowded
fish #2, #3 and #5 touch the native frame boundary; #3 and #5 also have shared
pixel exclusions. Crowded fish #4 has 735 excluded shared pixels. All seven
retain valid surface analysis without claiming a complete anatomical extent.

The audit verifies exact HSV sample means, no shared owned sample pixels,
candidate containment, endpoint support, overlay containment and export scope.
Its JSON lists every fish and every unavailable measurement. These are
engineering checks, not a segmentation or crack-accuracy study. The real Chrome
fixture checks full-fish readouts, longer length geometry, localized candidates,
zoom/pan/fullscreen alignment, stale evidence, original comparison, mobile
layout and unchanged grades. Unit regressions additionally cover six
orientations, maximum width outside Body, missing parts, Rejected/Ungraded
fish, unavailable Model 2, detector-only operation, clipping, a failed neighbor
prompt, mask holes, short local cracks and incompatible calibration protocols.

Final checks: **2,546 tests passed**, six skipped, and 127 subtests passed.
All **37 Chrome checks passed**. See `validation_summary.json`,
`pytest-complete.log` and the browser JSON for the recorded results.

Reproduce the checks from the project directory:

```powershell
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=tmp/whole_fish_verification
.venv/Scripts/python.exe -m src.evaluation.verify_whole_fish_measurements --output results/qa/whole_fish_measurements_20261117
.venv/Scripts/python.exe tests/whole_fish_measurements_browser_smoke.py
```

Pass `tests` explicitly: archived source trees under `results` and `tmp`
contain duplicate test modules and are not the active suite.
