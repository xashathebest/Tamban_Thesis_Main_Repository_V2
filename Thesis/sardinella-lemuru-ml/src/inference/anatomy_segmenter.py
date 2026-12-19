"""Grade-independent part evidence. Never assign quality or infer absence here."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np

CLASSES = ("background", "Head", "Body", "Tail")
SIZE = (384, 224)


def network():
    from torch import nn
    from torchvision.models import efficientnet_v2_s
    # ImageNet transfer at stride 8. Keep only the early blocks for inference.
    encoder = efficientnet_v2_s(weights=None).features[:4]
    decoder = nn.Sequential(
        nn.Conv2d(64, 64, 3, padding=1, bias=False), nn.BatchNorm2d(64), nn.SiLU(),
        nn.Conv2d(64, 48, 3, padding=1, bias=False), nn.BatchNorm2d(48), nn.SiLU(),
        nn.Conv2d(48, len(CLASSES), 1),
    )
    return nn.Sequential(encoder, decoder)


def normalize(images, device):
    import torch
    rgb = torch.from_numpy(np.ascontiguousarray(images[..., ::-1])).to(device).float() / 255
    return ((rgb - rgb.new_tensor([.485, .456, .406])) /
            rgb.new_tensor([.229, .224, .225])).permute(0, 3, 1, 2)


class AnatomySegmenter:
    """Semantic segmentation of the full scene or isolated diagnostic crops."""

    def __init__(self, checkpoint, device="cpu"):
        import torch
        self.device = device
        data = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if tuple(data["classes"]) != CLASSES or data["version"] != 1:
            raise ValueError("Incompatible anatomy model")
        self.model = network()
        self.model.load_state_dict(data["weights"])
        self.model.eval().to(device)

    def predict(self, image):
        import torch
        with torch.inference_mode():
            batch = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)[None]
            logits = self.model(normalize(batch, self.device))
            logits = torch.nn.functional.interpolate(logits, image.shape[:2], mode="bilinear", align_corners=False)
            return logits.argmax(1)[0].byte().cpu().numpy()


def shape_vector(contour):
    """Scale and rotation independent shape of an annotated or predicted endpoint."""
    contour = np.ascontiguousarray(contour, dtype=np.float32).reshape(-1, 1, 2)
    area = cv2.contourArea(contour)
    if area <= 0 or not np.isfinite(contour).all():
        return None
    a, b = cv2.minAreaRect(contour)[1]
    hull = cv2.convexHull(contour)
    perimeter = cv2.arcLength(contour, True)
    if min(a, b, perimeter, cv2.contourArea(hull)) <= 0:
        return None
    return [min(a,b)/max(a,b), area/(a*b), area/cv2.contourArea(hull),
            4*np.pi*area/perimeter**2, cv2.arcLength(hull, True)/perimeter]


@lru_cache(maxsize=1)
def endpoint_model():
    return json.loads((Path(__file__).resolve().parents[2]/"configs/endpoint_shape.json").read_bytes())


@lru_cache(maxsize=1)
def scene_segmenter():
    path = Path(__file__).resolve().parents[4]/"research_audit/11_head_anatomy/anatomy_shadow.pt"
    if hashlib.sha256(path.read_bytes()).hexdigest() != endpoint_model()["segmentation_sha256"]:
        raise ValueError("Anatomy checkpoint identity mismatch")
    return AnatomySegmenter(path)


def scene_labels(context):
    """One forward pass per native frame, using the training scene scale."""
    key = context.frame_key
    if not key or not context.is_current():
        raise ValueError("Stale scene")
    if getattr(context, "_anatomy_key", None) != key:
        small = cv2.resize(context.frame, SIZE, interpolation=cv2.INTER_AREA)
        context._anatomy_map = scene_segmenter().predict(small)
        context._anatomy_key = key
    return context._anatomy_map


def _labels_at(context, ys, xs):
    labels = scene_labels(context)
    height, width = context.frame.shape[:2]
    return labels[ys * labels.shape[0] // height, xs * labels.shape[1] // width]


def verified_body_pixels(context, window, metadata, parts, bounds):
    """Refine the exclusive ROI only for appearance, keeping the original size protocol."""
    if (metadata.get("source") == "reviewed_native_body_mask" or window is None
            or not metadata.get("feature_pixels_reliable") or metadata.get("feature_mask_blockers")
            or not metadata.get("body_window_complete") or metadata.get("body_window_clipped")):
        return window, metadata
    body = [p for p in parts if p.region == "Body"]
    if len(body) != 1 or not body[0].mask or len(body[0].mask) < 3:
        return window, metadata
    try:
        polygon = np.rint(body[0].mask).astype(np.int32)
        region = cv2.fillPoly(np.zeros(window.shape, np.uint8), [polygon], 1).astype(bool)
        region &= window.astype(bool)
        ys, xs = np.nonzero(region)
        if not len(xs):
            return window, metadata
        votes = _labels_at(context, ys + bounds.y1, xs + bounds.x1)
        if np.count_nonzero(votes == 2) <= len(votes) / 2:
            return window, metadata
        # Use native pixels. The low-resolution semantic map verifies the region,
        # never resamples the pixels being measured.
        region.flags.writeable = False
        return region, {**metadata, "body_region_source": "owned_body_polygon_with_semantic_agreement",
                        "semantic_body_fraction": float(np.mean(votes == 2)),
                        "body_region_corroborated": True, "feature_foreground_pixels": len(xs)}
    except (AttributeError, OSError, ValueError, RuntimeError, ImportError, cv2.error) as exc:
        return window, {**metadata, "body_verification_unavailable": type(exc).__name__}


def _landmark_checks(landmarks, head, tips, near, offset, threshold):
    """Check polarity and contact in crop coordinates without a second inference pass."""
    good = [p for p in landmarks if p.confidence >= threshold]
    bodies = [p for p in good if p.region == "Body"]
    tails = [p for p in good if p.region == "Tail"]
    facts = {"opposite_tail": None, "body_contact": None}
    if len(tails) == 1:
        center = np.asarray(tails[0].bbox).reshape(2, 2).mean(axis=0) + offset
        axis = tips[1] - tips[0]
        t = float((center-tips[0]) @ axis / max(1., axis @ axis))
        facts["tail_axis_fraction"] = t
        if t <= .25 or t >= .75:
            facts["opposite_tail"] = int(t > .5) != near
    if len(bodies) == 1 and bodies[0].mask and head.mask:
        # Both contours must touch or intersect. Box proximity alone is not tissue contact.
        a, b = (np.rint(p.mask).astype(np.int32) for p in (head,bodies[0]))
        x,y,w,h = cv2.boundingRect(a)
        if 0 < w <= 32768 and 0 < h <= 32768 and w*h <= 16_777_216:
            region = cv2.fillPoly(np.zeros((h,w),np.uint8), [b-np.int32([x,y])], 1)
            proposal = cv2.fillPoly(np.zeros_like(region), [a-np.int32([x,y])], 1)
            facts["body_contact"] = bool(cv2.countNonZero(cv2.bitwise_and(region,proposal)))
    return facts


def review_head(context, head, report, bounds, threshold, landmarks=()):
    """Challenge a detection with independent scene labels and endpoint shape.

    A challenge can withhold evidence. It cannot by itself prove a severance.
    """
    view = report.get("endpoint_review") or {}
    weak = head.confidence < threshold
    result = dict(detector_confidence=head.confidence, review_low_support=weak,
                  decision="unverified" if weak else "no_independent_conflict",
                  reason="independent_head_evidence_unavailable", used_for_absence=False)
    if not view.get("native_mask_matches") or context is None or bounds is None:
        return result
    # When native verification is active, a failed lookup, empty mask or
    # missing verifier cannot be counted as agreement with the detector.
    result["decision"] = "unverified"
    try:
        native = context.candidates[view["parent_id"]]["mask"]
        offset = np.asarray(bounds[:2])
        left, top, right, bottom = head.bbox
        poly = head.mask or ((left,top),(right,top),(right,bottom),(left,bottom))
        contour = np.asarray(poly) + offset
        x,y,w,h = cv2.boundingRect(np.rint(contour).astype(np.int32))
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x+w > native.shape[1]+1 or y+h > native.shape[0]+1:
            return result
        owned = native[y:y+h, x:x+w].astype(bool)
        roi = cv2.fillPoly(np.zeros(owned.shape, np.uint8), [np.rint(contour-[x,y]).astype(np.int32)], 1)
        ys,xs = np.nonzero(owned & (roi != 0))
        if len(xs) <= roi.sum()/2:
            return {**result, "decision":"unverified", "reason":"insufficient_owned_head_pixels"}
        ys, xs = ys+y, xs+x
        vector = shape_vector(contour) if head.mask else None
        shape = None
        if vector is not None:
            model = endpoint_model()
            z = (np.array(vector) - model["mean"]) / model["scale"]
            shape = "Tail" if z @ model["coef"] + model["intercept"] > 0 else "Head"
        ends = view["ends"]
        tips = np.array([e["xy"] for e in ends])
        axis = tips[1] - tips[0]
        location = float((np.array([xs.mean(),ys.mean()]) - tips[0]) @ axis / max(1., axis @ axis))
        at_end = location <= .25 or location >= .75
        near = int(location > .5)
        other = ends[1-near]
        ratio = (report.get("measurements") or {}).get("head_to_body_size_ratio")
        proportions_ok = ratio is not None and 0 < ratio < 1
        result.update(owned_pixels=len(xs),
                      shape_prediction=shape, head_to_body_ratio=ratio, endpoint_fraction=location,
                      at_endpoint=at_end, opposite_contact=other["frame_contact"],
                      opposite_axis=other["axis"], candidate_axis=ends[near]["axis"],
                      reason="independent_head_evidence_inconclusive")
        # Older box-only checkpoints have no tissue contour. A strong, already
        # associated endpoint box may include Body/background. Their presence
        # inside that rectangle cannot by itself dispute the assignment.
        box_only = not head.mask and not weak and at_end
        if box_only:
            result.update(decision="no_independent_conflict", reason="associated_endpoint_box_no_part_mask")
        labels = _labels_at(context, ys, xs)
        votes = np.bincount(labels, minlength=4)
        result.update(semantic_pixels=dict(zip(CLASSES, votes.tolist())))
        tail_majority = votes[3] > len(labels)/2
        head_supported = votes[1] > max(votes[2], votes[3], votes[0])
        landmarks_check = _landmark_checks(landmarks, head, tips, near, offset, threshold)
        result.update(landmarks_check)
        opposite_tail = landmarks_check["opposite_tail"]
        # A borderline semantic tie may be resolved only with an owned, connected
        # Head polygon, an independently reliable axis and an opposite Tail.
        consistent = (not weak and at_end and proportions_ok and shape == "Head"
                      and opposite_tail is True and landmarks_check["body_contact"] is True
                      and report.get("orientation_reliable") is True and report.get("reliable_ownership") is True
                      and (report.get("mask_eligibility") or {}).get("eligible") is True
                      and not report.get("polarity_conflicts") and not view.get("head_contact")
                      and not view.get("middle_contact") and not (report.get("head_detection_status") or {}).get("foreign_head_intersects"))
        if tail_majority and at_end and (shape == "Tail" or weak):
            result.update(decision="tail_conflict", reason="tail_appearance_at_proposed_head")
        elif head_supported and at_end and proportions_ok:
            result.update(decision="corroborated", reason="semantic_head_at_owned_endpoint")
        elif consistent and votes[1] > max(votes[2],votes[3]) and votes[0] <= len(labels)/2:
            result.update(decision="corroborated", reason="owned_head_contour_and_opposite_tail")
        elif tail_majority and opposite_tail is False:
            result.update(decision="unverified", reason="head_and_tail_same_end_with_tail_appearance")
        elif tail_majority or not box_only:
            result.update(decision="unverified", reason="head_shape_or_position_inconsistent")
        return result
    except (KeyError, IndexError, AttributeError, OSError, ValueError, RuntimeError, ImportError, cv2.error) as exc:
        return {**result, "error": type(exc).__name__}
