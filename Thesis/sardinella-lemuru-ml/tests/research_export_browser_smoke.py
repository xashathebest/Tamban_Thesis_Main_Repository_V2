"""Chrome click-to-ZIP download using a real retained fish, without inference."""
from copy import deepcopy
import hashlib
import io
import json
import sqlite3
import zipfile

import anatomical_debug_browser_smoke as browser
from src.api.research_export import build_research_zip


ROOT = browser.ROOT
DATABASE = ROOT/'results/inspection_history.sqlite3'
with sqlite3.connect(DATABASE.resolve().as_uri()+'?mode=ro', uri=True) as db:
    identifier, original, source_id = db.execute('SELECT observation_id, original_json, source_id FROM learning_observations ORDER BY created_at DESC LIMIT 1').fetchone()
FISH = json.loads(original)
FISH['learning'] = {'observation_id': identifier, 'source_id': source_id}
REQUESTS = []
BASE_HANDLER = browser.StaticFrontend


class ResearchFrontend(BASE_HANDLER):
    def do_POST(self):
        if self.path != '/api/export/research':
            self.send_error(404); return
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        REQUESTS.append(payload)
        assert payload == {'observation_ids': [identifier]} or payload == {'range': 'current_session', 'start_date': None, 'end_date': None}
        stream = build_research_zip([], root=ROOT, database=DATABASE, media_root=ROOT/'results/learning_media', observation_ids=[identifier])
        with stream:
            data = stream.read()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            assert archive.testzip() is None
            assert json.loads(archive.read('manifest.json'))['fish_count'] == 1
            assert any(n.endswith('/pixel_values.npz') for n in archive.namelist())
        self.send_response(200)
        self.send_header('Content-Type', 'application/zip')
        self.send_header('Content-Disposition', 'attachment; filename="fish-research-dataset_browser.zip"')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers(); self.wfile.write(data)


browser.StaticFrontend = ResearchFrontend
browser.PRESERVE_SOURCE_EVIDENCE = True
browser.OUTPUT = ROOT/'results/qa/research_export_20261117/browser'
browser.specimen = lambda: {'fish': [deepcopy(FISH)]}
browser.EXERCISE = r'''(async()=>{
const checks={},fixture=window.__associationFixture,delay=ms=>new Promise(r=>setTimeout(r,ms));
toggleUpload(true);selectedUpload=new File(['retained source'], 'retained-research.png', {type:'image/png'});resultsSource='upload';resultsFilter='All';
renderResultsDashboard(fixture.fish,{source:'upload',scope:'research-browser',complete:true,metadata:{source_name:'Retained research inspection'}});
mountResultsDashboard(true);elements.uploadResults.classList.remove('hidden');
const before=JSON.stringify(resultDatasets.upload.rows),savedCreate=URL.createObjectURL,savedClick=HTMLAnchorElement.prototype.click;
let blob=null,filename=null,requests=[];const savedFetch=window.fetch;
URL.createObjectURL=value=>{blob=value;return savedCreate(value);};HTMLAnchorElement.prototype.click=function(){filename=this.download;};
window.fetch=async(path,options)=>{requests.push({path,payload:JSON.parse(options.body)});return savedFetch(path,options);};
const button=document.getElementById('results-export-research');
checks.visibleButton=button.textContent==='Export Research Dataset'&&button.getBoundingClientRect().width>0;
button.click();checks.busyImmediately=button.disabled;
for(let i=0;i<600&&researchExportInFlight;i++)await delay(50);
checks.requestSavedIdentifiers=requests.length===1&&requests[0].path==='/api/export/research'&&requests[0].payload.observation_ids[0]===fixture.fish[0].learning.observation_id;
checks.downloadBlob=blob?.type==='application/zip'&&blob.size>1000;
checks.zipMagic=blob&&(new Uint8Array(await blob.slice(0,4).arrayBuffer())).join(',')==='80,75,3,4';
checks.downloadFilename=filename==='fish-research-dataset_browser.zip';
checks.successAndReenabled=!button.disabled&&document.getElementById('results-research-status').textContent.includes('split_audit.json');
const successText=document.getElementById('results-research-status').textContent;
elements.exportStartDate.value='';elements.exportEndDate.value='';
await exportResearchDataset(true);
checks.historyRangePreserved=requests.length===2&&requests[1].payload.range==='current_session'&&requests[1].payload.start_date===null;
checks.historyFeedback=document.getElementById('export-feedback').textContent.includes('Research ZIP downloaded');
window.fetch=async()=>new Response(JSON.stringify({detail:'Retained source unavailable'}),{status:422,headers:{'Content-Type':'application/json'}});
await exportResearchDataset();
checks.errorIsVisible=document.getElementById('results-research-status').textContent.includes('Retained source unavailable')&&!button.disabled;
window.fetch=savedFetch;URL.createObjectURL=savedCreate;HTMLAnchorElement.prototype.click=savedClick;
checks.originalAiEvidenceUnchanged=JSON.stringify(resultDatasets.upload.rows)===before;
document.getElementById('results-research-status').textContent=successText;
window.__debugScreenshot=()=>{button.scrollIntoView({block:'center'});return true;};
window.__clearDebugForNewAnalysis=()=>true;
return {checks,download_bytes:blob.size,requests,scope:'Real Chrome frontend button and original retained-source ZIP builder, no model inference or database writes'};
})()'''


if __name__ == '__main__':
    before = hashlib.sha256(DATABASE.read_bytes()).hexdigest()
    browser.main()
    assert hashlib.sha256(DATABASE.read_bytes()).hexdigest() == before
    assert len(REQUESTS) == 2
