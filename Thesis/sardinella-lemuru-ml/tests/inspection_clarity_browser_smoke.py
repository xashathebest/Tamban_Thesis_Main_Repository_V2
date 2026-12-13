"""Real Chrome pixel checks for crack views and measurement availability."""
from pathlib import Path
import features1_execution_browser_smoke as previous

browser=previous.browser
browser.OUTPUT=Path(__file__).resolve().parents[1]/'results/qa/inspection_clarity_20261117/browser'
extra=r'''
const clarityMode=host.querySelector('[aria-label="Crack inspection view"]');
const clarityState=TambanViewerFeatures.get('upload'),clarityCanvas=elements.maskPreviewCanvas,clarityCtx=clarityCanvas.getContext('2d');
const clarityImage=document.createElement('canvas');clarityImage.width=500;clarityImage.height=300;const clarityRaw=clarityImage.getContext('2d');clarityRaw.drawImage(uploadMaskPreview.image,0,0);
const clarityOriginal=clarityRaw.getImageData(0,0,500,300).data;
const clarityGrade=resultGrade(fish[0]),clarityAnalysis=JSON.stringify(resultDatasets.upload.rows);
const clarityPixel=(x,y)=>[...clarityCtx.getImageData(x,y,1,1).data];
const claritySet=async mode=>{clarityMode.value=mode;clarityMode.dispatchEvent(new Event('change'));await delay(25);};
elements.maskPreviewBrightness.checked=false;elements.maskPreviewMeasurements.checked=false;clarityState.texture=false;clarityState.style='outline';
checks.fourCrackViewsAvailable=[...clarityMode.options].map(o=>o.text).join('|')==='Original|Crack mask|Crack candidates only|Compare original vs crack overlay';
checks.crackDetailsInSidePanel=document.getElementById('upload-workspace-results').contains(panel)&&document.getElementById('upload-workspace-results').contains(elements.maskPreviewCrackDetails);
await claritySet('original');
checks.crackOriginalIsPixelExact=clarityCtx.getImageData(0,0,500,300).data.every((v,i)=>v===clarityOriginal[i]);
await claritySet('mask');
const claritySelected=clarityPixel(100,60),clarityBackground=clarityPixel(10,10),clarityOther=clarityPixel(350,60);
checks.selectedFishIsGrayscale=claritySelected[0]===claritySelected[1]&&claritySelected[1]===claritySelected[2];
checks.backgroundAndOtherFishDimmed=clarityBackground[0]<35&&clarityOther[0]<claritySelected[0]*.5;
const clarityMask=fish[0].analysis.whole_fish_mask_overlay.support_runs;
const claritySurface=fish[0].analysis.whole_fish_surface_damage.locations;
let clarityRed=0,clarityEscaped=0;const clarityPixels=clarityCtx.getImageData(0,0,500,300).data;
for(let i=0;i<clarityPixels.length;i+=4)if(clarityPixels[i]>180&&clarityPixels[i+1]<110&&clarityPixels[i+2]<130){
 const x=(i/4)%500,y=Math.floor(i/4/500);clarityRed++;
 if(!clarityMask.some(([row,left,right])=>row===y&&left<=x&&x<right))clarityEscaped++;
}
checks.brightRedIsLocalizedToOwner=clarityRed>5&&clarityRed<fish[0].analysis.whole_fish_feature_measurements.sample_pixel_count*.1&&clarityEscaped===0;
await claritySet('candidates');
checks.candidatesOnlyHidesFishAndBackground=clarityPixel(100,60).slice(0,3).join(',')==='8,13,20'&&clarityPixel(10,10).slice(0,3).join(',')==='8,13,20';
await claritySet('compare');const claritySplit=host.querySelector('[aria-label="Original and crack overlay comparison split"]');claritySplit.value='50';claritySplit.dispatchEvent(new Event('input'));await delay(20);
checks.comparePreservesOriginalLeft=clarityPixel(100,60).join(',')===[...clarityRaw.getImageData(100,60,1,1).data].join(',')&&clarityPixel(350,60)[0]<35;
const clarityBeforeSplit=clarityCanvas.toDataURL();claritySplit.value='15';claritySplit.dispatchEvent(new Event('input'));await delay(20);
checks.compareSplitRevealsOverlay=clarityCanvas.toDataURL()!==clarityBeforeSplit&&clarityPixel(100,60)[0]===clarityPixel(100,60)[1];
const clarityCoordinates=clarityCanvas.toDataURL();elements.maskPreviewZoom.value='2';viewerTransforms.upload={x:12,y:-8};renderMaskPreview();
checks.compareZoomAndPanStayAligned=clarityCanvas.toDataURL()===clarityCoordinates;
elements.maskPreviewZoom.value='1';viewerTransforms.upload={x:0,y:0};
await claritySet('mask');elements.maskPreviewMeasurements.checked=true;renderMaskPreview();await delay(20);
const clarityEntries=maskPreviewEntries(uploadMaskPreview.data),claritySource=maskPreviewSource(uploadMaskPreview.data);
checks.measurementLabelsAvoidEveryFish=(uploadMaskPreview.measurementLabels||[]).every(label=>!clarityEntries.some(entry=>{
 const r=TambanViewerFeatures.inspectionSupport(entry,claritySource);return r?.support_runs?.some(([y,left,right])=>y>=label.y&&y<label.y+label.height&&left<label.x+label.width&&right>label.x);
}));
const clarityRows=resultDatasets.upload.rows,clarityPreview=uploadMaskPreview.data.fish;
const clarityTargets=[clarityRows.find(f=>String(f.id)==='1'),clarityPreview.find(f=>String(f.id)==='1')];
const claritySaved=clarityTargets.map(f=>structuredClone(f.analysis.whole_fish_feature_measurements));
for(const target of clarityTargets){target.analysis.whole_fish_feature_measurements.mask_metadata.clipped=true;target.analysis.whole_fish_feature_measurements.features.size.measurement_reliable=false;}
renderMaskPreview();await delay(20);
checks.clippedMeasurementReasonVisible=panel.textContent.includes('fish is clipped')&&panel.querySelector('.vf-unavailable')!==null&&(uploadMaskPreview.measurementLabels||[]).length===0;
clarityTargets.forEach((target,index)=>target.analysis.whole_fish_feature_measurements=structuredClone(claritySaved[index]));
for(const target of clarityTargets)target.analysis.whole_fish_feature_measurements.features.size.measurement_method='whole_fish_native_centerline_normals_v1';
renderMaskPreview();await delay(20);
checks.retiredWidthRequiresReanalysis=panel.textContent.includes('retired measurement method')&&(uploadMaskPreview.measurementLabels||[]).length===0;
clarityTargets.forEach((target,index)=>target.analysis.whole_fish_feature_measurements=claritySaved[index]);
renderMaskPreview();
checks.inspectionViewsDoNotChangeGrades=resultGrade(fish[0])===clarityGrade&&JSON.stringify(resultDatasets.upload.rows)===clarityAnalysis;
window.__clarityScreenshotMode=async mode=>{elements.maskPreviewMeasurements.checked=mode==='mask';elements.maskPreviewBrightness.checked=false;await claritySet(mode);host.scrollIntoView({block:'end'});return true;};
'''
browser.EXERCISE=browser.EXERCISE.replace('// Exercise live button wiring',extra+'\n// Exercise live button wiring')


if __name__=='__main__':browser.main()
