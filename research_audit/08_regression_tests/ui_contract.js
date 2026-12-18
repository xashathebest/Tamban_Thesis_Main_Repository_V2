// Exercises actual UI functions against a minimal DOM without a browser or camera.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const frontend = path.resolve(__dirname,"../../Thesis/sardinella-lemuru-ml/frontend");
function node(tag){
  return {tag, children:[], append(...items){this.children.push(...items);}};
}
const ctx=vm.createContext({document:{createElement:node}});
vm.runInContext(fs.readFileSync(path.join(frontend,"inspection.js"),"utf8"),ctx);
const src=fs.readFileSync(path.join(frontend,"app.js"),"utf8");
function include(fn){
  const start=src.indexOf("function "+fn+"(");
  assert.ok(start>=0);
  vm.runInContext(src.slice(start,src.indexOf("\n}",start)+2),ctx);
}
include("inspectionEvidenceScope");
include("surfaceBrightnessEvidence");
const entry={id:7,analysis:{whole_fish_feature_measurements:{
  features:{color:{measurement_reliable:true,raw_measurements:{mean_value:.4}}},
  mask_metadata:{parent_track_id:7,frame_id:9,native_frame_shape:[30,60],feature_pixels_reliable:true}}}};
const source={frameId:9,height:30,width:60};
assert.equal(ctx.surfaceBrightnessEvidence(entry,source).record.mean_brightness,40);
assert.equal(ctx.surfaceBrightnessEvidence({...entry,id:6},source).available,false);
assert.equal(ctx.surfaceBrightnessEvidence(entry,{...source,frameId:10}).available,false);
assert.equal(ctx.surfaceBrightnessEvidence(entry,{...source,width:20}).available,false);
entry.analysis.whole_fish_feature_measurements.mask_metadata.feature_mask_blockers=["ambiguous"];
assert.equal(ctx.surfaceBrightnessEvidence(entry,source).available,false);
entry.analysis.brightness={parent_track_id:7,frame_id:9,mean_brightness:42,status:"measured"};
assert.equal(ctx.surfaceBrightnessEvidence(entry,source).available,true);
const out=node("details");
ctx.InspectionUI.appendBreakdown(out,{quality:"Rejected",analysis:{
  reason_codes:["RJ_CONFIRMED_HEAD_ABSENCE"],final_support:null,provisional_grade:"Class B",
  part_results:{Body:{grade:"Class B",grade_confidence:.65}},
  supporting_feature_fusion:{components:{crack:{applied_weight:0,exclusion_reason:"insufficient_specific_native_crack_support"}}}}});
const content=JSON.stringify(out);
for(const word of ["confirmed head absence","Anatomical rule","Class B","65.00%","insufficient specific native crack support"]){
  assert.ok(content.includes(word),word);
}
assert.ok(!content.includes("NaN"));
console.log("Passed brightness, stale source, ownership, dimensions, exclusions, model confidence and rule-based verdict UI checks.");
// Exercise the two actual CSV projections. A visible remnant cannot fill a
// column for a complete specimen, even when the old size record has a length.
for (const name of ["analysisFor","eventValue","observedRegions","titleCase","verdictReason","verdictStatus",
                    "readableVerdictStatus","recordedResultTimestamp","resultIdentity","resultGrade",
                    "surfaceDamageEvidence","flattenResultData","resultExportRecord"]) {
  const start = src.indexOf("function "+name+"(");
  const end = src.slice(start+1).search(/\n(?:async )?function /);
  vm.runInContext(src.slice(start,start+1+end),ctx);
}
Object.assign(ctx,{resultsSource:"upload",resultDatasets:{upload:{scope:"photo",metadata:{}}},
  sessionGradeBuckets:["Class A","Class B","Class C","Rejected","Ungraded"],
  aiFinalGrade:e=>e.quality, manualGrade:()=>null, weightedFinalSupport:()=>null});
const headless = {id:9,quality:"Rejected",analysis:{reason_codes:["RJ_CONFIRMED_HEAD_ABSENCE"],
  geometry_summary:{whole_fish_length_px:null,visible_length_px:145,body_width_px:24,whole_fish_reliable:false},
  whole_fish_feature_measurements:{features:{size:{measurement_reliable:true,raw_measurements:{fish_length_px:145}},
    color:{measurement_reliable:true,raw_measurements:{mean_value:.41}}}}}};
for(const technical of [false,true]){
  const record = ctx.resultExportRecord(headless,technical);
  assert.equal(record["Visible specimen length (px)"],145);
  assert.equal(record["Measured fish length (px)"],"");
  assert.equal(record["Maximum body width (px)"],24);
  if(!technical) assert.equal(record["Mean HSV value"],41);
}
console.log("Passed regular and technical CSV scope and unit checks.");
