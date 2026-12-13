"""Reference-only empirical histograms, acquisition-family validation, no NN fit.

Targets are the existing annotated Body quality classes, not invented crack
labels or independent whole-fish grades. Source-image independence is checked;
physical-specimen independence is unknown in the supplied dataset.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from src.inference.body_feature_measurements import BODY_METHODS
from src.inference.supporting_feature_fusion import BODY_IMPLEMENTATION_SHA256, SupportingFusionConfig, GRADE_NAMES

CLASSES = GRADE_NAMES[:3]
CANDIDATES = {
    'size': ['body_width_to_length_ratio', 'body_region_width_cv'],
    'color': ['mean_saturation', 'mean_value', 'brown_ratio_proxy', 'yellow_ratio_proxy', 'dark_patch_ratio_proxy', 'mean_hue_deg'],
    'texture': ['glcm_contrast', 'glcm_homogeneity', 'glcm_entropy', 'lbp_nonuniform_ratio', 'edge_density_proxy', 'gradient_std_proxy'],
    'crack': ['candidate_count', 'candidate_length_to_body_region_length', 'candidate_area_to_body_area',
              'candidate_total_skeleton_to_body_region_length'],
}


def weights(rows):
    counts = Counter(r['capture_group'] for r in rows)
    return np.array([1/counts[r['capture_group']] for r in rows])


def label_vectors(rows):
    return np.array([[float(r['grade'] == g) for g in CLASSES] for r in rows])


def prior(rows):
    w = weights(rows)
    return np.average(label_vectors(rows), weights=w, axis=0)


def fit(rows, metric, count):
    values = np.array([r['metrics'][metric] for r in rows])
    order = np.argsort(values)
    w = weights(rows)[order]
    positions = (np.cumsum(w)-w/2)/sum(w)
    cuts = np.interp(np.linspace(0, 1, count+1), positions, values[order])
    edges = np.unique(np.r_[values.min(), cuts[1:-1], np.nextafter(values.max(), np.inf)])
    if len(edges) < 2 or values.min() == values.max(): return None
    if values.min() == 0 and np.count_nonzero(values == 0) > len(values)/4:
        positive = values[values > 0]
        if len(positive): edges = np.unique(np.r_[edges, np.nextafter(0., 1.), positive.min()])
    bins = []
    p = prior(rows)
    for lower, upper in zip(edges[:-1], edges[1:]):
        subset = [r for r in rows if lower <= r['metrics'][metric] < upper]
        if not subset: continue
        sw = weights(subset)
        frequency = (np.sum(label_vectors(subset)*sw[:, None], axis=0)+p)/(sum(sw)+1.)
        bins.append({'lower': float(lower), 'upper': float(upper), 'probabilities': frequency.tolist(),
                     'groups': len({r['capture_group'] for r in subset})})
    return {'metric': metric, 'bins': bins, 'prior': p.tolist()}


def predict(model, rows):
    output, covered = [], []
    for row in rows:
        value = row['metrics'][model['metric']]
        entry = next((b for b in model['bins'] if b['lower'] <= value < b['upper']), None)
        output.append(entry['probabilities'] if entry else model['prior'])
        covered.append(entry is not None)
    return np.asarray(output), np.asarray(covered)


def balanced_loss(rows, predictions):
    loss = np.sum((predictions-label_vectors(rows))**2, axis=1)
    w = weights(rows)
    return float(np.mean([np.average(loss[np.array([r['grade'] == g for r in rows])],
        weights=w[np.array([r['grade'] == g for r in rows])]) for g in CLASSES if any(r['grade'] == g for r in rows)]))


def validation(model, rows, bootstrap=300):
    predicted, covered = predict(model, rows)
    p = np.tile(model['prior'], (len(rows), 1))
    baseline = balanced_loss(rows, p)
    loss = balanced_loss(rows, predicted)
    groups = sorted({r['capture_group'] for r in rows})
    rng = np.random.default_rng(20261112)
    improvements = []
    for _ in range(bootstrap):
        chosen = rng.choice(groups, len(groups), replace=True)
        blocks = [np.flatnonzero(np.array([r['capture_group'] == group for r in rows])) for group in chosen]
        ids = np.concatenate(blocks)
        # Repeated draws are separate bootstrap clusters. Reusing the original
        # group ID would cancel their multiplicity under source balancing.
        selected = [{**rows[i], 'capture_group': f'bootstrap-draw-{draw}'}
                    for draw, block in enumerate(blocks) for i in block]
        improvements.append(balanced_loss(selected, p[ids])-balanced_loss(selected, predicted[ids]))
    actual = np.argmax(label_vectors(rows), axis=1)
    predicted_class = np.argmax(predicted, axis=1)
    matrix = [[int(np.count_nonzero((actual == i)&(predicted_class == j))) for j in range(3)] for i in range(3)]
    return {'records': len(rows), 'source_groups': len(groups), 'class_counts': dict(Counter(r['grade'] for r in rows)),
        'balanced_brier': loss, 'prior_balanced_brier': baseline, 'brier_improvement': baseline-loss,
        'source_group_bootstrap_improvement_90_interval': [float(np.quantile(improvements, .05)), float(np.quantile(improvements, .95))],
        'reference_support_coverage': float(np.mean(covered)), 'body_grade_accuracy': float(np.mean(actual == predicted_class)),
        'body_grade_confusion_matrix': matrix, 'not_whole_fish_or_crack_accuracy': True}


def rows_for(records, feature, metric):
    rows = []
    for source in records:
        measured = source['features'][feature]
        value = measured['raw_measurements'].get(metric)
        if source['grade'] not in CLASSES or not measured['measurement_reliable'] or not isinstance(value, (int, float)) or not math.isfinite(value):
            continue
        rows.append({**{k: source[k] for k in ('specimen_id', 'image_sha256', 'capture_group', 'grade', 'annotation_reference')},
            'source_split': source['source_split'], 'metrics': measured['raw_measurements'],
            'annotation_verified': True, 'measurement_validated': True, 'ownership_validated': True,
            'reviewer': 'COCO annotation author; personal reviewer identity not supplied',
            'label_scope': source['label_scope'], 'mask_manually_verified': False,
            'ownership_validation_basis': source['ownership_basis']})
    return rows


def select_candidate(candidates):
    """Compare paired skill, not raw losses on different availability cohorts.

    Length-normalized surface metrics can be missing where native area/count
    metrics exist. Their class priors/cohorts consequently differ. Selecting
    the smallest raw loss can prefer a less informative, smaller cohort.
    """
    return max(candidates, key=lambda c: (c['cv_prior_brier']-c['cv_brier'], -c['bins']))


def build(records, output):
    output.mkdir(parents=True, exist_ok=True)
    result = {'schema_version': 'supporting_feature_calibration_v1',
        'description': 'Data-derived Body-quality evidence; not crack diagnosis or independently labeled whole-fish quality.', 'features': {}}
    report = {'protocol': 'WIN-source reference CV; unseen phone-gallery acquisition family validation; original COCO test unused for selection',
        'physical_specimen_independence_known': False, 'thresholds_selected_on_test': False, 'features': {}}
    for name, metrics in CANDIDATES.items():
        candidates = []
        for metric in metrics:
            usable = rows_for(records, name, metric)
            reference = [r for r in usable if r['source_split'] == 'train' and r['capture_group'].startswith('WIN_')]
            if len({r['capture_group'] for r in reference}) < 15: continue
            for count in (2, 4, 8):
                losses, baselines = [], []
                for fold in range(5):
                    is_fold = lambda r: hashlib.sha256(r['capture_group'].encode()).digest()[0]%5 == fold
                    fit_rows = [r for r in reference if not is_fold(r)]
                    test_rows = [r for r in reference if is_fold(r)]
                    model = fit(fit_rows, metric, count)
                    if model is None or not test_rows: break
                    predicted, _ = predict(model, test_rows)
                    losses.append(balanced_loss(test_rows, predicted))
                    baselines.append(balanced_loss(test_rows, np.tile(model['prior'], (len(test_rows), 1))))
                if len(losses) == 5:
                    candidates.append({'metric': metric, 'bins': count, 'cv_brier': float(np.mean(losses)),
                                       'cv_prior_brier': float(np.mean(baselines))})
        if not candidates:
            result['features'][name] = {'enabled': False, 'calibration_validated': False,
                                       'reason': 'no_predictive_reference_variation'}
            report['features'][name] = {'candidates': [], 'accepted': False}
            continue
        best = select_candidate(candidates)
        usable = rows_for(records, name, best['metric'])
        reference = [r for r in usable if r['source_split'] == 'train' and r['capture_group'].startswith('WIN_')]
        held = [r for r in usable if r['source_split'] == 'train' and not r['capture_group'].startswith('WIN_')]
        model = fit(reference, best['metric'], best['bins'])
        checked = validation(model, held) if held else None
        # A predeclared statistical validation gate, not a fish-grade boundary:
        # predictive improvement must survive source-group resampling and all
        # three Body-quality classes must occur in the acquisition holdout.
        accepted = bool(checked and set(checked['class_counts']) == set(CLASSES)
            and checked['source_group_bootstrap_improvement_90_interval'][0] > 0
            and best['cv_brier'] < best['cv_prior_brier'])
        failures = []
        if not checked or set(checked['class_counts']) != set(CLASSES): failures.append('missing_quality_classes_in_validation')
        if checked and checked['brier_improvement'] <= 0: failures.append('no_validation_improvement_over_class_prior')
        if checked and checked['source_group_bootstrap_improvement_90_interval'][0] <= 0: failures.append('validation_improvement_not_statistically_demonstrated')
        if best['cv_brier'] >= best['cv_prior_brier']: failures.append('reference_cross_validation_not_predictive')
        in_support = lambda r: any(b['lower'] <= r['metrics'][best['metric']] < b['upper'] for b in model['bins'])
        cfg = {'enabled': accepted, 'calibration_validated': accepted,
            'calibration_id': f'coco_body_{name}_v2', 'source_id': 'uploaded_photo',
            'measurement_method': BODY_METHODS[name], 'measurement_implementation_sha256': BODY_IMPLEMENTATION_SHA256,
            'label_scope': 'annotator_body_quality_not_crack_cause_or_independent_whole_fish_grade',
            'source_balanced': True, 'prior_strength': 1.,
            'class_prior': {g: model['prior'][i] for i, g in enumerate(CLASSES)},
            'review_provenance': {'reviewer': 'Existing COCO annotation authors; personal identities not supplied',
                'review_reference': 'Dried Fish Quality Grading.v7i.coco-segmentation/train/_annotations.coco.json',
                'validation_report': str((output/'calibration_report.json').resolve())},
            'validation_basis': 'source_group_cv_and_acquisition_family_heldout_body_grade_brier',
            'bins': [{'ranges': {best['metric']: [b['lower'], b['upper']]}} for b in model['bins']],
            'reference_records': [r for r in reference if in_support(r)],
            'validation_records': [r for r in held if in_support(r)],
            'validation_metrics': checked, 'class_reference_ranges': {g: {
                'minimum': min(r['metrics'][best['metric']] for r in reference if r['grade'] == g),
                'maximum': max(r['metrics'][best['metric']] for r in reference if r['grade'] == g),
                'median': float(np.median([r['metrics'][best['metric']] for r in reference if r['grade'] == g]))} for g in CLASSES}}
        cfg['validation_failure_reasons'] = failures
        cfg['additional_evidence_needed'] = ('Independently verified abnormal/normal Body proportions paired with quality grades and disjoint capture groups.' if name == 'size'
            else 'Verified surface-damage and nuisance-pattern examples paired with quality grades and disjoint capture groups.' if name == 'crack' else None)
        result['features'][name] = cfg
        report['features'][name] = {'selected': best, 'validation': checked, 'accepted': accepted, 'reference_records': len(reference),
                                    'candidates': candidates, 'scope': cfg['label_scope']}
        print(json.dumps({'feature': name, 'accepted': accepted, 'selected': best, 'validation': checked}), flush=True)
    SupportingFusionConfig(enabled=True, calibrations=result['features'])
    (output/'calibration_proposal.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    (output/'calibration_report.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(json.loads(args.records.read_text(encoding='utf-8')), args.output)


if __name__ == '__main__': main()
