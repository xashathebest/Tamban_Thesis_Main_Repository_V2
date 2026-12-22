"""Run only against sealed copies of the isolated replay stores."""
import os,sys,csv,io,json,tempfile,sqlite3,zipfile
from pathlib import Path
from time import perf_counter
from openpyxl import load_workbook
from fastapi.testclient import TestClient
from events import folder,out,write
from collections import Counter
sys.path.insert(0,str(Path.cwd()))
work=tempfile.TemporaryDirectory()
os.environ["FISH_INSPECTION_DB_PATH"]=str(Path(work.name)/"empty.sqlite3")
os.environ["FISH_PAUSE_ANNOTATION_AUTOTRAIN"]="1"
from src.api import app
from src.api.database import InspectionDatabase,InspectionSessionContext
from src.api.export import EXPORT_FIELDS
output=[]
for tag in sys.argv[1:]:
    half=tag.endswith('_30')
    f=folder(tag.replace('_30',''))/('first1800.sqlite3' if half else 'paced.sqlite3')
    source=sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)
    local=Path(work.name)/(tag+'.sqlite3')
    with sqlite3.connect(local) as dest:source.backup(dest)
    dest.close()
    sid,=source.execute("select session_id from inspection_sessions").fetchone()
    actual={}
    for k,v in source.execute("select track_id,event_json from fish_inspections"):
        event=json.loads(v)
        actual[k]=(event['fish_number'],event.get("quality") or "Ungraded")
    source.close()
    assert sorted(n for n,_ in actual.values())==list(range(1,len(actual)+1))
    app.inspection_database=db=InspectionDatabase(local)
    app.inspection_sessions=InspectionSessionContext(db)
    app.INSPECTION_DATABASE_PATH=local
    assert local.parent==Path(work.name)
    client=TestClient(app.app)
    def verify(fmt,decoded,start):
        assert len(decoded)==len(actual),(fmt,len(decoded),len(actual))
        assert dict(decoded)==actual,(fmt,[(k,v,actual.get(k)) for k,v in decoded if actual.get(k)!=v][:3])
        output.append(dict(run=tag,session_id=sid,format=fmt,number_grade_track_matches=len(decoded),
                           duration_s=round(perf_counter()-start,3),counts=dict(Counter(g for _,g in actual.values()))))
        print(tag,fmt,len(decoded),'matched',flush=True)
    start=perf_counter()
    items=[]
    for p in range(1,(len(actual)+9)//10+1):
        result=client.get('/api/history',params={'compact':True,'session_id':sid,'page':p,'page_size':10})
        assert result.status_code==200
        records=result.json()
        assert records['total']==len(actual)
        items.extend((r["track_id"],(r["fish_number"],r.get("quality") or "Ungraded")) for r in records['items'])
    verify("history",items,start)
    for fmt in ('csv','xlsx','summary'):
        start=perf_counter()
        if fmt in ('csv','xlsx'):
            fields=['fish_id','physical_id','fish_number','grade']
            r=client.post("/api/export",json=dict(session_id=sid,format=fmt,fields=fields))
            assert r.status_code==200,r.content[:180]
            if fmt=='csv':
                data=list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig'))))
            else:
                book=load_workbook(io.BytesIO(r.content),read_only=True)
                sheet=iter(book["Fish Inspections"].values);headers=next(sheet)
                data=[dict(zip(headers,line)) for line in sheet]
                book.close()
            assert all(row[EXPORT_FIELDS["fish_id"]]=='Fish #'+str(row[EXPORT_FIELDS["fish_number"]]) for row in data)
            decoded=[(int(row[EXPORT_FIELDS['physical_id']]),(int(row[EXPORT_FIELDS['fish_number']]),row[EXPORT_FIELDS['grade']])) for row in data]
        else:
            r=client.post("/api/export/research",json=dict(session_id=sid,detail=fmt))
            assert r.status_code==200,r.content[:180]
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                rows=list(csv.DictReader(io.StringIO(z.read('summary/fish.csv').decode('utf-8-sig'))))
                assert all(row["session_id"]==sid for row in rows)
                decoded=[(int(row["track_id"]),(int(row['fish_number']),row['original_ai_grade'])) for row in rows]
        verify(fmt,decoded,start)
        write('replay_exports_'+tag+'.csv',[row for row in output if row['run']==tag])
    client.close()
work.cleanup()

