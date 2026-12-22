/* Saved-data analytics. Rendering and navigation never request inference. */
(() => {
'use strict';
const GRADES=['Class A','Class B','Class C','Rejected','Ungraded'];
const COLORS={'Class A':'#087664','Class B':'#175cba','Class C':'#b54d0a',Rejected:'#b52e40',Ungraded:'#546c7a'};
const NS='http://www.w3.org/2000/svg';
const DEFINITIONS=[
 ['grades','Fish grade distribution','Original final grades · select a category to inspect its fish','overview grades','doughnut'],
 ['stack','Grade mix over time','Unique fish by period · select a grade to view records','overview grades','stacked'],
 ['activity','Inspection activity','Completed inspections over time','overview','line'],
 ['throughput','Inspection throughput','Fish per active minute by completed session','performance','line'],
 ['latency','Processing time','Mean processing time per fish by period','overview performance','line'],
 ['rejections','Rejection reasons','Each recorded reason counts once per fish','grades','bars'],
 ['defects','Defect frequency','Recorded findings, including suspected surface damage','evidence grades','bars'],
 ['usage','Supporting features used','Unique fish with a recorded contribution to grading','evidence','bars'],
 ['grade-trends','Grade trends','Final grades over the selected time intervals','grades','line'],
 ['coverage','Graded vs. Ungraded','Class A/B/C, Rejected and Ungraded remain distinct','grades','bars'],
 ['anatomy','Anatomical detection and association','Unique fish with recorded raw detections or assigned parts','evidence','bars'],
 ['reasons','Common Ungraded reasons','Recorded reasons only · one fish may have several reasons','grades evidence','bars'],
 ['performance','Session performance','AI processing FPS and camera preview FPS are separate measurements','performance','bars'],
 ['comparison','Session comparison','Unique fish by saved session in the selected scope','performance','stacked'],
 ['support','Detection confidence and grading support','Recorded evidence strength, not measured accuracy','evidence performance','bars'],
 ['part-quality','Average part quality scores','Recorded Head, Body and Tail quality support','evidence','bars'],
 ['color-trend','Colour measurement trend','Recorded whole-fish hue and yellow colour proxy over time','evidence','line'],
 ['decision-timing','Conveyor decision timing','Recorded decision latency and deadline outcomes','performance','bars']
];
const state={mounted:false,visible:false,tab:'overview',sessions:[],data:null,scope:{session_id:'',start_date:'',end_date:''},mode:'',interval:'day',performance:'stage_ms',support:'detection_confidence',color:'mean_hue_deg',decision:'latency',comparisons:null,charts:new Map(),request:0,controller:null,onRecords:null,onSessions:null,loaded:false,timezone:preferredTimezone(),cursor:null,pollTimer:null,inFlight:false,errors:0,context:{},runtime:null,sessionPage:1,sessionPages:1,sessionRequest:0,sessionController:null,sessionLabels:new Map(),knownLatest:new Set(),observers:[],handlers:{}};
const $=id=>document.getElementById(id);
const number=value=>value===null||value===undefined||value===''||!Number.isFinite(Number(value))?null:Number(value);
const n=value=>Math.max(0,number(value)??0);
const fmt=value=>number(value)===null?'Not recorded':Number(value).toLocaleString(undefined,{maximumFractionDigits:1});
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=String(text);return e;}
function sv(tag,attrs,text){const e=document.createElementNS(NS,tag);for(const[k,v]of Object.entries(attrs||{}))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=String(text);return e;}
function button(label,fn,cls){const b=el('button',cls||'button quiet',label);b.type='button';b.addEventListener('click',fn);return b;}
function status(text,error){const e=$('sa-status');if(e){e.textContent=text;e.classList.toggle('error',!!error);}}
function sessionLabel(session){
 const date=new Date(session.started_at);const dateText=session.started_at&&Number.isFinite(date.getTime())?new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short',timeZone:state.timezone}).format(date):'Saved session';
 return (session.operator?.name?session.operator.name+' · ':'')+dateText+' · '+String(session.session_id||'').slice(-10);
}
function icon(min){return'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="'+(min?'M3 8h5V3m8 0v5h5M8 21v-5H3m18 0h-5v5':'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5')+'"/></svg>';}
function options(){
 const selected=state.mode||$('sa-session')?.value||'',special=['','current','latest','custom'];
 const sticky=selected&&!special.includes(selected)&&!state.sessions.some(session=>session.session_id===selected)?'<option value="'+esc(selected)+'">'+esc(state.sessionLabels.get(selected)||'Selected session · '+selected.slice(-12))+'</option>':'';
 return '<option value="">All Sessions</option><option value="current">Current Session</option><option value="latest">Latest Session</option>'+sticky+state.sessions.map(session=>'<option value="'+esc(session.session_id)+'">'+esc(sessionLabel(session))+'</option>').join('')+'<option value="custom">Custom Date Range</option>';
}
function preferredTimezone(){
 try{const saved=localStorage.getItem('tamban.analytics.timezone');if(saved){new Intl.DateTimeFormat(undefined,{timeZone:saved});return saved;}}catch(_error){}
 return 'Asia/Manila';
}
function eventTime(value,dateOnly=false){
 const time=new Date(value);if(!value||!Number.isFinite(time.getTime()))return 'Not recorded';
 return new Intl.DateTimeFormat(undefined,dateOnly?{dateStyle:'medium',timeZone:state.timezone}:{timeStyle:'medium',timeZone:state.timezone}).format(time);
}
function mount(config){
 if(state.mounted)return;const target=config?.target||$('view-analytics');if(!target)return;
 state.onRecords=config?.onRecords;state.onSessions=config?.onSessions;state.embedded=config?.embedded===true;
 let deviceZone='UTC';try{deviceZone=Intl.DateTimeFormat().resolvedOptions().timeZone;}catch(_error){}
 const zones=[...new Set(['Asia/Manila','UTC',deviceZone,state.timezone])];
 target.innerHTML=`<div class="session-workspace analytics-workspace ax-dashboard">
 <div class="ax-session-toolbar">
  <details class="ax-runtime">
   <summary><span id="sa-sync-state" class="ax-live-indicator" role="status">Connecting to saved results</span></summary>
   <div class="ax-popover surface">
    <p id="sa-active-session">No active inspection session</p>
    <p id="sa-camera-state">Camera: not reported</p><p id="sa-model-state">Models: not reported</p>
    <p id="sa-compute-state">Compute: not reported</p><small id="sa-sync-time"></small>
   </div>
  </details>
  <details class="ax-export-menu" id="sa-export-menu">
   <summary class="button quiet">Export results</summary>
   <div class="ax-popover surface">
    <button id="sa-export-csv" type="button" class="button quiet" disabled>Download CSV</button>
    <button id="sa-export-xlsx" type="button" class="button quiet" disabled>Download Excel</button>
    <small id="sa-export-hint" hidden>Choose one session to enable CSV.</small>
   </div>
  </details>
 </div>
 <button type="button" id="sa-filter-toggle" class="button quiet" aria-controls="sa-filters" aria-expanded="false">Filters · All dates</button>
 <form id="sa-filters" class="ax-filterbar surface" aria-label="Analytics scope">
  <label>Period<select id="sa-period"><option value="">All dates</option><option value="1">Today</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="custom">Custom dates</option></select></label>
  <div class="ax-session-field"><span id="sa-session-label">Inspection session</span><div class="ax-session-picker">
   <button type="button" id="sa-session-toggle" class="ax-session-toggle" aria-haspopup="dialog" aria-expanded="false" aria-controls="sa-session-menu" aria-labelledby="sa-session-label sa-session-toggle">All Sessions</button>
   <div id="sa-session-menu" class="ax-session-menu" role="dialog" aria-label="Choose inspection session" hidden><label>Search sessions<input id="sa-session-search" type="search" placeholder="Date or session identifier" autocomplete="off"></label><div id="sa-session-options" role="listbox" aria-label="Saved sessions"></div><nav class="ax-session-pagination" aria-label="Session result pages"><button id="sa-session-prev" type="button">Previous</button><span id="sa-session-page">Page 1</span><button id="sa-session-next" type="button">Next</button></nav></div>
   <select id="sa-session" class="ax-hidden-select" aria-hidden="true" tabindex="-1">${options()}</select>
  </div></div>
  <label class="ax-date-label">From<input id="sa-start" type="date"></label><label class="ax-date-label">To<input id="sa-end" type="date"></label>
  <label>Final grade<select id="sa-grade"><option value="">All grades</option>${GRADES.map(grade=>'<option>'+esc(grade)+'</option>').join('')}</select></label>
  <label>Models<select id="sa-model"><option value="">All combinations</option></select></label>
  <label>Source<select id="sa-source"><option value="">All sources</option></select></label>
  <label>Timezone<select id="sa-timezone">${zones.map(zone=>'<option value="'+esc(zone)+'">'+esc(zone)+'</option>').join('')}</select></label>
  <div class="ax-filter-actions"><button type="submit" class="button primary">Apply filters</button><button type="button" id="sa-refresh" class="button quiet">Refresh</button></div>
 </form>
 <p class="sw-status ax-status" id="sa-status" role="status" aria-live="polite"></p>
 <div id="sa-kpis" class="ax-kpis" aria-label="Finalized inspection totals"></div><div id="sa-operations" class="ax-operations" aria-label="Inspection operations"></div>
 <div class="ax-tabbar" role="tablist" aria-label="Session charts">${[['overview','Overview'],['grades','Grades'],['evidence','Model evidence'],['performance','Performance']].map(([id,label])=>'<button type="button" role="tab" id="sa-tab-'+id+'" data-analytics-tab="'+id+'" aria-controls="sa-chart-grid" aria-selected="'+(id==='overview')+'" tabindex="'+(id==='overview'?0:-1)+'">'+label+'</button>').join('')}</div>
 <div class="ax-chart-grid" id="sa-chart-grid" role="tabpanel" aria-labelledby="sa-tab-overview"></div>
 <section class="ax-latest surface" aria-labelledby="sa-latest-title">
  <header><div><h3 id="sa-latest-title">Recent inspections</h3><p id="sa-latest-note"></p></div><div class="ax-latest-actions"><span id="sa-new-records" role="status" aria-live="polite"></span><button type="button" class="button quiet" id="sa-records">View filtered history</button></div></header>
  <div class="ax-latest-scroll" role="region" aria-label="Recent inspections table" tabindex="0">
   <table class="ax-latest-table"><thead><tr><th scope="col">Fish ID</th><th scope="col">Inspection time</th><th scope="col">Grade</th><th scope="col">Grading support</th><th scope="col">Detected parts</th><th scope="col">Session</th><th scope="col">Evidence</th></tr></thead><tbody id="sa-latest-body"><tr><td colspan="7">Loading saved inspections…</td></tr></tbody></table>
  </div>
 </section>
 </div>`;
 $('sa-timezone').value=state.timezone;
 const filtersToggle=$('sa-filter-toggle');
 filtersToggle.addEventListener('click',()=>{
  const open=filtersToggle.getAttribute('aria-expanded')!=='true';
  filtersToggle.setAttribute('aria-expanded',String(open));
 });
 $('sa-period').addEventListener('change',()=>{
   const period=$('sa-period').value;
   $('sa-filters').classList.toggle('has-custom-dates',period==='custom');
   if(period==='custom'){$('sa-start').focus();return;}
   $('sa-start').value='';$('sa-end').value='';
   void applyScope();
 });
 window.Station?.loadFacets?.();
 for(const definition of DEFINITIONS)createChart(definition);
 $('sa-filters').addEventListener('submit',event=>{
  event.preventDefault();
  if(filtersToggle.offsetWidth && !($('sa-start').value && $('sa-end').value && $('sa-start').value>$('sa-end').value)){
   filtersToggle.setAttribute('aria-expanded','false');filtersToggle.focus();
  }
  void applyScope();
 });
 $('sa-session').addEventListener('change',()=>{updateSessionControl();if($('sa-session').value==='custom')$('sa-start').focus();else void applyScope();});
 $('sa-refresh').addEventListener('click',()=>void refresh());
 $('sa-records').addEventListener('click',()=>void records({}));
 for(const format of ['csv','xlsx'])$('sa-export-'+format).addEventListener('click',()=>{
  $('sa-export-menu').open=false;
  $('sa-export-menu').querySelector('summary').focus();
  void exportSelection(format);
 });
 $('sa-session-toggle').addEventListener('click',()=>{const open=$('sa-session-menu').hidden;$('sa-session-menu').hidden=!open;$('sa-session-toggle').setAttribute('aria-expanded',String(open));if(open)$('sa-session-search').focus();});
 $('sa-session-menu').addEventListener('keydown',event=>{
  if(!['ArrowDown','ArrowUp'].includes(event.key))return;
  const choices=[...$('sa-session-options').children];
  if(!choices.length)return;
  const current=choices.indexOf(event.target);
  if(current<0&&event.target!==$('sa-session-search'))return;
  const next=event.key==='ArrowDown'?Math.min(current+1,choices.length-1):current>0?current-1:-1;
  event.preventDefault();
  (choices[next]||$('sa-session-search')).focus();
 });
 let searchTimer=null;$('sa-session-search').addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>void loadSessions(true),250);});state.clearSearchTimer=()=>clearTimeout(searchTimer);
 $('sa-session-prev').addEventListener('click',()=>{if(state.sessionPage>1){state.sessionPage--;void loadSessions();}});
 $('sa-session-next').addEventListener('click',()=>{if(state.sessionPage<state.sessionPages){state.sessionPage++;void loadSessions();}});
 for(const tab of target.querySelectorAll('[data-analytics-tab]')){
  tab.addEventListener('click',()=>selectTab(tab.dataset.analyticsTab));
  tab.addEventListener('keydown',event=>{const tabs=[...target.querySelectorAll('[data-analytics-tab]')],index=tabs.indexOf(tab),next=event.key==='ArrowRight'?tabs[(index+1)%tabs.length]:event.key==='ArrowLeft'?tabs[(index+tabs.length-1)%tabs.length]:event.key==='Home'?tabs[0]:event.key==='End'?tabs.at(-1):null;if(next){event.preventDefault();next.focus();selectTab(next.dataset.analyticsTab);}});
 }
 state.handlers.visibility=()=>{if(document.hidden)stopPolling();else if(state.visible)void syncSaved(false,true);};
 state.handlers.fullscreen=syncFullscreen;
 state.handlers.outside=event=>{
  if(!$('sa-session-menu').hidden&&!event.target.closest('.ax-session-picker'))closeSessionMenu();
  for(const popup of target.querySelectorAll('.ax-session-toolbar details[open]'))if(!popup.contains(event.target))popup.open=false;
 };
 state.handlers.key=event=>{
  if(event.key!=='Escape')return;
  if(!$('sa-session-menu').hidden){closeSessionMenu();$('sa-session-toggle').focus();}
  const popup=event.target.closest?.('.ax-session-toolbar details[open]');
  if(popup){popup.open=false;popup.querySelector('summary').focus();}
  const card=document.querySelector('.ax-chart-fullscreen-fallback');
  if(card){event.preventDefault();event.stopImmediatePropagation();card.classList.remove('ax-chart-fullscreen-fallback');syncFullscreen();}
 };
 document.addEventListener('visibilitychange',state.handlers.visibility);document.addEventListener('fullscreenchange',state.handlers.fullscreen);document.addEventListener('click',state.handlers.outside);document.addEventListener('keydown',state.handlers.key,true);
 if(typeof ResizeObserver==='function'){let width=0;const chartObserver=new ResizeObserver(entries=>{const next=entries[0]?.contentRect.width||0;if(Math.abs(next-width)>1){width=next;if(state.data)renderCharts();}});chartObserver.observe($('sa-chart-grid'));state.observers.push(chartObserver);}else{state.handlers.resize=()=>{if(state.data)renderCharts();};window.addEventListener('resize',state.handlers.resize);}
 state.mounted=true;updateSessionControl();selectTab(state.tab);
}
function closeSessionMenu(){if($('sa-session-menu'))$('sa-session-menu').hidden=true;$('sa-session-toggle')?.setAttribute('aria-expanded','false');}
function updateSessionControl(){
 const selected=$('sa-session')?.value||'',name=selected==='current'?'Current Session':selected==='latest'?'Latest Session':selected==='custom'?'Custom Date Range':selected?(state.sessionLabels.get(selected)||'Selected session · '+selected.slice(-12)):'All Sessions';
 if($('sa-session-toggle'))$('sa-session-toggle').textContent=name;
 const target=$('sa-session-options');if(!target)return;target.replaceChildren();
 const choices=[['','All Sessions'],['current','Current Session'],['latest','Latest Session'],...state.sessions.map(session=>[session.session_id,sessionLabel(session)])];
 for(const [value,label] of choices){
  const choice=button(label,()=>{
   $('sa-session').value=value;
   closeSessionMenu();
   $('sa-session-toggle').focus();
   $('sa-session').dispatchEvent(new Event('change',{bubbles:true}));
  },'ax-session-option');
  choice.setAttribute('role','option');
  choice.setAttribute('aria-selected',String(value===selected));
  choice.title=value||label;
  target.append(choice);
 }
 $('sa-session-page').textContent='Page '+state.sessionPage+' of '+state.sessionPages;$('sa-session-prev').disabled=state.sessionPage<=1;$('sa-session-next').disabled=state.sessionPage>=state.sessionPages;
}
function createChart([id,title,description,tabs,type]){
 const card=el('section','ax-chart surface');card.id='sa-chart-'+id;card.dataset.tabs=tabs;card.dataset.chart=id;card.setAttribute('aria-labelledby','sa-title-'+id);
 card.innerHTML='<header class="ax-chart-head"><div><h3 id="sa-title-'+id+'">'+esc(title)+'</h3><p>'+esc(description)+'</p></div><div class="ax-chart-actions"><button type="button" class="ax-export" data-chart-csv="'+id+'" title="Export chart data as CSV" aria-label="Export '+esc(title)+' as CSV">CSV</button><button type="button" class="ax-export" data-chart-png="'+id+'" title="Export graph as PNG" aria-label="Export '+esc(title)+' as PNG">PNG</button><button type="button" class="icon-button ax-expand" data-chart-fullscreen="'+id+'" title="Expand graph" aria-label="Expand '+esc(title)+'" aria-pressed="false">'+icon(false)+'</button></div></header><form class="ax-chart-context" aria-label="Fullscreen graph filters"><label>Session<select class="ax-context-session">'+options()+'</select></label><label>From<input type="date" class="ax-context-start"></label><label>Through<input type="date" class="ax-context-end"></label><button class="button primary" type="submit">Apply filters</button></form><div class="ax-local-controls"></div><div class="ax-chart-body" id="sa-'+id+'"></div><p class="ax-chart-note"></p>';
 $('sa-chart-grid').append(card);state.charts.set(id,{id,title,type,card,body:$('sa-'+id),rows:[],description});
 card.querySelector('[data-chart-fullscreen]').addEventListener('click',()=>void toggleFullscreen(id));card.querySelector('[data-chart-csv]').addEventListener('click',()=>exportCsv(id));card.querySelector('[data-chart-png]').addEventListener('click',()=>void exportPng(id));
 card.querySelector('.ax-chart-context').addEventListener('submit',e=>{e.preventDefault();$('sa-period').value='custom';$('sa-session').value=card.querySelector('.ax-context-session').value;$('sa-start').value=card.querySelector('.ax-context-start').value;$('sa-end').value=card.querySelector('.ax-context-end').value;void applyScope();});
 const controls=card.querySelector('.ax-local-controls');
 if(id==='activity'){controls.innerHTML='<label>Group by <select id="sa-interval"><option value="live">Live · last 60 minutes</option><option value="hour">Hourly</option><option value="day" selected>Daily</option><option value="week">Weekly</option><option value="month">Monthly</option></select></label>';$('sa-interval').addEventListener('change',()=>{state.interval=$('sa-interval').value;void load();});}
 if(id==='performance'){controls.innerHTML='<label>Measure <select id="sa-performance-mode"><option value="stage_ms">Processing stages (ms)</option><option value="ai_fps">AI processing FPS</option><option value="camera_fps">Camera preview FPS</option><option value="throughput">Fish per minute</option></select></label><span id="sa-performance-average"></span>';$('sa-performance-mode').addEventListener('change',()=>{state.performance=$('sa-performance-mode').value;renderCharts();});}
 if(id==='support'){controls.innerHTML='<label>Distribution <select id="sa-support-mode"><option value="detection_confidence">Model 1 detection confidence</option><option value="final_support">Final grading support</option><option value="averages">Average model support</option></select></label>';$('sa-support-mode').addEventListener('change',()=>{state.support=$('sa-support-mode').value;renderCharts();});}
 if(id==='color-trend'){controls.innerHTML='<label>Measure <select id="sa-color-mode"><option value="mean_hue_deg">Whole-fish hue (degrees)</option><option value="yellow_ratio_proxy">Yellow colour proxy (%)</option></select></label>';$('sa-color-mode').addEventListener('change',()=>{state.color=$('sa-color-mode').value;renderCharts();});}
 if(id==='decision-timing'){controls.innerHTML='<label>Measure <select id="sa-decision-mode"><option value="latency">First detection to decision (ms)</option><option value="deadlines">Decision deadline outcomes (fish)</option></select></label>';$('sa-decision-mode').addEventListener('change',()=>{state.decision=$('sa-decision-mode').value;renderCharts();});}
 if(id==='comparison')controls.innerHTML='<details class="ax-comparison-picker"><summary>Choose sessions</summary><div id="sa-comparison-sessions"></div></details>';
}
function selectTab(tab){
 state.tab=tab;
 for(const control of document.querySelectorAll('[data-analytics-tab]')){
  const active=control.dataset.analyticsTab===tab;
  control.setAttribute('aria-selected',String(active));
  control.tabIndex=active?0:-1;
 }
 $('sa-chart-grid').setAttribute('aria-labelledby','sa-tab-'+tab);
 for(const chart of state.charts.values())chart.card.classList.toggle('hidden',!chart.card.dataset.tabs.split(' ').includes(tab));
 if(state.data)renderCharts();
}
async function loadSessions(reset=false){
 if(reset)state.sessionPage=1;const version=++state.sessionRequest;state.sessionController?.abort();const controller=new AbortController();state.sessionController=controller;const timeout=setTimeout(()=>controller.abort(),15000);
 const query=new URLSearchParams({page:String(state.sessionPage),page_size:'25',timezone:state.timezone});const search=$('sa-session-search')?.value.trim();if(search)query.set('search',search);
 try{const response=await fetch('/api/sessions?'+query,{cache:'no-store',signal:controller.signal}),data=await response.json();if(version!==state.sessionRequest)return;if(!response.ok)throw new Error(data.detail||'Saved sessions could not be loaded.');
  state.sessions=Array.isArray(data.items)?data.items:[];state.sessionPages=Math.max(1,Number(data.total_pages)||1);for(const session of state.sessions)state.sessionLabels.set(session.session_id,sessionLabel(session));
  state.context={...state.context,current_session_id:data.current_session_id,active:data.active};state.onSessions?.(state.sessions);const selected=$('sa-session').value;$('sa-session').innerHTML=options();$('sa-session').value=selected;
  for(const chart of state.charts.values()){const select=chart.card.querySelector('.ax-context-session');select.innerHTML=options();select.value=selected;}updateSessionControl();
 }catch(error){if(error.name!=='AbortError')status(error.message,true);}finally{clearTimeout(timeout);}
}
async function applyScope(){
 const period=$('sa-period').value;
 if(Number(period)>0){
   const day=new Intl.DateTimeFormat('sv-SE',{timeZone:$('sa-timezone').value}).format(new Date());
   const first=new Date(day+'T00:00:00Z');first.setUTCDate(first.getUTCDate()-Number(period)+1);
   $('sa-start').value=first.toISOString().slice(0,10);$('sa-end').value=day;
 }
 const start=$('sa-start').value,end=$('sa-end').value;if(start&&end&&start>end){status('Choose an end date on or after the start date.',true);return;}
 const zone=$('sa-timezone').value;try{new Intl.DateTimeFormat(undefined,{timeZone:zone});}catch(_error){status('Choose a valid timezone.',true);return;}
 const zoneChanged=state.timezone!==zone;state.timezone=zone;try{localStorage.setItem('tamban.analytics.timezone',zone);}catch(_error){}
 state.mode=$('sa-session').value;state.scope={session_id:['','current','latest','custom'].includes(state.mode)?'':state.mode,start_date:start,end_date:end,grade:$('sa-grade').value,model_pair:$('sa-model').value,source:$('sa-source').value,timezone:zone};state.knownLatest.clear();
 const extra=[state.scope.grade,state.scope.source,state.scope.model_pair,state.mode].filter(Boolean).length;
 $('sa-filter-toggle').textContent='Filters · '+$('sa-period').selectedOptions[0].text+(extra?' · '+extra+' more':'');
 if(zoneChanged)void loadSessions();await load();
}
function query(){
 const range=state.mode==='current'?'current_session':state.mode==='latest'?'latest':state.scope.start_date||state.scope.end_date?'custom':'all';
 const params=new URLSearchParams({range_name:range,granularity:state.interval,timezone:state.timezone});for(const[key,value]of Object.entries(state.scope))if(value)params.set(key,value);return params;
}
async function load(){await syncSaved(true,false);}
function stopPolling(){clearTimeout(state.pollTimer);state.pollTimer=null;state.controller?.abort();state.request++;state.inFlight=false;}
async function syncSaved(force=false,quiet=true){
 if(!state.mounted||document.hidden||(!state.visible&&quiet))return;if(state.inFlight&&!force)return;
 clearTimeout(state.pollTimer);if(force){state.cursor=null;state.controller?.abort();}const version=++state.request,controller=new AbortController();state.controller=controller;state.inFlight=true;
 if(!quiet){status('Loading saved inspection analytics…');$('sa-kpis')?.setAttribute('aria-busy','true');}
 const params=query();if(state.cursor&&!force)params.set('cursor',state.cursor);const timer=setTimeout(()=>controller.abort(),20000);
 try{const response=await fetch('/api/analytics/sync?'+params,{signal:controller.signal,cache:'no-store'}),data=await response.json();if(version!==state.request)return;if(!response.ok)throw new Error(data.detail||'Saved analytics could not be loaded.');
  const previousSession=state.context.current_session_id,recovered=state.errors>0;state.context={current_session_id:data.current_session_id,active:data.session_active};state.cursor=data.cursor;state.errors=0;
  if(data.changed){const legacy=data.legacy_analytics||{};state.resolvedScope={...state.scope,session_id:data.analytics_v2?.scope?.session_id||state.scope.session_id||''};state.loaded=true;render({...legacy,analytics_v2:data.analytics_v2,latest_inspections:data.latest_inspections,latest_limit:data.latest_limit,total_inspected:data.total_inspected});syncContexts();}
  const syncStatus=$('sa-sync-state');
  if(syncStatus.textContent!=='Live saved results')syncStatus.textContent='Live saved results';
  syncStatus.classList.remove('is-reconnecting');$('sa-sync-time').textContent='Synced '+eventTime(data.server_time)+' · '+state.timezone;
  if(recovered&&!data.changed)status('Connection restored; saved results are current.');
  if(previousSession!==data.current_session_id)void loadSessions();updateRuntime();
 }catch(error){if(version!==state.request)return;if(error.name==='AbortError'&&(!state.visible||document.hidden))return;state.errors++;
  $('sa-sync-state').textContent='Reconnecting · saved results remain visible';$('sa-sync-state').classList.add('is-reconnecting');status(error.name==='AbortError'?'Saved analytics timed out; retrying automatically.':(window.Station?.errorText(error)||error.message)+' Retrying automatically.',true);
 }finally{clearTimeout(timer);if(version===state.request){state.inFlight=false;$('sa-kpis')?.setAttribute('aria-busy','false');if(state.visible&&!document.hidden)state.pollTimer=setTimeout(()=>void syncSaved(false,true),Math.min(30000,1500*Math.pow(2,Math.min(state.errors,4))));}}
}
function onStatus(snapshot){state.runtime=snapshot;if(state.visible&&state.mounted)updateRuntime();}
function updateRuntime(){
 const data=state.runtime||{};const values={'sa-camera-state':'Camera: '+(data.camera_status||'not reported'),'sa-model-state':'Models: '+(data.model_status||'not reported')+(data.segmenter_status?' / '+data.segmenter_status:''),'sa-compute-state':'Compute: '+(data.model_info?.detector?.device||data.device_report?.selected_device||'not reported')};
 for(const[id,value]of Object.entries(values))if($(id)&&$(id).textContent!==value)$(id).textContent=value;
 const id=state.context.current_session_id,text=id?((state.context.active?'Active session: ':'Last session: ')+(state.sessionLabels.get(id)||id.slice(-12))):'No active inspection session';if($('sa-active-session')&&$('sa-active-session').textContent!==text)$('sa-active-session').textContent=text;
}
function renderLatest(rows,total){
 const body=$('sa-latest-body');if(!body)return;body.replaceChildren();let fresh=0;
 for(const row of rows){const tr=el('tr');tr.dataset.inspectionId=row.inspection_id;const isNew=state.loaded&&state.knownLatest.size&&!state.knownLatest.has(row.inspection_id);if(isNew){tr.classList.add('ax-new-row');fresh++;}
  const identity=el('td');const name=el('strong','',row.fish_label||'Inspection');name.title=row.inspection_id;identity.append(name);if(row.thumbnail){const image=el('img','ax-inspection-thumb');image.src=row.thumbnail;image.alt='';image.loading='lazy';identity.prepend(image);}
  const timestamp=el('td','ax-inspection-time',eventTime(row.timestamp,true));
  if(timestamp.textContent!=='Not recorded')timestamp.append(el('small','',eventTime(row.timestamp)));
  tr.append(identity,timestamp);
  const grade=el('td'),badge=el('span','ax-grade-badge',row.final_grade||'Ungraded');badge.style.setProperty('--ax-grade',COLORS[row.final_grade]||COLORS.Ungraded);grade.append(badge);
  globalThis.TambanProvisional?.badge(grade,globalThis.TambanProvisional.read(row,row.final_grade));
  tr.append(grade,el('td','',row.final_grade==='Ungraded'||number(row.confidence)===null?'Not recorded':fmt(Number(row.confidence)*100)+'%'));
  tr.append(el('td','',row.parts?.length?row.parts.join(' · '):row.parts_recorded?'No parts recorded present':'Not recorded'));
  const session=el('td');session.append(button(state.sessionLabels.get(row.session_id)||String(row.session_id).slice(-12),()=>void records({session_id:row.session_id}),'ax-session-link'));session.title=row.session_id||'';tr.append(session);
  const details=el('td');details.append(button('View evidence',()=>void latestEvidence(row),'button quiet ax-evidence-link'));tr.append(details);body.append(tr);state.knownLatest.add(row.inspection_id);
 }
 if(!rows.length){const tr=el('tr'),td=el('td','ax-latest-empty','No finalized inspections match these filters.');td.colSpan=7;tr.append(td);body.append(tr);}
 if(state.knownLatest.size>500)state.knownLatest=new Set([...state.knownLatest].slice(-300));
 $('sa-latest-note').textContent=rows.length?'Latest '+rows.length+' of '+fmt(total)+' · '+state.timezone:'';$('sa-new-records').textContent=fresh?fresh+' new '+(fresh===1?'inspection':'inspections'):'';
}
async function latestEvidence(row){
 try{const params=new URLSearchParams({range_name:'all',session_id:row.session_id,track_id:String(row.track_id),page_size:'1',timezone:state.timezone});const response=await fetch('/api/history?'+params,{cache:'no-store'}),data=await response.json();if(!response.ok||!data.items?.length)throw new Error(data.detail||'This saved inspection is unavailable.');
  if(typeof window.TambanInspection?.openHistoricalAnalysis==='function')window.TambanInspection.openHistoricalAnalysis(data.items[0]);else await records({session_id:row.session_id,track_id:row.track_id});
 }catch(error){status(error.message,true);}
}
async function exportSelection(format){
 const scope=state.resolvedScope||state.scope;if(!state.data?.total_inspected){status('There are no inspections to export in this selection.',true);return;}
 if(format==='csv'&&!scope.session_id){status('Choose one session for CSV, or use Excel for multiple sessions.',true);return;}
 const payload={format,range:scope.start_date||scope.end_date?'custom':'all',timezone:state.timezone,complete_analysis:true};for(const key of ['session_id','start_date','end_date','grade'])if(scope[key])payload[key]=scope[key];
 try{const response=await fetch('/api/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!response.ok){const error=await response.json();throw new Error(error.detail||'Export failed.');}download(await response.blob(),'tamban_filtered_inspections.'+format);status('Exported the finalized inspections matching the selected filters.');}catch(error){status(error.message,true);}
}
function destroy(){
 stopPolling();state.sessionController?.abort();state.clearSearchTimer?.();for(const observer of state.observers)observer.disconnect();state.observers=[];
 document.removeEventListener('visibilitychange',state.handlers.visibility);document.removeEventListener('fullscreenchange',state.handlers.fullscreen);document.removeEventListener('click',state.handlers.outside);document.removeEventListener('keydown',state.handlers.key,true);if(state.handlers.resize)window.removeEventListener('resize',state.handlers.resize);
 state.mounted=false;state.visible=false;state.loaded=false;state.cursor=null;state.charts.clear();
}
function syncContexts(){for(const c of state.charts.values()){c.card.querySelector('.ax-context-session').value=state.mode;c.card.querySelector('.ax-context-start').value=state.scope.start_date;c.card.querySelector('.ax-context-end').value=state.scope.end_date;}$('sa-filters')?.classList.toggle('has-custom-dates',$('sa-period').value==='custom');}
async function refresh(){void loadSessions();await applyScope();}
async function onView(name){
 state.visible=name==='analytics';
 if(!state.embedded){document.documentElement.classList.toggle('analytics-view-open',state.visible);document.body.classList.toggle('analytics-view-open',state.visible);}
 if(!state.visible){stopPolling();closeSessionMenu();return;}if(!state.loaded)await refresh();else{void loadSessions();await syncSaved(false,true);}
}
function render(data){
 state.data=data;const dashboard=data.analytics_v2||{},kpis=dashboard.kpis||{},grades=kpis.grade_distribution||data.grade_distribution||{},total=number(kpis.total_inspected??data.total_inspected)??0;
 const perf=dashboard.performance||{},accepted=n(kpis.accepted_count),rejected=n(kpis.rejected_count);
 const pct=v=>total?fmt(100*v/total)+'%':'—';
 const cards=[
  ['Total inspected',fmt(total),fmt(kpis.session_count)+' sessions','All unique finalized fish','#0b6256'],
  ['Accepted',fmt(accepted),pct(accepted)+' acceptance','Class A, B or C as a share of all finalized fish',COLORS['Class A']],
  ['Rejected',fmt(rejected),pct(rejected)+' rejection','Rejected as a share of all finalized fish',COLORS.Rejected],
  ['Ungraded',fmt(kpis.ungraded_count),pct(n(kpis.ungraded_count))+' ungraded','No final class or rejection',COLORS.Ungraded],
  ['Grading coverage',pct(n(kpis.graded_count)),fmt(kpis.graded_count)+' graded','Accepted plus rejected, divided by total fish','#175cba'],
  ['Throughput',perf.fish_per_minute==null?'—':fmt(perf.fish_per_minute),'fish / active min','Requires complete sessions with recorded active duration','#137c92'],
  ['Avg. processing',perf.average_fish_processing_time_ms==null?'—':fmt(perf.average_fish_processing_time_ms)+' ms',fmt(perf.fish_processing_samples)+' timed fish','Mean recorded processing latency per timed fish','#80561d']
 ];
 $('sa-kpis').replaceChildren(...cards.map(([label,value,caption,title,color])=>{
   const card=el('article','ax-kpi surface');card.style.setProperty('--ax-grade',color);
   card.title=title;card.append(el('span','',label),el('strong','',value),el('small','',caption));return card;
 }));
 $('sa-operations').replaceChildren();
 window.Station?.analytics?.(dashboard);
 if(typeof savedAnalytics!=="undefined" && $("analytics-content")){
   savedAnalytics.data=data;
   $("analytics-content").classList.toggle("hidden",!total);
   if(typeof renderAnalyticsResearch==="function")renderAnalyticsResearch();
 }
 const hasSession=Boolean((state.resolvedScope||state.scope).session_id);
 $('sa-export-csv').disabled=!total||!hasSession;
 $('sa-export-xlsx').disabled=!total;
 $('sa-export-hint').hidden=!total||hasSession;
 renderLatest(data.latest_inspections||[],total);renderComparisonPicker();renderCharts();status(total?fmt(total)+' finalized inspections · '+fmt(kpis.session_count)+' sessions · updates automatically.':'No saved inspections match this scope.');updateRuntime();
}
function includedInComparison(session){
 return state.comparisons===null ? n(session.fish_count??session.event_count)>0 : state.comparisons.has(session.session_id);
}
function renderComparisonPicker(){
 const target=$('sa-comparison-sessions');
 if(!target)return;
 const sessions=state.data?.analytics_v2?.session_comparison||state.data?.session_activity||[];
 target.replaceChildren();
 if(!sessions.length){target.append(el('p','','No saved sessions in this scope.'));return;}
 for(const [title,selection] of [['With fish',null],['All',sessions],['Clear',[]]]){
  const action=el('button','text-button',title);action.type='button';
  action.addEventListener('click',()=>{
   state.comparisons=selection===null?null:new Set(selection.map(s=>s.session_id));
   renderComparisonPicker();renderCharts();
  });
  target.append(action);
 }
 for(const s of sessions){
  const label=el('label'),input=el('input');input.type='checkbox';input.value=s.session_id;
  input.checked=includedInComparison(s);
  input.addEventListener('change',()=>{
   if(state.comparisons===null)state.comparisons=new Set(sessions.filter(includedInComparison).map(item=>item.session_id));
   if(input.checked)state.comparisons.add(s.session_id);else state.comparisons.delete(s.session_id);
   renderCharts();
  });
  label.append(input,document.createTextNode(sessionLabel(s)+' · '+n(s.fish_count??s.event_count)+' fish'));target.append(label);
 }
}
function renderCharts(){
 if(!state.data)return;const data=state.data,v2=data.analytics_v2||{},k=v2.kpis||{},dist=k.grade_distribution||data.grade_distribution||{},total=n(k.total_inspected??data.total_inspected);
 draw('grades',GRADES.map(g=>({label:g,value:n(dist[g]),color:COLORS[g],filter:{grade:g}})),'doughnut',{total});
 const buckets=v2.activity?.items||[];
 const periodFilter=bucket=>['live','hour'].includes(state.interval)?null:bucketScope(bucket,state.interval);
 draw('stack',buckets.map(row=>({label:axisTime(row.bucket),value:row.fish_count,grades:row.grade_distribution,filter:periodFilter(row.bucket),period:true})),'stacked',{empty:'No recorded fish in this period.'});
 draw('latency',buckets.map(row=>({label:row.bucket,value:number(row.average_ms),filter:periodFilter(row.bucket)})),'line',{unit:'ms',empty:'No processing times were recorded.'});
 draw('throughput',(v2.session_comparison||[]).filter(s=>s.ended_at && number(s.fish_per_minute)!==null).reverse().map(s=>({label:s.started_at,value:s.fish_per_minute,filter:{session_id:s.session_id}})),'line',{unit:'fish/min',empty:'No complete sessions with recorded active time.'});
 for(const [id,values,empty] of [
   ['rejections',v2.rejection_reasons,'No rejection reasons recorded.'],
   ['defects',v2.defects,'No recorded defect findings.'],
   ['usage',v2.features_used,'No applied features recorded.']]){
   draw(id,Object.entries(values||{}).sort((a,b)=>b[1]-a[1]).map(([label,value])=>({
     label:label.replaceAll('_',' '),value,color:id==='rejections'?COLORS.Rejected:'#0e796b',
     filter:id==='rejections'?{grade:'Rejected',reason_code:label}:id==='defects'?{defect:label}:null
   })),'bars',{unit:'fish',empty});
 }
 draw('activity',(v2.activity?.items||[]).map(item=>({label:item.bucket,value:number(item.fish_count),filter:['live','hour'].includes(state.interval)?null:bucketScope(item.bucket,state.interval),session_ids:item.session_ids||[]})),'line',{empty:'No timestamped fish records are available for this scope.'});
 draw('grade-trends',(v2.activity?.items||[]).flatMap(item=>GRADES.map(grade=>({label:item.bucket,value:n(item.grade_distribution?.[grade]),series:grade,color:COLORS[grade]}))),'line',{empty:'No finalized grade trends are available for these filters.'});
 draw('coverage',[{label:'Class A / B / C',value:GRADES.slice(0,3).reduce((s,g)=>s+n(dist[g]),0),color:COLORS['Class A'],filter:{grade:'accepted'}},{label:'Rejected',value:n(dist.Rejected),color:COLORS.Rejected,filter:{grade:'Rejected'}},{label:'Ungraded',value:n(dist.Ungraded),color:COLORS.Ungraded,filter:{grade:'Ungraded'}}],'bars');
 const anatomy=v2.anatomical_association||{},anatomyRows=[];
 for(const region of ['Head','Body','Tail']){const item=anatomy[region]||{};anatomyRows.push({label:region+' · fish with raw detection',value:number(item.raw_count),series:'Raw',color:'#95a9b5'},{label:region+' · fish with assigned evidence',value:number(item.assigned_count),series:'Assigned',color:'#137c92'});}
 for(const region of ['Head','Body','Tail'])anatomyRows.push({label:region+' · present recorded evidence',value:number(anatomy[region]?.present_fish_count??data.anatomical_evidence?.[region]?.count),series:'Present',color:'#175cba',filter:{evidence_region:region}});
 draw('anatomy',anatomyRows,'bars',{empty:'Raw detections and part assignment were not recorded in this selection.'});
 const reasons=v2.ungraded_reasons||data.ungraded_reasons||{};
 draw('reasons',Object.entries(reasons).sort((a,b)=>n(b[1])-n(a[1])).map(([code,value])=>({label:code.replace(/^UG_/,'').replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase()),value:n(value),code,color:COLORS.Ungraded,filter:{grade:'Ungraded',reason_code:code}})),'bars',{empty:'No Ungraded reason codes were recorded.'});
 const perf=v2.performance||{};
 if(state.performance==='ai_fps'||state.performance==='camera_fps')draw('performance',(perf[state.performance]||[]).map(item=>({label:item.timestamp,value:number(item.value),session_id:item.session_id,color:state.performance==='ai_fps'?'#137c92':'#7e8791',filter:{session_id:item.session_id}})),'line',{unit:'FPS',empty:(state.performance==='ai_fps'?'AI processing':'Camera preview')+' FPS samples were not saved.'});
 else if(state.performance==='throughput')draw('performance',(v2.session_comparison||[]).map(item=>({label:String(item.session_id).slice(-14),value:number(item.fish_per_minute),session_id:item.session_id,filter:{session_id:item.session_id}})),'bars',{unit:'fish/min',empty:'Saved active inspection durations are required to calculate fish per minute.'});
 else{const stages=perf.stage_ms||data.performance||{};draw('performance',[['Model 1','model1_inference_ms'],['Model 2','model2_inference_ms'],['Grading','grading_engine_ms'],['Tracking','tracking_ms'],['Colour analysis','hsv_processing_ms'],['Total processing','total_processing_ms']].map(([label,key])=>({label,value:number(stages[key])})),'bars',{unit:'ms',empty:'Processing stage durations were not recorded.'});}
 $('sa-performance-average').textContent='Average image: '+(number(perf.average_image_processing_time_ms)===null?'Not recorded':fmt(perf.average_image_processing_time_ms)+' ms')+' · Per fish: '+(number(perf.average_fish_processing_time_ms??data.average_processing_time_ms)===null?'Not recorded':fmt(perf.average_fish_processing_time_ms??data.average_processing_time_ms)+' ms');
 const sessions=(v2.session_comparison||data.session_activity||[]).filter(includedInComparison);
 draw('comparison',sessions.map(s=>({label:sessionLabel(s),value:number(s.fish_count??s.event_count),grades:s.grade_distribution||{},session_id:s.session_id,partial_scope:s.partial_scope,filter:{session_id:s.session_id}})),'stacked',{empty:'No saved sessions are selected for comparison.'});
 if(state.support==='averages')draw('support',[['Model 1 detection',data.average_detection_confidence],['Final grading support',data.average_final_support??data.average_grade_confidence],['Best Model 2 evidence',data.average_best_evidence_support],['Anatomical coverage',data.average_evidence_coverage]].map(([label,value])=>({label,value:number(value)})),'bars',{unit:'%',empty:'Model support averages were not recorded.'});
 else draw('support',number(perf.distribution_samples?.[state.support])===0?[]:(perf.distributions?.[state.support]||[]).map(item=>({label:item.label,value:n(item.count),min:item.min,max:item.max,color:state.support==='final_support'?'#175cba':'#137c92'})),'bars',{empty:'This confidence/support distribution was not recorded in the selected fish.'});
 const qualities=data.average_part_quality_scores||{};
 const qualityRows=[];for(const region of ['Head','Body','Tail']){const value=qualities[region];if(value&&typeof value==='object')for(const[grade,score]of Object.entries(value))qualityRows.push({label:region+' · '+grade,value:number(score),color:COLORS[grade]||'#137c92',filter:{evidence_region:region}});else qualityRows.push({label:region,value:number(value),filter:{evidence_region:region}});}
 draw('part-quality',qualityRows,'bars',{unit:'%',empty:'Part quality scores were not recorded.'});
 const trend=Array.isArray(data.color_trend)?data.color_trend:[];
 draw('color-trend',trend.map(item=>({label:item.timestamp||'',value:number(item[state.color]),color:state.color==='mean_hue_deg'?'#b54d0a':'#137c92'})),'line',{unit:state.color==='mean_hue_deg'?'degrees':'%',empty:'Colour trend measurements were not recorded.'});
 const deadlines=data.decision_deadline_status_counts||{};
 draw('decision-timing',state.decision==='latency'?[{label:'First detection to decision',value:number(data.average_first_detection_to_decision_ms)}]:Object.entries(deadlines).map(([code,value])=>({label:code.replaceAll('_',' '),value:number(value)})),'bars',{unit:state.decision==='latency'?'ms':'fish',empty:'Conveyor decision timing was not recorded.'});
 const timing=state.charts.get('decision-timing');if(timing)timing.card.querySelector('.ax-chart-note').textContent=(data.decision_timing_scope||'Recorded scope')+' · latency in ms; deadline outcomes in fish';
}
function bucketScope(bucket,interval){
 if(interval==='hour')return {};
 const date=new Date(bucket);if(Number.isNaN(date.getTime()))return{};const end=new Date(date);
 if(interval==='month')end.setUTCMonth(end.getUTCMonth()+1);else end.setUTCDate(end.getUTCDate()+(interval==='week'?7:1));end.setUTCDate(end.getUTCDate()-1);
 return{start_date:date.toISOString().slice(0,10),end_date:end.toISOString().slice(0,10)};
}
function baseSvg(title,width,fullHeight){const root=sv('svg',{viewBox:'0 0 760 300',class:'ax-chart-svg',role:'group','aria-label':title,preserveAspectRatio:'xMidYMid meet'});const logicalWidth=Math.max(300,Math.min(1000,width||760));root.dataset.logicalWidth=String(logicalWidth);if(fullHeight)root.dataset.fullHeight=String(Math.max(200,fullHeight*logicalWidth/Math.max(1,width)));root.append(sv('title',{},title));return root;}
function draw(id,rows,type,config){
 const chart=state.charts.get(id);if(!chart)return;const opts=config||{};chart.rows=rows;chart.type=type;chart.options=opts;chart.body.replaceChildren();
 const available=rows.filter(item=>number(item.value)!==null);chart.card.querySelector('.ax-chart-note').textContent=opts.unit?'Recorded values · '+opts.unit:'';
 if(!available.length||(type==='doughnut'&&!available.some(item=>n(item.value)>0))){chart.body.append(el('p','ax-empty',opts.empty||'No fish records in this scope.'));return;}
 const width=chart.body.clientWidth||chart.lastWidth||760;chart.lastWidth=width;const graphic=baseSvg(chart.title,width,chart.card.classList.contains('is-fullscreen')?chart.body.clientHeight-(type==='stacked'?40:0):0);chart.svg=graphic;if(type==='doughnut')doughnut(graphic,available,opts);else if(type==='line')line(graphic,available,opts);else bars(graphic,rows,type,opts);chart.body.append(graphic);
 const legend=el('div','ax-chart-legend');
 if(type==='stacked')for(const grade of GRADES){const b=button(grade,()=>void records({grade}),'ax-legend-button');b.style.setProperty('--ax-grade',COLORS[grade]);legend.append(b);}
 if(type==='line')for(const series of [...new Set(rows.map(item=>item.series).filter(Boolean))]){const item=rows.find(row=>row.series===series),label=el('span','ax-legend-button',series);label.style.setProperty('--ax-grade',item.color||'#137c92');legend.append(label);}
 if(legend.children.length)chart.body.append(legend);
}
function bindPoint(element,item,label){
 element.append(sv('title',{},label));element.setAttribute('tabindex','0');element.setAttribute('role',item.filter?'button':'img');element.setAttribute('aria-label',label);
 if(item.filter){element.classList.add('ax-chart-selectable');element.addEventListener('click',event=>{event.stopPropagation();void records(item.filter);});element.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();event.stopPropagation();void records(item.filter);}});}
}
function sizeGraphic(root,normalHeight){const width=Number(root.dataset.logicalWidth)||760,height=Number(root.dataset.fullHeight)||normalHeight;root.dataset.logicalHeight=String(height);root.setAttribute('viewBox','0 0 '+width+' '+height);root.style.height=height+'px';return width;}
function doughnut(root,rows,opts){
 const width=sizeGraphic(root,200),height=Number(root.dataset.logicalHeight),cx=width*.27,cy=height*.49,r=root.dataset.fullHeight?Math.min(width*.22,height*.35):Math.min(68,width*.17),stroke=Math.max(24,r*.43),total=rows.reduce((sum,item)=>sum+n(item.value),0);let angle=-Math.PI/2;
 for(const item of rows)if(n(item.value)>0){const arc=n(item.value)/Math.max(1,total)*Math.PI*2,end=angle+arc,x=cx+r*Math.cos(angle),y=cy+r*Math.sin(angle),x2=cx+r*Math.cos(end),y2=cy+r*Math.sin(end),path=arc>=Math.PI*2-.001?sv('circle',{cx,cy,r,fill:'none',stroke:item.color,'stroke-width':stroke}):sv('path',{d:'M '+x+' '+y+' A '+r+' '+r+' 0 '+(arc>Math.PI?1:0)+' 1 '+x2+' '+y2,fill:'none',stroke:item.color,'stroke-width':stroke});bindPoint(path,item,item.label+': '+fmt(item.value)+' fish, '+fmt(n(item.value)/total*100)+'%');root.append(path);angle=end;}
 root.append(sv('text',{x:cx,y:cy+3,'text-anchor':'middle',class:'ax-svg-total'},fmt(total)),sv('text',{x:cx,y:cy+23,'text-anchor':'middle',class:'ax-svg-muted'},'unique fish'));
 const legendStep=root.dataset.fullHeight?Math.min(65,(height-40)/5):33;let y=(height-legendStep*4)/2;for(const item of rows){const compact=width<355,g=sv('g',{class:'ax-interactive-legend'}),left=width*.54;g.append(sv('rect',{x:left-4,y:y-20,width:width-left+1,height:30,rx:4,fill:'transparent','pointer-events':'all'}),sv('rect',{x:left,y:y-10,width:9,height:9,rx:2,fill:item.color}),sv('text',{x:left+15,y:compact?y-6:y,class:'ax-svg-label'},item.label),sv('text',{x:compact?left+15:width-7,y:compact?y+8:y,'text-anchor':compact?'start':'end',class:'ax-svg-label'},fmt(item.value)+' / '+fmt(total?n(item.value)/total*100:0)+'%'));bindPoint(g,item,item.label+': '+fmt(item.value)+' fish, '+fmt(total?n(item.value)/total*100:0)+'%');root.append(g);y+=legendStep;}
}
function bars(root,rows,type,opts){
 const width=sizeGraphic(root,Math.max(170,rows.length*30+18)),height=Number(root.dataset.logicalHeight),step=root.dataset.fullHeight?(height-18)/Math.max(1,rows.length):30,barHeight=Math.min(28,step*.63),max=Math.max(1,...rows.map(item=>n(item.value))),labelWidth=Math.min(width*.43,Math.max(110,Math.max(...rows.map(item=>['Raw','Assigned','Present'].includes(item.series)?15:Math.min(36,item.label.length)))*6.3+10)),barLeft=labelWidth+5,barRight=width-96,barWidth=Math.max(30,barRight-barLeft),limit=Math.max(12,Math.floor(labelWidth/6.3));
 for(let i=0;i<rows.length;i++){const item=rows[i],y=root.dataset.fullHeight?9+i*step+(step-barHeight)/2:9+i*step,g=sv('g',{}),value=number(item.value);let name=item.label;
 if(['Raw','Assigned','Present'].includes(item.series))name=item.label.split(' \u00b7 ')[0]+' / '+item.series.toLowerCase();
 const label=name.length>limit?name.slice(0,limit-1)+'\u2026':name;
 g.append(sv('text',{x:2,y:y+14,class:'ax-svg-label'},label),sv('rect',{x:barLeft,y,width:barWidth,height:barHeight,rx:4,fill:'#edf2f5'}));
 if(type==='stacked'){let x=barLeft;for(const grade of GRADES){const segment=n(item.grades?.[grade])/max*barWidth;if(segment>0){const rect=sv('rect',{x,y,width:segment,height:barHeight,fill:COLORS[grade]});bindPoint(rect,{filter:item.period?(item.filter?{...item.filter,grade}:null):{session_id:item.session_id,grade}},item.label+' / '+grade+': '+fmt(item.grades[grade]));g.append(rect);x+=segment;}}}
 else if(value!==null)g.append(sv('rect',{x:barLeft,y,width:Math.max(value>0?2:0,n(value)/max*barWidth),height:barHeight,rx:4,fill:item.color||'#137c92'}));
 const unit=item.unit||opts.unit;g.append(sv('text',{x:width-3,y:y+14,'text-anchor':'end',class:'ax-svg-label'},value===null?'Not recorded':fmt(value)+(unit?' '+unit:'')));bindPoint(g,item,item.label+(item.code?' ('+item.code+')':'')+': '+(value===null?'Not recorded':fmt(value)+(unit?' '+unit:'')));root.append(g);}
}
function timePositions(labels,left,right){
 const times=labels.map(value=>Date.parse(value)),valid=times.every(Number.isFinite),minimum=Math.min(...times),maximum=Math.max(...times);
 return labels.map((_value,index)=>valid&&maximum>minimum?left+(times[index]-minimum)/(maximum-minimum)*(right-left):labels.length===1?(left+right)/2:left+(right-left)*index/Math.max(1,labels.length-1));
}
function line(root,rows,opts){
 const width=sizeGraphic(root,220),height=Number(root.dataset.logicalHeight),max=Math.max(1,...rows.map(item=>n(item.value))),left=38,right=width-18,top=15,bottom=height-40;
 for(let tick=0;tick<=4;tick++){const y=bottom-(bottom-top)*tick/4;root.append(sv('line',{x1:left,y1:y,x2:right,y2:y,stroke:'#e1e9ee'}),sv('text',{x:left-7,y:y+4,'text-anchor':'end',class:'ax-svg-muted'},fmt(max*tick/4)));}
 const series=[...new Set(rows.map(item=>item.series||''))];
 for(const key of series){const items=rows.filter(item=>(item.series||'')===key),xs=timePositions(items.map(item=>item.label),left,right),points=items.map((item,i)=>({x:xs[i],y:bottom-n(item.value)/max*(bottom-top),item}));
 root.append(sv('polyline',{points:points.map(p=>p.x+','+p.y).join(' '),fill:'none',stroke:items[0]?.color||'#137c92','stroke-width':2.5}));
 for(const p of points){
  const circle=sv('circle',{cx:p.x,cy:p.y,r:4,fill:p.item.color||'#137c92',stroke:'#fff','stroke-width':1.5});
  bindPoint(circle,p.item,(key?key+' / ':'')+p.item.label+': '+fmt(p.item.value)+(opts.unit?' '+opts.unit:' fish'));
  root.append(circle);
 }
 if(key===series[0])drawTimeLabels(root,points,height);
 }
}

// Timestamps are spaced by elapsed time. Closely timed inspections can share a
// pixel, so reserve both endpoints and fit intermediate ticks into actual gaps.
function drawTimeLabels(root,points,height){
 const ticks=points.map(p=>({x:p.x,text:axisTime(p.item.label)})).sort((a,b)=>a.x-b.x);
 if(!ticks.length)return;
 const put=(tick,anchor)=>root.append(sv('text',{x:tick.x,y:height-15,'text-anchor':anchor,class:'ax-svg-muted'},tick.text));
 const first=ticks[0],last=ticks[ticks.length-1];
 if(first.x===last.x){put(first,'middle');return;}
 const span=tick=>tick.text.length*7+10;
 let edge=first.x+span(first);
 put(first,'start');
 const end=last.x-span(last);
 if(edge>end)return;
 for(const tick of ticks.slice(1,-1)){
  const half=span(tick)/2;
  if(tick.x-half<edge || tick.x+half>end)continue;
  put(tick,'middle');edge=tick.x+half;
 }
 put(last,'end');
}

function axisTime(value){
 if(/^\d{4}-\d{2}-\d{2}$/.test(String(value)))return String(value).slice(5);
 const date=new Date(value);if(!Number.isFinite(date.getTime()))return String(value).slice(0,16);
 return new Intl.DateTimeFormat(undefined,{timeZone:state.timezone,month:state.interval==='live'?undefined:'short',day:state.interval==='live'?undefined:'numeric',hour:'2-digit',minute:'2-digit'}).format(date);
}
function recordScope(filters,scope){
 const selected={...scope},applied={...(filters||{})};
 if(applied.start_date){selected.start_date=selected.start_date&&selected.start_date>applied.start_date?selected.start_date:applied.start_date;selected.end_date=selected.end_date&&selected.end_date<applied.end_date?selected.end_date:applied.end_date;delete applied.start_date;delete applied.end_date;}
 return {scope:selected,filters:applied};
}
async function records(filters){
 const card=document.fullscreenElement?.classList.contains('ax-chart')?document.fullscreenElement:document.querySelector('.ax-chart-fullscreen-fallback');if(card)await toggleFullscreen(card.dataset.chart);
 const result=recordScope(filters,state.resolvedScope||state.scope);state.onRecords?.(result.filters,result.scope);
}
async function toggleFullscreen(id){
 const card=state.charts.get(id)?.card;if(!card)return;if(document.fullscreenElement===card){await document.exitFullscreen();return;}if(card.classList.contains('ax-chart-fullscreen-fallback')){card.classList.remove('ax-chart-fullscreen-fallback');syncFullscreen();return;}
 syncContexts();try{if(card.requestFullscreen)await card.requestFullscreen();else throw new Error('Fullscreen unavailable');}catch(_){card.classList.add('ax-chart-fullscreen-fallback');}syncFullscreen();
}
function syncFullscreen(){for(const c of state.charts.values()){const full=document.fullscreenElement===c.card||c.card.classList.contains('ax-chart-fullscreen-fallback');c.card.classList.toggle('is-fullscreen',full);const control=c.card.querySelector('[data-chart-fullscreen]');control.innerHTML=icon(full);control.setAttribute('aria-pressed',String(full));control.setAttribute('aria-label',(full?'Minimize ':'Expand ')+c.title);control.title=full?'Exit graph fullscreen':'Expand graph';}document.body.classList.toggle('analytics-fullscreen-open',!!document.querySelector('.ax-chart-fullscreen-fallback'));if(state.data)renderCharts();}
function download(blob,filename){const url=URL.createObjectURL(blob),link=el('a');link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
function exportCsv(id){
 const c=state.charts.get(id);if(!c)return;const rows=c.rows.map(item=>({label:item.label,value:number(item.value),series:item.series||'',session_id:item.session_id||'',grade_distribution:item.grades?JSON.stringify(item.grades):'',scope_session:(state.resolvedScope||state.scope).session_id,start_date:state.scope.start_date,end_date:state.scope.end_date,unit:item.unit||c.options?.unit||'fish'})),keys=['label','value','series','session_id','grade_distribution','scope_session','start_date','end_date','unit'],cell=value=>'"'+String(value??'').replaceAll('"','""')+'"';
 download(new Blob([keys.join(',')+'\r\n'+rows.map(row=>keys.map(key=>cell(row[key])).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),'tamban_'+id+'.csv');
}
async function exportPng(id){
 const c=state.charts.get(id),graphic=c?.body.querySelector('svg');if(!graphic){status('This chart has no recorded data to export.',true);return;}
 try{
 const copy=graphic.cloneNode(true);copy.querySelectorAll('text').forEach(text=>{text.setAttribute('font-family','Arial, sans-serif');text.setAttribute('font-size',text.classList.contains('ax-svg-total')?'30':'12');text.setAttribute('fill','#173047');});
 const source=new XMLSerializer().serializeToString(copy),drawing='<svg xmlns="'+NS+'" width="1400" height="850"><rect width="1400" height="850" fill="white"/><text x="36" y="40" font-family="Arial" font-size="24" fill="#173047">'+esc(c.title)+'</text><text x="36" y="67" font-family="Arial" font-size="13" fill="#546c7a">'+esc(scopeLabel())+'</text><svg x="25" y="95" width="1350" height="710" viewBox="'+graphic.getAttribute('viewBox')+'">'+source.replace(/^<svg[^>]*>/,'').replace(/<\/svg>$/,'')+'</svg></svg>';
 const image=new Image(),url=URL.createObjectURL(new Blob([drawing],{type:'image/svg+xml'}));await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=reject;image.src=url;});const canvas=document.createElement('canvas');canvas.width=1400;canvas.height=850;canvas.getContext('2d').drawImage(image,0,0);URL.revokeObjectURL(url);const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));if(!blob)throw new Error('PNG could not be created.');download(blob,'tamban_'+id+'.png');
 }catch(error){status('Chart PNG could not be exported. '+(error.message||''),true);}
}
function scopeLabel(){const s=state.resolvedScope||state.scope;return(s.session_id?'Session '+s.session_id:'All saved sessions')+(s.start_date?' · from '+s.start_date:'')+(s.end_date?' through '+s.end_date:'');}
window.TambanAnalytics={mount,onView,refresh,onStatus,destroy,getTimezone:()=>state.timezone,selectTab,toggleFullscreen,exportCsv,exportPng,getScope:()=>({...state.resolvedScope||state.scope}),getSessions:()=>state.sessions,render,getState:()=>({tab:state.tab,mode:state.mode,scope:{...state.scope},interval:state.interval}),bucketScope,recordScope,timePositions};
})();
