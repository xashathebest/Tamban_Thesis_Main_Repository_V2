/* One scope-aware menu. Keep the existing field picker and media evidence formats. */
(() => {
  "use strict";
  const S=window.Station, {by,node,button,modal,errorText,request}=S;
  const trigger=by("export-button"), menu=node("div",null,"station-menu");
  menu.id="station-menu";menu.hidden=true;
  trigger.setAttribute("aria-controls",menu.id);
  trigger.after(menu);
  let busy=false;
  function close(){menu.hidden=true;trigger.setAttribute("aria-expanded","false");}
  S.closeExports=close;
  document.addEventListener("click",e=>{if(!menu.contains(e.target)&&!trigger.contains(e.target)) close();});
  function scopes(){
    const list=[];
    const add=(name,payload,rows)=>list.push({name,payload,rows});
    if(selectedView==="history" && !elements.historyWrap.hasAttribute("aria-busy")){
      if(S.selected.size){
        const rows=[...S.selected.values()];
        add("Selected fish ("+rows.length+")",{records:rows.map(r=>[r.session_id,r.track_id])},rows);
      }
      if(S.historyTotal && S.historyScope) {
        const q=S.historyScope;
        if(Object.keys(q).some(k=>!["session_id","range_name","oldest","timezone"].includes(k))) add("Filtered records ("+S.historyTotal+")",saved(q));
        if(q.session_id)add("Inspection session",{session_id:q.session_id});
      }
    }
    if(selectedView==="analytics" && S.analyticsData?.kpis.total_inspected){
      add("Filtered records ("+S.analyticsData.kpis.total_inspected+")",saved(TambanAnalytics.getScope()));
    }
    if(selectedView==="review" && !by("review-table-wrap").hasAttribute("aria-busy") && !by("review-table-wrap").classList.contains("hidden")){
      add("Review queue",saved({review:by("review-kind").value,session_id:by("review-run").value}));
    }
    if(selectedView==="live" && latestStatus?.durable_session?.session_id && latestStatus?.counters?.total){
      const session_id=latestStatus.durable_session.session_id;
      const matches=resultTableRows(resultDatasets.live.rows,resultDatasets.live.metadata).map(r=>r.event).filter(r=>!r._active_result);
      const fish=matches.find(r=>String(fishZoomId(r))===String(resultsSelection.live));
      if(fish)add(operatorFishLabel(fish),{session_id,track_ids:[fish.track_id]});
      if(matches.length && matches.length<resultDatasets.live.rows.length)add("Filtered fish ("+matches.length+")",{session_id,track_ids:matches.map(r=>r.track_id)});
      add(S.active()?"Current inspection":"Last inspection",{session_id});
    }
    if(["analytics","history"].includes(selectedView) && (S.historyTotal || S.analyticsData?.kpis.total_inspected || savedHistory.sessions.some(s=>s.fish_count))) {
      add("Complete archive",{range:"all",filters:{}});
    }
    return list;
  }
  function saved(q){
    const payload={filters:{},range:q.start_date||q.end_date?"custom":"all"};
    for(const [key,value] of Object.entries(q)){
      if(!value || ["range_name","oldest"].includes(key))continue;
      if(["session_id","start_date","end_date","timezone"].includes(key))payload[key]=value;
      else payload.filters[key]=String(value);
    }
    return payload;
  }
  async function download(format,scope){
    if(busy||exportInFlight||researchExportInFlight)return;
    busy=true;trigger.disabled=true;
    const status=notice("Preparing "+(format==="xlsx"?"Excel":"CSV")+"…");
    try {
      const r=await fetch("/api/export",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({...scope.payload,format,complete_analysis:true})});
      if(!r.ok)throw new Error((await r.json()).detail||"Export unavailable.");
      const file=URL.createObjectURL(await r.blob());
      const link=node("a","Download again");link.download="Tamban-"+Date.now()+"."+format;link.href=file;
      status.textContent="Download started. ";status.append(link);link.click();
      setTimeout(()=>URL.revokeObjectURL(file),60000);
    }catch(e){status.textContent=errorText(e);}
    finally{busy=false;trigger.disabled=false;setTimeout(()=>status.remove(),9000);}
  }
  function notice(message){
    const status=node("div",message,"station-toast");
    status.setAttribute("role","status");document.body.append(status);return status;
  }
  async function print(payload,name,rows){
    if(busy)return;
    const report=window.open("","_blank");
    if(!report){const m=notice("Allow pop-ups to open the printable PDF report.");setTimeout(()=>m.remove(),6500);return;}
    busy=true;trigger.disabled=true;
    report.document.body.textContent="Preparing the inspection report…";
    try {
      if(rows) {
        const details=[];
        for (const row of rows) {
          if(report.closed)return;
          details.push(await S.fullRecord(row));
        }
        rows=details;
      }
      if(!rows){
        const {filters,range,track_ids,...scope}=payload;
        const params=new URLSearchParams({...scope,...filters,range_name:range||"current_session",page_size:50,records_only:true});
        const seen=new Set();rows=[];
        let total;
        for(let page=1;;page++){
          if(report.closed)return;
          params.set("page",page);
          const data=await request("/api/history?"+params);
          if(page===1)total=data.total;
          if(data.total!==total)throw new Error("Records changed during export. Refresh and retry.");
          for(const row of data.items){
            const key=row.session_id+":"+row.track_id;
            if(seen.has(key))throw new Error("Session changed. Retry when inspection stops.");
            seen.add(key);
            if(!track_ids||track_ids.includes(row.track_id))rows.push(row);
          }
          if(page>=data.total_pages)break;
        }
        if(seen.size!==total || track_ids && rows.length!==track_ids.length)throw new Error("Saved records changed. Refresh and retry.");
      }
      if(!rows.length)throw new Error("No saved fish to print.");
      report.document.open();report.document.write(resultReportHtml(rows,{metadata:{source_name:name,session_id:payload.session_id},filter:name,gradeFor:automaticResultGrade}));
      report.document.close();report.focus();setTimeout(()=>{if(!report.closed)report.print();},350);
    }catch(e){if(!report.closed)report.document.body.textContent=errorText(e);}
    finally{busy=false;trigger.disabled=false;}
  }
  S.print=print;
  function research(scope, initial="summary"){
    const dialog=modal("Research dataset ZIP");
    const label=node("label","Evidence mode"),level=node("select"),description=node("p"),status=node("p"),progress=node("progress");
    const files={summary:"Fish grades, summary CSV and JSON.",recorded:"Summary, recorded evidence and provenance for available fish.",full:"Summary, measurements, masks, retained images, evidence and provenance when available."};
    for(const [value,text] of [["summary","Quick grade"],["recorded","Recorded evidence"],["full","Full evidence"]])level.add(new Option(text,value));
    level.value=initial;
    level.onchange=()=>{description.textContent=files[level.value];};level.onchange();label.append(level);
    const actions=node("div",null,"station-actions");
    let url,cancelled=false;
    const cancel=button("Cancel",async()=>{
      if(!busy)return dialog.close();
      cancelled=true;cancel.disabled=true;status.textContent="Cancelling…";
    });
    const start=button("Prepare ZIP",async()=>{
      if(busy||researchExportInFlight||exportInFlight)return;
      busy=true;cancelled=false;trigger.disabled=level.disabled=start.disabled=true;
      dialog.querySelector("header button").disabled=true;progress.hidden=false;
      status.textContent="Preparing archive…";
      try{
        const job=await request("/api/export/research?background=true",{...scope.payload,detail:level.value});
        url="/api/export/research/"+encodeURIComponent(job.job_id);
        for(;;){
          if(cancelled){await request(url,undefined,"DELETE");status.textContent="Export cancelled.";return;}
          const info=await request(url);
          if(info.status==="error")throw new Error(info.error||"Archive failed.");
          if(info.status==="ready"&&!cancelled){
            const link=node("a","Download ZIP","button primary");
            link.download="";link.href=url+"/download";
            link.onclick=()=>{link.remove();status.textContent="Download requested. Prepare a new ZIP for another copy.";};
            const bytes=info.size_bytes;
            const size=bytes>=1048576?(bytes/1048576).toFixed(2)+" MiB":bytes>=1024?(bytes/1024).toFixed(1)+" KiB":bytes+" bytes";
            status.textContent="Archive ready"+(bytes?" · "+size:"");
            actions.replaceChildren(button("Close",()=>dialog.close()),link);
            return;
          }
          if(["cancelled","cancelling"].includes(info.status)){status.textContent="Cancelled.";return;}
          if(info.total_fish){progress.max=info.total_fish;progress.value=info.processed_fish;}
          status.textContent=info.stage+(info.total_fish?" · "+info.processed_fish+" / "+info.total_fish+" fish":"");
          await new Promise(r=>setTimeout(r,450));
        }
      } catch(e){status.textContent=errorText(e);}
      finally{busy=false;trigger.disabled=start.disabled=cancel.disabled=false;level.disabled=!!actions.querySelector("a");dialog.querySelector("header button").disabled=false;progress.hidden=true;}
    },"button primary");
    dialog.oncancel=e=>{if(busy)e.preventDefault();};
    status.setAttribute("role","status");progress.hidden=true;progress.setAttribute("aria-label","Archive progress");
    actions.append(cancel,start);
    dialog.append(node("p","Scope · "+scope.name),label,description,progress,status,actions);
  }
  S.exports=()=>{
    if(!menu.hidden)return close();
    const list=scopes();
    menu.replaceChildren();
    const select=node("select");select.setAttribute("aria-label","Export scope");
    list.forEach(({name},i)=>select.add(new Option(name,i)));
    const action=(name,fn)=>menu.append(button(name,()=>{close();fn(list[Number(select.value)]);},"menu-command"));
    if(list.length){
      menu.append(node("small","Export scope"),select);
      action("Export CSV",s=>download("csv",s));
      action("Export Excel",s=>download("xlsx",s));
      action("Export PDF report",s=>print(s.payload,s.name,s.rows));
      action("Research dataset ZIP",research);
    }
    if(selectedView==="analytics" && by("sa-chart-grid")){
      const chart=node("select");chart.setAttribute("aria-label","Chart to download");
      for(const card of document.querySelectorAll(".ax-chart:not(.hidden)"))if(card.querySelector("svg.ax-chart-svg"))chart.add(new Option(card.querySelector("h3").textContent,card.dataset.chart));
      if(chart.options.length){
        menu.append(node("small","Chart"),chart);
        action("Chart CSV",()=>TambanAnalytics.exportCsv(chart.value));
        action("Chart PNG",()=>TambanAnalytics.exportPng(chart.value));
      }
    }
    action(list.length?"Choose sessions and columns…":"Saved sessions & complete archive…",()=>selectedView==="history"?openHistoryExport():openExport());
    menu.hidden=false;trigger.setAttribute("aria-expanded","true");menu.querySelector("select,button").focus();
  };
  // Media owns a separate modal. Its menu travels with the uploaded results.
  const media=by("upload-dataset");
  by("media-fullscreen").before(media);
  media.querySelector("summary").textContent="Export";
  document.addEventListener("click",e=>{if(!media.contains(e.target))media.open=false;});
  document.addEventListener("keydown",e=>{if(e.key==="Escape" && media.open){
    media.open=false;media.querySelector("summary").focus();e.stopImmediatePropagation();
  }},true);
  by("upload-results-disclosure").querySelector("summary").textContent="Inspection results";
  const choices=media.querySelector(".media-dataset-exports");
  const pdf=button("PDF report",()=>exportResultsPdf());
  choices.prepend(pdf);
  media.addEventListener("toggle",()=>{pdf.disabled=!resultDatasets.upload.rows.length;});
  for(const id of ["results-export-csv","results-export-research"]){
    const b=by(id);b.textContent=id.endsWith("csv")?"Filtered fish CSV":"Filtered fish ZIP";
    choices.append(b);
  }
  const scopePicker=node("select");
  scopePicker.setAttribute("aria-label","Research ZIP scope");
  const zip=button("Research dataset ZIP",()=>{
    const dataset=resultDatasets.upload, all=dataset.rows, rows=selectedResultEvents();
    const current=scopePicker.value==="filtered";
    const target=current?rows:all;
    const ids=[...new Set(target.map(row=>row.learning?.observation_id).filter(Boolean))];
    const {video_job_id, learning_source_id}=dataset.metadata;
    const payload=ids.length?{observation_ids:ids}:video_job_id?{video_job_id,fish_ids:target.map(row=>row.id??row.track_id)}
      :learning_source_id&&!current?{source_id:learning_source_id}:null;
    if(!payload){by("upload-research-status").textContent="No retained evidence for this selection. Choose all fish or analyze the original media again.";return;}
    media.open=false;
    const scope=(current?"Filtered fish":"All analyzed fish")+" ("+target.length+")";
    research({name:scope+(ids.length&&ids.length<target.length?" · "+ids.length+" with retained observations":""),payload});
  });
  choices.prepend(scopePicker,zip);
  for(const id of ["results-export-research","upload-summary-zip","upload-research-zip","upload-complete-zip"])by(id).hidden=true;
  media.addEventListener("toggle",()=>{
    if(!media.open)return;
    const rows=selectedResultEvents(), all=resultDatasets.upload.rows.length;
    scopePicker.replaceChildren(new Option("All analyzed fish ("+all+")","all"));
    if(rows.length && rows.length<all)scopePicker.add(new Option("Filtered fish ("+rows.length+")","filtered"));
    scopePicker.hidden=scopePicker.options.length<2;
    zip.disabled=!all;pdf.disabled=!rows.length;
    pdf.textContent=rows.length<all?"Filtered PDF report":"PDF report";
    by("results-export-csv").hidden=!rows.length||rows.length===all;
    zip.textContent="Research dataset ZIP";
  });
})();
