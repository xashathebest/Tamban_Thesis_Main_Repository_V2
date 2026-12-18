# Interpreting the four review warnings

| Fish | Engineering check that failed | Visible length, px | Reliable complete body, px | Exclusive pixels | HSV V |
|---|---|---:|---|---:|---:|
| 1 | Mask touches frame boundary | withheld | 1356.80 × 375.50 | 527,656 | 38.72% |
| 2 | Required head evidence unavailable | 1734.77 | withheld | 412,486 | 35.70% |
| 3 | Required head evidence unavailable | 1517.49 | 1342.08 × 325.50 | 345,415 | 31.95% |
| 4 | Required head evidence unavailable | 1367.76 | 1281.55 × 283.00 | 284,166 | 28.66% |

All four complete anatomical lengths are withheld. Fish 1 has a measured exclusive Model 2 body centerline and perpendicular width. Its body height/width ratio is 3.6133. Its unavailable whole-fish extent never supplies the 12.87% size weight. Other visible centerlines describe remaining foreground. Independent rejection overrides any potential size evidence on those fish. The legacy size fields describe the silhouette producer. Use the scoped summary and applied component fields for interpretation.

Research suitability requires stronger evidence than descriptive visible-pixel sampling. Keep the warnings. A missing head on a complete-anatomy mask check does not alone establish physical absence. Detection confidence, association ambiguity, body support, whole extent, individual feature validity, engineering checks and manual annotation verification remain separate. Bounding-box contact alone cannot establish occlusion. Existing ownership checks exclude neighboring intersections, withhold ambiguous or fragmented support and retain original candidates for review.

[Independent pixel check](pixel_check.csv) decoded all eight exclusive sample PNGs, checked mask hashes across profiles and reproduced the percentages from mean max(B,G,R) × 100/255. No sample pixel was shared by two fish. Disjoint samples can still contain incorrectly assigned pixels or background. No expert contour or tool masks were supplied. The [geometry parity run](parity.log) compared the original traversal against the optimized implementation on four retained and 60 generated masks, including rotated, perforated and split shapes. All statuses, reasons, raw values and width profiles agreed. Centerlines and axes agreed within 1e-9 px.

## Color and damage

The native exclusive mean is reported in percent. The separate owned color profile uses relative exposure, regional non-specular yellow, brown and dark fractions and a highlight proxy. Natural pigment, exposed flesh and lighting can explain similar colors. Neither a yellow pixel nor reflected light establishes a cause, defect, chemical oil level or moisture content. The separate surface measurement retains its own statistics when the sampling protocol differs.

The existing surface producer filters edge, texture and native RGB support. A strong candidate requires positive length, a skeleton/length ratio from 0.75 through 1.65, elongation at least 6, original RGB support at least 0.75 and contrast at least 18 on the 255 scale. The assisted policy requires reliable active crack evidence, at least one such candidate and positive clipped severity from skeleton length divided by the square root of sample area. The configured ramp runs from 0.12 to 0.85. Fish 1 had eight raw candidates, one strong candidate and density 0.03414. That is why it reported `insufficient_specific_native_crack_support`. Fish 3 exceeded the lower threshold at 0.12510 but its independent rejection superseded scoring.

Candidate positions are local to the tight measurement mask with a recorded frame offset. Relative lengths and widths require reliable denominators. Areas, geometric proxies and detector confidence do not certify severity. The interface distinguishes uninspected, extraction failure, inadequate image/mask/surface, inspected with no candidates, uncertain candidates and validated findings. A major automatic structural finding can reject an anatomically complete fish only under the existing source-bound, validated rejection rule. No new disease, tool, crack or discoloration classifier was trained. Reflection, scale, foreign-object, touching and clipping cases need independent annotations to measure real error rates.
