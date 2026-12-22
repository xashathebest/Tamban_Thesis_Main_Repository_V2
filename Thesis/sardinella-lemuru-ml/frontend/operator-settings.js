/* Common controls are kept separate from research calibration and policy. */
(() => {
  "use strict";
  const S=window.Station,{by,node,button,request,errorText,remember}=S;
  const drawer=by("settings-drawer"), sections=drawer.querySelectorAll(":scope > .settings-section:not(#grading-settings-section)");
  const [detector,quality,camera,display,research]=sections;
  const heading=drawer.querySelector("h2");
  heading.textContent="Operator settings";
  const nav=node("div",null,"settings-nav");
  const groups=new Map();
  const create=(name,children)=>{
    const panel=node("div",null,"setting-group");
    const b=button(name,()=>show(name),"button quiet");
    groups.set(name,{panel,b});nav.append(b);panel.append(...children);drawer.append(panel);
    return panel;
  };
  const show=name=>{
    for(const [key,{panel,b}] of groups){panel.hidden=key!==name;b.setAttribute("aria-pressed",String(key===name));}
    if(name==="System")void systemHealth();
    drawer.scrollTop=0;
  };
  drawer.querySelector(".drawer-head").after(nav);
  create("Camera",[camera]);create("Display",[display]);
  const inspection=create("Inspection",[]);inspection.id="inspection-group";create("Models",[detector,quality,research]);
  const system=create("System",[]);
  const error=node("p",null,"control-feedback error");error.setAttribute("role","status");nav.after(error);
  detector.querySelector("h3").textContent="Model 1 · Fish detector";
  const weights=node("p",null,"muted");
  detector.prepend(weights,button("Select models and inspect weights",()=>{closeSettings();navigateWorkspaceView("model");}));
  const jump=()=>{
    closeSettings();navigateWorkspaceView("live");
    requestAnimationFrame(()=>{by("camera-setup").open=true;by("live-camera-select").focus();});
  };
  const testCamera=button("Test camera",()=>{
    closeSettings();navigateWorkspaceView("live");if(by("test-feed").hidden&&!S.active())by("test-camera").click();
  });
  camera.append(button("Device, resolution & orientation",jump),testCamera,button("Camera calibration",()=>{closeSettings();openCameraCalibration();}));
  const guide=node("section",null,"settings-section station-form");
  guide.innerHTML='<h3>Region of interest</h3><label class="switch-row">Show framing guide<input type="checkbox" id="guide-enabled"></label><p class="muted">Use Save region to capture just the framed area. Tracking and grading use the full camera frame.</p>';
  const region=remember("roi")||{enabled:false,width:70,height:60,left:50,top:50};
  function applyGuide(){
    S.region=region;
    S.positionGuide();
    remember("roi",region);
  }
  function slider(parent,title,initial,min,max,step,apply){
    const label=node("label"),text=node("span"),input=node("input");
    input.type="range";input.min=min;input.max=max;input.step=step;input.value=initial;
    input.oninput=()=>{text.textContent=title+" · "+input.value+"%";};
    input.onchange=()=>apply(Number(input.value));input.oninput();label.append(text,input);parent.append(label);return input;
  }
  camera.append(guide);
  by("guide-enabled").checked=region.enabled;
  by("guide-enabled").onchange=e=>{region.enabled=e.target.checked;applyGuide();};
  for(const [key,label] of [["width","Width"],["height","Height"],["left","Horizontal position"],["top","Vertical position"]]){
    slider(guide,label,region[key],["left","top"].includes(key)?0:10,100,1,v=>{region[key]=v;applyGuide();});
  }
  applyGuide();
  const defaults={mask_opacity:.12,label_size:1,provisional:true,thumbnails:false,detector_score:false};
  let current={...defaults,...remember("presentation")};
  const apply=async()=>{
    try{
      current=await request("/api/operator/display",current,"PUT");
      remember("presentation",current);error.textContent="";
    }catch(e){error.textContent=errorText(e);}
  };
  function toggle(parent,title,key,checked,change){
    const label=node("label",title,"switch-row"),input=node("input");
    input.type="checkbox";input.id="setting-"+key;input.checked=checked;
    input.onchange=()=>change(input.checked);label.append(input);parent.append(label);return input;
  }
  const provisional=toggle(display,"Provisional grade labels","provisional",current.provisional,v=>{current.provisional=v;void apply();});
  const masks=toggle(display,"Fish masks","masks",false,v=>postSettings({display_settings:{fish_masks:v,outlines:!v}}));
  const damage=toggle(display,"Defect overlays","damage",false,v=>postSettings({display_settings:{damage_overlays:v}}));
  const score=by("settings-confidence");
  score.onchange=()=>{
    current.detector_score=score.checked;
    if (score.checked && !latestStatus?.display_settings?.confidence) setOverlay("confidence",true);
    void apply();
  };
  const visuals=node("div",null,"station-form");
  display.append(visuals);
  const opacity=slider(visuals,"Mask opacity",current.mask_opacity*100,5,75,1,v=>{current.mask_opacity=v/100;void apply();});
  const size=slider(visuals,"Label size",current.label_size*100,80,160,5,v=>{current.label_size=v/100;void apply();});
  display.append(button("Reset display",async()=>{
    current={...defaults,thumbnails:current.thumbnails};provisional.checked=true;score.checked=false;
    opacity.value=12;size.value=100;opacity.oninput();size.oninput();await apply();
    await postSettings({display_settings:{outlines:true,fish_masks:false,part_overlays:false,fish_ids:true,grades:true,confidence:true,features:false,damage_overlays:false,fish_measurements:false,fish_brightness:false,fish_texture:false}});

  }));
  const recording=node("section",null,"settings-section");
  recording.append(node("h3","Session & recording"),button("Edit session details",()=>{closeSettings();by("edit-run").click();}));
  toggle(recording,"Save a thumbnail for each new fish","retention",current.thumbnails,v=>{current.thumbnails=v;void apply();});
  recording.append(node("p","Saved with inspection evidence. Continuous video is not recorded.","muted"));
  const counting=node("dl",null,"station-facts");
  recording.append(node("h3","Counting configuration"),counting,node("p","Counting follows the backend configuration. Advanced grading controls are under Models.","muted"));
  inspection.append(recording);
  if(by("grading-settings-section"))inspection.append(by("grading-settings-section"));
  const theme=node("section",null,"settings-section");
  const contrast=remember("contrast")||false;
  document.body.classList.toggle("high-contrast",contrast);
  theme.append(node("h3","Appearance"));
  toggle(theme,"High contrast","contrast",contrast,v=>{remember("contrast",v);document.body.classList.toggle("high-contrast",v);});
  const status=node("p",null,"muted");
  theme.append(node("h3","Storage and hardware"),status,node("p","Exports use your browser’s download location. Saved records stay on the inspection server.","muted"));
  system.append(theme);
  async function systemHealth(){
    status.textContent="Reading system health…";
    const h=await S.health();
    status.textContent=h?["Server online",h.cpu,(h.free/2**30).toFixed(1)+" GB free of "+(h.capacity/2**30).toFixed(1)+" GB","Inspection database "+(h.database_bytes/2**20).toFixed(1)+" MB"].join(" · "):"System information unavailable.";
  }
  function sync(){
    const data=latestStatus;
    if(!data)return;
    testCamera.disabled=S.active() || by("test-camera").disabled;
    score.checked=current.detector_score && !!data.display_settings?.confidence;
    masks.checked=data.display_settings?.fish_masks;damage.checked=data.display_settings?.damage_overlays;
    by("settings-camera").textContent=by("live-camera-select").selectedOptions[0]?.text||"Not connected";
    if(!S.active()){by("settings-fps").textContent="—";by("settings-resolution").textContent=by("test-feed").naturalWidth?by("test-feed").naturalWidth+" × "+by("test-feed").naturalHeight:"—";}
    weights.textContent=[data.active_model1_name,data.active_model2_name].filter(Boolean).join(" · ");
    const c=data.tracking_config||{};
    counting.replaceChildren();
    for(const [key,value] of Object.entries({"Tracker":data.tracker_backend,"Line orientation":c.line_orientation,"Line position":c.line_position==null?null:c.line_position*100+"%","Direction":c.conveyor_direction,"Counting threshold":c.counting_confidence_threshold==null?null:c.counting_confidence_threshold*100+"%"})){
      counting.append(node("dt",key),node("dd",String(value??"—").replaceAll("_"," ")));
    }
  }
  show("Camera");
  new MutationObserver(()=>{if(drawer.classList.contains("open"))sync();}).observe(drawer,{attributes:true,attributeFilter:["class"]});
  by("open-confidence-button").addEventListener("click",()=>show("Models"));
  const displayPreferences = settings =>
    Object.fromEntries(Object.entries(settings || {}).filter(([key])=>!key.startsWith("model2_")));
  // A heartbeat can arrive before the settings response. Store only acknowledged changes.
  S.displaySaved = settings => {
    remember("overlays",displayPreferences(settings));
    if (drawer.classList.contains("open")) sync();
  };
  let initialized=false;
  S.displaySync=data=>{
    const subset=displayPreferences(data.display_settings);
    if(!initialized){
      initialized=true;
      const saved=remember("overlays");
      if(saved&&JSON.stringify(saved)!==JSON.stringify(subset))void postSettings({display_settings:saved});
      if(remember("presentation"))void apply();
      else request("/api/operator/display").then(value=>{
        current=value;provisional.checked=value.provisional;by("setting-retention").checked=value.thumbnails;
        opacity.value=value.mask_opacity*100;size.value=value.label_size*100;opacity.oninput();size.oninput();sync();
      }).catch(()=>{});
    }
  };
  if(latestStatus)S.displaySync(latestStatus);
})();
