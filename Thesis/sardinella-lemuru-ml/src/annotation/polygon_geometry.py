"""Raster-equivalent instance polygons, including holes and touching contours.

COCO unions its polygon rings, so a hole cannot be emitted as an interior ring.
We split through holes into contour pieces belonging to the SAME annotation.
No bounding rectangle or convex hull is used as foreground geometry.
"""
import cv2
import numpy as np


def _simple_cycles(points):
    """Separate loops that touch at a pixel without inventing connecting edges."""
    pending = [points]
    while pending:
        ring = pending.pop()
        seen = {}
        for index, point in enumerate(ring):
            key = tuple(point)
            if key in seen:
                first = seen[key]
                pending.extend([ring[first:index], np.concatenate((ring[:first], ring[index:]))])
                break
            seen[key] = index
        else:
            if len(ring) >= 3 and cv2.contourArea(ring.astype(np.float32)) > 0:
                yield ring


def mask_polygons(mask):
    """Return simple pixel-coordinate polygons with an exact raster round trip.

One-pixel-wide filaments cannot form positive-area center-coordinate polygons;
those cases raise explicitly so callers can retain the original as a diagnostic.
"""
    binary = (np.asarray(mask) != 0).astype(np.uint8)
    if binary.ndim != 2 or not binary.any():
        raise ValueError('An actual nonempty two-dimensional mask is required.')
    x, y, width, height = cv2.boundingRect(binary)
    pending = [(binary[y:y+height, x:x+width], x, y)]
    rings = []
    while pending:
        crop, dx, dy = pending.pop()
        contours, hierarchy = cv2.findContours(crop, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy is None:
            continue
        holes = [c for c, h in zip(contours, hierarchy[0]) if h[3] >= 0]
        if holes:
            _, hy, _, hh = cv2.boundingRect(holes[0])
            cut = min(crop.shape[0]-1, max(1, hy + hh//2))
            pending.extend([(crop[:cut], dx, dy), (crop[cut:], dx, dy+cut)])
            continue
        for contour in contours:
            points = contour.reshape(-1, 2) + [dx, dy]
            rings.extend(ring.reshape(-1).tolist() for ring in _simple_cycles(points))
    restored = np.zeros_like(binary)
    for ring in rings:
        cv2.fillPoly(restored, [np.asarray(ring, dtype=np.int32).reshape(-1, 2)], 1)
    if not rings or not np.array_equal(restored, binary):
        raise ValueError('Mask contains isolated pixels or thin filaments that cannot form exact polygon regions; refine the mask.')
    return rings
