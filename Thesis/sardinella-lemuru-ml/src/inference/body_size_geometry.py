"""Native Body metrology from a smooth, mask-supported anatomical axis.

The projected extrema of a rotated observation rectangle are not anatomical
endpoints. Never bend the centerline toward those corners to keep it inside
the mask: doing so turns endpoint normals into longitudinal measurements.
"""
import cv2
import numpy as np


def native_body_geometry(binary, profile, fitted_centers, visualization=None):
    path = np.asarray(fitted_centers, dtype=np.float64)
    height, width = binary.shape

    def inside(points):
        pixels = np.rint(points).astype(int)
        valid = ((pixels[:, 0] >= 0) & (pixels[:, 0] < width)
                 & (pixels[:, 1] >= 0) & (pixels[:, 1] < height))
        supported = np.zeros(len(points), bool)
        supported[valid] = binary[pixels[valid, 1], pixels[valid, 0]] > 0
        return supported

    supported = inside(path)
    indices = np.flatnonzero(supported)
    raw = {'native_body_pixels': int(binary.sum()), 'body_profile_axis_ratio': profile['principal_axis_ratio'],
        'body_axis_basis': 'exclusive_parent_axis' if profile.get('parent_axis_supported') else 'body_window_pca',
        'body_profile_residual_width_ratio': profile['profile_residual_width_ratio'],
        'axis_method': 'width_weighted_cubic_axis_native_boundary_intersections',
        'width_method': 'local_smooth_axis_normal_native_foreground_rays',
        'projected_corner_samples_excluded': int(len(path)-len(indices))}
    if len(indices) < 3:
        return False, {**raw, 'transect_coverage': 0.}, 'native_body_axis_not_supported'
    internal_gaps = int((~supported[indices[0]:indices[-1]+1]).sum())
    if internal_gaps:
        return False, {**raw, 'centerline_internal_gap_pixels': internal_gaps, 'transect_coverage': 0.}, 'native_body_axis_crosses_missing_pixels'
    path = path[indices[0]:indices[-1]+1].copy()
    # Extend along the smooth local tangent to the native boundary, rather
    # than snapping the axis into skewed ROI corners or segmentation notches.
    tangents = np.gradient(path, axis=0)
    for end, sign in ((0, -1), (-1, 1)):
        direction = tangents[end]/max(np.linalg.norm(tangents[end]), 1e-12)*sign
        radii = np.arange(0, np.hypot(height, width)+1, .5)
        points = path[end]+radii[:, None]*direction
        exits = np.flatnonzero(~inside(points))
        last = max(0, int(exits[0])-1) if len(exits) else len(points)-1
        path[end] = points[last]
    tangents = np.gradient(path, axis=0)
    length = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum()+1.)
    selected = np.unique(np.linspace(0, len(path)-1, min(101, len(path))).astype(int))
    widths, axes = [], []
    radii = np.arange(0, np.hypot(height, width)+1, .5)
    for index in selected:
        norm = np.linalg.norm(tangents[index])
        if norm <= 1e-12 or not inside(path[index:index+1])[0]: continue
        normal = np.array([-tangents[index, 1], tangents[index, 0]])/norm
        spans = []
        for sign in (-1, 1):
            exits = np.flatnonzero(~inside(path[index]+radii[:, None]*normal*sign))
            spans.append(float(radii[max(0, int(exits[0])-1)]) if len(exits) else float(radii[-1]))
        widths.append(sum(spans)+1.)
        axes.append([path[index]-normal*spans[0], path[index]+normal*spans[1]])
    coverage = len(widths)/max(1, len(selected))
    maximum = max(widths) if widths else None
    raw.update(body_region_length_px=length, body_region_max_width_px=maximum,
        body_width_to_length_ratio=maximum/length if maximum else None,
        body_height_to_width_ratio=length/maximum if maximum else None,
        body_region_width_cv=float(np.std(widths)/np.mean(widths)) if widths and np.mean(widths) else None,
        transect_coverage=coverage, centerline_internal_gap_pixels=0)
    anchored = profile.get('parent_axis_supported') is True
    # A verified orientation of the parent provides the missing longitudinal
    # direction in a short/wide Body window. Do not pretend that window is
    # complete anatomy or lower the standalone silhouette orientation gate.
    reliable = (coverage >= .95 and profile['longitudinal_gap_pixels'] == 0
        and (anchored or profile['principal_axis_ratio'] >= 2) and profile['profile_residual_width_ratio'] <= .20
        and maximum is not None and maximum > 0 and length >= 8 and (anchored or length > maximum))
    if visualization is not None and reliable:
        visualization.update(centerline=path[selected].tolist(), width_axis=np.asarray(axes[int(np.argmax(widths))]).tolist(),
            length_px=length, width_px=maximum, width_to_length_ratio=maximum/length,
            height_to_width_ratio=length/maximum, scope='assigned_body_observation_window')
    return bool(reliable), raw, 'native_body_smooth_axis_transects' if reliable else 'body_profile_not_resolved'
