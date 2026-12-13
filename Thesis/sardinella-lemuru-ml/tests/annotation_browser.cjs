/* Real Chromium interaction checks with a synthetic local fixture API. */
const fs=require('node:fs'),http=require('node:http'),os=require('node:os'),path=require('node:path');
const {spawn}=require('node:child_process'),assert=require('node:assert/strict');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'tamban-annotation-browser-'));
const pixels=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1ioAAAAASUVORK5CYII=','base64');
let doc={id:'image-one',filename:'fish.png',baseline_source:'clean-archive',dataset:'raw',width:100,height:80,revision:0,status:'Needs Review',flagged:true,verified_negative:false,scenario:'individual',masks:[],
 fish:[{id:'f1',bbox:[0,0,100,80],confidence:.8,source:'Model 1',status:'AI Proposed',missing:{}}],
 parts:[{id:'h1',bbox:[2,2,20,30],confidence:.6,source:'Model 2',status:'AI Proposed',part:'Head',grade:'Class A',fish_id:null,association_status:'UNASSIGNED'},
 {id:'b1',bbox:[25,2,70,60],source:'manual',confidence:null,status:'Human Corrected',part:'Body',grade:'Class A',fish_id:'f1',association_status:'Human Assigned',segmentation:{polygons:[[[25,2],[70,2],[70,60],[25,60]]],holes:[]}}]};
let second={...structuredClone(doc),id:'image-two',filename:'next-fish.png'};
second.parts[0].segmentation={polygons:[[[2,2],[20,2],[20,30],[2,30]]],holes:[]};second.parts[0].fish_id='f1';
const raw={...structuredClone(doc),id:'raw-image',filename:'raw-fish.png',baseline_source:null};
let noDetection={...structuredClone(doc),id:'no-detection',filename:'no-detection.png',fish:[],parts:[]};
const saves=[],requests=[];
let missingRoutes=false,failSaves=false,geometryWarning=false,noDetectionMode=false;
const server=http.createServer((req,res)=>{
 let body='';req.on('data',c=>body+=c);req.on('end',()=>{
  requests.push(req.url);res.setHeader('Content-Type','application/json');
  if(req.url==='/'){res.setHeader('Content-Type','text/html; charset=utf-8');return res.end('<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/assets/styles.css"><link rel="stylesheet" href="/assets/annotation-workspace.css"></head><body><div class="app-shell sidebar-collapsed" id="app-shell" data-view="annotation"><aside class="sidebar"><button id="sidebar-toggle" onclick="document.getElementById(\'app-shell\').classList.toggle(\'sidebar-collapsed\')">Navigation</button></aside><div class="app-main"><main class="content"><section class="view" id="view-annotation"><div id="annotation-root"></div></section></main></div></div><script src="/assets/annotation-canvas.js"></script><script src="/assets/annotation-workspace.js"></script></body></html>');}
  if(req.url.startsWith('/assets/')){const file=path.join('frontend',path.basename(req.url.split('?')[0]));res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':'text/css');return res.end(fs.readFileSync(file));}
  if(req.url.endsWith('/original')||req.url.endsWith('/thumbnail')){res.setHeader('Content-Type','image/png');return res.end(pixels);}
  if(missingRoutes){res.statusCode=404;return res.end('{"detail":"Not Found"}');}
  if(req.url==='/api/annotation-datasets/capabilities')return res.end(JSON.stringify({schema_version:2,model1:{available:false,name:'fixture unavailable'},model2:{available:false},sam3:{available:false,reason:'No integration supplied'},mobilesam:{available:false}}));
  if(req.url==='/api/annotation-datasets')return res.end(JSON.stringify({images:noDetectionMode?[noDetection]:[raw,doc,second]}));
  if(req.url==='/api/annotation-datasets/job')return res.end(JSON.stringify({status:'idle',done:0,total:0,errors:[]}));
  if(req.url==='/api/annotation-datasets/export?format=segmentation')return res.end('fixture export');
  if(req.url.endsWith('/connectivity'))return res.end(JSON.stringify({version:1,valid:true,fish:[{fish_id:'f1',status:geometryWarning?'Review geometry':'Connected'}],errors:[],warnings:geometryWarning?[{annotation_id:'h1',message:'h1: Head mask is not attached to the Body mask'}]:[]}));
  if(req.url.startsWith('/api/annotation-datasets/images/')){
    let current=req.url.includes('image-two')?second:req.url.includes('no-detection')?noDetection:doc;
    if(req.method==='PUT'){
      if(failSaves){res.statusCode=500;return res.end('{"detail":"Fixture disk save failed"}');}
      const p=JSON.parse(body);if(p.verify_image&&p.flagged){res.statusCode=422;return res.end('{"detail":"Image flagged for later review"}');}saves.push(p);current={...p,revision:current.revision+1};current.status=p.verify_image?'Human Verified':'Needs Review';if(p.id==='image-one')doc=current;else if(p.id==='image-two')second=current;else noDetection=current;
      return setTimeout(()=>res.end(JSON.stringify(current)),180);
    }
    return res.end(JSON.stringify(current));
  }
  res.statusCode=404;res.end('{"detail":"Not Found"}');
 });
});
let chrome,socket;
const watchdog=setTimeout(()=>{console.error('Browser test exceeded 45 seconds');socket?.close();chrome?.kill();server.close();process.exitCode=1;},45000);
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const port=server.address().port;
 chrome=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore',windowsHide:true});
 let debugPort;for(let i=0;i<100;i++){try{debugPort=fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0];break;}catch{await delay(100);}}
 assert(debugPort,'Chrome did not start');
 const targetUrl=process.env.ANNOTATION_LIVE_URL||('http://127.0.0.1:'+port+'/');
 const target=await(await fetch('http://127.0.0.1:'+debugPort+'/json/new?'+encodeURIComponent(targetUrl),{method:'PUT'})).json();
 socket=new WebSocket(target.webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let serial=0;const pending=new Map();
 socket.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(m.error):p.resolve(m.result);}else if(m.method==='Page.javascriptDialogOpening')call('Page.handleJavaScriptDialog',{accept:true});};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++serial;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});if(r.exceptionDetails)throw new Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const until=async expression=>{for(let i=0;i<120;i++){if(await evaluate(expression))return;await delay(50);}throw new Error('Timed out: '+expression);};
 const click=async id=>evaluate('document.getElementById('+JSON.stringify('an-'+id)+').click()');
 const key=async(key,extra={})=>evaluate('document.dispatchEvent(new KeyboardEvent("keydown",'+JSON.stringify({key,bubbles:true,...extra})+'))');
 const point=async(p,factor=1)=>evaluate('(()=>{const r=document.getElementById("an-stage").getBoundingClientRect(),s=Math.min((r.width-32)/100,(r.height-32)/80)*'+factor+';return {x:r.left+(r.width-100*s)/2+'+p[0]+'*s,y:r.top+(r.height-80*s)/2+'+p[1]+'*s};})()');
 const mouse=async(type,p)=>call('Input.dispatchMouseEvent',{type,x:p.x,y:p.y,button:type==='mouseMoved'?'none':'left',clickCount:type==='mouseMoved'?0:1,buttons:type==='mouseReleased'?0:1});
 const vertex=async p=>{await mouse('mousePressed',p);await mouse('mouseReleased',p);};
 await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
 await until('Boolean(window.TambanAnnotation)');
 if(process.env.ANNOTATION_LIVE_URL){
   await until('Boolean(document.querySelector("[data-view=annotation]"))');
   await evaluate('document.querySelector("[data-view=annotation]").click()');
   await until('document.getElementById("app-shell").dataset.view==="annotation" && document.querySelector("#an-models b[data-available=true]")');
   assert(await evaluate('document.getElementById("an-error").classList.contains("hidden")'),'Live annotation API must not show a route error');
   const before=await evaluate('document.getElementById("app-shell").classList.contains("sidebar-collapsed")');
   await click('nav');assert.notEqual(await evaluate('document.getElementById("app-shell").classList.contains("sidebar-collapsed")'),before);
   await click('fullscreen');await until('Boolean(document.fullscreenElement)');await click('fullscreen');await until('!document.fullscreenElement');
   assert(await evaluate('document.getElementById("annotation-root").getBoundingClientRect().height===window.innerHeight'));
   fs.mkdirSync('results/annotation_pilot/redesign',{recursive:true});
   const screenshot=await call('Page.captureScreenshot',{format:'png'});fs.writeFileSync('results/annotation_pilot/redesign/live-desktop.png',Buffer.from(screenshot.data,'base64'));
   console.log('PASS: actual local app navigation, model availability, API route recovery, sidebar collapse, fullscreen and full-height layout. No images imported or annotations changed.');
   await call('Browser.close');return;
 }
 await evaluate('window.TambanAnnotation.onView("annotation")');
 await until('Boolean(document.querySelector("[data-image]"))');
 assert.equal(await evaluate('document.querySelector("#an-filter option[value=flagged]")'),null,'The image browser must not expose the removed review-flag filter');
 await evaluate('document.getElementById("an-menu").open=true;document.querySelector("[data-action=dataset]").click()');
 await until('document.getElementById("an-settings").open');
 assert.equal(await evaluate('document.getElementById("an-flag")'),null,'Dataset settings must not expose the removed review flag');
 await click('settings-cancel');
 await until('!document.getElementById("an-settings").open');
 assert(await evaluate('document.getElementById("an-process").disabled'),'Missing AI models must not fake availability');
 await evaluate('document.querySelector("[data-image=image-one]").click()');
 await until('document.getElementById("an-filename").textContent==="fish.png"');
 assert.equal(await evaluate('document.getElementById("an-dataset").value'),'baseline');
 assert.equal(await evaluate('document.querySelectorAll("[data-image]").length'),2,'Clean baseline must exclude raw-only images');
 console.log('browser: image loaded');
 assert(await evaluate('document.getElementById("an-stage").getBoundingClientRect().width/document.getElementById("annotation-root").getBoundingClientRect().width>.74'));
 await evaluate('document.querySelector("[data-row=h1]").click()');
 await click('fit');await delay(80);
 await key('p');
 for(const p of [[2,10],[20,10]])await vertex(await point(p));
 await key(' ');await mouse('mousePressed',{x:400,y:350});await mouse('mouseMoved',{x:420,y:370});await mouse('mouseReleased',{x:420,y:370});await evaluate('document.dispatchEvent(new KeyboardEvent("keyup",{key:" ",bubbles:true}))');await click('fit');
 for(const p of [[20,30],[2,30]])await vertex(await point(p));
 await key('Enter');await key('v');
 await evaluate('document.getElementById("an-owner").value="f1";document.getElementById("an-owner").dispatchEvent(new Event("change",{bubbles:true}));document.getElementById("an-grade").value="Class C";document.getElementById("an-grade").dispatchEvent(new Event("change",{bubbles:true}));');
 await key('z',{ctrlKey:true});assert.equal(await evaluate('document.getElementById("an-grade").value'),'Class A');
 await key('z',{ctrlKey:true,shiftKey:true});assert.equal(await evaluate('document.getElementById("an-grade").value'),'Class C');
 await click('save');
 await until('document.getElementById("an-settings").open');
 await evaluate('document.getElementById("an-reviewer").value="Fixture reviewer";document.getElementById("an-settings-form").requestSubmit()');
 await until('document.getElementById("an-save-state").textContent==="Draft saved"');
 assert.equal(doc.parts[0].fish_id,'f1');assert.equal(doc.parts[0].grade,'Class C');
 assert.equal(Object.prototype.hasOwnProperty.call(saves.at(-1),'flagged'),false,'Legacy review flags must not be sent back to the API');
 assert.equal(doc.parts[0].segmentation.polygons[0].length,4);
 assert(Math.abs(doc.parts[0].segmentation.polygons[0][0][0]-2)<.05,'Polygon coordinates must stay native');
 assert.equal(saves.at(-1).verify_image,false);
 console.log('browser: first mask saved');
 await click('zoom-in');await delay(60);
 const before=await point([20,30],1.25),after=await point([22,32],1.25);
 await mouse('mousePressed',before);await mouse('mouseMoved',after);await mouse('mouseReleased',after);
 await click('save');await until('document.getElementById("an-save-state").textContent==="Draft saved"');
 assert(Math.abs(doc.parts[0].segmentation.polygons[0][2][0]-22)<.05,'Vertex drag after zoom must map to native coordinates');
 const savedGeometry=JSON.stringify(doc.parts[0].segmentation);
 await key(' ');await mouse('mousePressed',{x:400,y:350});await mouse('mouseMoved',{x:450,y:380});await mouse('mouseReleased',{x:450,y:380});await evaluate('document.dispatchEvent(new KeyboardEvent("keyup",{key:" ",bubbles:true}))');
 await click('fit');await click('original');await click('fit');
 await click('nav');assert.equal(await evaluate('document.getElementById("app-shell").classList.contains("sidebar-collapsed")'),false);await click('nav');
 await click('panel');assert(await evaluate('document.getElementById("annotation-root").classList.contains("an-panel-hidden")'));await click('panel');
 await click('fullscreen');await until('Boolean(document.fullscreenElement)');await click('fullscreen');await until('!document.fullscreenElement');
 await call('Emulation.setDeviceMetricsOverride',{width:1200,height:800,deviceScaleFactor:1,mobile:false});await delay(100);
 await click('save');await until('document.getElementById("an-save-state").textContent==="Draft saved"');assert.equal(JSON.stringify(doc.parts[0].segmentation),savedGeometry,'Resizing and panning must not mutate geometry');
 // Autosave remains draft, including after undo and browser-recovery restoration.
 console.log('browser: geometry / viewport checks passed');
 await evaluate('document.getElementById("an-grade").value="Class B";document.getElementById("an-grade").dispatchEvent(new Event("change",{bubbles:true}))');
 await until('document.getElementById("an-save-state").textContent==="Draft saved"');assert.equal(saves.at(-1).verify_image,false);assert.equal(doc.parts[0].grade,'Class B');
 // Restore an unsaved browser draft against the same server revision.
 console.log('browser: autosave checks passed');
 await evaluate('document.getElementById("an-grade").value="Class C";document.getElementById("an-grade").dispatchEvent(new Event("change",{bubbles:true}))');
 await call('Page.navigate',{url:'http://127.0.0.1:'+port+'/'});await until('Boolean(window.TambanAnnotation)&&document.getElementById("an-filename").textContent==="Dataset Annotation"');await evaluate('window.TambanAnnotation.onView("annotation")');await until('Boolean(document.querySelector("[data-image]"))');
 await evaluate('document.querySelector("[data-image=image-one]").click()');await until('document.getElementById("an-confirm").open');await click('confirm-ok');await until('document.getElementById("an-filename").textContent==="fish.png"');
 await evaluate('document.querySelector("[data-row=h1]").click()');assert.equal(await evaluate('document.getElementById("an-grade").value'),'Class C');
 fs.mkdirSync('results/annotation_pilot/redesign',{recursive:true});
 await click('fit');await delay(100);let shot=await call('Page.captureScreenshot',{format:'png'});fs.writeFileSync('results/annotation_pilot/redesign/desktop.png',Buffer.from(shot.data,'base64'));
 geometryWarning=true;await click('verify-image');await until('document.getElementById("an-confirm").open');
 assert(await evaluate('document.getElementById("an-confirm-copy").textContent.includes("Non-blocking geometry warnings remain")'),'Verification must explain outstanding geometry warnings');
 await click('confirm-ok');
 await until('document.getElementById("an-filename").textContent==="next-fish.png"');
 geometryWarning=false;
 assert(saves.some(s=>s.verify_image&&s.verify_segmentation),'Verify & Next must request segmentation validation');
 // A failed save must keep the image and unsaved edits; Next cannot discard them.
 await evaluate('document.querySelector("[data-row=h1]").click()');
 await evaluate('document.getElementById("an-grade").value="Class C";document.getElementById("an-grade").dispatchEvent(new Event("change",{bubbles:true}))');
 failSaves=true;await click('save');await until('document.getElementById("an-save-state").textContent.includes("Save failed")');
 await click('prev');await delay(250);assert.equal(await evaluate('document.getElementById("an-filename").textContent'),'next-fish.png');
 failSaves=false;await click('dismiss');
 // Verification waits for an in-flight draft and saves the final image without reopening it.
 await click('save');await click('verify-image');await until('document.getElementById("an-confirm").open');await click('confirm-ok');
 await until('document.getElementById("an-progress").textContent.includes("Last image")');
 assert.equal(second.status,'Human Verified');assert.equal(second.parts[0].grade,'Class C');
 await click('prev');await until('document.getElementById("an-filename").textContent==="fish.png"');
 await click('next');await until('document.getElementById("an-filename").textContent==="next-fish.png"');
 assert.equal(await evaluate('document.getElementById("an-save-state").textContent'),'Saved locally');
 await evaluate('document.getElementById("an-menu").open=true;document.querySelector("[data-action=export]").click()');await until('!document.getElementById("an-menu").open');await delay(100);
 assert(requests.includes('/api/annotation-datasets/export?format=segmentation'));
 await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await delay(100);
 assert(await evaluate('document.documentElement.scrollWidth<=390'),'Mobile layout must not overflow');
 for(const id of ['save','verify-image'])assert(await evaluate('(()=>{const b=document.getElementById("an-'+id+'"),r=b.getBoundingClientRect();return r.width>0&&r.bottom<=innerHeight&&r.right<=innerWidth})()'),'Save and Verify must stay visible on mobile with properties collapsed');
 shot=await call('Page.captureScreenshot',{format:'png'});fs.writeFileSync('results/annotation_pilot/redesign/mobile.png',Buffer.from(shot.data,'base64'));
 noDetectionMode=true;
 await call('Page.navigate',{url:'http://127.0.0.1:'+port+'/'});
 await until('Boolean(window.TambanAnnotation)&&document.getElementById("an-filename").textContent==="Dataset Annotation"');
 await evaluate('window.TambanAnnotation.onView("annotation")');await until('Boolean(document.querySelector("[data-image=no-detection]"))');
 await evaluate('document.querySelector("[data-image=no-detection]").click()');await until('document.getElementById("an-filename").textContent==="no-detection.png"');
 await click('panel');await until('!document.getElementById("annotation-root").classList.contains("an-panel-hidden")');
 assert.equal(await evaluate('document.querySelectorAll("#an-rows details[data-fish]").length'),0,'Fixture starts without any detected parent fish');
 await click('add-fish');await until('document.getElementById("an-polygon").getAttribute("aria-pressed")==="true"');
 assert.equal(await evaluate('document.getElementById("an-target").value'),'Fish');
 for(const p of [[5,10],[20,10],[20,70],[5,70]])await vertex(await point(p));
 await key('Enter');await until('document.querySelectorAll("#an-rows details[data-fish]").length===1');
 await click('save');await until('document.getElementById("an-save-state").textContent==="Draft saved"');
 assert.equal(noDetection.fish.length,1,'A manually drawn parent fish must save when detection returns none');
 assert.equal(noDetection.fish[0].source,'manual');
 assert.equal(noDetection.fish[0].segmentation.polygons[0].length,4);
 missingRoutes=true;await click('retry');await until('document.getElementById("an-error-text").textContent.includes("Restart the local API")');
 console.log('PASS: real browser mask creation, manual parent-fish annotation without detections, vertex editing after zoom, ownership/grade correction, undo/redo, autosave and recovery, pan/resize coordinate preservation, sidebar/panel collapse, fullscreen, Verify & Next, segmentation export request, unavailable models, actionable 404 and mobile layout.');
 await call('Browser.close');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{
 clearTimeout(watchdog);
 socket?.close();chrome?.kill();server.close();
 if(path.dirname(path.resolve(profile))===path.resolve(os.tmpdir())&&path.basename(profile).startsWith('tamban-annotation-browser-'))for(let i=0;i<20;i++){try{fs.rmSync(profile,{recursive:true,force:true});break;}catch{await delay(100);}}
});
