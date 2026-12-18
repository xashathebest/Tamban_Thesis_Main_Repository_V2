"""One short-lived, capability-bound upload extension. No video or tracker state."""
from copy import deepcopy
from hashlib import sha256
import json
import os
import secrets
from time import monotonic, perf_counter

import numpy as np

from src.inference.inspection_timing import timed
from src.inference.preprocessing import CropBounds

PROTOCOL = "exclusive_core_v2"


def photo_key(analyzer, frame, frame_id, backend, scope):
    # Cache identity is optional. Missing configuration forces a fresh run.
    try:
        return _photo_key(analyzer, frame, frame_id, backend, scope)
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _photo_key(analyzer, frame, frame_id, backend, scope):
    """Only immutable, checkpoint-identified full-frame uploads can be extended."""
    m1, m2 = analyzer.detector, analyzer.quality_model
    if (not scope or backend != "mobilesam_experimental" or analyzer.development_feature_config.enabled
            or getattr(m2, "quality_inference_mode", None) != "full_frame"
            or not all(getattr(model, "checkpoint_sha256_full", None) for model in (m1, m2))
            or os.getenv("FISH_REVIEWED_FEATURES_PATH") or os.getenv("FISH_ANATOMICAL_EVIDENCE_PATH")):
        return None
    from pathlib import Path
    from src.inference.mobilesam_backend import MobileSamSettings
    head_config = Path(__file__).resolve().parents[2] / "configs" / "head_integrity.yaml"
    from src.inference.supporting_feature_fusion import NORMALIZED_IMPLEMENTATION_SHA256, SCOPED_SIZE_SHA256
    fields = ("active_model_id", "checkpoint_sha256_full", "confidence_threshold", "iou_threshold",
              "image_size", "max_detections", "rejection_threshold", "device", "fp16", "roi_padding",
              "debug_raw_output", "quality_inference_mode", "class_names", "tracker_config", "compute", "_frame_quality_config")
    models = [(id(model.model), id(getattr(model, "adapter", None)), [repr(getattr(model,k,None)) for k in fields])
              for model in (m1, m2)]
    engine = m2._grading_engine
    config = (PROTOCOL, NORMALIZED_IMPLEMENTATION_SHA256, SCOPED_SIZE_SHA256, frame_id, frame.shape,
              frame.dtype.str, sha256(memoryview(frame)).hexdigest(), backend, scope, analyzer.roi_padding,
              models, sha256(head_config.read_bytes()).hexdigest(), repr(MobileSamSettings.from_environment()), engine.configuration_snapshot(),
              repr(engine.supporting_fusion_config), repr(m2._physical_calibration), repr(m2._fish_geometry_config),
              os.getenv("FISH_MODEL2_CROP_RETRY"), os.getenv("TAMBAN_SUPPORTING_MODE"))
    return sha256(json.dumps(config, default=str, sort_keys=True).encode()).hexdigest()


def mask_digest(context):
    digest = sha256()
    provider = context._experimental
    if provider is None or not provider.is_current():
        return None
    for parent in provider.parents:
        mask = provider.candidates.get(parent.track_id, {}).get("mask")
        if mask is None:
            return None
        digest.update(str((parent.track_id, parent.bbox, mask.shape, mask.dtype.str)).encode())
        digest.update(memoryview(np.ascontiguousarray(mask)))
    return digest.hexdigest()


class PhotoExtension:
    """Accessed under the same processing lock as model inference."""
    def __init__(self):
        self.entry = None

    def save(self, key, context, detections, results):
        self.entry = None
        if (not key or not results or len(detections) > 12
                or context._frame.nbytes + context._frame.shape[0]*context._frame.shape[1]*len(detections)*3 > 192*1024**2):
            return None
        masks = mask_digest(context)
        if not masks:
            return None
        token = secrets.token_urlsafe(32)
        self.entry = (monotonic(), token, key, masks, context, tuple(detections), deepcopy(results))
        return token

    def take(self, token, key):
        if self.entry is None:
            return None
        created, expected, original, masks, context, detections, results = self.entry
        if monotonic()-created > 300:
            self.entry = None
            return None
        if not token or not token.isascii() or not secrets.compare_digest(expected, token):
            return None
        self.entry = None
        if not key or key != original or masks != mask_digest(context):
            return None
        return context, list(detections), results


def deferred_surface(frame, mask, whole):
    """Compute the same optional measurements for Full and Complete ZIP."""
    import cv2
    from src.inference.whole_fish_normalization import normalize_whole_fish
    from src.features.texture import TextureSettings, extract_texture_features
    x, y, w, h = cv2.boundingRect(mask.view(np.uint8))
    if not w or int(np.count_nonzero(mask)) != whole.get("sample_pixel_count"):
        raise ValueError("exclusive_sample_count_mismatch")
    local = np.pad(mask[y:y+h, x:x+w], 2)
    rgb = np.pad(frame[y:y+h, x:x+w, ::-1], ((2, 2), (2, 2), (0, 0)))
    extra = {}
    try:
        values = timed("research_native_texture")(extract_texture_features)(rgb, local, TextureSettings())
        extra["native_texture"] = {k: float(v) for k, v in values.items()
                                   if isinstance(v, (int, float, np.number)) and np.isfinite(v)}
    except Exception as exc:
        extra["native_texture_error"] = type(exc).__name__
    try:
        normalized, _ = timed("research_normalized_crack")(normalize_whole_fish)(
            rgb, local, whole["features"], families={"crack"})
        extra["normalized_crack"] = normalized["crack"]
    except Exception as exc:
        extra["normalized_crack_error"] = type(exc).__name__
    return extra


@timed("post_inspection_research")
def extend_measurements(analysis, frame, context, parent_id, crop_bounds):
    """Compute optional products only. Never call a model, policy or learning store."""
    from src.inference.body_feature_measurements import measure_body_window
    from src.inference.body_visualization import publish_body_visualizations
    from src.inference.whole_fish_measurements import publish_whole_fish_visualizations
    started = perf_counter()
    research = analysis["post_inspection_research"] = {"origin": "full_evidence", "used_for_grading": False}
    bounds = CropBounds(0, 0, frame.shape[1], frame.shape[0])
    whole = analysis.get("whole_fish_feature_measurements") or {}
    meta = whole.get("mask_metadata") or {}
    if not context.is_for_frame(frame) or meta.get("parent_track_id") != parent_id or meta.get("frame_id") != context.frame_id:
        research["unavailable"] = "source_mismatch_or_missing_measurements"
        return
    mask, _ = context.whole_fish_feature_mask(parent_id, bounds)
    if mask is not None and whole.get("sample_pixel_count") and meta.get("feature_pixels_reliable") and not meta.get("feature_mask_blockers"):
        try:
            analysis.update(publish_whole_fish_visualizations(whole, bounds, context.frame_id, parent_id,
                                                              image_bgr=frame, fish_mask=mask))
            research.update(deferred_surface(frame, mask, whole))
        except Exception as exc:
            research["whole_error"] = type(exc).__name__
    if crop_bounds is not None:
        try:
            body_mask, _ = context.experimental_body_mask(parent_id, crop_bounds)
            body = analysis.get("body_feature_measurements") or {}
            crop = frame[crop_bounds.y1:crop_bounds.y2, crop_bounds.x1:crop_bounds.x2]
            if not body.get("features"):
                body = measure_body_window(crop, body_mask, body.get("mask_metadata") or {})
                research["supplementary_body"] = body
            analysis.update(publish_body_visualizations(body, crop_bounds, context.frame_id, parent_id,
                                                         image_bgr=crop, body_mask=body_mask))
        except Exception as exc:
            research["body_error"] = type(exc).__name__
    research["elapsed_ms"] = round((perf_counter()-started)*1000, 3)
