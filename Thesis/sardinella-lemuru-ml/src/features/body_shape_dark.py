"""Explicit shape and dark-pixel hypotheses; no inferred defect ground truth."""
from __future__ import annotations

import cv2
import numpy as np

from src.features.fish_surface import pixel_runs


def profile_shape_descriptors(position, width, lower, upper):
    """Compare central Body sections with both shoulders, independent of size.

    Shoulders mean 10–25% and 75–90% of the observed Body extent. These are
    sampling windows, not anatomical landmarks or grading thresholds. A
    straight-axis profile cannot establish which side is the anatomical belly.
    """
    position,width,lower,upper=map(lambda a:np.asarray(a,dtype=float),(position,width,lower,upper))
    left=(position>=.10)&(position<=.25);right=(position>=.75)&(position<=.90)
    middle=(position>=.35)&(position<=.65)
    if not all(region.any() for region in (left,right,middle)):
        return {}, {"status":"unavailable","reason":"body_shoulder_sections_unavailable"}
    l,r=float(np.median(width[left])),float(np.median(width[right]))
    reference=(l+r)/2.;central=float(np.median(width[middle]))
    shoulder_x=np.array([np.median(position[left]),np.median(position[right])])
    baseline=np.interp(position,shoulder_x,[l,r])
    mid=(position>=shoulder_x[0])&(position<=shoulder_x[1])
    positive=np.maximum(width[mid]-baseline[mid],0)
    side_residuals=[];side_straightness=[]
    for side in (lower,upper):
        fitted=np.polyval(np.polyfit(position[mid],side[mid],1),position[mid])
        side_straightness.append(float(np.sqrt(np.mean((side[mid]-fitted)**2))/reference))
        endpoints=np.array([np.median(side[left]),np.median(side[right])])
        chord=np.interp(position[mid],shoulder_x,endpoints)
        sign=-1 if len(side_residuals)==0 else 1
        side_residuals.append(float(np.quantile(np.maximum(sign*(side[mid]-chord),0),.9)/reference))
    values={"body_central_to_shoulders_ratio":central/reference,
            "body_positive_bulge_area_fraction":float(positive.sum()/width[mid].sum()),
            "body_max_side_bulge_to_shoulder_width":max(side_residuals),
            "body_side_straightness_residual":float(np.mean(side_straightness)),
            "body_shoulder_width_px":reference,
            "body_central_width_px":central}
    return values,{"status":"measured","sampling_windows":{"shoulders":[[.10,.25],[.75,.90]],"middle":[.35,.65]},
        "shoulder_widths_px":[l,r],"central_width_px":central,
        "side_bulge_ratios":side_residuals,"anatomical_belly_side":"unknown",
        "normalized_positions":position.tolist(),"widths_px":width.tolist(),
        "shoulder_baseline_widths_px":baseline.tolist(),
        "interpretation":"Shape of the observed Body mask; a bulge does not establish a defect or grade."}


def dark_region_candidates(image_rgb, interior_mask):
    """Owned-pixel Otsu partition; dark scales/shadows remain possible causes.

    The threshold is estimated from this Body's luminance histogram without
    using its grade. No constant darkness cutoff is asserted to define a crack.
    """
    image=np.asarray(image_rgb);mask=np.asarray(interior_mask,dtype=bool)
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3 or mask.shape!=image.shape[:2]:
        raise ValueError("Dark-region extraction requires matching uint8 RGB and interior mask.")
    result={"status":"unavailable","method":"owned_body_otsu_dark_partition_v1",
            "used_for_grading":False,"confirmed_defect_count":None,"values":{},
            "reason":"insufficient_luminance_variation","candidates":[],
            "limitations":"Dark pixels can be scales, shadows, drying discoloration, background leakage, or openings. The mask does not confirm cracks, belly location, or defect absence."}
    gray=np.rint(image[...,0]*.2126+image[...,1]*.7152+image[...,2]*.0722).astype(np.uint8)
    samples=gray[mask]
    if len(samples)<2 or np.ptp(samples)==0:return result
    threshold,_=cv2.threshold(samples.reshape(-1,1),0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    dark=mask&(gray<=threshold);light=mask&~dark
    if not dark.any() or not light.any():return result
    n,labels,stats,_=cv2.connectedComponentsWithStats(dark.astype(np.uint8),connectivity=8)
    areas=stats[1:,cv2.CC_STAT_AREA]
    # Keep every component in the mask and summary; bound verbose location
    # metadata to the largest 64 so speckled high-resolution images stay usable.
    order=np.argsort(-areas,kind="stable")[:64]+1
    candidates=[]
    for identity in order:
        x,y,w,h,area=(int(v) for v in stats[identity])
        candidates.append({"bbox":[x,y,x+w,y+h],"area_px":area,
                           "status":"dark_region_unconfirmed_cause","confirmed_defect":False})
    darkness=float(samples.mean()-gray[dark].mean())/255.
    fraction=float(dark.sum()/mask.sum())
    result.update(status="measured_candidates",reason="pixel_partition_not_defect_confirmation",
        values={"dark_fraction":fraction,"dark_component_count":int(n-1),
                "largest_dark_component_fraction":float(areas.max()/mask.sum()),
                "mean_dark_to_body_contrast":darkness,
                "dark_light_mean_separation":float((gray[light].mean()-gray[dark].mean())/255.),
                "otsu_threshold_luminance":float(threshold/255.)},
        candidates=candidates,location_list_truncated=len(areas)>64,
        binary_mask={"encoding":"row_runs","shape":list(mask.shape),"runs":pixel_runs(dark)})
    return result
