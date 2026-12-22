"""Empirical bitwise equality against the reconstructed geometry modules."""
from pathlib import Path
import sys, tempfile, json, importlib.util
import os
os.environ["FISH_EXPERIMENTAL_BATCH_OPTIONS"] = "transects"
from time import perf_counter
import cv2
import numpy as np
sys.path.insert(0,str(Path.cwd()))
from baseline_modules import restore
from src.inference import mathematical_head_geometry as head, body_size_geometry as body

def original(folder, name):
    spec=importlib.util.spec_from_file_location("reference_"+name, folder/"src/inference"/(name+".py"))
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    return module

def bench(name, func, args, samples):
    start=perf_counter()
    value=func(*args)
    samples[name].append(1000*(perf_counter()-start))
    return value

rng=np.random.default_rng(2212)
samples={key:[] for key in ("head_old","head_new","body_old","body_new")}
with tempfile.TemporaryDirectory() as tmp:
    folder = restore(Path(tmp))
    before_head=original(folder,"mathematical_head_geometry")
    before_body=original(folder,"body_size_geometry")
    for i in range(120):
        h,w=map(int,rng.integers(88,385,2))
        mask=np.zeros((h,w),np.uint8)
        center=(w//2,h//2)
        axes=(int(.42*w),int(.16*h))
        degree=float(rng.uniform(-180,180))
        cv2.ellipse(mask,center,axes,degree,0,360,1,-1)
        if i%4==0:
            mask[h//2-1:h//2+2,w//2-1:w//2+2]=0
        if i%5==0:
            mask[:,:w//3]=0
        if i%6==0:
            mask[:4,:4]=1
        pair=[("old",before_head,before_body),("new",head,body)]
        if i%2:
            pair.reverse()
        theta=np.deg2rad(degree)
        path=np.array(center)+np.linspace(-.65,.65,101)[:,None]*axes[0]*[np.cos(theta),np.sin(theta)]
        profile={"principal_axis_ratio":3.,"profile_residual_width_ratio":.02,"longitudinal_gap_pixels":0}
        outcomes=[]
        for key,mhead,mbody in pair:
            visual={}
            head_result=bench("head_"+key,mhead.measure_mathematical_head_geometry,(mask,),samples)
            body_result=bench("body_"+key,mbody.native_body_geometry,(mask,profile,path,visual),samples)
            outcomes.append((head_result,body_result,visual))
        assert outcomes[0]==outcomes[1], i
data={"equal_masks":120,"unit":"ms","summary":{key:dict(zip(("median","p90","max"),np.percentile(times,[50,90,100]))) for key,times in samples.items()}}
Path(__file__).with_name("geometry.json").write_text(json.dumps(data,indent=2))
print(data)
