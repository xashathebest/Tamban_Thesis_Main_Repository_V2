"""Real Chrome layout regression while the analysis status changes."""
import viewer_features_browser_smoke as features

browser = features.browser
browser.OUTPUT = browser.ROOT/'results/qa/speed_layout_20261112/ui'
exercise = browser.EXERCISE
extra = r'''
function checkDatasetLayout() {
 const dataset=document.querySelector('.learning-upload-options'),summary=dataset.querySelector('summary');
 const save={busy:uploadInFlight,status:elements.uploadStatus.textContent,button:elements.analyze.textContent};
 const phases=[];
 for(const busy of [false,true,false]){
  uploadInFlight=busy;elements.analyze.classList.toggle('is-analyzing',busy);
  elements.analyze.textContent=busy?'Analyzing…':'Run analysis';
  elements.uploadStatus.textContent=busy?'Analyzing crowded fish… 123.4s':(phases.length?'Analysis completed in 8.4s · segmentation and anatomy available':'Ready');
  updateUploadControls();
  const a=summary.getBoundingClientRect(),b=elements.analyze.getBoundingClientRect(),p=elements.uploadDropZone.getBoundingClientRect();
  phases.push({x:a.x,y:a.y,width:a.width,height:a.height,buttonY:b.y,pickerHeight:p.height});
 }
 const close=(a,b)=>Math.abs(a-b)<1;
 const stable=phases.every(p=>close(p.x,phases[0].x)&&close(p.y,phases[0].y)&&close(p.height,phases[0].height)&&close(p.pickerHeight,phases[0].pickerHeight));
 const sameRow=phases.every(p=>close(p.y,p.buttonY));
 dataset.open=true;
 const panel=dataset.querySelector('.learning-options-panel'),pr=panel.getBoundingClientRect(),sr=summary.getBoundingClientRect();
 const floating=close(sr.y,phases[0].y)&&panel.getBoundingClientRect().height>=180;
 const usable=pr.left>=0&&pr.right<=innerWidth&&pr.bottom<=innerHeight;
 const active=!document.getElementById('learning-dataset-split').disabled;
 dataset.open=false;uploadInFlight=save.busy;elements.uploadStatus.textContent=save.status;elements.analyze.textContent=save.button;elements.analyze.classList.toggle('is-analyzing',save.busy);updateUploadControls();
 if(!stable||!sameRow||!floating||!usable||!active)throw Error(JSON.stringify({width:innerWidth,stable,sameRow,floating,usable,active,phases,panel:[pr.x,pr.y,pr.width,pr.height]}));
 return {datasetStableDuringAnalysis:stable,datasetAlongsideAnalyze:sameRow,datasetPanelDoesNotMoveToolbar:floating,datasetPanelWithinViewport:usable,datasetInputsUsable:active};
}
Object.assign(checks,checkDatasetLayout());
window.__debugScreenshot=()=>{checkDatasetLayout();elements.uploadDropZone.scrollIntoView({block:'start'});return true;};
'''
browser.EXERCISE=exercise.replace('return {checks,debug:',extra+'\nreturn {checks,debug:')

if __name__=='__main__':
    browser.main()
