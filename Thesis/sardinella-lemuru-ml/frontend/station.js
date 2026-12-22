/* Operator controls. The camera and the inspection worker have separate lifetimes. */
(() => {
  "use strict";
  const by = id => document.getElementById(id);
  const node = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  const button = (text, action, cls = "button quiet") => {
    const b = node("button", text, cls);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  };
  const remember = (key, value) => {
    try {
      if (value !== undefined) localStorage.setItem("tamban." + key, JSON.stringify(value));
      return JSON.parse(localStorage.getItem("tamban." + key));
    } catch { return null; }
  };
  const errorText = err => /failed to fetch|networkerror/i.test(err.message)
    ? "The inspection server is unreachable. Check the connection and retry." : err.message;
  async function request(url, body, method = body === undefined ? "GET" : "POST") {
    const response = await fetch(url, {method, cache:"no-store", headers:{"Content-Type":"application/json"},
      body:body === undefined ? undefined : JSON.stringify(body)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request could not be completed (HTTP " + response.status + ").");
    return data;
  }
  function modal(title, cls = "") {
    const dialog = node("dialog", null, "station-dialog " + cls);
    dialog.setAttribute("aria-label", title);
    const header = node("header");
    const close = button("×", () => dialog.close(), "icon-button");
    close.setAttribute("aria-label","Close");
    header.append(node("h2",title),close);
    dialog.append(header);
    dialog.addEventListener("close", () => dialog.remove(), {once:true});
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
  }
  const set = (id, text) => { if (by(id).textContent !== text) by(id).textContent = text; };
  const warn = (message = "") => {
    set("station-error", message);
    by("station-error").hidden = !message;
  };
  const on = (id, action) => by(id).addEventListener("click",action);
  const active = () => ["starting","running","stopping"].includes(latestStatus?.inspection_status);
  const live = by("live-camera-select"), setup = by("camera-setup"), stage = by("live-media-stage");
  const test = by("test-feed"), held = by("held-frame"), video = by("video-feed");
  const modeSize = by("capture-size"), rate = by("capture-rate"), angle = by("capture-angle");
  let cameras = [], chosen, changing = false, scanning = true, testing = false, generation = 0, previewUrl;
  let offline = false, pendingStop, lastRun, paused = false, frozen = false, zoom = 1, x = 0, y = 0, drag;
  const row = document.querySelector(".machine-controls"), context = document.querySelector(".live-context");
  by("station-source").append(live);
  setup.querySelector('label[for="live-camera-select"]').remove();
  by("station-controls").append(row);
  by("station-totals").append(document.querySelector(".live-session-card"));
  by("run-context").append(context);
  for (const id of ["tracker-warning","control-feedback"]) document.querySelector(".station-bar").append(by(id));
  by("live-camera-metrics").before(by("active-fish-count"));
  by("live-fullscreen-button").title = "Toggle fullscreen";
  by("export-button").setAttribute("aria-expanded","false");
  const S = window.Station = {node,button,modal,request,remember,errorText,by,on,active,devices,choose,prepare,update,
    controlled,offline:lost,view,stopTest, warn};
  function options(select, values, preferred) {
    select.replaceChildren(...values.map(([v,t]) => new Option(t,v)));
    if ([...select.options].some(o => o.value === String(preferred))) select.value = preferred;
  }
  function rates(preferred) {
    const matches = (chosen?.modes || []).filter(([w,h]) => w+"x"+h === modeSize.value);
    options(rate, matches.map(m => [m[2],m[2]+" FPS"]),preferred);
    by("fps-field").hidden = !matches.length;
  }
  function modes(mode, orientation) {
    const sizes = [...new Set((chosen?.modes || []).map(([w,h]) => w+"x"+h))];
    options(modeSize, [["","Device default"],...sizes.map(v=>[v,v.replace("x"," × ")])],mode?.slice(0,2).join("x"));
    by("resolution-field").hidden = !sizes.length;
    rates(mode?.[2]);
    angle.value = String(orientation || 0);
  }
  function devices(data) {
    scanning = false;
    cameras = data.devices.filter(d => d.available || d.active);
    const pref = remember("camera");
    const match = cameras.filter(d => d.name === pref?.name);
    const configured = cameras.find(d => d.index === data.configured_camera_index);
    chosen = active() ? configured : match.length === 1 ? match[0] : !pref && cameras.length === 1 ? cameras[0] :
      configured?.name === pref?.name ? configured : undefined;
    const names = cameras.map(d=>[d.index,d.name + (cameras.filter(o=>o.name===d.name).length>1?" · #"+d.index:"")]);
    if (!chosen) names.unshift(["",cameras.length?"Choose a camera":"No cameras found"]);
    for (const select of [live,elements.cameraDeviceSelect]) {
      options(select,names,chosen?.index);
      if (!chosen && select.options.length) select.options[0].disabled = true;
    }
    const settings = active() ? latestStatus.camera_configuration : chosen?.name === pref?.name ? pref : null;
    modes(settings?.mode,settings?.orientation);
    elements.cameraDeviceName.textContent = live.selectedOptions[0]?.text || "Camera unavailable";
    elements.cameraDeviceNote.textContent = cameras.length ? cameras.length+(cameras.length===1?" camera detected":" cameras detected") : "Check camera access and refresh.";
    warn(!cameras.length ? "Connect a camera or check device permissions, then refresh. Saved inspections remain available." :
      pref && !chosen ? "The preferred camera is unavailable. Select a camera or refresh the list." : "");
    controls();
  }
  function controls() {
    const blocked = active() || changing || scanning || offline || controlRequestInFlight;
    for (const c of [live,elements.cameraDeviceSelect,modeSize,rate,angle]) c.disabled = blocked || !cameras.length;
    elements.cameraDeviceRefresh.disabled = by("station-refresh").disabled = blocked;
    by("test-camera").disabled = blocked || !chosen;
    elements.start.disabled = blocked || !chosen || controlRequestInFlight || latestStatus?.model_status !== "ready";
    elements.start.hidden = active();
    elements.stop.hidden = !active();
    by("pause-button").hidden = latestStatus?.inspection_status !== "running";
    by("pause-button").disabled = controlRequestInFlight || offline;
    by("pause-button").textContent = paused ? "Resume" : "Pause";
    by("test-camera").hidden = active();
    by("preview-mode-button").hidden = !active();
    by("feed-controls").hidden = !(testing && test.naturalWidth || active() && streamReady);
    S.positionGuide?.();
    by("station-source").title = active() ? "Stop the inspection to change camera." : live.selectedOptions[0]?.text || "";
  }
  async function configure() {
    if (!chosen) throw new Error("Select an available camera first.");
    const mode = chosen.modes?.find(([w,h,f])=>w+"x"+h===modeSize.value && f===Number(rate.value)) || null;
    const config = {device_index:chosen.index,name:chosen.name,mode,orientation:Number(angle.value)};
    await request("/api/camera/select",config);
    remember("camera",config);
  }
  async function choose(index, keepMode = false) {
    if (changing || active()) return;
    chosen = cameras.find(d=>d.index === index);
    if (!chosen) return;
    live.value = elements.cameraDeviceSelect.value = String(index);
    if (!keepMode) modes();
    await preview();
  }
  async function stopTest(release = true) {
    ++generation;
    const wasTesting = testing;
    testing = false;
    test.hidden = true;
    test.removeAttribute("src");
    stage.classList.remove("testing");
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    by("test-camera").textContent = "Preview";
    if (wasTesting) {
      clearFrame();cameraRenderKey = null;
      set("active-fish-count","0 active");
      if (latestStatus && !offline) renderCamera(latestStatus);
    }
    controls();
    if (release && wasTesting) await request("/api/camera/test/stop",{});
  }
  async function preview() {
    if (changing || active()) return;
    changing = true;
    warn();
    try {
      await stopTest();
      await configure();
      await request("/api/camera/test",{});
      const ticket = ++generation;
      testing = true;
      by("test-camera").textContent = "End preview";
      by("live-badge").textContent = "Connecting";
      const started = performance.now();
      const tick = async () => {
        if (ticket !== generation) return;
        try {
          const r = await fetch("/api/camera/test/frame",{cache:"no-store",signal:AbortSignal.timeout(6000)});
          if (!r.ok) throw new Error((await r.json()).detail);
          if (r.status === 204 && performance.now()-started>10000) throw new Error("Camera did not return an image. Check access and reconnect.");
          if (r.status === 200) {
            const blob = await r.blob();
            if (ticket !== generation) return;
            if (previewUrl) URL.revokeObjectURL(previewUrl);
            previewUrl = URL.createObjectURL(blob);
            test.src = previewUrl;
            test.hidden = false;
            stage.classList.add("testing");
            set("live-badge","Preview only");
          }
          if (ticket === generation) setTimeout(tick,110);
        } catch (e) {
          if (ticket !== generation) return;
          await stopTest(false);
          warn(errorText(e));
          by("test-camera").textContent = "Reconnect";
          set("live-badge","Disconnected");
        }
      };
      void tick();
    } catch (err) { warn(errorText(err)); by("test-camera").textContent = "Reconnect"; }
    finally { changing = false; controls(); }
  }
  test.onload = () => {
    controls();
    set("active-fish-count", test.naturalWidth+" × "+test.naturalHeight+" · No counting");
  };
  on("test-camera",()=>testing ? stopTest().catch(e=>warn(errorText(e))) : preview());
  on("station-refresh", async () => {
    try { await stopTest(); scanning = true; controls(); await loadCameraDevices(); }
    catch(e) { warn(errorText(e)); }
    finally { scanning = false; controls(); }
  });
  for (const el of [modeSize,rate,angle]) el.addEventListener("change",()=>{
    if (el === modeSize) rates();
    if (chosen) void choose(chosen.index,true);
  });
  on("pause-button",()=>postControl("/api/inspection/"+(paused?"resume":"pause")));
  async function prepare() {
    await stopTest();
    clearFrame();
    await configure();
    warn();
    return S.draft || {};
  }
  function controlled(path,data) {
    if (data.started) { pendingStop=null; S.started?.(data); }
    if (path.endsWith("/stop")) {
      pendingStop=data.durable_session?.session_id;
      if(data.stopped && pendingStop){S.completed?.(pendingStop);pendingStop=null;}
    }
    if (data.reset) { clearFrame(); S.started?.(data); }
  }
  function view(name) {
    document.body.dataset.view = name;
    if(name!=="live")setup.open=false;
    if (name !== "live" && testing) stopTest().catch(e=>warn(errorText(e)));
    by("export-button").hidden = name === "model";
    S.onView?.(name);
    closeNav();
  }
  function lost() {
    offline = true;
    by("boot")?.remove();
    document.body.classList.add("station-offline");
    by("health-readout").replaceChildren();
    hardware = null;
    healthTime = 0;
    S.closeExports?.();
    clearFrame();
    if (testing) void stopTest(false);
    controls();
  }
  function update(data) {
    by("boot")?.remove();
    if (offline) { offline = false; document.body.classList.remove("station-offline"); void loadCameraDevices(); }
    const id = data.durable_session?.session_id;
    if (pendingStop && pendingStop===id && !active() && !data.durable_session.active && !data.durable_session.event_persistence_failed) {
      pendingStop=null; S.completed?.(id);
    }
    if (lastRun !== id) { clearFrame(); lastRun = id; S.loadRun?.(id); }
    paused = Boolean(data.operator_paused);
    if (active() && testing) void stopTest(false);
    if (!active() && !testing && frozen) clearFrame();
    if (data.inspection_status === "errored" && !testing) by("test-camera").textContent = "Reconnect";
    const presentation = cameraPresentation(data);
    const stalled = active() && presentation.camera === "stalled";
    stage.classList.toggle("stale",stalled || paused);
    if (paused) set("live-badge","Paused");
    if (testing) {
      set("live-badge",test.hidden?"Connecting":"Preview only");
      setCompactStatus(elements.cameraPill,"Camera",test.hidden?"Initializing":"Testing",test.hidden?"attention":"healthy");
    }
    by("feed-notice").hidden = !frozen && !paused && !stalled;
    set("feed-notice",stalled?"Signal lost · last frame":paused?"Paused · counting suspended":testing?"Frozen preview": "Frozen image · inspection continues");
    renderSystemSummary("Server online","healthy");
    set("live-session-id", id ? (data.durable_session.active?"Current · ":"Last · ")+id.slice(-10) : "No active session");
    by("live-session-id").disabled=!id;
    by("live-session-id").title = id ? "Copy session ID · "+id : "No active session";
    if (testing && test.naturalWidth) set("active-fish-count",test.naturalWidth+" × "+test.naturalHeight+" · No counting");
    by("result-panel").querySelector("h2").textContent = !active() && id ? "Last session" : "Latest inspection";
    controls();
    S.runInfo?.(data);
    S.displaySync?.(data);
    if (by("system-status").open) {
      if (!document.hidden && Date.now()-healthTime>10000) void refreshHealth();
      else health(data);
    }
  }
  function frame() { return frozen ? held : testing ? test : video; }
  function clearFrame() {
    frozen = false;
    held.hidden = true;
    stage.classList.remove("frozen");
    set("freeze-frame","Freeze");
    by("feed-notice").hidden = true;
    transform(1);
  }
  // Map the same source pixels to the guide and the saved crop, including
  // letterboxing, rotation, zoom and pan. The worker always sees the full frame.
  function sourceBounds(crop) {
    const source=frame(), w=frozen?source.width:source.naturalWidth, h=frozen?source.height:source.naturalHeight;
    const r=S.region;
    if (!w || !h) return null;
    const width=crop?Math.max(1,Math.round(w*r.width/100)):w;
    const height=crop?Math.max(1,Math.round(h*r.height/100)):h;
    return {source,w,h,width,height,left:crop?Math.round((w-width)*r.left/100):0,top:crop?Math.round((h-height)*r.top/100):0};
  }
  S.positionGuide = () => {
    const guide=by("guide-box"), box=S.region?.enabled && !by("feed-controls").hidden && sourceBounds(true);
    guide.hidden=by("save-region").hidden=!box;
    if (!box) return;
    const scale=Math.min(stage.clientWidth/box.w,stage.clientHeight/box.h)*zoom;
    const left=(stage.clientWidth-box.w*scale)/2+x+box.left*scale;
    const top=(stage.clientHeight-box.h*scale)/2+y+box.top*scale;
    Object.assign(guide.style,{left:left+"px",top:top+"px",width:box.width*scale+"px",height:box.height*scale+"px"});
  };
  new ResizeObserver(S.positionGuide).observe(stage);
  function copyFrame(crop=false) {
    const box=sourceBounds(crop),canvas=node("canvas");
    if (!box) throw new Error("Wait for a camera frame.");
    canvas.width=box.width;canvas.height=box.height;
    canvas.getContext("2d").drawImage(box.source,box.left,box.top,box.width,box.height,0,0,box.width,box.height);
    return canvas;
  }
  on("freeze-frame",()=>{
    if (frozen) return clearFrame();
    try {
      const c = copyFrame();
      held.width = c.width; held.height = c.height;
      held.getContext("2d").drawImage(c,0,0);
      frozen = true; held.hidden = false; stage.classList.add("frozen");
      set("freeze-frame","Unfreeze");
      update(latestStatus);
    } catch(e) { warn(errorText(e)); }
  });
  for (const id of ["save-frame","save-region"]) on(id,()=>{
    try {
      const link = node("a"), crop=id==="save-region";
      link.download = (crop?"Tamban-region-":"Tamban-")+Date.now()+".png";
      link.href = copyFrame(crop).toDataURL("image/png");
      link.click();
    } catch(e) { warn(errorText(e)); }
  });
  function transform(value) {
    zoom = Math.max(1,Math.min(4,value));
    x = Math.max(-stage.clientWidth*(zoom-1)/2,Math.min(stage.clientWidth*(zoom-1)/2,x));
    y = Math.max(-stage.clientHeight*(zoom-1)/2,Math.min(stage.clientHeight*(zoom-1)/2,y));
    stage.style.setProperty("--frame-transform","translate("+x+"px,"+y+"px) scale("+zoom+")");
    stage.classList.toggle("zoomed",zoom>1);
    set("zoom-reset",Math.round(zoom*100)+"%");
    S.positionGuide?.();
  }
  on("zoom-in",()=>transform(zoom+.25));
  on("zoom-out",()=>transform(zoom-.25));
  on("zoom-reset",()=>transform(1));
  stage.addEventListener("pointerdown",e=>{
    if (zoom===1 || e.target.closest("button")) return;
    drag = [e.clientX-x,e.clientY-y]; stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener("pointermove",e=>{
    if (drag) { x=e.clientX-drag[0]; y=e.clientY-drag[1]; transform(zoom); }
  });
  for (const type of ["pointerup","pointercancel","lostpointercapture"]) stage.addEventListener(type,()=>{drag=null;});
  let hardware, healthTime = 0;
  function health(data) {
    if (!data || offline) return;
    const f = data.live_frame_status || {}, p = data.system_performance || {};
    const items = [["Detector",data.active_model1_name],["Quality",data.active_model2_name],
      ["Capture FPS",active()?f.capture_fps:null],["Processing FPS",active()&&!paused?f.processing_fps:null],
      ["Fish / min",data.durable_session?.active_seconds>0?p.fish_per_minute:null],["Mean processing (ms)",data.analytics?.average_processing_time_ms],
      ["Active seconds",data.durable_session?.session_id?data.durable_session.active_seconds:null],["CPU",hardware?.cpu]];
    if (hardware) {
      items.push(["Free storage",(hardware.free/2**30).toFixed(1)+" GB"]);
      if (hardware.free<2**30) items.push(["Low storage","Free space before recording."]);
      for (const gpu of hardware.gpus || []) items.push([gpu.name,gpu.utilization+"% · "+gpu.used+" / "+gpu.total+" MiB"]);
    }
    const list = node("dl",null,"station-facts");
    for (const [label,value] of items) if (value!=null) list.append(node("dt",label),node("dd",typeof value==="number"?+value.toFixed(1):value));
    by("health-readout").replaceChildren(list);
  }
  async function refreshHealth() {
    if (Date.now()-healthTime>10000) {
      healthTime=Date.now();
      try { hardware=await request("/api/operator/health"); } catch { hardware=null; }
    }
    health(latestStatus);
    return hardware;
  }
  S.health = refreshHealth;
  by("system-status").addEventListener("toggle",()=>{if(by("system-status").open) void refreshHealth();});
  function closeNav() {
    document.body.classList.remove("nav-open");
    by("nav-open").setAttribute("aria-expanded","false");
  }
  on("nav-open",()=>{
    if(document.body.classList.toggle("nav-open")) {
      by("nav-open").setAttribute("aria-expanded","true");
      document.querySelector(".nav-item.active").focus();
    } else closeNav();
  });
  document.addEventListener("click",e=>{
    if(!e.target.closest(".sidebar,#nav-open")) closeNav();
    if(!setup.contains(e.target))setup.open=false;
  });
  setup.querySelector("summary").title="Resolution, frame rate, orientation and camera controls";
  on("nav-settings",()=>{closeNav();openSettings();});
  on("nav-media",()=>{navigateWorkspaceView("live");toggleUpload(true);});
  on("nav-help",()=>{
    closeNav();
    const d = modal("Help & About");
    d.append(node("p","Tamban · Sardinella lemuru quality inspection","eyebrow"),
      node("p","Choose a camera and use Preview to check framing. Preview does not count fish. Edit session details before starting. Pause only while the conveyor is stationary."),
      node("p","Select a fish to inspect its evidence. Class A, B and C are accepted. Rejected is a graded verdict. Ungraded means the evidence was insufficient. Human decisions are stored separately."),
      node("p","Alt + I starts or stops inspection. Alt + P pauses or resumes. Alt + M opens Analyze Media. Alt + F finds a fish. Escape closes the active dialog."));
  });
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape") {
      if(setup.open&&!activePanel){setup.open=false;setup.querySelector("summary").focus();}
      if(document.body.classList.contains("nav-open"))by("nav-open").focus();
      if(!by("station-menu")?.hidden)by("export-button").focus();
      closeNav();S.closeExports?.();
    }
    if(!e.altKey || e.repeat || activePanel || document.querySelector("dialog[open]") || e.target.matches("input,textarea,select,[contenteditable]")) return;
    const key = e.key.toLowerCase();
    if(!["i","p","m","f"].includes(key)) return;
    e.preventDefault();
    if(key==="m") return by("nav-media").click();
    if(key==="f") {
      const results=by("results-search");
      if(selectedView==="live"&&results.getClientRects().length)return results.focus();
      if(selectedView!=="history")navigateWorkspaceView("history");
      return by("history-search").focus();
    }
    if(selectedView==="live") {
      const action=by(key==="p"?"pause-button":active()?"stop-button":"start-button");
      if(!action.hidden)action.click();
    }
  });
  const retry = button("Retry",()=>{heartbeatRetryAt=0;void getStatus();});
  by("alert").append(retry);
  view(selectedView);
  if (latestStatus) update(latestStatus);
  setTimeout(()=>by("boot")?.remove(),4000);
})();
