"""Offline Chrome DOM and canvas tests against saved API outputs. No server."""
from pathlib import Path
import json, subprocess, tempfile
from html import unescape

out = Path(__file__).resolve().parent
app = (out.parents[1]/"Thesis/sardinella-lemuru-ml/frontend/app.js").read_text(encoding="utf-8")
chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
items = [item for pattern in ("20261218_035717","20261217_071233")
         for item in json.loads((out/f"{pattern}_panels.json").read_text())]
items.append(json.loads((out/"margin_panel.json").read_text()))
js = ""
for name,next_name in [("anatomicalVerificationRows","appendAnatomicalVerificationPanel"),
                        ("drawHeadEndpoints","renderAnatomicalAssociationDebug")]:
    js += app[app.index("function "+name+"("):app.index("function "+next_name+"(")]
page = """<!doctype html><meta charset="utf-8"><canvas></canvas><pre></pre>
<script>""" + js + """
const items = """ + json.dumps(items).replace("</","<\\/") + """;
const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d',{willReadFrequently:true});
const results=[];
function check(ok,why){if (!ok) throw Error(why)}
for (const f of items){
 const saved=JSON.stringify(f), a=f.analysis,h=a.head_integrity,v=h.endpoint_review;
 const rows=Object.fromEntries(anatomicalVerificationRows(f));
 check(rows["Head anatomical state"]===h.state,"state");
 check(rows["Final decision"].includes(a.verdict_reason_code),"code");
 check(rows["Final decision"].includes(a.verdict_reason_text),"reason");
 check(rows["Automatic anatomical rejection"]===(h.state==="CONFIRMED_ABSENT"?"Applied":"Not applied"),"rejection");
 const src={width:v.frame_shape[1],height:v.frame_shape[0],frameId:v.frame_id};
 canvas.width=src.width; canvas.height=src.height;
 const label=drawHeadEndpoints(ctx,f,src,5);
 check(label.includes(h.state)&&label.includes(a.verdict_reason_text),"missing endpoint labels");
 if(v.anterior_margin_underexposed) {
  check(rows["Head endpoint"].includes("dark margin"),"missing visibility hold in panel");
  check(label.includes("dark margin") && !label.includes("Rose marks"),"incorrect cut on hidden margin");
  check(a.verdict_reason_code==="UG_HEAD_NOT_VISIBLE","missing occlusion reason");
 }
 for (const p of v.ends) {
  const [x,y]=p.xy.map(Math.round);
  check(ctx.getImageData(x,y,1,1).data[3]>0,"missing endpoint marker");
 }
 ctx.clearRect(0,0,canvas.width,canvas.height);
 for(const [entry,source] of [[{...f,sourceIdentityVerified:false},src],[{...f,sourceParentId:-1},src],
     [f,{...src,frameId:"unrelated"}],[f,{...src,height:1}]]) {
  check(drawHeadEndpoints(ctx,entry,source,5)==="","stale context");
 }
 check(!ctx.getImageData(0,0,canvas.width,canvas.height).data.some(Boolean),"stale drawing");
 check(saved===JSON.stringify(f),"modified inspection");
 results.push([f.id,h.state]);
}
document.querySelector('pre').textContent=JSON.stringify(results);
</script>"""
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    file=Path(d)/"qa.html"
    file.write_text(page, encoding="utf8")
    run=subprocess.run([str(chrome),"--headless=new","--disable-gpu","--no-first-run","--disable-background-networking",
          f"--user-data-dir={d}/profile","--dump-dom", file.as_uri()],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
          timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    run.check_returncode()
    payload=unescape(run.stdout.decode("utf8").partition("<pre>")[2].partition("</pre>")[0])
    if not payload:
        raise AssertionError(run.stderr.decode(errors='replace')[-1000:])
    assert len(json.loads(payload))==len(items)==15
    print("Passed Chrome canvas/data checks for 15 fish, 30 endpoint markers, 60 invalid source contexts")
    print(payload)