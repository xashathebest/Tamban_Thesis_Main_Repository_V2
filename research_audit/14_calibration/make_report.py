"""Build the printable pilot report and the compact chart from the scored records."""
from pathlib import Path
import hashlib
import json
from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
LABELS = {
    "100_0": "Model 2 only", "70_30": "70/30 historical", "60_40": "60/40 · 25% cap",
    "50_50": "50/50 · 25% cap", "soft_60": "60/40 · score only", "soft_50": "50/50 · score only",
    "model2": "Model 2 Body", "appearance": "Color + texture", "shape": "Body shape",
    "dark": "Dark regions", "color": "Color", "texture": "Texture", "all_features": "All descriptors",
    **{f"cut_{v}": f"60/40 · {v}% cap" for v in (15, 20, 30, 35, 40, 50, 60, 75)},
    **{f"body_mix_{v}": f"Body {v}/{100-v} blend" for v in (70, 60, 50)},
}


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def interval(r):
    lo, hi = r["delta_ci95"]
    return f"{100*r['accuracy_delta']:+.1f} [{100*lo:+.1f}, {100*hi:+.1f}]"


def table(headers, rows):
    def line(values):
        return "| " + " | ".join(map(str, values)) + " |"
    return "\n".join([line(headers), line(["---"]*len(headers)), *(line(r) for r in rows)]) + "\n\n"


def comparison(data, scope):
    test, val = data["test"][scope], data["validation"][scope]
    return table(["Variant", "Val F1", "Test correct", "Test %", "Test F1", "Graded only", "Held",
                  "Fixed", "Harmed", "Δ pp [95% interval]"], [
        [LABELS[a], f"{val[a]['macro_f1']:.3f}", f"{r['correct']}/{r['n']}", pct(r["accuracy"]),
         f"{r['macro_f1']:.3f}", pct(r["graded_accuracy"]), r["ungraded"], r["corrected"], r["harmed"],
         interval(r)] for a, r in test.items()])


def chart(data):
    t = data["test"]
    styles = """<style>
.pilot{color:var(--foreground);font-family:var(--font-sans);font-size:13px;line-height:1.5}
.pilot .subtitle{font-size:12px;color:var(--muted-foreground);margin:3px 0 12px}
.pilot .head{font-size:15px;font-weight:650;letter-spacing:-.15px}
.pilot .barrow{display:grid;grid-template-columns:143px 1fr 58px;align-items:center;gap:10px;margin:8px 0;font-variant-numeric:tabular-nums}
.pilot .barrow b{text-align:right;font-size:13px}
.pilot .track{background:var(--secondary);height:12px;border-radius:3px;overflow:hidden}
.pilot .track div{height:12px;background:var(--chart-2);border-radius:3px}
.pilot section+section{border-top:1px solid var(--border);padding-top:14px;margin-top:15px}
@media(max-width:460px){.pilot .barrow{grid-template-columns:124px 1fr 47px;gap:6px;font-size:12px}}
</style>"""
    blocks = []
    for scope, title, sub, arms in [
        ("agreement", "Agreement with unanimous part grades",
         f"{t['unanimous_count']} fish with matching Head, Body and Tail labels. This is a proxy for the final grade.",
         ["100_0", "70_30", "60_40", "50_50", "cut_40", "soft_60"]),
        ("body", "Body classification accuracy",
         f"{t['body_annotations']} expert Body labels. Unmatched masks count as misses.",
         ["model2", "body_mix_60", "appearance", "all_features"]),
    ]:
        lines = []
        for name in arms:
            v = t[scope][name]
            color = {"60_40": "var(--chart-4)", "cut_40": "var(--chart-1)"}.get(name, "var(--chart-2)")
            lines.append(f'<div class="barrow"><span>{LABELS[name]}</span>'
                         f'<div class="track"><div style="width:{100*v["accuracy"]:.3f}%;background:{color}"></div></div>'
                         f'<b>{v["correct"]}/{v["n"]}</b></div>')
        blocks.append(f'<section><div class="head">{title}</div><div class="subtitle">{sub}</div>'
                      + "".join(lines) + "</section>")
    return styles + '<div class="pilot">' + "".join(blocks) + "</div>"


def details(data):
    t = data["test"]
    text = """## Detailed results

Validation F1 determined the selections. Test accuracy counts an Ungraded or unmatched result as incorrect. Graded-only accuracy omits those cases. Fixed and harmed count transitions from an incorrect output to a correct one and vice versa. Changes between two incorrect outputs are in the metrics file. Differences are percentage points against the first row of each table. Intervals resample capture groups together.

### Expert Body grades

""" + comparison(data, "body")
    text += """### Body grades with every measurement available

This secondary check removes missing masks and fallback decisions. Each feature classifier is scored on exactly the same complete cases. This subset favors clearer masks.

""" + comparison(data, "complete_body")
    text += """### Agreement with unanimous expert part grades

These are agreement rates on a restricted proxy. The labels do not verify the final whole-fish grade. A hard cap is a separate decision after evidence weighting. In the score-only controls, crack evidence still contributes to the weighted calculation.

""" + comparison(data, "agreement")
    text += """### Automatic crack limit at 60/40

Each row is compared with the current 25% limit. The cap count covers every detected parent. Fixed, harmed and the interval use only the unanimous subset. An A or B label here means that all three independently graded parts agree.

"""
    text += table(["Variant", "Caps", "On A", "On B", "Fixed", "Harmed", "Δ pp [95% interval]"],
                  [[LABELS[a], t["operational"][a]["reasons"].get("GR_LARGE_CRACK_CLASS_B", 0),
                    t["crack_caps"][a].get("Class A", 0), t["crack_caps"][a].get("Class B", 0),
                    r["corrected"], r["harmed"], interval(r)] for a, r in t["cutoff_vs_current"].items()])
    text += """### All detected parents

The following counts include ambiguous cases and direct Model 1 rejections. Applied counts reflect positive numeric weights. A hard crack cap supersedes the weighted decision and has no numeric applied weight.

"""
    text += table(["Variant", "A", "B", "C", "Rejected", "Ungraded", "Hold rate", "Changes", "Color", "Texture", "Crack", "Size"],
                  [[LABELS[a], *[r["grades"].get(k, 0) for k in data["columns"]], pct(r["ungraded_rate"]),
                    r["changes_vs_baseline"], *[r["feature_applied"][k] for k in ("color", "texture", "crack", "size")]]
                   for a, r in t["operational"].items()])
    text += """### Class breakdown

Each confusion row is an expert label. Columns are A, B, C, Rejected and Ungraded. A dash means that the denominator was zero. False rejection uses non-Rejected labels as its denominator.

"""
    for scope, title in [("body", "Expert Body"), ("agreement", "Part agreement proxy")]:
        text += f"#### {title}\n\n"
        text += table(["Variant", "Rejected recall", "False rejection", "Ungraded"],
                      [[LABELS[a], pct(r["rejected_recall"]), pct(r["false_rejection_rate"]), pct(r["ungraded_rate"])]
                       for a, r in t[scope].items()])
        text += table(["Variant", "Label", "N", "Precision", "Recall", "F1", "A", "B", "C", "R", "U"],
                      [[LABELS[a], k, s["support"], pct(s["precision"]), pct(s["recall"]), pct(s["f1"]),
                        *r["confusion"][i]] for a, r in t[scope].items()
                       for i, (k, s) in enumerate(r["per_class"].items())])
    return text


def build():
    data = json.loads((HERE/"metrics.json").read_text())
    assert data["data_sha256"] == hashlib.sha256((HERE/"observations.jsonl").read_bytes()).hexdigest()
    chart_html = chart(data)
    (HERE/"chart.html").write_text(chart_html, encoding="utf-8")
    tables = details(data)
    (HERE/"RESULTS.md").write_text(tables, encoding="utf-8")
    intro = (HERE/"README.md").read_text(encoding="utf-8")
    protocol = (HERE/"PROTOCOL.md").read_text(encoding="utf-8").replace("# Small calibration pilot protocol", "# Protocol")
    md = MarkdownIt().enable("table")
    def render(s):
        return md.render(s).replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Tamban grading calibration pilot</title>
<style>
:root{--foreground:#163143;--muted-foreground:#526572;--secondary:#e6edf0;--border:#dbe3e8;--chart-1:#176aaf;--chart-2:#148076;--chart-4:#bb6229;--font-sans:system-ui,sans-serif}
body{max-width:1060px;margin:0 auto;padding:28px 5vw 65px;color:var(--foreground);font:16px/1.6 var(--font-sans)}
h1,h2,h3,h4{line-height:1.23;letter-spacing:-.025em;margin-top:1.6em}h1{font-size:2.2em}h2{padding-top:1em;border-top:1px solid var(--border)}
p,li{max-width:86ch}a{color:#175d9c}code{font-size:.88em;overflow-wrap:anywhere}pre{white-space:pre-wrap;background:#f3f6f7;padding:13px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
td,th{padding:7px;text-align:right;border-bottom:1px solid var(--border);white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#eaf1f5}
tbody tr:nth-child(even){background:#f8fafb}.pilot{max-width:700px;margin:35px auto}
@media print{body{padding:0;font-size:11pt}table{font-size:8pt}td,th{padding:3px}.scroll{overflow:visible}tr,h2,h3,.pilot{break-inside:avoid}h2,h3,h4{break-after:avoid}*{print-color-adjust:exact}}
</style><body>"""
    html += render(intro) + chart_html + render(tables) + render(protocol) + "</body></html>"
    (HERE/"report.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    build()
