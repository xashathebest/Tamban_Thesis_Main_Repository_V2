"""Exact native-pixel first-exit sampling for head transects."""
import numpy as np


def first_exit_radii(mask, origins, normals, radii):
    """Return last supported radii in both directions, stopping at the first hole.

    Preserve the existing radius grid and nearest-even rounding. March in small
    blocks to bound temporary memory and avoid walking past resolved edges.
    """
    count = len(origins)
    result = np.full(2 * count, radii[-1], dtype=np.float64)
    centers = np.repeat(origins, 2, axis=0)
    directions = np.stack((-normals, normals), axis=1).reshape(-1, 2)
    active = np.arange(2 * count)
    height, width = mask.shape
    for base in range(0, len(radii), 64):
        if not active.size:
            break
        offsets = radii[None, base:base+64]
        points = centers[active]
        vectors = directions[active]
        x = np.rint(points[:, 0:1] + offsets * vectors[:, 0:1]).astype(np.intp)
        y = np.rint(points[:, 1:2] + offsets * vectors[:, 1:2]).astype(np.intp)
        inside = (x >= 0) & (x < width) & (y >= 0) & (y < height)
        inside[inside] = mask[y[inside], x[inside]] > 0
        outside = ~inside
        ended = outside.any(axis=1)
        indices = base + outside.argmax(axis=1)[ended]
        result[active[ended]] = radii[np.maximum(0, indices-1)]
        active = active[~ended]
    return result.reshape(count, 2)
