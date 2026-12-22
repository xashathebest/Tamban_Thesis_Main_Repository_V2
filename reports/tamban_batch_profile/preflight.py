"""Compare preflight costs and find sparse segments on local clips without retaining pixels."""
import sys, time, json, tempfile, os
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from src.inference.mobilesam_backend import _gpu_free_memory, _cli_gpu_free_memory
import cv2
import numpy as np
out = Path(__file__).resolve().parent
results = []
for i in range(22):
    row = {}
    for probe in ((_gpu_free_memory, _cli_gpu_free_memory) if i%2 else (_cli_gpu_free_memory, _gpu_free_memory)):
        t = time.perf_counter()
        status = probe(0)
        row[probe.__name__] = dict(ms=(time.perf_counter()-t)*1000,**status)
    results.append(row)
(out/'preflight.json').write_text(json.dumps(results,indent=2))
for name in results[0]:
    print(name,np.percentile([r[name]['ms'] for r in results[2:]],[50,90,100]),flush=True)
with tempfile.TemporaryDirectory() as tmp:
    os.environ["FISH_INSPECTION_DB_PATH"]=str(Path(tmp)/"history.sqlite3")
    from src.api import app
    model = app.service.model
    assert model.load()
    scan = {}
    for path in sorted(Path('../../NEW  DATASET/BESTCASE/video').glob('*.mp4')):
        cap = cv2.VideoCapture(str(path))
        data = {}
        for f in np.linspace(0,cap.get(7)-14,22,dtype=int):
            cap.set(1,int(f))
            ok,im = cap.read()
            if ok:
                image = cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA)
                data[int(f)] = len(model._detect(image,model.confidence_threshold))
        cap.release()
        print(path.name, data,flush=True)
        scan[path.name]=data
    (out/'occupancy.json').write_text(json.dumps(scan,indent=2))
    app.event_persistence_dispatcher.shutdown(timeout=10)
    app.live_audit.close()
