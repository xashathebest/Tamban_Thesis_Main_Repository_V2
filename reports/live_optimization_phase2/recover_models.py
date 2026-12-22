"""Local checkpoint inventory. Inspect pickle strings and archive headers without executing untrusted files."""
from pathlib import Path
import hashlib, zipfile, io, re, csv, json, pickletools, subprocess, os
out=Path(__file__).resolve().parent
home=Path.home()
root=Path('../..').resolve()
roots=[root,home/'Downloads',home/'Desktop',home/'Documents',home/'OneDrive',home/'Tamban_Training',
       home/'Google Drive',home/'My Drive',home/'Tamban_Consolidation_Backup_20261212_202021',home/'tamban-test-runs']
roots+=[x for x in home.iterdir() if 'drive' in x.name.lower() and x.is_dir()]
roots=list(dict.fromkeys(p.resolve() for p in roots if p.is_dir()))
args=['rg','--files','--hidden','--no-ignore',*map(str,roots)]
for pattern in ('*.pt','*.pth','*.ckpt','*.onnx','*.zip','*.7z','*.rar','*.ipynb','args.yaml','!**/.git/**','!**/.venv/**','!**/node_modules/**','!**/site-packages/**'):
    args+=['-g',pattern]
inv=subprocess.run(args,capture_output=True)
seen={}
checkpoints=[]
archives=[]
training=[]
def inventory(source,location):
    if isinstance(source,Path):
        with source.open('rb') as f:
            sha=hashlib.file_digest(f,'sha256').hexdigest()
    else:
        sha=hashlib.sha256(source.getbuffer()).hexdigest()
    if sha not in seen:
        strings=set()
        labels=[]
        if zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as z:
                for f in z.infolist():
                    if f.filename.endswith('/data.pkl') and f.file_size<32*1024**2:
                        payload=z.read(f)
                        for op,v,_ in pickletools.genops(payload):
                            if isinstance(v,str) and len(v)<700:
                                strings.add(v)
                                if re.fullmatch(r'(Grade_[ABC]|Rejected)_(Body|Head|Tail)',v):labels.append(v)
        models=sorted({m.lower() for v in strings for m in re.findall(r'yolo(?:v)?26[nsmxl](?:-seg)?\.(?:yaml|pt)',v,re.I)})
        heads=sorted({v for v in strings if ('ultralytics.nn.modules.head' in v or 'ultralytics.nn.tasks' in v) and len(v)<120})
        seen[sha]=['|'.join(models),'|'.join(heads),'|'.join(sorted(set(labels)))]
    checkpoints.append([location,sha,*seen[sha]])
for file in inv.stdout.decode('utf8','replace').splitlines():
    p=Path(file)
    try:
        stat=p.stat()
        if getattr(stat,'st_file_attributes',0)&0x1000: continue
        if p.suffix.lower() in {'.pt','.pth','.ckpt','.onnx'} and stat.st_size>1_000_000:
            if p.name.lower() not in ('mobile_sam.pt','fake_mobile_sam.pt'):
                inventory(p,file)
        elif p.suffix.lower()=='.zip':
            if not zipfile.is_zipfile(p):
                if re.search('model|tamban|segmentation|yolo',p.name,re.I):archives.append([file,'invalid ZIP',stat.st_size])
                continue
            with zipfile.ZipFile(p) as z:
                for i in z.infolist():
                    if i.filename.lower().endswith(('.pt','.pth','.ckpt','.onnx')) and i.file_size>1_000_000:
                        archives.append([file,i.filename,i.file_size])
                        if i.file_size<=600_000_000:
                            inventory(io.BytesIO(z.read(i)),file+'!'+i.filename)
                    if i.filename.endswith('args.yaml') and i.file_size<100000:
                        for line in z.read(i).decode('utf8','replace').splitlines():
                            if line.startswith(('task:','model:','imgsz:','project:','name:')): training.append([file+'!'+i.filename,line])
        elif p.suffix.lower() in ('.7z','.rar') and re.search('model|tamban|segmentation|yolo',p.name,re.I):
            archives.append([file,'non-ZIP container',stat.st_size])
        elif (p.name=='args.yaml' or p.suffix=='.ipynb') and stat.st_size<70*1024**2:
            raw=p.read_text(encoding='utf-8-sig',errors='replace')
            if p.suffix=='.ipynb':
                raw='\n'.join(''.join(cell.get('source',[])) for cell in json.loads(raw).get('cells',[]))
            for line in raw.splitlines():
                if re.search(r'yolo26m(?:-seg)?\.(pt|yaml)|yolo26s-seg\.pt|model2_r03_three_model_comparison|tamban_mask_comparison_400_v3',line,re.I) and len(line)<250:
                    training.append([file,line.strip()])
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError) as exc:
        archives.append([file,type(exc).__name__,str(exc)[:100]])
for name,header,rows in [('checkpoint_inventory','path sha256 model_metadata heads labels',checkpoints),
                         ('archives','path entry bytes_or_issue',archives),('training_clues','path declaration',training)]:
    with (out/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(header.split());w.writerows(rows)
print('roots',len(roots),'errors',len(inv.stderr.splitlines()),'files',len(checkpoints),'unique',len(seen),'archives',len(archives),'m-seg',sum('26m-seg' in row[2] for row in checkpoints))
(out/'inventory_summary.json').write_text(json.dumps(dict(roots=list(map(str,roots)),commands_errors=len(inv.stderr.splitlines()),
                   paths=len(checkpoints),unique=len(seen)),indent=2))
