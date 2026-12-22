"""Run from the V2 app root. Wait for an optional endurance process, then use one CUDA child at a time."""
from pathlib import Path
from datetime import datetime,timezone
import csv,json,os,subprocess,sys,time,urllib.request
import psutil
out=Path(__file__).resolve().parent
cases=[('yolo26_v3_seg',1024),('yolo26_v3_seg',896),('yolo26_v3_seg',768),
       ('resnet50_maskrcnn_v3',1024),('efficientnet_maskrcnn_v3',1024),('yolo26n_seg_exp4',640)]
if __name__=="__main__":
    if len(sys.argv)>1:
        pid=int(sys.argv[1])
        if psutil.pid_exists(pid):
            p=psutil.Process(pid)
            assert any(arg.endswith('endurance.py') for arg in p.cmdline())
            print('Waiting for replay',pid,flush=True)
            p.wait(timeout=4000)
    tasks=[]
    for model,size in cases:
        tag=f"{model}_{size}"
        tasks.extend([(tag+"_mask",["benchmark_masks.py",model,str(size)]),
                      (tag+"_pipeline",["replay.py",tag,model,"24",str(size)])])
    tasks.append(("parent",["benchmark_parent.py"]))
    with (out/"benchmark_runs.csv").open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["utc","case","seconds","returncode","plugged_in"])
        for name,args in tasks:
            for _ in range(120):
                try:
                    status=json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/status/live",timeout=5))
                except urllib.error.URLError:
                    break
                if status["inspection_status"] in {"stopped","errored"} and not status["durable_session"]["active"]:break
                time.sleep(10)
            else:raise RuntimeError("Live inspection is busy")
            start=time.monotonic()
            print('Starting',name,flush=True)
            utc=datetime.now(timezone.utc).isoformat()
            power=psutil.sensors_battery()
            with (Path('tmp')/('phase2-model-'+name+'.log')).open("w",encoding="utf8") as log:
                result=subprocess.run([sys.executable,"-u",str(out/args[0]),*args[1:]],stdout=log,stderr=subprocess.STDOUT,
                                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=900)
            w.writerow([utc,name,round(time.monotonic()-start,2),result.returncode,power.power_plugged if power else None])
            f.flush()
            print(name,'status',result.returncode,flush=True)

