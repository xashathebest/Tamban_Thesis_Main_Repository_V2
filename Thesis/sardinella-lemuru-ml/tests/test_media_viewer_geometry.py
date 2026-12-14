"""Fit/Fill hit testing and canvas placement preserve source coordinates."""
import pytest

from test_sam_preview_ui import INCLUDE, node


@pytest.mark.parametrize("mode,rect,expected", [
    ("contain", [0, 0, 1200, 600], {"scale": 1.25, "left": 200, "top": 0}),
    ("cover", [0, 0, 1200, 600], {"scale": 1.875, "left": 0, "top": -150}),
    # A 200% view translated left by 80px and down by 50px. These are
    # browser bounding rects after the CSS transform, in a 1200x600 stage.
    ("contain", [-680, -250, 2400, 1200], {"scale": 2.5, "left": -280, "top": -250}),
    ("cover", [-680, -250, 2400, 1200], {"scale": 3.75, "left": -680, "top": -550}),
])
def test_native_hit_coordinates_follow_fit_fill_and_transformed_media(mode, rect, expected):
    result = node(INCLUDE + r'''
include("fishZoomGeometry");include("fishZoomPoint");
const input=JSON.parse(fs.readFileSync(0,"utf8"));
global.getComputedStyle=()=>({objectFit:input.mode});
const [left,top,width,height]=input.rect;
const media={naturalWidth:640,naturalHeight:480,getBoundingClientRect:()=>({left,top,width,height})};
const stage={getBoundingClientRect:()=>({left:0,top:0,width:1200,height:600})};
const geometry=fishZoomGeometry(media,stage);
const point=fishZoomPoint({clientX:geometry.left+320*geometry.scale,clientY:geometry.top+240*geometry.scale},media,stage);
console.log(JSON.stringify({geometry,point}));
''', {"mode": mode, "rect": rect})
    assert result["geometry"] == {"width": 640, "height": 480, **expected}
    assert result["point"] == [320, 240]


@pytest.mark.parametrize("drag,scroll", [
    ([-180, -120], [280, 200]),
    ([45, 55], [55, 25]),
    ([2, 3], None),
])
def test_zoomed_canvas_pans_by_scrolling_the_actual_viewport(drag, scroll):
    result = node(INCLUDE + r"""
const viewer=fs.readFileSync("frontend/viewer-ui.js","utf8");
const start=viewer.indexOf("  let drag = null, suppressClick = false;");
const stop=viewer.indexOf('  viewport.addEventListener("wheel"',start);
const listeners=new Map();
global.viewport={classList:{contains:()=>true,add(){},remove(){}},scrollLeft:100,scrollTop:80,
 addEventListener(type,callback){listeners.set(type,callback);},setPointerCapture(){},
 scrollTo(...values){this.position=values;}};
vm.runInThisContext(viewer.slice(start,stop));
const [dx,dy]=JSON.parse(fs.readFileSync(0,"utf8"));
global.fetch=()=>{throw new Error("Panning must never run inference");};
listeners.get("pointerdown")({button:0,target:{tagName:"CANVAS"},pointerId:7,clientX:50,clientY:60});
listeners.get("pointermove")({pointerId:8,clientX:0,clientY:0});
listeners.get("pointermove")({pointerId:7,clientX:50+dx,clientY:60+dy});
listeners.get("pointercancel")();
console.log(JSON.stringify({position:viewport.position||null}));
""", drag)
    assert result["position"] == scroll
