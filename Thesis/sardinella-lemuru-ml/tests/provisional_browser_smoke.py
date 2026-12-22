"""Offline Chrome check of real application HTML/CSS and DOM event handlers.

Run explicitly with Python. Only the backend polling bootstrap is disabled.
Fixtures exercise presentation, not grading accuracy.
"""
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "frontend"
BOOT = "initializeLanSecurity(); setInterval(getStatus, 900); setInterval(loadResultsDashboard, 2500);"
EXERCISE = r"""
window.addEventListener("load",async () => {
  const checks = {};
  try {
    const picker = document.getElementById("live-snapshot-fish");
    const pending = {track_id:1487, fish_label:"Fish #1487", fish_number:null, grade_state:"pending",
      live_track:true, counted:false, bbox:[45,100,150,310], analysis:{}};
    ViewerUI.syncLiveTracks([pending]);
    renderLatest({current_detection:pending});
    checks.noPrematureNumber = picker.options[0].textContent==="Analyzing" && !elements.resultFish.innerText.includes("1487");
    const completed = {...pending, grade_state:"finalized", counted:true, quality:"Ungraded", fish_number:1};
    ViewerUI.syncLiveTracks([completed]);
    renderLatest({latest_event:completed});
    checks.countInPlace = picker.value==="1487" && picker.options[0].textContent==="Fish #1" &&
      elements.resultFish.textContent==="Fish #1" && fishZoomDetailRows(completed)[0][1]==="Fish #1";
    const series = [];
    for (let n=1; n<=30; n++) {
      const item = {...completed,track_id:1486+n*27, fish_number:n};
      ViewerUI.syncLiveTracks([item]);
      series.push(item);
      if (picker.options[0].textContent!=="Fish #"+n || picker.value!==String(item.track_id)) throw Error("Number drift at "+n);
    }
    renderResultsDashboard(series,{source:"live",complete:true,scope:"numbering"});
    const names = [...elements.resultsGroups.querySelectorAll("tr[data-inspection-fish-id]")].map(row=>row.innerText);
    checks.thirty = names.length===30 && names.every(name=>!name.includes("1487")) &&
      names.some(name=>name.includes("Fish #30"));
    ViewerUI.syncLiveTracks([]);
    checks.noStaleSelection = picker.disabled && picker.textContent==="No fish detected";
    const grades = ["Class A","Class B","Class C","Rejected",null];
    checks.requestedWidth = window.innerWidth===Number(document.body.dataset.testWidth);
    const fish = grades.map((grade,i) => ({id:i+1,track_id:i+1,quality:"Ungraded",
      bbox:[i % 2 ? 820 : 10,10+Math.floor(i/2)*240,i%2?985:340,190+Math.floor(i/2)*240],
      analysis:{fish_id:i+1,final_grade:"Ungraded",provisional_grade:grade,provisional_score:grade ? .619 : null,
       verdict_reason_code:"UG_ANATOMY_UNCERTAIN",verdict_reason_text:"Head identity is uncertain.",
       reason_codes:["UG_ANATOMY_UNCERTAIN","UG_LOW_GRADE_SUPPORT"]}}));
    const latest = document.getElementById("latest-provisional");
    fish[1].analysis.decision_audit = {final_grade:"Ungraded",required_completeness:.5,
      required_regions:["Head","Body"],raw_region_support:{"Class B":.619},available_region_support:{"Class B":.59},
      gate:"head_identity_uncertain",regions:{Head:{state:"identity_uncertain",configured_weight:.25}}};
    fish[1].analysis.supporting_feature_fusion = {components:{color:{used_in_final_decision:false, applied_weight:0,
      exclusion_reason:"uncertain_anatomy",raw_measurements:{mean_value:.32},measurement_units:{mean_value:"fraction"}}}};
    renderLatest({current_detection:fish[1]});
    const decision = elements.latestFeatures.querySelector(".decision-audit");
    decision.open = true;
    decision.dispatchEvent(new Event("toggle"));
    checks.audit = ["50.00%","61.90%","59.00%","diagnostic only","uncertain anatomy","0.32 fraction"]
      .every(value=>decision.textContent.includes(value));
    checks.auditIdentity = !TambanProvisional.auditFor({...fish[1],track_id:42},"Ungraded");
    checks.latest = latest.innerText.includes("Class B") && elements.resultLabel.innerText==="Ungraded";
    renderLatest({current_detection:fish[4]});
    checks.auditCleared = !elements.latestFeatures.querySelector(".decision-audit");
    checks.missing = latest.textContent==="Provisional grade unavailable.";
    renderLatest({current_detection:{...fish[4],quality:"Class C",analysis:{final_grade:"Class C",grade_lock:{locked:true,grade:"Class C"}}}});
    checks.lock = latest.childElementCount===0 && elements.resultLabel.innerText==="Class C";
    renderResultsDashboard([fish[0]],{source:"live",complete:true,scope:"session-1"});
    const held = {...fish[0],analysis:{...fish[0].analysis,provisional_grade:"Class C",provisional_score:.04}};
    renderResultsDashboard([held],{source:"live",complete:true,scope:"session-1"});
    checks.liveUpdate = elements.resultsGroups.querySelector(".provisional-grade")?.textContent.includes("Class C · 4.00%");
    renderResultsDashboard([{...held,analysis:{final_grade:"Ungraded"}}],{source:"live",complete:true,scope:"session-2"});
    checks.sessionReset = elements.resultsGroups.querySelector(".provisional-grade")?.textContent==="Provisional grade unavailable.";
    renderHistoryRows(fish);
    checks.history = elements.historyBody.querySelectorAll(".provisional-grade").length===5;
    renderHistoryRows([{...fish[0],quality:"Class A",analysis:{grade_lock:{locked:true,grade:"Class A"}}}]);
    checks.historyLock = !elements.historyBody.querySelector(".provisional-grade");
    toggleUpload(true);
    resultsSource = "upload";
    const image = document.createElement("canvas");
    image.width = 1000; image.height = 700;
    elements.uploadImage.src = image.toDataURL();
    elements.uploadImage.classList.remove("hidden");
    elements.uploadVideo.classList.add("hidden");
    await elements.uploadImage.decode();
    renderResultsDashboard(fish,{source:"upload",complete:true,scope:"browser-smoke"});
    mountResultsDashboard(true);
    ViewerUI.syncAnalysis({fish});
    renderFishClickTargets("upload",fish);
    const labels = [...elements.uploadFishTargets.querySelectorAll(".provisional-overlay")];
    const table = elements.resultsGroups;
    const badges = [...table.querySelectorAll(".provisional-grade")];
    checks.table = badges.length===5 && grades.slice(0,4).every(g=>badges.some(b=>b.textContent.includes(g)));
    checks.colors = new Set(badges.map(el=>getComputedStyle(el).color)).size===5;
    checks.primary = [...table.querySelectorAll(".operator-grade-chip")].every(chip => chip.textContent==="Ungraded");
    checks.overlay = labels.length===5 && labels.every(el=>el.offsetWidth>0 && el.textContent.includes("Ungraded"));
    const stage = elements.uploadMediaStage.getBoundingClientRect();
    checks.inBounds = labels.every(el=>{const r=el.getBoundingClientRect();
      return r.left>=stage.left-1 && r.right<=stage.right+1 && r.bottom<=stage.bottom+1;});
    const boxes = labels.map(el=>el.getBoundingClientRect());
    checks.separated = boxes.every((a,i)=>boxes.slice(i+1).every(b=>a.right<=b.left+1 ||
      b.right<=a.left+1 || a.bottom<=b.top+1 || b.bottom<=a.top+1));
    const toggle = document.getElementById("media-grade-overlay");
    toggle.checked=false; toggle.dispatchEvent(new Event("input"));
    checks.hide = !elements.uploadFishTargets.querySelector(".provisional-overlay");
    toggle.checked=true;
    uploadFramePositions = [{track_id:2,bbox:fish[0].bbox},{track_id:1,bbox:fish[1].bbox}];
    renderFishClickTargets("upload",fish);
    const targets = [...elements.uploadFishTargets.children];
    const left = targets.find(el=>el.dataset.fishId==="2");
    checks.replay = targets.length===2 && left.textContent.includes("Class B") &&
      left.offsetLeft<targets.find(el=>el.dataset.fishId==="1").offsetLeft;
    uploadFramePositions = [];
    renderFishClickTargets("upload",fish);
    checks.clear = elements.uploadFishTargets.childElementCount===0;
    uploadFramePositions = null;
    table.querySelector(".result-details-link").click();
    await new Promise(resolve=>setTimeout(resolve,50));
    const details = table.querySelector(".result-expanded-row")?.textContent || "";
    checks.details = details.includes("Head identity is uncertain.") && details.includes("low grade support") && details.includes("61.90%");
    checks.viewport = document.documentElement.scrollWidth<=window.innerWidth+1;
  } catch(error) { checks.error=String(error.stack); }
  const result = document.createElement("pre");
  result.id="uitest-result";
  result.textContent=JSON.stringify(checks);
  window.parent.document.body.append(result);
});
"""


def main():
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    with tempfile.TemporaryDirectory(prefix="tamban-ui-", ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        assert BOOT in app
        (folder / "app.js").write_text(app.replace(BOOT, ""), encoding="utf-8")
        page = page.replace('/assets/app.js?', './app.js?').replace('/assets/', ROOT.as_uri()+'/')
        for width in (1366, 412):
            fixture, count = re.subn(r"<body(?=[\s>])", f'<body data-test-width="{width}"', page, count=1)
            assert count == 1, "Missing application body"
            fixture = fixture.replace("</body>", "<script>"+EXERCISE+"</script></body>")
            # Chrome may round outer window sizes or enforce a minimum width.
            # A same-origin frame gives the application the exact CSS viewport.
            wrapper = f'<!doctype html><body><iframe width="{width}" height="850" srcdoc="{html.escape(fixture)}"></iframe></body>'
            (folder / "index.html").write_text(wrapper, encoding="utf-8")
            run = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--disable-background-networking",
                "--no-first-run", "--user-data-dir="+str(folder / str(width)), "--window-size=1450,960",
                "--virtual-time-budget=2500", "--dump-dom", (folder / "index.html").as_uri()],
                capture_output=True, timeout=75, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            result = re.search(r'<pre id="uitest-result">(.*?)</pre>',run.stdout.decode("utf-8"),re.S)
            assert result, "Chrome did not finish the UI exercise"
            checks = json.loads(html.unescape(result[1]))
            print(width, checks, flush=True)
            assert checks and all(value is True for value in checks.values()), checks


if __name__ == "__main__":
    main()
