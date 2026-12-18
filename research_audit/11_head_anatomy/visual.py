"""Rebuild the interactive diagnostic from the replay, using the dashboard drawing function."""
from pathlib import Path
import json, base64, hashlib
import cv2
import numpy as np

out = Path(__file__).resolve().parent
data = json.loads((out/"20261218_035717.json").read_text())
source = (out/"diagnostic.jpg").read_bytes()
assert hashlib.sha256(source).hexdigest() == data["image_sha256"]
metrics = json.loads((out/"segmentation.json").read_text())["test"]["iou"]
app = (out.parents[1]/"Thesis/sardinella-lemuru-ml/frontend/app.js").read_text(encoding="utf8")
draw = app[app.index("function drawHeadEndpoints("):app.index("function renderAnatomicalAssociationDebug(")]
rows = []
for row in data["runs"][0]["fish"]:
    parts = {}
    for p in row["parts"]:
        if p["mask"]:
            parts[p["region"]] = cv2.approxPolyDP(np.array(p["mask"], np.float32), 1., True).reshape(-1,2).tolist()
    rows.append(dict(id=row["id"], grade=row["grade"], box=row["bbox"], parts=parts, reason=row["reason"],
                     analysis=dict(head_integrity=dict(state=row["state"], endpoint_review=row["view"],
                         summary=row["summary"], cut_end_confirmed=row["cut"]), verdict_reason_text=row["detail"])))
bars = "".join(f'<div class="bar"><span>{key}</span><div><i style="width:{metrics[key]*100:.1f}%"></i></div><b>{metrics[key]:.1%}</b></div>'
               for key in ["Head","Body","Tail"])
page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tamban anatomy review</title><style>
body{font:14px/1.45 var(--font-sans,system-ui);color:var(--foreground,inherit);margin:0}
main{max-width:920px;margin:auto}header,nav,footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header{justify-content:space-between}select{font:inherit;padding:5px 9px;border-radius:7px;background:var(--card,white);color:var(--foreground,black);border:1px solid var(--border,#aaa)}
canvas{width:100%;display:block;border-radius:10px;margin:10px 0}nav{gap:12px;font-size:12px}
em{border-radius:50%;display:inline-block;width:9px;height:9px;margin-right:4px}
p{margin:6px 0;overflow-wrap:anywhere}section{border-top:1px solid var(--border,#999);margin-top:12px;padding-top:12px}
.bar{height:25px;display:grid;align-items:center;grid-template-columns:45px 1fr 52px;gap:10px;font-size:13px}
.bar div{background:var(--secondary,#ddd);border-radius:3px}.bar i{display:block;background:var(--chart-2,#16897e);height:10px;border-radius:3px}
.bar b{text-align:right}small{opacity:.8}#reason{font:12px/1.4 var(--font-mono,monospace);overflow-wrap:anywhere}
</style><main><header><b>Endpoint review</b><label>Inspect <select id="pick"></select></label></header>
<canvas id="photo" width="2048" height="1152" aria-label="Selected fish with separate part boundaries and visible endpoints"></canvas>
<nav><span><em style="background:#ab9afd"></em>Head</span><span><em style="background:#46db92"></em>Body</span><span><em style="background:#ffc972"></em>Tail</span><span><em style="background:#67e8f9"></em>Instance</span><span><em style="background:#fb7185"></em>Suspected cut</span></nav>
<p><b id="verdict"></b></p><p id="reason"></p><p id="details"></p>
<section><b>Part segmentation IoU</b> &nbsp; <small>150 V3 test images</small>@@BARS@@
<small>Source groups are separate. Physical specimen identity remains unverified.</small></section></main>
<script>
@@DRAW@@
const rows=@@ROWS@@, canvas=document.getElementById('photo'), ctx=canvas.getContext('2d'), pick=document.getElementById('pick'), image=new Image();
for (const row of rows) pick.add(new Option('Fish '+row.id,row.id));
pick.value=String(rows.find(r=>r.analysis.head_integrity.state==='CONFIRMED_ABSENT').id);
function render(){
 const row=rows.find(r=>String(r.id)===pick.value), h=row.analysis.head_integrity;
 canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;
 ctx.drawImage(image,0,0);
 const src={frameId:h.endpoint_review.frame_id,width:canvas.width,height:canvas.height};
 const message=drawHeadEndpoints(ctx,row,src,5);
 if(!message) throw Error("Unmatched endpoint context");
 for (const [region,points] of Object.entries(row.parts)){
 ctx.beginPath();ctx.moveTo(...points[0]);for(const point of points.slice(1))ctx.lineTo(...point);ctx.closePath();
 ctx.lineWidth=4;ctx.strokeStyle=({Head:"#ab9afd",Body:"#46db92",Tail:"#ffc972"})[region];ctx.stroke();
 }
 document.getElementById('verdict').textContent=row.grade+" / "+h.state.replaceAll("_"," ");
 document.getElementById('reason').textContent=row.reason;
 const ends=h.endpoint_review.ends.map((e,i)=>(h.endpoint_review.anterior?(h.endpoint_review.anterior===e.axis?"Head":"Tail"):"End "+(i+1))+(e.frame_contact?" touches frame":" inside frame"));
 document.getElementById('details').textContent=ends.join(". ")+". "+h.summary+(row.analysis.verdict_reason_text!==h.summary?" "+row.analysis.verdict_reason_text:"");
}
pick.onchange=render;image.onload=render;image.src="data:image/jpeg;base64,@@IMAGE@@";
</script></html>"""
(out/"diagnostic.html").write_text(page.replace("@@BARS@@",bars).replace("@@DRAW@@",draw)
    .replace("@@ROWS@@",json.dumps(rows,separators=(",",":"))).replace("@@IMAGE@@",base64.b64encode(source).decode()),encoding="utf8")

