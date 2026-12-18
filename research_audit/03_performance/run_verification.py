"""Run in sequence to prevent GPU contention. Start in the app directory."""
from pathlib import Path
import subprocess
import sys

folder = Path(__file__).resolve().parent
for name, profiles, extra in [
    ("after", ["quick","full"] * 3 + ["quick"], ["--extend"]),
    ("standalone", ["full","quick"] * 3 + ["full"], []),
]:
    with (folder / (name+".log")).open("w") as log:
        subprocess.run([sys.executable, "-B", "-u", str(folder / "benchmark.py"), name, "--profiles",
                        *profiles, "--exports", "summary", "recorded", "full", *extra], stdout=log, check=True)
    print(name, "completed", flush=True)
