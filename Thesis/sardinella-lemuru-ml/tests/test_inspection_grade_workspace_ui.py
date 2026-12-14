"""The viewer and result cards share engine grades without promoting mask evidence."""
import pytest

from test_sam_preview_ui import HARNESS, INCLUDE, node, payload


@pytest.mark.parametrize("fish, expected", [
    ({"quality": "Class A", "analysis": {"final_grade": "Ungraded"}}, "Ungraded"),
    ({"quality": "Class B", "manual_grade": "Class A"}, "Class B"),
    ({"quality": "Class A", "analysis": {"feature_fusion": {"schema_version": "feature_fusion_v1", "final_grade": "Class C"}}}, "Class C"),
    ({"quality": "Class A", "final_grade": "unvalidated"}, "Ungraded"),
    ({"analysis": {"segmentation": {"ownership_validated": True}}, "confidence": .99}, "Ungraded"),
])
def test_engine_grade_is_primary_and_manual_or_mask_state_cannot_invent_grade(fish, expected):
    actual = node(INCLUDE + r'''
include("anatomicalReviewHeld");include("automaticResultGrade");global.sessionGradeBuckets=["Class A","Class B","Class C","Rejected","Ungraded"];
const fish=JSON.parse(fs.readFileSync(0,"utf8")),before=JSON.stringify(fish);
console.log(JSON.stringify({ai:aiFinalGrade(fish),zoom:fishZoomGrade(fish),group:automaticResultGrade(fish),unchanged:before===JSON.stringify(fish)}));
''', fish)
    assert actual == {"ai": expected, "zoom": expected, "group": expected, "unchanged": True}


@pytest.mark.parametrize("grade, color", [
    ("Class A", "#087664"), ("Class B", "#175cba"), ("Class C", "#b54d0a"),
    ("Rejected", "#b52e40"), ("Ungraded", "#546c7a"),
])
def test_canvas_uses_grade_outlines_and_keeps_labels_off_anatomy(grade, color):
    specimen = payload()
    for fish in specimen["fish"]:
        fish["analysis"] = {"final_grade": grade}
    actual = node(INCLUDE + HARNESS + r'''
const value=JSON.parse(fs.readFileSync(0,"utf8")),before=JSON.stringify(value),fills=[],outlines=[];
uploadMaskPreview.data=value;uploadMaskPreview.image={};uploadMaskPreview.file=selectedUpload;
context.fill=()=>fills.push(context.fillStyle);context.stroke=()=>outlines.push(context.strokeStyle);
renderMaskPreview();
console.log(JSON.stringify({labels:draws.filter(row=>row[0]==="text").map(row=>row[1]),fills,outlines,
 entries:maskPreviewEntries(value).map(row=>({grade:row.grade,color:row.color,gradeColor:row.gradeColor})),unchanged:before===JSON.stringify(value)}));
''', specimen)
    assert all(label.startswith("Fish #") and ("review" in label or "unvalidated" in label) for label in actual["labels"])
    assert actual["outlines"] == [color, color]
    assert actual["fills"] == [entry["color"] for entry in actual["entries"]]
    assert all(entry["grade"] == grade and entry["gradeColor"] == color for entry in actual["entries"])
    assert actual["unchanged"]


def test_preview_joins_recorded_grade_by_identity_and_keeps_latest_source_diagnostics():
    specimen = payload()
    specimen["fish"][0]["analysis"] = {"fish_geometry": {"frame_id": "native-source", "candidate_measurements": {"fish_length_px": 188}}}
    actual = node(INCLUDE + HARNESS + r'''
const value=JSON.parse(fs.readFileSync(0,"utf8")),before=JSON.stringify(value);
global.resultDatasets={upload:{rows:[{id:2,quality:"Rejected",analysis:{final_grade:"Rejected"}},
 {id:1,quality:"Class A",analysis:{final_grade:"Class B",fish_geometry:{frame_id:"older-preview"}}}]}};
const recordsBefore=JSON.stringify(resultDatasets);
uploadMaskPreview.data=value;uploadMaskPreview.file=selectedUpload;
uploadMaskPreview.analysisFile=selectedUpload;
uploadMaskPreview.analysis={segmentation_preview:value,fish:resultDatasets.upload.rows};
const entries=maskPreviewEntries(value);
console.log(JSON.stringify({grades:entries.map(row=>row.grade),geometry:entries[0].analysis.fish_geometry,
 unchanged:before===JSON.stringify(value)&&recordsBefore===JSON.stringify(resultDatasets)}));
''', specimen)
    assert actual["grades"] == ["Class B", "Rejected"]
    assert actual["geometry"] == {"frame_id": "native-source", "candidate_measurements": {"fish_length_px": 188}}
    assert actual["unchanged"]


@pytest.mark.parametrize("width,height,viewport_width,viewport_height", [
    (1000, 2000, 800, 400),
    (2000, 1000, 800, 400),
    (500, 300, 420, 180),
])
def test_fit_image_contains_entire_native_image_before_zoom(width, height, viewport_width, viewport_height):
    actual = node(INCLUDE + HARNESS + r"""
const input=JSON.parse(fs.readFileSync(0,"utf8"));
const viewer=fs.readFileSync("frontend/viewer-ui.js","utf8");
const start=viewer.indexOf("  function fitCanvas()");
vm.runInThisContext(viewer.slice(start,viewer.indexOf("  function updateCoverage()",start)));
global.viewport=new Element();viewport.classList.contains=()=>false;viewport.scrollTo=()=>{};
viewport.clientWidth=input.viewportWidth;viewport.clientHeight=input.viewportHeight;
elements.surfaceComparison=new Element();elements.surfaceComparison.classList.contains=()=>false;
elements.crackOriginalCanvas=new Element();elements.maskPreviewCanvas.width=input.width;
elements.maskPreviewCanvas.height=input.height;
fitCanvas();const fitted=parseFloat(elements.maskPreviewCanvas.style.width);
elements.maskPreviewZoom.value="2";fitCanvas();
console.log(JSON.stringify({fitted,zoomed:parseFloat(elements.maskPreviewCanvas.style.width)}));
""", {"width":width, "height":height,"viewportWidth":viewport_width,"viewportHeight":viewport_height})
    expected = int(min(viewport_width, (viewport_height - 32) * width / height))
    assert actual == {"fitted": expected, "zoomed": int(2 * min(viewport_width, (viewport_height - 32) * width / height))}


def test_mask_validation_requires_reviewed_ownership_and_never_changes_engine_grade():
    actual = node(INCLUDE + r'''
include("maskReliabilitySummary");const fish={quality:"Class B",analysis:{segmentation:{ownership_validated:true}}};
const states=[maskReliabilitySummary(fish).status];
fish.analysis.segmentation={engineering_checks_passed:true,ownership_status:"checks_passed_unvalidated"};states.push(maskReliabilitySummary(fish).status);
fish.analysis.segmentation={ownership_validated:true,validation_provenance:{reviewer:"fixture"}};states.push(maskReliabilitySummary(fish).status);
console.log(JSON.stringify({states,grade:aiFinalGrade(fish)}));
''')
    assert actual == {"states": ["Requires Review", "Estimated", "Validated"], "grade": "Class B"}


def test_selecting_lazy_result_reveals_its_evidence_and_preserves_cached_results():
    specimen = payload()
    actual = node(INCLUDE + HARNESS + r"""
include("selectInspectionFish");
const results=fs.readFileSync("frontend/operator-results.js","utf8");
const start=results.indexOf("function syncResultsSelection(");
vm.runInThisContext(results.slice(start,results.indexOf("function resultTableRows(",start)));
const input=JSON.parse(fs.readFileSync(0,"utf8"));uploadMaskPreview.data=input;uploadMaskPreview.file=selectedUpload;
global.resultDatasets={upload:{rows:[{id:2,quality:"Class B"}],metadata:{}}};
global.resultsEvents=resultDatasets.upload.rows;global.resultsSelection={};global.resultsEvidence=null;
global.resultsSource="upload";global.resultsFilter="Class A";global.resultsPageSize=50;
const before=JSON.stringify(resultDatasets),controls=new Map();let rendered=0,redraws=0,counts=0;
global.$=id=>{if(!controls.has(id))controls.set(id,new Element());return controls.get(id);};
global.resultTableRows=rows=>rows.map(event=>({id:String(event.id)}));
global.renderResultsDashboard=()=>rendered++;global.renderMaskPreview=()=>redraws++;global.renderFeatureCounters=()=>counts++;
elements.resultsGroups={querySelectorAll:()=>[]};
global.fetch=()=>{throw new Error("Selection cannot run inference");};
selectInspectionFish(2,{revealCard:true});
console.log(JSON.stringify({filter:resultsFilter,selected:elements.maskPreviewFish.value,evidence:resultsEvidence.id,
 rendered,redraws,counts,unchanged:before===JSON.stringify(resultDatasets)}));
""", specimen)
    assert actual == {"filter": "All", "selected": "2", "evidence": "2",
                      "rendered": 1, "redraws": 1, "counts": 1, "unchanged": True}


def test_empty_preview_evidence_clears_stale_rows_without_regrading_results():
    actual = node(INCLUDE + HARNESS + r"""
include("renderMaskInspectionEvidence");elements.maskPreviewEvidence=new Element();elements.maskPreviewEvidence.children=[new Element()];
elements.maskPreviewEvidence.querySelectorAll=()=>[];
let renders=0;global.renderResultsDashboard=()=>renders++;global.fetch=()=>{throw new Error("Display cannot run inference");};
renderMaskInspectionEvidence([],null);renderMaskInspectionEvidence([],null);
console.log(JSON.stringify({children:elements.maskPreviewEvidence.children.length,renders}));
""")
    assert actual == {"children": 0, "renders": 0}
