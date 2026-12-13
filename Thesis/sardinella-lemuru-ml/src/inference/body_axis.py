"""An unsigned native parent axis can orient a short Body observation window."""
import cv2
import numpy as np


def parent_axis_evidence(mask, parent_id, frame_id):
    if not isinstance(mask, np.ndarray) or mask.ndim != 2 or mask.dtype != bool or int(mask.sum()) < 128:
        return None
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    areas = sorted(stats[1:, cv2.CC_STAT_AREA].tolist(), reverse=True)
    if not areas or sum(areas[1:])/sum(areas) > .02:
        return None
    moments = cv2.moments(mask.astype(np.uint8), binaryImage=True)
    covariance = np.array([[moments['mu20'], moments['mu11']], [moments['mu11'], moments['mu02']]])/moments['m00']
    values, vectors = np.linalg.eigh(covariance)
    ratio = float(np.sqrt(max(values[-1], 0.)/max(values[0], 1e-9)))
    if ratio < 2.:
        return None
    vector = vectors[:, -1]
    if vector[0] < 0 or abs(vector[0]) < 1e-10 and vector[1] < 0:
        vector = -vector
    return {'vector': vector.tolist(), 'principal_axis_ratio': ratio,
        'parent_track_id': parent_id, 'frame_id': frame_id, 'native_pixels_only': True,
        'source': 'exclusive_native_parent_foreground', 'head_tail_polarity_established': False,
        'full_fish_length_established': False}


def supported_body_axis(metadata):
    evidence = metadata.get('body_longitudinal_axis') or {}
    vector = evidence.get('vector')
    if (evidence.get('source') != 'exclusive_native_parent_foreground' or evidence.get('native_pixels_only') is not True
            or evidence.get('parent_track_id') != metadata.get('parent_track_id')
            or evidence.get('frame_id') != metadata.get('frame_id') or evidence.get('frame_id') is None
            or not isinstance(evidence.get('principal_axis_ratio'), (int, float)) or evidence['principal_axis_ratio'] < 2.
            or not isinstance(vector, (list, tuple)) or len(vector) != 2):
        return None
    axis = np.asarray(vector, dtype=np.float64)
    if not np.isfinite(axis).all() or not np.isclose(np.linalg.norm(axis), 1., atol=1e-6):
        return None
    return axis
