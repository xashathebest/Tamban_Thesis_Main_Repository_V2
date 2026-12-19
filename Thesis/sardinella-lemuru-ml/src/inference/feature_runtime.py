"""Per-observation work selection; research retains the complete native record."""

from src.inference.body_feature_measurements import BODY_METHODS
from src.inference.whole_fish_measurements import WHOLE_METHODS
from src.inference.whole_fish_normalization import CALIBRATION_METHODS


def measurement_plan(config, source=None, *, scoring_available=True):
    source = source or {}
    profile = source.get('feature_measurement_profile', config.measurement_profile)
    if profile not in {'realtime', 'research'}:
        raise ValueError('Unknown feature measurement profile')
    eligible = config.scoring_families if scoring_available else frozenset()
    crack_reference = config.calibrations.get('crack') or {}
    normalized_crack = ('crack' in eligible and crack_reference.get('enabled') is True
                        and crack_reference.get('calibration_validated') is True
                        and crack_reference.get('measurement_method') == CALIBRATION_METHODS['crack'])
    texture_reference = config.calibrations.get('texture') or {}
    native_texture = ('texture' in eligible and texture_reference.get('enabled') is True
                      and texture_reference.get('calibration_validated') is True
                      and texture_reference.get('measurement_method') == WHOLE_METHODS['texture'])
    body_scoring = any(name in eligible and reference.get('enabled') is True
                       and reference.get('calibration_validated') is True
                       and reference.get('measurement_method') == BODY_METHODS[name]
                       for name, reference in config.calibrations.items())
    research = profile == 'research' or normalized_crack or native_texture
    return {'profile': profile, 'research': research, 'families': sorted(eligible),
            'skip_optional': not research and not eligible,
            'native_texture': research,
            'supplementary_body': research or body_scoring or (config.body_first and bool(eligible)),
            'diagnostic_overlays': research,
            'reason': 'comprehensive_research' if research else 'active_scoring_and_integrity_only'}
