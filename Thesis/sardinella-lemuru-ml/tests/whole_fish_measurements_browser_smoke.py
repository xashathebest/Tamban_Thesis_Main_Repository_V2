"""Real Chrome controls/canvas using primary whole-fish measurements."""
import base64
import hashlib
import cv2
import numpy as np
import viewer_features_browser_smoke as existing
from src.inference.preprocessing import CropBounds
from src.inference.whole_fish_measurements import measure_whole_fish, publish_whole_fish_visualizations

browser = existing.browser
legacy_specimen = existing.specimen


def specimen():
    data = legacy_specimen()
    image = cv2.imdecode(np.frombuffer(base64.b64decode(data['preview_image'].split(',')[1]),np.uint8),cv2.IMREAD_COLOR)
    first = data['fish'][0]
    support = first['analysis']['segmentation']['mask_overlay']
    mask = np.zeros(image.shape[:2],bool)
    for y,left,right in support['support_runs']: mask[y,left:right] = True
    metadata = {'frame_id':'native-source','parent_track_id':1,'native_frame_shape':list(mask.shape),
        'feature_pixels_reliable':True,'native_pixels_modified':False,'feature_mask_blockers':[],
        'frame_pixels_sha256':hashlib.sha256(image.tobytes()).hexdigest()}
    measured = measure_whole_fish(image,mask,metadata)
    assert all(f['measurement_reliable'] for f in measured['features'].values())
    first['analysis']['whole_fish_feature_measurements'] = measured
    first['analysis'].update(publish_whole_fish_visualizations(measured,CropBounds(0,0,500,300),'native-source',1,
        image_bgr=image,fish_mask=mask))
    return data


browser.specimen = specimen
browser.PRESERVE_SOURCE_EVIDENCE = True
browser.OUTPUT = browser.ROOT/'results/qa/whole_fish_measurements_20261117/browser'
browser.EXERCISE = browser.EXERCISE.replace("panel.textContent.includes('Body L')", "panel.textContent.includes('Whole fish L')").replace(
    "panel.textContent.includes('insufficient_native_body_resolution_for_128px_protocol')",
    "panel.textContent.includes('whole_fish_native_owned_pairs_and_neighborhoods')")
browser.EXERCISE = browser.EXERCISE.replace("'Body L'", "'Whole fish L'").replace('analysis.body_surface_damage', 'analysis.whole_fish_surface_damage')
extra = r'''
const primary=fish[0].analysis.whole_fish_feature_measurements;
const primarySource=maskPreviewSource(uploadMaskPreview.data),primaryEntry=maskPreviewEntries(uploadMaskPreview.data).find(e=>String(e.id)==='1');
const measured=measurementOverlayEvidence(primaryEntry,primarySource);
checks.primaryValuesMatchBackend=TambanViewerFeatures.values(fish[0]).brightness===primary.features.color.raw_measurements.mean_value;
checks.fullLengthReplacesBodyLength=measured.lines[0].value>fish[0].analysis.body_feature_measurements.features.size.raw_measurements.body_region_length_px;
checks.wholeSampleIsLargerThanBody=fish[0].analysis.whole_fish_mask_overlay.sample_pixel_count>fish[0].analysis.body_window_overlay.sample_pixel_count;
checks.fullCrackSupportUsesWholeScope=crackOverlayEvidence(primaryEntry,primarySource).damage.scope==='whole_fish_exclusive_native_mask';
checks.primaryMeasurementsLabel=panel.textContent.includes('Whole fish L')&&!panel.textContent.includes('Full fish preview is visual context, not a whole-fish aggregate');
'''
browser.EXERCISE = browser.EXERCISE.replace('const live=document.querySelector',extra+'\nconst live=document.querySelector')


if __name__ == '__main__':
    browser.main()
