/* Persisted session metadata, review notes and saved-record selection. */
(() => {
  "use strict";
  const S = window.Station;
  const {node,button,modal,request,remember,errorText,by,on,active} = S;
  const label = s => s?.operator?.name || (s?.started_at ? new Date(s.started_at).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"}) : "New inspection");
  const duration = seconds => seconds == null ? "—" : Math.floor(seconds/60)+"m "+Math.floor(seconds%60)+"s";
  const time = stamp => stamp ? new Date(stamp).toLocaleString() : "—";
  const selected = new Map();
  let run, currentRows = [], lastQuery, lastKey, pendingSession, loadingOptions, options, lastSummary;
  S.draft = {operator:remember("operatorName") || ""};
  S.selected = selected;
  const sessionUrl = id => "/api/sessions/"+encodeURIComponent(id);
  async function session(id) {
    if (!id) return;
    return (await request("/api/sessions?include_fish_counts=true&session_id="+encodeURIComponent(id))).items[0];
  }
  S.loadRun = async id => {
    run = null;
    if (!id) return;
    try {
      const item = await session(id);
      if (latestStatus?.durable_session?.session_id === id) run = item;
    } catch { /* The heartbeat and totals still work while metadata is unavailable. */ }
  };
  S.started = data => {
    lastSummary = null;
    S.draft = {operator:remember("operatorName") || ""};
    void S.loadRun(data.durable_session?.session_id);
  };
  S.runInfo = data => {
    const item = active() ? run?.operator : S.draft;
    const text = [item?.name, item?.batch, item?.operator].filter(Boolean).join(" · ");
    const seconds = data.durable_session?.active_seconds;
    const body = by("run-info");
    const value = text || (active() ? "Inspection in progress" : "Add a batch or operator before starting.");
    const key = JSON.stringify([value,Math.floor(seconds),active(),lastSummary]);
    if (body.dataset.key === key) return;
    body.dataset.key = key;
    body.replaceChildren(node("span",value));
    if (active()) body.append(node("p","Active time · "+duration(seconds)));
    if (lastSummary && !active()) body.append(button("Session summary",()=>S.summary(lastSummary),"text-button"));
  };
  function edit(item, start=false) {
    const d = modal(item?.session_id ? "Edit session" : "Next inspection");
    const form = node("form",null,"station-form"), data = item?.operator || S.draft;
    const msg = node("p");
    for(const [name,title,max] of [["name","Session name",100],["batch","Batch or lot",100],["operator","Operator",120],["notes","Session notes",2000]]){
      const field = node("label",title), input = node(name==="notes"?"textarea":"input");
      input.name=name; input.value=data[name]||""; input.maxLength=max;
      field.append(input); form.append(field);
    }
    const save = node("button",start?"Save and start inspection":"Save details","button primary");
    form.append(msg,save); d.append(form);
    form.onsubmit=async e=>{
      e.preventDefault(); save.disabled=true;
      const patch=Object.fromEntries(new FormData(form));
      try {
        if (item?.session_id) {
          await request(sessionUrl(item.session_id)+"/operator",patch,"PUT");
          item.operator=patch;
          if(run?.session_id===item.session_id) run.operator=patch;
          loadingOptions=null;
          if(selectedView==="history") renderHistorySessions();
        } else S.draft=patch;
        remember("operatorName",patch.operator);
        if(latestStatus) S.runInfo(latestStatus);
        d.close();
        if(start) {
          if(by("start-button").disabled || active()) S.warn("Session details saved. Check the camera and models before starting.");
          else by("start-button").click();
        }
      } catch(e){msg.textContent=errorText(e);save.disabled=false;}
    };
  }
  on("edit-run",async()=>{try{edit(active()?run || await session(latestStatus.durable_session.session_id):null);}catch(e){S.warn(errorText(e));}});
  async function copyId(b,id) {
    try { await navigator.clipboard.writeText(id); b.textContent="Copied"; }
    catch { window.prompt("Copy session ID",id); }
  }
  const copy = id => { const b=button("Copy ID",()=>copyId(b,id),"text-button");b.title=id;return b; };
  by("live-session-id").addEventListener("click",()=>{
    const id=latestStatus?.durable_session?.session_id;
    if(id)void copyId(by("live-session-id"),id);
  });
  S.sessionCard = (card,s)=>{
    if(s.operator?.batch) card.append(node("small",s.operator.batch));
    if(!s.fish_count) return;
    const bar=node("span",null,"grade-strip");
    for(const [grade,count] of Object.entries(s.grade_distribution||{})) if(count){
      const segment=node("i");segment.style.flex=count;segment.style.background=gradeColors[grade];segment.title=grade+" · "+count;bar.append(segment);
    }
    card.append(bar);
  };
  S.sessionHeader = item=>{
    const box=by("history-operator");
    box.replaceChildren();
    if(item){
      box.append(node("strong",item.operator?.name || "Session "+item.session_id.slice(-10)),copy(item.session_id),
        button("Edit details",()=>edit(item),"text-button"),button("Summary",()=>S.summary(item.session_id),"text-button"));
      const detail=node("details"), summary=node("summary","Session details");
      detail.append(summary,node("p",[item.operator?.batch,item.operator?.operator,item.operator?.notes,item.model_pair,item.session_id].filter(Boolean).join(" · ")));
      box.append(detail);
    } else by("history-session-selection").textContent = "All saved sessions";
    box.append(node("span",null,"selection-label"));
    updateCount();
  };
  function updateCount(){
    const text=document.querySelector(".selection-label");
    if(text) text.textContent=selected.size?selected.size+" selected":S.historyTotal!=null?S.historyTotal+" records":"";
  }
  S.selectRun = id=>{
    S.allRuns=!id;
    selected.clear();historyRowsKey=null;advancedHistoryScope={};
  };
  const all=button("All saved sessions",()=>selectHistorySession(""),"text-button");
  by("history-session-list").before(all);
  S.historyFilters = ()=>({
    model_pair:by("history-pair").value,source:by("history-source").value,defect:by("history-defect").value,
    start_date:by("history-from").value,end_date:by("history-to").value,oldest:by("history-order").value?"true":"",
  });
  by("history-order").value=remember("historyOrder")==="oldest"?"oldest":"";
  for (const id of ["history-order","history-from","history-to"]) by(id).onchange=()=>{
    if(id==="history-order")remember("historyOrder",by(id).value);
    if(id==="history-order"){renderHistorySessions();void loadHistory(true);}else selectHistorySession("");
  };
  on("clear-history",()=>{
    by("history-filters").reset();
    for (const id of ["history-session-search","history-from","history-to","history-order","history-session-date"]) by(id).value="";
    by("history-session-empty-toggle").checked=false;
    remember("historyOrder","");
    selectHistorySession("");
  });
  S.drill = filters=>{
    S.allRuns=!elements.historySession.value;
    selected.clear();
    for(const [id,key] of [["history-from","start_date"],["history-to","end_date"],["history-pair","model_pair"],["history-source","source"],["history-defect","defect"]]){
      const e=by(id),v=filters[key] || "";
      if(e.options&&v&&![...e.options].some(o=>o.value===v))e.add(new Option(v,v));
      e.value=v;
    }
  };
  S.recordRows = (data,query)=>{
    currentRows=data.items||[];currentRows.forEach(row=>row._summaryOnly=true);S.historyTotal=data.total;
    lastQuery=Object.fromEntries(query);
    delete lastQuery.page;delete lastQuery.page_size;delete lastQuery.records_only;delete lastQuery.compact;
    const key=JSON.stringify(lastQuery);
    if(key!==lastKey){selected.clear();historyRowsKey=null;lastKey=key;}
    S.historyScope=lastQuery;updateCount();
  };
  S.selection = (cell,event)=>{
    const key=event.session_id+":"+event.track_id;
    const input=node("input");input.type="checkbox";input.checked=selected.has(key);
    input.setAttribute("aria-label","Select "+operatorFishLabel(event));
    input.onchange=()=>{if(input.checked)selected.set(key,event);else selected.delete(key);updateCount();};
    cell.prepend(input);
    if(event.operator_note?.flagged) cell.append(node("small","Flagged","flag-label"));
  };
  S.reviewRows = rows=>{currentRows=rows;rows.forEach(row=>row._summaryOnly=true);};
  S.fullRecord = async row=>{
    if(!row._summaryOnly) return row;
    const params=new URLSearchParams({session_id:row.session_id,track_id:row.track_id,records_only:true});
    const match=(await request("/api/history?"+params)).items[0];
    if(!match || match.session_id!==row.session_id || match.track_id!==row.track_id)
      throw new Error("Fish no longer available. Refresh the list.");
    return match;
  };
  let evidenceVersion=0;
  S.openSavedFish = async row=>{
    const version=++evidenceVersion;
    const loading=modal(operatorFishLabel(row));
    const message=node("p","Loading recorded evidence…");
    loading.append(message);
    try {
      const item=await S.fullRecord(row);
      if(loading.open && version===evidenceVersion){loading.close();openHistoryAnalysis(item);}
    }catch(e){
      message.textContent=errorText(e);
      loading.append(button("Retry",()=>{loading.close();S.openSavedFish(row);}));
    }
  };
  function addChoices(select, entries){
    if(!select)return;
    for(const [v,t] of entries)if(![...select.options].some(o=>o.value===v))select.add(new Option(t,v));
  }
  function applyFacets(data){
    for(const id of ["sa-source","history-source"])addChoices(by(id),Object.keys(data.source_counts||{}).map(v=>[v,v.replaceAll("_"," ")]));
    addChoices(by("history-defect"),Object.keys(data.defects||{}).map(v=>[v,v]));
  }
  S.analytics = data=>{ S.analyticsData=data;applyFacets(data); };
  S.loadFacets = async ()=>{
    try {
      if (!loadingOptions) loadingOptions=request("/api/sessions?limit=1000&include_fish_counts=true");
      options=(await loadingOptions).items;
      const pairs=[...new Set(options.filter(s=>s.fish_count).map(s=>s.model_pair).filter(Boolean))].map(v=>[v,v]);
      for(const id of ["sa-model","history-pair"])addChoices(by(id),pairs);
      addChoices(by("review-run"),options.filter(s=>s.fish_count).map(s=>[s.session_id,label(s)+" · "+s.session_id.slice(-6)]));
      if(pendingSession){by("review-run").value=pendingSession;pendingSession=null;}
      const facets=await request("/api/operator/facets");
      applyFacets(facets);
    } catch { loadingOptions=null; }
  };
  S.onView = name=>{
    if(["history","analytics","review"].includes(name))void S.loadFacets();
  };
  for (const id of ["review-kind","review-run"]) by(id).onchange=()=>void loadReviewQueue(true);
  on("reload-review",()=>void loadReviewQueue(true));
  S.evidence = (dialog,event,title)=>{
    if(!event.session_id||event.track_id==null)return;
    const index=currentRows.findIndex(r=>r.session_id===event.session_id&&r.track_id===event.track_id);
    const toolbar=node("div",null,"station-actions evidence-nav");
    const info=node("span",event.session_id.slice(-10)+" · "+time(event.timestamp));
    toolbar.append(info);
    for(const [step,text] of [[-1,"Previous fish"],[1,"Next fish"]]){
      const target=index>=0?currentRows[index+step]:null;
      const b=button(text,()=>openHistoryAnalysis(target));b.disabled=!target;toolbar.append(b);
    }
    const picture=savedFishThumbnail(event);
    if(picture){
      const link=node("a","Save fish image","button quiet");
      link.href=picture.src;link.download="Tamban-"+event.session_id+"-"+event.track_id+".jpg";toolbar.append(link);
    }
    const notes=node("div",null,"review-notes"),field=node("label","Review notes");
    const text=node("textarea");text.value=event.operator_note?.notes || "";text.maxLength=2000;text.rows=2;field.append(text);
    const flag=node("label"," Flag for review"), checkbox=node("input");checkbox.type="checkbox";checkbox.checked=!!event.operator_note?.flagged;flag.prepend(checkbox);
    const msg=node("span");
    const save=button("Save note",async()=>{
      save.disabled=true;
      try{
        const patch={notes:text.value,flagged:checkbox.checked,reviewer:dialog.querySelector(".manual-review-panel input")?.value||remember("operatorName")||""};
        await request(sessionUrl(event.session_id)+"/notes/"+event.track_id,patch,"PUT");
        event.operator_note=patch;msg.textContent="Saved";
        if(selectedView==="history")void loadHistory();
        if(selectedView==="review")void loadReviewQueue();
      }catch(e){msg.textContent=errorText(e);}finally{save.disabled=false;}
    });
    notes.append(field,flag,save,msg);
    title.after(toolbar,notes);
    const review=dialog.querySelector(".manual-review-panel");if(review)notes.after(review);
    dialog.scrollTop=0;
  };
  S.completed = id=>{ lastSummary=id;loadingOptions=null;void S.summary(id); };
  S.summary = async id=>{
    if(!id)return;
    const d=modal("Session summary","run-summary"),message=node("p","Loading saved inspections…");
    d.append(message);
    try{
      const [item,data]=await Promise.all([session(id),request("/api/analytics/sync?range_name=all&granularity=day&session_id="+encodeURIComponent(id))]);
      const a=data.analytics_v2,k=a.kpis,total=k.total_inspected;
      const pct=n=>total?(100*n/total).toFixed(1)+"%":"—";
      message.textContent=[label(item),item.operator?.batch,item.operator?.operator].filter(Boolean).join(" · ");
      d.append(node("p",time(item.started_at)+" – "+time(item.ended_at)+" · "+duration(item.duration_seconds)));
      const facts=node("dl",null,"station-facts");
      const top=items=>Object.entries(items||{}).sort((a,b)=>b[1]-a[1]).slice(0,3).map(([key,n])=>key.replaceAll("_"," ")+" ("+n+")").join(", ")||"—";
      for (const [key,value] of Object.entries({"Unique fish":total,...k.grade_distribution,Acceptance:pct(k.accepted_count),Rejection:pct(k.rejected_count),
        "Ungraded rate":pct(k.ungraded_count),"Fish / active min":a.performance.fish_per_minute??"—","Rejection reasons":top(a.rejection_reasons),"Ungraded reasons":top(a.ungraded_reasons)})){
        facts.append(node("dt",key),node("dd",value));
      }
      d.append(facts);
      const examples=node("div",null,"station-actions");
      const recent=data.latest_inspections||[];
      const byGrade=new Map();
      for(const fish of recent) if(!byGrade.has(fish.final_grade))byGrade.set(fish.final_grade,fish);
      for(const fish of [...new Set([...byGrade.values(),...recent])].slice(0,3)){
        const b=button(fish.fish_label+" · "+fish.final_grade,async()=>{
          try{const r=await request("/api/history?records_only=true&session_id="+encodeURIComponent(id)+"&track_id="+fish.track_id);openHistoryAnalysis(r.items[0]);}
          catch(e){message.textContent=errorText(e);}
        });
        const image=savedFishThumbnail(fish);if(image)b.prepend(image);
        examples.append(b);
      }
      d.append(examples);
      const actions=node("div",null,"station-actions");
      actions.append(button("Review session",()=>{d.close();S.selectRun(id);elements.historySession.value=id;by("history-filters").reset();S.drill({});navigateWorkspaceView("history");}),
        button("Flagged fish",()=>{d.close();pendingSession=id;addChoices(by("review-run"),[[id,label(item)]]);by("review-run").value=id;by("review-kind").value="flagged";navigateWorkspaceView("review");}),
        ...(total?[button("Export report",()=>S.print({session_id:id},label(item)))]:[]),
        ...(!active()?[button("New session",()=>{d.close();navigateWorkspaceView("live");edit(null,true);},"button primary")]:[]));
      d.append(actions);
    }catch(e){message.textContent=errorText(e);d.append(button("Retry",()=>{d.close();void S.summary(id);}));}
  };
  S.onView(selectedView);
  if(latestStatus){void S.loadRun(latestStatus.durable_session?.session_id);S.runInfo(latestStatus);}
})();
