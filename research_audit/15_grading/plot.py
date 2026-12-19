"""Render recorded and diagnostic region support side by side, on the same 0–100% axis."""
from html import escape
from evaluate import OUT,read

run=read("final.json")[0]
sections=[]
for row in run["fish"]:
    a=row["decision_audit"]
    grade=row["provisional_grade"]
    recorded,available=row["provisional_score"],a["available_region_support"][grade]
    title=escape(str(row["id"]))+" · "+escape(grade)
    def line(value,kind):
        return f'<div class="line {kind}"><span class="track"><i style="width:{value:.5%}"></i></span><b>{value:.2%}</b></div>'
    reason=escape(row["verdict_reason_code"].removeprefix("UG_").replace("_"," ").lower())
    sections.append(f'<section><div><strong>{title}</strong><small>{reason}</small></div><div>{line(recorded,"raw")}{line(available,"normalized")}</div></section>')

page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Provisional support and available-region support</title>
<style>
body{margin:0;font-family:var(--font-sans,system-ui);color:var(--foreground,inherit);font-size:13px}
*{box-sizing:border-box}
header,section,.line{display:flex;align-items:center;gap:10px}
header{flex-wrap:wrap;gap:5px 18px;font-size:12px;margin-bottom:8px}
section{display:grid;grid-template-columns: minmax(115px,29%) 1fr;padding:8px 0;border-top:1px solid var(--border,#8885)}
small{display:block;line-height:1.3;font-size:11px;opacity:.78;margin-top:2px}
.line{height:18px;gap:6px}
.track{position:relative;flex:1;background:var(--secondary,#8882);height:8px;border-radius:3px}
.track:after{content:"";position:absolute;left:50%;top:-3px;height:14px;border-left:1px dashed currentColor;opacity:.6}
i{display:block;height:8px;background:var(--bar);border-radius:3px}
header i{display:inline-block;width:14px;margin-right:5px}
.raw{--bar:var(--chart-1,#097982)}
.normalized{--bar:var(--chart-4,#b48332)}
b{font-variant-numeric:tabular-nums;font-size:12px;font-weight:500;width:52px;text-align:right}
footer{font-size:12px;line-height:1.5;opacity:.8;margin-top:6px}
@media(max-width:450px){strong{font-size:12px}section{gap:6px}}
</style><body><header><span class="raw"><i></i>Recorded provisional support</span><span class="normalized"><i></i>Eligible regions only</span></header>
"""+"".join(sections)+"""
<footer>The dashed line marks the 50% decision threshold. Both bars refer to the recorded provisional class. The second bar excludes disputed or missing regions and rescales the remaining weights for diagnosis only. All six final verdicts remain Ungraded.</footer></body></html>"""
(OUT/"evidence.html").write_text(page,encoding="utf8")
