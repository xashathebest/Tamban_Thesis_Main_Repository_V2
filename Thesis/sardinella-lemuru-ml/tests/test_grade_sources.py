"""Model results and reviewed labels are separate accounting populations."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from src.api.grade_sources import grade_sources, grade_source_summary
from src.api.export import inspection_row
from src.api.learning_store import render_remembered_grades


def reviewed(original='Ungraded', human='Class B', **changes):
    fish = {'id': 1, 'quality': original, 'analysis': {'final_grade': original}, 'learning': {
        'human_verified_grade': human, 'case': {'review': {'grade': human, 'verification_status': 'verified'}},
        'learning_assisted': {'suggested_grade': 'Class A', 'grade': 'Class A', 'eligibility_checks': {'accepted': False}}}}
    fish['learning']['case'].update(changes)
    return fish


def test_human_review_and_unaccepted_suggestion_never_become_automatic_successes():
    rows = [reviewed(), reviewed('Rejected', 'Class B')]
    before = deepcopy(rows)
    summary = grade_source_summary(rows)
    assert summary['automatic_classified'] == summary['automatic_ungraded'] == 1
    assert summary['human_verified'] == summary['manual_corrections'] == 2
    assert summary['learning_assisted'] == 0 and summary['automatic_accuracy'] is None
    assert grade_sources(rows[0])['display_grade'] == 'Ungraded'
    exported = inspection_row(rows[0])
    assert exported['original_ai_grade'] == 'Ungraded'
    assert exported['human_verified_grade'] == 'Class B'
    assert exported['learning_assisted_grade'] == ''
    assert rows == before


def test_only_accepted_assistance_counts_as_learning_assisted():
    row = reviewed()
    row['learning']['learning_assisted']['eligibility_checks']['accepted'] = True
    sources = grade_sources(row)
    assert sources['learning_assisted_grade'] == 'Class A'
    assert sources['original_ai_grade'] == sources['display_grade'] == 'Ungraded'
    assert grade_source_summary([row])['automatic_classified'] == 0


@pytest.mark.parametrize('changes', [{'excluded': True}, {'deleted': True},
    {'review': {'grade': 'Class C', 'verification_status': 'verified'}},
    {'review': {'grade': 'Class B', 'verification_status': 'unverified'}}])
def test_invalid_or_inactive_reviews_are_not_verified_grades(changes):
    assert grade_sources(reviewed(**changes))['human_verified_grade'] is None


def test_original_final_fusion_remains_authoritative_and_manual_annotation_is_not_repainted():
    row = reviewed('Class B', 'Class C')
    row['analysis']['feature_fusion'] = {'schema_version': 'feature_fusion_v1', 'final_grade': 'Ungraded'}
    completed = {'fish': [row], 'annotated_image': 'unchanged-original-ai-image'}
    render_remembered_grades(None, completed)
    assert completed['annotated_image'] == 'unchanged-original-ai-image'
    assert completed['grade_source_summary']['automatic_classified'] == 0
    assert completed['display_annotation_source'] == 'Original AI Grade'


def test_python_and_browser_grade_provenance_and_statistics_match():
    executable = shutil.which('node')
    if not executable: pytest.skip('Node required')
    rows = [reviewed(), reviewed('Rejected', 'Rejected'), reviewed(excluded=True)]
    rows[1]['learning']['learning_assisted']['eligibility_checks']['accepted'] = True
    rows[1]['analysis'].update(
        grade_lock={'locked': True, 'grade': 'Rejected'},
        verdict_source='Model 1 Direct Rejection',
        feature_fusion={'schema_version': 'feature_fusion_v1', 'final_grade': 'Ungraded'},
    )
    assert grade_sources(rows[1])['display_grade'] == 'Rejected'
    assert inspection_row(rows[1])['grade'] == 'Rejected'
    root = Path(__file__).resolve().parents[1]
    script = "const m=require('./frontend/feature-monitor.js'),fs=require('fs'),r=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify({sources:r.map(m.gradeSources),summary:m.gradeSourceSummary(r)}));"
    result = subprocess.run([executable, '-e', script], input=json.dumps(rows), text=True, capture_output=True, check=True, cwd=root)
    assert json.loads(result.stdout) == {'sources': [grade_sources(r) for r in rows], 'summary': grade_source_summary(rows)}
