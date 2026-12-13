"""Actual Chrome CSV/PDF export handlers using a retained real inspection."""
from copy import deepcopy
import json

import anatomical_debug_browser_smoke as browser


def specimen():
    document = json.loads((browser.ROOT/'results/qa/features1_20261115/real/annotated_photo.json').read_text(encoding='utf-8'))
    fish = next(f for f in document['fish'] if f['analysis'].get('supporting_feature_fusion', {}).get('contribution_applied'))
    return {'fish':[deepcopy(fish)]}


browser.specimen = specimen
browser.OUTPUT = browser.ROOT/'results/qa/feature_exports_20261115/browser'
browser.EXERCISE = r'''(async()=>{
const checks={},fish=structuredClone(window.__associationFixture.fish[0]),before=JSON.stringify(fish);
const delay=ms=>new Promise(r=>setTimeout(r,ms));let requests=0;
window.fetch=async()=>{requests++;throw Error('Exports must use recorded evidence');};
toggleUpload(true);resultsSource='upload';resultsFilter='All';
renderResultsDashboard([fish],{source:'upload',scope:'native-feature-export',complete:true,metadata:{source_name:'Retained feature inspection'}});
checks.completeRecordedEvidence=hasCompleteInspectionAnalysis(fish);
let blob=null;const savedCreate=URL.createObjectURL,savedClick=HTMLAnchorElement.prototype.click;
URL.createObjectURL=value=>{blob=value;return savedCreate(value);};HTMLAnchorElement.prototype.click=function(){};
await exportResultsCsv();const csv=await blob.text();URL.createObjectURL=savedCreate;HTMLAnchorElement.prototype.click=savedClick;
checks.csvFeatureColumns=['Size / H-W: Length (px)','Crack candidates: Candidate count','Color / HSV: Brightness / V (0-1)','Texture: GLCM contrast'].every(key=>csv.includes('"'+key+'"'));
checks.csvGradingEvidence=csv.includes('Color / HSV: Applied weight (%)')&&csv.includes('Size / H-W: Reason / exclusion');
let reportHtml='',printed=false;const savedOpen=window.open;
window.open=()=>({document:{write:html=>{reportHtml=html;},close(){}},focus(){},close(){},print(){printed=true;}});
await exportResultsPdf();await delay(300);window.open=savedOpen;
checks.pdfPrintFlow=printed&&reportHtml.includes('Feature Measurements and Grading Contributions');
checks.pdfIncludesFiveFeatures=['Model 2','Size / H-W','Crack candidates','Color / HSV','Texture'].every(label=>reportHtml.includes(label));
const value=fish.analysis.supporting_feature_fusion.components.color.raw_measurements.mean_value;
checks.pdfNativeBrightness=reportHtml.includes('Color / HSV: Brightness / V (0-1)')&&reportHtml.includes(String(value));
checks.pdfExclusions=reportHtml.includes('class_calibration_failed_acquisition_holdout_validation')&&reportHtml.includes('Surface candidates are not confirmed cracks');
checks.noInferenceOrHistoryRequests=requests===0;checks.originalGradeEvidenceUnchanged=JSON.stringify(fish)===before;
const frame=document.createElement('iframe');frame.title='Exported feature report';frame.style.cssText='width:100%;height:96vh;border:0';
document.body.replaceChildren(frame);frame.srcdoc=reportHtml;await delay(100);
checks.printReportRenders=frame.contentDocument.body.textContent.includes('Feature Measurements and Grading Contributions');
window.__debugScreenshot=()=>{[...frame.contentDocument.querySelectorAll('h4')].find(e=>e.textContent==='Feature Measurements and Grading Contributions')?.scrollIntoView();return true;};
window.__clearDebugForNewAnalysis=()=>{frame.remove();return !document.querySelector('iframe');};
return {checks,scope:'Actual CSV/PDF handlers in Chrome; recorded real feature evidence; print dialog captured, no inference or history writes',csvBytes:blob.size,featureFieldCount:TambanFeatureMonitor.exportFieldKeys().length};
})()'''


if __name__ == '__main__':
    browser.main()
