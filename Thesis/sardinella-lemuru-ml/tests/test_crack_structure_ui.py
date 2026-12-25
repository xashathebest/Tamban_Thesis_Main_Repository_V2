"""The display distinguishes likely artifacts, uniform marks and unverified splits."""
import pytest
from test_coloredfish_ui import CRACKS, node, specimen


@pytest.mark.parametrize("finding", ["closed_contour", "diffuse_band", "split_like", "line_only", "inconclusive"])
def test_shape_display_preserves_source_and_does_not_certify_a_candidate(finding):
    value = specimen()
    damage = value["fish"][0]["analysis"]["surface_damage"]
    damage["locations"][0]["crack_structure"] = {"finding": finding, "damage_cause_verified": False}
    actual = node(CRACKS, value)
    candidate, = actual["result"]["candidates"]
    assert actual["unchanged"] and candidate["status"] == "Estimated"
    assert candidate["classification"] == finding
    assert (candidate["validation"] == "rejected") == (finding in {"closed_contour", "diffuse_band"})
    assert candidate["bbox"] == [85., 68., 135., 72.]


def test_screen_cannot_overwrite_independent_review():
    value = specimen()
    damage = value["fish"][0]["analysis"]["surface_damage"]
    damage.update(validation_status="validated", mask_validated_for_cracks=True,
                  validation_provenance={"reviewer": "fixture"})
    damage["locations"][0].update(candidate_type="crack_or_split", validation_status="validated",
                                   crack_structure={"finding":"diffuse_band"})
    candidate, = node(CRACKS, value)["result"]["candidates"]
    assert candidate["status"] == "Validated" and candidate["classification"] == "crack_or_split"
    assert candidate["validation"] == "validated"


@pytest.mark.parametrize("fault", [None, "stale", "other_fish", "outside_crop"])
def test_body_patch_has_its_own_source_and_never_inherits_validation(fault):
    value = specimen()
    a = value["fish"][0]["analysis"]
    a["whole_fish_feature_measurements"] = {"features":{"crack":{"measurement_reliable":False}}}
    surface = a["surface_damage"]
    surface.update(status="not_detected", locations=[], validation_status="validated",
                   mask_validated_for_cracks=True, validation_provenance={"reviewer":"fixture"})
    patch = {"x":12, "y":24, "width":40, "height":13, "area_px":320, "near_body_margin":True}
    surface["body_openings"] = {"status":"review_required", "candidates":[patch]}
    if fault == "stale":
        surface["frame_id"] = "older"
    if fault == "other_fish":
        surface.update(parent_track_id=2, source_parent_id=2)
    if fault == "outside_crop":
        patch["x"] = 219
    actual = node(CRACKS, value)
    assert actual["unchanged"]
    if fault:
        assert not actual["result"]["candidates"]
        return
    item, = actual["result"]["candidates"]
    assert item["bbox"] == [27,54,67,67]
    assert item["classification"] == "dark_body_patch"
    assert item["status"] == "Estimated" and item["validation"] == "unverified"


@pytest.mark.parametrize("owner", [1, 2])
def test_inspection_overlay_shows_only_same_owner_lines_and_dark_patches(owner):
    from test_surface_inspection_ui import fixture, HARNESS, node as render
    data = fixture(1)
    damage = data["fish"][0]["analysis"]["surface_damage"]
    mask = {"shape":[5,20], "encoding":"row_runs"}
    damage.update(parent_track_id=owner, binary_mask={**mask,"runs":[[0,0,20]]},
                  linear_crack_mask={**mask,"runs":[[1,2,6]]},
                  body_openings={"binary_mask":{**mask,"runs":[[2,4,10]]}})
    result = render(HARNESS + r'''
elements.maskPreviewCracks={checked:true};
elements.crackRedOverlay={checked:true};
renderSurfaceVisualization(context,data.fish,{width:500,height:300,frameId:"native-source"},1,10);
console.log(JSON.stringify({pixels,unchanged:before===JSON.stringify(data)}));
''',data)
    expected = [{"color":"#ff2020","values":[12,21,6,1]},
                {"color":"#ffb529","values":[14,22,10,1]}]
    assert result["unchanged"] and result["pixels"] == (expected if owner==1 else [])


def test_switching_belly_views_uses_the_cached_patch_mask_and_original_box():
    from test_sam_preview_ui import node as render
    actual = render(r'''
const calls=[],nodes=[],requests=[];
const context={clearRect(){},drawImage(){},save(){},restore(){},
 fillRect(...coords){calls.push([this.fillStyle,this.globalCompositeOperation,...coords])},
 strokeRect(...coords){calls.push(["box",...coords])}};
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.events={};nodes.push(this)}
 setAttribute(k,v){this[k]=v}
 addEventListener(k,v){this.events[k]=v}
 append(...args){this.children.push(...args)}
 replaceChildren(...args){this.children=args}
 getContext(){return context}
}
global.document={createElement:tag=>new Element(tag),createTextNode:s=>s};
global.Image=class{set src(v){this.naturalWidth=64;this.naturalHeight=42;this.onload()}};
global.fetch=async url=>{
 requests.push(url);
 const payload={original_image:"photo",grayscale_image:"gray",
   damage:{binary_mask:{runs:[[1,1,60]]},body_openings:{
     candidates:[{x:9,y:15,width:6,height:2,area_px:10},{x:25,y:18,width:5,height:1,area_px:5}],
     binary_mask:{runs:[[15,9,6],[16,10,4],[18,25,5]]}}}};
 return {ok:true,json:async()=>url.endsWith("configuration")?{defaults:{}}:payload};
};
require("./frontend/inspection.js");
const root=new Element("div");
InspectionUI.append(root,{analysis:{inspection_evidence:{preview_token:"token"}}},
 {open:true,view:"openings",includeRecorded:false});
root.children[0].events.toggle();
setImmediate(()=>{
 const [select,focus]=nodes.filter(n=>n.tag==="select");
 if(focus.hidden) throw new Error("Missing patch selector");
 focus.value="1";focus.events.change();
 select.value="binary";select.events.change();
 if(!focus.hidden) throw new Error("Mask view should show all original patch pixels");
 console.log(JSON.stringify({calls,requests}));
});
''', {})
    assert actual["requests"] == ["/api/inspection/configuration","/api/inspection/preview"]
    assert actual["calls"] == [["box",8,14,8,4],["box",24,17,7,3],["box",24,17,7,3],
        ["#fff","source-in",0,0,64,42],
        ["#888","destination-over",0,0,64,42],["#000","source-over",9,15,6,1],
        ["#000","source-over",10,16,4,1],["#000","source-over",25,18,5,1]]
