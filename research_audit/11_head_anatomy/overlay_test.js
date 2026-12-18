const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
const js = fs.readFileSync(path.join(__dirname, "../../Thesis/sardinella-lemuru-ml/frontend/app.js"),"utf8");
const draw = Function(js.slice(js.indexOf("function drawHeadEndpoints("),js.indexOf("function renderAnatomicalAssociationDebug("))+";return drawHeadEndpoints")();
const data = JSON.parse(fs.readFileSync(path.join(__dirname, "20261218_035717.json")));
for(const row of data.runs[0].fish) {
 const source={frameId:row.frame_id, width:2048,height:1152};
 const entry={id:row.id, analysis:{verdict_reason_text:row.detail, head_integrity:{endpoint_review:row.view,state:row.state,summary:row.summary,cut_end_confirmed:row.cut}}};
 const calls=[];
 const ctx=new Proxy({}, {get:(_,k)=>(...args)=>calls.push([k,...args])});
 const details=draw(ctx,entry,source,4);
 assert.ok(details.includes(row.state)&&details.includes(row.detail));
 assert.equal(calls.filter(c=>c[0]==="arc").length,2);
 const before=calls.length;
 for(const [p,s] of [[{sourceIdentityVerified:false},{}],[{sourceParentId:-1},{}],[{},{frameId:"wrong"}],[{},{width:500}]]){
   assert.equal(draw(ctx,{...entry,...p},{...source,...s},4),"");
   assert.equal(calls.length,before);
 }
}
console.log("All ten endpoint views drew both ends and withheld four mismatched contexts each.");
