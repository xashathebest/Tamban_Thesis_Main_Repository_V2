"""Run synthetic interventions using the V2 loaded policy with its unmodified weights."""
from ablation import out,controlled,csv
from dataclasses import replace
from src.inference.supporting_feature_fusion import apply_supporting_fusion,load_supporting_fusion_config
from src.inference.grading_policy import GradingPolicy

config=load_supporting_fusion_config()
def test_case(family,remove):
    inputs,names,opts=controlled(family)
    # Use an already supported Model 2 result, including for texture and size.
    # Vary only availability, under the original conservative assisted policy.
    observation,damage,metadata,source=inputs
    observation.analysis["feature_fusion"]["primary_anatomical"]["scores"]={"Class A":.84,"Class B":.12,"Class C":.09,"Rejected":0.}
    observation.analysis["reason_codes"]=["GR_CONFIDENT"]
    observation=replace(observation,quality="Class A",quality_confidence=.84)
    if family=='size':
        # The active calibration uses the measured torso on a clipped specimen.
        # Do not mix those measurements with complete whole-fish geometry.
        whole=observation.analysis['whole_fish_feature_measurements']
        whole['features']['size'].update(measurement_reliable=False,raw_measurements={})
        whole['mask_metadata']['clipped']=True
        opts={}
        from src.inference.scoped_body_geometry import measure_visible_torso
        from src.inference.preprocessing import CropBounds
        import cv2,numpy as np
        mask=np.zeros((100,250),np.uint8)
        cv2.ellipse(mask,(125,50),(110,19),0,0,360,1,cv2.FILLED)
        ctx={**source,'parent_track_id':observation.track_id,'source':'mobilesam_exclusive_body_roi_pixels',
             'feature_pixels_reliable':True,'body_window_complete':True,'body_window_clipped':True,
             'clipped':True,'native_pixels_modified':False}
        observation.analysis["scoped_body_geometry"]=measure_visible_torso(mask.astype(bool),ctx,CropBounds(0,0,250,100))
        observation.analysis["body_feature_measurements"]={"mask_metadata":ctx}
    cfg=replace(config,comparison_features=tuple(n for n in names if not remove or n!=family),**opts)
    return apply_supporting_fusion(observation,damage,metadata,cfg,GradingPolicy(),source_context=source)
with (out/'FEATURE_ABLATION_RESULTS.csv').open('a',newline='') as f:
    w=csv.writer(f)
    for family in ('size','crack','color','texture'):
        result=test_case(family,False)
        alternative=test_case(family,True)
        report=result.analysis['supporting_feature_fusion']
        feature=report['components'][family]
        print(family,feature['eligible'],feature['applied_weight'],feature['exclusion_reason'])
        w.writerow(['synthetic_active_weights',family,report['configuration']['weight_profile'],'+'.join(controlled(family)[1]),
            feature['configured_weight'],feature['effective_weight'],feature['applied_weight'],result.quality or 'Ungraded',
            alternative.quality or 'Ungraded',result.quality!=alternative.quality,result.quality_confidence,
            alternative.quality_confidence,(feature.get('actual_influence') or {}).get('final_class_support_delta'),
            feature['exclusion_reason'] or 'policy behavior only'])
