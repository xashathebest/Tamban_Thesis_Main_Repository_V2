"""Real Chrome DOM checks; synthetic evidence, no inference or review writes."""
from copy import deepcopy
import json

import anatomical_debug_browser_smoke as browser
from test_feature_monitor import monitor_event

original_specimen = browser.specimen


def specimen():
    data = original_specimen()
    monitored = monitor_event()
    # Preserve the source fixture's identities/geometry for existing viewers.
    data['fish'][0]['analysis'].update(deepcopy(monitored['analysis']))
    data['fish'][0]['quality'] = 'Class B'
    data['fish'][0]['quality_confidence'] = .825
    return data


browser.specimen = specimen
browser.OUTPUT = browser.ROOT/'results/qa/feature_monitor_20261112'
browser.EXERCISE = r'''(async()=>{
const checks={}, delay=ms=>new Promise(r=>setTimeout(r,ms));
await delay(120);
checks.moduleLoaded=typeof TambanFeatureMonitor==='object';
selectedView='live';showView('live');toggleUpload(true);
const canvas=document.createElement('canvas');canvas.width=500;canvas.height=300;
const pen=canvas.getContext('2d');pen.fillStyle='#e9eff1';pen.fillRect(0,0,500,300);
selectedUpload=new File(['display fixture'],'feature-monitor.png',{type:'image/png'});
elements.uploadImage.src=canvas.toDataURL();elements.uploadImage.classList.remove('hidden');
const data=structuredClone(window.__associationFixture), fish=data.fish;
const render=(source,scope,rows=fish)=>{
  resultsSource=source;resultsFilter='All';recentHistoryKey=null;
  renderResultsDashboard(rows,{source,scope,complete:true,metadata:{source_name:source==='upload'?'Monitor photo fixture':'Live camera fixture'}});
  updateUploadControls();
};
render('upload','monitor-photo');mountResultsDashboard(true);
checks.monitorVisible=document.querySelector('#feature-monitor').getBoundingClientRect().width>0&&document.querySelector('#upload-workspace-results').getAttribute('aria-hidden')==='false';
checks.overviewSixFeatures=document.querySelectorAll('#feature-monitor .fm-overview-card').length===6;
checks.overviewUsesActualEvidence=document.querySelector('#feature-monitor [data-feature="color"] .fm-used').textContent===`1 / ${fish.length} used`;
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;await delay(40);
let card=document.querySelector('.result-fish-card[data-inspection-fish-id="'+fish[0].id+'"]');card.open=true;await delay(40);
const monitor=card.querySelector('.feature-monitor-fish');
checks.threeStages=monitor.querySelectorAll('.fm-matrix thead th').length===5;
checks.sixFeatureRows=monitor.querySelectorAll('.fm-matrix tbody tr').length===6;
checks.colorApplied=monitor.querySelector('.fm-matrix [data-feature="color"]').textContent.includes('Active');
checks.failedCalibrationVisible=monitor.querySelector('.fm-feature-detail[data-feature="size"] summary').textContent.includes('calibration failed');
checks.lazyDetails=monitor.querySelectorAll('.fm-feature-body').length===0;
for(const name of ['size','color','texture','crack','sam'])monitor.querySelector(`.fm-feature-detail[data-feature="${name}"]`).open=true;
await delay(50);
checks.geometryFigure=!!monitor.querySelector('.fm-geometry svg');
checks.maskedColorEvidence=monitor.querySelectorAll('.fm-color-evidence meter').length>0;
checks.actualWeightsVisible=monitor.textContent.includes('Applied mixture weight')&&monitor.textContent.includes('6.25%');
checks.calculationSeparateFromCalibration=monitor.querySelector('.fm-matrix [data-feature="crack"]').textContent.includes('✓ Yes')&&monitor.querySelector('.fm-matrix [data-feature="crack"]').textContent.includes('— No');
checks.legacyTextureScopeExplained=monitor.textContent.includes('separate Body-window texture protocol');
checks.noGradeChangeClaim=monitor.textContent.includes('Supporting evidence used · grade unchanged');
// Select an overlay through the exact callback wired into the real result card.
let inspectCall=null;const savedZoom=openFishZoom;
openFishZoom=async(...args)=>{inspectCall=args;};
monitor.querySelector('.fm-feature-detail[data-feature="size"] button').click();
checks.overlayWired=inspectCall?.[3]?.layers?.measurements===true&&inspectCall?.[2]?.id===fish[0].id;
openFishZoom=savedZoom;
render('upload','monitor-photo');await delay(30);
checks.disclosureSurvivesRefresh=document.querySelector('.fm-feature-detail[data-feature="color"]').open;
// Video completion and camera updates use the same result path and replace old state.
render('upload','monitor-video',[...fish, {...structuredClone(fish[0]),id:99}]);
checks.videoRefresh=document.querySelector('#feature-monitor .fm-source').textContent.includes(`${fish.length+1} fish`);
render('live','monitor-live',[fish[0]]);
checks.liveRefresh=document.querySelector('#feature-monitor .fm-source').textContent.includes('Live camera fixture · 1 fish');
// Inject a genuine producer/scorer contradiction. It must be surfaced, not counted.
const broken=structuredClone(fish[0]);broken.analysis.body_feature_measurements.features.texture.measurement_reliable=false;
render('upload','monitor-conflict',[broken]);mountResultsDashboard(true);
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;await delay(30);
card=document.querySelector('.result-fish-card');card.open=true;await delay(30);
checks.inconsistencyVisible=card.querySelector('.fm-alert')?.textContent.includes('matching Body measurement protocol');
checks.errorNotCounted=document.querySelector('#feature-monitor [data-feature="texture"] .fm-used').textContent==='0 / 1 used';
checks.inconsistentApplicationLabeled=card.querySelector('.fm-matrix [data-feature="texture"]').textContent.includes('Reported');
checks.emptyAnalysisClearsOldState=(()=>{render('upload','monitor-empty',[]);return document.querySelector('#feature-monitor .fm-source').textContent.includes('0 fish')&&document.querySelector('#feature-monitor [data-feature="color"] .fm-used').textContent==='0 / 0 used';})();
// Restore the normal state for desktop/mobile screenshots and containment checks.
render('upload','monitor-final',[fish[0]]);mountResultsDashboard(true);
for(const group of document.querySelectorAll('.result-grade-group'))group.open=true;await delay(30);
card=document.querySelector('.result-fish-card');card.open=true;await delay(30);
window.__debugScreenshot=()=>{if(innerWidth<900&&getComputedStyle(document.querySelector('.fm-matrix thead')).position!=='static')throw Error('Mobile stage headers hidden');document.querySelector(innerWidth<900?'.feature-monitor-fish':'#feature-monitor').scrollIntoView({block:'start'});return true;};
window.__clearDebugForNewAnalysis=()=>{render('upload','monitor-clear',[]);return document.querySelector('#feature-monitor .fm-source').textContent.includes('0 fish');};
return {checks,scope:'Chrome DOM with software evidence; image/video/live update paths; no neural inference or persisted reviews'};
})()'''


if __name__ == '__main__':
    browser.main()
