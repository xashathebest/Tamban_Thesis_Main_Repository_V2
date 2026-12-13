"""Visible attachment, whole-instance containment and annotation trust boundaries."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from src.api.annotation_geometry import mask_bbox
from src.api.annotation_inference import whole_fish_guidance
from src.api.annotation_router import AnnotationWorkspace, create_router
from src.api.dataset_annotation_store import validate
from src.api.annotation_topology import assess_connectivity, apply_connectivity, ownership_scorer


@pytest.fixture
def tmp_path():
    with tempfile.TemporaryDirectory(prefix="tamban-topology-") as directory:
        yield Path(directory)


def rectangle(a,b,c,d):
    return {"polygons":[[[a,b],[c,b],[c,d],[a,d]]],"holes":[]}


def connected_fish(tail=True, whole_mask=False):
    doc = {"width":128,"height":96,"fish":[{"id":"fish","bbox":[5,10,123,95],
           "status":"Human Verified","confidence":.99,"missing":{}}],"parts":[],"flagged":False}
    for region,box in [("Head",[10,30,35,60]),("Body",[35,25,95,65]),*( [("Tail",[95,35,115,55])] if tail else [])]:
        doc["parts"].append({"id":region.lower(),"bbox":box,"segmentation":rectangle(*box),
            "part":region,"grade":"Class A","status":"Human Verified","fish_id":"fish",
            "association_status":"Human Assigned"})
    if whole_mask:
        doc["fish"][0]["segmentation"] = rectangle(10,25,115,65)
    return doc


def codes(report):
    return {error["code"] for error in report["errors"]}

def warning_codes(report):
    return {warning["code"] for warning in report["warnings"]}


def test_attached_head_body_and_optional_tail_pass_without_changing_masks():
    for tail in (False,True):
        doc = connected_fish(tail=tail,whole_mask=True)
        before = deepcopy(doc)
        report = assess_connectivity(doc)
        assert report["valid"] and report["fish"][0]["status"] == "Connected"
        assert all(pair["attached"] for pair in report["fish"][0]["pairs"])
        assert not validate(doc,trusted=True,require_masks="any")
        assert doc == before


@pytest.mark.parametrize("head_right",[32,33])
def test_nearby_masks_with_background_gap_are_not_attached(head_right):
    doc = connected_fish(tail=False)
    doc["parts"][0]["segmentation"] = rectangle(10,30,head_right,60)
    report = apply_connectivity(doc)
    assert "detached_from_body" in warning_codes(report)
    assert report["valid"]
    assert doc["fish"][0]["status"] == "Needs Review"
    assert all(p["association_status"] == "ANATOMY_REVIEW" for p in doc["parts"])
    assert doc["parts"][0]["fish_id"] == "fish"  # Proposed owner stays available for correction.


def test_contact_at_a_single_corner_does_not_establish_attachment():
    doc = connected_fish(tail=False)
    doc["parts"][1]["segmentation"] = rectangle(35,60,95,90)
    assert "detached_from_body" in warning_codes(assess_connectivity(doc))


def test_large_region_overlap_cannot_fake_independent_anatomy():
    doc = connected_fish(tail=False)
    doc["parts"][0]["segmentation"] = rectangle(36,27,65,63)
    assert "excessive_part_overlap" in warning_codes(assess_connectivity(doc))


def test_detached_optional_tail_is_warning_not_a_verification_blocker():
    doc = connected_fish(whole_mask=True)
    doc["parts"][2]["segmentation"] = rectangle(100,35,110,55)
    doc["parts"][2]["bbox"] = [100,35,110,55]
    report = assess_connectivity(doc)
    assert report["valid"]
    assert "optional_tail_detached_from_body" in warning_codes(report)
    assert "detached_from_body" not in codes(report)
    assert not validate(doc,trusted=True,require_masks="any")


def test_disconnected_part_and_whole_fish_islands_require_review():
    for target in ("part","fish"):
        doc = connected_fish(whole_mask=True)
        row = doc["parts"][1] if target=="part" else doc["fish"][0]
        row["segmentation"]["polygons"].extend(rectangle(118,75,122,79)["polygons"])
        assert "disconnected_mask" in warning_codes(assess_connectivity(doc))


def test_whole_fish_mask_is_used_instead_of_box_containment():
    doc = connected_fish(tail=False,whole_mask=True)
    doc["fish"][0]["segmentation"] = rectangle(34,25,115,65)
    assert "outside_whole_fish" in warning_codes(assess_connectivity(doc))


def test_holes_are_preserved_and_holes_outside_the_region_are_rejected():
    doc = connected_fish(tail=False)
    doc["parts"][1]["segmentation"]["holes"] = rectangle(50,40,60,50)["polygons"]
    assert assess_connectivity(doc)["valid"]
    doc["parts"][1]["segmentation"]["holes"] = rectangle(100,70,105,75)["polygons"]
    assert "hole_outside_mask" in codes(assess_connectivity(doc))


def test_real_absence_can_be_reviewed_without_claiming_a_complete_fish():
    doc = connected_fish(tail=False)
    doc["parts"] = doc["parts"][1:]
    doc["fish"][0]["missing"] = {"Head":{"reason":"Visible complete physical absence","status":"Human Verified"}}
    assert assess_connectivity(doc)["fish"][0]["status"] == "Incomplete"
    assert not validate(doc,trusted=True,require_masks="any")


def test_ownership_scorer_uses_full_mask_and_holes():
    from src.inference.association import ParentAnchor, AssociationConfig
    from src.inference.part_types import PartDetection
    doc = connected_fish(tail=False,whole_mask=True)
    doc["fish"][0]["segmentation"]["holes"] = rectangle(9,29,36,61)["polygons"]
    row = doc["parts"][0]
    part = PartDetection.from_source_class(1,.99,tuple(row["bbox"]),row["segmentation"]["polygons"][0])
    scorer = ownership_scorer({id(part):row["segmentation"]},doc["fish"],128,96)
    result = scorer(part,ParentAnchor(1,tuple(doc["fish"][0]["bbox"]),.99),AssociationConfig())
    assert not result.eligible and result.mask_support < .1
    assert "native_mask_ownership_support" in result.failed_checks


def test_sam3_guidance_is_optional_and_rejects_disconnected_candidates(tmp_path):
    doc = connected_fish(tail=False)
    with patch("src.api.annotation_assist.assist") as assistant:
        assert whole_fish_guidance(doc["fish"],Path("fixture.png"),tmp_path,128,96)[1]["backend"] == "model1"
        assistant.assert_not_called()
    checkpoint = tmp_path/"models/sam3/sam3.pt"
    checkpoint.parent.mkdir(parents=True);checkpoint.touch()
    geometry = rectangle(10,25,115,65)
    with patch("src.api.annotation_assist.assist",return_value={"segmentation":geometry,"provenance":{"backend":"sam3"}}):
        masks,info,_ = whole_fish_guidance(doc["fish"],Path("fixture.png"),tmp_path,128,96)
        assert len(masks) == 1 and info["generated_whole_fish_masks"] == 1
        assert doc["fish"][0]["segmentation"] == geometry
    other = connected_fish(tail=False)
    geometry["polygons"].extend(rectangle(118,75,122,79)["polygons"])
    with patch("src.api.annotation_assist.assist",return_value={"segmentation":geometry,"provenance":{}}):
        masks,info,_ = whole_fish_guidance(other["fish"],Path("fixture.png"),tmp_path,128,96)
        assert not masks and info["errors"] and not other["fish"][0].get("segmentation")


def test_corrected_parent_masks_clear_old_overlap_warning():
    doc = connected_fish(whole_mask=True)
    doc["width"] = 256
    second = deepcopy(doc["fish"][0]);second["id"] = "fish2";second["whole_fish_mask_conflict"] = True
    doc["fish"].append(second)
    assert "overlapping_whole_fish_masks" in warning_codes(assess_connectivity(doc))
    second.update(bbox=[130,10,250,95],segmentation=rectangle(135,25,240,65))
    assert "overlapping_whole_fish_masks" not in warning_codes(assess_connectivity(doc))


def test_api_keeps_parent_ownership_strict_but_allows_geometry_warnings(tmp_path):
    workspace = AnnotationWorkspace(tmp_path,Path.cwd())
    stream = BytesIO();Image.new("RGB",(128,96)).save(stream,format="PNG")
    doc,_ = workspace.store.import_image(stream.getvalue(),"synthetic.png")
    doc.update(connected_fish(tail=False))
    doc["parts"][0]["segmentation"] = rectangle(10,30,32,60)
    doc["parts"][0]["bbox"] = mask_bbox(doc["parts"][0]["segmentation"])
    doc["reviewer"] = "synthetic reviewer"
    app = FastAPI();app.include_router(create_router(workspace))
    with TestClient(app) as client:
        path = "/api/annotation-datasets/images/"+doc["id"]
        check = client.post(path+"/connectivity",json=doc)
        assert check.status_code == 200 and "detached_from_body" in warning_codes(check.json())
        assert check.json()["valid"]
        assert workspace.store.get(doc["id"])["revision"] == 0
        draft = client.put(path,json=doc)
        assert draft.status_code == 200 and draft.json()["connectivity"]["valid"]
        payload = draft.json()
        payload.update(reviewer="synthetic reviewer",verify_image=True,verify_segmentation=True,
                       verification_format="coco",connectivity={"valid":True,"errors":[]})
        payload["parts"][0]["fish_id"] = None
        assert client.put(path,json=payload).status_code == 422
        payload["parts"][0]["fish_id"] = "fish"
        response = client.put(path,json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "Human Verified"
        with zipfile.ZipFile(BytesIO(workspace.store.export(segmentation=True))) as archive:
            assert any(name.startswith("labels/") for name in archive.namelist())

def test_api_allows_verification_with_unattached_optional_tail(tmp_path):
    workspace = AnnotationWorkspace(tmp_path,Path.cwd())
    stream = BytesIO();Image.new("RGB",(128,96)).save(stream,format="PNG")
    doc,_ = workspace.store.import_image(stream.getvalue(),"synthetic.png")
    doc.update(connected_fish(whole_mask=True))
    doc["parts"][2]["segmentation"] = rectangle(100,35,110,55)
    doc["parts"][2]["bbox"] = [100,35,110,55]
    doc["reviewer"] = "synthetic reviewer"
    app = FastAPI();app.include_router(create_router(workspace))
    with TestClient(app) as client:
        path = "/api/annotation-datasets/images/"+doc["id"]
        check = client.post(path+"/connectivity",json=doc)
        assert check.status_code == 200
        assert check.json()["valid"]
        assert "optional_tail_detached_from_body" in warning_codes(check.json())
        doc.update(reviewer="synthetic reviewer",verify_image=True,verify_segmentation=True,
                   verification_format="coco")
        response = client.put(path,json=doc)
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "Human Verified"


def test_cached_ai_groups_are_rechecked_without_replacing_masks(tmp_path):
    workspace = AnnotationWorkspace(tmp_path,Path.cwd())
    stream = BytesIO();Image.new("RGB",(128,96)).save(stream,format="PNG")
    doc,_ = workspace.store.import_image(stream.getvalue(),"synthetic.png")
    doc.update(connected_fish(tail=False))
    doc["status"] = "Needs Review"
    doc["parts"][0]["segmentation"] = rectangle(10,30,32,60)
    doc.update(human_edited=False,ai_original={"parts":deepcopy(doc["parts"])})
    doc = workspace.store.commit(doc,doc["revision"],"local inference")
    workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
    with patch("src.api.annotation_router.subprocess.run") as worker:
        workspace._run([doc],False)
        worker.assert_not_called()
    saved = workspace.store.get(doc["id"])
    assert "detached_from_body" in warning_codes(saved["connectivity"])
    assert saved["ai_original"] == doc["ai_original"]
    assert saved["parts"][0]["association_status"] == "ANATOMY_REVIEW"
    assert saved["parts"][0]["segmentation"] == doc["parts"][0]["segmentation"]


def test_regenerating_existing_baseline_owners_still_uses_source_masks(tmp_path):
    import json
    workspace = AnnotationWorkspace(tmp_path,Path.cwd())
    stream = BytesIO();Image.new("RGB",(128,96)).save(stream,format="PNG")
    doc,_ = workspace.store.import_image(stream.getvalue(),"synthetic.png")
    doc.update(connected_fish(tail=False))
    doc.update(status="Needs Review",baseline_source="clean-archive",human_edited=False,ai_original={"cached":True})
    doc = workspace.store.commit(doc,doc["revision"],"local inference")
    workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
    def success(arguments,**kwargs):
        from src.api.annotation_inference import baseline_proposals
        seed = json.loads(Path(arguments[6]).read_text())
        assert seed["baseline_source"] == "clean-archive" and seed["fish"]
        assert seed["parts"] == doc["parts"]
        proposal = baseline_proposals(seed,deepcopy(seed["fish"]),{"image_sha256":doc["id"]})
        Path(arguments[4]).write_text(json.dumps(proposal))
        return SimpleNamespace(returncode=0,stderr="",stdout="")
    with patch("src.api.annotation_router.subprocess.run",side_effect=success) as worker:
        workspace._run([doc],False,regenerate=True)
        worker.assert_called_once()
    assert not workspace.job["errors"]
    saved = workspace.store.get(doc["id"])
    assert saved["parts"][0]["segmentation"] == doc["parts"][0]["segmentation"]
