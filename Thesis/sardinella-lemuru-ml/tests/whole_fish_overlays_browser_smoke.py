"""Native-pixel Chrome checks using the actual new CSV20 API response."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'results/qa/whole_fish_overlays_20261116'
os.environ['TAMBAN_CSV20_EVIDENCE'] = str(OUT/'repaired')
os.environ['TAMBAN_CSV20_BROWSER_OUTPUT'] = str(OUT/'browser')
import csv20_browser_smoke as original

browser = original.browser
ADDITIONAL = r'''
const visualSource=maskPreviewSource(uploadMaskPreview.data),visualEntry=maskPreviewEntries(uploadMaskPreview.data).find(e=>String(e.id)===String(entry.id));
const nativePixels=visualSource.width*visualSource.height;
const bitmap=record=>{const mask=new Uint8Array(nativePixels);for(const [y,left,right] of record.support_runs||[])mask.fill(1,y*visualSource.width+left,y*visualSource.width+right);return mask;};
const whole=TambanViewerFeatures.fishRegion(visualEntry,visualSource),bodyRegion=visualEntry.analysis.body_window_overlay;
const wholeBits=bitmap(whole),bodyBits=bitmap(bodyRegion),candidateBits=new Uint8Array(nativePixels);
for(const c of crackOverlayEvidence(visualEntry,visualSource).candidates)for(const [y,left,right] of c.support_runs||[])candidateBits.fill(1,y*visualSource.width+left,y*visualSource.width+right);
checks.defaultColorRegionIsFullFish=TambanViewerFeatures.get('upload').colorMode==='fish';
checks.primaryMaskIsWholeSilhouette=whole.visual_pixel_count>bodyRegion.sample_pixel_count*2&&whole.display_only===true;
const featureSnapshot=JSON.stringify(fish.map(f=>f.analysis.body_feature_measurements.features));
elements.maskPreviewZoom.value='2'; // Request the native raster for exact pixel comparisons.
elements.maskPreviewModel1.checked=false;elements.maskPreviewModel2.checked=false;elements.maskPreviewBoxes.checked=false;
elements.maskPreviewShow.checked=false;elements.maskPreviewCracks.checked=false;elements.maskPreviewMeasurements.checked=false;elements.maskPreviewBrightness.checked=false;
TambanViewerFeatures.get('upload').texture=false;renderMaskPreview();
checks.canvasUsesNativeCoordinates=pen.canvas.width===visualSource.width&&pen.canvas.height===visualSource.height;
const originalPixels=pen.getImageData(0,0,visualSource.width,visualSource.height).data;
const changes=()=>{const p=pen.getImageData(0,0,visualSource.width,visualSource.height).data;let inside=0,outside=0,beyondBody=0,beyondCandidates=0;
 for(let i=0;i<nativePixels;i++)if(p[i*4]!==originalPixels[i*4]||p[i*4+1]!==originalPixels[i*4+1]||p[i*4+2]!==originalPixels[i*4+2]){if(wholeBits[i])inside++;else outside++;if(!bodyBits[i])beyondBody++;if(!candidateBits[i])beyondCandidates++;}
 return {inside,outside,beyondBody,beyondCandidates};};
elements.maskPreviewShow.checked=true;renderMaskPreview();const primaryChanges=changes();
checks.wholeSelectionDoesNotSpill=primaryChanges.outside===0&&primaryChanges.beyondBody>0;
elements.maskPreviewShow.checked=false;elements.maskPreviewBrightness.checked=true;renderMaskPreview();const colorChanges=changes();
checks.fullColorPreviewReachesBeyondBody=colorChanges.beyondBody>0&&colorChanges.outside===0;
elements.maskPreviewBrightness.checked=false;elements.maskPreviewCracks.checked=true;
const savedStroke=proto.stroke;let redSuspected=false;
proto.stroke=function(...args){if(this===pen&&this.strokeStyle==='#ff7f8f'&&this.getLineDash().length)redSuspected=true;return savedStroke.apply(this,args);};
renderMaskPreview();proto.stroke=savedStroke;const crackChanges=changes();
checks.cracksUseLightDashedRed=redSuspected;
checks.cracksDoNotTintWholeFish=crackChanges.inside>0&&crackChanges.outside===0&&crackChanges.beyondCandidates===0;
// Presentation fixture only: no validated damage is asserted for this photo.
const demo=document.createElement('canvas');demo.width=visualSource.width;demo.height=visualSource.height;const demoPen=demo.getContext('2d');let strongSolid=false;
proto.stroke=function(...args){if(this===demoPen&&this.strokeStyle==='#e51b36'&&!this.getLineDash().length)strongSolid=true;return savedStroke.apply(this,args);};
const demoEvidence=crackOverlayEvidence(visualEntry,visualSource);drawInspectionCracks(demoPen,{...demoEvidence,candidates:[{...demoEvidence.candidates[0],status:'Validated'}]},3,12,null,{style:'outline'});proto.stroke=savedStroke;
checks.syntheticValidatedStyleUsesStrongSolidRed=strongSolid;
elements.maskPreviewCracks.checked=false;TambanViewerFeatures.get('upload').texture=true;renderMaskPreview();const textureChanges=changes();
checks.textureUsesWholeFishContext=textureChanges.beyondBody>0&&textureChanges.outside===0;
TambanViewerFeatures.get('upload').texture=false;elements.maskPreviewMeasurements.checked=true;renderMaskPreview();const measurementChanges=changes();
checks.measurementsStayOnSelectedFish=measurementChanges.inside>0&&measurementChanges.outside===0;
checks.ratioLabelsAreOutsideTheAnatomy=[...document.querySelectorAll('.vf-ratio-label:not([hidden])')].some(e=>e.textContent.includes('Body H/W')&&e.textContent.includes('W/L'));
checks.featureValuesUnchangedByVisuals=featureSnapshot===JSON.stringify(fish.map(f=>f.analysis.body_feature_measurements.features));
const probe=wholeBits.findIndex((v,i)=>v&&!bodyBits[i]),probeBounds=pen.canvas.getBoundingClientRect();
const hit=selectMaskPreviewPoint({clientX:probeBounds.left+(probe%visualSource.width+.5)*probeBounds.width/visualSource.width,clientY:probeBounds.top+(Math.floor(probe/visualSource.width)+.5)*probeBounds.height/visualSource.height},{ignoreCracks:true});
checks.selectionUsesFullFishBeyondBody=String(hit?.id)===String(visualEntry.id);
window.__wholeFishPixelEvidence={wholePixels:whole.visual_pixel_count,bodyPixels:bodyRegion.sample_pixel_count,primaryChanges,colorChanges,crackChanges,textureChanges,measurementChanges};
elements.maskPreviewZoom.value='1';elements.maskPreviewShow.checked=true;elements.maskPreviewCracks.checked=true;elements.maskPreviewBrightness.checked=true;renderMaskPreview();
'''
marker = 'const exported=fish.map(resultExportRecord);'
assert browser.EXERCISE.count(marker) == 1
browser.EXERCISE = browser.EXERCISE.replace(marker, ADDITIONAL+'\n'+marker).replace('return {checks,summary,csvBytes:', 'return {checks,wholeFishPixels:window.__wholeFishPixelEvidence,summary,csvBytes:')

if __name__ == '__main__':
    browser.main()
