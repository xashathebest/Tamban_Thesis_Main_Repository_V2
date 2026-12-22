"""Record OS power state during the actual, separate endurance process."""
from pathlib import Path
import sys,time,csv,datetime,psutil,shutil,subprocess
out=Path(__file__).resolve().parent
p=psutil.Process(int(sys.argv[1]))
assert any("endurance.py" in v for v in p.cmdline())
gpu=shutil.which("nvidia-smi")
with (out/(sys.argv[2]+"_power.csv")).open("x",newline="") as f:
    w=csv.writer(f)
    w.writerow('utc since_process_start_s ac battery_pct remaining_s gpu_w gpu_temp_c gpu_util_pct gpu_memory_mib'.split())
    while p.is_running():
        b=psutil.sensors_battery()
        fields=[]
        if gpu:
            sample=subprocess.run([gpu,"--query-gpu=power.draw,temperature.gpu,utilization.gpu,memory.used","--format=csv,noheader,nounits"],
                        capture_output=True,text=True,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
            if sample.returncode==0:fields=sample.stdout.strip().split(",")
        w.writerow([datetime.datetime.now(datetime.timezone.utc).isoformat(),round(time.time()-p.create_time(),1),
                    b.power_plugged,b.percent,b.secsleft,*fields])
        f.flush()
        try: p.wait(30)
        except psutil.TimeoutExpired:pass
