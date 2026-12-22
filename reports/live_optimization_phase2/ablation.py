"""Synthetic intervention tests. Run in the application directory."""
import csv,sys
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
from test_assisted_feature_grading import evidence,score,WHOLE_METHODS

out=Path(__file__).resolve().parent
def controlled(family):
    opts={}
    names=(family,)
    inputs=evidence()
    if family=='crack':
        whole=inputs[0].analysis['whole_fish_feature_measurements']
        whole['surface_evidence']={'locations':[dict(estimated_length_px=63,skeleton_length_px=64,
            area_px=170,elongation=10,original_rgb_support_fraction=.90,original_rgb_contrast_255=29)]}
        names=('crack','texture')
    elif family=='size':
        inputs=evidence(scores=(.27,.28,.47,0.),body='Class C')
        whole=inputs[0].analysis['whole_fish_feature_measurements']
        whole['mask_metadata']['clipped']=False
        whole['features']['size'].update(measurement_reliable=True,raw_measurements=dict(fish_length_px=100.,max_body_width_px=25.,
            anatomical_width_to_length_ratio=.25,anatomical_height_to_width_ratio=4.))
        opts['size_references']={'methods': {WHOLE_METHODS['size']:{'metric':'anatomical_width_to_length_ratio',
            'q25':.12,'q75':.22,'independent_acquisition_groups':10}}}
        names=('size','color')
    elif family=='texture':
        inputs=evidence(baseline='Class A',scores=(.77,.28,.12,0.))
    return inputs,names,opts

with (out/'FEATURE_ABLATION_RESULTS.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow('experiment feature profile requested_families configured effective applied with_grade without_grade changed support_with support_without decision_class_support_delta validation'.split())
    for family in ('size','crack','color','texture'):
        inputs,names,opts=controlled(family)
        result=score(inputs,names,**opts)
        report=result.analysis['supporting_feature_fusion']
        feature=report['components'][family]
        assert feature['eligible'] and feature['used_in_final_decision'] and feature['applied_weight']>0
        alternative=score(controlled(family)[0],tuple(n for n in names if n!=family),**opts)
        assert feature['actual_influence']['grade_without_feature']==(alternative.quality or 'Ungraded')
        w.writerow(['synthetic_assisted',family,report['configuration']['weight_profile'],'+'.join(names),
            feature['configured_weight'],feature['effective_weight'],feature['applied_weight'],result.quality,
            alternative.quality or 'Ungraded',result.quality!=alternative.quality,result.quality_confidence,
            alternative.quality_confidence,feature['actual_influence']['final_class_support_delta'],'policy behavior only'])

