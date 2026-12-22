"""Capture only files touched by this audit. Run in the application directory."""
import difflib, hashlib, sys, tempfile
from pathlib import Path
out=Path(__file__).resolve().parent
tmp=Path(tempfile.gettempdir())/('tamban_'+hashlib.sha256(str(out).encode()).hexdigest()[:12])
tmp.mkdir(exist_ok=True)
folders=['src/api','src/inference','src/features','tests','frontend','configs']
files=[p for d in folders for p in Path(d).glob('*') if p.suffix in {'.py','.js','.yaml','.html'}]
phase=sys.argv[1]
patch=[]
hashes=[]
for p in sorted(files):
    key=p.as_posix()
    data=p.read_bytes()
    old=tmp/p
    if phase!='baseline':
        before=old.read_text(encoding='utf8') if old.exists() else ''
        after=p.read_text(encoding='utf8')
        if before!=after:
            print(key)
            patch.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                'a/'+key if old.exists() else '/dev/null','b/'+key))
    old.parent.mkdir(exist_ok=True,parents=True)
    old.write_bytes(data)
    hashes.append(hashlib.sha256(data).hexdigest()+'  '+key)
if phase=='baseline':
    (out/'baseline.sha256').write_text('\n'.join(hashes)+'\n')
else:
    (out/(phase+'.patch')).write_text(''.join(patch),encoding='utf8',newline='\n')
