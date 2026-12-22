// Run the production projection, canvas, table, Latest and CSV code on the same records.
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const assert = require("node:assert/strict");
const source = f => fs.readFileSync(path.join(__dirname,"../frontend",f),"utf8");
function element() {
  return {children:[], textContent:"", dataset:{}, style:{setProperty(k,v){this[k]=v;}},
    classList:{toggle(){},remove(){},add(){},contains(){return false;}},
    append(...nodes){this.children.push(...nodes);}, replaceChildren(...nodes){this.children=[...nodes];},
    addEventListener(){},setAttribute(k,v){this[k]=v;}, getAttribute(k){return this[k];},closest(){return null;},
    get childElementCount(){return this.children.length;},get lastElementChild(){return this.children.at(-1);}};
}
const nodes = {};
const node = id => nodes[id] ||= element();
const elements = new Proxy({}, {get:(_,k)=>node(k)});
const grades = ["Class A","Class B","Class C","Rejected"];
const ctx = vm.createContext({elements,$:node,document:{createElement:element,getElementById:node},
  gradeColors:{}, latestEvidenceKey:null, formatPercent:v=>v+"%",formatMs:String,formatTime:String,
  resultsFilter:"All",sessionGradeBuckets:[...grades,"Ungraded"],resultsSource:"upload",
  resultDatasets:{upload:{metadata:{}}},anatomicalReviewHeld:()=>false,recordedResultTimestamp:()=>"2026-12-18",
  surfaceDamageEvidence:()=>({damage:{}}),surfaceBrightnessLabel:()=>"Brightness: 50%",resultTableEntries:new WeakMap(),
  detectedFeatures:()=>"None", renderOnly:false});
vm.runInContext(source("provisional.js"),ctx);
vm.runInContext(source("inspection.js"),ctx);
function include(file,names){
  const app=source(file);
  for(const name of names.split(" ")){
    const start=app.indexOf("function "+name+"(");
    assert.ok(start>=0,name);
    const end=app.indexOf("\n}",start);
    const line=app.indexOf("\n",start);
    vm.runInContext(app.slice(start,app.slice(start,line).trimEnd().endsWith("}")?line:end+2),ctx);
  }
}
include("app.js","aiFinalGrade eventValue analysisFor weightedFinalSupport model1Confidence model2BestEvidence verdictReason fishZoomId operatorFishLabel fishZoomGrade observedRegions automaticResultGrade resultGrade resultIdentity manualGrade verdictStatus needsReview readableVerdictStatus effectiveWeightText coverageText scoreText finiteNumber asFraction mergeResultEvidence uniqueResultEvents resultExportRecord drawSurfaceBrightnessLabels renderLatest");
include("operator-results.js","renderGradeSummary resultTableEntry");
const model = ctx.TambanProvisional;
const event=(grade,score=.619,id=1)=>({track_id:id,quality:"Ungraded",bbox:[30,100,260,180],
  analysis:{fish_id:id,final_grade:"Ungraded",provisional_grade:grade,provisional_score:score,
    verdict_reason_code:"UG_ANATOMY_UNCERTAIN",verdict_reason_text:"Head identity is uncertain.",
    reason_codes:["UG_ANATOMY_UNCERTAIN","UG_LOW_GRADE_SUPPORT","UG_LOW_GRADE_SUPPORT"],
    best_evidence_class:"Class A",best_evidence_score:.94,weighted_scores:{"Class A":.94}}});
const items=grades.map((g,i)=>event(g,.619,i+1));
const before=JSON.stringify(items);
const colors=new Set();
for (const item of items) {
  const info=model.read(item);
  assert.equal(info.grade,item.analysis.provisional_grade);
  assert.equal(info.label,"Provisional: "+info.grade+" · 61.90%");
  assert.equal(info.additional.join(","),"UG_LOW_GRADE_SUPPORT");
  assert.equal(ctx.weightedFinalSupport(item),null);
  const el=element();
  model.badge(el,info);
  assert.equal(el.children[0].textContent,info.label);
  colors.add(el.children[0].style["--provisional-color"]);
  const record=ctx.resultExportRecord(item,false);
  assert.equal(record["Final AI grade"],"Ungraded");
  assert.equal(record["Provisional grade"],info.grade);
  assert.equal(record["Provisional weighted grade support (%)"],61.9);
  assert.equal(record["Final combined support (0-1)"],"");
  assert.equal(record["Primary withholding reason"],"Head identity is uncertain.");
  const details=element();
  ctx.InspectionUI.appendBreakdown(details,item);
  for (const word of ["61.90%","Head identity is uncertain.","low grade support"]) assert.ok(JSON.stringify(details).includes(word),word);
}
assert.equal(colors.size,4);
const counts=ctx.renderGradeSummary(items);
assert.equal(counts.Ungraded,4);
for(const grade of grades) assert.equal(counts[grade],0);
assert.equal(JSON.stringify(items),before);
for(const score of [null,NaN,Infinity,-1,"0.619",true,1.1]){
  assert.equal(model.read(event("Class A",score)).label,"Provisional grade unavailable.");
}
assert.equal(model.read(event("Class A",0)).percent,"0.00%");
assert.equal(model.read(event("Class A",.03125)).percent,"3.13%");
assert.equal(model.read(event("Class A",1)).percent,"100.00%");
assert.equal(model.read({...items[1],track_id:75}).grade,null);
const mapped={...items[1],track_id:75,source_detection_id:2,analysis:{...items[1].analysis,
  inspection_source:{type:"uploaded_video",video_track_id:75,source_detection_id:2}}};
assert.equal(model.read(mapped).grade,"Class B");
assert.equal(model.read({...mapped,track_id:2}).grade,null);
assert.equal(model.read({...mapped,analysis:{...mapped.analysis,grade_lock:{locked:false,track_id:64}}}).grade,null);
assert.equal(model.read({...mapped,analysis:{...mapped.analysis,fish_id:75}}).grade,null);
const partial=ctx.mergeResultEvidence(items[0],{track_id:1,analysis:{provisional_grade:"Class C"}});
assert.equal(model.read(partial).grade,null);
const locked={...items[0],quality:"Class C",analysis:{...items[0].analysis,grade_lock:{locked:true,grade:"Class C"}}};
assert.equal(ctx.aiFinalGrade(locked),"Class C");
assert.equal(ctx.resultTableEntry({...locked,_active_result:true},{}).grade,"Class C");
assert.equal(model.read(locked),null);
assert.equal(ctx.resultExportRecord(locked,false)["Provisional grade"],"");
assert.equal(ctx.aiFinalGrade(ctx.mergeResultEvidence({...locked,grade_locked:true},{track_id:1,quality:"Ungraded"})),"Class C");
assert.equal(ctx.aiFinalGrade(ctx.mergeResultEvidence(locked,items[0])),"Class C");
const update={...items[0],grade_state:"pending",_active_result:true};
// A provisional active track has no final grade in the results table or zoom.
assert.equal(ctx.resultTableEntry(update,{}).grade,"");
assert.equal(ctx.resultTableEntry(update,{}).status,"Provisionally Graded");
const live={...update, live_track:true, counted:false, fish_number:null};
assert.equal(ctx.resultTableEntry(live,{}).status,"Provisionally Graded");
Object.assign(live,locked);
assert.equal(ctx.resultTableEntry(live,{}).status,"Completed");
assert.equal(ctx.operatorFishLabel(live,"live"),"Finalized");
assert.equal(ctx.fishZoomGrade(live),"Class C");
ctx.renderLatest({current_detection:live});
assert.equal(node("decision").textContent,"Automatically Graded");
assert.equal(node("resultLabel").textContent,"Class C");
assert.equal(node("latest-provisional").children.length,0);
assert.equal(ctx.fishZoomGrade(update),"Provisional");
assert.equal(ctx.fishZoomGrade({grade_state:"pending",analysis:{}}),"Pending");
for(const item of [update,event("Rejected",.68),event(null,null,2),locked,null]){
  ctx.renderLatest({current_detection:item});
  const info=model.read(item);
  assert.equal(node("latest-provisional").children.length,info?1:0);
  if(info){
    assert.equal(node("resultLabel").textContent,item===update?"Provisional":"Ungraded");
    if (item===update) assert.equal(node("decision").textContent,"Provisionally Graded");
    else assert.equal(node("decision").textContent,"Needs Review");
    assert.equal(node("latest-provisional").children[0].textContent,info.label);
    assert.ok(node("latestVerdictReason").textContent.includes("low grade support"));
  }
}
const words=[];
const canvas={save(){},restore(){},measureText:t=>({width:t.length*6}),beginPath(){},moveTo(){},lineTo(){},
  stroke(){},fillRect(){},fillText:t=>words.push(t)};
const entries=items.map(item=>({...item,id:item.track_id}));
node("media-grade-overlay").checked=true;
const boxes=ctx.drawSurfaceBrightnessLabels(canvas,entries,{width:1100,height:540},1,14);
assert.equal(boxes.length,4);
for(const item of items) assert.ok(words.includes(model.read(item).label));
for(const a of boxes) for(const b of boxes) if(a!==b)
  assert.ok(a.x+a.width<=b.x || a.y+a.height<=b.y || b.x+b.width<=a.x || b.y+b.height<=a.y);
node("media-grade-overlay").checked=false;words.length=0;
ctx.drawSurfaceBrightnessLabels(canvas,entries,{width:1100,height:540},1,14);
assert.ok(words.every(w=>!w.includes("Provisional")&&!w.includes("Ungraded")));
console.log("Passed display, reasons, recorded support, refresh, grade lock, export, counts and overlay checks.");

const adviceEvent = event("Class A",.48);
adviceEvent.analysis.reason_codes = ["UG_LOW_GRADE_SUPPORT"];
adviceEvent.analysis.verdict_reason_code = "UG_LOW_GRADE_SUPPORT";
adviceEvent.analysis.verdict_reason_text = "Insufficient weighted support.";
adviceEvent.analysis.decision_audit = {final_grade:"Ungraded",decision_method:"Low-confidence recommended grade",
  review_recommendation:{automatic:false,grade:"Class B",support:.39,reason:"Review the surface line."}};
const advice = model.read(adviceEvent);
assert.match(advice.label,/Review only.*Class B.*low confidence/);
assert.equal(advice.grade,"Class A");
assert.equal(ctx.resultExportRecord(adviceEvent,false)["Final AI grade"],"Ungraded");
assert.equal(ctx.resultExportRecord(adviceEvent,false)["Review-only recommendation"],"Class B");
assert.equal(ctx.renderGradeSummary([adviceEvent]).Ungraded,1);
assert.equal(model.read({...adviceEvent,grade_locked:true}),null);
const review = {...update,grade_state:"review_required",fish_number:null};
assert.equal(ctx.operatorFishLabel(review),"Needs Review");
assert.equal(ctx.resultTableEntry(review,{}).grade,"Ungraded");
for (const [state,suffix] of [["pending"," · Saving"],["failed"," · Save failed"],["committed",""]]) {
  const record = {...locked, fish_number:1, grade_state:"finalized", persistence:{state}};
  ctx.renderLatest({latest_event: record, runtime_mode:"whole_fish"});
  assert.equal(node("decision").textContent,"Automatically Graded"+suffix);
  assert.equal(node("resultLabel").textContent,"Class C");
}
