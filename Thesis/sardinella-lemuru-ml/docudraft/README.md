# Sardinella Lemuru — Tamban Quality Grading System

A local inspection dashboard for automated Sardinella lemuru (Tamban dried fish)
quality grading using a two-model YOLO pipeline.

---

## Architecture

MobileSAM is available as an optional experimental candidate-mask backend in
Analyze Media. GrabCut remains the default; candidate masks, geometry estimates,
and shadow ownership do not change weighted grades. See
[the implementation and validation report](docs/mobilesam_integration.md) for
checkpoint provenance, CPU measurements, rejection rules, and limitations.

```text
Camera frame
    │
    ▼
Model 1 (YoloFishDetector)          — Whole-fish parent detection + ByteTrack
    │  one bbox + track_id per fish
    ▼
Model 2 (YoloQualityModel)          — 12-class Head/Body/Tail part detection
    │  per-part confidence, no mask
    ▼
Association                          — Conservative geometric parent-part ownership
    │  ASSIGNED / AMBIGUOUS / UNASSIGNED per detection
    ▼
WeightedGradingEngine                — Evidence-gated, temporally-aggregated verdict
    │  Body 50 % · Head 30 % · Tail 20 %
    ▼
Inspection event (Class A/B/C/Rejected/Ungraded)
```

### What the system does NOT claim

- It does not infer structural defects, cracks, yellowing, or missing anatomy.
- Model 2 emits independent detection confidences, not calibrated whole-fish probabilities.
- Ungraded is not the same as Rejected. A fish is Rejected only when Model 2 emits
  trained Rejected_* evidence above the configured threshold.
- A Model 2 inference failure leaves affected, unfinished fish Ungraded with
  `UG_MODEL2_UNAVAILABLE`; counting continues and finalized results are retained.
  Automatic retries begin after 0.25 seconds and back off to at most 5 seconds.

---

## Models

| Role | File | SHA-256 (first 16 hex) |
|------|------|------------------------|
| Model 1 V3 — YOLO26s Fish Detector (default) | models/fish_detector/weights/model1_v3_finetuned_best.pt | b5b9032f48b95b72 |
| Model 1 V2 rollback | models/fish_detector/weights/model1_v2_yolo26s_best.pt | c79f597c2ed51b4 |
| Model 1 V1 rollback backup | models/fish_detector/weights/model1_v1_backup.pt | 87498c748ceceb6a |
| Model 2 (YOLO26m, default and current selection) | models/yolov26/model2_tamban_yolo26m_partdet_r03_devbest.pt | f74cd336b6ba9274 |
| Alternative Model 2 | models/fish_quality/weights/last.pt | 9b5e48ae228705ae |
| Part-preview seg. | models/yolo_parts/yolo26n_seg_exp4/weights/exp-4.pt | c29bef8666967c89 |

The persisted selection and environment overrides can change the active checkpoint; inspect `/api/status` for a running instance. Full SHA-256 checksums and provenance: [models/MODEL_REGISTRY.json](models/MODEL_REGISTRY.json)

Model 1 v3 is the default after the completed fine-tune from v2. The [v2/v3 comparison](models/fish_detector/MODEL1_V2_V3_COMPARISON.md) includes internal validation metrics, tradeoffs, prediction images, and rollback instructions.

### Model 2 class schema (12 classes, fixed order)

| ID | Class | ID | Class |
|----|-------|----|-------|
| 0 | Grade_A_Body | 6 | Grade_C_Body |
| 1 | Grade_A_Head | 7 | Grade_C_Head |
| 2 | Grade_A_Tail | 8 | Grade_C_Tail |
| 3 | Grade_B_Body | 9 | Rejected_Body |
| 4 | Grade_B_Head | 10 | Rejected_Head |
| 5 | Grade_B_Tail | 11 | Rejected_Tail |

---

## Quick start

```powershell
# Create a project environment, then install its runtime dependencies.
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Optional: enable ByteTrack when a compatible lap wheel is available.
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-bytetrack.txt

# Run the inspection dashboard (default: camera index 0) in the project environment.
.\run_dashboard.ps1

# Open the dashboard at http://localhost:8000
```

Use `run_dashboard.ps1` for operator sessions. It uses the same project
interpreter for installation and startup; installing `lap` into one Python does
not enable ByteTrack in another running process.
If Windows' `py` launcher is unavailable, create the environment with the
actual installed Python executable, then use `run_dashboard.ps1` after the
dependencies are installed.

---

## Configuration

To set up the optional MobileSAM checkpoint without changing either detector:

```powershell
python -m src.evaluation.download_mobilesam_checkpoint
```

The helper verifies the official SHA-256 and writes only under
`models/experimental/mobilesam/`. The adapter uses the existing Ultralytics SAM
API and PyTorch; it does not require a separate `mobile_sam` package. In Analyze
Media, choose a photo, expand **Experimental fish masks**, and click **Inspect
fish masks** to generate an interactive shaded preview. Running analysis first
allows reuse of its detected fish and assigned parts. The preview does not rerun
Model 2 or change grades. See the [working preview and actual-image proof](docs/sam_preview.md)
and [Model 2 false-positive investigation](docs/model2_falsepositive_audit.md).
`GET /api/segmentation/status` reports lazy setup status.
CPU FP32 is the default; `MOBILESAM_DEVICE`, free-GPU-memory guards, prompt
limits, and video cadence are documented in the
[runtime settings table](docs/mobilesam_integration.md#runtime-interface-and-resource-controls).
Setting `SEGMENTATION_BACKEND=mobilesam_experimental` opts the server into the
experiment; omit it to retain GrabCut. No real-fish ownership accuracy, GPU
latency benefit, width calibration, or crack validation is established.

Key environment variables:

For the operator workflow, performance terminology, measurement procedure and
remaining validation gates, see [the UI/FPS handoff](docs/ui_fps_handoff.md).

| Variable | Default | Description |
|----------|---------|-------------|
| FISH_DETECTOR_MODEL_PATH | auto | Override Model 1 checkpoint path |
| FISH_QUALITY_MODEL_PATH | auto | Override Model 2 checkpoint path |
| FISH_DETECTION_CONFIDENCE | 0.5 | Model 1 confidence threshold for detection and Model 2 association |
| FISH_COUNTING_CONFIDENCE | 0.7 | Minimum Model 1 confidence required at the virtual count line |
| FISH_DETECTOR_IOU | 0.70 | Model 1 non-maximum-suppression IoU threshold |
| FISH_DETECTOR_MAX_DETECTIONS | 132 | Maximum Model 1 detections per frame |
| FISH_QUALITY_CONFIDENCE | 0.25 | Model 2 part evidence threshold |
| FISH_QUALITY_INTERVAL | 3 | Run Model 2 every N processed frames |
| FISH_QUALITY_INFERENCE_MODE | full_frame | Live whole-fish inspection always uses `full_frame` association. A stale `crop` request is safely promoted to `full_frame`; crop mode is retained only for isolated tooling/part-preview paths. |
| FISH_REQUIRE_BYTETRACK | 0 | Set to `1` only when ByteTrack is mandatory and fallback tracking must be refused |
| FISH_CONFIRM_MIN_OBSERVATIONS | 3 | Number of associated Model 1 observations for ordinary candidate confirmation |
| FISH_CONFIRM_WINDOW_SECONDS | 2 | Rolling confirmation evidence window and observed lifetime used to classify transient discards |
| FISH_CONFIRM_MIN_SECONDS | 0.08 | Minimum span of Model 1 observations for ordinary confirmation |
| FISH_CONFIRM_EVIDENCE_FRAMES | 2 | Number of separate corroborating Model 2 or owned mask frames required for ordinary confirmation |
| FISH_CONFIRM_PART_CONFIDENCE | 0.65 | Minimum confidence for a compatible owned part to corroborate fish presence |
| FISH_MODEL1_DIRECT_REJECTION | 1 | Let Model 1 assign Rejected in live inspection and uploads. Set to `0` to use Model 2 for grading. |
| FISH_MODEL1_REJECT_CONFIDENCE | 0 | Optional stricter confidence floor for Rejected. The normal Model 1 detection threshold always applies. |
| FISH_MODEL1_REJECT_OBSERVATIONS | 1 | Consecutive, current Rejected observations required for a verified live fish. Uploads use the current sampled frame. |
| FISH_LOST_RECOVERY_SECONDS | LEMURU_TRACK_TIMEOUT (1.5) | How long to retain an identity and its evidence without a current spatial match |
| FISH_INSPECTION_ROI | 0,0,1,1 | Normalized left, top, right, bottom. The count line must fall inside the ROI along the conveyor axis. |
| FISH_STRICT_MODEL_INTEGRITY | 0 | Set to `1` to require verified registry checkpoints for Model 1 and Model 2 |
| FISH_EVENT_PERSISTENCE_QUEUE_CAPACITY | 256 | Positive bounded FIFO capacity for durable fish-event writes. At capacity, the producer applies ordered backpressure rather than dropping or bypassing an older record; session close/reset/policy rotation flushes it first. |
| FISH_UPLOAD_MAX_BYTES | 10485760 | Maximum encoded image upload size in bytes |
| FISH_UPLOAD_MAX_DIMENSION | 4096 | Maximum image width or height in pixels |
| FISH_UPLOAD_MAX_PIXELS | 16777216 | Maximum decoded image pixel count |
| LEMURU_CAMERA_INDEX | (remembered) | Startup OpenCV camera index. When unset, the backend starts on the camera last chosen in the dashboard (saved to configs/active_camera.json); set this env var to override that and pin a fixed default. |
| LEMURU_CAMERA_SCAN_LIMIT | 6 | Highest device index + 1 probed when listing cameras (bounded 1-12) |
| LEMURU_DECISION_DEADLINE_SECONDS | unset | Optional independently approved limit from first persistent Model 1 detection to the virtual count-line decision. It records `met`/`missed` telemetry only and never changes a fish count, class, or grade. |
| LEMURU_MODE | (runtime) | part_preview enables upload-test segmentation |
| FISH_RAW_PREVIEW_ENABLED | 0 | Set to 1 before startup to offer a separate raw camera preview. It has no AI overlays and is capped at 15 frames per second; Runtime Diagnostics reports this browser's observed MJPEG image-load rate, while browser paint/network latency remains unmeasured. The processed feed remains the default. |
| LEMURU_RUNTIME_DIAGNOSTICS | ? | Set to `true` for verbose inference logging |

Live whole-fish inspection marks new detections **Verifying**. A current
grade that passes the canonical gates, two compatible owned anatomical
regions, or reliable segmentation can confirm a candidate early. At an
observed downstream ROI exit, two consistent observations and recent
fish evidence can confirm a fast or incomplete fish. The existing directional
count line remains the counting trigger. A crossing observed while verifying
is remembered and applied once the fish is confirmed.

The runtime diagnostics show transient suppressions and the latest 100
candidate or fish departures, including their reasons. Discards also go
to the candidate verification application logger at INFO level. Debug
capture can save candidate crops for manual hard-negative review. Confirmed
Ungraded fish remain in the count and keep receiving evidence while visible.

Model 1 V4 has `0=Fish` and `1=Rejected`. Both labels use the same tracking
identity. By default, one qualifying Rejected detection directly grades a
verified live fish. An existing confirmation, previously owned anatomical
evidence, or isolated foreground can verify the fish's identity. The current
foreground check can verify a candidate when Model 2 is unavailable.
Unverified detections stay outside the official count.

Model 2 grades other fish. A qualifying Model 1 Rejected detection bypasses
Model 2 grading and displays **Rejected (verifying fish)** while the live
identity is being verified. Once verified,
the direct rejection takes precedence over any earlier automated grade and
updates the existing count-line record. Uploaded photos use the detected label
directly. Uploaded videos preserve a direct rejection for the associated fish
across sampled frames.
The video overlay shows one whole-fish verdict per ID, with separate anatomical
region labels. Inspection results and exports distinguish **Model 1 Direct
Rejection** and **Model 2 + Feature-Based Grading**.

The active `model1_v4_best.pt` checkpoint was audited on 58 stills
with verified whole-fish annotations from the repository research archive.
At 0.85, it matched 9 rejected fish in validation and 6 in the archive's
held-out split, with zero matched normal fish misclassified as Rejected.
Seven validation predictions and four held-out predictions could not be
matched unambiguously. At 0.80, 36 correct matches and 33 unmatched
predictions were recorded across both splits. At 0.90 neither split yielded
a qualifying prediction. The two archive splits shared no capture groups.
These still-image results describe the tested confidence settings.
Training-set independence and live false-rejection rates remain unverified.

```powershell
python -m src.evaluation.evaluate_model1_rejection --archive ../../fish-research-dataset_20261206_095544.zip --device cuda:0
```

### Supporting features in grading

The live backend uses `FISH_LIVE_PERFORMANCE_PROFILE=realtime` by default.
It keeps adaptive mask sampling and defers optional detailed measurements
when the grading policy cannot use them. Select `research` for full
measurements on scheduled live observations. Upload analysis keeps detailed
measurements. [System optimization report](../../../reports/system_optimization/README.md)

Set `FISH_FEATURE_FUSION_MODE` before starting the backend. The default is
`validated`. It requires both a source-matched feature calibration and paired
improvement over the same Model 2 checkpoint on verified validation and
held-out cohorts. The supplied calibration has no approved feature contribution.
`experimental` enables explicitly unvalidated provisional size, crack, HSV,
and texture support. `baseline` runs Model 2 quality scoring for comparison.
All three modes preserve direct Model 1 rejection and independent anatomical
rejection. Existing camera or upload settings select the segmentation backend.

The nominal weights are 70% Model 2, 15% size, and 5% each for crack, HSV,
and texture. Eligible weights are multiplied by their measurement reliability
and normalized. Class supports are blended on a bounded 0–1 scale without
normalizing each fish's class scores. Model 2 retains its existing anatomy,
association, and temporal requirements. Live inspection retains the best
eligible feature observation from a short window on the same track and records
its source frame. Ungraded tracks can collect additional observations.

Experimental size scoring prefers complete owned silhouettes, then a
source-matched Model 2 Body mask intersected with exclusive MobileSAM pixels.
It uses rotation-aware lengths and central width transects. Visible torso
measurements remain available when those extents are incomplete. Their
proportions require a separate validation before influencing grades. A clipped
tail can leave complete Body geometry and visible color pixels available.
Measurements use pixels and proportions unless a physical calibration is
available for the capture. The provisional Class C promotion requires both
yellow coverage and complete fish or Body width support.

Experimental HSV uses non-specular owned pixels, relative exposure, hue and
chromaticity, and regional consistency. A validated neutral-reference
`rgb_gains` can be configured under `white_balance_references` in
`configs/weighted_support.yaml`, keyed by source ID, with a reference ID
and review provenance. No such reference was available for the diagnostic
image. Native crack candidates require strong two-sided RGB contrast,
elongation, and continuity. Crack and texture support cannot both score the
same unseparated surface signal. Crack cause and severity still require
expert labels.

The December 10 diagnostic replay recovered scoped geometry for all seven fish.
Size, HSV, and texture contributed to three weighted decisions. The replay
retained two Class B, one Rejected, and four Ungraded. Three fish lacked
required Head evidence and one remained below the configured support
threshold after fusion. The source is a single uploaded image. The archived
and replay latencies are reported as image processing times, with equivalent
FPS for those individual runs. They do not measure conveyor throughput.
[Per-fish replay evidence](../evaluation/supporting_feature_replay_20261210.json)

```powershell
python -m src.evaluation.replay_supporting_features ../path/to/fish-research-dataset_20261210_044635.zip --device cuda:0 --output evaluation/supporting_feature_replay_20261210.json
python -m src.evaluation.validate_supporting_features ../path/to/fish-research-dataset_20261210_044635.zip --output evaluation/reference_audit.json
```

The reference audit found 1,172 calibration, 191 validation, and 100 held-out
whole-fish grade labels, with disjoint capture groups and recorded image
hashes. It found no verified size, discoloration, crack, or texture-condition
attributes, no verified physical specimen IDs, and no frozen paired
Model 2 predictions in those reference rows. The seven diagnostic fish are
excluded from calibration and accuracy claims.

For paired evaluation, pass `--frozen-predictions` with a JSON document
containing a `provenance` object and `predictions` array. Provenance
records `protocol_id`, `model2_checkpoint_sha256`, and distinct
`validation_reference` and `held_out_reference` identifiers. Each prediction
records `instance_reference_id`, `image_sha256`, and `variants` containing
`model2_only`, `model2_plus_size`, `model2_plus_crack`, `model2_plus_color`,
`model2_plus_texture`, and `model2_plus_all`. Each variant records the
automatic `grade` and `scores` for Class A, B, C, and Rejected. Optional
provisional `attributes` are compared only to separately verified attribute
labels. Specify `--scope-feature` and `--measurement-method` to evaluate an
individual protocol. That variant must record its own
`applied_measurement_method`. Review the result before including its
`paired_validation` record as `paired_model2_validation` in an approved
runtime calibration artifact.

The comparison in `tests/test_candidate_verification.py` replays identical
scripted detector traces through the legacy and current identity gates,
using known specimen identities per scenario. Run it with
`python -m pytest -q -s tests/test_candidate_verification.py` to report
false positives, recall, duplicates, Ungraded counts and CPU tracking time.
Field recall and end-to-end latency require independently labeled raw
conveyor recordings and measurements on the inspection computer.

Grading policy: [configs/grading_engine.yaml](configs/grading_engine.yaml)

Registered Model 2 checkpoints must match their registry SHA-256 before loading.
An unregistered YOLO `.pt` override is identified as custom and warned as
unverified; strict integrity mode rejects custom or unhashed checkpoints and
blocks inspection and whole-fish upload analysis unless both models match the
registry. Checkpoint fingerprints are calculated at load time and recorded in
session metadata, not recomputed for each frame.

Image uploads accept JPEG, PNG, and WebP. Their encoded stream is bounded while
reading, and image dimensions are checked before pixel decoding. Oversized
encoded bodies return HTTP 413; invalid formats and dimensions return HTTP 400.

Model 1 uses ByteTrack when its optional `lap` assignment dependency is
available. If `lap` is missing or cannot load, fish tracking continues with the
IoU fallback and the technical reason is recorded in backend logs. The fallback
can behave differently during overlap and has not been validated as equivalent
to ByteTrack. Set `FISH_REQUIRE_BYTETRACK=1` only when a strict failure is
preferred. To enable ByteTrack in a project environment, install:

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-bytetrack.txt
```

The [lap 0.5.13 package](https://pypi.org/project/lap/0.5.13/) lists wheels for
supported Python versions on Windows x86-64, Linux x86-64/ARM64, and macOS
x86-64/ARM64; Windows ARM64 is marked experimental. Choose a wheel matching the
actual Python and platform, and check the resulting runtime status. Installing
the package or running a benchmark is not performed automatically.

---

## Running tests

```powershell
# Model-free test suite (no camera, GPU, or checkpoint required)
py -m pytest tests/ `
  --ignore=tests/test_camera_calibration.py `
  --ignore=tests/test_camera_calibration_ui.py `
  --ignore=tests/test_dataset_audit.py `
  -q

# Check the reported pass and skip counts; skips are not passes.
```

Tests requiring a camera or a real checkpoint are opt-in smoke tests that
skip cleanly unless their required assets and environment variables are present.

See [tests/README.md](tests/README.md) for a full description.

---

## Grading policy

The weighted grading engine is fully documented in
[src/inference/grading_engine.py](src/inference/grading_engine.py) and
[src/inference/grading_policy.py](src/inference/grading_policy.py).

### Adaptive Part-Weighted Fish Grading with Optional Tail Evaluation

The full design, assumptions and independent evaluation plan are documented in [adaptive_tail_policy.md](docs/adaptive_tail_policy.md).

The configured `tail_optional_v1` policy is a proposed design for cases where
the tail cannot be reliably evaluated. It has not been validated against an
independent expert-labeled study and is not evidence of improved accuracy.

Key rules:
- **Body and Head evidence are required.** Without either, the fish stays Ungraded.
- **Tail evaluated:** use the original Body 50%, Head 30%, Tail 20% weights.
- **Tail unavailable:** redistribute its weight proportionally: Body 62.5%,
  Head 37.5%, Tail 0%. This does not establish physical absence or an intact tail.
  A reliable Tail prediction, including a trained Rejected-class prediction,
  remains in the calculation; it is not discarded as a missing tail.
- **Minimum coverage gate.** The sum of original weights for observed regions must
  meet minimum_original_weight_coverage (default 50 %).
- **Temporal aggregation.** A live verdict requires `minimum_valid_frames`
  (default 2) distinct, quality-usable observations that each meet the active
  Body/Head, region-count, and coverage gates. Evidence expires as the configured
  candidate-frame window advances. Uncertain ownership clears active evidence;
  subsequent qualifying frames can recover, with warning counts retained.
  Callers should provide a unique frame ID; when none is supplied the engine
  cannot detect repeated source frames. Still-image analysis does not use the
  live temporal gate.
- **Ungraded ≠ Rejected.** Use UG_* reason codes for low evidence;
  RJ_GRADE_EVIDENCE for trained Rejected-class evidence.

Each result records `weighting_method`, `tail_status`, `weights_used` and the
original coverage. `below_threshold` means a low-confidence Tail detection was
received by the grading engine; detections filtered earlier are indistinguishable
from no detection. Ungraded records with incomplete mandatory evidence retain
partial support for review but do not claim a complete 100% weighting.

Set `grading.grading_mode` to `standard` to reproduce the previous fixed-weight
baseline. The separate `two_part_v1` candidate requires Body and either Head or
Tail, retains fixed original weights and remains a research option; it is not
an approved structural integrity rule. `strict` continues to require all parts.
Historical session snapshots should be replayed with their recorded policy.

| Example Class A evidence | Previous standard support | Tail-optional support |
|---|---:|---:|
| Body .87, Head .79, Tail unobserved | .672 | .840 |
| Body .87, Tail .79, Head unobserved | .593 (subject to gates) | Ungraded: Head required |

Structural review is separate from Model 2's trained `Rejected_*` grade labels.
For a counted fish in the current session, `GET /api/reviews/{track_id}/structure`
returns Head and Tail states, reason codes, and the retained claim history.
`POST` to the same path appends one observation, for example:

```json
{"region":"Head","state":"confirmed_absent","source":"expert_review","reviewer":"reviewer-id","provenance":"reviewed specimen or image reference","confidence":0.95}
```

States are `present`, `confirmed_absent`, and `unknown_or_occluded`; supported
manual sources are `expert_review` and `unverified`. An expert claim requires a
reviewer and provenance; a timezone-bearing observation timestamp is recorded
if omitted. Reported reviewer identity is not authenticated by this local API.
Contradictory claims remain visible and resolve to unknown pending review.
These observations do not change AI or manual grades. No automatic physical
head-loss rejection rule is active or approved; the missing-tail grade limit
and the head-loss criterion remain to be confirmed with the annotator.

The dashboard's **Supporting Image Measurements** and the corresponding
export field report optional rectangular-ROI color and brightness proxies with
fish, frame, source and algorithm provenance. They are not used for the final
grade and may include background. Set `grading.image_diagnostics_enabled` to
`false` to skip their calculation. Masked texture is unavailable in the live
pipeline because the deployed detectors do not provide a validated fish mask.

---

## Repository structure

```text
configs/                 Runtime YAML configuration
  grading_engine.yaml    Grading policy (version-tracked)
  camera_settings.yaml   Camera calibration profile (gitignored)

frontend/                Dashboard HTML + JS (served by FastAPI)

models/
  fish_detector/         Model 1 checkpoint
  fish_quality/          Alternative Model 2 checkpoint
  yolov26/               Registry-default YOLO26m part detector
  yolo_parts/            Part-preview segmentation checkpoint
  MODEL_REGISTRY.json    Checkpoint SHA-256 hashes and provenance

src/
  api/                   FastAPI application + domain state
  evaluation/            Evaluation scripts (model-free)
  features/              HSV color measurement (descriptive only)
  inference/             Model adapters + grading engine
  preprocessing/         Dataset utilities + audit
  training/              Training scripts
    legacy/              Archived Colab workbench (not importable locally)

tests/                   Model-free automated test suite
```

---

## Thesis reproducibility

To reproduce a grading session:

1. Record the model SHA-256 hashes from MODEL_REGISTRY.json.
2. Record configs/grading_engine.yaml (version-tracked by config_version).
3. Export inspection history via the dashboard (CSV or XLSX).

History requests are paginated in the database. Date ranges use the calendar date
recorded in each event's timestamp, including its original timezone offset.
Dashboard totals and averages include every matching event, while each trend is
limited to its latest 500 observations; the throughput caption identifies this
limit. Current-session summaries are cached and updated for chronological new
events and review-only changes. A changed older event, an out-of-order insertion,
or several updates to the same fish between reads requires a fresh streamed
summary; large sessions can therefore take longer on the first request after
such a change. Exports still include the full selection.

To review a past fish, choose its session in Inspection History, open the fish,
and record or clear its manual grade. The selector lists the 1,000 most recent
sessions; older session IDs can be supplied through the API. The review request
accepts `session_id`, `manual_grade` (or `null` to clear), and an optional
`reviewer`. If `session_id` is omitted, it uses the current session for older
clients. Reviewer names are self-reported; the application does not authenticate
them. Each durable review or clearing is recorded in the session/fish audit log,
available at `/api/sessions/{session_id}/reviews/{track_id}/audit`. The original
AI grade and evidence remain separate from manual grades. Dashboard grade
distribution is an AI prediction count, not a measured accuracy statistic.

### Optional protected LAN access

The default `python -m src.api` binds to `127.0.0.1` and uses the ordinary local
interface. Remote API requests are rejected when LAN authentication is off.
For a direct LAN bind, set `FISH_LAN_AUTH=1`, `LEMURU_HOST=0.0.0.0`, and
`FISH_LAN_OPERATOR_TOKEN` to a randomly generated, secret token of at least 32
non-whitespace ASCII characters. Set `LEMURU_TLS_CERTFILE` and
`LEMURU_TLS_KEYFILE` to existing PEM files for a certificate trusted by the
clients; the launcher refuses a non-loopback bind without authentication and
TLS and logs a warning. Generate role tokens independently, for example with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`; share them
through a secure channel and never commit them. Optionally configure distinct
`FISH_LAN_VIEWER_TOKEN` and `FISH_LAN_ADMIN_TOKEN` values. All users must sign in
to read API data, including camera streams, history and exports. Viewers can
read and export; operators can also change controls and reviews; administrators
can access debug endpoints only when `FISH_LAN_DEBUG=1`. Debug details are
hidden from other roles. Browser sessions use Secure, HttpOnly, SameSite=Strict
cookies and same-origin CSRF tokens; API clients can use an HTTPS
`Authorization: Bearer <token>` header. A session expires after eight hours,
and token rotation or sign-out revokes it, including active camera streams.

If using a TLS reverse proxy, enable the same LAN profile and bind the app to
localhost; configure the trusted proxy to terminate HTTPS and overwrite forwarded
headers. Do not expose an unauthenticated localhost app through a proxy, because
the app cannot distinguish proxy users if the proxy hides their addresses. Run a
single application worker: sessions and login throttling are process-local.
These role tokens are shared credentials, not individual authenticated reviewer
identities. The independent expert library retains its separate localhost-only
security gate and is unavailable through the LAN token profile. Real network,
certificate-trust, firewall and proxy configurations must be verified in the
target deployment.
   - Export fields can include grading configuration, part weights, reason codes,
     detector thresholds and weighted scores, depending on the selected format.

---

## Limitations

- Model 2 was trained on a single controlled background; performance on different
  backgrounds or lighting has not been benchmarked.
- Temporal aggregation parameters have not been validated on a held-out test set.
- No HSV or defect rule is active in the default configuration.
- The system does not count or verify fish by weight.

## Research and validation status

The color, texture and fusion studies are offline scaffolds, not validated grade
inputs. Structural review records claims separately from grades; the belly-defect
detector and independent fish study await expert-reviewed data. The expert clip
library is disabled by default, and real clips require consent and approved access.

See [release readiness](docs/release_readiness.md), [feature inventory](docs/feature_inventory.md),
[independent validation protocol](docs/independent_validation_protocol.md), and
[research notes and architecture](docs/research_architecture.md).

Model selection through `POST /api/models/select` and `POST /api/settings` is
blocked while an inspection is starting, running, stopping, or its worker remains
alive. If a durable session is still open, stop the inspection to close it before
changing models. Software settings in a request are validated together, and a
failed update restores the previous settings. Camera controls report individual
readbacks and best-effort rollback results, since drivers may reject restoration;
change calibration mode separately from physical controls. Uploaded images always
use the active Model 2: an `X-Model-Id` matching
that model is accepted, while a different compatible model returns HTTP 409 and
an unsupported model returns HTTP 400. Select a different model explicitly
before uploading. Upload inference waits for the current live frame and does not
change the selected model or rotate the session; live processing pauses while the
upload uses the shared models, so preview frames may be dropped. Start, stop, and
model changes are serialized within one API process; avoid multiple API workers
for one camera.

Inspection exports use the checked columns in the order shown. Select **Export
all evidence columns** to include every evidence field. API clients must supply
a nonempty `fields` list or explicitly set `complete_analysis` to `true`.
Excel exports also contain separately named summary, review, and rules sheets.
The dashboard's **Specific inspection run** choice lists the 1,000 most recent
durable runs and exports the selected run by its `session_id`; **Current
session** remains the default for the active/latest run.
Exports spanning multiple sessions require Excel, which includes each session's
recorded policy and a mapping from inspection rows to sessions. Missing historical
configuration is marked unavailable.
To keep operator-entered text from being interpreted as a spreadsheet formula,
CSV values with formula-like prefixes receive a leading apostrophe. Excel exports
store formula-like text as literal strings; saved inspection records are unchanged.

## Runtime geometry and structural diagnostics

See [the fixbody audit](docs/fixbody_audit.md) for the shared per-frame mask
pipeline, native-pixel overlays, benchmark evidence, exact changed files, and
remaining measurement and crack-validation requirements. Models, checkpoints,
confidence thresholds, and weighted grading remain unchanged. Width and crack
diagnostics do not change grades; pixel-to-centimeter conversion still requires
validated physical calibration.

Optional foreground-processing failures are recorded as unavailable diagnostics
and cannot suppress weighted grading. Damage evidence requires usable finite
pixel coordinates; malformed locations or blank validation provenance cannot
produce a validated label. Raw records remain available for review. The final
fixbody regression was 1,199 passed, 12 skipped, and zero failures.

The existing project environment supports CUDA. Production uses FP32 until a
representative, model-specific FP16 numerical comparison is accepted; CUDA
availability alone is insufficient. API `device_report` includes the selected
device and `precision_status`/`fp16_reason`. No new dependency or training is
required. Start the existing backend from this directory with
`.venv\Scripts\python.exe -B -m src.api`.

Uploaded video jobs are bounded by `FISH_VIDEO_MAX_ACTIVE_JOBS` (default 2),
`FISH_VIDEO_MAX_COMPLETED_JOBS` (default 4), and
`FISH_VIDEO_JOB_TTL_SECONDS` (default 1800). Excess active uploads receive HTTP
429. Terminal jobs expire lazily; active jobs are preserved. These settings do
not reduce the existing frame sampling or annotation limits.

## Qualitycheck CPU feature optimization

[The qualitycheck audit](docs/qualitycheck_audit.md) records the bounded CPU
foreground pipeline, shared native-pixel feature maps, scoped stage timings,
current-frame video evidence, and append-only diagnostic exports. Default mask
working limits are 640 pixels on the long side and 200,000 pixels in total.
`FISH_MASK_MAX_DIMENSION=0` selects the original native-resolution path;
`FISH_MASK_MAX_PIXELS` controls the working-area limit. These sampling controls
are engineering settings, not anatomical calibration thresholds.

Sampled masks retain native-coordinate estimates with explicit provenance;
they do not establish reliable anatomical measurements, centimeters, or width
grades. Validated physical-calibration configurations request native masks.
The existing Body/Head-required, Tail-optional policy and model outputs are
preserved. Final combined CPU regression: 1,282 passed, 12 skipped, zero failures.

This audit did not change Model 1 or training files, and used no GPU model
inference. Concurrent Model 1/association edits were preserved separately.
The audit did not reload the live GPU backend. Reload a previously loaded
process at a suitable time after training permits the existing models to load;
the feature changes need no new checkpoint integration.

## Anatomical association and contextual crops

The [additional audit](docs/additional_audit.md) documents the non-model
association, cropping, clipping, source-ID and debug-view repairs. Existing
model weights, inference thresholds and weighted grading requirements are
preserved. It includes the correct seven-fish original-image reproduction,
exact changed files, scoped before/after coverage, and remaining ownership
uncertainty. Full regression: 1,660 passed and 12 skipped; the main viewer
passed 23 actual Chrome checks without additional model requests.

The follow-up [end-to-end validation](docs/runtime_e2e_validation.md) runs the
actual unchanged detectors and MobileSAM on 24 image cases plus HTTP/Chrome
and complete CSV/XLSX round trips. It fixes required-anatomy contradictions,
live debug coordinate translation, mask status explanations, Excel evidence
truncation and video source-ID overlays. Final regression: 1,715 passed,
12 skipped; real HTTP/Chrome checks passed. Fish-level accuracy remains
unmeasured without independent ownership and final-grade truth.
