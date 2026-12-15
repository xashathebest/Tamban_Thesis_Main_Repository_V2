import json
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from src.annotation.coco_archives import DETECTION_ID, GRADED_ID, archive_path
from src.annotation.primary_baseline import primary_profile
from src.annotation.store import AnnotationStore
from src.api.annotation_library import create_library_router


def write_archive(path, category, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w") as archive:
        for split, names in {
            "train": ("training-capture.png", "same-capture.rf.train.png"),
            "valid": ("same-capture.rf.valid.png",),
            "test": ("same-capture.rf.test.png",),
        }.items():
            archive.writestr(f"{split}/_annotations.coco.json", json.dumps({
                "images": [{"id": index, "file_name": name, "width": 24, "height": 18}
                           for index, name in enumerate(names)],
                "categories": [{"id": 2, "name": category}],
                "annotations": [{"id": index, "image_id": index, "category_id": 2, "bbox": [2, 2, 8, 8],
                                 "area": 64, "segmentation": [[2, 2, 10, 2, 10, 10, 2, 10]]}
                                for index in range(len(names))],
            }))
            for name in names:
                archive.writestr(f"{split}/{name}", data)


def test_archive_defaults_lazy_import_split_protection_and_detection_preview(tmp_path):
    project = tmp_path / "repo" / "Thesis" / "app"
    png = tmp_path / "source.png"
    Image.new("RGB", (24, 18), (130, 60, 20)).save(png)
    graded = archive_path(project, GRADED_ID)
    detection = archive_path(project, DETECTION_ID)
    write_archive(graded, "Class_C_Head", png.read_bytes())
    write_archive(detection, "Fish", png.read_bytes())
    store = AnnotationStore(tmp_path / "store", project / "legacy")
    original = store.upload(png.read_bytes(), png.name)
    app = FastAPI()
    app.include_router(create_library_router(store))
    api = "/api/annotation-library"
    with TestClient(app) as client:
        catalog = client.get(f"{api}/datasets").json()
        assert catalog["latest_dataset_id"] == GRADED_ID
        assert {entry["id"] for entry in catalog["datasets"]} == {GRADED_ID, DETECTION_ID, "uploads"}
        assert client.get(f"{api}/summary", params={"dataset_id": GRADED_ID}).json()["source_images"] == 4
        active = client.post(f"{api}/source-archives/{GRADED_ID}/activate")
        assert active.status_code == 200, active.text
        latest = active.json()
        assert latest["source_type"] == "split_coco_archive"
        assert latest["split_counts"] == {"train": 2, "valid": 1, "test": 1}
        assert primary_profile(store)["dataset_id"] == GRADED_ID
        descriptor = json.loads((store.root / latest["reference_profile_path"]).read_bytes())
        assert len(descriptor["classes"]["Grade_C_Head"]) == 1

        for split in ("train", "valid", "test"):
            options = {"dataset_id": GRADED_ID, "split": split, "search": "same-capture"}
            page = client.get(f"{api}/images", params=options).json()
            [record] = page["images"]
            assert record["split"] == split and record["archive_source"]
            identity = record["image_id"]
            endpoint = f"{api}/source-archives/{GRADED_ID}/images/{identity}"
            image = client.get(endpoint + "/media?thumbnail=true")
            assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
            assert all(row["id"] != identity for row in store.list()["images"])
            indexed = client.post(endpoint + "/index")
            assert indexed.status_code == 200, indexed.text
            document = store.get(identity)
            assert document["dataset_id"] == GRADED_ID
            assert document["split"] == document["metadata"]["original_split"] == split
            assert document["metadata"]["protected_split"] == "test"
            assert document["annotations"][0]["source_category"]["name"] == "Class_C_Head"
            assert client.post(endpoint + "/index").json()["version"] == 1
            selected = client.get(f"{api}/images", params=options).json()
            assert selected["images"][0]["image_id"] == identity
            assert selected["images"][0]["saved"] is True

        page = client.get(f"{api}/images", params={"dataset_id": DETECTION_ID}).json()
        source_id = page["images"][0]["image_id"]
        endpoint = f"{api}/source-archives/{DETECTION_ID}/images/{source_id}"
        preview = client.get(endpoint).json()
        assert preview["labels"] == {"Fish": 1}
        assert preview["objects"][0]["bbox"] == [2, 2, 8, 8]
        assert client.post(endpoint + "/index").status_code == 422
        assert client.get(f"{api}/source-archives/{DETECTION_ID}/download").content == detection.read_bytes()
    assert store.get(original["id"]) == original
