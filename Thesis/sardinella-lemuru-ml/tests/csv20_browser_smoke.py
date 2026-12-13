"""Chrome checks using the exact source pixels and new CSV20 inspection evidence."""
import json
import os
from pathlib import Path
import anatomical_debug_browser_smoke as browser

EVIDENCE = Path(os.environ.get('TAMBAN_CSV20_EVIDENCE', browser.ROOT/'results/qa/csv20_audit/repaired'))
browser.PRESERVE_SOURCE_EVIDENCE = True
browser.OUTPUT = Path(os.environ.get('TAMBAN_CSV20_BROWSER_OUTPUT', browser.ROOT/'results/qa/csv20_audit/browser'))
browser.specimen = lambda: json.loads((EVIDENCE/'browser_fixture.json').read_text(encoding='utf-8'))


class EvidenceFrontend(browser.StaticFrontend):
    def do_POST(self):
        if self.path != '/qa-export.csv':
            self.send_error(404); return
        value = self.rfile.read(int(self.headers['Content-Length']))
        (browser.OUTPUT/'actual_browser_export.csv').write_bytes(value)
        self.send_response(204); self.end_headers()

    def do_GET(self):
        if self.path.split('?', 1)[0] != '/qa-source.png':
            return super().do_GET()
        value = (EVIDENCE/'source.png').read_bytes()
        self.send_response(200); self.send_header('Content-Type', 'image/png')
        self.send_header('Content-Length', str(len(value))); self.end_headers(); self.wfile.write(value)


browser.StaticFrontend = EvidenceFrontend
browser.EXERCISE = r'''(async()=>{
const checks={},data=structuredClone(window.__associationFixture),fish=data.fish;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
selectedView='live';showView('live');toggleUpload(true);
const sourceFetch=window.fetch.bind(window),blob=await (await sourceFetch('/qa-source.png')).blob();
const file=new File([blob],'SAME FISHESarrg.jpg',{type:'image/png'});selectedUpload=file;
uploadPreviewUrl=URL.createObjectURL(file);elements.uploadImage.src=uploadPreviewUrl;
await elements.uploadImage.decode();elements.uploadImage.classList.remove('hidden');
let requests=0;window.fetch=async()=>{requests++;throw Error('Recorded results must not request inference or reviews');};
resultsSource='upload';resultsFilter='All';
renderResultsDashboard(fish,{source:'upload',scope:'csv20-actual-image',complete:true,metadata:{source_name:file.name}});
mountResultsDashboard(true);
const summary=TambanFeatureMonitor.gradeSourceSummary(fish);
checks.correctAutomaticPopulation=summary.automatic_classified===1&&summary.automatic_ungraded===6&&summary.original_ai_counts.Rejected===1;
checks.separateVerifiedPopulation=summary.human_verified===6&&summary.human_verified_counts['Class B']===3&&summary.human_verified_counts.Rejected===3;
checks.suggestionsAreNotAssistedGrades=summary.learning_assisted===0&&summary.automatic_accuracy===null;
checks.monitorThreeDistributions=document.querySelectorAll('#feature-monitor .fm-grade-counts thead th').length===4;
checks.monitorExplainsAccounting=document.querySelector('#feature-monitor .fm-grade-sources').textContent.includes('Manual corrections are not successful automatic classifications');
checks.allResultGroupsUseOriginalAI=fish.every(f=>resultGrade(f)===TambanFeatureMonitor.gradeSources(f).original_ai_grade&&fishZoomGrade(f)===resultGrade(f));
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;
await delay(20);
const reviewed=fish.find(f=>f.learning.human_verified_grade==='Class B');
let card=document.querySelector('.result-fish-card[data-inspection-fish-id="'+reviewed.id+'"]');card.open=true;await delay(20);
checks.cardShowsAllGradeSources=['Original AI Grade','Human-Verified Grade','Learning-Assisted Grade'].every(s=>card.textContent.includes(s));
checks.reviewDoesNotInventAIConfidence=card.querySelector('summary strong').textContent.includes('Ungraded');
const preview={source:data.source,preview_image:uploadPreviewUrl,fish:fish.map(f=>({...f,segmentation:f.analysis.segmentation}))};
await acceptAutomaticMaskPreview({fish,segmentation_preview:preview},file);await delay(60);
const pen=elements.maskPreviewCanvas.getContext('2d'),proto=CanvasRenderingContext2D.prototype;
const nativeText=proto.fillText,nativeFill=proto.fill;let labels=0,maxMaskAlpha=0,featureMaskFills=0;
proto.fillText=function(...args){if(this===pen)labels++;return nativeText.apply(this,args);};
proto.fill=function(...args){if(this===pen&&args[0]==='evenodd')maxMaskAlpha=Math.max(maxMaskAlpha,this.globalAlpha);return nativeFill.apply(this,args);};
elements.maskPreviewFish.value='all';elements.maskPreviewShow.checked=true;elements.maskPreviewMasks.checked=true;
elements.maskPreviewModel2.checked=true;elements.maskPreviewCracks.checked=false;elements.maskPreviewMeasurements.checked=false;elements.maskPreviewBrightness.checked=false;
renderMaskPreview();
checks.noTextOverlapsOnAnatomy=labels===0;
checks.nativeMasksStayTransparent=maxMaskAlpha>0&&maxMaskAlpha<=.18;
const measured=fish.filter(f=>f.analysis.body_feature_measurements.features.size.measurement_reliable);
checks.fiveResolvedBodyWindows=measured.length===5;
const entry=measured.find(f=>f.analysis.body_surface_damage.locations.length>0);
elements.maskPreviewFish.value=String(entry.id);elements.maskPreviewCracks.checked=true;elements.maskPreviewMeasurements.checked=true;elements.maskPreviewBrightness.checked=false;
proto.fill=function(...args){if(this===pen&&args[0]==='evenodd')featureMaskFills++;return nativeFill.apply(this,args);};
renderMaskPreview();proto.fill= nativeFill;proto.fillText=nativeText;
checks.featureLayersUseOutlineOnly=featureMaskFills===0;
elements.maskPreviewBrightness.checked=true;renderMaskPreview();
checks.measurementLocationsAreSourceBound=measured.every(f=>f.analysis.body_geometry_overlay.parent_track_id===f.id&&f.analysis.body_geometry_overlay.frame_id===data.source.frame_id);
const exported=fish.map(resultExportRecord);
checks.csvSeparatesGradeSources=exported.every((r,i)=>r['Original AI Grade']===fish[i].quality&&r['Learning-Assisted Grade']==='');
checks.csvContainsMeasuredFeatures=exported.filter(r=>Number.isFinite(r['Size / H-W: Length (px)'])).length===5;
let csvBlob;const saveCreate=URL.createObjectURL,saveClick=HTMLAnchorElement.prototype.click;
URL.createObjectURL=v=>{csvBlob=v;return saveCreate(v);};HTMLAnchorElement.prototype.click=function(){};
await exportResultsCsv();const csv=await csvBlob.text();URL.createObjectURL=saveCreate;HTMLAnchorElement.prototype.click=saveClick;
await sourceFetch('/qa-export.csv',{method:'POST',body:csvBlob});
checks.actualCsvHandlerIncludesAllGradeSources=['Original AI Grade','Human-Verified Grade','Learning-Assisted Grade'].every(s=>csv.includes('"'+s+'"'));
const report=resultReportHtml(fish);
checks.pdfSeparatesThreeSources=report.includes('Original AI Grade distribution')&&report.includes('Human-Verified Grade')&&report.includes('Learning-Assisted Grade')&&report.includes('not successful automatic classifications');
checks.noInferenceOrReviewWrites=requests===0;
window.__debugScreenshot=()=>{document.querySelector('#feature-monitor').scrollIntoView({block:'start'});return true;};
window.__evidenceScreenshot=()=>{mountResultsDashboard(false);elements.maskPreviewViewport.scrollIntoView({block:'center'});return true;};
window.__clearDebugForNewAnalysis=()=>{clearMaskPreview();return uploadMaskPreview.data===null;};
return {checks,summary,csvBytes:csvBlob.size,scope:'Exact CSV20 source photo, new checkpoint inference, retained reviews matched by source and unique bbox; no history or review writes.'};
})()'''

if __name__ == '__main__':
    browser.main()
