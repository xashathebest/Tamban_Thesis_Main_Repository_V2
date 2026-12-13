"""Real Chrome checks of the simplified Analyze Media correction UI.

Uses synthetic evidence and a simulated API. SQLite/restart/real API behavior
is covered separately by test_learning_workflow.py. Never creates real labels.
"""
import json

import anatomical_debug_browser_smoke as browser
from test_coloredfish_ui import specimen


Base = browser.StaticFrontend


class LearningFrontend(Base):
    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path in {'/assets/learning-review.js', '/assets/learning-review.css'}:
            name = path.rsplit('/', 1)[1]
            data = (browser.ROOT / 'frontend' / name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css')
            self.end_headers()
            self.wfile.write(data)
            return
        if path.endswith('/crop'):
            import cv2
            import numpy as np
            image = np.full((120, 250, 3), 225, np.uint8)
            cv2.ellipse(image, (120, 60), (95, 30), 0, 0, 360, (155, 160, 165), -1)
            _, data = cv2.imencode('.png', image)
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.end_headers()
            self.wfile.write(data.tobytes())
            return
        super().do_GET()


browser.StaticFrontend = LearningFrontend
browser.OUTPUT = browser.ROOT / 'results/qa/case_learning/ui'
browser.specimen = specimen
browser.EXERCISE = r'''(async()=>{
const checks={},fixture=window.__associationFixture,delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const canvas=document.createElement('canvas');canvas.width=500;canvas.height=300;
const pen=canvas.getContext('2d');pen.fillStyle='#edf0f2';pen.fillRect(0,0,500,300);
pen.fillStyle='#a2afb7';for(const x of [15,265]){pen.beginPath();pen.ellipse(x+105,75,105,30,0,0,2*Math.PI);pen.fill();}
fixture.preview_image=canvas.toDataURL();
const file=new File(['synthetic UI fixture'],'learning-ui.png',{type:'image/png'});
toggleUpload(true);selectedUpload=file;elements.uploadImage.src=fixture.preview_image;elements.uploadImage.classList.remove('hidden');
const fish=fixture.fish.map((f,i)=>({...structuredClone(f),quality:i?'Class A':'Ungraded',
analysis:{...structuredClone(f.analysis),final_grade:i?'Class A':'Ungraded'},
learning:{observation_id:'synthetic-'+i,original_ai_grade:i?'Class A':'Ungraded',eligible_for_review:!i,case:null,human_verified_grade:null}}));
let saved=null,posts=0,observationRequests=[];
const observation=()=>({original:fish[0],original_ai_grade:'Ungraded',eligible_for_review:true,case:saved,
metadata:{},content_sha256:'synthetic-only',split:'learning_train',descriptors:{reliable:false,blockers:['synthetic fixture']}});
window.fetch=async(url,options={})=>{
if(String(url).endsWith('/review')){posts++;const review=JSON.parse(options.body);saved={case_id:'synthetic-case',revision:posts,
review,excluded:false,deleted:false,state:'review_only'};return {ok:true,json:async()=>structuredClone(saved)};}
if(String(url).includes('/observations/')){observationRequests.push(String(url));return {ok:true,json:async()=>observation()};}
if(String(url).endsWith('/audit'))return {ok:true,json:async()=>({items:[]})};
throw new Error('Unexpected API call '+url);
};
renderResultsDashboard(fish,{source:'upload',complete:true,scope:'teach-ui-fixture',metadata:{source_name:file.name}});
resultsSource='upload';resultsFilter='All';renderResultsDashboard(null,{renderOnly:true});mountResultsDashboard(true);
elements.uploadResults.classList.remove('hidden');
await acceptAutomaticMaskPreview({fish,segmentation_preview:fixture},file);await delay(60);
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;await delay(30);
const cards=[...document.querySelectorAll('.result-fish-card')];for(const card of cards)card.open=true;await delay(30);
const buttons=[...document.querySelectorAll('.result-fish-card button')].filter(b=>b.textContent==='Review & Teach');
checks.onlyUngradedHasTeach=buttons.length===1;
const datasetOptions=document.querySelector('.learning-upload-options');
const pickerHeight=elements.uploadDropZone.getBoundingClientRect().height;
datasetOptions.open=true;await delay(30);
const panel=document.querySelector('.learning-options-panel'),bounds=panel.getBoundingClientRect();
checks.datasetOptionsDoNotExpandHeader=Math.abs(elements.uploadDropZone.getBoundingClientRect().height-pickerHeight)<2;
checks.datasetOptionsComfortableControls=panel.querySelector('select').getBoundingClientRect().height>=40;
const panelHit=document.elementFromPoint(bounds.left+bounds.width/2,bounds.top+50);
checks.datasetOptionsVisible=!!panelHit&&panel.contains(panelHit);datasetOptions.open=false;
buttons[0].click();await delay(40);
const dialog=document.querySelector('.teach-dialog'),form=dialog.querySelector('form');
checks.modalHasSourceMaskAndHeadEvidence=!!dialog.querySelector('.teach-crop')&&form.textContent.includes('Original AI evidence')&&form.textContent.includes('Head condition');
checks.noGradeChosenByDefault=form.querySelector('select').value==='';
form.querySelector('select').value='Rejected';
const set=(title,value)=>{const field=[...form.querySelectorAll('label')].find(label=>label.textContent.startsWith(title));field.querySelector('input,textarea').value=value;};
set('Reviewed by','Synthetic UI reviewer');
checks.redundantFieldsRemoved=!form.textContent.includes('Annotation source')&&!form.textContent.includes('Label reference');
checks.confirmationCheckboxesRemoved=!form.textContent.includes('external annotator')&&!form.textContent.includes('separately verifies');
form.requestSubmit();await delay(70);
checks.savedOnce=posts===1&&dialog.querySelector('.teach-feedback').textContent.includes('Saved Human-Verified Grade: Rejected');
checks.backendConfirmationWorkflow=saved.review.review_workflow==='direct_review'&&!('annotation_reference' in saved.review);
const row=resultDatasets.upload.rows.find(row=>row.id===fish[0].id);
checks.originalAiImmutable=row.quality==='Ungraded'&&row.analysis.final_grade==='Ungraded'&&aiFinalGrade(row)==='Ungraded';
checks.viewerPreservesOriginalAI=fishZoomGrade(row)==='Ungraded'&&resultGrade(row)==='Ungraded'&&TambanFeatureMonitor.gradeSources(row).human_verified_grade==='Rejected';
checks.canvasRetainsSeparateReviewFlag=maskPreviewEntries(uploadMaskPreview.data).find(entry=>entry.id===row.id)?.humanVerified===true&&maskPreviewEntries(uploadMaskPreview.data).find(entry=>entry.id===row.id)?.grade==='Ungraded';
checks.gradedFishUnchanged=resultGrade(resultDatasets.upload.rows.find(row=>row.id===fish[1].id))==='Class A';
dialog.close();
// Simulate the next server result restoring the same durable correction.
const rerun=structuredClone(fish);rerun[0].learning.case=structuredClone(saved);rerun[0].learning.human_verified_grade='Rejected';
rerun[0].learning.review_observation_id=rerun[0].learning.observation_id;rerun[0].learning.observation_id='new-pipeline-observation';
renderResultsDashboard(rerun,{source:'upload',complete:true,scope:'teach-ui-rerun',metadata:{source_name:file.name}});
checks.rerunRestoresVerifiedGrade=resultGrade(resultDatasets.upload.rows[0])==='Ungraded'&&TambanFeatureMonitor.gradeSources(resultDatasets.upload.rows[0]).human_verified_grade==='Rejected';
checks.csvSeparatesHumanAndAi=resultExportRecord(resultDatasets.upload.rows[0])['Human-Verified Grade']==='Rejected'
&&resultExportRecord(resultDatasets.upload.rows[0])['Final AI grade']==='Ungraded';
await openMaskPreviewFishZoom(maskPreviewEntries(uploadMaskPreview.data).find(entry=>entry.id===fish[0].id));await delay(30);
checks.inspectionViewerHasReviewAction=elements.fishZoomDetails.textContent.includes('Edit grade');
checks.zoomSeparatesAllGradeSources=['Original AI Grade','Human-Verified Grade','Learning-Assisted Grade'].every(s=>elements.fishZoomDetails.textContent.includes(s));closeFishZoom();
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;await delay(30);
for(const card of document.querySelectorAll('.result-fish-card'))card.open=true;await delay(30);
const edit=[...document.querySelectorAll('.result-fish-card button')].find(b=>b.textContent==='Edit grade');edit.click();await delay(40);
checks.editAndDeleteAvailable=!![...document.querySelectorAll('.teach-dialog button')].find(b=>b.textContent==='Delete correction'&&!b.hidden);
checks.restoredReviewUsesOriginalObservation=observationRequests.at(-1)==='/api/learning/observations/synthetic-0';
checks.restoredReviewExplainsScope=document.querySelector('.teach-dialog').textContent.includes('Edits apply to that review');
window.__debugScreenshot=()=>{document.querySelector('.teach-dialog')?.scrollTo(0,0);return true;};
window.__clearDebugForNewAnalysis=()=>{document.querySelector('.teach-dialog')?.close();clearMaskPreview();return true;};
return {checks,scope:'Real Chrome UI with synthetic API evidence; no real labels or accuracy claims'};
})()'''


if __name__ == '__main__':
    browser.main()
