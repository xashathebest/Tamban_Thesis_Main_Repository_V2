"""Native scale inference views. A rotation never replaces the source image or mask."""
from dataclasses import replace
from functools import lru_cache
import os
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np


def normalize_crop(crop, mask, origin):
    moments = cv2.moments(mask.astype(np.uint8), binaryImage=True)
    angle = .5 * np.degrees(np.arctan2(2 * moments["mu11"], moments["mu20"] - moments["mu02"]))
    height, width = crop.shape[:2]
    transform = cv2.getRotationMatrix2D(((width-1)/2, (height-1)/2), float(angle), 1.)
    size = np.ceil(np.abs(transform[:, :2]) @ [width, height] - 1e-8).astype(int)
    transform[:, 2] += (size - [width, height]) / 2
    inverse = cv2.invertAffineTransform(transform)
    inverse[:, 2] += origin
    view = cv2.warpAffine(crop, transform, tuple(size), flags=cv2.INTER_NEAREST, borderValue=(127,)*3)
    owned = cv2.warpAffine(mask.astype(np.uint8), transform, tuple(size), flags=cv2.INTER_NEAREST)
    return view, owned.astype(bool), inverse, float(angle)


def native_part(part, inverse, bounds):
    x1, y1, x2, y2 = part.bbox
    corners = [[x1,y1], [x1,y2], [x2,y1], [x2,y2]]

    def project(points):
        return np.asarray(points) @ inverse[:, :2].T + inverse[:, 2]

    # OpenCV uses integer pixel centers. Detector xyxy boxes bound pixel
    # edges, while the raster-derived contour points use the center grid.
    # Round away only floating point error at exact quarter turns.
    quad = np.round(project(np.asarray(corners) - .5) + .5, 10)
    polygon = np.round(project(part.mask), 10) if part.mask else None
    points = quad if polygon is None else np.vstack([quad, polygon])
    if (not np.isfinite(points).all() or (points.min(0) < bounds[:2]).any()
            or (points.max(0) > bounds[2:]).any()):
        return None
    return replace(part, bbox=tuple(map(float, [*quad.min(0), *quad.max(0)])),
                   mask=tuple(map(tuple, polygon.tolist())) if polygon is not None else None)


@lru_cache(maxsize=1)
def _load(path, modified, length):
    from src.inference.anatomy_segmenter import AnatomySegmenter
    return AnatomySegmenter(path)


def shadow_review(crop, owned, inverse, verifier=None):
    """Observe both terminal quarters, even when orientation is ambiguous."""
    path = os.getenv("FISH_ANATOMY_SHADOW_CHECKPOINT")
    record = dict(status="disabled", used_for_grading=False, missing_detection_proves_absence=False)
    if not path and verifier is None:
        return record
    start = perf_counter()
    try:
        if verifier is None:
            info = Path(path).stat()
            verifier = _load(path, info.st_mtime_ns, info.st_size)
        x, y, w, h = cv2.boundingRect(owned.astype(np.uint8))
        if not w or not h:
            raise ValueError("Empty instance")
        isolated = crop[y:y+h, x:x+w].copy()
        local = owned[y:y+h, x:x+w]
        isolated[~local] = 127
        labels = verifier.predict(isolated)
        if labels.shape != local.shape:
            raise ValueError("Anatomy output size mismatch")
        ends = []
        width = max(1, round(w * .25))
        for left in (0, w-width):
            roi = np.s_[:, left:left+width]
            counts = np.bincount(labels[roi][local[roi]], minlength=4)
            center = inverse @ [x+left+(width-1)/2, y+(h-1)/2, 1]
            ends.append(dict(center_xy=center.tolist(), owned_pixels=int(counts.sum()),
                             head_pixels=int(counts[1]), body_pixels=int(counts[2]), tail_pixels=int(counts[3])))
        record.update(status="measured", ends=ends, coordinate_space="original_frame",
                      scope="owned_terminal_quarters", model="anatomy_shadow_v1")
    except Exception as error:
        record.update(status="unavailable", error_type=type(error).__name__)
    record["elapsed_ms"] = (perf_counter()-start)*1000
    return record

