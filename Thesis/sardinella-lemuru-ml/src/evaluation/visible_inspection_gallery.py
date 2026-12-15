"""Self-contained review gallery from measured diagnostic artifacts, not mock data."""
from __future__ import annotations

import base64
import json
from pathlib import Path


def build(directory):
    directory = Path(directory)
    report = json.loads((directory / "comparison.json").read_text(encoding="utf-8"))
    events = json.loads((directory / "replayed_events.json").read_text(encoding="utf-8"))
    rows = []
    for event, row in zip(events, report["fish"]):
        identity = row["fish"]
        record = event["analysis"]["inspection_evidence"]
        images = {kind: "data:image/png;base64," + base64.b64encode(
            (directory / f"fish_{identity:02d}_{kind}.png").read_bytes()).decode("ascii")
            for kind in ("original", "grayscale", "damage", "geometry")}
        rows.append({**row, "images": images, "values": record["geometry"].get("values", {}),
                     "label": record["geometry"].get("label", "Measurements unavailable"),
                     "lower_bound": record["crack"].get("coverage_is_lower_bound", False),
                     "reasons": event["analysis"].get("reason_codes", [])})
    before = {"calculated": [10, 7, 9, 9, 9, 10], "eligible": [6, 7, 1, 9, 8, 9], "applied": [6, 5, 1, 6, 5, 6]}
    runtime = {}
    for key in ("baseline", "optimized"):
        path = directory / f"runtime_{key}" / "runtime.json"
        runtime[key] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    data = {"fish": rows, "before": before, "after": report["after_feature_utilization"], "runtime": runtime}
    html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{color-scheme:dark light;font-family:var(--font-sans,system-ui)}*{box-sizing:border-box}body{margin:0;color:var(--foreground,#e6edf5)}
button,select{font:inherit;color:inherit;border:1px solid var(--border,#485462);border-radius:8px;padding:8px 12px;background:var(--card,#192432)}
button[aria-selected=true]{border-color:var(--primary,#42b7d9);background:var(--accent,#193e4b)}button,select{cursor:pointer}
nav,.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:14px}.toolbar{justify-content:space-between}label{display:flex;gap:10px;align-items:center}
p{font-size:13px;line-height:1.55;margin:8px 0 16px;color:var(--muted-foreground,#b2c0ce)}strong{color:var(--foreground,#e6edf5)}
.images{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}figure{margin:0}img{display:block;width:100%;height:350px;object-fit:contain;background:var(--code-background,#0b1017);border-radius:var(--radius,8px)}figcaption{font-size:12px;margin-top:8px;text-align:center}
.values{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0}.value{background:var(--card,#192432);border:1px solid var(--border,#485462);padding:12px;border-radius:var(--radius,8px);font-size:12px}.value b{display:block;font-size:19px;margin-top:5px}
[hidden]{display:none!important}.legend{display:flex;gap:16px;font-size:12px;margin:14px 0}.dot{display:inline-block;width:10px;height:10px;margin-right:5px;background:var(--chart-2,#51bdc4)}.dot.before{background:var(--chart-1,#798dad)}
.chart{display:grid;gap:14px}.barrow{display:grid;grid-template-columns:125px 1fr 48px;gap:10px;align-items:center;font-size:12px}.bars{display:grid;gap:4px}.track{height:12px;background:var(--muted,#263341);border-radius:3px;overflow:hidden}.bar{height:12px;background:var(--chart-2,#51bdc4)}.bar.before{background:var(--chart-1,#798dad)}
table{border-collapse:collapse;width:100%;font-size:13px;margin:14px 0}th,td{text-align:left;padding:10px;border-bottom:1px solid var(--border,#485462)}
@media(max-width:480px){img{height:260px}.values{grid-template-columns:repeat(2,minmax(0,1fr))}.barrow{grid-template-columns:100px 1fr 42px}.images{gap:5px}}
</style></head><body>
<nav aria-label="Evidence views"><button data-tab="pixels" aria-selected="true">Measured pixels</button><button data-tab="utilization" aria-selected="false">Feature utilization</button><button data-tab="latency" aria-selected="false">Processing time</button></nav>
<section id="pixels"><div class="toolbar"><label>Diagnostic fish <select id="fish"></select></label><label><input type="checkbox" id="original"> Show original color</label></div>
<strong id="scope"></strong><p id="decision"></p><div class="images"><figure><img id="gray" alt="Original grayscale fish pixels"><figcaption id="graylabel">Grayscale</figcaption></figure><figure><img id="damage" alt="Actual suspected damage pixels in red"><figcaption>Red damage candidates</figcaption></figure><figure><img id="geometry" alt="Measured centerline and perpendicular width"><figcaption>Partial geometry</figcaption></figure></div>
<div class="values" id="values"></div><p id="limits"></p><p>These are native-mask calculations from the diagnostic export. Red pixels are suspected structures, not confirmed defects. Cyan marks length, green marks width, and yellow marks partial geometry. Preview images are scaled for display; measurements use native pixels.</p></section>
<section id="utilization" hidden><div class="toolbar"><strong>Same ten diagnostic fish</strong><label>Status <select id="metric"><option value="calculated">Calculated</option><option value="eligible">Eligible</option><option value="applied">Applied</option></select></label></div><div class="legend"><span><i class="dot before"></i>Reported monitor before</span><span><i class="dot"></i>Replayed pixels after</span></div><div id="featurechart" class="chart"></div><p>Calculated values remain visible when excluded. Nine partial geometries have no matched partial-body grading reference, so their size contribution is zero. Texture support is withheld where it would duplicate damage evidence. Six eligible crack assessments entered the scoring calculation; that does not mean six final accepted grades.</p><p>The archived scoped geometry contained values for eight fish, while its monitor counted seven. The legacy whole-fish field reported zero available. The shared record now reports nine partial measurements consistently.</p></section>
<section id="latency" hidden><strong>Ten-fish checkpoint run on RTX 2050</strong><div class="legend"><span><i class="dot before"></i>Original quality/surface components</span><span><i class="dot"></i>Updated components</span></div><div class="chart" id="latencychart"></div><table id="latencytable"></table><p>Two observations per successful run: startup and warmed. These are operational samples, not a controlled performance study or a repeatable speedup claim. Baseline restores quality/surface code from 8f647b0. Successful measurements precede the final refinements and registry consolidation. Timings include inference, pixels, overlays and payload normalization; HTTP, database writes and browser rendering are excluded.</p><p>The original export recorded 52.75 s in a different checkout/model configuration. It is not a matched baseline. These results do not establish conveyor throughput. Later CUDA and host-memory allocation failures were recorded separately; no failed run is counted as an improvement. Check checkpoint hashes before comparing runs after consolidation.</p></section>
<script>
const DATA=__DATA__;
const $=id=>document.getElementById(id), fmt=(v,d=1)=>Number.isFinite(v)?v.toFixed(d):'Unavailable';
document.querySelectorAll('[data-tab]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-selected',b===button));['pixels','utilization','latency'].forEach(id=>$(id).hidden=id!==button.dataset.tab)}));
DATA.fish.forEach((f,i)=>{const o=document.createElement('option');o.value=i;o.textContent=`Fish #${f.fish}`;$('fish').append(o)});$('fish').value='2';
function showFish(){const f=DATA.fish[Number($('fish').value)],v=f.values;$('scope').textContent=f.label;$('decision').textContent=`Recorded grade: ${f.before_grade} · Experimental replay: ${f.replayed_grade}`;$('gray').src=f.images[$('original').checked?'original':'grayscale'];$('graylabel').textContent=$('original').checked?'Original image':'Grayscale';$('damage').src=f.images.damage;$('geometry').src=f.images.geometry;
const cells=[['Visible body length',fmt(v.visible_body_length_px)+' px'],['Maximum visible width',fmt(v.max_width_px)+' px'],['Visible H/W',fmt(v.height_to_width_ratio,3)],['Damage candidates',f.damage_candidates],['Damage coverage',fmt(f.damage_coverage_percent,2)+'%'+(f.lower_bound?' (lower bound)':'')],['Complete fish length',v.complete_fish_length_px==null?'Not established':fmt(v.complete_fish_length_px)+' px']];$('values').replaceChildren(...cells.map(([label,value])=>{const node=document.createElement('div');node.className='value';node.textContent=label;const b=document.createElement('b');b.textContent=value;node.append(b);return node}));$('limits').textContent=f.calculated?'Visible measurements are available. These partial ratios are excluded from size grading until a matching reference is validated.':'Geometry and damage are withheld because the recorded mask has unresolved fragmentation or ownership.';}
$('fish').addEventListener('change',showFish);$('original').addEventListener('change',showFish);showFish();
function barrow(label,before,after,max,suffix=''){const row=document.createElement('div');row.className='barrow';const name=document.createElement('span');name.textContent=label;const bars=document.createElement('div');bars.className='bars';[before,after].forEach((n,i)=>{const t=document.createElement('div');t.className='track';const b=document.createElement('div');b.className='bar'+(i===0?' before':'');b.style.width=(100*n/max)+'%';t.append(b);bars.append(t)});const val=document.createElement('span');val.textContent=`${fmt(before,suffix?2:0)} / ${fmt(after,suffix?2:0)}${suffix}`;row.append(name,bars,val);return row;}
function features(){const metric=$('metric').value;const keys=['model2','size','crack','color','texture','mobilesam'];const labels=['Model 2','Size / H-W','Crack detection','Color / HSV','Texture','MobileSAM'];$('featurechart').replaceChildren(...keys.map((k,i)=>barrow(labels[i],DATA.before[metric][i],DATA.after[k][metric],10)));}$('metric').addEventListener('change',features);features();
const b=DATA.runtime.baseline,a=DATA.runtime.optimized,max=Math.max(...b.concat(a).map(x=>x.latency_ms))/1000;
$('latencychart').replaceChildren(...['Startup','Warmed'].map((name,i)=>barrow(name,(b[i]?.latency_ms||0)/1000,(a[i]?.latency_ms||0)/1000,max,'s')));
$('latencytable').innerHTML='<thead><tr><th>Run</th><th>Original components</th><th>Updated components</th></tr></thead><tbody>'+['Startup','Warmed'].map((n,i)=>`<tr><td>${n}</td><td>${fmt(b[i]?.latency_ms/1000,2)} s</td><td>${fmt(a[i]?.latency_ms/1000,2)} s</td></tr>`).join('')+'</tbody>';
</script></body></html>'''
    path = directory / "gallery.html"
    path.write_text(html.replace("__DATA__", json.dumps(data, ensure_ascii=True).replace("</", "<\\/")), encoding="utf-8")
    return path


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("directory")
    print(build(parser.parse_args().directory))
