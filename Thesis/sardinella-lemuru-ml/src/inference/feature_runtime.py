"""Per-observation work selection; research retains the complete native record."""


def measurement_plan(config, source=None):
    source = source or {}
    profile = source.get('feature_measurement_profile', config.measurement_profile)
    if profile not in {'realtime', 'research'}:
        raise ValueError('Unknown feature measurement profile')
    research = profile == 'research'
    if not config.enabled or config.mode == 'baseline':
        eligible = set()
    elif config.mode == 'experimental':
        eligible = set(config.comparison_features)
    else:
        eligible = {name for name, row in config.calibrations.items()
                    if row.get('enabled') and row.get('calibration_validated')}
        if any(row.get('enabled') and row.get('calibration_validated') for row in config.geometry_calibrations.values()):
            eligible.add('size')
    return {'profile': profile, 'research': research, 'families': sorted(eligible),
            'skip_optional': not research and not eligible,
            'native_texture': research,
            'supplementary_body': research,
            'diagnostic_overlays': research,
            'reason': 'comprehensive_research' if research else 'active_scoring_and_integrity_only'}
