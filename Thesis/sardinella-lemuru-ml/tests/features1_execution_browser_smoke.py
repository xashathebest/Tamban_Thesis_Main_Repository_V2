"""Chrome proof for corrected whole-fish geometry and truthful texture display."""
from pathlib import Path
import whole_fish_calibration_browser_smoke as previous

browser=previous.browser
browser.OUTPUT=Path(__file__).resolve().parents[1]/'results/qa/features1_execution_20261117/browser'
extra=r'''
const dimensions=fish[0].analysis.whole_fish_feature_measurements.features.size.raw_measurements;
const geometry=fish[0].analysis.whole_fish_geometry_overlay;
checks.silhouetteWidthIsDistinguishedFromBody=panel.textContent.includes('Silhouette width includes visible fins')&&panel.textContent.includes('Median W');
checks.recordedWidthProfileMatchesScalar=geometry.width_profile.widths_px.length===dimensions.width_section_count&&Math.max(...geometry.width_profile.widths_px)===dimensions.max_perpendicular_width_px;
const qaSource=maskPreviewSource(uploadMaskPreview.data),qaEntry=maskPreviewEntries(uploadMaskPreview.data).find(e=>String(e.id)==='1');
const unavailableTexture=structuredClone(qaEntry);
unavailableTexture.analysis.whole_fish_feature_measurements.features.texture.measurement_reliable=false;
checks.unavailableTextureDoesNotDraw=TambanViewerFeatures.texture(document.createElement('canvas').getContext('2d'),unavailableTexture,qaSource)===false;
'''
browser.EXERCISE=browser.EXERCISE.replace('// Exercise live button wiring',extra+'\n// Exercise live button wiring')


if __name__=='__main__':browser.main()
