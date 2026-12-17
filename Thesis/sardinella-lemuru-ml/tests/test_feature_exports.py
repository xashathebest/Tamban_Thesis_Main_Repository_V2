"""Readable feature exports retain native measurements and actual grading use."""
from copy import deepcopy
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
import subprocess

from openpyxl import load_workbook
import pytest

from src.api.export import DEFAULT_EXPORT_FIELDS, EXPORT_FIELDS, inspection_row, make_csv, make_xlsx
from src.api.feature_export import FEATURE_EXPORT_FIELDS, feature_export_values
from test_feature_monitor import monitor_event
from test_upload_csv_width_frontend import HARNESS

ROOT = Path(__file__).resolve().parents[1]


def specimen():
    event = monitor_event()
    values = {'size': {'body_region_length_px':200., 'body_region_max_width_px':40.,
        'body_height_to_width_ratio':5., 'body_width_to_length_ratio':.2},
        'crack': {'candidate_count':0, 'candidate_area_to_body_area':0.},
        'color': {'mean_hue_deg':45., 'mean_saturation':.3, 'mean_value':.6, 'yellow_ratio_proxy':0.,
            'body_highlight_contrast':.28, 'body_highlight_yellow_fraction':.50, 'body_highlight_exposure_v90':.49},
        'texture': {'glcm_contrast':2.5, 'glcm_homogeneity':.7, 'lbp_entropy':1.2}}
    for name, raw in values.items():
        event['analysis']['supporting_feature_fusion']['components'][name]['raw_measurements'] = deepcopy(raw)
        event['analysis']['body_feature_measurements']['features'][name]['raw_measurements'] = deepcopy(raw)
        event['analysis']['body_feature_measurements']['features'][name]['measurement_method'] = 'owned_body_fixture'
    return event


def node(script, event):
    if not shutil.which('node'):
        pytest.skip('Node required for export parity')
    result = subprocess.run([shutil.which('node'), '-e', script], cwd=ROOT, input=json.dumps(event),
        text=True, encoding='utf-8', capture_output=True, check=True)
    return json.loads(result.stdout)


def test_csv_has_readable_feature_values_and_preserves_zero_candidates():
    event = specimen()
    before = deepcopy(event)
    row = next(csv.DictReader(StringIO(make_csv([event], tuple(FEATURE_EXPORT_FIELDS)).decode('utf-8-sig'))))
    assert float(row['Size / H-W: Length (px)']) == 200
    assert float(row['Size / H-W: H/W ratio']) == 5
    assert row['Crack candidates: Candidate count'] == '0'
    assert float(row['Color / HSV: Brightness / V (0-1)']) == .6
    assert float(row['Texture: GLCM contrast']) == 2.5
    assert row['Size / H-W: Used for grading'] == 'No'
    assert float(row['Size / H-W: Applied weight (%)']) == 0
    assert row['Color / HSV: Used for grading'] == 'Yes'
    assert float(row['Color / HSV: Applied weight (%)']) == 6.25
    assert json.loads(row['Color / HSV: Actual contribution (JSON; support 0-1)'])['Class B'] == .0625
    assert event == before
    assert set(FEATURE_EXPORT_FIELDS) <= set(DEFAULT_EXPORT_FIELDS)


def test_xlsx_includes_filterable_feature_measurements_from_the_same_evidence():
    event = specimen()
    workbook = load_workbook(BytesIO(make_xlsx([event], ('fish_id', *FEATURE_EXPORT_FIELDS), {})), data_only=True)
    sheet = workbook['Feature Measurements']
    records = list(sheet.values)
    rows = [dict(zip(records[0], row)) for row in records[1:]]
    value = next(row for row in rows if row['Feature'] == 'Color / HSV' and row['Measurement'] == 'mean_value')
    assert value['Recorded value'] == .6
    assert value['Applied weight (%)'] == 6.25
    assert value['Used for grading'] == 'Yes'
    assert sheet.auto_filter.ref and sheet.freeze_panes == 'D2'


def test_whole_fish_ratio_keeps_its_anatomical_length_denominator():
    event = specimen()
    component = event['analysis']['supporting_feature_fusion']['components']['size']
    component.update(measurement_method='native_anatomical_profile_v1', raw_measurements={
        'fish_length_px':200., 'max_body_width_px':40., 'anatomical_height_to_width_ratio':5.,
        'anatomical_width_to_length_ratio':.2, 'body_width_to_length_ratio':.5})
    row = feature_export_values(event['analysis'])
    assert row['feature_size_width_length_ratio'] == .2
    assert row['feature_size_height_width_ratio']*row['feature_size_width_length_ratio'] == 1.


@pytest.mark.parametrize('mode', ['protected', 'diagnostic_only', 'missing'])
def test_exports_do_not_invent_grading_contributions_for_unapplied_evidence(mode):
    event = specimen()
    if mode == 'protected':
        event['analysis']['supporting_feature_fusion']['contribution_applied'] = False
    elif mode == 'diagnostic_only':
        del event['analysis']['supporting_feature_fusion']
    else:
        event = {'id':1,'analysis':{}}
    row = inspection_row(event)
    for name in ('model2','size','crack','color','texture'):
        assert row[f'feature_{name}_used'] == 'No'
        assert row[f'feature_{name}_applied_weight'] == 0
        assert json.loads(row[f'feature_{name}_contribution']) == {}
    if mode == 'diagnostic_only':
        assert row['feature_color_mean_value'] == .6
        assert row['feature_color_configured_weight'] == ''
    if mode == 'missing':
        assert row['feature_size_length_px'] == ''
        assert row['feature_crack_candidate_count'] == ''
        assert row['feature_size_calculation'] == 'unavailable'


def test_frontend_and_backend_feature_columns_and_field_keys_agree():
    event = specimen()
    actual = node("const fs=require('fs'),m=require('./frontend/feature-monitor.js'),e=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify({columns:m.exportColumns(e),keys:m.exportFieldKeys()}));",event)
    expected = {EXPORT_FIELDS[key]: value for key,value in feature_export_values(event['analysis']).items()}
    assert set(actual['keys']) == set(FEATURE_EXPORT_FIELDS)
    for key, value in expected.items():
        if '(JSON' in key:
            assert json.loads(actual['columns'][key]) == json.loads(value), key
        else:
            assert actual['columns'][key] == value, key


def test_analyze_media_csv_and_pdf_include_native_features_and_exclusion_reasons():
    event = specimen()
    script = HARNESS + r'''
global.TambanFeatureMonitor=require('./frontend/feature-monitor.js');include('resultReportHtml');
global.scoreText=value=>String(value??'Unavailable');global.resultEvidenceRows=()=>[];
global.measurementRegion=()=>({status:'unavailable',reading:{}});global.bodyWidthRows=()=>[];global.finalExplanationRows=()=>[];
console.log(JSON.stringify({csv:resultExportRecord(input.raw[0]),html:resultReportHtml(input.raw)}));
'''
    result = node(script, {'raw':[event],'metadata':{'source_name':'native feature export'}})
    assert result['csv']['Color / HSV: Brightness / V (0-1)'] == .6
    assert result['csv']['Size / H-W: Length (px)'] == 200.
    assert 'Feature Measurements and Grading Contributions' in result['html']
    assert 'Color / HSV: Brightness / V (0-1)' in result['html']
    assert 'class_calibration_failed_acquisition_holdout_validation' in result['html']
    assert 'Surface candidates are not confirmed cracks' in result['html']
