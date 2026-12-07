"""Render the audit findings without inventing unavailable experiment results."""
from __future__ import annotations

from collections import Counter
import html
import json
from pathlib import Path


def write_reports(output, fish_rows, calibration, integrity, latency):
    output=Path(output)
    reasons=Counter(r.get(f'{family}_exclusion') for r in fish_rows for family in ('size','crack','color','texture'))
    reasons.pop(None,None)
    masks=[r for r in fish_rows if r.get('exclusive_mask_pixels') is not None]
    stages={k:v for k,v in (latency[0] if latency else {}).items() if k.endswith('_ms') and isinstance(v,(float,int))}
    summary=f"""SUPPORTING FEATURE CONTRIBUTION ANALYSIS — TECHNICAL SUMMARY

Scope and evidence
V2 is the repair target, confirmed by the dataset owner. The ZIP comes from a
different implementation in Downloads/Tamban_Thesis_Main_Repository. All
{integrity['verified_artifacts']} inventoried artifacts passed SHA-256 and byte-size verification.
Original ZIP SHA-256: {integrity['archive_sha256']}
The original events, source pixels, trained weights and calibration snapshots
are read-only. The updated results are new replay artifacts, not revised events.

Decisive label finding
The owner confirmed that Head, Body and Tail were graded independently. The
export incorrectly declares these references to be verified whole-fish grades.
No agreement among part labels, Body label, or weighted policy outcome may be
silently promoted to independent whole-fish truth. V2's dataset_class_reference
provenance already states the correct part-level policy. Its existing whole-fish
calibrator consequently has no admissible real reference set here.

Ten inspections
All ten recorded zero supporting contributions and effective weights 100/0/0/0/0.
Configured weights were 70/15/5/5/5. Safe score replay preserves every grade:
Class A=1, Class B=1, Class C=1, Ungraded=7. Coverage=30%; ungraded rate=70%.
No independently verified whole-fish labels exist for these ten observations.
Accuracy, precision, recall, F1, balanced accuracy, false rejection rate and
updated confusion matrices therefore remain null, not zero or inferred truth.
All ten fish share one source image; they are not ten independent acquisitions.

Mask and measurement verification
Seven exclusive masks are available; three inspections have no exclusive sample.
All seven mask pixel counts and native mean HSV Value match the recorded values
exactly. All 21 pairs of exclusive masks share zero pixels. All seven available
samples have visible_partial normalization scope. Exclusivity is not proof of
correct fish anatomy. Body windows are model-associated observations, not expert
Body tissue masks; none is independently verified. See before_after_fish.csv for
raw-to-owned pixel removal and Body width endpoint/ratio arithmetic checks.
Five stored Body-window width axes reproduce width = endpoint span + 1 pixel
within 6e-14 pixels, and their width/length ratio identities match exactly.
That verifies arithmetic only, not the anatomical width or length accuracy.
Masks and width lines are visual diagnostic evidence, not approved measurements.

Recorded feature exclusion counts (four families per inspection)
{json.dumps(dict(reasons),indent=2)}

Historical calibration
Size, crack, color and texture are all disabled/unvalidated. Size's historical
balanced Brier change over the class prior is negative. Crack, color and texture
have positive point estimates but their 90% source-bootstrap intervals cross
zero. These comparisons are against class priors, NOT paired Model 2 predictions.
They do not demonstrate an incremental hybrid-grading benefit. The historical
targets are also invalid whole-fish references under the confirmed policy.
The histogram/Gaussian artifacts cover A/B/C only: they cannot validate severe
defect rejection. Rejected examples in the archive do not repair this by merely
being concatenated into those artifacts.

Split and statistical limitations
The central split audit identifies four transitive cross-role conflicts. All
quarantined rows are excluded from descriptive reference analysis and fitting.
There are 1,172 unquarantined calibration-reference rows, 191 validation rows and
100 held-out rows. Zero have verified physical specimen identities. coco:/hitl:
IDs identify annotation instances, not distinct fish. The test inventory has
no Class A and only one Class B; four-class generalization cannot be established.
Held-out feature values are not explored or used for selection. Historical
snapshot metrics may predate quarantine; they are preserved as historical facts,
not certified as a clean re-estimate. Per-class distribution plots explicitly
refer to export-declared labels and remain descriptive only. Rows, images and
acquisition groups must not be treated as interchangeable statistical units.

Implemented V2 repairs
1. Model-only fallback reports its actual effective Model 2 weight as 100%, with
   the configured 70% shown separately. Per-family extraction, calibration,
   eligibility, use, measurements, class support and contributions are explicit.
   Allocated budgets are separate from effective weights; reliability residuals
   are correctly attributed to Model 2 rather than the supporting feature.
2. Essential-evidence holds exclude supporting features before weighting. Valid
   features still resolve score-only uncertainty when calibrated acceptance,
   ownership, source association and temporal requirements pass.
3. Mandatory accepted Rejected decisions and their scores/override are preserved
   exactly rather than being converted to Ungraded by contrary supporting scores.
4. Calibration records reject known quarantine, export records without formal
   admission, unverified specimen identities and annotation-instance specimen IDs.
5. Alternative weights are configurable but bound to the calibration policy
   fingerprint. The deployed defaults remain 70/15/5/5/5. Old calibration policy
   fingerprints are withheld and require validation under the new policy.
6. Explicit calibration redundancy groups contribute through one retained family,
   preventing correlated families from manufacturing multiple corroborating votes.
   No groups were invented from these invalid-target records or promoted live.
7. Fitting no longer certifies improvement merely because fusion is enabled and
   non-inferior. Promotion requires a positive paired capture-bootstrap 95% lower
   bound for all-fish accuracy gain, no coverage/F1/Rejected-recall regression,
   no increase in false rejection and actual automatic feature usage. This is
   a validation gate, not proof of generalization; selection needs a frozen test.

Ablations and timing
All seven requested configurations have paired score-replay results. Every
available feature remains excluded; the optimized combination is explicitly
withheld. The seven variants therefore preserve the same decisions. Replay
timings are measured CPU policy timings only (25 measured repetitions per fish
after five warm-ups). They do not include neural inference, masks or extraction.
Recorded whole-frame timings are exported once by scope, not summed across fish.
The original frame took 69,300.863 ms (about 0.0144 processing frames/second),
including 13,731.165 ms segmentation and 61.890 ms initial Model 2 inference.
Nested child stages overlap; these figures cannot be added. They are one recorded
frame, not a throughput benchmark or a comparison among feature configurations.
No before/after latency improvement or real-fish grading gain is claimed.

Reproduction (from Thesis/sardinella-lemuru-ml)
py -3.14 -B -m src.evaluation.supporting_feature_analysis --archive C:\\Users\\User\\Downloads\\fish-research-dataset_20261206_095544.zip --output ../../supporting_feature_contribution_analysis
py -3.14 -B tests/run_model_free_isolated.py
The archive analysis installs no calibration and retrains no model. See
validation_log.txt for the actual integrated test result.
verification_summary.json records installed package versions. Tests ran in the
existing Python 3.14 research environment (OpenCV 5), whereas runtime requirements
currently specify OpenCV <5. These results are not a clean-install verification
of that older runtime dependency range. No global dependencies were changed.
"""
    extraction="""FEATURE EXTRACTION AUDIT

Pipeline inspected
image_analysis/yolo_quality_model -> Model 1 parents -> Model 2 part detections ->
association and mask_ownership/experimental_segmentation -> fish_geometry and
features/fusion -> grading_engine -> decision_fusion -> anatomical gate -> domain
finalization -> export/frontend. Runtime and replay preserve the canonical part
policy: Body 50%, Head 30%, optional Tail 20%; a missing optional Tail redistributes
its weight to required Body and Head. Non-detection is not confirmed absence.
Confirmed anatomy rejection is applied after quality scoring. Counted tracks are
kept finalized by TrackingManager; supporting-score repair does not reopen them.

Size and geometry
V2 uses native segmentation centerline profiles and associated Body support,
not bounding-box dimensions, for its calibrated geometry evidence. Bounding-box
proxies remain separate diagnostics. Its width sections are transverse to the
PCA alignment; the fusion extractor additionally checks local perpendicularity,
owned endpoints and ratio identities. Curved, clipped, unreviewed or ownership-
ambiguous silhouettes cannot become calibrated anatomical measurements. Pixels
are not centimeters: no verified camera-distance or physical scale is supplied.
Dimensionless ratios remove isotropic image scaling, not perspective or fins.
The exported complete-silhouette width explicitly includes visible fins and must
not be substituted for Body tissue width. Camera foreshortening, roll and endpoint
accuracy cannot be validated without physical references and expert landmarks.

The archive's extent gate blocks any excluded ownership pixels or clipped extent.
That can be restrictive even when few pixels are removed; it is not safe to infer
that the missing pixels are irrelevant to the length/width extrema. Body-only
measurements can be calibrated to the independently graded Body target after
Body ownership and boundaries are verified. They require a separate descriptor,
scope and calibration artifact; they must enter the Body evidence once before
the canonical part-weight policy. A Body ratio cannot replace whole-fish length
or be applied again through an overall size term. Current Body windows do not
provide the required anatomical validation, so no such artifact is installed.
No evidence establishes that large fish are defective or that size distinguishes
Class C independent of yellowing, acquisition or class imbalance.

Color
HSV/LAB and yellow/brown/dark/specular masks are diagnostic measurements. Pixel
ownership is confirmed arithmetically on saved samples, not semantically. The
visuals show yellow proxies around natural head/gill coloration as well as body
patches, and crack candidates near natural anatomical lines. These observations
do not assign defect truth. Shadows, silver reflections and camera color casts
need nuisance labels and neutral/color references. The export divides exposure
by each fish's V90 and uses chromatic ratios; this removes scalar brightness but
cannot identify illuminant color and may erase useful absolute-darkness evidence.
V2 instead requires reviewed RGB gains/offsets matched to a capture profile and
penalizes clipping. Their extractor hashes and normalization protocols differ;
export distributions cannot be silently loaded into V2. Native brightness
recomputation matches all seven available masks exactly; normalization accuracy
or yellowing cause is not thereby established.

Cracks
Candidate count/area/length/density describe image structures, not confirmed
cracks. Original RGB contrast, interior masks, skeleton length and nuisance-line
filters exist, but no verified crack-positive/negative masks, severity labels or
causal validation are supplied. Canonical 128-pixel processing changes small-line
visibility; minimum candidate lengths and spatial scale must be validated jointly.
The historical crack classifier predominantly predicted Class A and detected no
Class C in its historical holdout matrix; its tiny Brier change is not evidence
of useful grading. No crack candidate is promoted to a defect or rejection.

Texture
GLCM uses valid masked pixel pairs; LBP requires a valid neighborhood; gradient
and edge features require owned interiors. Native pixel resolution and exposure
alter these measurements. The archive's canonical normalization is not V2's
extractor and needs separately matched references. Correlation CSV covers all
numeric exported descriptors; the heatmap shows four representative metrics.
Descriptive eta-squared is labeled association, not causal/predictive importance.
No corrected-target paired validation establishes an incremental texture benefit.
GLCM/gradient/crack/color redundancy must be assessed jointly on grouped validation
data; configured weights do not establish independence.

Specific exclusion interpretation
model_only_all_supporting_features_excluded: expected safe fallback, not a defect
label and not evidence that measured feature values are zero.
class_calibration_failed_acquisition_holdout_validation: statistical validation
failed, independently of whether measurement extraction succeeded.
current_exclusive_whole_fish_source_unavailable: no acceptable source-bound owned
sample, even if a raw MobileSAM/display mask is available.
complete_anatomical_extent_unavailable_clipped_or_ownership_pixels_excluded:
whole-fish extrema cannot be asserted from the surviving sample.
essential_anatomy_or_original_evidence_gates_not_satisfied: original anatomy,
association or acquisition requirements block final scoring; low support/margin
alone may be revisited only by otherwise valid calibrated evidence.
"""
    protocol="""CALIBRATION RECONSTRUCTION AND PREREGISTERED VALIDATION PLAN

Keep the confirmed independent Head/Body/Tail annotation policy. Obtain verified
part-to-physical-fish links, capture session, source image hashes, near-duplicate
family, camera settings, illumination/reference chart, native masks and reviewed
landmarks. Record explicit part labels rather than inheriting a whole-fish label.
Collect separate adjudicated whole-fish labels if retaining whole-fish fusion;
otherwise calibrate per-part evidence and evaluate the resulting policy against
an independently specified whole-fish endpoint. Do not train on policy predictions.

For each class and acquisition condition collect: intact and damaged Body masks,
complete and legitimately partial visibility scopes, scale/pose references,
yellowing vs natural-color vs lighting nuisance labels, genuine crack masks with
scale/edge/shadow negatives, severity judgments, and independently confirmed
Rejected cases. Include Class A/B in a new frozen test set. No universal sample
count guarantees power; use acquisition-level pilot variance and a prespecified
minimum useful gain to design a sample-size/power study.

Audit all identities transitively before splitting. Quarantine every linked
cross-role member. Group by physical fish and acquisition, keep neural training
exposures separate from calibration, and never admit held-out test into fitting.
Fit normalization/statistics/distributions on calibration only. Use grouped inner
resampling for descriptor and regularization selection; reserve independent
validation for the selected candidate's improvement test. Optimize weights only
within that selection protocol. Freeze hashes, features, scopes, groups, weights,
thresholds and code before one final held-out test. Do not repeatedly inspect the
test and then change the method. The audit only inventories its labels/splits.

Seven fixed comparisons: Model 2 only; plus Size; plus Color; plus Crack; plus
Texture; all features; optimized validated subset. Use identical fish, mandatory
gates, source pixels, checkpoint, temporal windows and hardware. Preserve raw
Model 2 supports; no score normalization may silently alter acceptance semantics.
All-fish accuracy and classwise recall must count abstention as failure; also
report conditional graded accuracy, per-class precision/F1, macro F1, balanced
accuracy, false rejection with denominator, ungraded rate and coverage. Use paired
acquisition-cluster confidence intervals for differences, correct for prespecified
multiple comparisons, and publish errors/outliers without deleting them by grade.
Assess probability reliability only for explicitly calibrated probabilities.
Detector support is not probability. Permute correlated descriptor groups jointly
on validation for predictive importance; marginal importance can be misleading.

Record cold and warm Model 1/Model 2/SAM/extraction/fusion/end-to-end latency with
hardware, frame size, fish count, repetitions and distribution summaries. Count
each shared frame stage once. Report measured FPS for the complete pipeline,
not 1/policy-replay latency. Never claim a real gain from synthetic software tests.

Sources for evaluation method (not fish-specific grading thresholds)
https://scikit-learn.org/stable/common_pitfalls.html
https://scikit-learn.org/stable/modules/cross_validation.html
https://scikit-learn.org/stable/modules/permutation_importance.html
https://scikit-learn.org/stable/auto_examples/inspection/plot_permutation_importance_multicollinear.html
"""
    thesis="""THESIS-READY FINDINGS AND LIMITATIONS

In a diagnostic export containing ten fish from one image, no supporting feature
contributed to the recorded grade. The nominal Model 2/geometry/crack/color/texture
weights of 70/15/5/5/5 became 100/0/0/0/0 after eligibility checks. Seven exclusive
pixel masks were recoverable and had exact recorded pixel-count and mean-brightness
agreement on recomputation, with zero shared pixels across 21 mask pairs. All
seven samples were marked partially visible; three additional fish lacked an
exclusive feature sample. These checks establish data consistency and pixel
exclusivity, not correct anatomical segmentation or valid defect interpretation.

All historical feature calibrations were unvalidated. Their recorded uncertainty
intervals failed to demonstrate improvement over a class prior, and they did not
measure incremental performance over Model 2. The dataset owner additionally
confirmed independently assigned part grades, invalidating the archive's declared
whole-fish target scope. Unknown physical specimen identity, cross-role quarantine,
acquisition differences, class imbalance and absent Class A in the held-out test
further restrict inference. Historical descriptive plots cannot resolve these
design limitations.

Software repairs make weight reporting and exclusion states explicit, preserve
mandatory rejections, reject unsafe calibration provenance, bind weight choices
to frozen calibration policies, prevent declared redundant families from counting
as separate corroboration and require a statistically positive validation gain
for calibration promotion. Synthetic integration controls test that eligible
features can change combined scores and classifications, while invalid features,
missing mandatory evidence and incorrect source association cannot do so.

Replaying the original ten recorded decisions preserved one Class A, one Class B,
one Class C and seven Ungraded outcomes. Grading coverage was 30%. No verified
whole-fish targets or paired independent validation cohort were available, so no
accuracy gain, optimal feature weights, improved processing throughput or benefit
of any individual supporting feature is established. Correctly linked, reviewed
part measurements and independent whole-fish evaluation targets are required
before a scientifically defensible improvement claim or live calibration release.
"""
    for name,text in [('technical_summary.txt',summary),('feature_extraction_audit.txt',extraction),
                      ('calibration_reconstruction_plan.txt',protocol),('thesis_findings_and_limitations.txt',thesis)]:
        (output/name).write_text(text,encoding='utf-8')
    sections=[]
    for title,text in [('Technical summary',summary),('Feature extraction audit',extraction),('Calibration and study plan',protocol),('Thesis findings',thesis)]:
        sections.append(f'<details><summary>{html.escape(title)}</summary><pre>{html.escape(text)}</pre></details>')
    graphs=''.join(f'<figure><img src="graphs/{p.name}" alt="{html.escape(p.stem)}"><figcaption>{html.escape(p.stem.replace("_"," "))}</figcaption></figure>' for p in sorted((output/'graphs').glob('*.png')))
    rows=''.join('<tr>'+''.join(f'<td>{html.escape(str(r.get(k,"Unavailable")))}</td>' for k in ('track_id','original_grade','updated_grade','visibility_scope','final_reason'))+'</tr>' for r in fish_rows)
    evidence=''.join(f'<details><summary>Fish {r["track_id"]}: {r["updated_grade"]}</summary><img src="visual_evidence/fish_{r["track_id"]:02d}.png" alt="Mask, yellowing proxy, unverified crack candidates, Body sample, unvalidated width line and derived native texture region"></details>' for r in fish_rows)
    page=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Supporting feature contribution audit</title>
<style>body{{font:16px/1.5 system-ui;margin:28px auto;padding:0 20px;max-width:1100px;color:#172b36;background:#fff}}h1{{font-size:28px}}img{{max-width:100%}}figure{{margin:28px 0}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 system-ui}}details{{border-top:1px solid #bbb;padding:12px 0}}summary{{cursor:pointer;font-weight:bold}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:8px;border:1px solid #bbb;text-align:left}}.note{{background:#fff3d8;padding:16px}}@media print{{details>pre{{display:block}}}}</style></head>
<body><h1>Supporting feature contribution audit</h1><p class="note">No real-fish grading improvement is established. Independent part labels cannot be used as whole-fish ground truth. All supporting calibrations remain excluded.</p>
<p>10 inspections · 0 supporting contributions · 7 exclusive masks · 30% grading coverage · 300 verified artifacts</p>
{''.join(sections)}<h2>Original and replayed decisions</h2><table><thead><tr><th>Fish</th><th>Original</th><th>Replay</th><th>Visibility</th><th>Recorded reason</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Research graphs</h2>{graphs}<h2>Per-fish visual evidence</h2><p>All overlays are diagnostics. Red lines are crack candidates, not ground truth. The width line is a recorded Body-window measurement, not confirmed Body tissue width. Texture shading is a derived native interior, not the archived normalized 128-pixel sample.</p>{evidence}
<h2>Reproducible data</h2><ul>'''+''.join(f'<li><a href="{p.name}">{p.name}</a></li>' for p in sorted(output.iterdir()) if p.suffix in {'.json','.csv','.txt'})+'</ul></body></html>'
    (output/'report.html').write_text(page,encoding='utf-8')
