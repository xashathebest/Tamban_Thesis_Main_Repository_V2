"""Inspect retained real fish pixels in Chrome without another model/API call."""
import base64
import json
from pathlib import Path
import anatomical_debug_browser_smoke as browser

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'results/qa/inspection_clarity_20261117/evaluation'


def clean(value):
    if isinstance(value,dict):return {k:clean(v) for k,v in value.items() if k!='source_preview_image'}
    if isinstance(value,list):return [clean(v) for v in value]
    return value


def specimen():
    data=json.loads((SOURCE/'csv23_after.json').read_text())
    keep={'whole_fish_feature_measurements','whole_fish_mask_overlay','whole_fish_geometry_overlay',
          'whole_fish_surface_damage','supporting_feature_fusion','segmentation','final_grade','final_score',
          'weighted_scores','observed_regions','reason_codes','verdict_reason_text','quality_inference','feature_fusion'}
    fish=[]
    for value in data['fish']:
        a=value['analysis'];fish.append(clean({**value,'segmentation':a['segmentation'],
            'analysis':{k:v for k,v in a.items() if k in keep}}))
    record=fish[0]['analysis']['whole_fish_mask_overlay']
    return {'fish':fish,'source':{'frame_id':record['frame_id'],'frame_width_px':record['frame_width_px'],
            'frame_height_px':record['frame_height_px'],'type':'retained_uploaded_image'},
        'preview_image':'data:image/png;base64,'+base64.b64encode((SOURCE/'csv23_source.png').read_bytes()).decode(),
        'scope':'Retained real CSV #23 analysis and exact source pixels; no human correctness label inferred'}


browser.specimen=specimen
browser.PRESERVE_SOURCE_EVIDENCE=True
browser.OUTPUT=ROOT/'results/qa/inspection_clarity_20261117/real_browser'
browser.INSPECTION_SCREENSHOT_MODES=('original','mask','candidates','compare')
browser.EXERCISE=r'''(async()=>{
const fixture=window.__associationFixture,checks={},delay=ms=>new Promise(r=>setTimeout(r,ms));let requests=0;
window.fetch=async()=>{requests++;throw Error('Read-only retained-image inspection');};
toggleUpload(true);selectedUpload=new File([Uint8Array.from(atob(fixture.preview_image.split(',')[1]),c=>c.charCodeAt(0))],'csv23-native.png',{type:'image/png'});
elements.uploadImage.src=fixture.preview_image;elements.uploadImage.classList.remove('hidden');
const fish=fixture.fish;resultsSource='upload';
renderResultsDashboard(fish,{source:'upload',complete:true,scope:'real-native-clarity',metadata:{source_name:'CSV #23 retained source'}});mountResultsDashboard(true);
await acceptAutomaticMaskPreview({fish,segmentation_preview:fixture},selectedUpload);
updateUploadControls();
const host=document.querySelector('[data-viewer-features="upload"]'),panel=document.getElementById('vf-upload-evidence');
const before=JSON.stringify(resultDatasets.upload.rows),beforeRequests=requests;
host.querySelector('[data-layer="cracks"]').click();await delay(40);
checks.firstClickKeepsCrackDetectionEnabled=elements.maskPreviewCracks.checked===true&&TambanViewerFeatures.get('upload').cracks===true;
host.querySelector('[data-layer="measurements"]').click();await delay(40);
const mode=host.querySelector('[aria-label="Crack inspection view"]');
const setMode=async value=>{mode.value=value;mode.dispatchEvent(new Event('change'));await delay(35);};
const canvas=elements.maskPreviewCanvas,source=maskPreviewSource(uploadMaskPreview.data),ctx=canvas.getContext('2d');
checks.realSourceDimensions=source.width===3840&&source.height===2160;
checks.everyFishHasPrimaryEvidence=fish.length===7&&fish.every(f=>!!f.analysis.whole_fish_feature_measurements);
checks.repairedWidthsReadFromBackend=TambanViewerFeatures.values(fish.find(f=>f.id===1)).width===425.5&&TambanViewerFeatures.values(fish.find(f=>f.id===7)).width===417.5;
const images={};
for(const value of ['original','mask','candidates','compare']){await setMode(value);images[value]=canvas.toDataURL();}
checks.viewsProduceDistinctDisplays=new Set(Object.values(images)).size===4;
await setMode('mask');
const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;let red=0;
for(let i=0;i<pixels.length;i+=4)if(pixels[i]>180&&pixels[i+1]<110&&pixels[i+2]<130)red++;
checks.realCandidatesAreVisibleRed=red>20;
checks.realMaskAndCropReasonsVisible=panel.textContent.includes('Silhouette width includes visible fins')&&panel.textContent.includes('425.5');
const missing=fish.find(f=>!f.analysis.whole_fish_feature_measurements.features.size.measurement_reliable);
host.querySelector('.vf-select').value=String(missing.id);host.querySelector('.vf-select').dispatchEvent(new Event('change'));await delay(30);
checks.realUnavailableMeasurementsExplained=panel.querySelector('.vf-unavailable')!==null&&panel.textContent.includes('unavailable');
host.querySelector('.vf-select').value='1';host.querySelector('.vf-select').dispatchEvent(new Event('change'));await delay(30);
const snapshotSource={image:uploadMaskPreview.image,width:source.width,height:source.height,frameId:source.frameId};
await openFishZoom('upload',fish,fish[0],{source:snapshotSource,layers:{mask:false,boxes:false,parts:false,cracks:true,measurements:true,brightness:false}});await delay(35);
checks.snapshotUsesNativeCrop=fishZoom.frameId===source.frameId&&fishZoom.nativeWidth===3840&&fishZoom.crop.length===4;
const snapshotMask=elements.fishZoomCanvas.toDataURL();await setMode('original');
checks.snapshotSharesCrackView=elements.fishZoomCanvas.toDataURL()!==snapshotMask;
closeFishZoom();await setMode('mask');
checks.realInspectionDoesNotAlterGrades=JSON.stringify(resultDatasets.upload.rows)===before;
checks.noAdditionalInference=requests===beforeRequests;
window.__inspectionScreenshot=async value=>{await setMode(value);host.scrollIntoView({block:'end'});return true;};
window.__debugScreenshot=()=>{host.scrollIntoView({block:'end'});return true;};
window.__clearDebugForNewAnalysis=()=>{clearUploadAnalysisState();return uploadMaskPreview.data===null&&!panel.querySelector('.vf-candidates');};
return {checks,visible_red_pixels:red,source,fish:fish.length,scope:'Real retained source and recorded inference; inspection display checks, not crack/grade ground truth'};
})()'''


if __name__=='__main__':browser.main()
