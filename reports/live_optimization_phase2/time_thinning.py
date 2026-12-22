from pathlib import Path
import csv, sys, time
import numpy as np
sys.path.insert(0, str(Path.cwd()))
from src.features.fish_surface import _thin as fast

def _thin(mask):
    """Zhang-Suen thinning with a finite bound; retains connected branches."""
    pixels = np.pad(mask.astype(np.uint8), 1)
    for _ in range(min(256, max(mask.shape))):
        changed = False
        for phase in (0, 1):
            p = [pixels[:-2, 1:-1], pixels[:-2, 2:], pixels[1:-1, 2:], pixels[2:, 2:],
                 pixels[2:, 1:-1], pixels[2:, :-2], pixels[1:-1, :-2], pixels[:-2, :-2]]
            neighbors = sum(p)
            transitions = sum((p[i] == 0) & (p[(i + 1) % 8] == 1) for i in range(8))
            first = p[0] * p[2] * (p[4] if phase == 0 else p[6])
            second = (p[2] if phase == 0 else p[0]) * p[4] * p[6]
            remove = (pixels[1:-1, 1:-1] == 1) & (neighbors >= 2) & (neighbors <= 6) & (transitions == 1) & (first == 0) & (second == 0)
            if remove.any():
                pixels[1:-1, 1:-1][remove] = 0
                changed = True
        if not changed:
            return pixels[1:-1, 1:-1].astype(bool), True
    return pixels[1:-1, 1:-1].astype(bool), False



if __name__=="__main__":
    rng=np.random.default_rng(17)
    with Path(__file__).with_name('thinning.csv').open('w', newline='') as f:
        w=csv.writer(f)
        w.writerow(('shape','density','runs','reference_ms','lookup_ms','bit_exact'))
        for shape in [(3,3),(12,7),(60,45),(256,96)]:
            for density in (.1,.5,.9):
                masks=[rng.random(shape)<density for _ in range(150)]
                t=time.perf_counter()
                a=list(map(_thin,masks))
                t1=time.perf_counter()
                b=list(map(fast,masks))
                t2=time.perf_counter()
                assert all(c==d and np.array_equal(x,y) for (x,c),(y,d) in zip(a,b))
                w.writerow([str(shape),density,len(a), (t1-t)*1000,(t2-t1)*1000,True])
