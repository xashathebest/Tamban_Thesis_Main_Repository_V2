"""Frame-matched drawing only. Never infer, move masks, or adjust grades."""
import cv2
import numpy as np


def matched(record, frame_id, parent_id):
    return (frame_id is not None and parent_id is not None and isinstance(record, dict) and record.get('frame_id') == frame_id
        and str(record.get('parent_track_id')) == str(parent_id)
        and record.get('coordinate_space') == 'original_frame' and record.get('feature_pixels_reliable') is True)


def _points(value, shape, minimum=2):
    try: points = np.asarray(value, dtype=np.float64)
    except (ValueError, TypeError): return None
    if (points.ndim != 2 or points.shape[1] != 2 or len(points) < minimum or len(points) > 4096
        or not np.isfinite(points).all() or (points < 0).any()
        or (points[:, 0] >= shape[1]).any() or (points[:, 1] >= shape[0]).any()): return None
    return np.rint(points).astype(np.int32)


def _support(record, shape):
    mask = np.zeros(shape[:2], np.uint8)
    runs = record.get('support_runs')
    if runs is not None:
        if not isinstance(runs, list) or len(runs) > 262144:
            return None
        for run in runs:
            if (not isinstance(run, (list, tuple)) or len(run) != 3
                    or any(isinstance(v, bool) or not isinstance(v, int) for v in run)):
                return None
            y, left, right = run
            if not (0 <= y < shape[0] and 0 <= left < right <= shape[1]):
                return None
            mask[y, left:right] = 255
        return mask
    contours = [_points(p, shape, 3) for p in record.get('contours', [])]
    if not contours or any(p is None for p in contours):
        return None
    cv2.fillPoly(mask, contours, 255)
    return mask


def draw_current_features(source, target, analysis, frame_id, parent_id, display):
    """Return use flags; stale observations are never projected onto new fish."""
    used = {'brightness': False, 'measurements': False, 'cracks': False, 'texture': False}
    if source.shape != target.shape: return used
    primary = 'whole_fish_feature_measurements' in analysis
    window = analysis.get('whole_fish_mask_overlay' if primary else 'body_window_overlay') or {}
    body_support = _support(window, source.shape) if matched(window, frame_id, parent_id) else None
    whole = (analysis.get('segmentation') or {}).get('mask_overlay') or {}
    whole_matches = (whole.get('frame_id') == frame_id and frame_id is not None
        and str(whole.get('parent_track_id')) == str(parent_id) and parent_id is not None
        and whole.get('coordinate_space') == 'original_frame' and whole.get('visual_pixels_exclusive') is True
        and whole.get('display_only') is True and whole.get('scope') == 'whole_fish_sam_visual_context'
        and whole.get('frame_width_px') == source.shape[1] and whole.get('frame_height_px') == source.shape[0])
    whole_support = _support(whole, source.shape) if whole_matches else None
    feature_support = body_support if primary else whole_support
    if display.get('fish_brightness') and feature_support is not None:
        selected = feature_support > 0
        target[selected] = (.88*target[selected]+.12*np.array((180, 214, 39))).astype(np.uint8)
        used['brightness'] = True
    if display.get('fish_texture') and whole_support is not None:
        edge = whole_support-cv2.erode(whole_support, np.ones((3, 3), np.uint8))
        target[edge > 0] = (255, 160, 196)
        used['texture'] = True
    geometry = analysis.get('whole_fish_geometry_overlay' if primary else 'body_geometry_overlay') or {}
    if display.get('fish_measurements') and matched(geometry, frame_id, parent_id):
        center = _points(geometry.get('centerline'), source.shape)
        width = _points(geometry.get('width_axis'), source.shape)
        support = whole_support if whole_support is not None else body_support
        if center is not None and width is not None and support is not None:
            drawing = target.copy()
            for points, color in ((center, (255, 232, 57)), (width, (108, 224, 255))):
                cv2.polylines(drawing, [points], False, color, 1)
                for point in (points[0], points[-1]):
                    cv2.circle(drawing, tuple(point), 2, color, -1)
            target[support > 0] = drawing[support > 0]
            used['measurements'] = True
    surface = analysis.get('whole_fish_surface_damage' if primary else 'body_surface_damage') or {}
    if display.get('damage_overlays') and matched(surface, frame_id, parent_id):
        # A current, empty result also supersedes a different legacy producer.
        used['cracks'] = True
        for location in surface.get('locations', []):
            mask = _support(location, source.shape)
            if mask is None or body_support is None: continue
            selected = (mask > 0) & (body_support > 0)
            if whole_support is not None: selected &= whole_support > 0
            border = selected & ~cv2.erode(selected.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
            validated = (surface.get('validation_status') == 'validated' and surface.get('mask_validated_for_cracks') is True
                and bool(surface.get('validation_provenance')) and location.get('validation_status') not in {'unvalidated', 'suspected', 'rejected'})
            rejected = location.get('validation_status') == 'rejected' and bool(location.get('validation_provenance'))
            color = (148, 163, 184) if rejected else (54, 27, 229) if validated else (143, 127, 255)
            if not validated:
                yy, xx = np.indices(border.shape)
                border &= ((xx+yy)//3)%2 == 0
            target[border] = (.15*target[border]+.85*np.array(color)).astype(np.uint8)
    return used
