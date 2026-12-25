/* Shared recorded evidence; interactive previews never change a recorded grade. */
(() => {
  "use strict";
  const labels = {model2:"Model 2",size:"Size / H-W ratio",crack:"Crack detection",color:"Color / HSV",texture:"Texture",mobilesam:"MobileSAM"};
  const number = (value, digits=2) => typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : "Unavailable";
  function element(tag, text, className) { const node=document.createElement(tag); if(text!=null)node.textContent=text; if(className)node.className=className; return node; }
  function table(headers, rows) {
    const wrap=element("div",null,"result-table-scroll"), node=element("table",null,"compact-results-table");
    const head=element("thead"), hr=element("tr"); headers.forEach(v=>hr.append(element("th",v)));head.append(hr);node.append(head);
    const body=element("tbody");rows.forEach(row=>{const tr=element("tr");row.forEach(v=>tr.append(element("td",String(v??"Unavailable"))));body.append(tr);});node.append(body);wrap.append(node);return wrap;
  }
  function geometryRows(record) {
    const g=record?.geometry||{}, v=g.values||{};
    return [["Measurement scope",g.label||g.measurement_scope||"Unavailable"],
      ["Visible fish length",`${number(v.visible_fish_length_px)} px`],["Visible body length",`${number(v.visible_body_length_px)} px`],
      ["Complete fish length",v.complete_fish_length_px==null?"Not established":`${number(v.complete_fish_length_px)} px`],
      ["Maximum visible body width",`${number(v.max_width_px)} px`],["Mean body width",`${number(v.mean_width_px)} px`],
      ["Median body width",`${number(v.median_width_px)} px`],["Centerline length",`${number(v.centerline_length_px||v.length_px)} px`],
      ["Visible H/W ratio",number(v.height_to_width_ratio,3)],["Visible W/H ratio",number(v.width_to_height_ratio,3)],
      ["Visible height / width",`${number(v.visible_height_px)} / ${number(v.visible_width_px)} px`],
      ["Silhouette / anatomical Body area",`${number(v.visible_silhouette_area_px,0)} / ${number(v.anatomical_body_area_px,0)} px²`],
      ["Measurement reliability",number(g.measurement_reliability,3)],["Grading use",g.applied?"Applied":g.eligible?"Eligible; excluded from this decision":g.calculated?"Calculated; excluded from grading":"Unavailable"],
      ["Limitations",[...(g.limitations||[]),g.grading_exclusion_reason].filter(Boolean).join(" ")||"None recorded"],
      ["Physical size","Pixels and ratios; centimeters require camera calibration."]];
  }
  function utilizationRows(record) {
    const percent = value => Number.isFinite(value) ? number(100*value)+"%" : "Unavailable";
    return Object.entries(labels).map(([key,label])=>{
      const row=record?.utilization?.[key]||{};
      return [label,key==="mobilesam"?"Mask support":percent(row.policy_weight),
        row.calculated?(row.partial?"Partial":"Calculated"):"Unavailable",row.eligible?"Yes":"No",row.applied?"Applied":"Excluded",
        percent(row.candidate_effective_weight),percent(row.applied_weight ?? row.effective_weight),row.reason||"—"];
    });
  }
  function append(container, event, {open = false, view = "combined", includeRecorded = true} = {}) {
    const record=event?.analysis?.inspection_evidence;if(!record)return;
    const section=element("details",null,"result-evidence-section pixel-inspection");section.append(element("summary","Individual fish · pixel inspection"));
    const content=element("div",null,"result-section-body");section.append(content);container.append(section);
    let initialized=false;
    section.addEventListener("toggle",()=>{if(!section.open||initialized)return;initialized=true;build(content,record,event.analysis,{view,includeRecorded});});
    section.open = open;
  }
  function build(container, record, analysis, {view: initialView, includeRecorded}) {
    if (includeRecorded) {
      container.append(element("h3",record.geometry?.label||"Visible fish analysis"));
      container.append(table(["Geometry","Recorded measurement"],geometryRows(record)));
      container.append(table(["Feature","Policy","Measurement","Eligible","Use","Effective weight","Applied weight","Reason"],utilizationRows(record)));
      const grade=analysis.supporting_feature_fusion||{};
      container.append(element("p",`Final grade: ${record.final_grade||analysis.final_grade||"Ungraded"}. ${grade.interpretation||"Recorded evidence"}`,"muted"));
    }
    if(!record.preview_token){container.append(element("p","Original pixel preview is not cached for this historical record. Recorded measurements remain available.","muted"));return;}
    const controls=element("div",null,"inspection-controls"), view=element("select");view.setAttribute("aria-label","Inspection view");
    for(const [value,label] of [["original","Original image"],["segmentation","Segmentation"],["geometry","Geometry"],["grayscale","Grayscale view"],["mask","Crack mask view"],["contour","Contour view"],["circles","Encircled damage view"],["combined","Combined inspection"],["color","Color / HSV"],["texture","Texture measurements"]]){const option=element("option",label);option.value=value;view.append(option);}view.value=initialView;controls.append(view);
    for (const [value,label] of [["openings","Belly review · original"],["binary","Belly review · black and white"]]) {
      const option=element("option",label);
      option.value=value;
      view.append(option);
    }
    if (["openings","binary"].includes(initialView)) view.value=initialView;
    const focusPatch=element("select");
    focusPatch.setAttribute("aria-label","Dark patch to outline on original");
    focusPatch.hidden=true;
    focusPatch.addEventListener("change",draw);
    controls.append(focusPatch);
    let displayedReview;
    const toggles={};
    for(const [key,label,checked] of [["length","Length / centerline",true],["width","Width",true],["transects","Width transects",false],["boundary","Mask boundary",false],["mask","Crack masks",true],["contours","Red contours",true],["circles","Damage circles",false],["labels","Crack labels",false],["confidence","Candidate confidence",false],["measurements","Candidate measurements",false],["uncertain","Uncertain regions",false]]){
      const labelNode=element("label"),input=element("input");input.type="checkbox";input.checked=checked;toggles[key]=input;labelNode.append(input,document.createTextNode(label));controls.append(labelNode);
    }
    container.append(controls);
    const canvas=element("canvas",null,"pixel-inspection-canvas");canvas.setAttribute("aria-label","Original fish pixels with measured overlays");container.append(canvas);
    const status=element("p","Loading cached fish pixels…","muted");status.setAttribute("role","status");container.append(status);
    const stats=element("div");container.append(stats);
    const advanced=element("details",null,"result-evidence-section");advanced.append(element("summary","Advanced crack controls · experimental"));
    const inputArea=element("div",null,"inspection-controls");advanced.append(inputArea);container.append(advanced);
    const settings={},inputs={};let opacity=.45, data=null, original=null, gray=null, version=0, timer=null, controller=null, defaults=null;
    const definitions=[["sensitivity","Crack sensitivity",.25,3,.05],["local_darkness","Local darkness threshold",2,80,1],["minimum_area","Minimum candidate area (px)",2,1000,1],["maximum_area_fraction","Maximum candidate area fraction",.001,.5,.005],["minimum_contrast","Minimum contrast",2,100,1],["noise_filter","Noise filtering",0,2,1],["window_size","Local window size",7,151,2],["morphology","Morphological filtering",0,2,1],["structural_sensitivity","Structural damage sensitivity",.25,3,.05]];
    for(const [key,label,min,max,step] of definitions){const holder=element("label",label),input=element("input"),value=element("output");input.type="range";Object.assign(input,{min,max,step});input.setAttribute("aria-label",label);holder.append(input,value);inputArea.append(holder);inputs[key]={input,value};input.addEventListener("input",()=>{settings[key]=Number(input.value);value.textContent=input.value;clearTimeout(timer);timer=setTimeout(update,300);});}
    const opacityLabel=element("label","Overlay opacity"),opacityInput=element("input");Object.assign(opacityInput,{type:"range",min:0,max:1,step:.05,value:opacity});opacityInput.setAttribute("aria-label","Overlay opacity");opacityLabel.append(opacityInput);inputArea.append(opacityLabel);opacityInput.addEventListener("input",()=>{opacity=Number(opacityInput.value);draw();});
    const reset=element("button","Reset to defaults","button quiet"),save=element("button","Save experimental configuration","button quiet"),restore=element("button","Restore validated configuration","button quiet"),load=element("button","Load saved experiment","button quiet");
    for(const b of [reset,save,load,restore]){b.type="button";inputArea.append(b);}restore.disabled=true;restore.title="No independently validated crack configuration is installed.";
    function setSettings(values){for(const [key,{input,value}] of Object.entries(inputs)){settings[key]=values[key];input.value=values[key];value.textContent=String(values[key]);}}
    reset.addEventListener("click",()=>{if(defaults){setSettings(defaults);update();}});
    save.addEventListener("click",()=>{localStorage.setItem("tamban.experimental.crack.v1",JSON.stringify({validated:false,settings}));status.textContent="Experimental configuration saved locally. This does not validate thresholds or change recorded grades.";});
    load.addEventListener("click",()=>{try{const saved=JSON.parse(localStorage.getItem("tamban.experimental.crack.v1"));if(saved?.settings){setSettings(saved.settings);update();}}catch{status.textContent="Saved configuration is invalid.";}});
    advanced.append(element("p","Preview adjustments leave the recorded grade unchanged. No independently validated crack configuration is installed.","muted"));
    const download=element("button","Export pixel inspection ZIP","button quiet");download.type="button";advanced.append(download);
    download.addEventListener("click",async()=>{download.disabled=true;try{const response=await fetch("/api/inspection/export",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:record.preview_token,settings})});if(!response.ok)throw new Error((await response.json()).detail||"Export unavailable");const url=URL.createObjectURL(await response.blob()),link=element("a");link.href=url;link.download="fish-pixel-inspection.zip";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){status.textContent=error.message;}finally{download.disabled=false;}});
    function image(source){return new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=reject;img.src=source;});}
    async function update(){const request=++version;controller?.abort();controller=new AbortController();status.textContent="Updating pixel preview…";
      try{const response=await fetch("/api/inspection/preview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:record.preview_token,settings,include_images:!original}),signal:controller.signal});const payload=await response.json();if(!response.ok)throw new Error(payload.detail||"Preview unavailable");if(request!==version)return;
        const images=payload.original_image?await Promise.all([image(payload.original_image),image(payload.grayscale_image)]):[original,gray];if(request!==version)return;data=payload;[original,gray]=images;canvas.width=original.naturalWidth;canvas.height=original.naturalHeight;status.textContent=`Experimental preview · suspected damage only · recorded grade unchanged${payload.damage.assessment_complete===false?" · coverage is a lower bound; some candidates remain unexamined":""}`;draw();
      }catch(error){if(error.name!=="AbortError"&&request===version)status.textContent=error.message;}}
    function runs(context,mask,color){if(!mask?.runs)return;context.fillStyle=color;for(const [row,start,length] of mask.runs)context.fillRect(start,row,length,1);}
    function line(context,points,color,width=2,closed=false){if(!points?.length)return;context.beginPath();context.strokeStyle=color;context.lineWidth=width;context.moveTo(...points[0]);points.slice(1).forEach(p=>context.lineTo(...p));if(closed)context.closePath();context.stroke();}
    function draw(){if(!data)return;const ctx=canvas.getContext("2d"),mode=view.value,d=data.damage,g=data.geometry||{};ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(["grayscale","mask","contour","circles","combined"].includes(mode)?gray:original,0,0);
      const openings=d.body_openings;
      const patches=openings?.candidates || [];
      focusPatch.hidden=mode!=="openings" || patches.length<2;
      if (displayedReview!==openings) {
        // A settings change produces a new set of connected components.
        // Never carry a selection across two different patch lists.
        displayedReview=openings;
        focusPatch.replaceChildren(Object.assign(element("option","All dark patches"), {value:""}));
        patches.forEach((c,i)=>focusPatch.append(Object.assign(
          element("option",`Patch ${i+1} · ${c.area_px} px² · ${c.near_body_margin?"near margin":"interior"}`),
          {value:String(i)})));
        focusPatch.value="";
      }
      if (mode==="binary" || mode==="openings") {
        if (mode==="binary") {
          // Alpha is the exact owned mask. Keep unowned pixels gray so a
          // black opening at the edge cannot merge into the background.
          ctx.clearRect(0,0,canvas.width,canvas.height);
          ctx.drawImage(gray,0,0);
          ctx.globalCompositeOperation="source-in";
          ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);
          ctx.globalCompositeOperation="destination-over";
          ctx.fillStyle="#888";ctx.fillRect(0,0,canvas.width,canvas.height);
          ctx.globalCompositeOperation="source-over";
          runs(ctx,openings?.binary_mask,"#000");
        } else {
          ctx.save();
          ctx.lineWidth=Math.max(1,canvas.width/500);
          ctx.strokeStyle="#ffb529";
          patches.forEach((c,i)=>{
            if (!focusPatch.value || focusPatch.value===String(i)) ctx.strokeRect(c.x-1,c.y-1,c.width+2,c.height+2);
          });
          ctx.restore();
        }
        const note=mode==="binary" ? "Black marks large dark patches. White shows other owned pixels. Gray is outside this fish." :
          "Orange boxes locate dark patches. Several patches may belong to one opening.";
        stats.replaceChildren(element("p",note+" "+(openings?.reason || "Body assessment unavailable."),"muted"));
        if (patches.length) stats.append(table(["Patch","Area","Gray level","Local contrast","Sharp rim"],
          patches.map((c,i)=>[`${i+1} · ${c.near_body_margin?"near margin":"interior"}`,`${c.area_px} px²`,
            number(c.median_gray_255),number(c.surrounding_contrast_255),`${number(100*c.sharp_rim_fraction)}%`])));
        return;
      }
      const damageMode=["mask","contour","circles","combined"].includes(mode);const lineWidth=Math.max(1.5,canvas.width/400);
      if(damageMode){ctx.save();ctx.globalAlpha=opacity;
        if(toggles.mask.checked&&["mask","combined"].includes(mode)){
          runs(ctx,mode==="mask" ? d.linear_crack_mask || d.binary_mask : d.binary_mask,"#ff3030");
          runs(ctx,openings?.binary_mask,"#ffb529");
        }
        if(toggles.uncertain.checked)runs(ctx,d.uncertain_mask,"#ffcd40");ctx.restore();
        d.candidates.filter(c=>c.accepted ? mode!=="mask" || c.candidate_type==="suspected_linear_crack" : toggles.uncertain.checked).forEach((c,index)=>{const color=c.accepted?"#ff3030":"#ffcd40";
          if(toggles.contours.checked||mode==="contour")c.contours.forEach(p=>line(ctx,p,color,lineWidth,true));
          if(toggles.circles.checked||mode==="circles"){ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=lineWidth;ctx.ellipse(c.x+c.width/2,c.y+c.height/2,c.width/2+4,c.height/2+4,0,0,Math.PI*2);ctx.stroke();}
          const text=[toggles.labels.checked?`${index+1}: ${c.category.replaceAll("_"," ")}`:"",toggles.confidence.checked?number(c.confidence):"",toggles.measurements.checked?`${c.area_px}px² · ${number(c.skeleton_length_px)}px`:""].filter(Boolean).join(" · ");if(text){ctx.font=`${Math.max(12,canvas.width/65)}px sans-serif`;ctx.fillStyle=color;ctx.fillText(text,c.x,Math.max(14,c.y-5));}});
      }
      if(["geometry","combined","segmentation"].includes(mode)){
        const b=data.source.crop_bounds||[0,0],v=g.visualization||{},local=points=>(points||[]).map(p=>[p[0]-b[0],p[1]-b[1]]);
        if(toggles.boundary.checked||mode==="segmentation")(v.silhouette_boundaries||[]).forEach(p=>line(ctx,local(p),g.partial?"#ffcd40":"#54cbf5",lineWidth,true));
        if(mode!=="segmentation"){ctx.setLineDash(g.partial?[6,4]:[]);if(toggles.length.checked)line(ctx,local(v.centerline),"#26c6ff",lineWidth*1.4);ctx.setLineDash([]);if(toggles.width.checked)line(ctx,local(v.width_axis),"#48df83",lineWidth*1.4);if(toggles.transects.checked)(v.transects||[]).forEach(p=>line(ctx,local(p),"#48df83",lineWidth*.7));for(const p of [...(v.centerline||[]).slice(0,1),...(v.centerline||[]).slice(-1),...(v.width_axis||[])]){ctx.beginPath();ctx.fillStyle="#ffcd40";ctx.arc(p[0]-b[0],p[1]-b[1],lineWidth*2,0,Math.PI*2);ctx.fill();}}
      }
      if(mode==="color"){ctx.save();ctx.globalAlpha=opacity;runs(ctx,data.color?.masks?.yellow,"#ffe238");runs(ctx,data.color?.masks?.brown,"#a36630");runs(ctx,data.color?.masks?.specular,"#46deff");ctx.restore();}
      const rows=mode==="texture"?Object.entries(record.texture?.values||{}).map(([k,v])=>[k,typeof v==="number"?number(v,4):JSON.stringify(v)]):mode==="color"?[["Yellow coverage",`${number(data.color?.values?.yellow_coverage_percent)}%`],["Brown coverage",`${number(data.color?.values?.brown_coverage_percent)}%`],["Specular coverage",`${number(data.color?.values?.specular_coverage_percent)}%`]]:[
        ["Accepted suspected cracks",d.accepted_crack_candidate_count],["Accepted damage candidates",d.accepted_candidate_count],["Uncertain candidates",d.uncertain_count],["Crack pixel area",d.total_crack_pixel_area],["Crack coverage",`${number(d.crack_coverage_percent)}%`],["Structural damage coverage",`${number(d.dark_damage_coverage_percent)}%`],["Total crack skeleton length",`${number(d.total_crack_length_px)} px`],["Mean crack width",`${number(d.mean_crack_width_px)} px`],["Assessment",d.detection_reliability],["Confirmed cracks",0]];
      if (damageMode && d.structure_counts) rows.unshift(
        ["Large dark patches for belly review",openings?.status==="unavailable"?"Unavailable":openings?.candidates.length],
        ["Split-like shapes",d.structure_counts.split_like],["Uniform lines",d.structure_counts.line_only]);
      stats.replaceChildren(table(["Measurement","Preview value"],rows));
    }
    view.addEventListener("change",draw);Object.values(toggles).forEach(input=>input.addEventListener("change",draw));
    fetch("/api/inspection/configuration").then(r=>r.json()).then(config=>{defaults=config.defaults;setSettings(defaults);update();}).catch(()=>{status.textContent="Crack configuration unavailable.";});
  }
  function appendBreakdown(container, event) {
    const a = event.analysis || event.quality_analysis || {}, g = a.geometry_summary || {};
    const fusion = a.supporting_feature_fusion || {}, q = a.measurement_quality || {}, color = a.color_summary || {};
    const pct = v => Number.isFinite(v) ? (100*v).toFixed(2)+"%" : "Unavailable";
    const px = v => Number.isFinite(v) ? number(v,1)+" px" : "Not established";
    const human = v => String(v || "").replaceAll("_"," ");
    const codes = Array.isArray(a.reason_codes) ? a.reason_codes : String(a.reason_codes || "").split(",");
    const rule = codes.find(v => String(v).startsWith("RJ_CONFIRMED_"));
    const held = globalThis.TambanProvisional?.read(event);
    const frame = a.frame_performance || {}, origin = a.execution_provenance || {};
    const rows = [
      ["Final AI verdict", a.grade_lock?.locked ? a.grade_lock.grade : a.final_grade || event.quality],
      ...(globalThis.TambanProvisional?.rows(held) || []),
      ["Decision", rule ? human(rule.slice(3)).toLowerCase() : a.verdict_reason_text || fusion.reason],
      ["Model 1 detection", [a.model1_detection?.predicted_label, pct(a.model1_detection?.confidence)].filter(Boolean).join(" \u00b7 ")],
      ["Model 2 parts", Object.entries(a.part_results || {}).map(([part,v]) => part+" "+(v.grade || v.status || "unavailable")+" "+(Number.isFinite(v.grade_confidence)?pct(v.grade_confidence):"")).join(" \u00b7 ") || "Unavailable"],
      ["Grade support", held ? "Withheld" : rule ? "Anatomical rule" : a.verdict_reason_code === "GR_LARGE_CRACK_CLASS_B"
        ? "Crack size rule, no numeric score" : pct(a.final_support)],
      ["Visible specimen length / width", px(g.visible_length_px)+" / "+px(g.visible_max_width_px)],
      ["Complete fish length / width", px(g.whole_fish_length_px)+" / "+px(g.whole_fish_width_px)],
      ["Body length / width / H:W", px(g.body_length_px)+" / "+px(g.body_width_px)+" / "+number(g.body_height_to_width_ratio,3)],
      ["Size used for grading", g.grading_geometry_used ? human(g.grading_geometry_scope)+" \u00b7 "+g.grading_geometry_method : "No applied size evidence"],
      ["Geometry reliability", ["Visible", "Complete", "Body"].map((name,i) => name+" "+
        ([g.visible_geometry_reliable,g.whole_fish_reliable,g.body_reliable][i] === true ? "reliable" : "unverified")).join(" / ")],
      ["Measurement reliability", Object.entries(q.features || {}).map(([name,ok])=>name+" "+(ok===true?"reliable":"unavailable")).join(", ") || "Unverified"],
      ["Exclusive HSV brightness", Number.isFinite(a.brightness?.mean_brightness) ? number(a.brightness.mean_brightness)+"%" : "Unavailable"],
      ["Diffuse yellow / brown / dark", [color.diffuse_yellow_fraction,color.diffuse_brown_fraction,color.relative_dark_fraction].map(pct).join(" / ")],
      ["Specular highlights", pct(color.specular_fraction)],
      ["Color interpretation", color.interpretation || "No reliable color profile"],
      ["Damage assessment", human(a.damage_summary?.status) || "Unavailable"],
      ["Research mask", (q.research_mask_reasons || []).map(human).join(", ") || (q.research_mask_checks_passed ? "Engineering checks passed" : "Unverified")],
      ["Execution", [origin.requested, human(origin.executed), human(origin.core_origin)].filter(Boolean).join(" \u00b7 ") || "Not recorded"],
      ["Fish processing", Number.isFinite(a.performance?.supporting_measurement_ms) ? number(a.performance.supporting_measurement_ms,1)+" ms for supporting measurements" :
        (Number.isFinite(a.post_inspection_research?.total_including_visible_and_damage_ms) ? number(a.post_inspection_research.total_including_visible_and_damage_ms,1)+" ms for additional research" : "Unavailable")],
      ["Frame processing", Number.isFinite(frame.total_processing_ms) ? number(frame.total_processing_ms/1000,3)+" s" : "Unavailable"]
    ];
    container.append(table(["Decision and scope","Recorded evidence"],rows));
    const entries = Object.entries(fusion.components || {});
    if (entries.length) {
      container.append(table(["Feature","Applied","Reliability","A","B","C","Rejected","Eligibility"],entries.map(([name,c]) => {
        const scores = c.actual_weighted_contribution || {};
        return [labels[name] || name, c.decision_rule ? "Rule" : pct(c.applied_weight), name==="model2" ? "Model evidence" : number(c.measurement_reliability,3),
          ...["Class A","Class B","Class C","Rejected"].map(k=>number(scores[k],4)),
          human(c.exclusion_reason || c.decision_rule || (c.used_in_final_decision ? c.scoring_basis || "Applied" : "Excluded"))];
      })));
      container.append(element("p","Class columns show weighted contributions. Color and shine describe appearance. They cannot establish chemical oil or moisture content.","muted"));
    }
  }
  globalThis.InspectionUI={append,geometryRows,utilizationRows,appendBreakdown};
})();
