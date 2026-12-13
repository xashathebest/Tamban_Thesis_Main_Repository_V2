const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes=[],paint=[],requests=[];
const drawing=new Proxy({fillStyle:'',fillRect(x,y,w,h){paint.push({color:this.fillStyle,x,y,w,h});}}, {get(o,k){return k in o?o[k]:(()=>{});}});
class Node {
  constructor(tag){this.tag=tag;this.children=[];this.events={};this.checked=false;nodes.push(this);}
  append(...children){this.children.push(...children);} replaceChildren(...children){this.children=children;}
  setAttribute(key,value){this[key]=value;} addEventListener(name,fn){this.events[name]=fn;}
  set open(value){this._open=value;this.events.toggle?.();}get open(){return this._open;}
  getContext(){return drawing;} click(){this.events.click?.();}
}
const defaults={sensitivity:1,local_darkness:10,minimum_area:6,maximum_area_fraction:.2,minimum_contrast:12,noise_filter:0,window_size:31,morphology:0,structural_sensitivity:1};
const payload={source:{crop_bounds:[10,20,30,30]},original_image:'original',grayscale_image:'gray',geometry:{partial:true,visualization:{centerline:[[12,22],[28,27]],width_axis:[[20,21],[20,28]]}},damage:{candidates:[],binary_mask:{runs:[[3,4,7],[4,5,3]]},uncertain_mask:{runs:[]},assessment_complete:true},color:{}};
globalThis.document={createElement:tag=>new Node(tag),createTextNode:text=>({textContent:text})};
globalThis.Image=class{naturalWidth=20;naturalHeight=10;set src(value){queueMicrotask(()=>this.onload());}};
globalThis.fetch=async(url,options)=>{requests.push({url,body:options?JSON.parse(options.body):null});return {ok:true,json:async()=>url.endsWith('configuration')?{defaults}:structuredClone(payload)};};
globalThis.localStorage={setItem(key,value){this[key]=value;},getItem(key){return this[key];}};
vm.runInThisContext(fs.readFileSync('frontend/inspection.js','utf8'));
(async()=>{
 const record={preview_token:'test-cached-fish-token',geometry:{calculated:true,partial:true,label:'Partial body measurements available',values:{visible_body_length_px:100,max_width_px:25}},utilization:{size:{calculated:true,partial:true,eligible:false,applied:false,policy_weight:.15}}};
 assert.equal(InspectionUI.geometryRows(record)[0][1],'Partial body measurements available');
 assert.equal(InspectionUI.utilizationRows(record).find(r=>r[0]==='Size / H-W ratio')[2],'Partial');
 InspectionUI.append(new Node('main'),{analysis:{inspection_evidence:record}},{open:true});
 await new Promise(r=>setTimeout(r,30));
 assert(paint.some(p=>p.color==='#ff3030'&&p.x===4&&p.y===3&&p.w===7&&p.h===1),'Red overlay must follow candidate pixel runs');
 const slider=nodes.find(n=>n['aria-label']==='Crack sensitivity');slider.value='2';slider.events.input();
 await new Promise(r=>setTimeout(r,350));
 assert.equal(requests.at(-1).body.settings.sensitivity,2);
 assert.equal(requests.at(-1).body.include_images,false,'Slider preview should reuse decoded grayscale');
 assert.equal(nodes.find(n=>n.textContent==='Restore validated configuration').disabled,true);
 nodes.find(n=>n.textContent==='Save experimental configuration').click();
 assert.equal(JSON.parse(localStorage['tamban.experimental.crack.v1']).validated,false);
 const calls=requests.length;const opacity=nodes.find(n=>n['aria-label']==='Overlay opacity');opacity.value='.6';opacity.events.input();
 assert.equal(requests.length,calls,'Opacity changes must not rerun inference or pixel analysis');
 console.log('Inspection UI: scope, red pixels, cached sensitivity, opacity and experimental configuration passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
