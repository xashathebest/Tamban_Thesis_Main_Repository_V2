"""Compare actual Chrome/API exports with the audited native inspection records."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path

from openpyxl import load_workbook
from src.api.feature_export import FEATURE_EXPORT_FIELDS, FEATURE_LABELS
from src.api.grade_sources import grade_sources, grade_source_summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, default=Path('results/qa/csv20_audit'))
    args = parser.parse_args(); root = args.evidence
    csv.field_size_limit(2**31-1)
    def rows(path):
        with path.open(encoding='utf-8-sig', newline='') as stream:
            return list(csv.DictReader(stream))
    api = rows(root/'repaired/fresh_original_ai.csv')
    chrome = rows(root/'browser/actual_browser_export.csv')
    fish = json.loads((root/'repaired/fresh_inference.json').read_text(encoding='utf-8'))['fish']
    assert len(api) == len(chrome) == len(fish) == 7
    by_id = lambda values: {row['Fish ID']: row for row in values}
    api_by_id, chrome_by_id = by_id(api), by_id(chrome)
    checked = 0
    for f in fish:
        label = f"Fish #{f['id']}"; a, b = api_by_id[label], chrome_by_id[label]
        sources = grade_sources(f)
        for field, key in [('Original AI Grade', 'original_ai_grade'), ('Human-Verified Grade', 'human_verified_grade'),
                ('Learning-Assisted Grade', 'learning_assisted_grade')]:
            assert a[field] == b[field] == (sources[key] or ''), (label, field)
        assert a['AI Final Grade'] == b['Final classification'] == sources['original_ai_grade']
        assert b['Displayed grade source'] == 'Original AI Grade'
        for field in FEATURE_EXPORT_FIELDS.values():
            left, right = a[field], b[field]
            if 'JSON' in field:
                assert json.loads(left) == json.loads(right), (label, field)
            else:
                try:
                    assert math.isclose(float(left), float(right), rel_tol=1e-9, abs_tol=1e-10), (label, field, left, right)
                except ValueError:
                    assert left == right, (label, field, left, right)
            checked += 1
    book = load_workbook(root/'repaired/fresh_features.xlsx', read_only=True, data_only=True)
    assert 'Feature Measurements' in book.sheetnames
    entries = list(book['Feature Measurements'].values)
    actual = {(str(row[0]), row[1], row[2]): row[3] for row in entries[1:]}
    expected = {}
    for f in fish:
        label = f"Fish #{f['id']}"
        for feature in FEATURE_LABELS.values():
            raw = json.loads(api_by_id[label][feature+': Raw measurements (JSON)'])
            for metric, value in raw.items() or [('No raw measurements recorded', None)]:
                expected[(str(f['id']), feature, metric)] = value
    assert set(actual) == set(expected)
    for key, value in expected.items():
        if isinstance(value, (dict, list)):
            assert json.loads(actual[key]) == value, key
        elif isinstance(value, float):
            assert math.isclose(actual[key], value, rel_tol=1e-9, abs_tol=1e-10), key
        else:
            assert actual[key] == value, (key, actual[key], value)
    book.close()
    report = {'fish': 7, 'feature_cells_compared': checked, 'feature_columns': len(FEATURE_EXPORT_FIELDS),
        'backend_columns': len(api[0]), 'browser_columns': len(chrome[0]), 'grade_sources': grade_source_summary(fish),
        'browser_final_classification_counts': dict(Counter(row['Final classification'] for row in chrome)),
        'excel_feature_rows': len(expected), 'backend_browser_feature_parity': True,
        'accuracy_established': False, 'manual_corrections_count_as_automatic_success': False}
    (root/'export_verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
