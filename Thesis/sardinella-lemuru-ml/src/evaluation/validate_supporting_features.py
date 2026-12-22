"""Evaluate frozen paired feature variants on archived, verified reference fish."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

from src.inference.reference_scope import part_only_reference

from src.evaluation.replay_supporting_features import ATTRIBUTES, ROLES, VARIANTS, read_archive, reference_audit
from src.inference.grading_policy import GRADE_NAMES


def reference_keys(row):
    for name in ('instance_reference_id', 'capture_group', 'image_sha256', 'pixel_sha256', 'physical_specimen_id'):
        value = row.get(name)
        if value and (name != 'physical_specimen_id' or row.get('physical_specimen_identity_verified') is True):
            yield name, value


def eligible_references(records):
    across = defaultdict(set)
    for role, rows in records.items():
        for row in rows:
            for key in reference_keys(row):
                across[key].add(role)
    output = {}
    for role in ROLES:
        by_instance = {}
        duplicates = set()
        specimens = defaultdict(set)
        for row in records[role]:
            key = row.get('instance_reference_id')
            if (part_only_reference(row)
                    or not key or row.get('grade') not in GRADE_NAMES or not row.get('capture_group')
                    or row.get('label_scope') != 'annotator_verified_whole_fish_grade'
                    or (row.get('annotation_eligibility') or {}).get('verified_whole_fish_grade_eligible') is not True
                    or (row.get('split_guard') or {}).get('quarantined') is not False
                    or any(len(across[k]) != 1 for k in reference_keys(row))):
                continue
            if key in by_instance:
                duplicates.add(key)
            by_instance[key] = row
            if row.get('physical_specimen_identity_verified') is True and row.get('physical_specimen_id'):
                specimens[row['physical_specimen_id']].add(row['capture_group'])
        output[role] = {key: value for key, value in by_instance.items() if key not in duplicates
                        and len(specimens.get(value.get('physical_specimen_id'), ())) <= 1}
    return output


def checked_variant(entry):
    if entry.get('manual_correction_used') or entry.get('prediction_source') in {'manual_correction','human_verified','learning_assisted'}:
        raise ValueError('Automatic grading evaluation cannot count manual corrections or assisted labels.')
    scores = entry['scores']
    if set(scores) != set(GRADE_NAMES) or any(
        isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1 for value in scores.values()
    ) or entry['grade'] not in {*GRADE_NAMES, 'Ungraded'}:
        raise ValueError('Frozen predictions require a bounded, complete support vector and an automatic grade.')
    return entry


def support_loss(truth, prediction):
    return float(np.mean([(prediction['scores'][g] - (g == truth))**2 for g in GRADE_NAMES]))


def paired_metrics(rows, variant, *, bootstrap=2000):
    # Pool repeated views of a verified specimen before assigning equal mass
    # to capture groups. Unknown specimen identities remain capture-clustered.
    clustered = defaultdict(list)
    grades = Counter()
    for ref, predicted in rows:
        truth = ref['grade']
        baseline = checked_variant(predicted['variants']['model2_only'])
        candidate = checked_variant(predicted['variants'][variant])
        specimen = (ref.get('physical_specimen_id') if ref.get('physical_specimen_identity_verified')
                    else ref['instance_reference_id'])
        clustered[(ref['capture_group'], specimen)].append((
            support_loss(truth, baseline)-support_loss(truth, candidate),
            candidate['grade'] == truth, candidate['grade'] != 'Ungraded',
            candidate['grade'] == 'Rejected' and truth != 'Rejected',
        ))
        grades[truth] += 1
    groups = defaultdict(list)
    for (group, _specimen), views in clustered.items():
        groups[group].append(np.mean(views, axis=0))
    group_means = np.array([np.mean(groups[key], axis=0) for key in sorted(groups)])
    result = {'paired_fish': len(rows), 'paired_specimens_or_unique_instances': len(clustered),
              'independent_source_groups': len(groups), 'class_counts': dict(grades),
              'source_group_bootstrap_improvement_90_interval': None, 'support_loss_improvement': None,
              'passed': False}
    if not len(group_means):
        return result
    loss, correct, coverage, false_reject = np.mean(group_means, axis=0)
    rng = np.random.default_rng(7204)
    resampled = rng.choice(group_means[:, 0], size=(bootstrap, len(groups)), replace=True).mean(axis=1)
    interval = np.quantile(resampled, [.05, .95]).tolist()
    result.update(support_loss_improvement=float(loss), source_group_bootstrap_improvement_90_interval=interval,
                  group_balanced_automatic_accuracy=float(correct), group_balanced_automatic_coverage=float(coverage),
                  group_balanced_accuracy_when_graded=float(correct/coverage) if coverage else None,
                  all_fish_correct_share=float(correct),
                  accuracy_definition='accuracy_when_graded excludes abstentions; all_fish_correct_share includes every reference',
                  group_balanced_false_rejection_share=float(false_reject),
                  passed=bool(len(groups) >= 5 and set(GRADE_NAMES[:3]) <= set(grades) and interval[0] > 0))
    return result


def attribute_metrics(rows):
    output = {}
    for name in ATTRIBUTES:
        verified = []
        for ref, inference in rows:
            value = (ref.get('verified_attributes') or {}).get(name)
            prediction = (inference.get('attributes') or {}).get(name)
            if isinstance(value, (int, float)) and isinstance(prediction, (int, float)):
                verified.append((float(value), float(prediction)))
        output[name] = {'paired_labels': len(verified), 'mean_absolute_error':
                        sum(abs(a-b) for a, b in verified)/len(verified) if verified else None}
    return output


def validate(records, artifact, *, scope_feature=None, measurement_method=None):
    metadata = artifact.get('provenance') or {}
    required = ('protocol_id', 'model2_checkpoint_sha256', 'validation_reference', 'held_out_reference')
    if not all(isinstance(metadata.get(name), str) and metadata[name].strip() for name in required):
        raise ValueError('Provide the frozen inference protocol, checkpoint hash and separate reference identifiers.')
    if metadata['validation_reference'] == metadata['held_out_reference']:
        raise ValueError('Validation and held-out references must be distinct.')
    if bool(scope_feature) != bool(measurement_method) or scope_feature and f'model2_plus_{scope_feature}' not in VARIANTS:
        raise ValueError('Specify a supporting feature and its measurement method together.')
    eligible = eligible_references(records)
    predictions = {}
    for row in artifact['predictions']:
        key = row['instance_reference_id']
        if key in predictions or set(row['variants']) != set(VARIANTS):
            raise ValueError('Use a single complete set of six automatic predictions per reference instance.')
        predictions[key] = row
    output = {}
    for role in ('validation', 'held_out_test'):
        pairs = [(ref, predictions[key]) for key, ref in eligible[role].items() if key in predictions
                 and predictions[key].get('image_sha256') == ref['image_sha256']]
        if scope_feature:
            pairs = [(ref, inferred) for ref, inferred in pairs
                     if inferred['variants'][f'model2_plus_{scope_feature}'].get('applied_measurement_method') == measurement_method]
        output[role] = {'paired': len(pairs), 'eligible_references': len(eligible[role]),
                        'variants': {name: paired_metrics(pairs, name) for name in VARIANTS},
                        'attribute_metrics': attribute_metrics(pairs)}
    return {'provenance': metadata, 'results': output, 'feature': scope_feature, 'measurement_method': measurement_method,
            'specimen_independence': 'Protected where physical specimen identifiers were verified.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--frozen-predictions', type=Path)
    parser.add_argument('--scope-feature')
    parser.add_argument('--measurement-method')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    _, _, records = read_archive(args.archive)
    report = reference_audit(records)
    if args.frozen_predictions:
        report['paired_validation'] = validate(records, json.loads(args.frozen_predictions.read_text(encoding='utf-8')),
            scope_feature=args.scope_feature, measurement_method=args.measurement_method)
    args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
