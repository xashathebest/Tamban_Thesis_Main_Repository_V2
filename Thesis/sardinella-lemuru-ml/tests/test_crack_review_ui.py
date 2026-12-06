"""Recorded review thresholds stay visible, source-bound and exportable."""
from copy import deepcopy
import csv
from io import StringIO
import json

import pytest

from src.api.export import DEFAULT_EXPORT_FIELDS, make_csv, make_surface_csv
from src.features.surface_export import surface_candidate_rows, surface_export_record
from test_sam_preview_ui import INCLUDE, node


def event():
    return {"id": 7, "analysis": {"surface_damage": {
        "frame_id": "source", "parent_track_id": 7, "foreground_pixel_count": 10000,
        "crack_area_px": 150, "crack_density": .015, "used_for_grading": False,
        "crack_review": {
            "status": "threshold_exceeded", "area_percent": 1.5, "component_count": 1,
            "longest_span_px": 25., "fish_axis_length_px": 200., "longest_span_percent": 12.5,
            "thresholds": {"area_percent": 1., "span_percent": 20.},
            "area_threshold_exceeded": True, "span_threshold_exceeded": False,
            "threshold_exceeded": True, "reason": "Affected surface meets the review threshold.",
            "threshold_basis": "engineering_review_only", "used_for_grading": False,
            "formula": {"area_percent": "100 * crack_area_px / owned_fish_area_px",
                        "longest_span_percent": "100 * longest_span_px / fish_axis_length_px"},
        },
    }}}


MONITOR = INCLUDE + r'''
for(const name of ["inspectionEvidenceScope","surfaceBrightnessEvidence","surfaceOilinessEvidence","surfaceBrightnessLabel","renderSurfaceFeatureMonitor"])include(name);
class Element {
 constructor(){this.children=[];this.style={};this.dataset={};this.textContent="";this.classList={add(){},remove(){},toggle(){}};}
 replaceChildren(...items){this.children=items;}
 append(...items){this.children.push(...items);}
 addEventListener(){}
 setAttribute(){}
}
global.document={createElement:()=>new Element()};
global.elements={surfaceFeatureMonitor:new Element()};
const value=JSON.parse(fs.readFileSync(0,"utf8")),before=JSON.stringify(value);
renderSurfaceFeatureMonitor([{id:7,analysis:value.analysis}],{frameId:"source",width:500,height:300});
const rows={};
function collect(element){
 if(element.children.length===2&&element.children.every(child=>child.textContent))rows[element.children[0].textContent]=element.children[1].textContent;
 return [element.textContent,...element.children.map(collect)].flat().join("\n");
}
const text=collect(elements.surfaceFeatureMonitor);
console.log(JSON.stringify({rows,text,unchanged:before===JSON.stringify(value)}));
'''


def test_monitor_explains_amount_calculation_thresholds_and_review_only_result():
    actual = node(MONITOR, event())
    rows = actual["rows"]
    assert rows["Review threshold result"] == "Review threshold met"
    assert rows["Affected surface calculation"] == "150 / 10000 owned fish pixels × 100 = 1.50%"
    assert rows["Area review threshold"] == "1.00%"
    assert rows["Longest split span calculation"] == "25.00 px / 200.00 px visible fish length × 100 = 12.50%"
    assert rows["Split-span review threshold"] == "20.00% of visible fish length"
    assert rows["Distinct connected split regions"] == "1"
    assert "OR the longest connected split span" in actual["text"]
    assert "not validated severity or grading cutoffs" in actual["text"]
    assert actual["unchanged"]


@pytest.mark.parametrize("status,label", [
    ("below_threshold", "Below review thresholds"),
    ("no_candidates", "No retained split candidates"),
    ("limited_evidence", "Limited evidence; review the original"),
    ("unavailable", "Unavailable"),
])
def test_monitor_retains_backend_assessment_without_inventing_a_severity(status, label):
    value = event()
    value["analysis"]["surface_damage"]["crack_review"]["status"] = status
    actual = node(MONITOR, value)
    assert actual["rows"]["Review threshold result"] == label
    assert actual["unchanged"]


@pytest.mark.parametrize("fault", ["legacy", "stale", "wrong_fish", "unavailable"])
def test_missing_or_unmatched_measurements_do_not_render_zero_or_clean_claim(fault):
    value = event()
    damage = value["analysis"]["surface_damage"]
    if fault == "legacy": damage.pop("crack_review")
    elif fault == "stale": damage["frame_id"] = "old-source"
    elif fault == "wrong_fish": damage["parent_track_id"] = 8
    else:
        damage["crack_review"].update(status="unavailable", area_percent=None,
            component_count=None, longest_span_px=None, fish_axis_length_px=None,
            longest_span_percent=None, threshold_exceeded=None)
    rows = node(MONITOR, value)["rows"]
    assert rows["Review threshold result"].startswith("Unavailable")
    assert rows["Affected surface calculation"] == "Unavailable"
    assert rows["Longest split span calculation"] == "Unavailable"


EXPORT = INCLUDE + r'''
for(const name of ["surfaceFeatureExport","surfaceEvidenceExportRows"])include(name);
const value=JSON.parse(fs.readFileSync(0,"utf8"));
console.log(JSON.stringify({fish:surfaceFeatureExport(value),candidates:surfaceEvidenceExportRows([value])}));
'''


@pytest.mark.parametrize("flag", [True, False, None])
def test_browser_and_backend_export_identical_review_assessment_and_keep_null_unknown(flag):
    value = event()
    value["analysis"]["surface_damage"]["crack_review"]["threshold_exceeded"] = flag
    before = deepcopy(value)
    browser = node(EXPORT, value)
    record = surface_export_record(value)
    fields = ("crack_area_percent", "crack_component_count", "crack_longest_span_percent",
              "crack_review_status", "crack_review_threshold_exceeded", "crack_review_assessment")
    for key in fields:
        if key == "crack_review_assessment":
            assert json.loads(browser["fish"][key]) == json.loads(record[key])
            assert json.loads(browser["candidates"][0][key]) == json.loads(next(surface_candidate_rows([value]))[key])
        else:
            assert browser["fish"][key] == record[key]
            assert browser["candidates"][0][key] == next(surface_candidate_rows([value]))[key]
    assert record["crack_review_threshold_exceeded"] == ("" if flag is None else flag)
    assessment = json.loads(record["crack_review_assessment"])
    assert assessment == value["analysis"]["surface_damage"]["crack_review"]
    assert assessment["used_for_grading"] is False
    assert value == before


def test_csv_retains_threshold_policy_and_calculations_for_review_reproduction():
    value = event()
    for content in (make_surface_csv([value]), make_csv([value], DEFAULT_EXPORT_FIELDS)):
        row = next(csv.DictReader(StringIO(content.decode("utf-8-sig"))))
        assert float(row["crack_area_percent"]) == 1.5
        assert float(row["crack_longest_span_percent"]) == 12.5
        assert row["crack_component_count"] == "1"
        assert json.loads(row["crack_review_assessment"])["thresholds"] == {"area_percent": 1., "span_percent": 20.}


def test_legacy_exports_leave_amount_review_unknown():
    value = event()
    value["analysis"]["surface_damage"].pop("crack_review")
    record = surface_export_record(value)
    assert record["crack_review_threshold_exceeded"] == ""
    assert record["crack_area_percent"] == ""
    assert record["crack_review_assessment"] == "{}"
    assert node(EXPORT, value)["fish"]["crack_review_assessment"] == "{}"
