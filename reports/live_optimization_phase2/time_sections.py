from pathlib import Path
import csv, time, sys
import numpy as np
sys.path.insert(0,str(Path.cwd()))
from src.features.fish_surface import _two_sided
def original(gray, reference_mask, skeleton, offset, *, left, top):
    local_y, local_x = np.where(skeleton)
    xs, ys = local_x + left, local_y + top
    center = gray[ys, xs].astype(float)
    best = np.full(len(xs), -255.)
    for dx, dy in ((1., 0.), (0., 1.), (.707, .707), (.707, -.707)):
        ax, ay = np.rint(xs + dx * offset).astype(int), np.rint(ys + dy * offset).astype(int)
        bx, by = np.rint(xs - dx * offset).astype(int), np.rint(ys - dy * offset).astype(int)
        valid = (ax >= 0) & (bx >= 0) & (ay >= 0) & (by >= 0) & (ax < gray.shape[1]) & (bx < gray.shape[1]) & (ay < gray.shape[0]) & (by < gray.shape[0])
        ids = np.flatnonzero(valid)
        ids = ids[reference_mask[ay[ids], ax[ids]] & reference_mask[by[ids], bx[ids]]]
        best[ids] = np.maximum(best[ids], np.minimum(gray[ay[ids], ax[ids]], gray[by[ids], bx[ids]]).astype(float) - center[ids])
    valid = best > -255
    values = (float(np.mean(best >= 10)) if len(best) else 0., float(np.median(best[valid])) if valid.any() else 0.)
    supported = np.zeros_like(skeleton)
    supported[local_y, local_x] = best >= 10
    return (*values, supported)



if __name__=='__main__':
    rng=np.random.default_rng(11)
    with Path(__file__).with_name('sections.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['length','offset','n','old_ms','new_ms','equal'])
        for length in [0,5,25,200]:
            for offset in [1,1.5,4,9]:
                shape=(35,35)
                args=[(rng.integers(0,256,shape,dtype=np.uint8),rng.random(shape)>.1,rng.random(shape)<length/1225,offset) for _ in range(200)]
                start=time.perf_counter()
                old=[original(*a,left=0,top=0) for a in args]
                mid=time.perf_counter()
                new=[_two_sided(*a,left=0,top=0) for a in args]
                end=time.perf_counter()
                assert all(a[:2]==b[:2] and np.array_equal(a[2],b[2]) for a,b in zip(old,new))
                w.writerow([length,offset,len(args),(mid-start)*1e3,(end-mid)*1e3,True])
