from pathlib import Path
import shutil
out=Path(__file__).resolve().parents[1];target=out/'Graphs'
for folder in sorted(out.iterdir()):
    if not folder.is_dir() or not folder.name[:2].isdigit() or folder.name.startswith(('11_','12_')):continue
    for path in folder.rglob('*'):
        if path.is_file() and path.suffix.lower() in {'.png','.svg'}:
            dest=target/folder.name/path.relative_to(folder);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
print('Graph copies:',len(list(target.rglob('*.png'))),'PNG and',len(list(target.rglob('*.svg'))),'SVG')
