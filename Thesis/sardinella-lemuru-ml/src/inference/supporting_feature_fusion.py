"""Versioned experimental budgets with source-bound empirical calibration.

Model 2 scores remain independent anatomical support values, not calibrated
probabilities. Feature vectors are observed class frequencies in reviewed
reference bins. Missing measurements/calibrations contribute neither zero
quality nor a default class. Experimental policies are versioned separately.
"""
from copy import deepcopy
from dataclasses import dataclass, field, replace
import hashlib
import json
import math
import os
from pathlib import Path

from src.inference.grading_policy import GRADE_NAMES, UG_LOW_GRADE_SUPPORT, UG_LOW_MARGIN
from src.inference.body_feature_measurements import BODY_METHODS
from src.inference.reference_scope import part_only_reference
from src.inference.class_c_appearance import ClassCAppearancePolicy, apply_class_c_appearance
from src.inference.whole_fish_measurements import WHOLE_METHODS
from src.inference.whole_fish_normalization import CALIBRATION_METHODS, CALIBRATION_METRICS, NORMALIZATION_ID
from src.inference.scoped_body_geometry import ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD

def _implementation_bytes(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


_body_sources = tuple(_implementation_bytes(Path(__file__).with_name(name))
    for name in ('body_feature_measurements.py', 'body_size_geometry.py', 'body_axis.py', 'fish_geometry.py'))
BODY_IMPLEMENTATION_SHA256 = hashlib.sha256(b''.join(_body_sources)).hexdigest()
POLYGON_SOURCE = "owned_body_polygon_with_semantic_agreement"
POLYGON_IMPLEMENTATION_SHA256 = hashlib.sha256(b''.join((*_body_sources,
    _implementation_bytes(Path(__file__).with_name('anatomy_segmenter.py')),
    *(_implementation_bytes(Path(__file__).parents[1]/'features'/name)
      for name in ('color.py','texture.py','damage.py'))))).hexdigest()
# Existing Body reports fingerprinted the exact source bytes on Windows.
# Match the archived layout only when all implementation content still agrees.
_legacy_body_sha256 = hashlib.sha256(
    _body_sources[0].replace(b'\n', b'\r\n') + b''.join(_body_sources[1:])).hexdigest()
WHOLE_IMPLEMENTATION_SHA256 = hashlib.sha256(b''.join(_implementation_bytes(path) for path in (
    Path(__file__).with_name('whole_fish_measurements.py'), Path(__file__).with_name('fish_geometry.py'),
    *(Path(__file__).parents[1]/'features'/name for name in ('color.py','texture.py','damage.py'))))).hexdigest()
NORMALIZED_IMPLEMENTATION_SHA256 = hashlib.sha256(
    _implementation_bytes(Path(__file__).with_name('whole_fish_normalization.py'))+WHOLE_IMPLEMENTATION_SHA256.encode()).hexdigest()

WEIGHTS = {'model2': .70, 'size': .15, 'crack': .05, 'color': .05, 'texture': .05}
PROFILES = {
    '100_0': dict(model2=1., size=0., crack=0., color=0., texture=0.),
    '70_30': WEIGHTS,  # historical feature proportions and measurement hierarchy
    '60_40': dict(model2=.60, size=.04, crack=.06, color=.18, texture=.12),
    '50_50': dict(model2=.50, size=.05, crack=.075, color=.225, texture=.15),
}


def profile_settings(name):
    if not isinstance(name, str) or name not in PROFILES:
        raise ValueError("Unknown supporting weight profile")
    return dict(policy_id=f'weighted_support_{name}_v1', weights=dict(PROFILES[name]))


METHODS = {'size': 'native_anatomical_profile_v1', 'crack': 'native_rgb_surface_candidates_v2',
           'color': 'owned_body_hsv_v2', 'texture': 'owned_mask_glcm_lbp_gradient_v1'}
QUALITY_GRADES = GRADE_NAMES[:3]
WHOLE_VALIDATION_WEIGHTING = 'equal_class_equal_source_within_class_v1'
MODES = {'baseline', 'validated', 'assisted', 'experimental'}
SCOPED_SIZE_METHODS = {ANATOMICAL_BODY_METHOD, VISIBLE_TORSO_METHOD}
SCOPED_SIZE_SHA256 = hashlib.sha256(_implementation_bytes(Path(__file__).with_name('scoped_body_geometry.py'))
                                    + BODY_IMPLEMENTATION_SHA256.encode()).hexdigest()
METRICS = {
    'size': {'anatomical_width_to_length_ratio', 'anatomical_height_to_width_ratio', 'body_width_to_length_ratio',
             'body_width_profile_cv', 'body_height_to_width_ratio', 'body_region_width_cv', 'fish_length_cm', 'max_body_width_cm',
             'visible_torso_width_to_length_ratio', 'visible_torso_area_to_length_squared',
             'robust_body_width_to_length_ratio', 'body_area_to_length_squared'},
    'crack': {'candidate_count', 'candidate_length_to_fish_length', 'candidate_area_to_fish_area',
              'candidate_length_to_body_region_length', 'candidate_area_to_body_area', 'candidate_total_skeleton_to_body_region_length'},
    'color': {'mean_hue_deg', 'mean_saturation', 'mean_value', 'yellow_ratio_proxy', 'brown_ratio_proxy',
              'dark_patch_ratio_proxy', 'discoloration_coverage_proxy', 'specular_ratio_proxy'},
    'texture': {'glcm_contrast', 'glcm_homogeneity', 'glcm_energy', 'glcm_correlation',
                'glcm_entropy', 'lbp_entropy', 'lbp_nonuniform_ratio', 'edge_density_proxy', 'mean_gradient_proxy',
                'gradient_std_proxy', 'gradient_p90_proxy', 'local_edge_variance_proxy'},
}
for _feature, _metrics in CALIBRATION_METRICS.items():
    METRICS[_feature].update(_metrics)


def finite(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def matching_bin(metrics, bins):
    matches = []
    for index, entry in enumerate(bins):
        if all(finite(metrics.get(key)) and bounds[0] <= metrics[key] < bounds[1]
               for key, bounds in entry['ranges'].items()):
            matches.append(index)
    return matches


def balanced_reference_weights(records):
    """Equal quality-class prior; each capture group has equal within-class mass.

    Compute over the entire reference population, never again inside a bin.
    This prevents acquisition counts or small bins from changing class priors.
    """
    counts={}
    groups={grade:set() for grade in QUALITY_GRADES}
    for row in records:
        key=(row['grade'],row['capture_group']);counts[key]=counts.get(key,0)+1
        if row['grade'] in groups:groups[row['grade']].add(row['capture_group'])
    mass=min((len(value) for value in groups.values()),default=0)
    return [mass/(max(1,len(groups.get(row['grade'],())))*counts[(row['grade'],row['capture_group'])]) for row in records]


def validate_reference(feature, calibration):
    """Validate independently reviewed references and disjoint held-out rows."""
    if not calibration.get('enabled') or not calibration.get('calibration_validated'):
        return
    provenance = calibration.get('review_provenance') or {}
    allowed_methods = {METHODS[feature], BODY_METHODS[feature], WHOLE_METHODS[feature], CALIBRATION_METHODS[feature]}
    if feature == 'size':
        allowed_methods.update(SCOPED_SIZE_METHODS)
    if (calibration.get('measurement_method') not in allowed_methods
            or not all(isinstance(calibration.get(k), str) and calibration[k].strip() for k in ('calibration_id', 'source_id'))
            or not all(isinstance(provenance.get(k), str) and provenance[k].strip() for k in ('reviewer', 'review_reference', 'validation_report'))):
        raise ValueError(f'{feature}: approved calibration requires method, source and review/validation provenance')
    bins = calibration.get('bins')
    if calibration.get('measurement_method') in {*BODY_METHODS.values(), *WHOLE_METHODS.values(), *CALIBRATION_METHODS.values(), *SCOPED_SIZE_METHODS}:
        validation = calibration.get('validation_metrics') or {}
        interval = validation.get('source_group_bootstrap_improvement_90_interval') or []
        if (set(validation.get('class_counts') or {}) != set(QUALITY_GRADES)
                or len(interval) != 2 or not all(finite(v) for v in interval) or interval[0] <= 0
                or not finite(validation.get('brier_improvement')) or validation['brier_improvement'] <= 0):
            raise ValueError(f'{feature}: Body-quality acquisition holdout validation did not pass')
        if (calibration.get('measurement_method') in CALIBRATION_METHODS.values()
                and validation.get('weighting_protocol') != WHOLE_VALIDATION_WEIGHTING):
            raise ValueError(f'{feature}: whole-fish validation weighting protocol mismatch')
    polygon = calibration.get('body_region_source') == POLYGON_SOURCE
    if polygon and (calibration.get('measurement_method') != BODY_METHODS[feature]
                    or calibration.get('measurement_implementation_sha256') != POLYGON_IMPLEMENTATION_SHA256):
        raise ValueError(f'{feature}: independent polygon implementation fingerprint mismatch')
    if (not polygon and calibration.get('measurement_method') in BODY_METHODS.values()
            and calibration.get('measurement_implementation_sha256') not in {BODY_IMPLEMENTATION_SHA256, _legacy_body_sha256}):
        raise ValueError(f'{feature}: canonical Body calibration implementation fingerprint mismatch')
    if (calibration.get('measurement_method') in SCOPED_SIZE_METHODS
            and calibration.get('measurement_implementation_sha256') != SCOPED_SIZE_SHA256):
        raise ValueError(f'{feature}: scoped geometry calibration implementation fingerprint mismatch')
    if (calibration.get('measurement_method') in WHOLE_METHODS.values()
            and calibration.get('measurement_implementation_sha256') != WHOLE_IMPLEMENTATION_SHA256):
        raise ValueError(f'{feature}: whole-fish calibration implementation fingerprint mismatch')
    if calibration.get('measurement_method') in CALIBRATION_METHODS.values():
        if (calibration.get('measurement_implementation_sha256') != NORMALIZED_IMPLEMENTATION_SHA256
                or calibration.get('normalization_protocol') != NORMALIZATION_ID
                or calibration.get('label_scope') != 'annotator_verified_whole_fish_grade'):
            raise ValueError(f'{feature}: normalized whole-fish protocol, label scope or implementation fingerprint mismatch')
        if calibration.get('evidence_model'):
            from src.inference.whole_fish_distributions import validate_density
            validate_density(calibration['evidence_model'],METRICS[feature])
    strength = calibration.get('prior_strength', 0.)
    if not finite(strength) or strength < 0 or not isinstance(calibration.get('source_balanced', False), bool):
        raise ValueError(f'{feature}: invalid empirical frequency smoothing/weighting')
    if not isinstance(calibration.get('class_balanced',False),bool):
        raise ValueError(f'{feature}: class-balanced reference flag must be boolean')
    if strength:
        prior = calibration.get('class_prior') or {}
        if (set(prior)-set(GRADE_NAMES) or any(not finite(v) or v < 0 for v in prior.values())
                or prior.get('Rejected', 0) != 0 or not math.isclose(sum(prior.values()), 1., abs_tol=1e-9)):
            raise ValueError(f'{feature}: invalid reference-only class prior')
    if not isinstance(bins, list) or not bins:
        raise ValueError(f'{feature}: reviewed measurement bins are required')
    for entry in bins:
        ranges = entry.get('ranges') if isinstance(entry, dict) else None
        if (not isinstance(ranges, dict) or not ranges or set(ranges)-METRICS[feature] or any(
                not isinstance(bounds, (list, tuple)) or len(bounds) != 2
                or not all(finite(v) for v in bounds) or bounds[0] >= bounds[1] for bounds in ranges.values())):
            raise ValueError(f'{feature}: each bin requires finite ordered half-open ranges')
    # Ambiguous hyperrectangles cannot silently pick whichever was listed first.
    for index, first in enumerate(bins):
        for second in bins[index+1:]:
            separated = any(max(first['ranges'][k][0], second['ranges'][k][0]) >=
                            min(first['ranges'][k][1], second['ranges'][k][1])
                            for k in first['ranges'].keys() & second['ranges'].keys())
            if not separated:
                raise ValueError(f'{feature}: reviewed reference bins overlap')
    cohorts = []
    for name in ('reference_records', 'validation_records'):
        records = calibration.get(name)
        if not isinstance(records, list) or not records:
            raise ValueError(f'{feature}: both reference and held-out validation records are required')
        identifiers, hashes, groups = set(), set(), set()
        for record in records:
            if polygon and (record.get('body_region_source') != POLYGON_SOURCE or part_only_reference(record)
                            or record.get('label_scope') != 'annotator_verified_whole_fish_grade'
                            or record.get('measurement_implementation_sha256') != POLYGON_IMPLEMENTATION_SHA256):
                raise ValueError(f'{feature}: polygon cohort measurement or label mismatch')
            if (record.get('grade') not in QUALITY_GRADES
                    or record.get('ai_generated') is True or record.get('provisional_label') is True
                    or record.get('label_source') in ('ai', 'model', 'provisional', 'ai_provisional')
                    or any(record.get(k) is not True for k in ('annotation_verified', 'measurement_validated', 'ownership_validated'))
                    or not all(isinstance(record.get(k), str) and record[k].strip() for k in
                               ('specimen_id', 'image_sha256', 'capture_group', 'reviewer', 'annotation_reference'))
                    or len(record['image_sha256']) != 64 or any(c not in '0123456789abcdef' for c in record['image_sha256'].lower())
                    or not isinstance(record.get('metrics'), dict)
                    or record['specimen_id'].strip().casefold() in identifiers
                    or len(matching_bin(record['metrics'], bins)) != 1):
                raise ValueError(f'{feature}: unverified, duplicate or unmeasurable {name} row')
            identifiers.add(record['specimen_id'].strip().casefold())
            hashes.add(record['image_sha256'].lower())
            groups.add(record['capture_group'].strip().casefold())
        cohorts.append((identifiers, hashes, groups))
    if any(a & b for a, b in zip(*cohorts)):
        raise ValueError(f'{feature}: reference/held-out specimen, image or capture-group leakage')
    if polygon or calibration.get('measurement_method') in CALIBRATION_METHODS.values():
        if any(part_only_reference(row) for key in ('reference_records', 'validation_records') for row in calibration[key]):
            raise ValueError(f'{feature}: independent part labels cannot approve a whole-fish calibration')
        if any(set(row['grade'] for row in calibration[name])!=set(QUALITY_GRADES) for name in ('reference_records','validation_records')):
            raise ValueError(f'{feature}: whole-fish calibration requires every quality class in reference and validation records')
    if any(not any(matching_bin(r['metrics'], bins) == [index] for r in calibration['reference_records']) for index in range(len(bins))):
        raise ValueError(f'{feature}: a reviewed bin has no reference specimens')


def reference_diagnostics(calibration):
    # Check these once on artifact load, never scan reference cohorts per frame.
    if calibration.get('measurement_method') not in CALIBRATION_METHODS.values():
        return calibration
    failures = list(calibration.get('validation_failure_reasons') or [])
    if calibration.get('measurement_implementation_sha256') != NORMALIZED_IMPLEMENTATION_SHA256:
        failures.append('measurement_implementation_changed_remeasurement_required')
    if any(part_only_reference(row) for key in ('reference_records','validation_records')
           for row in calibration.get(key, ())):
        failures.append('independent_part_labels_not_whole_fish_truth')
    return {**calibration, 'validation_failure_reasons': list(dict.fromkeys(failures))}


def require_paired_validation(feature, calibration, policy_id='weighted_support_70_30_v1'):
    if not calibration.get('enabled') or not calibration.get('calibration_validated'):
        return calibration
    report = calibration.get('paired_model2_validation') or {}
    provenance = report.get('provenance') or {}
    variant = f'model2_plus_{feature}'
    expected_protocol = calibration.get('measurement_method')
    if (report.get('feature') == feature and report.get('measurement_method') == expected_protocol
            and all(isinstance(provenance.get(key), str) and provenance[key] for key in
                    ('protocol_id', 'model2_checkpoint_sha256', 'validation_reference', 'held_out_reference'))
            and provenance['validation_reference'] != provenance['held_out_reference']
            and provenance['protocol_id'] == policy_id):
        results = report.get('results') or {}
        # Preserve the archived policy. New experiments must be frozen before
        # looking at test outcomes. Only the validation cohort can enable them.
        roles = ('validation', 'held_out_test') if policy_id == 'weighted_support_70_30_v1' else ('validation',)
        for role in roles:
            cohort = (results.get(role) or {}).get('variants', {}).get(variant) or {}
            interval = cohort.get('source_group_bootstrap_improvement_90_interval')
            if (cohort.get('passed') is not True or not finite(cohort.get('independent_source_groups'))
                    or cohort['independent_source_groups'] < 5 or not isinstance(interval, list)
                    or len(interval) != 2 or not all(finite(value) for value in interval) or interval[0] <= 0):
                break
        else:
            return calibration
    return {**calibration, 'enabled': False, 'calibration_validated': False,
            'validation_failure_reasons': [*(calibration.get('validation_failure_reasons') or []),
                                           'paired_model2_validation_unavailable_or_failed']}


@dataclass(frozen=True)
class SupportingFusionConfig:
    enabled: bool = False
    policy_id: str = 'weighted_support_70_30_v1'
    weights: dict = field(default_factory=lambda: dict(WEIGHTS))
    calibrations: dict = field(default_factory=dict)
    calibration_sha256: str | None = None
    mode: str = 'validated'
    geometry_calibrations: dict = field(default_factory=dict)
    comparison_features: tuple = tuple(METHODS)
    white_balance_references: dict = field(default_factory=dict)
    measurement_profile: str = 'research'
    size_references: dict = field(default_factory=dict)
    provisional_thresholds: dict = field(default_factory=dict)
    crack_class_b_width_fraction: float = .25
    class_c_appearance: ClassCAppearancePolicy = field(default_factory=ClassCAppearancePolicy)
    require_crack_structure: bool = False

    def __post_init__(self):
        from src.inference.experimental_support_policy import DEFAULT_THRESHOLDS
        if type(self.require_crack_structure) is not bool:
            raise ValueError("require_crack_structure must be a boolean")
        if not finite(self.crack_class_b_width_fraction) or not 0 < self.crack_class_b_width_fraction <= 1:
            raise ValueError('Crack Class B width fraction must be in (0, 1]')
        if not isinstance(self.provisional_thresholds, dict) or any(
            name not in DEFAULT_THRESHOLDS or not isinstance(bounds, (tuple, list))
            or len(bounds) != 2 or not all(finite(value) for value in bounds)
            or not 0 <= bounds[0] < bounds[1] <= (16 if name == 'texture_entropy' else 1)
            for name, bounds in self.provisional_thresholds.items()
        ):
            raise ValueError('Invalid provisional feature thresholds')
        object.__setattr__(self, 'provisional_thresholds', {**DEFAULT_THRESHOLDS, **self.provisional_thresholds})
        if (not isinstance(self.enabled, bool) or not isinstance(self.weights, dict)
                or not all(finite(v) for v in self.weights.values())
                or self.weights != profile_settings(self.weight_profile)['weights']):
            raise ValueError('Weights must match the selected versioned profile')
        if not math.isclose(sum(self.weights.values()), 1., abs_tol=1e-12):
            raise ValueError('Overall weights must sum to one')
        if not isinstance(self.calibrations, dict) or set(self.calibrations) - set(METHODS):
            raise ValueError('Unknown supporting calibration feature')
        if self.mode not in MODES or set(self.comparison_features) - set(METHODS):
            raise ValueError('Unknown supporting-fusion mode or feature')
        if self.measurement_profile not in {'realtime', 'research'}:
            raise ValueError('Measurement profile must be realtime or research')
        for name, calibration in self.calibrations.items():
            if not isinstance(calibration, dict) or any(k in calibration and not isinstance(calibration[k], bool) for k in ('enabled', 'calibration_validated')):
                raise ValueError('Calibration approval flags must be boolean')
            validate_reference(name, calibration)
        for method, calibration in self.geometry_calibrations.items():
            if (not isinstance(calibration, dict)
                    or method not in {BODY_METHODS['size'], WHOLE_METHODS['size'], CALIBRATION_METHODS['size'], *SCOPED_SIZE_METHODS}
                    or calibration.get('measurement_method') != method):
                raise ValueError('Size calibrations must be keyed by their measurement protocol')
            validate_reference('size', calibration)
        if not isinstance(self.white_balance_references, dict):
            raise ValueError('White-balance references must be keyed by capture source')
        for reference in self.white_balance_references.values():
            if (not isinstance(reference, dict) or reference.get('validated') is not True
                    or not all(isinstance(reference.get(name), str) and reference[name].strip()
                               for name in ('reference_id', 'review_provenance'))
                    or not isinstance(reference.get('rgb_gains'), list) or len(reference['rgb_gains']) != 3
                    or not all(finite(gain) and .5 <= gain <= 2. for gain in reference['rgb_gains'])):
                raise ValueError('White-balance corrections require a validated capture reference, provenance and bounded RGB gains')

    @property
    def weight_profile(self):
        return self.policy_id.removeprefix('weighted_support_').removesuffix('_v1')

    @property
    def requires_calibrated_change(self):
        return self.weight_profile in {'60_40', '50_50'}

    @property
    def body_first(self):
        return self.requires_calibrated_change and self.mode in {'assisted', 'experimental'}

    def snapshot(self):
        from src.inference.experimental_support_policy import CRACK_HYPOTHESIS_ID
        return {'enabled': self.enabled and self.mode != 'baseline', 'mode': self.mode,
                'policy_id': self.policy_id, 'weights': dict(self.weights),
                'weight_profile': self.weight_profile, 'available_profiles': deepcopy(PROFILES),
                'accuracy_improvement_validated': False,
                'calibration_sha256': self.calibration_sha256,
                'measurement_profile': self.measurement_profile,
                'require_crack_structure': self.require_crack_structure,
                'provisional_crack_method': (CRACK_HYPOTHESIS_ID if self.body_first and self.enabled
                                             and 'crack' in self.comparison_features else None),
                'crack_class_b_width_fraction': (self.crack_class_b_width_fraction
                    if self.body_first and 'crack' in self.scoring_families else None),
                'provisional_thresholds': {name: list(bounds) for name, bounds in self.provisional_thresholds.items()},
                'class_c_appearance': vars(self.class_c_appearance).copy(),
                'scoring_families': sorted(self.scoring_families),
                'experimental_policy': ({'assisted': 'corroborated_tamban_attributes_v1',
                                         'experimental': 'provisional_tamban_attributes_v2'}.get(self.mode)),
                'calibration_approved': {name: bool(row.get('enabled') and row.get('calibration_validated'))
                                         for name, row in self.calibrations.items()},
                'size_reference_id': self.size_references.get('reference_id'),
                'environment_overrides': {key: os.environ[key] for key in
                    ('FISH_WEIGHTED_SUPPORT', 'FISH_FEATURE_FUSION_MODE') if key in os.environ}}

    @property
    def scoring_families(self):
        if not self.enabled or self.mode == 'baseline':
            return frozenset()
        if self.mode in {'assisted', 'experimental'}:
            return frozenset(self.comparison_features)
        families = {name for name, row in self.calibrations.items() if row.get('enabled') and row.get('calibration_validated')}
        if any(row.get('enabled') and row.get('calibration_validated') for row in self.geometry_calibrations.values()):
            families.add('size')
        return frozenset(families.intersection(self.comparison_features))


def load_supporting_fusion_config(path=None, *, weight_profile=None):
    import yaml
    root = Path(__file__).resolve().parents[2]
    target = Path(path) if path else root/'configs/weighted_support.yaml'
    if not target.exists():
        return SupportingFusionConfig()
    payload = yaml.safe_load(target.read_text(encoding='utf-8'))
    if not isinstance(payload, dict) or set(payload) - {'enabled', 'policy_id', 'weights', 'calibration_file', 'mode', 'white_balance_references', 'measurement_profile', 'size_reference_file', 'provisional_thresholds', 'class_c_appearance', 'crack_class_b_width_fraction', 'require_crack_structure'}:
        raise ValueError('Invalid weighted support policy')
    appearance = payload.get('class_c_appearance', {})
    if not isinstance(appearance, dict):
        raise ValueError('Invalid Class C appearance policy')
    payload['class_c_appearance'] = ClassCAppearancePolicy(**appearance)
    reference_path = payload.pop('size_reference_file', None)
    if reference_path:
        payload['size_references'] = json.loads((root/reference_path).read_text(encoding='utf-8'))
    calibration_path = root/payload.pop('calibration_file')
    content = calibration_path.read_bytes()
    artifact = json.loads(content)
    if artifact.get('schema_version') != 'supporting_feature_calibration_v1':
        raise ValueError('Unsupported feature calibration artifact')
    runtime_file = root/'configs/feature_runtime.json'
    if runtime_file.exists():
        runtime = json.loads(runtime_file.read_text(encoding='utf-8'))
        if not isinstance(runtime, dict) or set(runtime) - {'mode', 'measurement_profile', 'weight_profile'}:
            raise ValueError('Invalid persisted feature runtime settings')
        if 'weight_profile' in runtime:
            payload.update(profile_settings(runtime.pop('weight_profile')))
        payload.update(runtime)
        if 'mode' in runtime:
            payload['enabled'] = runtime['mode'] != 'baseline'
    override = os.getenv('FISH_WEIGHTED_SUPPORT')
    if override is not None:
        if override not in {'0', '1'}:
            raise ValueError('FISH_WEIGHTED_SUPPORT must be 0 or 1')
        payload['enabled'] = override == '1'
    mode = os.getenv('FISH_FEATURE_FUSION_MODE')
    if mode is not None:
        payload['mode'] = mode
        if override is None:
            payload['enabled'] = True
    if payload.get('mode') == 'baseline' and override != '0':
        # Keep ownership, recovery and physical rejection identical for paired runs.
        payload.update(profile_settings('100_0'), mode='assisted', enabled=True)
    if payload.get('mode') == 'baseline':
        payload['enabled'] = False
    elif not payload.get('enabled', True):
        payload['mode'] = 'baseline'
    if weight_profile is not None:
        payload.update(profile_settings(weight_profile))
    policy_id = payload.get('policy_id', 'weighted_support_70_30_v1')
    return SupportingFusionConfig(**payload, calibrations={name: require_paired_validation(name, reference_diagnostics(calibration), policy_id)
                                 for name, calibration in artifact.get('features', {}).items()},
                                 geometry_calibrations={method: require_paired_validation('size', calibration, policy_id)
                                 for method, calibration in artifact.get('geometry_methods', {}).items()},
                                 calibration_sha256=hashlib.sha256(content).hexdigest())


def owned(metadata, identity, source_context):
    if not isinstance(metadata, dict) or metadata.get('parent_track_id') != identity:
        return False
    reviewed = (metadata.get('measurement_validated') is True and metadata.get('ownership_validated') is True
                and bool(metadata.get('validation_provenance')))
    checked = (metadata.get('feature_pixels_reliable') is True and not metadata.get('feature_mask_blockers')
               and metadata.get('native_pixels_modified') is False
               and metadata.get('source') in {'mobilesam_exclusive_native_feature_pixels', 'mobilesam_exclusive_body_roi_pixels'})
    digest = source_context.get('frame_pixels_sha256')
    return ((reviewed or checked) and not metadata.get('stale_source_frame') and not metadata.get('feature_mask_partial_crop')
            and not metadata.get('context_reliability_reasons')
            and not any(metadata.get(k) is True for k in ('clipped', 'ownership_ambiguous', 'partial_silhouette'))
            and isinstance(digest, str) and len(digest) == 64
            and (not metadata.get('frame_pixels_sha256') or metadata['frame_pixels_sha256'] == digest)
            and (not metadata.get('source_id') or metadata['source_id'] == source_context.get('source_id')))


def body_window_owned(metadata, identity, source_context, *, require_complete=True):
    """A complete Body observation is distinct from complete whole anatomy."""
    digest = source_context.get('frame_pixels_sha256')
    return (isinstance(metadata, dict) and metadata.get('parent_track_id') == identity
        and metadata.get('source') in {'mobilesam_exclusive_body_roi_pixels', 'reviewed_native_body_mask'}
        and (metadata.get('feature_pixels_reliable') is True or metadata.get('validated') is True)
        and (not require_complete or metadata.get('body_window_complete') is True and metadata.get('body_window_clipped') is False)
        and not metadata.get('feature_mask_blockers') and not metadata.get('context_reliability_reasons')
        and not metadata.get('stale_source_frame') and metadata.get('native_pixels_modified') is False
        and isinstance(digest, str) and len(digest) == 64
        and metadata.get('frame_pixels_sha256') == digest and metadata.get('frame_id') is not None
        and (source_context.get('frame_id') is None or metadata['frame_id'] == source_context['frame_id'])
        and (not metadata.get('source_id') or metadata['source_id'] == source_context.get('source_id')))


def whole_pixels_current(meta, identity, source_context):
    digest = source_context.get('frame_pixels_sha256')
    return (
        meta.get('parent_track_id') == identity and meta.get('feature_pixels_reliable') is True
        and meta.get('native_pixels_modified') is False and not meta.get('feature_mask_blockers')
        and not meta.get('stale_source_frame') and not meta.get('context_reliability_reasons')
        and isinstance(digest, str) and len(digest) == 64 and meta.get('frame_pixels_sha256') == digest
        and meta.get('frame_id') is not None
        and (source_context.get('frame_id') is None or source_context['frame_id'] == meta['frame_id'])
        and (not meta.get('source_id') or meta['source_id'] == source_context.get('source_id'))
    )


def _apply_body_protocols(output, analysis, identity, source_context, config):
    """Select a body measurement only for a calibration explicitly using it."""
    body = analysis.get('body_feature_measurements') or {}
    body_ok = body_window_owned(body.get('mask_metadata'), identity, source_context)
    for name in METHODS:
        policy = (config.calibrations.get(name) or {}) if config is not None else {}
        if policy.get('measurement_method') != BODY_METHODS[name]:
            continue
        if getattr(config, 'mode', None) == 'assisted' and not (policy.get('enabled') and policy.get('calibration_validated')):
            continue
        observed = (body.get('features') or {}).get(name) or {}
        producer_method = observed.get('measurement_method')
        protocol_ok = producer_method == BODY_METHODS[name]
        output[name] = {'raw_measurements': dict(observed.get('raw_measurements') or {}),
            'measurement_reliable': bool(body_ok and protocol_ok and observed.get('measurement_reliable')),
            'measurement_method': producer_method or BODY_METHODS[name],
            'measurement_scope': 'assigned_body_observation_window',
            'measurement_reason': ('complete_exclusive_body_window_unavailable' if not body_ok else
                'measurement_producer_protocol_missing_or_mismatched' if not protocol_ok else
                observed.get('measurement_reason', 'body_measurement_unavailable')),
            'body_region_method_changed': bool((body.get('mask_metadata') or {}).get('body_region_corroborated')),
            'body_region_source': (body.get('mask_metadata') or {}).get('body_region_source'),
            'body_tissue_manually_verified': body.get('body_tissue_manually_verified', False)}
    return output


def _measurement_hierarchy(output, analysis, identity, source_context, config):
    if config is None:
        return output
    output = _apply_body_protocols(output, analysis, identity, source_context, config)
    body = analysis.get('body_feature_measurements') or {}
    meta = body.get('mask_metadata')
    body_ok = body_window_owned(meta, identity, source_context)
    scoped = analysis.get('scoped_body_geometry') or {}
    method = scoped.get('measurement_method')
    fallback_meta = (analysis.get('whole_fish_feature_measurements') or {}).get('mask_metadata') or {}
    partial_owned = (whole_pixels_current(fallback_meta, identity, source_context)
                     if scoped.get('source') == 'central_exclusive_visible_fish_pixels'
                     else body_window_owned(meta, identity, source_context, require_complete=False))
    scoped_ok = (scoped.get('measurement_reliable') is True and (
        body_ok if method == ANATOMICAL_BODY_METHOD else partial_owned))
    geometry_calibrations = getattr(config, 'geometry_calibrations', {})
    if scoped_ok and (not output['size']['measurement_reliable']
                      or method in geometry_calibrations and not (config.calibrations.get('size') or {}).get('enabled')):
        output['size'] = {key: value for key, value in scoped.items() if key != 'geometry_overlay'}
    if getattr(config, 'mode', 'validated') in {'assisted', 'experimental'}:
        for name in ('crack', 'color', 'texture'):
            candidate = (body.get('features') or {}).get(name) or {}
            prefer = (getattr(config, 'body_first', False) and name in {'color','texture'}
                      and ((meta or {}).get('body_region_validated') is True
                           or (meta or {}).get('body_region_corroborated') is True))
            # A provisional Body crop must never displace a usable approved
            # whole-fish protocol. These sample different pixel populations.
            reference = config.calibrations.get(name) or {}
            if (prefer and output[name]['measurement_reliable'] and reference.get('enabled')
                    and reference.get('calibration_validated')
                    and reference.get('measurement_method') == output[name].get('measurement_method')):
                prefer = False
            if ((prefer or not output[name]['measurement_reliable']) and body_ok and candidate.get('measurement_reliable')
                    and candidate.get('measurement_method') == BODY_METHODS[name]):
                output[name] = {**candidate, 'measurement_scope': 'assigned_body_observation_window',
                                'body_region_validated': bool(meta.get('body_region_validated')),
                                'body_region_method_changed': bool(meta.get('body_region_corroborated')),
                                'body_region_source': meta.get('body_region_source', meta.get('source'))}
        whole_color = (analysis.get('whole_fish_feature_measurements') or {}).get('experimental_color_profile')
        body_color = body.get('experimental_color_profile')
        profile = body_color if output['color'].get('measurement_method') == BODY_METHODS['color'] else whole_color
        if output['color']['measurement_reliable'] and profile:
            output['color']['experimental_color_profile'] = profile
            output['color']['raw_measurements'] = {**output['color']['raw_measurements'],
                                                  'owned_color_profile': profile}
        body_highlights = body.get('body_highlights')
        if body_ok and body_highlights and output['color']['measurement_reliable']:
            output['color']['body_highlights'] = body_highlights
            output['color']['raw_measurements'] = {**output['color']['raw_measurements'], **{
                key: value for key, value in body_highlights.items() if key.startswith('body_highlight_')}}
    return output


def measurements(analysis, damage, metadata, identity, source_context, config=None):
    whole = analysis.get('whole_fish_feature_measurements')
    if isinstance(whole, dict):
        # Body calibrations describe a different population of pixels and may
        # not silently approve or replace the new primary whole-fish protocol.
        from src.inference.whole_fish_measurements import WHOLE_METHODS, WHOLE_SCOPE
        meta = whole.get('mask_metadata') or {}
        current = whole_pixels_current(meta, identity, source_context)
        mode = getattr(config, 'mode', 'validated')
        geometry_calibrations = getattr(config, 'geometry_calibrations', {})
        output = {}
        for name in WHOLE_METHODS:
            calibration = (config.calibrations.get(name) or {}) if config is not None else {}
            native_approved = (mode == 'assisted' and calibration.get('enabled') is True
                               and calibration.get('calibration_validated') is True
                               and calibration.get('measurement_method') == WHOLE_METHODS[name])
            normalized = config is not None and (
                calibration.get('measurement_method') == CALIBRATION_METHODS[name]
                or mode in {'assisted', 'experimental'} and name in {'color', 'texture'}
                or name == 'size' and CALIBRATION_METHODS[name] in geometry_calibrations
            ) and not native_approved
            observed = ((whole.get('calibration_features') if normalized else whole.get('features')) or {}).get(name) or {}
            if name == 'crack' and (mode == 'experimental' or mode == 'assisted'
                    and not (calibration.get('enabled') and calibration.get('calibration_validated'))):
                observed = (whole.get('features') or {}).get(name) or {}
                normalized = False
            expected=CALIBRATION_METHODS[name] if normalized else WHOLE_METHODS[name]
            producer_method=observed.get('measurement_method')
            protocol_ok=producer_method==expected
            issues=[]
            if name=='size' and observed.get('measurement_reliable'):
                from src.inference.measurement_readiness import size_issues
                issues=size_issues(observed.get('raw_measurements') or {},producer_method,analysis.get('whole_fish_geometry_overlay'))
            output[name] = {**observed,'raw_measurements':dict(observed.get('raw_measurements') or {}),
                'measurement_method':producer_method or expected,
                'measurement_scope':WHOLE_SCOPE,'measurement_reliable':bool(current and protocol_ok and not issues and observed.get('measurement_reliable')),
                'visibility_complete': not (meta.get('clipped') or meta.get('shared_pixels_excluded')
                    or meta.get('feature_mask_partial_crop') or meta.get('full_fish_measurements_allowed') is False),
                'measurement_reason':('current_exclusive_whole_fish_source_unavailable' if not current else
                    'measurement_producer_protocol_missing_or_mismatched' if observed and not protocol_ok else
                    '; '.join(issues) if issues else observed.get('measurement_reason', whole.get('reason',
                                                                                                 'normalized_whole_fish_measurements_unavailable'))),
                'measurement_issues':issues,
                'normalization':deepcopy(whole.get('normalization') or {}) if normalized else None}
        return _measurement_hierarchy(output, analysis, identity, source_context, config)
    common = owned(metadata, identity, source_context)
    geometry = analysis.get('fish_geometry') or {}
    values = geometry if geometry.get('measurement_validated') else geometry.get('candidate_measurements') or {}
    allowed_geometry = {'experimental_mask_requires_ownership_validation', 'overlapping_parent_fish'}
    geometry_ok = common and not set(geometry.get('reasons') or []) - allowed_geometry
    size = {k: values.get(k) for k in ('fish_length_px', 'max_body_width_px', 'representative_body_width_px',
        'anatomical_width_to_length_ratio', 'anatomical_height_to_width_ratio', 'body_width_to_length_ratio', 'body_width_profile_cv')}
    if (geometry.get('physical_calibration') or {}).get('validated') is True:
        size.update(fish_length_cm=geometry.get('fish_length_cm'), max_body_width_cm=geometry.get('max_body_width_cm'))
    size_ok = geometry_ok and all(finite(size[k]) and size[k] > 0 for k in ('fish_length_px', 'max_body_width_px',
        'anatomical_width_to_length_ratio', 'anatomical_height_to_width_ratio'))
    if size_ok:
        size_ok = (math.isclose(size['anatomical_width_to_length_ratio']*size['anatomical_height_to_width_ratio'], 1., rel_tol=1e-4)
                   and math.isclose(size['max_body_width_px']/size['fish_length_px'], size['anatomical_width_to_length_ratio'], rel_tol=1e-4))
    color = (analysis.get('color') or {}).get('Body') or {}
    color_ok = (common and color.get('status') == 'measured' and color.get('foreground_only') is True
                and owned(color.get('mask_metadata'), identity, source_context))
    color_values = {k: color.get(k) for k in ('mean_hue_deg', 'mean_saturation', 'mean_value',
        'yellow_ratio_proxy', 'brown_ratio_proxy', 'dark_patch_ratio_proxy', 'discoloration_coverage_proxy', 'specular_ratio_proxy')}
    texture = (analysis.get('supporting_image_measurements') or {}).get('texture') or {}
    texture_ok = (common and texture.get('status') == 'measured'
                  and owned(texture.get('mask_metadata'), identity, source_context))
    texture_values = dict(texture.get('values') or {})
    texture_ok = texture_ok and texture_values.get('glcm_valid_pair_count', 0) > 0 and texture_values.get('lbp_valid_pixel_count', 0) > 0
    line = damage.get('estimated_length_px')
    length = size.get('fish_length_px')
    crack_values = {'candidate_count': len(damage.get('locations') or []), 'candidate_length_px': line,
        'candidate_length_to_fish_length': line/length if finite(line) and finite(length) and length > 0 else None,
        'candidate_area_px': sum(r.get('area_px', 0) for r in damage.get('locations') or [])}
    pixels = metadata.get('feature_foreground_pixels') or (metadata.get('ownership') or {}).get('metrics', {}).get('foreground_pixels')
    crack_values['candidate_area_to_fish_area'] = crack_values['candidate_area_px']/pixels if finite(pixels) and pixels > 0 else None
    if damage.get('status') == 'not_detected':
        crack_values.update(candidate_length_px=0., candidate_length_to_fish_length=0.)
    crack_ok = (common and geometry_ok and damage.get('status') in {'suspected', 'not_detected'}
                and owned(damage.get('mask_metadata'), identity, source_context)
                and finite(crack_values['candidate_length_to_fish_length']))
    output = {}
    for name, raw, reliable, reason in (
        ('size', size, size_ok, 'size_geometry_ownership_or_complete_profile_unavailable'),
        ('crack', crack_values, crack_ok, 'surface_support_or_anatomical_length_unavailable'),
        ('color', color_values, color_ok, 'fish_owned_body_color_unavailable'),
        ('texture', texture_values, texture_ok, 'fish_owned_texture_or_interior_samples_unavailable')):
        output[name] = {'raw_measurements': {k: v if finite(v) else None for k, v in raw.items()},
                        'measurement_reliable': bool(reliable), 'measurement_method': METHODS[name],
                        'measurement_reason': 'current_fish_owned_measurements' if reliable else reason}
    return _measurement_hierarchy(output, analysis, identity, source_context, config)


def calibrated_evidence(feature, measured, config, source_context):
    result = {**measured, 'eligible': False, 'class_evidence': {}, 'calibration_id': None,
              'reason': measured['measurement_reason']}
    calibration = (config.geometry_calibrations.get(measured['measurement_method']) if feature == 'size' else None) or config.calibrations.get(feature) or {}
    if feature == 'size' and measured['measurement_method'] in SCOPED_SIZE_METHODS:
        calibration = config.geometry_calibrations.get(measured['measurement_method']) or {}
    result.update(calibration_enabled=bool(calibration.get('enabled')),
        measurement_source_id=source_context.get('source_id'), calibration_source_id=calibration.get('source_id'),
        calibration_validated=bool(calibration.get('calibration_validated')),
        calibration_protocol_matches=calibration.get('measurement_method') == measured['measurement_method'],
        calibration_id=calibration.get('calibration_id'),
        calibration_validation=deepcopy(calibration.get('validation_metrics')),
        calibration_failure_reasons=deepcopy(calibration.get('validation_failure_reasons', [])),
        additional_evidence_needed=calibration.get('additional_evidence_needed'),
        class_reference_ranges=deepcopy(calibration.get('class_reference_ranges')),
        label_scope=calibration.get('label_scope'),
        calibration_basis=calibration.get('validation_basis'))
    if not measured['measurement_reliable']:
        return result
    if config.weight_profile != '70_30' and calibration.get('enabled') and not require_paired_validation(
            feature, calibration, config.policy_id).get('enabled'):
        result.update(reason='weight_profile_validation_required', calibration_validated=False)
        return result
    polygon = calibration.get('body_region_source') == POLYGON_SOURCE
    if measured.get('body_region_method_changed') or polygon:
        if (polygon and measured.get('body_region_method_changed')
                and measured.get('body_region_source') == POLYGON_SOURCE
                and calibration.get('measurement_implementation_sha256') == POLYGON_IMPLEMENTATION_SHA256):
            result['body_protocol_verified'] = True
        else:
            result.update(reason='independent_body_polygon_requires_separate_calibration',
                          calibration_protocol_matches=False, calibration_validated=False)
            return result
    if calibration.get('measurement_method') and calibration['measurement_method'] != measured['measurement_method']:
        result['reason'] = 'calibration_measurement_protocol_mismatch'
        return result
    if not calibration.get('enabled') or not calibration.get('calibration_validated'):
        result['reason'] = ('class_calibration_failed_acquisition_holdout_validation'
            if calibration.get('validation_metrics') else 'independently_validated_class_calibration_unavailable')
        return result
    result['calibration_id'] = calibration['calibration_id']
    if calibration.get('measurement_method') != measured['measurement_method']:
        result['reason'] = 'calibration_measurement_protocol_mismatch'
        return result
    if calibration['source_id'] != source_context.get('source_id'):
        result['reason'] = 'calibration_capture_context_mismatch'
        return result
    paired = (calibration.get('paired_model2_validation') or {}).get('provenance') or {}
    if paired and paired.get('model2_checkpoint_sha256') != source_context.get('model2_checkpoint_sha256'):
        result['reason'] = 'paired_model2_checkpoint_mismatch'
        return result
    if measured['measurement_method'] in CALIBRATION_METHODS.values():
        normalization = measured.get('normalization') or {}
        if normalization.get('protocol') != calibration.get('normalization_protocol'):
            result['reason'] = 'normalization_protocol_unavailable_or_mismatched'
            return result
        if normalization.get('visibility_scope') not in calibration.get('supported_visibility_scopes',[]):
            result['reason'] = 'visible_region_scope_not_validated_by_references'
            return result
    if calibration.get('evidence_model'):
        from src.inference.whole_fish_distributions import density_prediction
        density=calibration['evidence_model'];probability,covered=density_prediction(density,measured['raw_measurements'])
        if not covered:
            result['reason']='outside_reviewed_reference_support'
            return result
        result.update(eligible=True,class_evidence={**{grade:float(probability[i]) for i,grade in enumerate(QUALITY_GRADES)},'Rejected':0.},
            reason='verified_whole_fish_class_conditional_density',reference_count=density['reference_records'],
            independent_reference_groups=density['independent_source_groups'],
            evidence_model_schema=density['schema'],review_provenance=deepcopy(calibration['review_provenance']))
        return result
    matches = matching_bin(measured['raw_measurements'], calibration['bins'])
    if len(matches) != 1:
        result['reason'] = 'outside_reviewed_reference_support'
        return result
    population=calibration['reference_records']
    indices=[i for i,r in enumerate(population) if matching_bin(r['metrics'],calibration['bins'])==matches]
    records=[population[i] for i in indices]
    if calibration.get('class_balanced'):
        population_weights=balanced_reference_weights(population)
        weights=[population_weights[i] for i in indices]
    else:
        weights = [1./sum(other['capture_group'] == r['capture_group'] for other in records)
                   if calibration.get('source_balanced') else 1. for r in records]
    prior_strength = calibration.get('prior_strength', 0.)
    prior = calibration.get('class_prior') or {}
    denominator = sum(weights)+prior_strength
    evidence = {g: (sum(w for r, w in zip(records, weights) if r['grade'] == g)
                    +prior_strength*prior.get(g, 0.))/denominator for g in GRADE_NAMES}
    result.update(eligible=True, class_evidence=evidence,
                  reason='reviewed_empirical_class_evidence', reference_bin=matches[0], reference_count=len(records),
                  independent_reference_groups=len({r['capture_group'] for r in records}),
                  label_scope=calibration.get('label_scope', 'reviewed_quality'),
                  reference_specimen_ids=[r['specimen_id'] for r in records],
                  review_provenance=deepcopy(calibration['review_provenance']))
    return result


def verified_pair(analysis, identity, frame_id, policy):
    """Respect the independent anatomical review, including per-region exclusions."""
    audit = analysis.get('anatomical_verification') or {}
    quality = analysis.get('frame_quality') or {}
    latest = quality.get('latest') or {}
    if (not {'Head', 'Body', *policy.required_regions()}.issubset(analysis.get('observed_regions') or ())
            or analysis.get('fish_id', identity) != identity
            or quality.get('parent_usable') is False or latest.get('usable') is False
            or latest.get('association_ambiguous') or latest.get('model2_available') is False
            or audit.get('automatic_rejection') or audit.get('fish_id', identity) != identity
            or audit.get('frame_id') not in (None, frame_id)):
        return False
    for name in ('Head', 'Body'):
        part = (analysis.get('part_results') or {}).get(name) or {}
        primary = (audit.get('primary') or {}).get(name) or {}
        reviewed = (audit.get('parts') or {}).get(name) or {}
        confidence = part.get('presence_confidence', primary.get('confidence'))
        if (part.get('present') is False or part.get('excluded_from_final_grade')
                or part.get('anatomical_identity_verified') is False
                or part.get('anatomical_state', 'PRESENT') != 'PRESENT'
                or reviewed.get('state') != 'PRESENT'
                or primary.get('association_valid') is not True
                or primary.get('fish_id', identity) != identity or primary.get('frame_id') not in (None, frame_id)
                or not finite(confidence) or not policy.minimum_part_confidence <= confidence <= 1):
            return False
    return True


def _regional_winner(analysis, region, policy):
    evidence = ((analysis.get('part_results') or {}).get(region) or {}).get('grade_evidence') or {}
    if not evidence:
        return None
    grade = max(evidence, key=evidence.get)
    return grade if (evidence[grade] >= policy.final_verdict_threshold
                     and all(value < evidence[grade] for other, value in evidence.items() if other != grade)) else None


def _required_rejection_conflict(analysis, policy):
    parts = analysis.get("part_results") or {}
    return any(((parts.get(region) or {}).get("grade_evidence") or {}).get("Rejected", 0.) >= policy.final_verdict_threshold
               for region in ("Head", "Body"))


def _trusted_score_recovery(analysis, components, config, policy, grade):
    """Validated quality evidence may resolve a score hold despite unrelated experimental signals."""
    if not config.requires_calibrated_change or not calibrated_change_supported(components, config, policy, grade):
        return False
    return (not _required_rejection_conflict(analysis, policy)
            and any(_regional_winner(analysis, region, policy) == grade for region in ('Head', 'Body')))


def combine_components(components, weights):
    active = {}
    paired_surface = all((components.get(n) or {}).get('eligible') for n in ('crack', 'texture'))
    for name, entry in components.items():
        reliability = entry.get('measurement_reliability', 1.)
        # A leave-one-out calculation releases the surviving feature's share.
        if not paired_surface and 'unpooled_reliability' in entry:
            reliability = entry['unpooled_reliability']
        if (entry['eligible'] and weights[name] > 0 and finite(reliability) and 0 < reliability <= 1
                and entry.get('class_evidence') and all(finite(v) and 0 <= v <= 1 for v in entry['class_evidence'].values())):
            active[name] = weights[name]*reliability
    denominator = sum(active.values())
    effective = {name: active.get(name, 0.)/denominator if denominator else 0. for name in weights}
    scores = {g: sum(effective[name]*components[name]['class_evidence'].get(g, 0.) for name in active) for g in GRADE_NAMES}
    return scores, effective


def calibrated_change_supported(components, config, policy, grade):
    """A change must survive removing every provisional feature, including correlated ones."""
    trusted = {key: entry for key, entry in components.items() if key == 'model2' or (
        entry['eligible'] and entry.get('scoring_basis') == 'validated'
        and entry.get('calibration_validated') and entry.get('calibration_protocol_matches'))}
    if len(trusted) < 2 or grade not in QUALITY_GRADES:
        return False
    for name, entry in trusted.items():
        if name != 'model2' and entry['class_evidence'].get(grade, 0.) <= max(
                entry['class_evidence'].get(g, 0.) for g in GRADE_NAMES if g != grade):
            return False
    scores, _ = combine_components(trusted, config.weights)
    margin = scores[grade] - max(scores[g] for g in GRADE_NAMES if g != grade)
    return scores[grade] >= policy.final_verdict_threshold and margin > 1e-12 and margin >= policy.minimum_grade_margin


def review_recommendation(analysis, report, policy):
    """Resolve a score conflict for review only, without changing votes or locks."""
    components = report['components']
    scores = report['combined_scores']
    restricted = set(((analysis.get('feature_fusion') or {}).get('eligibility') or {}).get('restricted_grades') or ())
    votes = {region: _regional_winner(analysis, region, policy) for region in analysis['observed_regions']}
    required = {votes.get('Head'), votes.get('Body')}
    if None in required or 'Rejected' in required or _required_rejection_conflict(analysis, policy):
        return None
    ranked = sorted((g for g in GRADE_NAMES if g not in restricted), key=scores.get, reverse=True)
    if len(ranked) < 2:
        return None
    first, second = ranked[:2]
    margin = scores[first] - scores[second]
    if first not in required or margin <= 1e-12 or margin < policy.minimum_grade_margin:
        return None
    used = {k: v['effective_weight'] for k, v in components.items() if v['effective_weight'] > 0}
    grade = first
    reason = 'Weighted leader agrees with a required region. Automatic grading gates were not met.'
    crack = components['crack']
    candidate = crack.get('crack_hypothesis') or {}
    # Limit only the recommendation. The detected line is not an adjudicated
    # fracture and cannot authorize either a downgrade or a rejection.
    if (first == 'Class A' and second == 'Class B' and second in required and 'crack' in used
            and candidate.get('meets_class_b_size') is True
            and report['current_observation_frame_id'] is not None
            and report['feature_observation_frame_id'] == report['current_observation_frame_id']):
        grade = second
        reason = ('A required region supports Class B and an owned line meets the Class B size criterion. '
                  'Verify damage before accepting this recommendation.')
    return dict(grade=grade, status='LOW_CONFIDENCE_REVIEW', automatic=False, support=scores[grade],
                weighted_leader=first, leader_margin=margin, regional_votes=votes, weights=used, reason=reason)


def apply_supporting_fusion(observation, damage, metadata, config, policy, *, source_context, feature_window=None,
                            retention_limit=0):
    if not config.enabled or 'supporting_feature_fusion' in observation.analysis:
        return observation
    # Source pixels, masks and diagnostic contours are read-only here. Copy
    # each changed mapping along its path instead of cloning every overlay.
    analysis = dict(observation.analysis)
    fusion = dict(analysis.get('feature_fusion') or {})
    primary = fusion.get('primary_anatomical') or {}
    model_scores = dict(primary.get('scores') or analysis.get('weighted_scores') or {})
    original_model_scores = dict(model_scores)
    if any(not finite(model_scores.get(g)) or not 0 <= model_scores[g] <= 1 for g in GRADE_NAMES):
        return observation
    raw = measurements(analysis, damage, metadata, observation.track_id, source_context, config)
    mode = config.mode
    assisted = mode == 'assisted'
    provisional_enabled = mode in {'assisted', 'experimental'}
    reasons = set(analysis.get('reason_codes') or [])
    integrity = (analysis.get('head_integrity') or {}).get('grade_effect')
    anatomy_ready = {'Head', 'Body'}.issubset(analysis.get('observed_regions') or [])
    quality_reasons = {UG_LOW_GRADE_SUPPORT, UG_LOW_MARGIN}
    protected = (observation.quality == 'Rejected' or bool(analysis.get('override'))
                 or integrity in {'reject', 'withhold'} or (analysis.get('anatomical_verification') or {}).get('automatic_rejection')
                 or (fusion.get('structural') or {}).get('used_for_grading')
                 or any((fusion.get(key) or {}).get('resolved_score_hold')
                        or (fusion.get(key) or {}).get('contribution_applied') for key in ('geometric', 'color')))
    recovering = observation.quality not in QUALITY_GRADES and not protected
    if recovering:
        anatomy_ready = anatomy_ready and verified_pair(analysis, observation.track_id, source_context.get('frame_id'), policy)
    provisional = {}
    corroborate = None
    class_c_attributes = False
    if provisional_enabled:
        from src.inference.experimental_support_policy import clear_body_vote, provisional_evidence
        provisional, class_c_attributes = provisional_evidence(
            raw, analysis, config.comparison_features, config.size_references, config.provisional_thresholds,
            allow_body_highlights=clear_body_vote(analysis, 'Class C', policy.final_verdict_threshold),
            extended_appearance=config.body_first, crack_class_b_width_fraction=config.crack_class_b_width_fraction,
            require_crack_structure=config.require_crack_structure)
        if assisted or config.body_first:
            from src.inference.experimental_support_policy import corroboration_reason
            corroborate = corroboration_reason
    supporting = {}
    for name, entry in raw.items():
        result = calibrated_evidence(name, entry, config, source_context)
        # Keep the reason a calibration could not be used even when provisional
        # evidence from this frame can still contribute.
        result['calibration_exclusion_reason'] = None if result['eligible'] else result['reason']
        if assisted:
            result['provisional_attributes'] = provisional[name]['provisional_attributes']
        if provisional_enabled and (not (assisted or config.body_first) or not result['eligible']):
            proposal = provisional[name]
            evidence = proposal['provisional_class_evidence']
            result.update(proposal)
            if evidence and result['measurement_reliable']:
                result.update(eligible=True, class_evidence=evidence, reason=proposal['experimental_reason'],
                              scoring_basis='experimental_unvalidated')
            elif not result['eligible'] and result['measurement_reliable']:
                result['reason'] = proposal['experimental_reason']
        if result.get('scoring_basis') != 'experimental_unvalidated':
            result['measurement_reliability'] = 1. if result['measurement_reliable'] else 0.
            result['scoring_basis'] = 'validated' if result['eligible'] else None
        if not finite(result['measurement_reliability']) or not 0 < result['measurement_reliability'] <= 1:
            if result['eligible']:
                result.update(eligible=False, class_evidence={}, reason='invalid_measurement_reliability')
        if mode == 'baseline' or name not in config.comparison_features or not config.weights[name]:
            result.update(eligible=False, class_evidence={}, reason='excluded_by_comparison_policy')
        supporting[name] = result
    # Provisional surface features may describe the same edges. Share a
    # single budget so a weak crack cannot erase texture or count it twice.
    if (provisional_enabled and supporting['crack']['eligible'] and supporting['texture']['eligible']
            and not supporting['texture'].get('candidate_pixels_excluded')):
        if supporting['crack'].get('crack_hypothesis'):
            if supporting['texture']['scoring_basis'] == 'validated':
                supporting['crack'].update(eligible=False, class_evidence={},
                                           reason='shared_pixels_reserved_for_validated_texture')
            else:
                masses = [config.weights[n] * supporting[n]['measurement_reliability'] for n in ('crack', 'texture')]
                factor = max(masses) / sum(masses)
                for name in ('crack', 'texture'):
                    entry = supporting[name]
                    reliability = entry['measurement_reliability']
                    entry.update(surface_pool_factor=factor, unpooled_reliability=reliability,
                                 measurement_reliability=reliability * factor)
        else:
            supporting['texture'].update(eligible=False, class_evidence={}, reason='surface_signal_already_attributed_to_crack')

    current_frame_id = source_context.get('frame_id')
    evidence_frame_id = current_frame_id
    retained_reason = None
    if feature_window is not None:
        scope = (observation.track_id, source_context.get('source_id'), source_context.get('model2_checkpoint_sha256'),
                 config.policy_id, config.mode, config.calibration_sha256)
        if feature_window and feature_window[-1][3] != scope:
            feature_window.clear()
        if protected or not anatomy_ready or reasons - quality_reasons - {'GR_CONFIDENT', 'UG_TEMPORAL_EVIDENCE'}:
            feature_window.clear()
        elif current_frame_id is not None:
            # A high-scoring historical frame cannot replace a current crack
            # observation or current calibration in the new profiles.
            if assisted or config.requires_calibrated_change:
                latest = (analysis.get('frame_quality') or {}).get('latest') or {}
                sampling = latest.get('adaptive_segmentation') or {}
                stable_gap = (feature_window and sampling.get('backend') == 'geometry_only'
                              and sampling.get('last_reason') == 'stable_geometry_waiting_for_refresh'
                              and isinstance(current_frame_id, int) and isinstance(feature_window[-1][0], int)
                              and 0 < current_frame_id - feature_window[-1][0] <= retention_limit)
                fresh = {name for name, entry in supporting.items() if entry['eligible']}
                # Only a genuine scheduling gap can reuse a native observation.
                # A partial low-reliability refresh of the *same* signal must
                # not erase a more complete, agreeing source. Keep one entire
                # source frame, never splice scores or carry over a new defect.
                retain = bool(stable_gap and not fresh)
                if stable_gap and fresh and assisted and not fresh.intersection({'crack', 'texture'}):
                    previous = feature_window[-1][1]
                    available = {k for k, v in previous.items() if v['eligible']}
                    retain = (fresh < available and 'crack' not in available and
                              not supporting['crack'].get('measurement_reliable') and
                              not any(item.get('measurement_reliable') for name, item in supporting.items()
                                      if name not in fresh) and all(
                                  previous[k]['scoring_basis'] == supporting[k]['scoring_basis']
                                  and previous[k]['measurement_reliability'] >= supporting[k]['measurement_reliability']
                                  and previous[k]['class_evidence'] == supporting[k]['class_evidence']
                                  for k in fresh))
                if retain:
                    evidence_frame_id, supporting, class_c_attributes, _ = feature_window[-1]
                    retained_reason = ('stable_deferred_matching_partial_evidence' if fresh
                                       else 'stable_geometry_waiting_for_refresh')
                else:
                    feature_window.clear()
                    if fresh:
                        feature_window.append((current_frame_id, supporting, class_c_attributes, scope))
            else:
                if not feature_window or feature_window[-1][0] != current_frame_id:
                    feature_window.append((current_frame_id, supporting, class_c_attributes, scope))
                evidence_frame_id, supporting, class_c_attributes, _ = max(
                    reversed(feature_window),
                    key=lambda item: sum(config.weights[name]*entry['measurement_reliability']
                                         for name, entry in item[1].items() if entry['eligible']))
            supporting = deepcopy(supporting)

    # A first usable frame may seed the track window. Only a temporally
    # ready observation may publish a resolution or recommendation.
    if recovering and (analysis.get('temporal_stability') or {}).get('ready') is False:
        anatomy_ready = False
    resolution = None
    if mode == 'experimental' and not config.body_first and config.weight_profile != '100_0' and evidence_frame_id == current_frame_id:
        from src.inference.anatomical_resolution import resolve_regional_conflict
        model_scores, resolution = resolve_regional_conflict(analysis, model_scores, supporting, policy)
    components = {'model2': {'eligible': True, 'measurement_reliable': True, 'reason': 'original_model2_anatomical_support',
        'measurement_reliability': 1., 'scoring_basis': 'model2',
        'raw_measurements': {'internal_effective_weights': analysis.get('effective_weights')}, 'class_evidence': model_scores}}
    components.update(supporting)
    scores, effective = combine_components(components, config.weights)
    # Evaluate the calibrated path independently. Unvalidated features can
    # otherwise dilute a passing reviewed result or tip it across a gate.
    validated_recovery = False
    exploratory_scores = None
    validated_change = False
    score_hold = recovering and reasons and reasons <= quality_reasons
    supported = observation.quality in QUALITY_GRADES and not protected
    if ((score_hold or supported) and anatomy_ready and config.requires_calibrated_change
            and (current_frame_id is not None or source_context.get('frame_pixels_sha256'))
            and evidence_frame_id == current_frame_id
            and (analysis.get('temporal_stability') or {}).get('ready') is not False
            and not _required_rejection_conflict(analysis, policy)):
        restricted = (fusion.get('eligibility') or {}).get('restricted_grades') or []
        trusted = {k: v for k, v in components.items() if k == 'model2' or (
            v['eligible'] and v.get('scoring_basis') == 'validated' and v.get('calibration_validated')
            and v.get('calibration_protocol_matches'))}
        if len(trusted) > 1:
            vetted, weights = combine_components(trusted, config.weights)
            winner = max(vetted, key=vetted.get)
            # Provisional votes must neither tip nor veto a validated change.
            # Score-only holds additionally need agreement from a required part.
            if winner not in restricted and winner != observation.quality and (
                    _trusted_score_recovery(analysis, trusted, config, policy, winner) if recovering
                    else calibrated_change_supported(trusted, config, policy, winner)):
                validated_recovery = recovering
                validated_change = not recovering
                exploratory_scores, scores, effective = scores, vetted, weights
                for key, entry in supporting.items():
                    if key not in trusted and entry['eligible']:
                        entry.update(eligible=False, reason='excluded_from_validated_score_recovery'
                                     if recovering else 'excluded_from_validated_grade_change')
    from src.inference.decision_audit import unit
    for name, entry in components.items():
        entry["measurement_units"] = {k:unit(k) for k,v in (entry.get("raw_measurements") or {}).items() if finite(v)}
        entry.update(configured_weight=config.weights[name], effective_weight=effective[name],
                     calculation_status='measured' if any(finite(v) for v in entry['raw_measurements'].values()) or name == 'model2' and any(model_scores.values()) else 'unavailable',
                     validation_status=(entry['scoring_basis'] if entry['eligible'] else 'excluded'),
                     exclusion_reason=None if entry['eligible'] else entry['reason'], applied_weight=0.,
                     used_in_final_decision=False,
                     actual_weighted_contribution={g: 0. for g in GRADE_NAMES},
                     weighted_contribution={g: effective[name]*entry['class_evidence'].get(g, 0.) for g in GRADE_NAMES})
    report = {'schema_version': 'supporting_feature_fusion_v1', 'configuration': config.snapshot(), 'components': components,
        'configured_weight_total': sum(config.weights.values()), 'effective_weight_total': sum(effective.values()),
        'score_scale': 'bounded_evidence_support_not_calibrated_probability',
        'feature_observation_frame_id': evidence_frame_id,
        'retained_observation_reason': retained_reason,
        'current_observation_frame_id': current_frame_id,
        'feature_observations_considered': len(feature_window) if feature_window is not None else 1,
        'experimental': False,
        'original_grade': observation.quality or 'Ungraded', 'original_support': observation.quality_confidence,
        'original_model2_scores': original_model_scores, 'changed_classification': False,
        'final_grade': observation.quality or 'Ungraded', 'final_support': observation.quality_confidence,
        'combined_scores': scores, 'contribution_applied': False,
        'independent_head_integrity': deepcopy(analysis.get('head_integrity') or {})}
    analysis['supporting_feature_fusion'] = report
    report['anatomical_conflict_resolution'] = resolution

    if validated_recovery:
        report.update(validated_score_recovery=True, exploratory_scores=exploratory_scores)

    if validated_change:
        report.update(validated_grade_change=True, exploratory_scores=exploratory_scores)

    def unchanged(reason):
        report['reason'] = reason
        model_only = reason == 'model_only_all_supporting_features_excluded'
        numeric_model = (observation.quality in GRADE_NAMES and not analysis.get('override')
                         and not fusion.get('contributions_applied')
                         and integrity not in {'reject','withhold'} and observation.quality_confidence is not None)
        if (not assisted and model_only) or (assisted and observation.quality in QUALITY_GRADES and not protected) or numeric_model:
            model2 = components['model2']
            model2.update(used_in_final_decision=True, applied_weight=1.,
                          actual_weighted_contribution=dict(original_model_scores), exclusion_reason=None)
            report['original_model2_decision'] = {'used': True, 'applied_weight': 1.,
                'actual_weighted_contribution': dict(original_model_scores), 'reason': reason}
        for name in METHODS:
            if components[name]['eligible']:
                components[name]['exclusion_reason'] = reason
        report['applied_weight_total'] = sum(entry['applied_weight'] for entry in components.values())
        analysis['grading_evidence_mode'] = 'model2_baseline' if report.get('original_model2_decision') else 'independent_or_withheld'
        if (recovering and anatomy_ready and reasons and reasons <= quality_reasons
                and mode != 'baseline' and config.weight_profile != '100_0'):
            advice = review_recommendation(analysis, report, policy)
            if advice:
                report['review_recommendation'] = advice
                analysis['verdict_status'] = 'NEEDS_REVIEW'
        return replace(observation, analysis=analysis)

    if protected:
        return unchanged('independent_integrity_or_existing_rejected_decision_preserved')
    if not anatomy_ready:
        return unchanged('essential_anatomy_or_original_evidence_gates_not_satisfied')
    if recovering and (not reasons or reasons - quality_reasons):
        return unchanged('original_evidence_quality_or_temporal_gate_not_satisfied')
    if (config.requires_calibrated_change and observation.quality not in QUALITY_GRADES
            and reasons and reasons <= quality_reasons and _required_rejection_conflict(analysis, policy)):
        return unchanged('required_region_rejection_needs_independent_evidence')
    if recovering and config.requires_calibrated_change and not validated_recovery and any(
            c['eligible'] and c.get('scoring_basis') == 'validated' for c in supporting.values()):
        return unchanged('validated_features_or_anatomical_agreement_insufficient')
    if not any(components[name]['eligible'] for name in METHODS):
        return unchanged('model_only_all_supporting_features_excluded')
    experimental = any(c['eligible'] and c['scoring_basis'] == 'experimental_unvalidated' for c in supporting.values())
    restricted = set((fusion.get('eligibility') or {}).get('restricted_grades') or [])
    report['restricted_grades'] = sorted(restricted)
    report['provisional_class_c_attributes_supported'] = class_c_attributes if provisional_enabled else None
    if assisted and config.weight_profile == '70_30' and feature_window is None and current_frame_id is not None and evidence_frame_id == current_frame_id:
        promotion = apply_class_c_appearance(observation, analysis, config.class_c_appearance, policy, source_context,
                                             config.provisional_thresholds['body_highlight_exposure_v90'])
        if promotion is not None:
            return promotion
    ranking = sorted((g for g in GRADE_NAMES if g not in restricted), key=lambda g: (-scores[g], GRADE_NAMES.index(g)))
    if len(ranking) < 2:
        return unchanged('not_enough_eligible_grade_alternatives')
    first, second = ranking[:2]
    requires_class_c_attributes = mode == 'experimental' and not class_c_attributes and observation.quality != 'Class C'

    def passes(top, runner, values, attributes=class_c_attributes):
        requires_attributes = mode == 'experimental' and not attributes and observation.quality != 'Class C'
        return (top != 'Rejected' and (top != 'Class C' or not requires_attributes)
                and values[top] >= policy.final_verdict_threshold and values[top]-values[runner] > 1e-12
                and values[top]-values[runner] >= policy.minimum_grade_margin)

    accepted = passes(first, second, scores)
    if (config.body_first and observation.quality == 'Class A'
            and not (accepted and first in {'Class B', 'Class C'}
                     and calibrated_change_supported(components, config, policy, first))):
        from src.inference.experimental_support_policy import apply_large_crack_limit
        limited = apply_large_crack_limit(observation, analysis, policy, source_context)
        if limited is not None:
            return limited
    # Supporting quality measurements cannot establish a new anatomical rejection.
    if first == 'Rejected':
        return unchanged('supporting_quality_cannot_create_rejected_decision')
    if config.requires_calibrated_change and observation.quality in QUALITY_GRADES and first != observation.quality:
        if not accepted or not validated_change:
            return unchanged('grade_change_requires_matching_calibrated_evidence')
    elif (accepted and observation.quality not in QUALITY_GRADES and reasons and reasons <= quality_reasons
          and _trusted_score_recovery(analysis, components, config, policy, first)):
        report["validated_score_recovery"] = True
    elif corroborate and experimental:
        reason = corroborate(first, observation.quality, analysis, components, policy)
        if reason:
            return unchanged(reason)
        if not accepted:
            return unchanged('corroborated_support_below_decision_threshold')
    if not accepted and (experimental or config.requires_calibrated_change) and observation.quality in QUALITY_GRADES:
        return unchanged('unvalidated_conflict_retains_supported_grade' if experimental
                         else 'insufficient_combined_support_retains_original_grade')
    if not accepted and recovering:
        advice = review_recommendation(analysis, report, policy)
        if advice:
            report['review_recommendation'] = advice
    grade = first if accepted else None
    final_support = scores[first] if accepted else None
    color_attributes = supporting['color'].get('provisional_attributes') or {}
    color_can_corroborate_class_c = supporting['color']['eligible'] and any(color_attributes.get(key) is True for key in (
        'shine_corroborates_class_c', 'body_highlights_corroborate_class_c'))
    for name in METHODS:
        entry = components[name]
        if not entry['eligible']:
            entry['actual_influence'] = {'used': False, 'reason': entry['reason']}
            continue
        without = {k: {**v, 'eligible': v['eligible'] and k != name} for k, v in components.items()}
        if resolution and resolution.get('applied'):
            without['model2']['class_evidence'], _ = resolve_regional_conflict(analysis, original_model_scores, without, policy)
        counter, _ = combine_components(without, config.weights)
        ordered = sorted((g for g in GRADE_NAMES if g not in restricted), key=lambda g: (-counter[g], GRADE_NAMES.index(g)))
        top, runner = ordered[:2]
        remaining_attributes = class_c_attributes and name != 'color' and (name != 'size' or color_can_corroborate_class_c)
        counter_accepted = passes(top, runner, counter, remaining_attributes)
        if config.requires_calibrated_change and observation.quality in QUALITY_GRADES and top != observation.quality:
            counter_accepted = counter_accepted and calibrated_change_supported(without, config, policy, top)
            fallback = observation.quality
        elif assisted or config.requires_calibrated_change:
            remaining_provisional = any(v['eligible'] and v.get('scoring_basis') == 'experimental_unvalidated'
                                        for v in without.values())
            if validated_recovery:
                counter_accepted = counter_accepted and _trusted_score_recovery(analysis, without, config, policy, top)
            elif remaining_provisional and not (observation.quality not in QUALITY_GRADES and reasons
                    and reasons <= quality_reasons and _trusted_score_recovery(analysis, without, config, policy, top)):
                counter_accepted = counter_accepted and not corroborate(top, observation.quality, analysis, without, policy)
            fallback = observation.quality or 'Ungraded'
        else:
            fallback = 'Ungraded'
        counter_grade = top if counter_accepted else fallback
        entry['actual_influence'] = {'used': True, 'grade_without_feature': counter_grade,
            'changed_classification': counter_grade != (grade or 'Ungraded'),
            'final_class_support_delta': scores[first]-counter[first]}
    combined_reason = 'weighted_evidence_accepted' if accepted else 'combined_support_or_margin_uncertain'
    if assisted and experimental and observation.quality not in QUALITY_GRADES and accepted:
        combined_reason = 'score_hold_resolved_by_corroborating_features'
    if validated_change:
        combined_reason = 'grade_changed_by_independently_validated_features'
    if report.get("validated_score_recovery"):
        combined_reason = "score_hold_resolved_by_independently_validated_features"
    if first == 'Class C' and requires_class_c_attributes and scores[first] >= policy.final_verdict_threshold:
        combined_reason = 'class_c_surface_shine_or_yellowing_and_complete_width_not_corroborated'
    report.update(contribution_applied=True, final_grade=grade or 'Ungraded', final_support=final_support, reason=combined_reason,
                  changed_classification=(grade or 'Ungraded') != report['original_grade'],
                  experimental=experimental, applied_weight_total=sum(effective.values()))
    for entry in components.values():
        entry['used_in_final_decision'] = entry['eligible']
        entry['applied_weight'] = entry['effective_weight'] if entry['eligible'] else 0.
        entry['actual_weighted_contribution'] = dict(entry['weighted_contribution'])
    for name in METHODS:
        if evidence_frame_id != current_frame_id:
            break
        entry = components[name]
        if name == 'size' and entry.get('measurement_method') in SCOPED_SIZE_METHODS:
            analysis['scoped_body_geometry'] = {**(analysis.get('scoped_body_geometry') or {}),
                'used_for_grading':entry['used_in_final_decision'], 'applied_weight':entry['applied_weight'],
                'actual_weighted_contribution':dict(entry['actual_weighted_contribution']), 'grading_mode':mode}
        whole_protocol = entry.get('measurement_method') in {WHOLE_METHODS[name],CALIBRATION_METHODS[name]}
        if whole_protocol or entry.get('measurement_method') == BODY_METHODS[name]:
            producer_group = 'calibration_features' if entry.get('measurement_method') == CALIBRATION_METHODS[name] else 'features'
            container_key = 'whole_fish_feature_measurements' if whole_protocol else 'body_feature_measurements'
            container = analysis.get(container_key) or {}
            producers = container.get(producer_group) or {}
            producer = producers.get(name)
            if producer is not None:
                analysis[container_key] = {**container, producer_group: {**producers, name: {
                    **producer, 'used_for_grading': entry['used_in_final_decision'],
                    'weighted_class_contribution': dict(entry['actual_weighted_contribution']),
                    'grading_mode': config.policy_id}}}
            overlay_key = ({'size':'whole_fish_geometry_overlay', 'crack':'whole_fish_surface_damage',
                'color':'whole_fish_mask_overlay', 'texture':'whole_fish_mask_overlay'} if whole_protocol else
                {'size':'body_geometry_overlay', 'crack':'body_surface_damage',
                'color':'body_window_overlay', 'texture':'body_window_overlay'})[name]
            overlay = analysis.get(overlay_key)
            if overlay is not None:
                contribution = {
                    'used_for_grading': entry['used_in_final_decision'], 'applied_weight': entry['applied_weight'],
                    'actual_weighted_contribution': dict(entry['actual_weighted_contribution'])}
                analysis[overlay_key] = {**overlay, 'grading_components': {
                    **(overlay.get('grading_components') or {}), name: contribution}}
    evidence_description = ('Feature-assisted score corroborated by Model 2. ' if assisted and experimental else
                            'Experimental feature-assisted verdict (unvalidated). ' if experimental else
                            'Validated feature-assisted evidence. ')
    explanation = (evidence_description +
        'Eligible measurements receive reliability-adjusted weights. ' +
        (f'Final {grade} support is {scores[first]:.4f}.' if accepted else 'Combined evidence fails the configured support or margin gate; Ungraded.'))
    analysis.update(final_grade=grade or 'Ungraded', ai_final_grade=grade or 'Ungraded', final_score=final_support, final_support=final_support,
        grading_evidence_mode='corroborated_feature_assisted' if assisted and experimental else
                              'experimental_unvalidated' if experimental else 'validated_feature_assisted',
        weighted_scores=scores, provisional_grade=first, provisional_score=scores[first], top_grade=first, top_support=scores[first],
        second_grade=second, second_support=scores[second], grade_margin=scores[first]-scores[second],
        verdict_status='AUTO_GRADED' if accepted else 'NEEDS_REVIEW',
        verdict_reason_code='GR_WEIGHTED_SUPPORT' if accepted else 'UG_WEIGHTED_SUPPORT_UNCERTAIN',
        reason_codes=['GR_WEIGHTED_SUPPORT'] if accepted else ['UG_WEIGHTED_SUPPORT_UNCERTAIN'], verdict_reason_text=explanation)
    superseded = []
    if components['color']['eligible']:
        superseded += ['HSV metrics are descriptive only', 'Color contribution:']
    if components['size']['eligible']:
        superseded += ['Width contribution inactive:']
        if components['size'].get('measurement_method') == METHODS['size'] and evidence_frame_id == current_frame_id:
            analysis['fish_geometry'] = {**analysis['fish_geometry'], 'used_for_grading': True,
                                         'grading_mode': config.policy_id}
    if components['crack']['eligible']:
        superseded += ['Structural contribution:']
        destination = ('whole_fish_surface_damage' if components['crack'].get('measurement_method') in {WHOLE_METHODS['crack'],CALIBRATION_METHODS['crack']} else
            'body_surface_damage' if components['crack'].get('measurement_method') == BODY_METHODS['crack'] else 'surface_damage')
        if destination == 'surface_damage':
            analysis[destination] = {k: deepcopy(v) for k, v in damage.items() if k != 'overlay_mask'}
        analysis[destination] = {**(analysis.get(destination) or {}), 'used_for_grading': True,
            'grading_mode': config.policy_id,
            'weighted_class_contribution': components['crack']['weighted_contribution']}
    if components['color']['eligible'] or components['texture']['eligible']:
        analysis['supporting_image_measurements'] = {**(analysis.get('supporting_image_measurements') or {}),
                                                      'used_for_final_grade': True}
    if components['color']['eligible'] and components['color'].get('measurement_method') not in {BODY_METHODS['color'], WHOLE_METHODS['color'],CALIBRATION_METHODS['color']}:
        color = analysis.get('color') or {}
        analysis['color'] = {**color, 'Body': {**(color.get('Body') or {}), 'used_for_grading': True,
            'grading_mode': config.policy_id,
            'weighted_class_contribution': components['color']['weighted_contribution']}}
    if components['texture']['eligible'] and components['texture'].get('measurement_method') not in {BODY_METHODS['texture'], WHOLE_METHODS['texture'],CALIBRATION_METHODS['texture']}:
        texture = analysis['supporting_image_measurements'].get('texture') or {}
        analysis['supporting_image_measurements']['texture'] = {**texture, 'used_for_grading': True,
            'grading_mode': config.policy_id,
            'weighted_class_contribution': components['texture']['weighted_contribution']}
    analysis['explanation'] = [text for text in analysis.get('explanation') or []
                               if not any(text.startswith(prefix) for prefix in superseded)]+[explanation]
    fusion.update(final_grade=grade or 'Ungraded', final_support=final_support, final_scores=scores,
        contributions_applied=['weighted_'+name for name in METHODS if components[name]['eligible']])
    analysis['feature_fusion'] = fusion
    return replace(observation, quality=grade, quality_confidence=final_support, quality_votes={g: round(v, 4) for g, v in scores.items()}, analysis=analysis)
