"""Isolated fixtures for local queue, class compatibility, exports and learning."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile

from PIL import Image,ImageDraw
from src.api.dataset_annotation_store import AnnotationStore
from src.api.annotation_classes import compatibility,palette
from src.api.annotation_datasets import register_raw
from src.api.annotation_exports import project_json,coco_json,import_json,backup,restore_backup
from src.api.annotation_learning import snapshot,summary,start_training


def synthetic_verified_store(root):
    """Explicitly synthetic, known polygons. Never production fish references."""
    store=AnnotationStore(root)
    for index,split in enumerate(("train","val","test")):
        image=Image.new("RGB",(128,96),(25+index*30,45,60))
        head=[[15,30],[30,20],[42,30],[40,55],[20,60]]
        body=[[42,30],[105,25],[115,60],[95,75],[40,55]]
        draw=ImageDraw.Draw(image);draw.polygon([tuple(p) for p in head],fill=(245,170,65));draw.polygon([tuple(p) for p in body],fill=(190,200,220))
        stream=BytesIO();image.save(stream,format="PNG")
        doc,_=store.import_image(stream.getvalue(),"synthetic_"+split+".png")
        doc["capture_group"]="synthetic:"+split
        doc["fish"]=[dict(id="fish",bbox=[10,15,120,80],status="Human Verified",missing={},rejected=False)]
        doc["parts"]=[dict(id="head",bbox=[15,20,42,60],segmentation={"polygons":[head],"holes":[]},part="Head",grade="Class A",fish_id="fish",status="Human Verified",association_status="Human Assigned",rejected=False),
                      dict(id="body",bbox=[40,25,115,75],segmentation={"polygons":[body],"holes":[]},part="Body",grade="Class A",fish_id="fish",status="Human Verified",association_status="Human Assigned",rejected=False)]
        # Metadata is set before human review, just as a registered capture group.
        saved=store.commit(doc,doc["revision"],"synthetic fixture creation")
        saved.update(verify_image=True,verify_segmentation=True)
        store.save_human(doc["id"],saved,"synthetic fixture reviewer")
    return store


class LocalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_reference_registration_deduplicates_without_copying_images(self):
        raw=self.root/"raw";raw.mkdir()
        Image.new("RGB",(40,30)).save(raw/"one.png")
        shutil.copyfile(raw/"one.png",raw/"duplicate.png")
        store=AnnotationStore(self.root/"store")
        result=register_raw(store,raw)
        self.assertEqual(result["files"],2);self.assertEqual(result["unique_images"],1)
        self.assertEqual(result["duplicate_references"],1)
        self.assertEqual(list((store.root/"images").iterdir()),[])
        self.assertTrue(store.image_path(store.list()[0]["id"]).is_relative_to(raw))

    def test_explicit_source_mapping_keeps_original_ids_and_all_twelve_choices(self):
        mapping=compatibility([{"id":1,"name":"Class_C_Head"},{"id":8,"name":"Grade_B_Head"}])
        self.assertEqual(mapping[1]["class_id"],7);self.assertEqual(mapping[1]["source_name"],"Class_C_Head")
        self.assertEqual(mapping[8]["class_id"],4);self.assertEqual(len(palette()),12)
        with self.assertRaises(ValueError):compatibility([{"id":1,"name":"unknown"}])

    def test_project_json_round_trip_preserves_geometry_and_protects_existing_review(self):
        source=synthetic_verified_store(self.root/"source")
        payload=project_json(source)
        target=AnnotationStore(self.root/"target")
        for row in source.list():target.import_image(source.image_path(row["id"]).read_bytes(),row["filename"])
        result=import_json(target,payload)
        self.assertEqual(result["imported"],3)
        identity=source.list()[0]["id"]
        self.assertEqual(target.get(identity)["parts"],source.get(identity)["parts"])
        self.assertEqual(target.get(identity)["fish"],source.get(identity)["fish"])
        self.assertEqual(import_json(target,payload)["protected_existing"],3)

    def test_coco_holes_and_source_category_ids_survive_round_trip(self):
        source=synthetic_verified_store(self.root/"source")
        source.set_setting("baseline",{"categories":[{"id":7,"name":"Grade_A_Head"},{"id":4,"name":"Grade_A_Body"}]})
        doc=source.get(source.list()[0]["id"])
        doc["parts"][1]["segmentation"]["holes"]=[[[55,40],[60,40],[60,45],[55,45]]]
        doc.update(verify_image=True,verify_segmentation=True,verification_format="coco")
        source.save_human(doc["id"],doc,"synthetic fixture reviewer")
        payload=coco_json(source)
        item=next(a for a in payload["annotations"] if a["image_id"]==doc["id"] and a["id"]=="body")
        self.assertIsInstance(item["segmentation"],dict);self.assertEqual(item["category_id"],4)
        target=AnnotationStore(self.root/"target")
        for row in source.list():target.import_image(source.image_path(row["id"]).read_bytes(),row["filename"])
        import_json(target,payload)
        self.assertEqual(target.get(doc["id"])["parts"][1]["segmentation"],doc["parts"][1]["segmentation"])

    def test_version_requires_independent_partitions_and_checks_near_duplicates(self):
        store=synthetic_verified_store(self.root/"store")
        blocked=snapshot(store)
        self.assertFalse(blocked["training_ready"])
        with self.assertRaises(ValueError):start_training(store,self.root,blocked["version"])
        assignments={"synthetic:"+s:s for s in ("train","val","test")}
        ready=snapshot(store,assignments)
        self.assertTrue(ready["training_ready"])
        self.assertEqual(ready["counts"],{"train":1,"val":1,"test":1})
        ids=[r["id"] for r in store.list()]
        store.set_setting("near_duplicates",{"pairs":[{"a":ids[0],"b":ids[1],"distance":0}]})
        self.assertFalse(snapshot(store,assignments)["training_ready"])

    def test_learning_counts_are_separate_from_training(self):
        store=synthetic_verified_store(self.root/"store")
        store.set_setting("learning_milestones",{"pilot":2,"initial":2,"subsequent":3})
        report=summary(store)
        self.assertEqual(report["verified_images"],3)
        self.assertEqual(report["new_verified_not_trained"],3)
        self.assertTrue(report["retraining_suggested"])
        store.set_setting("trained_image_ids",[store.list()[0]["id"]])
        self.assertEqual(summary(store)["new_verified_not_trained"],2)

    def test_backup_restore_keeps_masks_relationships_and_verification(self):
        source=synthetic_verified_store(self.root/"source")
        archive=backup(source)
        target=AnnotationStore(self.root/"target")
        directory=target.root/"backups";directory.mkdir()
        copy=directory/archive.name;shutil.copyfile(archive,copy)
        result=restore_backup(target,copy)
        self.assertEqual(result["imported"],3)
        for row in target.list():
            self.assertEqual(target.get(row["id"])["status"],"Human Verified")
            self.assertEqual(target.get(row["id"])["parts"],source.get(row["id"])["parts"])


if __name__=="__main__":unittest.main()
