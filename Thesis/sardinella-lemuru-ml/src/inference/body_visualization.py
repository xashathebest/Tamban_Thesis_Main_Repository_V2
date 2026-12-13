"""Publish native feature locations with explicit source/frame ownership.

Only presentation coordinates change. Measurements and grading stay intact.
"""
from copy import deepcopy


def publish_body_visualizations(body, bounds, frame_id, parent_id, *, image_bgr=None, body_mask=None):
    metadata = body.get('mask_metadata') or {}
    if (metadata.get('parent_track_id') != parent_id or metadata.get('stale_source_frame')
            or metadata.get('feature_mask_blockers') or metadata.get('context_reliability_reasons')
            or metadata.get('body_window_complete') is not True or metadata.get('body_window_clipped') is not False
            or not metadata.get('feature_pixels_reliable') or metadata.get('native_pixels_modified') is not False
            or frame_id is None or (metadata.get('frame_id') is not None and metadata['frame_id'] != frame_id)):
        return {}
    shared = {'frame_id': frame_id, 'parent_track_id': parent_id,
        'crop_bounds': [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
        'coordinate_space': 'original_frame', 'scope': 'assigned_body_observation_window',
        'feature_pixels_reliable': True, 'ownership_manually_verified': False}
    shape = metadata.get('native_frame_shape')
    if isinstance(shape, (list, tuple)) and len(shape) == 2:
        shared.update(frame_height_px=shape[0], frame_width_px=shape[1])
    output = {}
    for key, destination in [('native_surface_evidence', 'body_surface_damage'),
                              ('body_window_visualization', 'body_window_overlay'),
                              ('body_geometry_visualization', 'body_geometry_overlay')]:
        original = body.get(key)
        if not original: continue
        record = deepcopy(original)
        offset = record.pop('offset_to_crop', [0, 0])
        dx, dy = offset[0]+bounds.x1, offset[1]+bounds.y1
        def points(values): return [[x+dx, y+dy] for x, y in values]
        for name in ('centerline', 'width_axis'):
            if name in record: record[name] = points(record[name])
        if 'contours' in record: record['contours'] = [points(p) for p in record['contours']]
        for location in record.get('locations', []):
            location['x'] += dx; location['y'] += dy
            for name in ('endpoints', 'skeleton_points'):
                if name in location: location[name] = points(location[name])
            if 'contours' in location: location['contours'] = [points(p) for p in location['contours']]
            if 'support_runs' in location:
                location['support_runs'] = [[y+dy, left+dx, right+dx] for y, left, right in location['support_runs']]
        record.update(shared)
        output[destination] = record
    if (image_bgr is not None and body_mask is not None
            and (body.get('features') or {}).get('color', {}).get('measurement_reliable') is True):
        from src.inference.feature_pixels import body_pixel_evidence
        pixels = body_pixel_evidence(image_bgr, body_mask, bounds)
        if pixels:
            # A contour vertex budget must not silently remove a valid sample
            # region or fill a hole. Raster support is authoritative for display.
            output.setdefault('body_window_overlay', dict(shared)).update(pixels)
    return output
