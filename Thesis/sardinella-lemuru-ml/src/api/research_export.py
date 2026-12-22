"""Evidence-preserving, bounded research ZIPs. No inference, training or writes."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import tempfile
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5
import zipfile

import cv2
import numpy as np

from src.inference.measurement_contract import geometry_summary
from src.inference.inspection_evidence import grade_trace

from src.api.research_pixels import decode_runs, geometry_detail, pixel_distributions, pixel_table, PROTOCOL
from src.api.grade_sources import GRADES, grade_sources, original_ai_grade
from src.api.provisional import research_fields
from src.api.research_provenance import inside_root, learning_snapshot, load_references, matched_annotation_case, matched_external_annotations, read_json, split_audit


SCHEMA = "tamban_research_dataset_v1"
EXPORT_DETAILS = ("summary", "recorded", "standard", "full")
GEOMETRY_FIELDS = tuple(geometry_summary({}))
COMPONENT_FIELDS = ("measurement_scope", "measurement_reliable", "measurement_reliability",
                    "measurement_source_id", "calibration_source_id", "calibration_exclusion_reason",
                    "calibration_validated", "scoring_basis", "calculation_status", "calibration_failure_reasons")
SHARED_FIELDS = ('frame_performance', 'mask_context', 'grading_config', 'frame_quality', 'quality_inference',
                 'head_integrity', 'segmentation', 'video_segmentation_snapshot', 'whole_fish_feature_measurements',
                 'fish_geometry', 'body_feature_measurements', 'feature_fusion', 'supporting_feature_fusion',
                 'post_inspection_research', 'brightness', 'whole_fish_surface_damage')
SHARED_MODEL2_FIELDS = ('raw_detections', 'selected_detections', 'rejected_detections', 'unassigned_detections')
README = """Fish inspection research dataset

Start with manifest.json, summary/fish.csv, summary/features.csv and
provenance/split_audit.json. artifact_manifest.json inventories every other
file with its SHA-256, byte count, provenance and availability. Blank CSV
cells and JSON null mean not recorded, not zero. All pixel coordinates use
the original image, x right/y down; PNG masks are single-channel 0/255.

summary/fish.csv records the AI grade, decision reason, class support,
input and feature evidence gaps, and the comparison with a separately
verified label. A missing reference leaves prediction correctness unknown.
Frame timings can repeat for fish in the same frame. Stage timings can overlap.
summary/sources.csv identifies the retained images included in the selection.

images/original contains retained original bytes once per content hash;
images/decoded contains lossless BGR-decoded source pixels used for features.
Crop bounds are half-open original-image coordinates. Per-fish directories
contain the immutable recorded AI event, feature evidence, decision trace,
geometry, pixel distributions, predictions and learning evidence.

JSON objects containing $tamban_ref and sha256 point to a shared archive
member. Verify the SHA-256 of that member's bytes and replace the object
with the member's decoded JSON value to recover the recorded field.
provenance/grading_policy.json identifies the recorded policy and decision
path for each fish. Files under calibration/snapshots describe the server
at export time. Older inspections may lack a recorded configuration.

masks/.../raw_mobilesam is unedited model output. exclusive_feature_sample
is the exact owned sample used by whole-fish features; display_context is
only visual evidence. Body sampling windows are supplementary and do not
establish anatomical tissue boundaries. Anatomical polygon masks, if present,
are model predictions, not expert pixel annotations. Crack masks are localized
unvalidated candidates, never crack ground truth. Missing original raw masks
are not reconstructed from simplified outlines or bounding boxes.

Research pixel distributions and transects are derived at export using
original source pixels and the exact saved owned mask. Their protocol and
implementation hashes are recorded separately. These calculations do not
replace recorded dimensions, change AI grades, approve measurements or
enable supporting-feature weights. Tangents describe the smooth anatomical
spine, not snapped-centerline derivatives. Width = outer normal span + 1 px;
internal holes and tail notches remain absent from sampled pixels.

ground_truth contains external annotation evidence separately from AI grades.
Legacy specimen_id values beginning coco:/hitl: are annotation instance IDs,
NOT verified physical fish identities. Unknown physical specimen IDs, Head
conditions, crack severity and abnormal proportions remain null. A verified
fish grade does not imply a verified mask or verified individual feature.

Reference, learning, validation, held-out test and quarantine are separate
roles. Never concatenate their labels for fitting. Read split_audit.json
before any reuse: linked byte/pixel hashes, capture groups or known physical
specimens crossing roles quarantine every member. Historical calibration
snapshots may contain prior overlap; they are evidence, not authorized clean
training sets. Unknown specimens/near-duplicates cannot prove independence.
The archive is not an import into Review & Teach. Only originally Ungraded
fish outside the held-out split remain eligible for that existing workflow.
No neural network is retrained. No model, grade, learning bank or split changes.
"""


def clean(value):
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        return clean(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def serialize_json(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return json.dumps(clean(value), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Archive:
    def __init__(self, maximum):
        self.started = perf_counter()
        self.compression_ms = 0.
        self.stream = tempfile.SpooledTemporaryFile(max_size=32*1024*1024, mode="w+b")
        self.zip = zipfile.ZipFile(self.stream, "w", zipfile.ZIP_DEFLATED, compresslevel=1)
        self.maximum, self.size, self.artifacts, self.names = maximum, 0, [], set()

    def add(self, path, data, *, already_compressed=False, **provenance):
        if path in self.names or path.startswith("/") or ".." in Path(path).parts or "\\" in path:
            raise ValueError("Invalid or duplicate research archive path")
        self.size += len(data)
        if self.size > self.maximum:
            raise ValueError("Research archive exceeds its uncompressed byte limit; export fewer fish or a shorter date range")
        started = perf_counter()
        if already_compressed:
            self.zip.writestr(path, data, compress_type=zipfile.ZIP_STORED)
        else:
            self.zip.writestr(path, data)
        self.compression_ms += (perf_counter()-started)*1000
        self.names.add(path)
        self.artifacts.append({"path": path, "status": "available", "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), **provenance})
        return path

    def json(self, path, value, **provenance):
        return self.add(path, (serialize_json(value)+"\n").encode(), **provenance)

    def share_fields(self, row, fields):
        result = dict(row)
        for field in fields:
            value = row.get(field)
            if not isinstance(value, (dict, list)) or not value:
                continue
            data = (serialize_json(value)+"\n").encode()
            if len(data) < 8192:
                continue
            digest = hashlib.sha256(data).hexdigest()
            path = f'shared/evidence/{digest}.json'
            if path not in self.names:
                self.add(path, data, provenance='exact_recorded_shared_json')
            result[field] = {'$tamban_ref': path, 'sha256': digest}
        return result

    def csv(self, path, rows, fields):
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            values = {}
            for key in fields:
                value = row.get(key)
                if isinstance(value, (list, dict)):
                    value = serialize_json(value)
                if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
                    value = "'"+value
                values[key] = value
            writer.writerow(values)
        return self.add(path, ("\ufeff"+stream.getvalue()).encode("utf-8"))

    def png(self, path, pixels, **provenance):
        ok, encoded = cv2.imencode(".png", pixels)
        if not ok:
            raise ValueError("Research PNG encoding failed")
        return self.add(path, encoded.tobytes(), already_compressed=True, **provenance)

    def missing(self, kind, reason, **provenance):
        self.artifacts.append({"artifact": kind, "status": "unavailable", "reason": reason, **provenance})


def _finish(archive, progress, count, started):
    archive.json("provenance/export_execution.json", {
        "elapsed_before_inventory_ms": round((perf_counter()-started)*1000, 3),
        "artifact_generation_excluding_zip_ms": round((perf_counter()-archive.started)*1000-archive.compression_ms, 3),
        "zip_member_write_including_compression_ms": round(archive.compression_ms, 3),
        "scope": "Before inventory, ZIP close and read-back. Elapsed includes snapshot and artifact processing.",
        "inspection_changed": False, "model_calls": 0})
    archive.csv('summary/artifacts.csv', archive.artifacts, ['path', 'artifact', 'status', 'reason', 'fish_id', 'bytes', 'sha256', 'provenance', 'source_id'])
    archive.json('artifact_manifest.json', {'schema_version': SCHEMA, 'artifacts': list(archive.artifacts),
        'self_hash_excluded': True})
    progress('Closing archive', count, count)
    archive.zip.close()
    progress('Verifying archive', count, count)
    with zipfile.ZipFile(archive.stream) as check:
        if set(check.namelist()) != archive.names:
            raise ValueError("Incomplete research archive")
        for name in check.namelist():
            with check.open(name) as member:
                while member.read(1024*1024):
                    pass  # ZipExtFile checks the CRC at EOF, with bounded memory.
    archive.stream.seek(0)
    return archive.stream


def _essential(analysis):
    from src.inference.measurement_contract import project_brightness
    projection = dict(analysis)
    project_brightness(projection)
    record = projection.get("brightness") or {}
    brightness = record.get("mean_brightness") if record.get("status") == "measured" else None
    return {**geometry_summary(analysis), **grade_trace(analysis), "brightness_hsv_v_percent": brightness,
            "mask_review_reasons": (analysis.get("segmentation") or {}).get("reasons"),
            "execution_provenance": analysis.get("execution_provenance")}


def _fish_identity(snapshot, event, observation_id, video_job):
    observation = snapshot['observations'].get(observation_id) or {}
    original = observation.get('original') or event
    source = snapshot['sources'].get(observation.get('source_id') or (event.get('learning') or {}).get('source_id'))
    analysis = original.get('analysis') or original.get('quality_analysis') or {}
    source_match = 'saved_source_id' if source else None
    if source is None:
        digest = ((analysis.get('whole_fish_feature_measurements') or {}).get('mask_metadata') or {}).get('frame_pixels_sha256')
        matches = [s for s in snapshot['sources'].values() if digest and s.get('pixel_sha256') == digest]
        if len(matches) == 1:
            source, source_match = matches[0], 'unique_exact_decoded_frame_sha256'
    identity = {'observation_id': observation_id, 'source_id': (source or {}).get('source_id'),
        'acquisition_session_id': event.get('session_id'), 'track_id': original.get('track_id', original.get('id')),
        'bbox': original.get('bbox'), 'timestamp': original.get('timestamp')}
    previous_id = str(uuid5(NAMESPACE_URL, SCHEMA+json.dumps(identity, sort_keys=True)))
    event_track_id = event.get('track_id', event.get('id'))
    session_id = event.get('session_id')
    video_job_id = video_job.get('analysis_job_id')
    # One durable track or video-job track represents one inspection.
    # Timestamps and growing/recovered boxes are observation attributes.
    scope = ('session_track', session_id) if session_id else ('video_track', video_job_id)
    if scope[1] and event_track_id is not None:
        key = json.dumps([*scope, event_track_id])
        fish_id = str(uuid5(NAMESPACE_URL, SCHEMA+key))
        identity.update(identity_basis=scope[0], inspection_track_id=event_track_id,
            analysis_job_id=video_job_id, legacy_export_fish_id=previous_id)
    else:
        fish_id = previous_id
        identity['identity_basis'] = 'retained_observation' if observation_id else 'unscoped_record'
    return observation, original, analysis, source, source_match, identity, fish_id


CONTRIBUTION_FIELDS = (
    "fish_id", "feature", "configured_weight", "effective_weight", "applied_weight", "eligible",
    "exclusion_reason", "class_evidence", "actual_weighted_contribution", "mixture_applied",
    "used_in_final_decision", "decision_rule", "measurement_method", "feature_observation_frame_id",
    *COMPONENT_FIELDS, "measurement_units", "weighted_contribution", "actual_influence", "raw_measurements", "reason", "crack_hypothesis", "surface_pool_factor",
)


def _resolution_fields(analysis):
    audit = analysis.get("decision_audit") or {}
    advice = audit.get("review_recommendation") or {}
    return {"decision_method": audit.get("decision_method"), "recommended_grade": advice.get("grade"),
            "recommendation_reason": advice.get("reason")}


def _component_rows(fish_id, fusion):
    """Use the same recorded effective and applied weights in every ZIP tier."""
    for name, component in (fusion.get("components") or {}).items():
        row = {key: component.get(key) for key in CONTRIBUTION_FIELDS}
        metrics = component.get("raw_measurements") or {}
        # Keep compact CSVs free of contours, masks and other arrays.
        row.update(fish_id=fish_id, feature=name,
                   raw_measurements={k: v for k, v in metrics.items() if isinstance(v, (int, float, bool))},
                   exclusion_reason=component.get("exclusion_reason") or component.get("exclusion_reasons"),
                   mixture_applied=fusion.get("contribution_applied"),
                   feature_observation_frame_id=fusion.get("feature_observation_frame_id"))
        yield row


def _uniform_weights(configurations):
    weights = [(config or {}).get("weights") for config in configurations]
    return weights[0] if weights and all(w == weights[0] for w in weights) else None


def _summary(archive, items, sessions, video_job, selected_source, progress, started, snapshot):
    rows, seen, components, configs = [], set(), [], []
    for i, (event, observation_id) in enumerate(items):
        progress("Summarizing recorded inspections", i, len(items))
        observation, original, a, _, _, _, identifier = _fish_identity(snapshot, event, observation_id, video_job)
        track = event.get("track_id", event.get("id"))
        session = event.get("session_id") or video_job.get("analysis_job_id")
        if identifier in seen:
            continue
        seen.add(identifier)
        fusion = a.get("supporting_feature_fusion") or {}
        components.extend(_component_rows(identifier, fusion))
        configs.append(fusion.get("configuration") or (a.get("grading_config") or {}).get("supporting_features"))
        ai_grade = original_ai_grade(original) if a.get("final_verdict") else observation.get("original_ai_grade") or original.get("quality") or a.get("final_grade")
        rows.append({"fish_id": identifier, "fish_number": event.get("fish_number"), "track_id": track, "session_id": session,
                     "observation_id": observation_id, "timestamp": event.get("timestamp"),
                     "original_ai_grade": ai_grade, **_resolution_fields(a), "decision_audit": a.get("decision_audit"), "inspection_audit": a.get("inspection_audit"),
                     "provisional_grade": a.get("provisional_grade"), "final_support": None if ai_grade == "Ungraded" else a.get("final_support"),
                     "verdict_reason_code": a.get("verdict_reason_code"), "verdict_reason_text": a.get("verdict_reason_text"),
                     **research_fields(original, ai_grade),
                     "reason_codes": a.get("reason_codes"), "reason": a.get("verdict_reason_text") or a.get("explanation"),
                     "frame_runtime_ms": (a.get("frame_performance") or {}).get("total_processing_ms"),
                     "fish_stage_ms": {k:v for k,v in (a.get("performance") or {}).items() if k.endswith("_ms")},
                     **_essential(a)})
    archive.csv("summary/grading_components.csv", components, CONTRIBUTION_FIELDS)
    archive.json("manifest.json", {"schema_version": SCHEMA, "configured_weights": _uniform_weights(configs),
                 "export_detail":"summary", "fish_count":len(rows),
                 "source_id": (selected_source or {}).get("source_id"), "ai_grades_modified":False, "original_image_count":0})
    archive.json("provenance/sessions.json", [{k:s.get(k) for k in ("session_id","analysis_job_id","source_kind","started_at","ended_at")} for s in sessions if s])
    archive.json("summary/fish.json", rows, provenance="recorded_inspection_summary")
    archive.csv("summary/fish.csv", rows, list(rows[0]) if rows else ["fish_id","original_ai_grade"])
    return _finish(archive, progress, len(rows), started)


def source_role(source):
    return source.get("split") if source.get("split") in {"learning_train", "validation", "held_out_test"} else "unassigned"


def _source_extension(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8'):
        return 'jpg'
    if data.startswith((b'II*\x00', b'MM\x00*')):
        return 'tiff'
    if data.startswith(b'BM'):
        return 'bmp'
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        return 'webp'
    return 'source'


def _read_source(source, media_root):
    if not source:
        return None, None, "original_source_not_retained"
    digest = source.get("content_sha256", "")
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        return None, None, "invalid_retained_source_hash"
    path = Path(media_root)/(digest+".source")
    if not path.resolve().is_relative_to(Path(media_root).resolve()):
        return None, None, "retained_source_path_outside_media_root"
    try:
        if path.stat().st_size > 100*1024*1024:
            return None, None, "retained_source_exceeds_image_byte_limit"
        data = path.read_bytes()
    except OSError:
        return None, None, "retained_original_bytes_unavailable"
    if hashlib.sha256(data).hexdigest() != digest:
        return None, None, "retained_original_hash_mismatch"
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return None, None, "retained_original_cannot_be_decoded"
    if frame.shape[0]*frame.shape[1] > 40_000_000:
        return None, None, "retained_source_exceeds_pixel_limit"
    pixel_hash = hashlib.sha256(memoryview(np.ascontiguousarray(frame))).hexdigest()
    if pixel_hash != source.get("pixel_sha256"):
        return None, None, "decoded_pixels_differ_from_recorded_source"
    return data, frame, None


def _add_source_images(archive, source, data, frame, images, *, full):
    digest = source['content_sha256']
    if digest in images:
        return
    extension = _source_extension(data)
    archive.add(f'images/original/{digest}.{extension}', data, already_compressed=extension in {'jpg', 'png', 'webp'},
        source_id=source['source_id'],
        original_name=(source.get('metadata') or {}).get('name'), format='original_encoded_bytes')
    if full:
        archive.png(f'images/decoded/{digest}.png', frame, source_id=source['source_id'], pixel_sha256=source['pixel_sha256'])
    else:
        archive.missing('decoded_source_png', 'full_export_only', source_id=source['source_id'])
    images.add(digest)


def _verified_annotation(case):
    if not case or case.get("deleted") or case.get("excluded"):
        return None
    review = case.get("review") or {}
    confirmed = (review.get("matches_external_annotation") is True or review.get("reviewer_confirmed_grade") is True)
    grade = review.get("grade")
    return {"annotation": review, "verified_grade": grade if review.get("verification_status") == "verified" and confirmed and grade in GRADES[:4] else None,
        "grade_confirmation_recorded": confirmed, "case_id": case.get("case_id"), "revision": case.get("revision"),
        "head_condition": review.get("head_condition") if review.get("head_condition_verified") is True else None,
        "crack_severity": review.get("crack_severity") if review.get("crack_severity_verified") is True else None,
        "abnormal_proportions": review.get("abnormal_proportions") if review.get("abnormal_proportions_verified") is True else None}


FRAME_TIMING_FIELDS = (
    'model1_inference_ms', 'model2_inference_ms', 'segmentation_processing_ms', 'grading_engine_ms',
    'feature_processing_ms', 'annotation_rendering_ms', 'jpeg_encoding_ms', 'upload_decode_ms', 'upload_model_wait_ms',
)
DIAGNOSTIC_FIELDS = (
    'verified_grade', 'grade_comparison', 'verdict_status', 'verdict_reason_code', 'reason_codes', 'verdict_reason_text',
    'provisional_grade', 'decision_method', 'recommended_grade', 'recommendation_reason', 'decision_audit', 'final_support', 'grade_margin', 'class_support', 'observed_regions', 'evidence_completeness',
    'part_summary', 'review_focus',
    'model1_label', 'model1_checkpoint', 'model2_id', 'model2_checkpoint', 'grading_config_version',
    'source_name', 'analyzed_at', 'frame_runtime_ms', 'frame_timing_scope', 'frame_timing_stages_ms',
    'video_runtime_ms', 'video_timing_scope',
    'fish_stage_timings_ms', 'model2_fish_inference_scope', 'segmentation_backend',
    'frame_quality_reasons', 'anatomical_review_reason', 'model2_diagnostics', 'excluded_supporting_features',
    'measurement_execution', 'anatomical_presence', 'recovery_attempts', 'video_track_evidence',
    'provisional_score', 'provisional_support_percent', 'provisional_display', 'primary_withholding_code',
    'primary_withholding_reason', 'additional_blocking_reasons',
)


def _fish_diagnostics(event, analysis, *, ai_grade, annotation, label_conflict, source_meta, pipeline):
    verified_grade = (annotation or {}).get('verified_grade')
    if label_conflict:
        comparison = 'conflicting_verified_labels'
    elif verified_grade is None:
        comparison = 'no_verified_label'
    elif ai_grade not in GRADES[:4]:
        comparison = 'abstained'
    else:
        comparison = 'match' if ai_grade == verified_grade else 'mismatch'

    trace = analysis.get('traceability') or {}
    frame_perf = analysis.get('frame_performance') or event.get('frame_performance') or {}
    fish_perf = analysis.get('performance') or {}
    segmentation = analysis.get('segmentation') or {}
    model2_debug = analysis.get('model2_debug') or {}
    anatomy = analysis.get('anatomical_verification') or {}
    components = (analysis.get('supporting_feature_fusion') or {}).get('components') or {}
    excluded_features = {name: detail.get('exclusion_reason') or detail.get('exclusion_reasons')
        for name, detail in components.items() if detail.get('exclusion_reason') or detail.get('exclusion_reasons')}
    quality = analysis.get('frame_quality') or {}
    latest_quality = quality.get('latest') or quality
    quality_reasons = latest_quality.get('reason_codes') or latest_quality.get('reasons')
    anatomy_reason = anatomy.get('review_reason') or (anatomy.get('reason') if anatomy.get('status') in {'UNCERTAIN', 'UNAVAILABLE'} else None)
    review_focus = []
    if comparison == 'mismatch':
        review_focus.append('Compare the verified label with part predictions and applied grading evidence.')
    if latest_quality.get('usable') is False:
        review_focus.append('Review the recorded image quality reasons before collecting a replacement image.')
    if anatomy_reason:
        review_focus.append('Review Head and Body visibility and part assignment.')
    if excluded_features:
        review_focus.append('Review the listed feature exclusions and their measurement or validation requirements.')
    return {
        'verified_grade': verified_grade, 'grade_comparison': comparison,
        'verdict_status': analysis.get('verdict_status'), 'verdict_reason_code': analysis.get('verdict_reason_code'),
        'reason_codes': analysis.get('reason_codes'), 'verdict_reason_text': analysis.get('verdict_reason_text') or analysis.get('explanation'),
        'provisional_grade': analysis.get('provisional_grade'),
        **_resolution_fields(analysis),
        'decision_audit': analysis.get('decision_audit'),
        'final_support': None if ai_grade == "Ungraded" else analysis.get('final_support', analysis.get('final_score')),
        **research_fields(event, ai_grade),
        'grade_margin': analysis.get('grade_margin'), 'class_support': analysis.get('weighted_scores'),
        'observed_regions': analysis.get('observed_regions'), 'evidence_completeness': analysis.get('evidence_completeness'),
        'part_summary': {region: {key: part.get(key) for key in ('status', 'grade', 'grade_confidence', 'effective_weight', 'contributions', 'anatomical_presence_detail')}
            for region, part in (analysis.get('part_results') or {}).items()} or None,
        'review_focus': review_focus or None,
        'model1_label': (analysis.get('model1_detection') or {}).get('predicted_label'),
        'model1_checkpoint': trace.get('model1_checkpoint'), 'model2_id': trace.get('model2_id') or pipeline.get('model2_id'),
        'model2_checkpoint': trace.get('model2_checkpoint'), 'grading_config_version': trace.get('grading_config_version'),
        'source_name': source_meta.get('name'), 'analyzed_at': event.get('timestamp') or event.get('analyzed_at') or analysis.get('analyzed_at'),
        'frame_runtime_ms': frame_perf.get('total_processing_ms'), 'frame_timing_scope': frame_perf.get('timing_scope') or frame_perf.get('scope'),
        'frame_timing_stages_ms': {key: frame_perf[key] for key in FRAME_TIMING_FIELDS if frame_perf.get(key) is not None} or None,
        'fish_stage_timings_ms': {key: value for key, value in fish_perf.items() if key.endswith('_ms') and key != 'total_processing_ms' and value is not None} or None,
        'model2_fish_inference_scope': fish_perf.get('model2_inference_scope'),
        'segmentation_backend': segmentation.get('backend') or frame_perf.get('segmentation_backend'),
        'frame_quality_reasons': quality_reasons or quality.get('rejected_reason_counts'),
        'anatomical_review_reason': anatomy_reason,
        'model2_diagnostics': model2_debug.get('reasons') or sorted({row['rejection_reason'] for row in model2_debug.get('rejected_detections') or [] if row.get('rejection_reason')}) or None,
        'excluded_supporting_features': excluded_features or None,
        'measurement_execution': analysis.get('measurement_execution'),
        'anatomical_presence': {region: {key: part.get(key) for key in ('state', 'presence_detail', 'source', 'reason')}
            for region, part in (anatomy.get('parts') or {}).items()} or None,
        'recovery_attempts': ((analysis.get('quality_inference') or {}).get('association') or {}).get('crop_recovery'),
        'video_track_evidence': analysis.get('video_tracking'),
    }


def _mask_parent(event, analysis):
    # Final video tracks have durable IDs. Pixel records retain the selected
    # frame's detection ID, which may differ from the track.
    source = analysis.get("inspection_source") or {}
    detection = event.get("source_detection_id")
    if (source.get("type") == "uploaded_video" and detection is not None
            and source.get("source_detection_id") == detection
            and source.get("video_track_id") == event.get("id")):
        return detection
    return event.get("id", event.get("track_id"))


def _fish_assets(archive, fish_id, event, frame, source):
    analysis = event.get("analysis") or event.get("quality_analysis") or {}
    whole = analysis.get("whole_fish_feature_measurements") or {}
    metadata = whole.get("mask_metadata") or {}
    base, masks = f"fish/{fish_id}", f"masks/{fish_id}"
    recorded = analysis.get("whole_fish_mask_overlay") or {}
    parent = _mask_parent(event, analysis)
    # Derive visual products from recorded pixels only. Keep original JSON,
    # measurements, grading evidence and the stored observation untouched.
    if (frame is not None and recorded and not recorded.get("color_regions")
            and parent is not None and metadata.get("frame_id") is not None
            and metadata.get("frame_pixels_sha256")
            and recorded.get("frame_pixels_sha256", metadata["frame_pixels_sha256"]) == metadata["frame_pixels_sha256"]
            and not metadata.get("context_reliability_reasons")
            and metadata.get("frame_pixels_sha256") == (source or {}).get("pixel_sha256")
            and recorded.get("frame_id") == metadata.get("frame_id")
            and recorded.get("parent_track_id") == metadata.get("parent_track_id") == parent):
        from src.inference.preprocessing import CropBounds
        from src.inference.whole_fish_measurements import publish_whole_fish_visualizations
        try:
            sample = decode_runs(recorded, frame.shape[:2]).astype(bool)
            if whole.get("sample_pixel_count") is not None and int(sample.sum()) != whole["sample_pixel_count"]:
                raise ValueError("exclusive_sample_count_mismatch")
            overlays = publish_whole_fish_visualizations(whole, CropBounds(0, 0, frame.shape[1], frame.shape[0]),
                metadata.get("frame_id"), parent, image_bgr=frame, fish_mask=sample)
            if overlays:
                archive.json(base+"/export_visualizations.json", {"derived_at_export": True,
                    "used_for_grading": False, "fields": sorted(overlays), "source": "recorded_exclusive_sample"})
                analysis = {**analysis, **overlays}
                if ((analysis.get("measurement_execution") or {}).get("optional_measurements_deferred")
                        and not analysis.get("post_inspection_research") and whole.get("sample_pixel_count")):
                    from src.api.photo_evidence import deferred_surface
                    archive.json(base+"/export_measurements.json", {
                        "origin": "complete_export", "used_for_grading": False,
                        "frame_pixels_sha256": metadata["frame_pixels_sha256"],
                        "frame_id": metadata["frame_id"], "parent_track_id": parent,
                        "sample_pixel_count": whole["sample_pixel_count"],
                        **deferred_surface(frame, sample, whole)},
                        provenance="derived_at_export_from_exclusive_pixels")
        except (ValueError, TypeError, IndexError, cv2.error) as exc:
            archive.missing("export_visualizations", type(exc).__name__, fish_id=fish_id)
    saved_geometry = (event.get("analysis") or event.get("quality_analysis") or {}).get("whole_fish_geometry_overlay") or {}
    archive.json(base+"/recorded_geometry.json", saved_geometry, provenance="recorded_inference")
    raw_record = (analysis.get('research_masks') or {}).get('raw_mobilesam') or {}
    visual_record = (analysis.get('segmentation') or {}).get('mask_overlay') or {}
    fallback_record = raw_record or visual_record
    saved_shape = metadata.get('native_frame_shape') or [fallback_record.get('frame_height_px'), fallback_record.get('frame_width_px')]
    shape = frame.shape[:2] if frame is not None else tuple(saved_shape or ())
    if len(shape) != 2 or any(not isinstance(v, int) or v <= 0 for v in shape) or math.prod(shape) > 40_000_000:
        archive.missing("binary_masks", "source_dimensions_not_available_or_exceed_pixel_limit", fish_id=fish_id)
        archive.missing("pixel_distributions", "verified_source_image_unavailable", fish_id=fish_id)
        return
    expected_hash = (source or {}).get("pixel_sha256")
    recorded_hash = metadata.get("frame_pixels_sha256")
    alignment_conflict = expected_hash and recorded_hash and expected_hash != recorded_hash
    candidates = {
        "raw_mobilesam": (analysis.get("research_masks") or {}).get("raw_mobilesam"),
        "exclusive_feature_sample": analysis.get("whole_fish_mask_overlay"),
        "display_context": (analysis.get("segmentation") or {}).get("mask_overlay"),
        "supplementary_body_sample": analysis.get("body_window_overlay")}
    owned = None
    crop_mask, crop_scope = None, None
    for name, record in candidates.items():
        if not isinstance(record, dict) or not record:
            archive.missing(name, "lossless_mask_not_retained_in_this_observation", fish_id=fish_id)
            continue
        try:
            if (record.get("parent_track_id") is not None and parent is not None and record["parent_track_id"] != parent
                    or name == "exclusive_feature_sample" and metadata.get("parent_track_id", parent) != parent
                    or record.get("frame_id") is not None and metadata.get("frame_id") is not None
                    and record["frame_id"] != metadata["frame_id"]):
                raise ValueError("mask_identity_mismatch")
            if alignment_conflict or (record.get("frame_pixels_sha256") and expected_hash and record["frame_pixels_sha256"] != expected_hash):
                raise ValueError("mask_source_pixel_hash_mismatch")
            mask = decode_runs(record, shape)
            if (name == "exclusive_feature_sample" and whole.get("sample_pixel_count") is not None
                    and int(mask.sum()) != whole["sample_pixel_count"]):
                raise ValueError("exclusive_sample_count_mismatch")
            if not mask.any():
                raise ValueError("empty_or_unavailable_mask")
            archive.png(f"{masks}/{name}.png", mask*255, fish_id=fish_id, scope=record.get("scope"),
                provenance="lossless_recorded_row_runs", source_pixels_verified=frame is not None,
                ownership_verified=record.get("ownership_manually_verified") is True)
            if name == 'raw_mobilesam' or name == 'exclusive_feature_sample' and crop_mask is None:
                crop_mask, crop_scope = mask, name
            if name == "exclusive_feature_sample":
                owned = mask
                found, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
                archive.json(base+"/contours.json", {"coordinate_space": "original_frame", "method": "CHAIN_APPROX_NONE_RETR_TREE",
                    "contours": [c.reshape(-1, 2).tolist() for c in found],
                    "hierarchy": hierarchy[0].tolist() if hierarchy is not None else []})
                for region, detail in (record.get("color_regions") or {}).items():
                    if region not in {"yellow_proxy", "brown_proxy", "dark_proxy", "specular_proxy", "discoloration_proxy"}:
                        continue
                    region_mask = decode_runs({**record, **detail, "sample_pixel_count": detail.get("pixel_count")}, shape)
                    if np.any(region_mask & ~mask):
                        raise ValueError("color_region_outside_owned_mask")
                    archive.png(f"{masks}/color_{region}.png", region_mask*255, fish_id=fish_id,
                        provenance=("recorded_color_proxy_not_verified_damage" if recorded.get("color_regions")
                                    else "derived_at_export_from_exclusive_pixels"))
        except (ValueError, TypeError, IndexError) as exc:
            archive.missing(name, str(exc), fish_id=fish_id)
    if crop_mask is not None and frame is not None:
        x, y, width, height = cv2.boundingRect(crop_mask)
        archive.png(f'images/silhouette_crops/{fish_id}.png', frame[y:y+height, x:x+width], fish_id=fish_id,
            crop_bounds=[x, y, x+width, y+height], scope=crop_scope,
            provenance='all_retained_silhouette_extrema; not_limited_to_model1_or_model2_rectangles')
    else:
        archive.missing('silhouette_crop', 'retained_source_and_lossless_silhouette_required', fish_id=fish_id)
    if owned is not None:
        reliable = ((whole.get("features") or {}).get("size") or {}).get("measurement_reliable") is True
        if reliable:
            # The measured producer uses a tight native crop with two zero
            # pixels of padding, including at the original frame boundary.
            x, y, width, height = cv2.boundingRect(owned)
            native = np.pad(owned[y:y+height, x:x+width], 2)
            x0, y0 = x-2, y-2
            local_recorded = dict(saved_geometry)
            # Quick stores the original dimensions in the measurement record
            # even when no display overlay was rendered during inspection.
            size_values = whole["features"]["size"].get("raw_measurements") or {}
            local_recorded.setdefault("length_px", size_values.get("fish_length_px"))
            local_recorded.setdefault("width_px", size_values.get("max_perpendicular_width_px"))
            geometry = geometry_detail(native, local_recorded)
            geometry["dimension_scope"] = ("complete_fish" if geometry_summary(analysis)["whole_fish_reliable"]
                                           else "visible_specimen")
            geometry['recorded_method'] = ((whole.get('features') or {}).get('size') or {}).get('measurement_method')
            if geometry.get('status') == 'derived' and not geometry.get('matches_recorded_dimensions'):
                geometry['recorded_measurement_discrepancy_reason'] = 'current_protocol_recomputation_differs; inspect_recorded_method_and_provenance; recorded_values_not_overwritten'
            if geometry.get("status") == "derived":
                def shifted(points):
                    return (np.asarray(points)+[x0, y0]).tolist()
                geometry['centerline'] = shifted(geometry['centerline'])
                geometry['contours'] = [shifted(c) for c in geometry['contours']]
                geometry['measurement_endpoints'] = {k: shifted(v) for k, v in geometry['measurement_endpoints'].items()}
                for t in geometry['transects']:
                    t['center'] = shifted(t['center']); t['endpoints'] = shifted(t['endpoints'])
                rows = [{"index": t['index'], "fraction": t['fraction'], "width_px": t['width_px'],
                    "center_x": t['center'][0], "center_y": t['center'][1],
                    "tangent_x": t['tangent_unit'][0], "tangent_y": t['tangent_unit'][1],
                    "normal_x": t['normal_unit'][0], "normal_y": t['normal_unit'][1],
                    "start_x": t['endpoints'][0][0], "start_y": t['endpoints'][0][1],
                    "end_x": t['endpoints'][1][0], "end_y": t['endpoints'][1][1]} for t in geometry['transects']]
                archive.csv(base+"/width_transects.csv", rows, list(rows[0]) if rows else ["index", "width_px"])
            archive.json(base+"/derived_geometry.json", geometry, provenance="recomputed_at_export_never_used_for_grading")
        else:
            archive.missing("complete_anatomical_transects", ((whole.get("features") or {}).get("size") or {}).get("measurement_reason") or "complete_size_not_reliable", fish_id=fish_id)
        if (frame is not None and recorded_hash and recorded_hash == expected_hash
                and metadata.get("feature_pixels_reliable") is True and not metadata.get("stale_source_frame")
                and not metadata.get("feature_mask_blockers") and not metadata.get("context_reliability_reasons")):
            distributions = pixel_distributions(frame, owned)
            distributions['per_pixel_table'] = {'path': base+'/pixel_values.npz', 'columns': ['x', 'y', 'rgb', 'hsv'],
                'hsv_units': ['hue_degrees_0_to_360', 'saturation_0_to_1', 'value_0_to_1'], 'rgb_dtype': 'uint8', 'hsv_dtype': 'float64',
                'load_protocol': 'numpy.load(file, allow_pickle=False)', 'sampling': 'every_exact_owned_pixel_row_major_no_subsampling'}
            archive.json(base+"/pixel_distributions.json", distributions, provenance="derived_from_verified_source_and_exact_owned_sample")
            archive.add(base+'/pixel_values.npz', pixel_table(frame, owned), already_compressed=True,
                        provenance='all_original_owned_pixels_full_precision_hsv')
        else:
            archive.missing("pixel_distributions", "verified_source_hash_and_reliable_owned_sample_required", fish_id=fish_id)
    else:
        archive.missing("complete_anatomical_transects", "exclusive_whole_fish_sample_unavailable", fish_id=fish_id)
        archive.missing("pixel_distributions", "exclusive_whole_fish_sample_unavailable", fish_id=fish_id)
    damage = analysis.get("whole_fish_surface_damage") or {}
    locations = damage.get("locations") or []
    if owned is not None and damage.get("status") in {"suspected", "not_detected"}:
        union = np.zeros(shape, np.uint8)
        complete = True
        for i, location in enumerate(locations):
            try:
                record = {**damage, **location}
                record.pop("sample_pixel_count", None)
                mask = decode_runs(record, shape)
                if np.any(mask & ~owned):
                    raise ValueError("crack_candidate_outside_owned_sample")
                archive.png(f"{masks}/crack_candidate_{i:03d}.png", mask*255, fish_id=fish_id, validated=False)
                union |= mask
            except (ValueError, TypeError, IndexError) as exc:
                complete = False
                archive.missing(f"crack_candidate_{i:03d}", str(exc), fish_id=fish_id)
        if complete:
            archive.png(f"{masks}/crack_candidates.png", union*255, fish_id=fish_id,
                provenance="recorded_localized_candidates", validated=False, candidate_count=len(locations))
    else:
        archive.missing("crack_candidates", damage.get("reason") or "surface_candidate_measurement_unavailable", fish_id=fish_id)
    anatomical_count = 0
    for i, part in enumerate(event.get("parts") or []):
        polygon = part.get("mask")
        if not isinstance(polygon, list) or not polygon or part.get("mask_coordinate_space") != "original_frame":
            continue
        try:
            points = np.asarray(polygon, dtype=float)
            if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3 or not np.isfinite(points).all():
                raise ValueError("invalid_anatomical_polygon")
            if (points < 0).any() or (points[:, 0] >= shape[1]).any() or (points[:, 1] >= shape[0]).any():
                raise ValueError("anatomical_polygon_outside_source")
            region = part.get("region", part.get("part"))
            region = region if region in {"Head", "Body", "Tail"} else "Other"
            mask = np.zeros(shape, np.uint8)
            cv2.fillPoly(mask, [np.rint(points).astype(np.int32)], 255)
            archive.png(f"{masks}/anatomical_{region}_{i:03d}.png", mask, fish_id=fish_id,
                provenance="rasterized_recorded_model_polygon", ownership_verified=False)
            anatomical_count += 1
        except (ValueError, TypeError) as exc:
            archive.missing(f"anatomical_polygon_{i}", str(exc), fish_id=fish_id)
    if not anatomical_count:
        archive.missing("anatomical_masks", "no_pixel_anatomical_masks_retained; detection_rectangles_are_not_tissue_masks", fish_id=fish_id)


def build_research_zip(events, *, root, database, media_root, sessions=(), observation_ids=(), source_id=None,
                       detail="full", progress=None):
    """Return an owned seekable temporary file; caller must close it after send."""
    started = perf_counter()
    if detail not in EXPORT_DETAILS:
        raise ValueError("Choose summary, standard (recorded), or full research detail.")
    full = detail == "full"
    if progress is None:
        def progress(_stage, _processed, _total):
            pass
    progress('Loading recorded evidence', 0, 0)
    root = Path(root).resolve()
    sessions = list(sessions)
    video_job = next((session for session in sessions
        if session and session.get('source_kind') == 'uploaded_video'), {})
    video_performance = video_job.get('performance') or {}
    config_path = root/"configs/research_export.json"
    config = read_json(config_path) if config_path.is_file() else {}
    maximum_fish = min(1000, int(config.get("maximum_fish", 1000)))
    requested = list(dict.fromkeys(observation_ids))
    if len(events)+len(requested) > maximum_fish:
        raise ValueError(f"Research export is limited to {maximum_fish} fish; select a shorter range")
    linked = [e.get("learning", {}).get("observation_id") for e in events if isinstance(e.get("learning"), dict)]
    snapshot = learning_snapshot(database, requested+[i for i in linked if i])
    if source_id and (events or requested):
        raise ValueError('Source-only export cannot be combined with fish observations')
    selected_source = snapshot['sources'].get(source_id) if source_id else None
    if source_id and not selected_source:
        raise ValueError('Selected retained image source is unavailable')
    for identifier in requested:
        if identifier not in snapshot['observations']:
            raise ValueError("Selected retained fish observation is unavailable")
    items = [(snapshot['observations'][identifier]['original'], identifier) for identifier in requested]
    items.extend((event, (event.get("learning") or {}).get("observation_id")) for event in events)
    if detail == "summary":
        archive = Archive(min(2*1024**3, int(config.get("maximum_uncompressed_bytes", 2*1024**3))))
        try:
            return _summary(archive, items, sessions, video_job, selected_source, progress, started, snapshot)
        except BaseException:
            archive.zip.close()
            archive.stream.close()
            raise
    references, missing = load_references(root, config)
    audit_rows = list(references)
    for source in snapshot['sources'].values():
        meta = source.get('metadata') or {}
        provenance = meta.get('provenance') or {}
        audit_rows.append({**source, 'research_record_id': 'source:'+source['source_id'],
            'research_role': source_role(source), 'physical_specimen_id': provenance.get('physical_specimen_id')})
    audit = split_audit(audit_rows)
    archive = Archive(min(2*1024**3, int(config.get("maximum_uncompressed_bytes", 2*1024**3))))
    try:
        archive.add("README.txt", (README if full else
            "This ZIP contains recorded grading and feature evidence, original images, and the split audit.\n"
            "Use the full export for decoded images, diagnostic mask files, derived pixel tables and transects.\n\n"
            + README).encode())
        archive.json("provenance/split_audit.json", audit)
        archive.json("provenance/sessions.json", sessions, provenance="recorded_session_configurations_not_current_defaults")
        archive.json("learning/bank_snapshot.json", snapshot['bank'])
        archive.json("learning/review_audit.json", snapshot['audit'])
        for entry in missing:
            archive.missing(entry['artifact'], entry['reason'])
        calibration_summary = []
        for relative in config.get('calibration_files', ['configs/supporting_feature_calibration.json', 'configs/weighted_support.yaml']):
            path = inside_root(root, relative)
            if path.is_file():
                archive.add('calibration/snapshots/'+relative.replace('/', '__'), path.read_bytes(), provenance="current_server_snapshot_not_retroactive_inspection_configuration")
                if path.name == 'supporting_feature_calibration.json':
                    for name, feature in read_json(path).get('features', {}).items():
                        calibration_summary.append({'feature': name, **{k: feature.get(k) for k in ('enabled', 'calibration_validated', 'measurement_method', 'measurement_implementation_sha256', 'normalization_protocol', 'validation_failure_reasons')},
                            'reference_records': len(feature.get('reference_records') or []),
                            'validation_records': len(feature.get('validation_records') or []),
                            'snapshot_path': 'calibration/snapshots/'+relative.replace('/', '__')})
            else:
                archive.missing('calibration/'+relative, 'calibration_snapshot_not_retained')
        archive.csv('summary/calibration.csv', calibration_summary, ['feature', 'enabled', 'calibration_validated', 'measurement_method', 'measurement_implementation_sha256', 'normalization_protocol', 'reference_records', 'validation_records', 'validation_failure_reasons', 'snapshot_path'])
        for role in ('calibration_reference', 'learning_train', 'validation', 'held_out_test', 'unassigned', 'quarantine'):
            partition = [{**row, 'split_guard': audit['records'][row['research_record_id']]} for row in references
                if ('quarantine' if audit['records'][row['research_record_id']]['quarantined'] else row['research_role']) == role]
            archive.json(f'ground_truth/{role}/reference_records.json', partition, provenance='external_annotation_reference_records_separate_from_ai_grades')
            cases = []
            for case in snapshot['cases'].values():
                source = snapshot['sources'].get(case.get('source_id')) or {}
                guard = audit['records'].get('source:'+source.get('source_id', ''), {'role': 'unassigned', 'quarantined': False})
                if ('quarantine' if guard['quarantined'] else guard['role']) == role:
                    cases.append({**case, 'source_group': source.get('group_id'), 'source_split': source.get('split'),
                        'split_guard': guard, 'original_ai_grade_preserved': case.get('original_ai_grade')})
            archive.json(f'ground_truth/{role}/learning_case_index.json', cases, provenance='recorded_review_and_neighbor_index_not_new_verified_labels')
        summary, features, contributions, ground_truth, identities, seen, images = [], [], [], [], [], set(), set()
        policies, decision_paths = {}, []
        last_source_id, last_source_read = None, None
        if selected_source:
            data, frame, reason = _read_source(selected_source, media_root)
            if reason:
                archive.missing('original_image', reason, source_id=source_id)
            else:
                _add_source_images(archive, selected_source, data, frame, images, full=full)
        for index, (event, observation_id) in enumerate(items):
            progress('Writing fish evidence', index, len(items))
            observation, original, analysis, source, source_match, identity, fish_id = _fish_identity(snapshot, event, observation_id, video_job)
            if fish_id in seen:
                continue
            seen.add(fish_id)
            meta = (source or {}).get('metadata') or {}
            source_provenance = meta.get('provenance') or {}
            guard = audit['records'].get('source:'+(source or {}).get('source_id', ''), {'role': 'unassigned', 'quarantined': False,
                'learning_eligible_by_split': False, 'calibration_eligible_by_split': False, 'held_out_evaluation_only': False, 'reason': 'source_split_not_retained'})
            identity.update(fish_id=fish_id, physical_specimen_id=source_provenance.get('physical_specimen_id'),
                capture_group=(source or {}).get('group_id'), image_sha256=(source or {}).get('content_sha256'),
                pixel_sha256=(source or {}).get('pixel_sha256'), dataset_split=(source or {}).get('split'),
                split_guard=guard, physical_specimen_identity_verified=source_provenance.get('physical_specimen_identity_verified') is True,
                source_match_method=source_match,
                physical_specimen_id_missing_reason=None if source_provenance.get('physical_specimen_id') else 'not_recorded; instance_ids_do_not_identify_physical_specimens')
            identities.append(identity)
            base = 'fish/'+fish_id
            archive.json(base+'/identity.json', identity)
            debug = analysis.get('model2_debug')
            exported_analysis = analysis
            if analysis and len(items) > 1:
                exported_analysis = archive.share_fields(analysis, SHARED_FIELDS)
                if isinstance(debug, dict):
                    debug = archive.share_fields(debug, SHARED_MODEL2_FIELDS)
                    exported_analysis['model2_debug'] = debug
            analysis_key = 'analysis' if original.get('analysis') else 'quality_analysis'
            exported_event = original if exported_analysis is analysis else {**original, analysis_key: exported_analysis}
            archive.json(base+'/recorded_ai_event.json', exported_event,
                provenance='immutable_learning_observation' if observation else 'durable_inspection_event')
            whole = analysis.get('whole_fish_feature_measurements') or {}
            archive.json(base+'/evidence_provenance.json', {
                "requested_profile": (analysis.get("inspection_source") or {}).get("analysis_profile"),
                "inspection_execution": analysis.get("measurement_execution"),
                "origin": analysis.get("execution_provenance"),
                "inspection_features": "features.json", "grading_evidence": "grading_decision.json",
                "post_inspection": "post_inspection_research.json" if analysis.get("post_inspection_research") else None,
                "export_derivations": "See artifact_manifest.json for derived artifacts and availability",
                "export_changes_decision": False, "original_observation_id": observation_id})
            if analysis.get("post_inspection_research"):
                archive.json(base+'/post_inspection_research.json', exported_analysis.get('post_inspection_research'),
                             provenance="supplementary_only_preserved_separately")
            archive.json(base+'/features.json', {k: exported_analysis.get(k) for k in ('whole_fish_feature_measurements', 'body_feature_measurements', 'scoped_body_geometry', 'color', 'supporting_image_measurements', 'body_width', 'fish_geometry', 'anatomical_measurements', 'whole_fish_surface_damage', 'geometry_summary', 'damage_summary', 'measurement_quality', 'brightness')})
            archive.json(base+'/head_orientation_occlusion.json', {k: exported_analysis.get(k) for k in ('anatomical_verification', 'head_integrity', 'segmentation', 'video_segmentation_snapshot', 'fish_mask', 'quality_inference', 'mask_context')})
            archive.json(base+'/model_predictions.json', {'model1': analysis.get('model1_detection'), 'model2': debug,
                'model2_evidence': analysis.get('model2_evidence'), 'parts': original.get('parts'), 'association': original.get('association'),
                'original_model2_class_support': ((analysis.get('feature_fusion') or {}).get('primary_anatomical') or {}).get('scores'),
                'class_support': analysis.get('weighted_scores'), 'traceability': analysis.get('traceability'), 'pipeline': observation.get('pipeline'),
                'raw_model1_unfiltered_candidates_unavailable_reason': 'only_recorded_model1_output_is_retained; no_inference_is_rerun'})
            verdict_source = grade_sources(original)['verdict_source']
            grading_decision = {k: exported_analysis.get(k) for k in ('final_verdict', 'final_grade', 'final_score', 'final_support', 'provisional_grade', 'provisional_score', 'weighted_scores', 'effective_weights', 'weights_used', 'grading_config', 'grading_evidence_mode', 'verdict_status', 'verdict_reason_code', 'reason_codes', 'verdict_reason_text', 'override', 'adjustments', 'geometric_support', 'feature_fusion', 'supporting_feature_fusion', 'explanation', 'temporal_stability', 'frame_quality', 'model1_direct_rejection', 'physical_rejection_assessment', 'measurement_execution', 'decision_audit')}
            archive.json(base+'/grading_decision.json', {**grading_decision, 'verdict_source': verdict_source,
                'grade_trace': grade_trace(analysis),
                'anatomical_rejection_temporal': analysis.get('anatomical_rejection_temporal'),
                'video_tracking': analysis.get('video_tracking')})
            case, annotation_match = matched_annotation_case(snapshot, observation_id, (source or {}).get('source_id'), original.get('bbox'))
            annotation = _verified_annotation(case)
            external_annotations = matched_external_annotations(references, source, original.get('bbox'))
            external_grades = {r['grade'] for r in external_annotations if r['annotation_eligibility']['verified_whole_fish_grade_eligible']}
            if annotation and annotation.get('verified_grade'):
                external_grades.add(annotation['verified_grade'])
            label_conflict = len(external_grades) > 1 or any(r.get('annotation_conflict') for r in external_annotations)
            if external_annotations:
                archive.json(base+'/external_annotation_links.json', {'match_method': 'exact_source_hash_bbox_iou_ge_0.98',
                    'reference_record_ids': [r['research_record_id'] for r in external_annotations],
                    'verified_grade_conflict': label_conflict, 'no_ai_grade_modified': True})
            if (not annotation or annotation.get('verified_grade') is None) and len(external_grades) == 1:
                reference = next(r for r in external_annotations if r['annotation_eligibility']['verified_whole_fish_grade_eligible'])
                annotation = {'verified_grade': reference['grade'], 'annotation': reference,
                    'head_condition': reference.get('head_condition') if reference.get('head_condition_verified') is True else None,
                    'crack_severity': reference.get('crack_severity') if reference.get('crack_severity_verified') is True else None,
                    'abnormal_proportions': reference.get('abnormal_proportions') if reference.get('abnormal_proportions_verified') is True else None,
                    'verification_basis': 'existing_verified_reference_provenance'}
                annotation_match = {'method': 'exact_source_hash_bbox_iou_ge_0.98', 'reference_record_id': reference['research_record_id']}
            if label_conflict and annotation:
                annotation = {**annotation, 'verified_grade': None, 'grade_conflict_withheld': True}
            ai_grade = original_ai_grade(original) if analysis.get('final_verdict') else observation.get('original_ai_grade') or original.get('quality') or analysis.get('final_grade')
            eligible = bool(observation) and ai_grade == 'Ungraded' and (source or {}).get('split') != 'held_out_test'
            learning = {'case': case, 'assessments': snapshot['assessments'].get(observation_id, []), 'descriptors': observation.get('descriptors'),
                'recorded_attachment': event.get('learning'), 'review_teach_policy_eligible': eligible,
                'annotation_match': annotation_match,
                'learning_eligible': bool(case and case.get('ready') and not case.get('excluded') and not case.get('deleted') and not label_conflict and guard.get('learning_eligible_by_split')),
                'split_guard': guard, 'no_learning_or_grade_change_performed': True}
            archive.json(base+'/learning.json', learning)
            gt_role = 'quarantine' if guard['quarantined'] else guard['role']
            if annotation:
                archive.json(f'ground_truth/{gt_role}/{fish_id}.json', {'fish_id': fish_id, 'identity': identity, 'instance_match': annotation_match, **annotation})
            ground_truth.append({'fish_id': fish_id, 'verified_grade': (annotation or {}).get('verified_grade'),
                'research_role': gt_role,
                'head_condition': (annotation or {}).get('head_condition'), 'crack_severity': (annotation or {}).get('crack_severity'),
                'abnormal_proportions': (annotation or {}).get('abnormal_proportions'),
                'verification_status': ((annotation or {}).get('annotation') or {}).get('verification_status'),
                'verification_basis': (annotation or {}).get('verification_basis'),
                'annotation_source': ((annotation or {}).get('annotation') or {}).get('annotation_source'),
                'annotation_reference': ((annotation or {}).get('annotation') or {}).get('annotation_reference'),
                'unavailable_reason': 'conflicting_verified_grades_withheld' if label_conflict else None if annotation else 'no_active_separately_verified_annotation'})
            for family, record in (('whole_fish', whole), ('supplementary_body', analysis.get('body_feature_measurements') or {})):
                for name, evidence in (record.get('features') or {}).items():
                    raw = evidence.get('raw_measurements') or {}
                    scalar = {k: v for k, v in raw.items() if v is None or isinstance(v, (str, int, float, bool))}
                    for metric, value in (scalar or {'measurement': None}).items():
                        features.append({'fish_id': fish_id, 'scope': family, 'feature': name, 'metric': metric, 'value': value,
                            'reliable': evidence.get('measurement_reliable'), 'reason': evidence.get('measurement_reason'), 'method': evidence.get('measurement_method')})
            fusion = analysis.get('supporting_feature_fusion') or {}
            configuration = fusion.get('configuration') or (analysis.get('grading_config') or {}).get('supporting_features')
            config_id = None
            if configuration:
                config_id = hashlib.sha256(serialize_json(configuration).encode()).hexdigest()
                policies[config_id] = configuration
            decision_paths.append({'fish_id': fish_id, 'recorded_configuration_id': config_id,
                'recorded_path': fusion.get('schema_version'), 'recorded_mode': fusion.get('mode') or analysis.get('grading_evidence_mode'),
                'decision_fusion_mode': ((analysis.get('feature_fusion') or {}).get('decision_fusion') or {}).get('mode'),
                'weighted_mixture_applied': bool(fusion.get('contribution_applied')),
                'verdict_source': verdict_source, 'decision_file': base+'/grading_decision.json'})
            contributions.extend(_component_rows(fish_id, fusion))
            size = (whole.get('features') or {}).get('size') or {}
            size_raw = size.get('raw_measurements') or {}
            summary.append({'fish_id': fish_id, 'session_id': event.get('session_id'), 'fish_number': event.get('fish_number'), 'track_id': event.get('track_id'),
                'inspection_audit': analysis.get('inspection_audit'), **_essential(analysis), 'original_ai_grade': ai_grade, 'verdict_source': verdict_source, 'confidence': original.get('quality_confidence'),
                'source_id': identity['source_id'], 'image_sha256': identity['image_sha256'], 'acquisition_session_id': identity['acquisition_session_id'],
                'physical_specimen_id': identity['physical_specimen_id'], 'dataset_split': identity['dataset_split'], 'research_role': guard['role'],
                'quarantined': guard['quarantined'], 'length_px': size_raw.get('fish_length_px'), 'maximum_perpendicular_width_px': size_raw.get('max_perpendicular_width_px'),
                'height_width_ratio': size_raw.get('anatomical_height_to_width_ratio'), 'width_length_ratio': size_raw.get('anatomical_width_to_length_ratio'),
                'size_reliable': size.get('measurement_reliable'), 'size_reason': size.get('measurement_reason'), 'supporting_mixture_applied': fusion.get('contribution_applied'),
                'video_runtime_ms': video_performance.get('total_processing_ms'), 'video_timing_scope': video_performance.get('timing_scope'),
                **_fish_diagnostics(original, analysis, ai_grade=ai_grade, annotation=annotation, label_conflict=label_conflict,
                    source_meta=meta, pipeline=observation.get('pipeline') or {})})
            current_source_id = (source or {}).get('source_id')
            if current_source_id is None or last_source_id != current_source_id:
                last_source_id, last_source_read = current_source_id, _read_source(source, media_root)
            data, frame, reason = last_source_read
            if reason:
                archive.missing('original_image', reason, fish_id=fish_id)
                archive.missing('individual_crop', reason, fish_id=fish_id)
            else:
                _add_source_images(archive, source, data, frame, images, full=full)
                bbox = original.get('bbox')
                if isinstance(bbox, list) and len(bbox) == 4 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox):
                    x0, y0 = max(0, math.floor(bbox[0])), max(0, math.floor(bbox[1]))
                    x1, y1 = min(frame.shape[1], math.ceil(bbox[2])), min(frame.shape[0], math.ceil(bbox[3]))
                    if x1 > x0 and y1 > y0:
                        archive.png(f'images/crops/{fish_id}.png', frame[y0:y1, x0:x1], fish_id=fish_id,
                            crop_bounds=[x0, y0, x1, y1], interpretation='model1_parent_crop; full_frame_and_silhouette_mask_are_authoritative')
                    else:
                        archive.missing('individual_crop', 'bbox_does_not_intersect_retained_source', fish_id=fish_id)
                else:
                    archive.missing('individual_crop', 'original_parent_bbox_not_recorded', fish_id=fish_id)
            if full:
                _fish_assets(archive, fish_id, original, frame, source)
            else:
                record = analysis.get("whole_fish_mask_overlay") or {}
                if frame is not None and record:
                    try:
                        metadata = whole.get("mask_metadata") or {}
                        digest = source.get("pixel_sha256")
                        if (not digest or metadata.get("frame_pixels_sha256") != digest
                                or record.get("frame_pixels_sha256", digest) != digest):
                            raise ValueError("mask_source_pixel_hash_mismatch")
                        expected_parent = _mask_parent(original, analysis)
                        if (record.get("parent_track_id") != expected_parent or metadata.get("parent_track_id", expected_parent) != expected_parent
                                or record.get("frame_id") != metadata.get("frame_id")):
                            raise ValueError("mask_identity_mismatch")
                        owned = decode_runs(record, frame.shape[:2])
                        if whole.get("sample_pixel_count") is not None and int(owned.sum()) != whole["sample_pixel_count"]:
                            raise ValueError("exclusive_sample_count_mismatch")
                        archive.png(f"masks/{fish_id}/exclusive_feature_sample.png", owned*255,
                                    fish_id=fish_id, provenance="lossless_recorded_row_runs")
                    except (ValueError, TypeError, IndexError) as exc:
                        archive.missing("exclusive_feature_sample", str(exc), fish_id=fish_id)
                else:
                    archive.missing("exclusive_feature_sample", "verified_source_or_mask_unavailable", fish_id=fish_id)
                archive.missing('derived_pixel_evidence', 'full_export_only', fish_id=fish_id)
        progress('Writing summaries and closing archive', len(items), len(items))
        archive.json('provenance/grading_policy.json', {'recorded_configurations': policies, 'observations': decision_paths})
        archive.csv('summary/fish.csv', summary, ['fish_id', 'session_id', 'fish_number', 'track_id', 'inspection_audit', 'original_ai_grade', 'verdict_source', 'confidence', 'source_id', 'image_sha256', 'acquisition_session_id', 'physical_specimen_id', 'dataset_split', 'research_role', 'quarantined', 'length_px', 'maximum_perpendicular_width_px', 'height_width_ratio', 'width_length_ratio', 'size_reliable', 'size_reason', 'supporting_mixture_applied', *DIAGNOSTIC_FIELDS, *GEOMETRY_FIELDS, *grade_trace({}), 'brightness_hsv_v_percent', 'mask_review_reasons', 'execution_provenance'])
        archive.csv('summary/features.csv', features, ['fish_id', 'scope', 'feature', 'metric', 'value', 'reliable', 'reason', 'method'])
        archive.csv('summary/grading_components.csv', contributions, CONTRIBUTION_FIELDS)
        for role in ('calibration_reference', 'learning_train', 'validation', 'held_out_test', 'unassigned', 'quarantine'):
            archive.csv(f'ground_truth/{role}/annotations.csv', [r for r in ground_truth if r['research_role'] == role],
                ['fish_id', 'research_role', 'verified_grade', 'head_condition', 'crack_severity', 'abnormal_proportions', 'verification_status', 'verification_basis', 'annotation_source', 'annotation_reference', 'unavailable_reason'])
        archive.csv('summary/ground_truth_index.csv', ground_truth, ['fish_id', 'research_role', 'verification_status', 'unavailable_reason'])
        archive.json('provenance/identities.json', identities)
        selected_ids = {r['source_id'] for r in identities}
        if selected_source:
            selected_ids.add(source_id)
        sources = [source for source in snapshot['sources'].values() if source['source_id'] in selected_ids]
        archive.json('provenance/selected_sources.json', sources)
        source_counts = {}
        for identity in identities:
            identifier = identity['source_id']
            source_counts[identifier] = source_counts.get(identifier, 0) + 1
        source_rows = []
        for source in sources:
            meta = source.get('metadata') or {}
            source_rows.append({**source, **{key: meta.get(key) for key in ('name', 'width', 'height')},
                'selected_fish_count': source_counts.get(source['source_id'], 0),
                'original_image_available': source['content_sha256'] in images,
                'quarantined': audit['records']['source:'+source['source_id']]['quarantined']})
        archive.csv('summary/sources.csv', source_rows, ['source_id', 'name', 'width', 'height', 'content_sha256', 'pixel_sha256',
            'group_id', 'split', 'quarantined', 'selected_fish_count', 'original_image_available'])
        implementation = {}
        for relative in ('src/api/research_export.py', 'src/api/research_pixels.py', 'src/api/research_provenance.py', 'src/api/image_analysis.py', 'src/inference/whole_fish_measurements.py', 'src/inference/whole_fish_normalization.py', 'src/inference/fish_geometry.py', 'src/features/color.py', 'src/features/texture.py', 'src/features/damage.py', 'src/inference/supporting_feature_fusion.py'):
            path = root/relative
            if path.is_file():
                implementation[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        archive.json('manifest.json', {'schema_version': SCHEMA, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'fish_count': len(summary), 'original_image_count': len(images), 'external_reference_count': len(references),
            'export_detail': detail,
            'shared_evidence_reference': '$tamban_ref',
            'selection_scope': 'source_only' if selected_source else 'fish_observations',
            'python_version': platform.python_version(), 'opencv_version': cv2.__version__, 'numpy_version': np.__version__,
            'export_pixel_protocol': PROTOCOL, 'implementation_sha256': implementation,
            'configured_weights': _uniform_weights(policies.get(row['recorded_configuration_id'])
                                                    for row in decision_paths),
            'weight_interpretation': 'Recorded policy budgets. See provenance/grading_policy.json for mixed or unavailable settings.',
            'ai_grades_modified': False, 'database_modified': False, 'models_retrained': False,
            'calibration_or_learning_performed': False, 'split_conflict_count': len(audit['conflicts']),
            'physical_specimen_independence_established': False, 'missing_values': 'null or empty cell; never fabricated'})
        return _finish(archive, progress, len(items), started)
    except BaseException:
        archive.zip.close()
        archive.stream.close()
        raise
