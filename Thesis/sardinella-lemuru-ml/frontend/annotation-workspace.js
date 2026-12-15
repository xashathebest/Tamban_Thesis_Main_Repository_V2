/* Image-first annotation workspace. AI proposals and human masks stay distinct. */
(() => {
  "use strict";
  const root=document.getElementById("annotation-root");
  if(!root)return;
  const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const shapes={
    smart:'<path d="M12 2v5m0 10v5M2 12h5m10 0h5m-7-9 2 3m-12 9 2 3M4 4l3 3m10 10 3 3"/><circle cx="12" cy="12" r="4"/>',
    select:'<path d="m5 3 13 9-6 1-3 6z"/>',pan:'<path d="M8 12V6a2 2 0 0 1 4 0v5-6a2 2 0 0 1 4 0v7-4a2 2 0 0 1 4 0v7c0 5-3 7-7 7-3 0-5-3-8-7a2 2 0 0 1 3-2l2 2"/>',
    polygon:'<path d="m5 5 14 2-3 13L3 16z"/><path d="M3 3h4v4H3zm14 2h4v4h-4zM14 18h4v4h-4zM1 14h4v4H1z"/>',
    brush:'<path d="m10 13 9-10 2 2-9 10zM10 13c-5-2-3 6-7 6 7 3 11-1 7-6z"/>',
    erase:'<path d="m3 14 10-11 8 7-10 11H9zM8 9l8 7"/>',
    split:'<path d="M3 4h7v16H3zm11 0h7v16h-7zM12 1v22" stroke-dasharray="3 2"/>',
    merge:'<path d="M3 5h7v14H3m18-14h-7v14h7M7 12h10m-7-3 3 3-3 3"/>',
    delete:'<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
    undo:'<path d="M8 5 3 10l5 5M3 10h11a6 6 0 0 1 0 12"/>',
    redo:'<path d="m16 5 5 5-5 5m5-5H10a6 6 0 0 0 0 12"/>',
    plus:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6M7 10h6m-3-3v6"/>',
    minus:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6M7 10h6"/>',
    fit:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6M7 7h10v10H7z"/>',
    original:'<path d="M5 8h2v9M12 8h2v9M9 11v1m0 3v1M3 3h18v18H3z"/>',
    import:'<path d="M3 7h7l2 2h9v12H3zM15 3v10m-3-3 3 3 3-3"/>',
    auto:'<path d="m4 20 13-13 3 3L7 23zM4 3v5M2 5h5m11-4v4m-2-2h4"/>',
    prev:'<path d="m15 5-7 7 7 7"/>',next:'<path d="m9 5 7 7-7 7"/>',
    fullscreen:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6"/>',
    more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    panel:'<path d="M3 4h18v16H3zM15 4v16"/>',browser:'<path d="M3 4h18v16H3zM3 9h18M8 9v11"/>',
    nav:'<path d="M3 5h18M3 12h18M3 19h18"/>',close:'<path d="m6 6 12 12M6 18 18 6"/>'
  };
  const icon=name=>'<svg viewBox="0 0 24 24" aria-hidden="true">'+shapes[name]+'</svg>';
  const button=(id,name,title)=>'<button type="button" class="an-icon" id="an-'+id+'" title="'+title+'" aria-label="'+title+'">'+icon(name)+'</button>';
  root.innerHTML=`
    <header class="an-topbar">
      <details class="an-menu an-workspaces" id="an-nav">
        <summary class="an-text-button" aria-label="Other workspaces" title="Other workspaces">${icon("nav")}<span class="an-label">Workspaces</span></summary>
        <nav class="an-dropdown" aria-label="Other workspaces">
          <a href="/">Live Inspection</a>
          <a href="/annotations">Dataset Annotation</a>
          <a href="/annotations?dataset=tamban-corrected-20261201">Latest graded dataset</a>
          <a href="/annotations?dataset=fish-defect-detection-v5">Latest detection dataset</a>
          <a href="/capture">Camera Capture</a>
        </nav>
      </details>
      ${button("browser","browser","Image browser")}
      <select id="an-dataset" title="Research pilot dataset" aria-label="Research pilot dataset"><option value="raw">Earlier camera collection</option><option value="baseline" selected>Legacy cleaned pilot baseline</option><option value="all">All research workspace images</option></select>
      <button type="button" class="an-text-button" id="an-import" title="Import images">${icon("import")}<span class="an-label">Import</span></button>
      <button type="button" class="an-text-button an-primary" id="an-process" title="Auto annotate selected pilot images · limit 50">${icon("auto")}<span class="an-label">Auto Annotate</span></button>
      <span class="an-separator"></span>${button("prev","prev","Previous image · J")}<span class="an-index" id="an-index">0 / 0</span>${button("next","next","Next image · K")}
      <span class="an-filename" id="an-filename">Research Annotation</span>
      <span class="an-models" id="an-models"><b title="Checking local model availability">Models…</b></span>
      ${button("fullscreen","fullscreen","Full screen")}${button("panel","panel","Toggle annotation properties")}
      <details class="an-menu" id="an-menu"><summary class="an-icon" title="More options" aria-label="More options">${icon("more")}</summary>
        <div class="an-dropdown">
          <button data-action="folder">Import folder</button>
          <button data-action="current-json">Export current image JSON</button>
          <button data-action="verified-json">Export verified dataset JSON</button>
          <button data-action="coco">Export COCO segmentation JSON</button>
          <button data-action="import-json">Import annotation JSON</button>
          <button data-action="backup">Complete annotation backup</button>
          <button data-action="management">Dataset management / learning</button>
          <button data-action="cancel-job">Cancel queued inference</button>
          <button data-action="regenerate">Regenerate uncorrected AI proposals</button>
          <button data-action="rescan">Rescan NEW DATASET / baseline</button>
          <button data-action="export">Export verified YOLO segmentation</button>
          <button data-action="detection-export">Export verified detection boxes</button>
          <button data-action="pilot">Download accuracy pilot report</button>
          <button data-action="models">Model configuration</button>
          <button data-action="reviewer">Reviewer settings</button>
          <button data-action="dataset">Dataset settings</button>
          <button data-action="preferences">Annotation preferences / shortcuts</button>
        </div>
      </details>
    </header>
    <div class="an-body">
      <nav class="an-tools" aria-label="Annotation tools">
        ${button("select","select","Select / edit polygon points · V")}${button("pan","pan","Pan · H or Space + drag")}
        ${button("smart","smart","Smart Segmentation · S · Alt click for negative prompt")}
        ${button("polygon","polygon","Polygon · P · Enter or double-click to finish")}${button("brush","brush","Brush · B")}
        ${button("erase","erase","Eraser · E")}${button("split","split","Split selected mask · draw across mask")}
        ${button("merge","merge","Merge masks · click a mask of the same class and fish owner")}${button("delete","delete","Reject selected annotation · Delete")}
        <hr>${button("undo","undo","Undo · Ctrl+Z")}${button("redo","redo","Redo · Ctrl+Shift+Z")}
        <hr>${button("zoom-in","plus","Zoom in")}${button("zoom-out","minus","Zoom out")}${button("fit","fit","Fit image · F")}${button("original","original","Original image resolution · 1:1")}
      </nav>
      <section class="an-stage" id="an-stage" aria-label="Image annotation canvas">
        <canvas id="an-canvas" tabindex="0" aria-label="Mask editor. P to draw a polygon, Enter to finish, V to move vertices, Space drag to pan."></canvas>
        <div class="an-context hidden" id="an-context">
          <label>Draw / prompt for <select id="an-target"><option value="selected">Selected annotation</option><option value="Fish">New parent fish (whole fish)</option>${["Grade_A","Grade_B","Grade_C","Rejected"].map(g=>'<optgroup label="'+g+'">'+["Head","Body","Tail"].map(p=>'<option value="'+g+'_'+p+'">'+g+'_'+p+'</option>').join("")+'</optgroup>').join("")}</select></label>
          <label id="an-radius-label" hidden>Size <input id="an-radius" type="range" min="1" max="80" value="12" title="Brush radius in original image pixels"></label>
          <span id="an-tool-hint"></span>
          <button id="an-accept-candidate" class="an-text-button hidden" type="button">Accept mask</button><button id="an-discard-candidate" class="an-text-button hidden" type="button">Discard</button>
        </div>
        <div class="an-empty" id="an-empty"><strong>Your images, ready for review</strong><span>Import images or a folder to start annotating.</span><button type="button" class="an-text-button" id="an-empty-import">Import images</button></div>
        <div class="an-error hidden" id="an-error" role="alert"><span id="an-error-text"></span><button type="button" class="an-text-button" id="an-retry">Retry</button>${button("dismiss","close","Dismiss message")}</div>
      </section>
      <aside class="an-properties" aria-label="Annotation properties">
        <div class="an-panel-heading"><button class="an-text-button" id="an-view-fish">Fish</button><button class="an-text-button" id="an-view-classes">Classes</button>${button("close-panel","close","Collapse properties panel")}</div>
        <div class="an-tree" id="an-rows"></div>
        <div class="an-editor" id="an-editor"><p class="an-muted">Select a mask to edit its properties.</p></div>
        <div class="an-footer-actions"><div class="an-issues" id="an-issues"></div></div>
      </aside>
      <aside class="an-browser hidden" id="an-image-browser" aria-label="Image browser">
        <div class="an-panel-heading">Images${button("close-browser","close","Close image browser")}</div>
        <div class="an-browser-head"><input type="search" id="an-search" placeholder="Search images" aria-label="Search images"><select id="an-filter" aria-label="Annotation status filter"><option value="">All images</option><option>Not Annotated</option><option>AI Annotated</option><option>In Progress</option><option>Failed</option><option>Needs Review</option><option>Human Verified</option></select><span id="an-counts"></span></div>
        <div class="an-browser-list" id="an-images"></div>
        <div class="an-browser-foot"><button class="an-text-button" id="an-browser-prev">Previous</button><small id="an-browser-page"></small><button class="an-text-button" id="an-browser-next">Next</button></div>
      </aside>
    </div>
    <footer class="an-bottom"><span id="an-progress" role="status" aria-live="polite">Ready · local storage · 50-image AI pilot</span><span id="an-save-state">Drafts autosave</span><span id="an-zoom">100%</span><button class="an-text-button" id="an-save" title="Ctrl+S">Save Draft</button><button class="an-text-button an-primary" id="an-verify-image" title="Ctrl+Enter">Verify &amp; Next</button></footer>
    <input id="an-files" type="file" accept="image/jpeg,image/png,image/webp,image/bmp" multiple hidden>
    <input id="an-folder" type="file" accept="image/jpeg,image/png,image/webp,image/bmp" webkitdirectory multiple hidden>
    <input id="an-json-file" type="file" accept="application/json,.json" hidden>
    <dialog id="an-settings"><form id="an-settings-form"><h2 id="an-settings-title"></h2><div id="an-settings-body"></div><div class="an-dialog-actions"><button type="button" class="an-text-button" id="an-settings-cancel">Cancel</button><button class="an-text-button an-primary" type="submit">Apply</button></div></form></dialog>
    <dialog id="an-confirm"><h2 id="an-confirm-title"></h2><p id="an-confirm-copy"></p><div class="an-dialog-actions"><button class="an-text-button" id="an-confirm-cancel">Cancel</button><button class="an-text-button an-primary" id="an-confirm-ok">Confirm</button></div></dialog>`;
  const $=id=>document.getElementById("an-"+id);
  const clone=value=>structuredClone(value);
  const datasetPreference="tamban.annotation.maskDataset";
  let active=false,images=[],doc=null,selected=null,dirty=false,saving=false,working=false,loading=false;
  let generation=0,autosaveTimer=null,jobTimer=null,browserPage=0,capabilities=null,settingsMode="",afterReviewer=null,confirmResolve=null;
  let reviewer=sessionStorage.getItem("tamban.annotation.reviewer")||"",history=[],future=[],tool="select",lastJob="idle";
  let openedGeneration=0,refreshing=false;
  let serverDoc=null;
  let saveFlight=null;
  let verifying=false;
  let openedAt=performance.now();
  let allImages=[],classView=false,managementData=null,candidate=null,prompts=[],candidateTarget=null;
  const hiddenMasks=new Set();
  const classNames=["Grade_A_Body","Grade_A_Head","Grade_A_Tail","Grade_B_Body","Grade_B_Head","Grade_B_Tail","Grade_C_Body","Grade_C_Head","Grade_C_Tail","Rejected_Body","Rejected_Head","Rejected_Tail"];
  const classColors=["#30a277","#5dc887","#b0d862","#398fce","#8d9dec","#67c5df","#dc9e31","#efc063","#ee834d","#c95169","#df75b8","#9d76cf"];
  const combined=row=>row.part?((row.grade==="Rejected"?"Rejected":"Grade_"+row.grade.at(-1))+"_"+row.part):"Fish";
  let drawingClass=sessionStorage.getItem("tamban.annotation.drawClass")||"Grade_A_Head";
  const checked=new Set();
  const status=text=>{$("progress").textContent=text;};
  const current=()=>doc&&[...doc.fish,...doc.parts].find(r=>r.id===selected);
  const short=id=>{const i=doc?.fish.findIndex(f=>f.id===id)??-1;return i>=0?"Fish #"+(i+1):"Unassigned";};
  const isFish=row=>doc.fish.includes(row);
  const rowName=row=>isFish(row)?short(row.id)+(row.effective_whole_fish_grade&&row.effective_whole_fish_grade!=="Ungraded"?" · "+row.effective_whole_fish_grade:row.proposed_grade?" · proposed "+row.proposed_grade:""):combined(row);
  const busy=()=>saving||working||loading;
  const engine=new window.AnnotationCanvas($("canvas"),$("stage"),{
    selected:current,busy,radius:()=>Number($("radius").value),
    color:row=>isFish(row)?"#67a9f2":classColors[classNames.indexOf(combined(row))]||"#aaa",
    visible:row=>!hiddenMasks.has(row.id),
    prompt:(point,label)=>guarded(()=>smart(point,label)),
    zoom:value=>{$("zoom").textContent=value+"%";},
    select:id=>select(id),polygon:value=>guarded(()=>polygon(value)),
    geometry:value=>guarded(()=>updateMask(value)),
    stroke:(operation,points)=>guarded(()=>stroke(operation,points)),
    merge:row=>guarded(()=>merge(row))
  });
  function showError(message) {$("error-text").textContent=message;$("error").classList.remove("hidden");}
  const guarded=fn=>Promise.resolve().then(fn).catch(e=>showError(e.message||String(e)));
  let csrfToken = null;
  async function initializeSecurity() {
    const modeResponse = await fetch("/api/auth/mode", {cache: "no-store"});
    if (!modeResponse.ok) throw new Error("Security profile unavailable.");
    const mode = await modeResponse.json();
    if (!mode.lan_security) return;
    const session = await fetch("/api/auth/session", {cache: "no-store"});
    if (!session.ok) throw new Error("Sign in from Live Inspection before opening Research Annotation.");
    csrfToken = (await session.json()).csrf_token;
  }
  async function api(path,options={}) {
    const headers = new Headers(options.headers);
    const method = (options.method || "GET").toUpperCase();
    if (csrfToken && !["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRF-Token", csrfToken);
    const response=await fetch("/api/annotation-datasets"+path,{cache:"no-store",...options,headers});
    if(!response.ok){
      const data=await response.json().catch(()=>({}));
      if(response.status===404 && (data.detail==="Not Found"||!data.detail)) throw new Error("The running API does not include this annotation route. Restart the local API using run_dashboard.ps1, refresh this page, then Retry. Your saved images are not missing.");
      if(response.status===404)throw new Error("This annotation image is no longer available. Refresh the image browser. "+(data.detail||""));
      if(response.status===409)throw new Error("A newer revision exists. Your edits are retained in browser recovery. Reload the image before saving.");
      throw new Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||"Request failed: "+response.status));
    }
    return response;
  }
  function mutable() {return !busy()&&Boolean(doc);}
  function bbox(seg) {const pts=seg.polygons.flat();return [Math.min(...pts.map(p=>p[0])),Math.min(...pts.map(p=>p[1])),Math.max(...pts.map(p=>p[0])),Math.max(...pts.map(p=>p[1]))];}
  function recovery() {
    if(!doc)return;
    try {localStorage.setItem("tamban.annotation.recovery",JSON.stringify({id:doc.id,revision:doc.revision,document:{...doc,ai_original:undefined}}));}
    catch {status("Browser recovery is full. Save this draft to local dataset storage.");}
  }
  function changed() {
    delete doc.connectivity;
    dirty=true;generation++;doc.status="Needs Review";$("save-state").textContent="Unsaved draft";recovery();
    clearTimeout(autosaveTimer);
    autosaveTimer=setTimeout(()=>{if(active&&dirty&&!busy()&&reviewer&&!engine.points.length)guarded(()=>save(false,true));},1800);
  }
  function mutate(fn) {
    if(!mutable())return;
    history.push(clone(doc));if(history.length>35)history.shift();future=[];fn();changed();render();
  }
  function correct(row) {row.status="Human Corrected";row.rejected=false;}
  function updateMask(value) {const row=current();if(!row)return;mutate(()=>{row.segmentation=clone(value);row.bbox=bbox(value);correct(row);});}
  function select(id) {if(busy())return;if(selected!==id)discardCandidate();selected=id;$("target").value=id?"selected":drawingClass;render();if(id)root.classList.remove("an-panel-hidden");}
  function setTool(value) {
    tool=value;engine.setTool(value);
    for(const name of ["select","pan","smart","polygon","brush","erase","split","merge"])$(name).setAttribute("aria-pressed",String(value===name));
    $("context").classList.toggle("hidden",!["smart","polygon","brush","erase","split","merge"].includes(value));
    $("radius-label").hidden=!["brush","erase"].includes(value);
    $("tool-hint").textContent=value==="smart"?"Click positive · Alt click negative · preview before accepting":value==="polygon"?"Enter to finish · Esc to cancel":value==="merge"?"Click the second mask":value==="split"?"Stroke across the selected mask":"";
  }
  function newRow(kind,seg) {
    const owner=isFish(current()||{})?current()?.id:current()?.fish_id;
    const row={id:crypto.randomUUID().replaceAll("-",""),bbox:bbox(seg),segmentation:clone(seg),source:"manual",confidence:null,status:"Human Corrected",rejected:false};
    if(kind==="Fish"){row.missing={};doc.fish.push(row);}
    else {Object.assign(row,{part:kind,grade:drawingClass.startsWith("Rejected")?"Rejected":"Class "+drawingClass.split("_")[1],fish_id:owner||null,association_status:owner?"Human Assigned":"UNASSIGNED"});doc.parts.push(row);}
    selected=row.id;$("target").value="selected";return row;
  }
  function polygon(value) {const target=$("target").value;if(target==="selected"&&current())updateMask(value);else mutate(()=>{if(target==="Fish"||target==="selected")newRow("Fish",value);else{const row=newRow(target.split("_").at(-1),value);setClass(row,target);}});}
  async function geometry(operation,points=[],other=null) {
    const row=current();if(!row)throw new Error("Select the annotation to edit first.");
    working=true;status("Updating mask…");
    try {return (await (await api("/images/"+doc.id+"/geometry",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({operation,points,segmentation:row.segmentation||null,radius:Number($("radius").value),other})})).json()).segmentation;}
    finally {working=false;status("Ready · local mask editing");}
  }
  async function stroke(operation,points) {
    if(!current())throw new Error("Select a proposal in the properties panel, or draw a polygon first.");
    const seg=await geometry(operation,points);
    if(operation==="split") {
      if(seg.polygons.length<2)throw new Error("The stroke did not separate this mask. Draw across both boundaries.");
      if(seg.holes?.length)throw new Error("Resolve mask holes before splitting into annotations.");
      const original=current();
      mutate(()=>{original.segmentation={polygons:[seg.polygons[0]],holes:[]};original.bbox=bbox(original.segmentation);correct(original);
        for(const ring of seg.polygons.slice(1)){const next=clone(original);next.id=crypto.randomUUID().replaceAll("-","");next.segmentation={polygons:[ring],holes:[]};next.bbox=bbox(next.segmentation);(isFish(original)?doc.fish:doc.parts).push(next);}
      });
    } else updateMask(seg);
  }
  async function merge(other) {
    const row=current();
    if(!row||!other||row.id===other.id)return;
    if(isFish(row)||isFish(other)||row.part!==other.part||row.grade!==other.grade||row.fish_id!==other.fish_id)throw new Error("Merge requires two anatomical masks with the same fish owner, region and grade.");
    const value=await geometry("merge",[],other.segmentation);
    mutate(()=>{row.segmentation=value;row.bbox=bbox(value);correct(row);other.rejected=true;other.status="Human Corrected";});
    setTool("select");
  }
  function render() {
    renderTree();renderEditor();engine.update(doc);
    const row=current(),seg=Boolean(row?.segmentation);
    $("delete").disabled=!row;$("brush").disabled=!row;$("erase").disabled=!seg;
    $("split").hidden=!seg;$("merge").hidden=!seg||!row||isFish(row);
    $("undo").disabled=!history.length;$("redo").disabled=!future.length;
    $("empty").classList.toggle("hidden",Boolean(doc));
    $("index").textContent=doc?(images.findIndex(i=>i.id===doc.id)+1)+" / "+images.length:"0 / "+images.length;
    $("filename").textContent=doc?.filename||"Research Annotation";
    $("filename").title=doc?.filename||"";
    $("prev").disabled=!doc||images.findIndex(i=>i.id===doc.id)<=0;
    $("next").disabled=!doc||images.findIndex(i=>i.id===doc.id)>=images.length-1;
    $("save").disabled=!doc||working||loading;$("verify-image").disabled=!doc||working||loading;
  }
  function rowButton(row,part=false) {
    const state=row.rejected?"Rejected proposal":row.status;
    return '<div class="an-annotation-line"><input type="checkbox" data-visible="'+esc(row.id)+'" aria-label="Show '+esc(rowName(row))+'" '+(!hiddenMasks.has(row.id)?"checked":"")+'><button type="button" data-row="'+esc(row.id)+'" class="'+(part?"an-part-row":"")+'" aria-current="'+(selected===row.id)+'">'+esc(rowName(row))+'<br><small>'+esc(state)+(row.boundary_warning?" · refine boundary":row.segmentation?" · mask":" · localization")+'</small></button></div>';
  }
  function renderTree() {
    if(!doc){$("rows").innerHTML="";return;}
    if(classView){$("rows").innerHTML='<input id="an-palette-search" type="search" aria-label="Search annotation classes" placeholder="Search classes"><div id="an-palette-list"></div>';renderPalette("");return;}
    const openIds=new Set([...$("rows").querySelectorAll("details[open]")].map(d=>d.dataset.fish));
    $("rows").innerHTML=doc.fish.map(f=>'<details data-fish="'+esc(f.id)+'" '+(openIds.has(f.id)||selected===f.id||doc.parts.some(p=>p.id===selected&&p.fish_id===f.id)?"open":"")+'><summary>'+esc(short(f.id))+' <small>'+esc(f.rejected?"Rejected proposal":f.status)+' · '+esc(doc.connectivity?.fish.find(c=>c.fish_id===f.id)?.status||"Attachment unchecked")+'</small></summary>'+rowButton(f)+doc.parts.filter(p=>p.fish_id===f.id).map(p=>rowButton(p,true)).join("")+'</details>').join("")+
      (doc.parts.some(p=>!doc.fish.some(f=>f.id===p.fish_id))?'<details open><summary>Unassigned · needs owner</summary>'+doc.parts.filter(p=>!doc.fish.some(f=>f.id===p.fish_id)).map(p=>rowButton(p,true)).join("")+'</details>':"");
  }
  function renderEditor() {
    const row=current();
    if(!row){$("editor").innerHTML='<p class="an-muted">Select a mask or proposal to edit, or draw a missing whole-fish parent.</p><button type="button" class="an-text-button" id="an-add-fish">Draw missing parent fish</button>';return;}
    const fish=isFish(row);
    $("editor").innerHTML='<strong>'+esc(rowName(row))+'</strong><p class="an-muted">'+esc(row.status)+(row.confidence==null?"":" · confidence "+row.confidence.toFixed(3))+'</p>'+
      (!row.segmentation?'<p class="an-muted">'+(fish?'Whole-fish anchor. Part-mask attachment is checked inside this fish before verification.':'Detector proposal only. Trace its visible boundary with Polygon or Brush.')+'</p>':"")+
      (fish?'<label>Human whole-fish grade<select id="an-whole-grade">'+["Ungraded","Class A","Class B","Class C","Rejected"].map(v=>'<option '+((row.whole_fish_grade||"Ungraded")===v?"selected":"")+'>'+v+'</option>').join("")+'</select></label><label>Whole-fish rejection assessment<select id="an-assessment">'+["Not assessed","Needs review","Human: no whole-fish rejection","Human: reject whole fish"].map(v=>'<option '+(row.rejection_assessment===v?"selected":"")+'>'+esc(v)+'</option>').join("")+'</select></label><small class="an-muted">Independent human assessment; no absence is inferred from a missed detection.</small>'+
        ["Head","Body","Tail"].map(p=>'<label><input type="checkbox" data-missing="'+p+'" '+(row.missing?.[p]?"checked":"")+'> Genuinely missing '+p+(p==="Tail"?" (optional)":"")+'</label>'+(row.missing?.[p]?'<input data-reason="'+p+'" aria-label="Reason for absent '+p+'" value="'+esc(row.missing[p].reason||"")+'" placeholder="Visual evidence / reason">':"")).join(""):
        '<label>Fish owner<select id="an-owner"><option value="">Unassigned / ambiguous</option>'+doc.fish.filter(f=>!f.rejected).map(f=>'<option value="'+esc(f.id)+'" '+(row.fish_id===f.id?"selected":"")+'>'+esc(short(f.id))+'</option>').join("")+'</select></label>'+
        '<label>Annotation class<input id="an-class-search" type="search" placeholder="Search all 12 classes" aria-label="Search classes"><select id="an-class">'+classOptions("",combined(row))+'</select></label><details><summary>Anatomy and grade separately</summary><label>Anatomy<select id="an-part">'+["Head","Body","Tail"].map(p=>'<option '+(row.part===p?"selected":"")+'>'+p+'</option>').join("")+'</select></label>'+
        '<label>Quality grade<select id="an-grade">'+["Class A","Class B","Class C","Rejected"].map(g=>'<option '+(row.grade===g?"selected":"")+'>'+g+'</option>').join("")+'</select></label>'+
        '</details><small class="an-muted">Ownership: '+esc(row.association_status||"Unassigned")+'</small>')+
      '<p><button class="an-text-button" id="an-refine">AI refine selected mask</button></p>'+
      '<p><button class="an-text-button" id="an-confirm-row">Confirm reviewed annotation</button></p>'+
      (fish&&!row.segmentation&&(doc.masks||[]).some(m=>m.fish_id===row.id&&m.contours?.length)?'<button class="an-text-button" id="an-adopt">Use MobileSAM guidance as editable candidate</button>':"")+
      '<details><summary>Advanced details</summary><pre>'+esc(JSON.stringify({annotation_id:row.id,source:row.source,box:row.bbox,association:row.association_evidence,model_provenance:doc.provenance},null,2))+'</pre></details>';
  }
  function classOptions(query,selectedClass){
    const q=query.toLowerCase(),recent=JSON.parse(sessionStorage.getItem("tamban.annotation.recentClasses")||"[]");
    const option=name=>'<option value="'+name+'" '+(name===selectedClass?"selected":"")+'>'+name+' ('+(doc?.parts.filter(p=>!p.rejected&&combined(p)===name).length||0)+')</option>';
    return (recent.length?'<optgroup label="Recent">'+recent.filter(n=>n.toLowerCase().includes(q)).map(option).join("")+'</optgroup>':"")+["Grade_A_","Grade_B_","Grade_C_","Rejected_"].map(prefix=>'<optgroup label="'+prefix.replaceAll("_"," ")+'">'+classNames.filter(n=>n.startsWith(prefix)&&n.toLowerCase().includes(q)).map(option).join("")+'</optgroup>').join("");
  }
  function setClass(row,name){
    if(!classNames.includes(name))throw new Error("Unknown anatomical quality class");
    row.part=name.split("_").at(-1);row.grade=name.startsWith("Rejected")?"Rejected":"Class "+name.split("_")[1];
    drawingClass=name;sessionStorage.setItem("tamban.annotation.drawClass",name);
    let recent=JSON.parse(sessionStorage.getItem("tamban.annotation.recentClasses")||"[]");recent=[name,...recent.filter(n=>n!==name)].slice(0,6);sessionStorage.setItem("tamban.annotation.recentClasses",JSON.stringify(recent));
    correct(row);
  }
  function renderPalette(query){
    const target=$("palette-list");if(!target)return;
    target.innerHTML=classNames.filter(n=>n.toLowerCase().includes(query.toLowerCase())).map(n=>'<button type="button" data-class="'+n+'"><i style="display:inline-block;width:9px;height:9px;background:'+classColors[classNames.indexOf(n)]+';margin-right:6px"></i>'+n+' <small>'+(doc?.parts.filter(p=>!p.rejected&&combined(p)===n).length||0)+'</small></button>').join("");
  }
  async function smart(point,label=1,refine=false){
    if(!doc||busy())return;
    const backend=capabilities?.assistant_backend||"sam3";
    const available=backend==="sam3"?capabilities?.sam3?.available:capabilities?.mobilesam?.available;
    if(!available){settings("models");throw new Error("The selected assistant is unavailable. SAM 3 needs approved checkpoint access. MobileSAM is a separate optional experimental assistant.");}
    const row=current(),target=$("target").value;
    if(classNames.includes(target))drawingClass=target;
    if(!candidate)prompts=[];
    if(point)prompts.push({point,label});
    candidateTarget=target==="selected"?row?.id||null:null;
    const bboxPrompt=row&&target==="selected"?row.bbox:null;
    if(refine&&!bboxPrompt)throw new Error("Select a mask or a localization proposal to refine.");
    working=true;status("Generating "+backend+" mask preview…");
    try{
      candidate=await(await api("/images/"+doc.id+"/assist",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({backend,bbox:bboxPrompt,points:prompts.map(p=>p.point),labels:prompts.map(p=>p.label)})})).json();
      engine.candidate=candidate.segmentation;engine.draw();$("accept-candidate").classList.remove("hidden");$("discard-candidate").classList.remove("hidden");$("context").classList.remove("hidden");
      status(backend+" preview · accept or discard · class comes from your selection / anatomical model");
    }finally{working=false;}
  }
  function discardCandidate(){candidate=null;prompts=[];engine.candidate=null;engine.draw();$("accept-candidate").classList.add("hidden");$("discard-candidate").classList.add("hidden");}
  function acceptCandidate(){
    if(!candidate||!mutable())return;const preview=candidate;
    mutate(()=>{let row=[...doc.fish,...doc.parts].find(r=>r.id===candidateTarget);if(row){row.segmentation=clone(preview.segmentation);row.bbox=bbox(row.segmentation);correct(row);}else{const target=$("target").value;row=newRow(target==="Fish"?"Fish":drawingClass.split("_").at(-1),preview.segmentation);if(!isFish(row))setClass(row,drawingClass);}row.assistant_cache_key=preview.cache_key;});
    discardCandidate();
  }
  async function autoAnnotate(ids,regenerate=false){
    if(!ids.length)throw new Error("Select an image first");
    await api("/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({image_ids:ids,mobilesam:sessionStorage.getItem("tamban.annotation.sam")==="true",regenerate})});
    lastJob="running";await poll();
  }
  function filtered() {const search=$("search").value.toLowerCase(),filter=$("filter").value;return images.filter(i=>(i.filename+" "+(i.source_relative_path||"")).toLowerCase().includes(search)&&(!filter||i.status===filter||i.queue_state===filter));}
  function renderBrowser() {
    const list=filtered(),pages=Math.max(1,Math.ceil(list.length/40));browserPage=Math.min(browserPage,pages-1);
    $("counts").textContent=images.filter(i=>i.status==="Human Verified").length+" / "+images.length+" verified · "+checked.size+" selected";
    $("images").innerHTML=list.slice(browserPage*40,browserPage*40+40).map(i=>'<div class="an-image-row"><input type="checkbox" data-check="'+i.id+'" aria-label="Select '+esc(i.filename)+' for AI pilot" '+(checked.has(i.id)?"checked":"")+'><button type="button" data-image="'+i.id+'" aria-current="'+(doc?.id===i.id)+'"><img loading="lazy" src="/api/annotation-datasets/images/'+i.id+'/thumbnail" alt=""><span>'+esc(i.filename)+'<br>'+esc(i.status)+'</span></button></div>').join("");
    $("browser-page").textContent=(browserPage+1)+" / "+pages;
  }
  function chooseDataset(){const value=$("dataset").value;images=allImages.filter(i=>value==="all"||(value==="baseline"?Boolean(i.baseline_source):i.dataset===value));renderBrowser();render();}
  async function refresh() {if(refreshing)return;refreshing=true;try{const data=await(await api("")).json();allImages=data.images;if(data.discovery?.status==="running")status("Registering local images… "+(data.discovery.scanned||0)+" scanned");if(!allImages.some(i=>i.baseline_source)&&$("dataset").value==="baseline")$("dataset").value="all";chooseDataset();}finally{refreshing=false;}}
  async function canLeave() {
    if(saveFlight)await saveFlight;
    if(busy())return false;
    if(engine.points.length){showError("Finish the polygon with Enter, or cancel it with Escape.");return false;}
    if(dirty&&reviewer)return await save(false);
    return !dirty||await confirm("Unsaved draft","This draft is retained in browser recovery. Leave without syncing it to the local dataset?");
  }
  async function open(id,allowAuto=true) {
    if(!await canLeave())return;
    loading=true;status("Loading image…");const token=++openedGeneration;
    try {
      const next=await(await api("/images/"+id)).json(), image=new Image();
      image.src="/api/annotation-datasets/images/"+id+"/original";await image.decode();
      if(token!==openedGeneration)return;
      delete next.flagged;
      doc=next;serverDoc=clone(next);selected=null;dirty=false;history=[];future=[];$("issues").innerHTML="";
      try {const saved=JSON.parse(localStorage.getItem("tamban.annotation.recovery")||"null");
        if(saved?.id===id&&saved.revision===next.revision&&await confirm("Recover draft?","Restore unsaved mask edits from this browser?")){
          doc={...next,...saved.document,ai_original:next.ai_original};dirty=true;generation++;
        }
      } catch {}
      engine.setImage(doc,image);$("target").value="Fish";
      candidate=null;prompts=[];engine.candidate=null;hiddenMasks.clear();localStorage.setItem("tamban.annotation.lastImage",doc.id);
      $("save-state").textContent=dirty?"Recovered unsaved draft":"Saved locally";render();renderBrowser();
      status(doc.width+" × "+doc.height+" · original image coordinates");
      openedAt=performance.now();
    } finally {loading=false;render();}
    if(doc.inference_error)showError(doc.inference_error);
    else if(doc.inference_warning)showError(doc.inference_warning);
    if(allowAuto&&capabilities?.auto_on_open&&capabilities.model1?.available&&(capabilities.annotation_model||capabilities.model2)?.available&&doc.status!=="Human Verified"&&((doc.baseline_source&&!doc.fish.length)||(!doc.human_edited&&(!doc.ai_original&&!doc.parts.length||doc.ai_original&&doc.parts.some(p=>!p.rejected&&!p.segmentation)))))await autoAnnotate([doc.id]);
  }
  async function navigate(delta) {if(!doc||!images.length)return;const index=images.findIndex(i=>i.id===doc.id);await open(images[Math.max(0,Math.min(images.length-1,index+delta))].id);}
  function issues() {
    if(!doc)return ["No image selected"];
    const errors=[],acceptedFish=doc.fish.filter(f=>!f.rejected),parts=doc.parts.filter(p=>!p.rejected),seen=new Set();
    if(!acceptedFish.length&&!doc.verified_negative)errors.push("Image: explicitly verify a negative image or add the missed fish");
    if(acceptedFish.length&&doc.verified_negative)errors.push("Image: negative declaration conflicts with present fish");
    for(const part of parts){
      const name=part.id+": "+short(part.fish_id)+" "+part.part;
      if(!acceptedFish.some(f=>f.id===part.fish_id))errors.push(name+" needs a valid fish owner");
      if(!part.segmentation)errors.push(name+" needs a manually reviewed anatomical mask");
      const key=part.fish_id+"|"+part.part;if(seen.has(key))errors.push(name+" duplicates a region; correct its class or merge");seen.add(key);
    }
    for(const fish of acceptedFish)for(const region of ["Head","Body"]){
      const present=parts.some(p=>p.fish_id===fish.id&&p.part===region),missing=fish.missing?.[region];
      if(!present&&!missing?.reason?.trim())errors.push(fish.id+": "+short(fish.id)+" needs "+region+" or a genuine-absence reason");
      if(present&&missing)errors.push(fish.id+": "+short(fish.id)+" "+region+" is both present and marked missing");
    }
    return errors;
  }
  function showIssues(errors) {
    $("issues").innerHTML=errors.map(message=>{const id=[...doc.fish,...doc.parts].find(r=>message.includes(r.id))?.id||"";return '<button type="button" data-issue="'+esc(id)+'">'+esc(message.replace(id+": ",""))+'</button>';}).join("");
    if(errors.length)root.classList.remove("an-panel-hidden");
  }
  async function save(verify=false,automatic=false) {
    if(saveFlight){await saveFlight;if(!verify)return !dirty;}
    saveFlight=performSave(verify,automatic);
    try{return await saveFlight;}finally{saveFlight=null;}
  }
  async function performSave(verify=false,automatic=false) {
    if(!doc||saving||working)return false;
    if(!reviewer){if(!automatic)settings("reviewer",()=>save(verify));else recovery();return false;}
    if(engine.points.length){if(!automatic)showError("Finish or cancel the polygon before saving.");return false;}
    saving=true;clearTimeout(autosaveTimer);const version=generation;
    $("save-state").textContent="Saving…";$("editor").inert=true;
    try {
      const payload={...doc,ai_original:undefined,source_provenance:undefined,reviewer,verify_image:verify,verify_segmentation:verify,verification_format:"coco",annotation_timing:{view_seconds:Math.max(doc.annotation_timing?.view_seconds||0,serverDoc?.annotation_timing?.view_seconds||0)+(performance.now()-openedAt)/1000,assisted:Boolean(doc.ai_original||doc.parts.some(p=>p.assistant_cache_key)),scope:"elapsed time while image open; may include idle time"}};
      const saved=await(await api("/images/"+doc.id,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})).json();
      serverDoc=clone(saved);
      openedAt=performance.now();
      if(version===generation){doc=saved;dirty=false;try{localStorage.removeItem("tamban.annotation.recovery");}catch{}}
      else {doc.revision=saved.revision;recovery();}
      $("save-state").textContent=dirty?"Unsaved draft":verify?"Verified locally":"Draft saved";
      render();await refresh();return true;
    } catch(e) {recovery();$("save-state").textContent="Save failed · browser recovery kept";if([...doc.fish,...doc.parts].some(r=>e.message.includes(r.id)))showIssues(e.message.split("; "));throw e;}
    finally {saving=false;$("editor").inert=false;render();}
  }
  async function verifyNext() {
    if(verifying)return;
    verifying=true;
    try{await performVerifyNext();}finally{verifying=false;}
  }
  async function performVerifyNext() {
    if(saveFlight)await saveFlight;
    if(!mutable())return;
    if(engine.points.length){showError("Finish the polygon with Enter, or cancel it with Escape before verifying.");return;}
    const errors=issues();showIssues(errors);if(errors.length)return;
    if(!reviewer){settings("reviewer",verifyNext);return;}
    if(dirty&&!await save(false))return;
    working=true;status("Checking mask attachment and whole-fish containment…");
    try{
      doc.connectivity=await(await api("/images/"+doc.id+"/connectivity",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({fish:doc.fish,parts:doc.parts})})).json();
    }finally{working=false;render();}
    if(doc.connectivity.errors.length){showIssues(doc.connectivity.errors.map(e=>e.message));status("Resolve required annotation checks before verifying this fish");return;}
    const warnings=doc.connectivity.warnings||[];
    if(warnings.length)status("Review warning(s) before confirming: "+warnings.map(e=>e.message).join("; "));
    const copy="Confirm you reviewed every accepted fish, anatomical mask, grade, owner and absence declaration. AI confidence alone does not establish correctness."+
      (warnings.length?" Non-blocking geometry warnings remain: "+warnings.map(e=>e.message).join("; ")+". Confirm to accept these warnings and verify anyway.":"");
    if(!await confirm("Verify & Next",copy))return;
    mutate(()=>{for(const row of [...doc.fish,...doc.parts])if(!row.rejected){row.status="Human Verified";if(!isFish(row))row.association_status="Human Assigned";}});
    if(await save(true)){if(images.findIndex(i=>i.id===doc.id)<images.length-1){status("Image verified");await navigate(1);}else status("Image verified and saved. Last image in this dataset.");}
  }
  function confirm(title,copy) {
    $("confirm-title").textContent=title;$("confirm-copy").textContent=copy;$("confirm").showModal();
    return new Promise(resolve=>{confirmResolve=resolve;});
  }
  function endConfirm(value) {$("confirm").close();confirmResolve?.(value);confirmResolve=null;}
  function settings(mode,after=null) {
    settingsMode=mode;afterReviewer=after;$("menu").open=false;
    $("settings-title").textContent={reviewer:"Reviewer settings",models:"Local models",dataset:"Dataset settings",preferences:"Annotation preferences"}[mode];
    if(mode==="reviewer")$("settings-body").innerHTML='<label>Reviewer name<input id="an-reviewer" autocomplete="name" required value="'+esc(reviewer)+'"></label><p class="an-muted">Used for audit history throughout this browser session. Autosaving never verifies annotations.</p>';
    if(mode==="models")$("settings-body").innerHTML='<p>Primary mask model: '+esc(capabilities?.annotation_model?.name||"Unavailable")+'</p><label><input id="an-auto-open" type="checkbox" '+(capabilities?.auto_on_open?"checked":"")+'> Auto Annotate on Open (50-image pilot only)</label><p class="an-muted">Proposals require human correction and verification. This opt-in does not validate the pilot or unlock large batches.</p><label>Interactive assistant<select id="an-assistant"><option value="sam3" '+((capabilities?.assistant_backend||"sam3")==="sam3"?"selected":"")+'>SAM 3'+(capabilities?.sam3?.available?"":" — checkpoint access required")+'</option><option value="mobilesam_experimental" '+(capabilities?.assistant_backend==="mobilesam_experimental"?"selected":"")+'>MobileSAM (separate, experimental alternative)</option></select></label><label><input id="an-sam" type="checkbox" '+(sessionStorage.getItem("tamban.annotation.sam")==="true"?"checked":"")+'> Optional MobileSAM whole-fish boundary guidance</label><details><summary>Model diagnostics</summary><pre style="white-space:pre-wrap">'+esc(JSON.stringify(capabilities,null,2))+'</pre></details>';
    if(mode==="dataset")$("settings-body").innerHTML='<label><input id="an-negative" type="checkbox" '+(doc?.verified_negative?"checked":"")+'> I verified current image contains no fish</label><label>Current image scenario<select id="an-scenario">'+["unclassified","individual","multiple","crowded","overlapping","difficult anatomy"].map(v=>'<option '+(doc?.scenario===v?"selected":"")+'>'+v+'</option>').join("")+'</select></label><p class="an-muted">AI processing remains limited to 50 distinct pilot images. Existing trusted datasets are not modified.</p>';
    if(mode==="preferences")$("settings-body").innerHTML='<label>Mask opacity<input type="range" id="an-opacity" min="0" max=".8" step=".05" value="'+engine.opacity+'"></label>'+["fish","Head","Body","Tail","boxes","guidance"].map(v=>'<label><input type="checkbox" data-layer="'+v+'" '+(engine.layers[v]?"checked":"")+'> '+esc({fish:"Whole-fish masks",boxes:"Model 1 boxes (optional)",guidance:"MobileSAM guidance (unverified)"}[v]||v+" masks")+'</label>').join("")+'<p class="an-muted">V Select · H Pan · P Polygon · B Brush · E Eraser<br>J / K Previous / Next · F Fit · Space + drag Pan<br>Ctrl+Z Undo · Ctrl+Shift+Z Redo · Ctrl+S Save<br>Delete Reject selection · Ctrl+Enter Verify & Next<br>Enter Finish polygon · Escape Cancel polygon<br>Drag selected polygon vertices to correct its boundary.</p>';
    $("settings").showModal();
  }
  function undo(redo=false) {
    if(!mutable())return;const from=redo?future:history,to=redo?history:future;if(!from.length)return;
    to.push(clone(doc));const revision=doc.revision;doc=from.pop();doc.revision=revision;
    // Undo may follow autosave. Retain persisted IDs as rejected audit records.
    if(serverDoc)for(const kind of ["fish","parts"])for(const row of serverDoc[kind])if(!doc[kind].some(r=>r.id===row.id))doc[kind].push({...clone(row),rejected:true,status:"Human Corrected"});
    if(serverDoc)for(const kind of ["fish","parts"])for(const row of doc[kind])if(!row.segmentation&&serverDoc[kind].some(r=>r.id===row.id&&r.segmentation))row.segmentation=null;
    changed();render();
  }
  async function openManagement(){
    managementData=await(await api("/management")).json();settingsMode="management";afterReviewer=null;
    $("settings-title").textContent="Local dataset management";
    const data=managementData;
    $("settings-body").innerHTML='<p>'+data.verified_images+' verified images · '+data.new_verified_not_trained+' newly verified, not trained · '+data.training_candidates+' segmentation training candidates</p><p class="an-muted">'+esc(data.note)+'</p><details><summary>Baseline and raw image audit</summary><pre style="white-space:pre-wrap">'+esc(JSON.stringify({raw:data.raw_registration,baseline:data.baseline},null,2))+'</pre></details><h3>Capture-group partitions</h3><p class="an-muted">Related captures and near duplicates stay together. Add independently reviewed capture/specimen groups for validation and test. Never split neighboring frames randomly.</p>'+Object.entries(data.capture_groups).map(([group,count])=>'<label>'+esc(group)+' ('+count+')<select data-group="'+esc(group)+'">'+["train","val","test"].map(v=>'<option '+((data.group_splits[group]||"train")===v?"selected":"")+'>'+v+'</option>').join("")+'</select></label>').join("")+'<p><button class="an-text-button" type="button" data-manage="snapshot">Create immutable dataset version</button></p><label>Dataset version<select id="an-version">'+data.versions.map(v=>'<option value="'+v.version+'">'+v.version+' · '+(v.training_ready?"ready":"preflight blocked")+'</option>').join("")+'</select></label><label>Epochs<input id="an-epochs" type="number" min="1" max="100" value="1"></label><label>Training device<select id="an-train-device"><option>cpu</option><option value="0">RTX 2050 / CUDA 0 (batch 1)</option></select></label><p><button type="button" class="an-text-button" data-manage="train">Start explicit training</button> <button type="button" class="an-text-button" data-manage="refresh">Refresh training status</button></p><pre style="white-space:pre-wrap">'+esc(JSON.stringify(data.training_job,null,2))+'</pre>'+(data.training_job.checkpoint?'<button type="button" class="an-text-button" data-manage="activate">Activate evaluated candidate for annotation</button>':"")+'<label>Annotation checkpoint<select id="an-builtin-checkpoint"><option value="models/model2_v3/YOLO26_Model2_V3.pt">Latest - YOLO26 V3</option><option value="models/yolo_parts/yolo26n_seg_exp4/weights/exp-4.pt"'+(data.active_model?.model_id==="yolo26n_seg_exp4"?" selected":"")+'>Legacy - EXP4</option></select></label><p><button type="button" class="an-text-button" data-manage="rollback">Use selected checkpoint</button></p><details><summary>Retraining milestones</summary>'+["pilot","initial","subsequent"].map(k=>'<label>'+k+' verified images<input data-milestone="'+k+'" type="number" min="1" max="10000" value="'+data.milestones[k]+'"></label>').join("")+'</details><div id="an-management-message" role="status"></div>';
    if(!$("settings").open)$("settings").showModal();
  }
  async function reject() {const row=current();if(!row||!mutable())return;if(await confirm("Reject annotation?","This removes the annotation from accepted masks while keeping its history. Undo is available."))mutate(()=>{row.rejected=true;row.status="Human Corrected";});}
  async function loadCapabilities() {
    capabilities=await(await api("/capabilities")).json();
    $("models").innerHTML=[["model1","M1"],[capabilities.annotation_model?"annotation_model":"model2","Masks"],["sam3","SAM 3"]].map(([key,label])=>'<b data-available="'+Boolean(capabilities[key]?.available&&(key!=="sam3"||capabilities[key]?.inference_validated))+'" title="'+esc(capabilities[key]?.reason||capabilities[key]?.name||label)+'">'+label+(key==="sam3"?(!capabilities[key]?.available?" access required":!capabilities[key]?.inference_validated?" untested":""):"")+'</b>').join("");
    $("process").disabled=!capabilities.model1?.available||!(capabilities.annotation_model||capabilities.model2)?.available;
  }
  async function poll() {
    if(!active)return;clearTimeout(jobTimer);
    const job=await(await api("/job")).json();
    if(["running","cancelling"].includes(job.status)){status(job.status+" "+job.done+" / "+job.total+" · "+(job.cached||0)+" cached/protected");jobTimer=setTimeout(()=>guarded(poll),1500);}
    else if(lastJob==="running"){
      await refresh();status(job.status+" · "+job.done+" / "+job.total);
      if(job.errors?.length)showError(job.errors.map(e=>e.error).join("\n"));
      if(doc&&!dirty&&images.find(i=>i.id===doc.id)?.revision!==doc.revision)await open(doc.id,false);
    }
    lastJob=job.status;
  }
  async function importFiles(input) {
    const failures=[];let count=0;
    for(const file of input.files){
      if(!/\.(jpe?g|png|webp|bmp)$/i.test(file.name))continue;
      try{const data=await(await api("/images",{method:"POST",headers:{"x-filename":encodeURIComponent(file.name)},body:file})).json();checked.add(data.image.id);count++;}
      catch(e){failures.push(file.name+": "+e.message);}
      status("Imported / located "+count+" images");
    }
    input.value="";if(count){$("dataset").value="all";sessionStorage.setItem(datasetPreference,"all");}await refresh();if(failures.length)showError(failures.join("\n"));
    if(!doc&&images.length)await open(images[0].id);
    if(images.length)$("image-browser").classList.remove("hidden");
  }
  async function download(endpoint,name) {if(dirty&&!await save(false))return;const blob=await(await api(endpoint)).blob(),url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  $("import").onclick=$("empty-import").onclick=()=>$("files").click();
  $("files").onchange=()=>guarded(()=>importFiles($("files")));$("folder").onchange=()=>guarded(()=>importFiles($("folder")));
  $("browser").onclick=()=>$("image-browser").classList.toggle("hidden");$("close-browser").onclick=()=>$("image-browser").classList.add("hidden");
  $("panel").onclick=() => {root.classList.toggle("an-panel-hidden");engine.resize();};$("close-panel").onclick=() => {root.classList.add("an-panel-hidden");engine.resize();};
  $("nav").querySelectorAll("a").forEach(link=>link.addEventListener("click",event=>{
    if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    event.preventDefault();
    guarded(async()=>{if(await canLeave())window.location.assign(link.href);});
  }));
  $("fullscreen").onclick=()=>guarded(async()=>{if(document.fullscreenElement===root)await document.exitFullscreen();else await root.requestFullscreen();});
  for(const name of ["select","pan","smart","polygon","brush","erase","split","merge"])$(name).onclick=()=>setTool(name);
  $("undo").onclick=()=>undo();$("redo").onclick=()=>undo(true);$("delete").onclick=()=>guarded(reject);
  $("zoom-in").onclick=()=>engine.zoom(1.25);$("zoom-out").onclick=()=>engine.zoom(.8);$("fit").onclick=()=>engine.fit();$("original").onclick=()=>engine.original();
  $("prev").onclick=()=>guarded(()=>navigate(-1));$("next").onclick=()=>guarded(()=>navigate(1));
  $("save").onclick=()=>guarded(()=>save());$("verify-image").onclick=()=>guarded(verifyNext);
  $("rows").onclick=e=>{const button=e.target.closest("[data-row]");if(button)select(button.dataset.row);const name=e.target.closest("[data-class]")?.dataset.class;if(name){const row=current();if(row&&!isFish(row))mutate(()=>setClass(row,name));else{drawingClass=name;sessionStorage.setItem("tamban.annotation.drawClass",name);status("New mask class: "+name);}}};
  $("rows").oninput=e=>{if(e.target.id==="an-palette-search")renderPalette(e.target.value);};
  $("rows").onchange=e=>{if(e.target.dataset.visible){e.target.checked?hiddenMasks.delete(e.target.dataset.visible):hiddenMasks.add(e.target.dataset.visible);engine.draw();}};
  $("view-fish").onclick=()=>{classView=false;renderTree();};$("view-classes").onclick=()=>{classView=true;renderTree();};
  $("dataset").onchange=()=>guarded(async()=>{if(!await canLeave())return;checked.clear();browserPage=0;sessionStorage.setItem(datasetPreference,$("dataset").value);doc=null;chooseDataset();if(images.length)await open(images[0].id);});
  $("accept-candidate").onclick=acceptCandidate;$("discard-candidate").onclick=discardCandidate;
  $("issues").onclick=e=>{const button=e.target.closest("[data-issue]");if(button?.dataset.issue)select(button.dataset.issue);};
  $("images").onclick=e=>{const button=e.target.closest("[data-image]");if(button)guarded(()=>open(button.dataset.image));};
  $("images").onchange=e=>{const id=e.target.dataset.check;if(id){e.target.checked?checked.add(id):checked.delete(id);renderBrowser();}};
  $("search").oninput=$("filter").onchange=()=>{browserPage=0;renderBrowser();};
  $("browser-prev").onclick=()=>{browserPage=Math.max(0,browserPage-1);renderBrowser();};
  $("browser-next").onclick=()=>{browserPage++;renderBrowser();};
  $("process").onclick=()=>guarded(async()=>{
    if(dirty&&!await save())return;
    const ids=checked.size?[...checked]:(doc?[doc.id]:[]);
    if(!ids.length)throw new Error("Import and select images in the image browser first.");
    await autoAnnotate(ids);
  });
  $("editor").onchange=e=>{
    const row=current(),target=e.target;if(!row||!mutable())return;
    mutate(()=>{
      if(target.id==="an-part")row.part=target.value;
      if(target.id==="an-grade")row.grade=target.value;
      if(target.id==="an-owner"){row.fish_id=target.value||null;row.association_status=target.value?"Human Assigned":"UNASSIGNED";}
      if(target.id==="an-assessment")row.rejection_assessment=target.value;
      if(target.id==="an-whole-grade")row.whole_fish_grade=target.value;
      if(target.id==="an-class")setClass(row,target.value);
      if(target.dataset.missing){row.missing||={};if(target.checked)row.missing[target.dataset.missing]={reason:""};else delete row.missing[target.dataset.missing];}
      if(target.dataset.reason&&row.missing?.[target.dataset.reason])row.missing[target.dataset.reason].reason=target.value;
      correct(row);
    });
  };
  $("editor").oninput=e=>{if(e.target.id==="an-class-search")$("class").innerHTML=classOptions(e.target.value,combined(current()));};
  $("editor").onclick=e=>guarded(async()=>{
    if(e.target.closest("#an-add-fish")){
      if(!mutable())return;
      $("target").value="Fish";
      setTool("polygon");
      status("Outline the full fish with polygon clicks, then press Enter.");
      return;
    }
    const row=current();if(!row)return;
    if(e.target.id==="an-refine")await smart(null,1,true);
    if(e.target.id==="an-confirm-row"){
      if(!isFish(row)&&!row.segmentation)throw new Error("Trace and review the anatomical mask before confirming it.");
      mutate(()=>{row.status="Human Verified";row.rejected=false;if(!isFish(row)&&row.fish_id)row.association_status="Human Assigned";});
    }
    if(e.target.id==="an-adopt"){const hint=doc.masks.find(m=>m.fish_id===row.id);if(hint?.contours?.length)updateMask({polygons:clone(hint.contours),holes:[]});}
  });
  $("menu").onclick=e=>guarded(async()=>{
    const action=e.target.closest("[data-action]")?.dataset.action;if(!action)return;$("menu").open=false;
    if(action==="folder")$("folder").click();
    else if(action==="current-json"){if(!doc)throw new Error("Open an image first");await download("/json?all_annotations=true&image_id="+doc.id,"annotation_"+doc.id+".json");}
    else if(action==="verified-json")await download("/json","verified_annotations.json");
    else if(action==="coco")await download("/coco","verified_coco_segmentation.json");
    else if(action==="backup")await download("/backup","complete_annotation_backup.zip");
    else if(action==="import-json")$("json-file").click();
    else if(action==="management")await openManagement();
    else if(action==="cancel-job"){await api("/jobs/cancel",{method:"POST"});status("Stopping safely after the current image");}
    else if(action==="regenerate"){const ids=checked.size?[...checked]:(doc?[doc.id]:[]);await autoAnnotate(ids,true);}
    else if(action==="rescan"){await api("/discover",{method:"POST"});status("Rescanning local folders in the background; reopen the image browser to refresh.");}
    else if(action==="export")await download("/export?format=segmentation","verified_model2_segmentation.zip");
    else if(action==="detection-export")await download("/export","verified_model2_detections.zip");
    else if(action==="pilot")await download("/pilot","annotation_pilot_report.json");
    else settings(action);
  });
  $("json-file").onchange=()=>guarded(async()=>{const file=$("json-file").files[0];if(!file)return;const result=await(await api("/import-json",{method:"POST",headers:{"Content-Type":"application/json"},body:await file.text()})).json();status("Imported "+result.imported+" annotations; protected "+result.protected_existing+" existing edits");await refresh();$("json-file").value="";});
  $("settings-form").onsubmit=e=>{e.preventDefault();guarded(async()=>{
    if(settingsMode==="reviewer"){const name=$("reviewer").value.trim();if(!name)throw new Error("Reviewer name is required.");reviewer=name;sessionStorage.setItem("tamban.annotation.reviewer",reviewer);}
    if(settingsMode==="models"){sessionStorage.setItem("tamban.annotation.sam",String($("sam").checked));await api("/preferences",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({auto_on_open:$("auto-open").checked,assistant_backend:$("assistant").value})});await loadCapabilities();}
    if(settingsMode==="management"){const milestones={};for(const input of $("settings-body").querySelectorAll("[data-milestone]"))milestones[input.dataset.milestone]=Number(input.value);await api("/preferences",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({auto_on_open:capabilities?.auto_on_open||false,assistant_backend:capabilities?.assistant_backend||"sam3",milestones})});}
    if(settingsMode==="dataset"&&doc)mutate(()=>{doc.verified_negative=$("negative").checked;doc.scenario=$("scenario").value;});
    if(settingsMode==="preferences"){engine.opacity=Number($("opacity").value);for(const input of $("settings-body").querySelectorAll("[data-layer]"))engine.layers[input.dataset.layer]=input.checked;engine.draw();}
    $("settings").close();const next=afterReviewer;afterReviewer=null;if(next)await next();
  });};
  $("settings-body").addEventListener("click",e=>guarded(async()=>{
    const action=e.target.closest("[data-manage]")?.dataset.manage;if(!action)return;
    const send=(path,payload)=>api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    if(action==="snapshot"){const group_splits={};for(const input of $("settings-body").querySelectorAll("[data-group]"))group_splits[input.dataset.group]=input.value;const data=await(await send("/snapshot",{group_splits})).json();await openManagement();$("management-message").textContent=data.training_ready?"Dataset version created; training is a separate action":data.blockers.join("\n");}
    else if(action==="train"){const data=await(await send("/train",{version:$("version").value,epochs:Number($("epochs").value),device:$("train-device").value})).json();$("management-message").textContent=JSON.stringify(data);}
    else if(action==="refresh")await openManagement();
    else if(action==="activate"){await send("/activate",{checkpoint:managementData.training_job.checkpoint});await loadCapabilities();await openManagement();}
    else if(action==="rollback"){await send("/activate",{checkpoint:$("builtin-checkpoint").value,rollback:true});await loadCapabilities();await openManagement();}
  }));
  $("settings-cancel").onclick=()=>{$("settings").close();afterReviewer=null;};
  $("confirm-ok").onclick=()=>endConfirm(true);$("confirm-cancel").onclick=()=>endConfirm(false);$("confirm").addEventListener("cancel",e=>{e.preventDefault();endConfirm(false);});
  $("dismiss").onclick=()=>$("error").classList.add("hidden");
  $("retry").onclick=()=>guarded(async()=>{await loadCapabilities();await refresh();$("error").classList.add("hidden");await poll();});
  document.addEventListener("keydown",e=>{
    if(!active||e.target.closest?.("input,textarea,select,dialog,[contenteditable=true]"))return;
    const key=e.key.toLowerCase(),ctrl=e.ctrlKey||e.metaKey;
    if(e.key==="Escape"){engine.cancel();return;}
    if(e.key===" "){e.preventDefault();engine.space=true;return;}
    if(engine.points.length){if(e.key==="Enter"){e.preventDefault();engine.finish();}else if(ctrl&&key==="z"&&!e.shiftKey){e.preventDefault();engine.points.pop();engine.draw();}return;}
    if(ctrl&&key==="s"){e.preventDefault();guarded(()=>save());return;}
    if(ctrl&&key==="z"){e.preventDefault();undo(e.shiftKey);return;}
    if(ctrl&&e.key==="Enter"){e.preventDefault();guarded(verifyNext);return;}
    if(ctrl||e.altKey||e.repeat)return;
    const tools={v:"select",h:"pan",s:"smart",p:"polygon",b:"brush",e:"erase"};
    if(tools[key]){e.preventDefault();setTool(tools[key]);}
    else if(key==="j")guarded(()=>navigate(-1));else if(key==="k")guarded(()=>navigate(1));else if(key==="f")engine.fit();
    else if(e.key==="Delete"){e.preventDefault();guarded(reject);}
    else if(key==="c"&&current()&&!isFish(current())){$("class-search")?.focus();}
    else if(key==="m"){engine.layers.Head=!engine.layers.Head;engine.layers.Body=engine.layers.Head;engine.layers.Tail=engine.layers.Head;engine.draw();}
    else if(e.key==="+"||e.key==="="){engine.promptLabel=1;status("Smart prompt: include region");}
    else if(e.key==="-"){engine.promptLabel=0;status("Smart prompt: exclude region");}
  });
  document.addEventListener("keyup",e=>{if(e.key===" ")engine.space=false;});window.addEventListener("blur",()=>{engine.space=false;});
  window.addEventListener("beforeunload",e=>{if(dirty){recovery();e.preventDefault();e.returnValue="";}});
  document.addEventListener("fullscreenchange",()=>engine.resize());
  window.matchMedia("(max-width: 640px)").addEventListener("change",e=>{if(e.matches)root.classList.add("an-panel-hidden");engine.resize();});
  setTool("select");render();
  window.TambanAnnotation={
    canNavigate(view){if(view==="annotation")return true;if(!dirty&&!busy())return true;if(dirty&&reviewer&&!busy()){guarded(async()=>{await save();status("Draft saved. Select the destination again.");});}else if(dirty)showError("Set your reviewer name and save the draft before leaving.");return false;},
    onView(view){active=view==="annotation";clearTimeout(jobTimer);clearTimeout(autosaveTimer);
      if(active){if(window.innerWidth<641)root.classList.add("an-panel-hidden");engine.resize();guarded(async()=>{await loadCapabilities();$("dataset").value=sessionStorage.getItem(datasetPreference)||"baseline";await refresh();await poll();if(doc)engine.draw();else if(images.length){const last=localStorage.getItem("tamban.annotation.lastImage");await open(images.find(i=>i.id===last)?.id||images[0].id);}});}
    }
  };
  guarded(async () => {
    await initializeSecurity();
    window.TambanAnnotation.onView("annotation");
  });
})();
