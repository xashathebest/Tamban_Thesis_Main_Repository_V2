"""Chrome checks of photo/camera feature controls and actual canvas pixels."""
import base64
from copy import deepcopy
import cv2
import numpy as np
import anatomical_debug_browser_smoke as browser
from src.inference.body_feature_measurements import measure_body_window
from src.inference.body_visualization import publish_body_visualizations
from src.inference.preprocessing import CropBounds

original_specimen=browser.specimen


def specimen():
    data=original_specimen()
    frame=np.full((300,500,3),(90,80,60),np.uint8)
    roi=frame[45:105,50:200];mask=np.zeros((60,150),bool);mask[10:51,15:136]=True
    roi[mask]=(180,110,30)
    cv2.line(roi,(35,30),(110,30),(25,25,25),3)
    body=measure_body_window(roi,mask,{'parent_track_id':1,'feature_pixels_reliable':True,'native_pixels_modified':False,
        'body_window_complete':True,'body_window_clipped':False})
    first=data['fish'][0]
    from src.inference.feature_pixels import mask_runs
    segmentation=first.get('segmentation') or first['analysis'].get('segmentation')
    whole=np.zeros(frame.shape[:2],np.uint8)
    cv2.fillPoly(whole,[np.asarray(p,np.int32) for p in segmentation['mask_overlay']['contours']],1)
    segmentation['mask_overlay'].update(parent_track_id=1,support_runs=mask_runs(whole.astype(bool)),
        visual_pixels_exclusive=True,display_only=True,scope='whole_fish_sam_visual_context')
    first['analysis']['segmentation']=segmentation
    first['analysis'].update(body_feature_measurements=body)
    first['analysis'].update(publish_body_visualizations(body,CropBounds(50,45,200,105),'native-source',1,image_bgr=roi,body_mask=mask))
    first['quality']='Class B'
    ok,png=cv2.imencode('.png',frame);assert ok
    data['preview_image']='data:image/png;base64,'+base64.b64encode(png).decode()
    return data


Base=browser.StaticFrontend


class ViewerFrontend(Base):
    def do_GET(self):
        path=self.path.split('?',1)[0]
        if path.startswith('/assets/feature-guides/'):
            name=path.rsplit('/',1)[-1]
            file=browser.ROOT/'frontend/feature-guides'/name
            if file.suffix!='.png' or not file.is_file(): self.send_error(404);return
            data=file.read_bytes();self.send_response(200);self.send_header('Content-Type','image/png');self.end_headers();self.wfile.write(data);return
        super().do_GET()


browser.StaticFrontend=ViewerFrontend
browser.specimen=specimen
browser.OUTPUT=browser.ROOT/'results/qa/features1_20261115/browser'
browser.EXERCISE=r'''(async()=>{
const checks={},fixture=structuredClone(window.__associationFixture),delay=ms=>new Promise(r=>setTimeout(r,ms));
const requests=[];window.fetch=async url=>{requests.push(String(url));throw Error('No inference allowed in display-only smoke');};
toggleUpload(true);selectedUpload=new File(['fixture'],'viewer-features.png',{type:'image/png'});
elements.uploadImage.src=fixture.preview_image;elements.uploadImage.classList.remove('hidden');
const file=selectedUpload,fish=fixture.fish.map(f=>({...f,analysis:{...f.analysis,segmentation:f.segmentation}}));
resultsSource='upload';renderResultsDashboard(fish,{source:'upload',complete:true,scope:'feature-controls',metadata:{source_name:file.name}});
mountResultsDashboard(true);rememberMaskPreviewAnalysis({fish,segmentation_preview:fixture},file);
await acceptAutomaticMaskPreview({fish,segmentation_preview:fixture},file);updateUploadControls();await delay(80);
const host=document.querySelector('[data-viewer-features="upload"]');
const panel=document.getElementById('vf-upload-evidence');panel.open=true;
checks.photoControlsVisible=host.getBoundingClientRect().width>0&&host.querySelectorAll('[data-layer]').length===4;
checks.cameraControlsPresent=document.querySelector('[data-viewer-features="live"]').querySelectorAll('[data-layer]').length===4;
const select=host.querySelector('.vf-select');select.value='1';select.dispatchEvent(new Event('change'));
const beforeRequests=requests.length,originalGrade=resultGrade(fish[0]),originalScore=fish[0].quality_confidence;
host.querySelector('[data-layer="cracks"]').click();await delay(80);
checks.crackControlActivates=elements.maskPreviewCracks.checked&&host.querySelector('[data-layer="cracks"]').getAttribute('aria-pressed')==='true';
checks.crackMaskDisplayed=!elements.maskPreviewViewport.classList.contains('hidden')&&panel.textContent.includes('1 localized candidates');
const ctx=elements.maskPreviewCanvas.getContext('2d');
let pixel=ctx.getImageData(120,75,1,1).data;
checks.crackInteriorUnobscured=pixel[0]===25&&pixel[1]===25&&pixel[2]===25;
host.querySelector('[data-layer="cracks"]').click();await delay(30);
host.querySelector('[data-layer="brightness"]').click();await delay(60);
pixel=ctx.getImageData(100,60,1,1).data;
const brightnessPixel=[...pixel];checks.brightnessPreservesOriginalColor=pixel[0]<50&&pixel[1]>110&&pixel[1]<180&&Math.abs(pixel[2]-180)<=1;
const background=ctx.getImageData(10,10,1,1).data;
checks.brightnessExcludesBackground=background[0]===60&&background[1]===80&&background[2]===90;
checks.brightnessReadout=panel.textContent.includes('Brightness')&&panel.textContent.includes('% HSV V');
host.querySelector('[data-layer="measurements"]').click();await delay(60);
checks.measurementsDisplay=elements.maskPreviewMeasurements.checked&&panel.textContent.includes('Body L')&&panel.textContent.includes('Measurements: 1 fish overlays');
host.querySelector('[data-layer="cracks"]').click();await delay(40);
const candidateSelect=panel.querySelector('[aria-label="Surface candidate selection"]');
candidateSelect.value='1:0';candidateSelect.dispatchEvent(new Event('change'));await delay(30);
checks.candidateSelectionShowsSeparateEvidence=uploadMaskPreview.selectedCrack==='1:0'&&panel.textContent.includes('Severity Unassessed')&&!elements.maskPreviewCrackDetails.classList.contains('hidden');
checks.suspectedNeverClaimedAsValidated=panel.querySelector('.vf-candidates').textContent.includes('Suspected')&&!panel.querySelector('.vf-candidates').textContent.includes('Validated');
const zoomBefore=elements.maskPreviewCanvas.toDataURL();elements.maskPreviewZoom.value='2';renderMaskPreview();
checks.zoomRetainsNativeAnnotationCoordinates=elements.maskPreviewCanvas.toDataURL()===zoomBefore&&elements.maskPreviewCanvas.getBoundingClientRect().width>500;
viewerTransforms.upload={x:20,y:-15};renderMaskPreview();
checks.panRetainsNativeAnnotationCoordinates=elements.maskPreviewCanvas.toDataURL()===zoomBefore;
await toggleViewerFullscreen(elements.uploadMediaStage);await delay(60);renderMaskPreview();
checks.fullscreenRetainsNativeAnnotationCoordinates=document.fullscreenElement===elements.uploadMediaStage&&elements.maskPreviewCanvas.toDataURL()===zoomBefore;
await toggleViewerFullscreen(elements.uploadMediaStage);viewerTransforms.upload={x:0,y:0};await delay(60);renderMaskPreview();
const compare=[...host.querySelectorAll('button')].find(b=>b.textContent==='Compare original');compare.click();await delay(30);
pixel=ctx.getImageData(100,60,1,1).data;
checks.originalComparisonIsUnmodified=pixel[0]===30&&pixel[1]===110&&pixel[2]===180;
compare.click();elements.maskPreviewZoom.value='1';renderMaskPreview();
host.querySelector('[data-layer="texture"]').click();await delay(30);
checks.textureShowsSamplingReliability=panel.textContent.includes('insufficient_native_body_resolution_for_128px_protocol');
host.querySelector('[data-layer="texture"]').click();
checks.viewOnlyNoGradeChange=resultGrade(fish[0])===originalGrade&&fish[0].quality_confidence===originalScore;
checks.noInferenceRequests=requests.slice(beforeRequests).every(url=>!url.includes('analyze')&&!url.includes('segment'));
const settings=host.querySelector('.vf-settings');settings.open=true;
await delay(30);const settingRect=settings.querySelector('.vf-settings-body').getBoundingClientRect();
checks.displaySettingsInsideViewport=settingRect.top>=0&&settingRect.left>=0&&settingRect.right<=innerWidth&&settingRect.bottom<=innerHeight;
const mode=settings.querySelector('select');mode.value='outline';mode.dispatchEvent(new Event('change'));await delay(40);
checks.outlineSettingWorks=TambanViewerFeatures.get('upload').style==='outline';
host.querySelector('[data-layer="cracks"]').click();await delay(20);
const colorMode=settings.querySelector('[aria-label="Color evidence display"]');colorMode.value='heatmap';colorMode.dispatchEvent(new Event('change'));await delay(30);
pixel=ctx.getImageData(100,60,1,1).data;
checks.optionalHeatmapIsTransparent=pixel[0]!==pixel[1]&&pixel[0]!==180&&pixel[2]!==180;
const outside=ctx.getImageData(10,10,1,1).data;checks.heatmapExcludesBackground=outside[0]===60&&outside[1]===80&&outside[2]===90;
colorMode.value='sample';colorMode.dispatchEvent(new Event('change'));
mode.value='mask';mode.dispatchEvent(new Event('change'));
host.querySelector('[data-layer="cracks"]').click();await delay(20);
const guide=settings.querySelector('.vf-guide');guide.open=true;await delay(100);
checks.suppliedGuidesLoaded=[...guide.querySelectorAll('img')].length===3&&[...guide.querySelectorAll('img')].every(img=>img.naturalWidth>0);
checks.edgeMapsNotClaimedAsCracks=guide.textContent.includes('NOT cracks')&&guide.textContent.includes('not verified crack labels');
settings.open=false;
// Exercise live button wiring without sending camera/hardware requests.
const live=document.querySelector('[data-viewer-features="live"]');
const changed=[];for(const name of ['toggle-damage-overlays','toggle-measurement-overlays','toggle-fish-brightness']){
 const control=document.getElementById(name);control.click=()=>{control.checked=!control.checked;changed.push(name);};
}
TambanViewerFeatures.update('live',[{...fish[0],track_id:1}]);
latestStatus={active_tracks:[{...fish[0],track_id:1}]};
for(const button of live.querySelectorAll('[data-layer]'))if(button.dataset.layer!=='texture')button.click();await delay(30);
checks.liveButtonsReachActualDisplaySettings=changed.length===3;
const livePanel=live.closest('.fish-media-stage').nextElementSibling;
checks.liveHasMeasuredReadouts=livePanel.textContent.includes('Body L')&&livePanel.textContent.includes('% HSV V');
let snapshot=null;const savedZoom=openFishZoom;openFishZoom=async(...args)=>{snapshot=args;};
latestStatus={active_tracks:[{...fish[0],track_id:1}]};
[...live.querySelectorAll('button')].find(b=>b.textContent==='Inspect snapshot').click();
checks.snapshotUsesRequestedLayers=snapshot?.[3]?.layers?.brightness===true&&snapshot?.[3]?.layers?.measurements===true;openFishZoom=savedZoom;
checks.photoButtonsNotCoveredByCameraControls=[...host.querySelectorAll('[data-layer]')].every(button=>{const r=button.getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return hit===button||button.contains(hit);});
const previewFish=uploadMaskPreview.data.fish.find(f=>f.id===1),savedSurface=previewFish.analysis.body_surface_damage;
previewFish.analysis.body_surface_damage={...savedSurface,status:'not_detected',locations:[]};
renderMaskPreview();
checks.validEmptyEvidenceDistinguished=panel.textContent.includes('No retained candidates in the available observations')&&!panel.textContent.includes('Unavailable —');
previewFish.analysis.body_surface_damage={...savedSurface,frame_id:'stale-frame'};
renderMaskPreview();
checks.staleEvidenceExplained=panel.textContent.includes('Unavailable — Fish #1: Matching original-image frame')&&!panel.textContent.includes('No retained candidates');
previewFish.analysis.body_surface_damage=savedSurface;renderMaskPreview();
window.__debugScreenshot=()=>{host.scrollIntoView({block:'end'});return true;};
window.__clearDebugForNewAnalysis=()=>{clearUploadAnalysisState();return elements.maskPreviewViewport.classList.contains('hidden')&&!panel.textContent.includes('localized candidates')&&!panel.textContent.includes('Body L')&&!panel.querySelector('.vf-candidates')&&compare.getAttribute('aria-pressed')==='false';};
return {checks,debug:{brightnessPixel,photoStatus:panel.textContent,maskStatus:elements.maskPreviewStatus.textContent,source:maskPreviewSource(uploadMaskPreview.data),image:[uploadMaskPreview.image?.naturalWidth,uploadMaskPreview.image?.naturalHeight],canvas:[elements.maskPreviewCanvas.width,elements.maskPreviewCanvas.height],bodyFrame:fish[0].analysis.body_surface_damage?.frame_id,cracks:uploadMaskPreview.data?maskPreviewEntries(uploadMaskPreview.data).map(e=>({id:e.id,frame:e.analysis.body_surface_damage?.frame_id,reason:crackOverlayEvidence(e,maskPreviewSource(uploadMaskPreview.data)).reason})):[]},scope:'Real Chrome canvas with native software evidence; no models, camera access, inference requests or grade changes'};
})()'''


if __name__=='__main__':browser.main()
