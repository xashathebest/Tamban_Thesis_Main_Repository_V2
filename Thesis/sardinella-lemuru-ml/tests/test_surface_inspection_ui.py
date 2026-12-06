"""Execute the inspection UI against crowded, missing and mismatched evidence."""
from copy import deepcopy
import csv
from io import BytesIO, StringIO
import json

from openpyxl import load_workbook
import pytest

from src.api.export import DEFAULT_EXPORT_FIELDS, make_csv, make_surface_csv, make_xlsx
from src.features.coverage import feature_counters
from src.features.surface_export import surface_export_record
from test_sam_preview_ui import INCLUDE, node


def fixture(count=71):
    fish = []
    for identity in range(1, count+1):
        provenance = {"frame_id": "native-source", "parent_track_id": identity,
                      "frame_width_px": 500, "frame_height_px": 300,
                      "coordinate_space": "crop_local_native_pixels", "crop_bounds": [10, 20, 30, 25]}
        measured = identity % 3 != 0
        fish.append({"id": identity, "bbox": [10, 20, 30, 25], "analysis": {
            "part_results": {"Body": {"present": measured}, "Head": {"present": identity % 2 == 0}},
            "brightness": {**provenance, "status": "measured" if measured else "unavailable",
                           "mean_brightness": 0.0 if measured else None,
                           "reason": "Owned mask missing" if not measured else "Measured owned surface"},
            "oiliness": {**provenance, "status": "measured" if measured else "unavailable",
                         "highlight_fraction_percent": 10.0 if identity == 1 else 0.0 if measured else None,
                         "highlight_pixel_count": 10 if identity == 1 else 0 if measured else None,
                         "analyzed_pixel_count": 100 if measured else 0, "mask_coverage": 1.0 if measured else None,
                         "binary_mask": {"encoding": "row_runs", "shape": [5, 20], "runs": [[1, 2, 10]] if identity == 1 else []},
                         "thresholds": {"hsv_value_min": .9, "hsv_saturation_max": .2},
                         "raw_measurements": {"highlight_pixel_count": 10 if identity == 1 else 0 if measured else None},
                         "reason": "Owned mask missing" if not measured else "Measured owned surface"},
            "surface_damage": {**provenance, "status": "not_detected" if measured else "unavailable",
                               "foreground_pixel_count": 100 if measured else 0, "candidates": []}}})
    return {"source": {"frame_id": "native-source", "frame_width_px": 500, "frame_height_px": 300}, "fish": fish}


HARNESS = INCLUDE + r'''
for(const name of ["analysisFor","partFor","inspectionFishEvidenceEntry","inspectionEvidenceScope",
  "surfaceBrightnessEvidence","surfaceOilinessEvidence","surfaceBrightnessLabel","drawSurfaceBrightnessLabels",
  "renderSurfaceFeatureMonitor","renderFeatureCoverage","renderMaskPreview","drawSurfaceBinaryPixels",
  "renderSurfaceVisualization","surfaceFeatureExport","surfaceEvidenceExportRows"])include(name);
class Element {
 constructor(){this.children=[];this.dataset={};this.style={};this.textContent="";this.value="";this.checked=false;
  this.classes=new Set();this.classList={add:n=>this.classes.add(n),remove:n=>this.classes.delete(n),
   contains:n=>this.classes.has(n),toggle:(n,on)=>on?this.classes.add(n):this.classes.delete(n)};}
 replaceChildren(...items){this.children=items;}
 append(...items){this.children.push(...items);}
 addEventListener(){}
 setAttribute(){}
}
global.document={createElement:()=>new Element()};global.elements={};
for(const name of ["surfaceFeatureMonitor","featureCoverage","surfaceExport","maskPreviewCanvas","maskPreviewFish","brightnessView"])elements[name]=new Element();
const pixels=[];
const context={canvas:{width:500,height:300},save(){},restore(){},setTransform(){},drawImage(){},
 beginPath(){},moveTo(){},lineTo(){},stroke(){},strokeRect(){},measureText:text=>({width:text.length*5}),fillText(){},
 fillRect(...values){pixels.push({color:this.fillStyle,values});}};
elements.maskPreviewCanvas.getContext=()=>context;
global.selectedUpload={name:"fixture.png"};global.uploadMaskPreview={file:selectedUpload,image:{},selectedCrack:null};
const data=JSON.parse(fs.readFileSync(0,"utf8")),before=JSON.stringify(data);
uploadMaskPreview.data=data;elements.maskPreviewFish.value="1";elements.brightnessView.value="original";
function text(element){return [element.textContent,...element.children.map(text)].flat().join("\n");}
function coverage(){const table=elements.featureCoverage.children.find(e=>e.children[0]?.children[0]?.children[0]?.textContent==="Feature");return table.children[1].children.map(row=>row.children.map(e=>e.textContent));}
'''


def test_more_than_64_fish_keep_cards_and_totals_when_one_fish_is_highlighted():
    data = fixture()
    actual = node(HARNESS + r'''
renderMaskPreview();
console.log(JSON.stringify({ids:maskPreviewEntries(data).map(e=>e.id),cards:elements.surfaceFeatureMonitor.children.map(e=>e.dataset.fishId),
 rows:coverage(),text:text(elements.surfaceFeatureMonitor),unchanged:before===JSON.stringify(data)}));
''', data)
    assert actual["ids"] == list(range(1, 72))
    assert actual["cards"] == list(map(str, range(1, 72)))
    expected = feature_counters(data["fish"])
    for name, _, measured, unavailable, total in actual["rows"]:
        detail = expected["Oiliness" if name.startswith("Oiliness") else name]
        assert (int(measured), int(unavailable), int(total)) == (detail["count"], detail["unavailable"], 71)
    assert "Brightness: 0.0%" in actual["text"]
    assert "Owned mask missing" in actual["text"]
    assert "0.00%" in actual["text"]
    assert actual["unchanged"]


@pytest.mark.parametrize("fault", ["none", "frame", "owner", "unavailable", "bounds"])
def test_shine_overlay_uses_only_valid_matching_crop_pixels(fault):
    data = fixture(1)
    oil = data["fish"][0]["analysis"]["oiliness"]
    if fault == "frame": oil["frame_id"] = "stale"
    elif fault == "owner": oil["parent_track_id"] = 2
    elif fault == "unavailable": oil["status"] = "unavailable"
    elif fault == "bounds": oil["binary_mask"]["runs"] = [[1, 15, 10]]
    actual = node(HARNESS + r'''
elements.brightnessView.value="oiliness";renderMaskPreview();
console.log(JSON.stringify({pixels:pixels.filter(p=>p.color==="#00e5ff"),rows:coverage(),text:text(elements.surfaceFeatureMonitor)}));
''', data)
    assert actual["pixels"] == ([{"color": "#00e5ff", "values": [12, 21, 10, 1]}] if fault == "none" else [])
    if fault in {"frame", "owner", "unavailable"}:
        assert next(row for row in actual["rows"] if row[0].startswith("Oiliness"))[2:] == ["0", "1", "1"]


def test_stale_upload_clears_feature_cards_and_coverage():
    actual = node(HARNESS + r'''
renderMaskPreview();uploadMaskPreview.file={name:"other.png"};renderMaskPreview();
console.log(JSON.stringify({cards:elements.surfaceFeatureMonitor.children.length,coverage:elements.featureCoverage.children.length,hidden:elements.featureCoverage.classes.has("hidden")}));
''', fixture(2))
    assert actual == {"cards": 0, "coverage": 0, "hidden": True}


def test_video_totals_cover_all_tracks_when_preview_only_contains_one_frame():
    actual = node(HARNESS + r'''
const completed={analysis_mode:"video",fish:JSON.parse(JSON.stringify(data.fish))};
completed.fish[1].source_detection_id=2;completed.fish[1].id=42;
completed.fish[1].analysis.segmentation={source_detection_id:2};
for(const key of ["brightness","oiliness","surface_damage"])completed.fish[1].analysis[key].frame_id="video-earlier-frame";
uploadMaskPreview.analysis=completed;uploadMaskPreview.analysisFile=selectedUpload;
data.fish=data.fish.slice(0,1);renderMaskPreview();
console.log(JSON.stringify({rows:coverage(),title:elements.featureCoverage.children[0].textContent,cards:elements.surfaceFeatureMonitor.children.length}));
''', fixture(3))
    assert actual["title"] == "Feature coverage · 3 tracked fish"
    assert actual["cards"] == 1  # Surface image is one explicitly labeled snapshot.
    for row in actual["rows"]:
        assert row[-1] == "3"
    for name in ("Brightness", "Oiliness (shine proxy)", "Cracks"):
        assert next(row for row in actual["rows"] if row[0] == name)[2:] == ["2", "1", "3"]


def test_surface_exports_keep_zero_unknown_and_every_fish_in_python_and_browser():
    data = fixture(3)
    before = deepcopy(data)
    browser = node(HARNESS + r'''
console.log(JSON.stringify({rows:surfaceEvidenceExportRows(data.fish)}));
''', data)["rows"]
    surface = list(csv.DictReader(StringIO(make_surface_csv(data["fish"]).decode("utf-8-sig"))))
    regular = list(csv.DictReader(StringIO(make_csv(data["fish"], DEFAULT_EXPORT_FIELDS).decode("utf-8-sig"))))
    assert len(browser) == len(surface) == len(regular) == 3
    for event, js, csv_row, fish_row in zip(data["fish"], browser, surface, regular):
        expected = surface_export_record(event)
        for key in expected:
            if key.startswith("oiliness_"):
                if key in {"oiliness_thresholds", "oiliness_raw_measurements"}:
                    assert json.loads(js[key]) == json.loads(expected[key])
                else:
                    assert js[key] == expected[key]
                assert csv_row[key] == fish_row[key] == str(expected[key])
    assert regular[1]["oiliness_highlight_fraction_percent"] == "0.0"
    assert regular[2]["oiliness_highlight_fraction_percent"] == ""
    assert regular[2]["oiliness_status"] == "unavailable"
    workbook = load_workbook(BytesIO(make_xlsx(data["fish"], ("fish_id",), {})), data_only=True)
    counts = {row[0]: row for row in workbook["Feature Summary"].values}
    assert counts["Oiliness measured"][1:] == (2, 66.67, feature_counters(data["fish"])["Oiliness"]["source"], 1, 3)
    assert workbook["Surface Candidates"].max_row == 4
    assert data == before


def test_legacy_fish_without_surface_evidence_stays_in_xlsx_surface_sheet():
    workbook = load_workbook(BytesIO(make_xlsx([{"id": 1}, {"id": 2}], ("fish_id",), {})), data_only=True)
    rows = list(workbook["Surface Candidates"].values)
    assert len(rows) == 3
    assert all(dict(zip(rows[0], row))["oiliness_status"] == "unavailable" for row in rows[1:])
