/* Native-image geometry with a separate viewport transform. */
(() => {
  "use strict";
  function inside(point, ring) {
    let result = false;
    for (let i=0,j=ring.length-1;i<ring.length;j=i++) {
      const a=ring[i], b=ring[j];
      if ((a[1]>point[1]) !== (b[1]>point[1]) && point[0] < (b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0]) result=!result;
    }
    return result;
  }
  class AnnotationCanvas {
    constructor(canvas, viewport, hooks) {
      this.canvas=canvas; this.viewport=viewport; this.hooks=hooks;
      this.scale=1; this.x=0; this.y=0; this.tool="select"; this.points=[]; this.space=false;
      this.layers={fish:true,Head:true,Body:true,Tail:true,boxes:false,guidance:false}; this.opacity=.32;
      this.observer=new ResizeObserver(() => this.resize()); this.observer.observe(viewport);
      canvas.addEventListener("wheel", e=>{e.preventDefault();this.zoom(Math.exp(-e.deltaY*.0015),this.screen(e));},{passive:false});
      canvas.addEventListener("pointerdown",e=>this.down(e));
      canvas.addEventListener("pointermove",e=>this.move(e));
      canvas.addEventListener("pointerup",e=>this.up(e));
      canvas.addEventListener("pointercancel",()=>{this.drag=null;this.preview=null;this.draw();});
      canvas.addEventListener("dblclick",e=>{e.preventDefault();if(this.tool==="polygon")this.finish();});
      this.resize();
    }
    screen(e) {const r=this.canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];}
    native(p) {return [(p[0]-this.x)/this.scale,(p[1]-this.y)/this.scale];}
    point(e) {const p=this.native(this.screen(e));return [Math.max(0,Math.min(this.doc.width,p[0])),Math.max(0,Math.min(this.doc.height,p[1]))];}
    setImage(doc,image) {this.doc=doc;this.image=image;this.points=[];this.preview=null;this.fit();}
    update(doc) {this.doc=doc;this.draw();}
    resize() {
      const oldW=this.w||0,oldH=this.h||0;
      const center=oldW ? this.native([oldW/2,oldH/2]) : null;
      const rect=this.viewport.getBoundingClientRect(); this.w=rect.width;this.h=rect.height;
      const dpr=window.devicePixelRatio||1;
      this.canvas.width=Math.max(1,Math.round(this.w*dpr));this.canvas.height=Math.max(1,Math.round(this.h*dpr));
      if(center){this.x=this.w/2-center[0]*this.scale;this.y=this.h/2-center[1]*this.scale;}
      else if(this.doc)this.fit();
      this.draw();
    }
    fit() {if(!this.doc||!this.w||!this.h)return;this.scale=Math.min((this.w-32)/this.doc.width,(this.h-32)/this.doc.height);this.x=(this.w-this.doc.width*this.scale)/2;this.y=(this.h-this.doc.height*this.scale)/2;this.draw();}
    original() {if(!this.doc)return;this.scale=1;this.x=(this.w-this.doc.width)/2;this.y=(this.h-this.doc.height)/2;this.draw();}
    zoom(factor,p=[this.w/2,this.h/2]) {if(!this.doc)return;const native=this.native(p);this.scale=Math.max(.01,Math.min(32,this.scale*factor));this.x=p[0]-native[0]*this.scale;this.y=p[1]-native[1]*this.scale;this.draw();}
    setTool(tool) {this.tool=tool;this.points=[];this.preview=null;this.canvas.style.cursor=tool==="pan"?"grab":tool==="select"?"default":"crosshair";this.draw();}
    rows() {return this.doc ? [...this.doc.fish,...this.doc.parts].filter(r=>!r.rejected && this.layers[this.doc.fish.includes(r)?"fish":r.part] && (this.hooks.visible?.(r)??true)) : [];}
    hit(p) {
      const masks=this.rows().filter(r=>r.segmentation && r.segmentation.polygons.some(ring=>inside(p,ring)) && !r.segmentation.holes?.some(ring=>inside(p,ring)));
      masks.sort((a,b)=>(a.bbox[2]-a.bbox[0])*(a.bbox[3]-a.bbox[1])-(b.bbox[2]-b.bbox[0])*(b.bbox[3]-b.bbox[1]));
      if(masks.length)return masks[0];
      if(this.layers.boxes)return this.doc.fish.find(r=>!r.rejected && p[0]>=r.bbox[0]&&p[0]<=r.bbox[2]&&p[1]>=r.bbox[1]&&p[1]<=r.bbox[3]);
      return null;
    }
    down(e) {
      if(!this.doc||this.hooks.busy())return;
      this.canvas.setPointerCapture(e.pointerId);const p=this.point(e);
      if(this.space||this.tool==="pan"||e.button===1){this.drag={type:"pan",screen:this.screen(e),x:this.x,y:this.y};return;}
      if(e.button!==0)return;
      if(this.tool==="smart"){this.hooks.prompt?.(p,e.altKey?0:this.promptLabel??1);return;}
      if(this.tool==="polygon") {
        if(this.points.length>=3 && Math.hypot(p[0]-this.points[0][0],p[1]-this.points[0][1])*this.scale<9){this.finish();return;}
        if(!this.points.length || Math.hypot(p[0]-this.points.at(-1)[0],p[1]-this.points.at(-1)[1])*this.scale>2)this.points.push(p);
        this.draw();return;
      }
      if(["brush","erase","split"].includes(this.tool)){this.drag={type:"stroke",points:[p]};return;}
      const selected=this.hooks.selected();
      if(this.tool==="select" && selected?.segmentation) {
        for(let r=0;r<selected.segmentation.polygons.length;r++) for(let i=0;i<selected.segmentation.polygons[r].length;i++) {
          const v=selected.segmentation.polygons[r][i];
          if(Math.hypot(v[0]-p[0],v[1]-p[1])*this.scale<8){this.preview=structuredClone(selected.segmentation);this.drag={type:"vertex",ring:r,index:i};return;}
        }
      }
      const row=this.hit(p);
      if(this.tool==="merge")this.hooks.merge(row);else this.hooks.select(row?.id||null);
    }
    move(e) {
      if(!this.doc)return;
      if(this.drag?.type==="pan"){const p=this.screen(e);this.x=this.drag.x+p[0]-this.drag.screen[0];this.y=this.drag.y+p[1]-this.drag.screen[1];}
      if(this.drag?.type==="vertex")this.preview.polygons[this.drag.ring][this.drag.index]=this.point(e);
      if(this.drag?.type==="stroke") {const p=this.point(e),last=this.drag.points.at(-1);if(Math.hypot(p[0]-last[0],p[1]-last[1])>1)this.drag.points.push(p);}
      if(this.drag)this.draw();
    }
    up() {
      const drag=this.drag;this.drag=null;
      if(drag?.type==="vertex"){const value=this.preview;this.preview=null;this.hooks.geometry(value);}
      if(drag?.type==="stroke")this.hooks.stroke(this.tool,drag.points);
      this.draw();
    }
    finish() {if(this.points.length>=3){const ring=this.points;this.points=[];this.hooks.polygon({polygons:[ring],holes:[]});this.draw();}}
    cancel() {this.points=[];this.preview=null;this.drag=null;this.draw();}
    draw() {
      if(this.queued)return;this.queued=true;
      requestAnimationFrame(()=>{this.queued=false;this.paint();});
    }
    paint() {
      const ctx=this.canvas.getContext("2d"), dpr=window.devicePixelRatio||1;
      ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,this.w,this.h);
      if(!this.image||!this.doc)return;
      ctx.translate(this.x,this.y);ctx.scale(this.scale,this.scale);ctx.drawImage(this.image,0,0,this.doc.width,this.doc.height);
      const unit=1/this.scale,selected=this.hooks.selected();
      const path=seg=>{ctx.beginPath();for(const ring of [...seg.polygons,...(seg.holes||[])]){ring.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.closePath();}};
      if(this.layers.guidance) for(const hint of this.doc.masks||[]) {
        path({polygons:hint.contours||[]});ctx.strokeStyle="#78a7c3";ctx.lineWidth=unit;ctx.setLineDash([4*unit,4*unit]);ctx.stroke();ctx.setLineDash([]);
      }
      for(const row of this.rows()) {
        const active=row.id===selected?.id;
        const seg=active&&this.preview?this.preview:row.segmentation;
        const color=this.hooks.color?.(row)||(this.doc.fish.includes(row)?"#67a9f2":{Head:"#f0ae65",Body:"#a89ef2",Tail:"#e88cb5"}[row.part]);
        if(seg){path(seg);ctx.globalAlpha=active?Math.min(.75,this.opacity+.1):this.opacity;ctx.fillStyle=color;ctx.fill("evenodd");ctx.globalAlpha=1;ctx.strokeStyle=color;ctx.lineWidth=(active?2.5:1)*unit;ctx.stroke();}
        else if(this.doc.fish.includes(row)&&this.layers.boxes){ctx.strokeStyle=color;ctx.lineWidth=unit;ctx.setLineDash([5*unit,4*unit]);ctx.strokeRect(row.bbox[0],row.bbox[1],row.bbox[2]-row.bbox[0],row.bbox[3]-row.bbox[1]);ctx.setLineDash([]);}
        if(active&&seg&&this.tool==="select")for(const ring of seg.polygons)for(const p of ring){ctx.fillStyle="white";ctx.strokeStyle="#263b46";ctx.lineWidth=unit;ctx.fillRect(p[0]-3*unit,p[1]-3*unit,6*unit,6*unit);ctx.strokeRect(p[0]-3*unit,p[1]-3*unit,6*unit,6*unit);}
      }
      if(this.candidate){path(this.candidate);ctx.fillStyle="#f6dc76";ctx.globalAlpha=.35;ctx.fill("evenodd");ctx.globalAlpha=1;ctx.strokeStyle="#fff0a5";ctx.lineWidth=2*unit;ctx.setLineDash([5*unit,4*unit]);ctx.stroke();ctx.setLineDash([]);}
      if(this.points.length){ctx.beginPath();this.points.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.strokeStyle="#fff";ctx.lineWidth=2*unit;ctx.stroke();ctx.fillStyle="#fff";for(const p of this.points){ctx.beginPath();ctx.arc(...p,3*unit,0,Math.PI*2);ctx.fill();}}
      if(this.drag?.type==="stroke"){ctx.beginPath();this.drag.points.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.strokeStyle=this.tool==="erase"?"#ef7777":"#fff";ctx.lineWidth=this.tool==="split"?2*unit:2*this.hooks.radius();ctx.lineCap="round";ctx.globalAlpha=.5;ctx.stroke();ctx.globalAlpha=1;}
      this.hooks.zoom(Math.round(this.scale*100));
    }
  }
  window.AnnotationCanvas=AnnotationCanvas;
})();
