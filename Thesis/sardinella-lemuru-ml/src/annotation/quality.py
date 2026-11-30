"""Conservative review triage; scores are engineering heuristics, not accuracy."""
import cv2
import numpy as np

from src.annotation.masks import segmentation_to_mask


def polygons_from_mask(mask):
    """Exact external contours. Never fill holes or bridge disconnected objects."""
    binary = (mask != 0).astype(np.uint8)
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None or any(row[3] >= 0 for row in hierarchy[0]):
        raise ValueError("Mask has holes or is empty; refine before polygon annotation.")
    rings = [c.reshape(-1, 2).ravel().tolist() for c in contours if len(c) >= 3]
    restored = np.zeros_like(binary)
    for ring in rings:
        cv2.fillPoly(restored, [np.array(ring, np.int32).reshape(-1, 2)], 1)
    if not rings or not np.array_equal(binary, restored):
        raise ValueError("Mask has tiny disconnected regions that polygons cannot retain.")
    return rings


def assess(document, medium=.45, high=.8):
    if not 0 <= medium < high <= 1:
        raise ValueError("Confidence thresholds must satisfy 0 <= medium < high <= 1.")
    annotations = [a for a in document.get('annotations', []) if a.get('status') != 'rejected']
    reasons, scores = [], []
    for ann in annotations:
        flags = list(ann.get('flags', []))
        score = float(ann.get('confidence') if ann.get('confidence') is not None else .5)
        try:
            mask = segmentation_to_mask(ann.get('segmentation'), document['height'], document['width'])
            x, y, w, h = cv2.boundingRect(mask)
            if np.count_nonzero(mask) / max(1, w*h) >= .995:
                flags.append('rectangular_mask_requires_regeneration')
            if cv2.connectedComponents(mask)[0] > 2:
                flags.append('disconnected_mask')
            if x == 0 or y == 0 or x+w >= document['width'] or y+h >= document['height']:
                flags.append('frame_boundary')
        except (ValueError, TypeError):
            flags.append('missing_segmentation')
        if flags:
            score = min(score, .65) * max(.2, 1 - .12 * len(flags))
        if any(any(word in flag for word in ('missing', 'undetected', 'duplicate', 'rectangular', 'ownership')) for flag in flags):
            score = min(score, .35)
        scores.append(score)
        reasons.extend(flags)
    errors = (document.get('automation') or {}).get('errors', [])
    if errors:
        reasons.extend(errors)
    score = min(scores, default=0.)
    if errors:
        score = min(score, .35)
    return {'score': round(score, 4), 'level': 'high' if score >= high else 'medium' if score >= medium else 'low',
            'reasons': list(dict.fromkeys(reasons)), 'thresholds': {'medium': medium, 'high': high},
            'calibrated': False, 'meaning': 'Review priority, not a calibrated probability or approval.'}
