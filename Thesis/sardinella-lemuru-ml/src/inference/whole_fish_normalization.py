"""Versioned, label-blind whole-fish descriptors for empirical calibration.

Native display measurements remain intact. Intensity normalization removes a
scalar exposure gain, not an unknown color cast. No per-fish white balancing
is used: it would erase the yellow/brown differences being measured.
"""
import cv2
import numpy as np

from src.features.color import rgb_to_hsv
from src.features.damage import analyze_surface_damage
from src.features.texture import TextureSettings, extract_texture_features
from src.inference.fish_geometry import _aligned_profile


CANONICAL_LENGTH = 128
MIN_EXPOSURE_V90 = .08
NORMALIZATION_ID = 'whole_fish_128px_relative_exposure_v1'
CALIBRATION_METHODS = {name:f'whole_fish_normalized_{name}_v2' for name in ('size','crack','color','texture')}
CALIBRATION_METHODS['size'] = 'whole_fish_normalized_size_v3'
CALIBRATION_METRICS = {
    'size':['anatomical_width_to_length_ratio','anatomical_height_to_width_ratio',
            'median_width_to_length_ratio','perpendicular_width_profile_cv','silhouette_area_to_length_squared'],
    'crack':['normalized_crack_area_fraction','normalized_crack_length_density','normalized_crack_count_density'],
    'color':['chromatic_red_green_log_ratio','chromatic_blue_green_log_ratio','hue_sin','hue_cos',
             'mean_saturation','relative_dark_fraction','relative_value_iqr'],
    'texture':['normalized_glcm_contrast','normalized_glcm_homogeneity','normalized_glcm_entropy',
               'normalized_lbp_nonuniform_ratio','normalized_gradient_std_proxy','normalized_edge_density_proxy'],
}


def normalize_whole_fish(rgb, mask, native_features, *, families=None):
    families = set(CALIBRATION_METHODS) if families is None else set(families)
    result = {name:{'measurement_method':method,'measurement_scope':'whole_fish_exclusive_native_mask',
        'measurement_reliable':False,'measurement_reason':'normalization_unavailable',
        'raw_measurements':dict(native_features[name].get('raw_measurements') or {})}
        for name,method in CALIBRATION_METHODS.items()}
    result['size'].update(measurement_reliable=native_features['size']['measurement_reliable'],
        measurement_reason=native_features['size']['measurement_reason'])
    if not families & {'color','texture','crack'}:
        return result, {'protocol':NORMALIZATION_ID,'requested_families':sorted(families),
                        'native_pixels_modified':False,'surface_processing_skipped':True}
    pixels = rgb[mask].astype(np.float64)/255.
    hsv = rgb_to_hsv(pixels.reshape(-1,1,3)).reshape(-1,3)
    value = hsv[:,2]
    exposure = float(np.quantile(value,.9))
    saturation_fraction = float((value >= .995).mean())
    context = {'protocol':NORMALIZATION_ID,'canonical_length_px':CANONICAL_LENGTH,
        'exposure_reference_v90':exposure,'saturated_pixel_fraction':saturation_fraction,
        'white_balance':'not_inferred; capture-domain validation remains necessary',
        'native_pixel_count':int(mask.sum()),'native_pixels_modified':False,'upsampling':False}
    context['requested_families'] = sorted(families)
    for name in set(result) - families:
        result[name].update(measurement_reliable=False, raw_measurements={},
                            measurement_reason='not_required_by_active_policy')
    if exposure < MIN_EXPOSURE_V90 or saturation_fraction > .25:
        for name in ('color','texture','crack'):
            result[name]['measurement_reason'] = 'insufficient_exposure_or_excessive_sensor_clipping'
        return result,context
    chromatic = pixels/np.maximum(pixels.sum(axis=1,keepdims=True),1e-6)
    informative = hsv[:,1] > .05
    angle = hsv[informative,0]*np.pi/180.
    relative = value/exposure
    color = {'chromatic_red_green_log_ratio':float(np.median(np.log((chromatic[:,0]+.01)/(chromatic[:,1]+.01)))),
        'chromatic_blue_green_log_ratio':float(np.median(np.log((chromatic[:,2]+.01)/(chromatic[:,1]+.01)))),
        'hue_sin':float(np.sin(angle).mean()) if len(angle) else 0.,
        'hue_cos':float(np.cos(angle).mean()) if len(angle) else 0.,
        'mean_saturation':float(hsv[:,1].mean()),'relative_dark_fraction':float((relative < .45).mean()),
        'relative_value_iqr':float(np.quantile(relative,.75)-np.quantile(relative,.25))}
    if 'color' in families:
        result['color'].update(measurement_reliable=True,measurement_reason='owned_chromaticity_and_relative_exposure')
        result['color']['raw_measurements'].update(color)
    if not families & {'texture', 'crack'}:
        return result, context
    profile, _, _, _, transform, _, _ = _aligned_profile(mask.astype(np.uint8))
    length = profile['fish_length_px']
    context['native_visible_length_px'] = length
    if length < CANONICAL_LENGTH:
        for name in ('texture','crack'):
            result[name]['measurement_reason'] = 'insufficient_native_resolution_for_whole_fish_128px_protocol'
        return result,context
    size = tuple(reversed(profile['aligned_mask_shape']))
    alpha = cv2.warpAffine(mask.astype(np.float32),transform,size,flags=cv2.INTER_LINEAR)
    premultiplied = cv2.warpAffine(rgb.astype(np.float32)*mask[...,None],transform,size,flags=cv2.INTER_LINEAR)
    x,y,w,h = cv2.boundingRect((alpha>0).astype(np.uint8))
    target = (max(3,round(w*CANONICAL_LENGTH/length)),max(3,round(h*CANONICAL_LENGTH/length)))
    alpha = cv2.resize(alpha[y:y+h,x:x+w],target,interpolation=cv2.INTER_AREA)
    premultiplied = cv2.resize(premultiplied[y:y+h,x:x+w],target,interpolation=cv2.INTER_AREA)
    image = np.clip(premultiplied/np.maximum(alpha[...,None],1e-6)/(255.*exposure),0,1)
    image = np.rint(image*230.).astype(np.uint8)
    support = cv2.erode((alpha>=.99).astype(np.uint8),np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT).astype(bool)
    context.update(canonical_shape=list(support.shape),canonical_owned_pixels=int(support.sum()),
        resampling='premultiplied_alpha; all valid visible fish regions; no background interpolation')
    if int(support.sum()) < 64:
        for name in ('texture','crack'): result[name]['measurement_reason'] = 'insufficient_canonical_owned_interior'
        return result,context
    texture = extract_texture_features(image,support,TextureSettings()) if 'texture' in families else {}
    texture_values = {f'normalized_{key}':float(texture[key]) for key in
        ('glcm_contrast','glcm_homogeneity','glcm_entropy','lbp_nonuniform_ratio','gradient_std_proxy','edge_density_proxy')
        if key in texture and np.isfinite(texture[key])}
    texture_ok = texture.get('glcm_valid_pair_count', 0) > 0 and texture.get('lbp_valid_pixel_count', 0) > 0
    result['texture'].update(measurement_reliable=bool(texture_ok),measurement_reason='canonical_whole_fish_owned_texture')
    result['texture']['raw_measurements'].update(texture_values)
    if 'crack' not in families:
        return result, context
    # Surface darkness is now measured at one spatial/exposure protocol rather
    # than comparing camera pixels or raw candidate counts at different scales.
    surface = analyze_surface_damage(image,support,mask_source=NORMALIZATION_ID,minimum_candidate_length_px=6.)
    area = int(support.sum())
    locations = surface.get('locations') or []
    skeleton = sum(float(c.get('skeleton_length_px') or c.get('estimated_length_px') or 0) for c in locations)
    result['crack'].update(measurement_reliable=surface['status'] in {'suspected','not_detected'},
        measurement_reason='canonical_whole_fish_surface_candidates' if surface['status']!='unavailable' else surface.get('reason'),
        damage_cause_validated=False)
    result['crack']['raw_measurements'].update({
            'normalized_crack_area_fraction':sum(c['area_px'] for c in locations)/area,
            'normalized_crack_length_density':skeleton/np.sqrt(area),
            'normalized_crack_count_density':len(locations)*CANONICAL_LENGTH**2/area})
    return result,context
