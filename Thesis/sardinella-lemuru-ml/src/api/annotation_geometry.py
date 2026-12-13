"""Original-pixel segmentation geometry; no boxes converted into fake masks."""
from __future__ import annotations

import math


def _simple_ring(ring):
    """Reject crossing/touching nonadjacent edges using spatial bins."""
    points = ring[:-1] if ring[0] == ring[-1] else ring
    count = len(points)
    if count < 3:
        return False
    bins, edges = {}, []
    checks = 0
    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for i, a in enumerate(points):
        b = points[(i+1) % count]
        if a == b:
            return False
        keys = [(x,y) for x in range(int(min(a[0],b[0])//64),int(max(a[0],b[0])//64)+1)
                for y in range(int(min(a[1],b[1])//64),int(max(a[1],b[1])//64)+1)]
        candidates = {j for key in keys for j in bins.get(key, ())}
        for j in candidates:
            if j == i-1 or (j == 0 and i == count-1):
                continue
            checks += 1
            if checks > 2000000:
                raise ValueError("Mask boundary is too complex; simplify its vertices")
            c, d = edges[j]
            if (max(min(a[0],b[0]),min(c[0],d[0])) > min(max(a[0],b[0]),max(c[0],d[0])) or
                max(min(a[1],b[1]),min(c[1],d[1])) > min(max(a[1],b[1]),max(c[1],d[1]))):
                continue
            if cross(a,b,c)*cross(a,b,d) <= 0 and cross(c,d,a)*cross(c,d,b) <= 0:
                return False
        edges.append((a,b))
        for key in keys:
            bins.setdefault(key, []).append(i)
    return True


def validate_segmentation(value, width, height):
    if not isinstance(value, dict) or set(value) - {"polygons", "holes"}:
        raise ValueError("Mask must contain polygons and optional holes")
    rings = value.get("polygons", [])
    holes = value.get("holes", [])
    if not isinstance(rings, list) or not isinstance(holes, list) or len(rings) + len(holes) > 128:
        raise ValueError("Invalid mask contour array")
    if not rings:
        raise ValueError("Mask needs at least one polygon")
    if sum(len(r) if isinstance(r, list) else 100001 for r in rings + holes) > 20000:
        raise ValueError("Mask exceeds 20,000 vertices")
    for ring in rings + holes:
        if not isinstance(ring, list) or len(ring) < 3:
            raise ValueError("Polygon needs at least three vertices")
        for p in ring:
            if (not isinstance(p, list) or len(p) != 2 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in p) or
                not 0 <= p[0] <= width or not 0 <= p[1] <= height):
                raise ValueError("Mask vertices must be finite original-image coordinates within bounds")
        area = abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring, ring[1:]+ring[:1]))) / 2
        if area < .5:
            raise ValueError("Polygon area must be at least 0.5 pixel")
        if not _simple_ring(ring):
            raise ValueError("Polygon boundary crosses or touches itself; correct its vertices")
    return value


def mask_bbox(value):
    points = [p for ring in value["polygons"] for p in ring]
    return [min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points)]


def edit_mask(width, height, value, operation, points=(), radius=8, other=None):
    """Raster operations use native pixels; return explicit contours and holes."""
    import cv2
    import numpy as np
    if type(width) is not int or type(height) is not int or not 1 <= width <= 4096 or not 1 <= height <= 4096:
        raise ValueError("Invalid image dimensions")
    if operation not in {"brush", "erase", "split", "merge"}:
        raise ValueError("Unknown mask operation")
    if type(radius) not in (int, float) or not math.isfinite(radius) or not 1 <= radius <= 200:
        raise ValueError("Brush radius must be 1–200 image pixels")
    if not isinstance(points, (list, tuple)) or len(points) > 4096:
        raise ValueError("Invalid stroke")
    for p in points:
        if not isinstance(p, list) or len(p) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) for v in p):
            raise ValueError("Invalid stroke point")
        if not 0 <= p[0] <= width or not 0 <= p[1] <= height:
            raise ValueError("Stroke outside image")
    def raster(seg):
        mask = np.zeros((height, width), np.uint8)
        if seg:
            validate_segmentation(seg, width, height)
            # One even-odd fill preserves holes and islands across repeated edits.
            cv2.fillPoly(mask, [np.rint(r).astype(np.int32) for r in seg["polygons"]+seg.get("holes",[])], 255)
        return mask
    mask = raster(value)
    if operation == "merge":
        mask |= raster(other)
    else:
        if not points or (operation == "split" and len(points) < 2):
            raise ValueError("Draw a stroke first")
        color = 255 if operation == "brush" else 0
        thickness = max(1, round(radius*2)) if operation != "split" else 2
        if len(points) == 1:
            cv2.circle(mask, tuple(round(v) for v in points[0]), round(radius), color, -1)
        else:
            cv2.polylines(mask, [np.rint(points).astype(np.int32)], False, color, thickness)
    contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    polygons, holes = [], []
    if tree is not None:
        for i, contour in enumerate(contours):
            ring = cv2.approxPolyDP(contour, .35, True).reshape(-1, 2).tolist()
            if len(ring) < 3 or abs(cv2.contourArea(contour)) < .5:
                continue
            (polygons if tree[0][i][3] == -1 else holes).append(ring)
    if not polygons:
        raise ValueError("Operation would erase the entire mask; reject the annotation explicitly instead")
    return validate_segmentation({"polygons": polygons, "holes": holes}, width, height)
