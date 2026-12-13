import subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
for name in ['yolo','efficientnet','resnet']:
    subprocess.run([sys.executable,str(root/'predict.py'),name],check=True)
