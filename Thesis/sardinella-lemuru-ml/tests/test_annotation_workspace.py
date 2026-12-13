"""Annotation trust boundary, provenance, ownership and export tests."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from types import SimpleNamespace

from PIL import Image
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.api.dataset_annotation_store import AnnotationStore, class_id, validate
from src.api.annotation_router import AnnotationWorkspace, create_router


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = AnnotationStore(Path(self.temp.name))
        raw = BytesIO()
        Image.new("RGB", (100, 80)).save(raw, format="PNG")
        self.raw = raw.getvalue()
        self.doc, _ = self.store.import_image(self.raw, "test.png")

    def reviewed(self):
        doc = deepcopy(self.doc)
        doc["fish"] = [dict(id="f1", bbox=[0, 0, 100, 80], status="Human Verified", missing={})]
        doc["parts"] = [dict(id="h1", bbox=[2, 2, 20, 30], status="Human Verified", part="Head",
                             grade="Class A", fish_id="f1", association_status="Human Assigned"),
                        dict(id="b1", bbox=[25, 2, 70, 60], status="Human Verified", part="Body",
                             grade="Class B", fish_id="f1", association_status="Human Assigned")]
        return doc

    def test_import_deduplicates_and_preserves_original(self):
        again, created = self.store.import_image(self.raw, "other.png")
        self.assertFalse(created)
        self.assertEqual(again["id"], self.doc["id"])
        self.assertEqual(self.store.image_path(again["id"]).read_bytes(), self.raw)

    def test_required_parts_and_optional_tail(self):
        doc = self.reviewed()
        self.assertEqual(validate(doc, trusted=True), [])
        doc["parts"].pop(0)
        self.assertTrue(any("Head" in e for e in validate(doc, trusted=True)))
        doc["fish"][0]["missing"] = {"Head": {"reason": "Expert confirms physical absence", "status": "Human Verified"}}
        self.assertEqual(validate(doc, trusted=True), [])

    def test_manual_parent_fish_can_be_saved_without_detection(self):
        doc = deepcopy(self.doc)
        doc.update(reviewer="expert", verify_image=False)
        doc["fish"] = [dict(id="manual-parent", bbox=[5, 5, 95, 75],
                            segmentation={"polygons": [[[5, 5], [95, 5], [95, 75], [5, 75]]], "holes": []},
                            status="Human Corrected", rejected=False, missing={})]
        saved = self.store.save_human(doc["id"], doc, "expert")
        self.assertEqual(len(saved["fish"]), 1)
        self.assertEqual(saved["fish"][0]["source"], "manual")
        self.assertEqual(saved["fish"][0]["segmentation"]["polygons"][0][0], [5, 5])

    def test_legacy_review_flag_does_not_block_verification(self):
        doc = self.reviewed()
        doc["flagged"] = True
        doc.update(reviewer="expert", verify_image=True)
        saved = self.store.save_human(doc["id"], doc, "expert")
        self.assertEqual(saved["status"], "Human Verified")
        self.assertNotIn("flagged", saved)

    def test_training_candidates_rely_on_conversion_issues_not_legacy_flag(self):
        from src.api.annotation_learning import candidates

        archive = Path(self.temp.name) / "baseline"
        archive.mkdir()
        (archive / "index.json").write_text(json.dumps([
            {"document": {"id": "legacy", "flagged": True, "parts": [{"id": "p1"}]}},
            {"document": {"id": "unconverted", "flagged": True, "parts": [{"id": "p2"}],
                          "baseline_conversion_issues": [{"error": "Unsupported annotation"}]}},
        ]), encoding="utf-8")
        store = SimpleNamespace(setting=lambda key: {"archive": str(archive)} if key == "baseline" else None,
                                list=lambda: [])
        self.assertEqual([doc["id"] for doc in candidates(store)], ["legacy"])

    def test_unverified_ambiguous_duplicate_invalid_boxes_block_trust(self):
        for change in (lambda d: d["parts"][0].update(status="AI Proposed"),
                       lambda d: d["parts"][0].update(fish_id=None, association_status="AMBIGUOUS"),
                       lambda d: d["parts"].append(dict(d["parts"][0], id="h2")),
                       lambda d: d["parts"][0].update(bbox=[-1, 0, 10, 10]),
                       lambda d: d["fish"][0].update(missing={"Head": {"status": "Human Verified", "reason": "missing"}})):
            doc = self.reviewed()
            change(doc)
            self.assertTrue(validate(doc, trusted=True))

    def test_all_twelve_export_classes(self):
        self.assertEqual([class_id(p, g) for g in ("Class A", "Class B", "Class C", "Rejected")
                          for p in ("Body", "Head", "Tail")], list(range(12)))

    def test_revision_conflict_and_audit_snapshots(self):
        saved = self.store.commit(self.doc, 0, "inference")
        with self.assertRaisesRegex(ValueError, "Revision conflict"):
            self.store.commit(self.doc, 0, "stale")
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(len(self.store.history(self.doc["id"])), 2)

    def test_verified_only_export_and_coordinate_round_trip(self):
        with zipfile.ZipFile(BytesIO(self.store.export())) as archive:
            self.assertFalse(any(n.startswith("labels/") for n in archive.namelist()))
            self.assertEqual(len(json.loads(archive.read("unresolved.json"))), 1)
        doc = self.reviewed()
        doc.update(reviewer="expert", verify_image=True)
        saved = self.store.save_human(doc["id"], doc, "expert")
        self.assertEqual(saved["status"], "Human Verified")
        with zipfile.ZipFile(BytesIO(self.store.export())) as archive:
            labels = archive.read("labels/" + doc["id"] + ".txt").decode().splitlines()
            self.assertEqual([int(line.split()[0]) for line in labels], [1, 3])
            x, y, w, h = map(float, labels[0].split()[1:])
            self.assertAlmostEqual((x - w / 2) * 100, 2)
            self.assertAlmostEqual((y - h / 2) * 80, 2)

    def test_provenance_cannot_be_overwritten_by_editor(self):
        proposed = deepcopy(self.doc)
        proposed["ai_original"] = {"never": "overwrite"}
        self.store.commit(proposed, 0, "inference")
        doc = self.store.get(proposed["id"])
        doc.update(ai_original={}, provenance={"spoof": True}, verified_negative=True)
        saved = self.store.save_human(doc["id"], doc, "expert")
        self.assertEqual(saved["ai_original"], {"never": "overwrite"})
        self.assertEqual(saved["provenance"], {})

    def test_api_upload_conflict_and_export(self):
        workspace = AnnotationWorkspace(Path(self.temp.name) / "api", Path.cwd())
        app = FastAPI()
        app.include_router(create_router(workspace))
        with TestClient(app) as client:
            response = client.post("/api/annotation-datasets/images", content=self.raw, headers={"x-filename": "fish.png"})
            self.assertEqual(response.status_code, 200)
            doc = response.json()["image"]
            doc.update(reviewer="expert", verified_negative=True, verify_image=True)
            self.assertEqual(client.put(f'/api/annotation-datasets/images/{doc["id"]}', json=doc).status_code, 200)
            self.assertEqual(client.put(f'/api/annotation-datasets/images/{doc["id"]}', json=doc).status_code, 409)
            self.assertEqual(client.get("/api/annotation-datasets/export").status_code, 200)
            self.assertFalse(client.get("/api/annotation-datasets").json()["full_dataset_enabled"])
            caps=client.get("/api/annotation-datasets/capabilities").json()
            self.assertTrue(caps["manual_masks"])
            self.assertFalse(caps["sam3"]["available"])
            self.assertEqual(client.get(f'/api/annotation-datasets/images/{doc["id"]}/thumbnail').status_code,200)
            response=client.post(f'/api/annotation-datasets/images/{doc["id"]}/geometry',json={
                "operation":"brush","segmentation":None,"points":[[20,20],[30,30]],"radius":4})
            self.assertEqual(response.status_code,200)
            self.assertTrue(response.json()["segmentation"]["polygons"])
            self.assertEqual(client.get("/api/annotation-datasets/export?format=segmentation").status_code,200)

    def test_parent_edit_invalidates_child_verification_and_mask(self):
        doc = self.reviewed()
        doc["masks"] = [{"fish_id": "f1", "contours": []}]
        saved = self.store.commit(doc, 0, "fixture")
        saved["fish"][0]["bbox"] = [1, 0, 100, 80]
        result = self.store.save_human(doc["id"], saved, "expert")
        self.assertEqual(result["masks"], [])
        self.assertTrue(all(p["status"] == "Needs Review" for p in result["parts"]))

    def test_pilot_measures_class_and_owner_errors_against_human_reference(self):
        from src.evaluation.annotation_pilot import evaluate_documents
        doc = self.reviewed()
        doc["status"] = "Human Verified"
        ai = deepcopy(doc)
        for part in ai["parts"]:
            part["association_status"] = "ASSIGNED"
        ai["parts"][0]["part"] = "Tail"
        ai["parts"][0]["association_status"] = "AMBIGUOUS"
        doc["ai_original"] = ai
        report = evaluate_documents([doc])
        self.assertEqual(report["reference_images"], 1)
        self.assertEqual(report["anatomical_accuracy_on_localized_parts"], .5)
        self.assertEqual(report["association_accuracy_on_localized_parts"], .5)
        self.assertEqual(report["counts"]["Head_false_missing_warnings"], 1)
        self.assertFalse(report["full_dataset_enabled"])
        self.assertFalse(report["representative_50_reference_set_ready"])

    def test_worker_cache_manual_protection_errors_and_pilot_limit(self):
        workspace = AnnotationWorkspace(Path(self.temp.name), Path.cwd())
        workspace._store = self.store
        with self.assertRaises(ValueError):
            workspace.start(["x"] * 51, False)
        with self.assertRaises(ValueError):
            workspace.start(["x", "x"], False)
        workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
        with patch("src.api.annotation_router.subprocess.run", return_value=SimpleNamespace(
                returncode=1, stderr="Fixture inference failure", stdout="")):
            workspace._run([self.doc], False)
        self.assertEqual(workspace.job["status"], "completed_with_errors")
        self.assertEqual(workspace.job["done"], 1)
        self.assertIsNone(self.store.get(self.doc["id"])["ai_original"])
        proposals = {"fish": [], "parts": [], "masks": [], "segmentation": {"backend": "none"},
                     "provenance": {"image_sha256": self.doc["id"]}}
        def success(arguments, **kwargs):
            Path(arguments[4]).write_text(json.dumps(proposals), encoding="utf-8")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
        with patch("src.api.annotation_router.subprocess.run", side_effect=success):
            workspace._run([self.doc], False)
        self.assertEqual(workspace.job["status"], "completed")
        self.assertEqual(self.store.get(self.doc["id"])["ai_original"], proposals)
        workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
        with patch("src.api.annotation_router.subprocess.run") as run:
            workspace._run([self.store.get(self.doc["id"])], False)
            run.assert_not_called()
        self.assertEqual(workspace.job["cached"], 1)
        self.assertEqual(workspace.job["done"], 1)

    def test_mask_edit_operations_and_segmentation_export(self):
        from src.api.annotation_geometry import edit_mask, mask_bbox
        mask = {"polygons": [[[10,10],[90,10],[90,70],[10,70]]], "holes": []}
        split = edit_mask(100,80,mask,"split",[[50,0],[50,80]])
        self.assertEqual(len(split["polygons"]),2)
        erased = edit_mask(100,80,mask,"erase",[[50,40]],5)
        self.assertTrue(erased["holes"])
        brush = edit_mask(100,80,None,"brush",[[20,20],[40,40]],4)
        self.assertEqual(len(brush["polygons"]),1)
        merged = edit_mask(100,80,brush,"merge",other=mask)
        self.assertTrue(merged["polygons"])
        doc = self.reviewed()
        doc["parts"][1]["bbox"][0] = 20  # This positive fixture has a shared Head/Body boundary.
        for part in doc["parts"]:
            x1,y1,x2,y2=part["bbox"]
            part["segmentation"]={"polygons":[[[x1,y1],[x2,y1],[x2,y2],[x1,y2]]],"holes":[]}
        # Explicit hand-drawn fixture polygons, not an automatic production conversion.
        doc.update(verify_image=True,verify_segmentation=True)
        saved=self.store.save_human(doc["id"],doc,"expert")
        self.assertEqual(saved["status"],"Human Verified")
        with zipfile.ZipFile(BytesIO(self.store.export(segmentation=True))) as archive:
            lines=archive.read("labels/"+doc["id"]+".txt").decode().splitlines()
            self.assertEqual(len(lines[0].split()),9)
            self.assertEqual(int(lines[0].split()[0]),1)
            values=list(map(float,lines[0].split()[1:]))
            self.assertAlmostEqual(values[0]*100,2)
            self.assertAlmostEqual(values[1]*80,2)
            self.assertIn("segmentation",json.loads(archive.read("manifest.json"))["format"])
        self.assertEqual(mask_bbox(mask),[10,10,90,70])

    def test_box_only_and_holes_are_withheld_from_segmentation_export(self):
        doc=self.reviewed()
        doc["status"]="Human Verified"
        saved=self.store.commit(doc,0,"expert")
        with zipfile.ZipFile(BytesIO(self.store.export(segmentation=True))) as archive:
            self.assertFalse(any(p.startswith("labels/") for p in archive.namelist()))
        saved["parts"][0]["segmentation"]={"polygons":[[[2,2],[20,2],[20,30],[2,30]]],"holes":[[[5,5],[8,5],[8,8],[5,8]]]}
        self.assertTrue(validate(saved, trusted=True, require_masks=True))
        saved["parts"][0]["segmentation"]["polygons"][0][0]=[-1,0]
        with self.assertRaises(ValueError):
            self.store.save_human(saved["id"],saved,"expert")

    def test_crossing_polygon_is_invalid_and_mask_can_be_cleared_as_draft(self):
        from src.api.annotation_geometry import validate_segmentation
        with self.assertRaisesRegex(ValueError,"crosses"):
            validate_segmentation({"polygons":[[[0,0],[50,40],[0,40],[40,0]]]},100,80)
        doc=self.reviewed()
        doc["parts"][0]["segmentation"]={"polygons":[[[2,2],[20,2],[20,30],[2,30]]],"holes":[]}
        saved=self.store.save_human(doc["id"],doc,"expert")
        saved["parts"][0]["segmentation"]=None
        saved["parts"][0]["status"]="Human Corrected"
        cleared=self.store.save_human(doc["id"],saved,"expert")
        self.assertIsNone(cleared["parts"][0]["segmentation"])
        self.assertEqual(cleared["status"],"Needs Review")

    def test_incomplete_absence_can_be_saved_but_not_verified(self):
        doc = self.reviewed()
        doc["fish"][0]["missing"] = {"Head": {"reason": ""}}
        saved = self.store.save_human(doc["id"], doc, "expert")
        self.assertEqual(saved["fish"][0]["missing"]["Head"]["status"], "Needs Review")
        saved["verify_image"] = True
        with self.assertRaisesRegex(ValueError, "both present"):
            self.store.save_human(doc["id"], saved, "expert")

    def test_cleaned_masks_get_owner_proposals_without_geometry_or_class_changes(self):
        from src.api.annotation_inference import baseline_proposals
        seed = self.reviewed()
        seed.update(baseline_source="clean-archive", fish=[])
        seed["parts"][1]["bbox"][0] = 20
        for part in seed["parts"]:
            x1,y1,x2,y2 = part["bbox"]
            part.update(fish_id=None, status="Needs Review", source="Cleaned baseline mask",
                        segmentation={"polygons":[[[x1,y1],[x2,y1],[x2,y2],[x1,y2]]], "holes":[]})
        original = deepcopy(seed)
        fish = [dict(id="detected-fish", bbox=[0,0,100,80], confidence=.99,
                     status="AI Proposed", missing={})]
        result = baseline_proposals(seed, fish, {})
        self.assertEqual(seed, original)
        self.assertEqual(len(result["parts"]), 2)
        for before, after in zip(original["parts"], result["parts"]):
            for key in ("id", "bbox", "segmentation", "part", "grade", "source", "status"):
                self.assertEqual(after[key], before[key])
            self.assertEqual(after["fish_id"], "detected-fish")
            self.assertEqual(after["association_status"], "ASSIGNED")
        self.assertEqual(result["provenance"]["mask_source"], "cleaned_baseline")

    def test_baseline_auto_annotation_is_additive_even_after_draft_save(self):
        seed = self.reviewed()
        seed.update(baseline_source="clean-archive", fish=[])
        seed["parts"][1]["bbox"][0] = 20
        for part in seed["parts"]:
            x1,y1,x2,y2 = part["bbox"]
            part.update(fish_id=None, status="Human Corrected",
                        segmentation={"polygons":[[[x1,y1],[x2,y1],[x2,y2],[x1,y2]]], "holes":[]})
        seed = self.store.commit(seed, seed["revision"], "cleaned baseline import")
        seed = self.store.save_human(seed["id"], seed, "expert")
        workspace = AnnotationWorkspace(self.store.root, Path.cwd())
        workspace._store = self.store
        workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
        def success(arguments, **kwargs):
            from src.api.annotation_inference import baseline_proposals
            passed_seed = json.loads(Path(arguments[6]).read_text())
            proposals = baseline_proposals(passed_seed,
                [dict(id="detected-fish",bbox=[0,0,100,80],confidence=.99,status="AI Proposed",missing={})],
                {"image_sha256":seed["id"],"model2_sha256":None})
            Path(arguments[4]).write_text(json.dumps(proposals), encoding="utf-8")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        with patch("src.api.annotation_router.subprocess.run", side_effect=success):
            workspace._run([seed], False)
        self.assertEqual(workspace.job["errors"], [])
        saved = self.store.get(seed["id"])
        self.assertEqual(len(saved["fish"]), 1)
        for before, after in zip(seed["parts"], saved["parts"]):
            self.assertEqual(before["segmentation"], after["segmentation"])
        saved.update(verify_image=True,verify_segmentation=True,verification_format="coco")
        for row in saved["fish"] + saved["parts"]:
            row["status"] = "Human Verified"
        verified = self.store.save_human(seed["id"], saved, "expert")
        self.assertEqual(verified["status"], "Human Verified")

    def test_legacy_box_cache_refreshes_but_reviewed_images_are_protected(self):
        doc = self.reviewed()
        for row in doc["fish"] + doc["parts"]:
            row["status"] = "AI Proposed"
        doc["ai_original"] = {"parts":deepcopy(doc["parts"])}
        doc = self.store.commit(doc, 0, "local inference")
        workspace = AnnotationWorkspace(self.store.root, Path.cwd())
        workspace._store = self.store
        workspace.job = dict(status="running",done=0,total=1,errors=[],cached=0)
        with patch("src.api.annotation_router.subprocess.run", return_value=SimpleNamespace(
                returncode=1,stderr="Fixture reached mask regeneration",stdout="")) as run:
            workspace._run([doc], False)
            run.assert_called_once()
        self.assertIn("mask regeneration", workspace.job["errors"][0]["error"])
        doc = self.store.get(doc["id"])
        doc["human_edited"] = True
        self.store.commit(doc, doc["revision"], "expert")
        with patch("src.api.annotation_router.subprocess.run") as run:
            workspace._run([doc], False, regenerate=True)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
