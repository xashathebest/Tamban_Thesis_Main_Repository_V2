"""Chrome proof that actual class distributions and failed gates remain visible."""
import json
from pathlib import Path
import whole_fish_measurements_browser_smoke as current

browser=current.browser
base=current.specimen
root=Path(__file__).resolve().parents[1]
calibrations=json.loads((root/'configs/supporting_feature_calibration.json').read_text(encoding='utf-8'))['features']


def specimen():
    value=base();first=value['fish'][0];whole=first['analysis']['whole_fish_feature_measurements']
    components={}
    for name,calibration in calibrations.items():
        measured=whole['calibration_features'].get(name,{})
        components[name]={**measured,'configured_weight':.15 if name=='size' else .05,'effective_weight':0.,
            'calibration_validated':False,'eligible':False,'used_in_final_decision':False,
            'reason':'class_calibration_failed_acquisition_holdout_validation','class_evidence':{},
            'class_reference_ranges':calibration['class_reference_ranges'],'label_scope':calibration['label_scope'],
            'calibration_validation':calibration.get('validation_metrics'),
            'calibration_failure_reasons':calibration['validation_failure_reasons'],'normalization':whole['normalization']}
    first['analysis']['supporting_feature_fusion']={'contribution_applied':False,'components':components,
        'original_grade':'Class B','final_grade':'Class B','reason':'model_only_all_supporting_features_excluded'}
    return value


browser.specimen=specimen
browser.OUTPUT=root/'results/qa/whole_fish_calibration_20261117/browser'
extra=r'''
const referencePanel=document.createElement('div');
TambanFeatureMonitor.renderFish(referencePanel,fish[0]);
for(const detail of referencePanel.querySelectorAll('details.fm-feature-detail')){detail.open=true;detail.dispatchEvent(new Event('toggle'));}
checks.actualWholeFishGradeDistributionsVisible=['Class A','Class B','Class C','Rejected'].every(grade=>referencePanel.textContent.includes(grade))&&referencePanel.textContent.includes('5th percentile')&&referencePanel.textContent.includes('Source groups');
checks.failedStatisticalGateIsExplained=referencePanel.textContent.includes('validation improvement not statistically demonstrated');
checks.failedCalibrationsAreNotShownAsApplied=TambanFeatureMonitor.stateForFish(fish[0]).features.filter(f=>['size','crack','color','texture'].includes(f.name)).every(f=>f.applied===false&&f.validated===false);
checks.normalizationProtocolVisible=referencePanel.textContent.includes('whole_fish_128px_relative_exposure_v1');
'''
browser.EXERCISE=browser.EXERCISE.replace('// Exercise live button wiring',extra+'\n// Exercise live button wiring')


if __name__=='__main__':browser.main()
