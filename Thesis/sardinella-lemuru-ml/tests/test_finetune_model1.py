"""Model 1 annotation preservation, leakage control and comparison accounting."""
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

from src.training.finetune_model1 import (
    apply_exclusions, check_availability, inspect_annotations, label_rows, match_counts, plan_split, prepare_dataset, run_workflow, sha256,
)


class FineTuneModel1Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.meta = {"type": "dataset", "task": "detect", "class_names": {"0": "Fish"}}
        self.records = [
            {"type": "image", "file": f"WIN_202611{day:02d}_12_00_{second:02d}_Pro.jpg",
             "url": f"https://example.test/{day}_{second}.jpg?secret=DO_NOT_LOG",
             "width": 3840, "height": 2160, "split": "train",
             "annotations": {"boxes": [[0, 0.5, 0.5, 0.25, 0.5]]}}
            for day in (11, 12, 13) for second in (1, 2)
        ]

    def audit(self, records=None, meta=None):
        path = self.root / "source.ndjson"
        path.write_text("\n".join(json.dumps(r) for r in [meta or self.meta, *(records or self.records)]))
        return inspect_annotations(path, self.root)

    def test_exact_box_preservation_and_source_integrity(self):
        audit = self.audit()
        before = sha256(audit.path)
        split = plan_split(audit, self.root)
        self.assertEqual(audit.report["boxes"], 6)
        self.assertEqual(sum(split["counts"].values()), 6)
        self.assertEqual(label_rows(self.records[0]), "0 0.5 0.5 0.25 0.5\n")
        self.assertEqual(before, sha256(audit.path))

    def test_split_is_reproducible_and_capture_dates_never_cross(self):
        audit = self.audit()
        first = plan_split(audit, self.root)
        second = plan_split(audit, self.root)
        self.assertEqual(first, second)
        for day in (11, 12, 13):
            assignments = {split for file, split in first["assignments"].items() if f"202611{day}_" in file}
            self.assertEqual(len(assignments), 1)

    def test_invalid_box_class_and_nan_block_without_discarding(self):
        for box in ([1, .5, .5, .1, .1], [0, .5, .5, 0, .1], [0, float("nan"), .5, .1, .1], [0, .05, .5, .5, .1]):
            with self.subTest(box=box):
                records = copy.deepcopy(self.records)
                records[0]["annotations"]["boxes"][0] = box
                audit = self.audit(records)
                self.assertEqual(audit.report["boxes"], 6)
                with self.assertRaises(ValueError):
                    audit.require_valid()

    def test_subpixel_export_edges_are_reported_and_kept_verbatim(self):
        records = copy.deepcopy(self.records)
        records[0]["annotations"]["boxes"] = [[0, .5, .50005, .2, 1]]
        audit = self.audit(records)
        audit.require_valid()
        self.assertEqual(audit.report["subpixel_boundary_boxes_preserved"], 1)
        self.assertEqual(audit.records[0]["annotations"]["boxes"], records[0]["annotations"]["boxes"])

    def test_duplicate_file_url_and_box_are_not_silently_skipped(self):
        for key in ("file", "url", "box"):
            with self.subTest(key=key):
                records = copy.deepcopy(self.records)
                if key == "box":
                    records[0]["annotations"]["boxes"] *= 2
                else:
                    records[1][key] = records[0][key]
                audit = self.audit(records)
                with self.assertRaises(ValueError):
                    audit.require_valid()

    def test_wrong_metadata_and_unsafe_path_block(self):
        audit = self.audit(meta={**self.meta, "class_names": {"0": "Head"}})
        self.assertTrue(audit.report["errors"])
        records = copy.deepcopy(self.records)
        records[0]["file"] = "../escape.jpg"
        with self.assertRaises(ValueError):
            self.audit(records).require_valid()

    def test_dry_availability_never_fetches_or_logs_urls(self):
        audit = self.audit()
        report = check_availability(audit, self.root, check_urls=False)
        self.assertEqual(report["counts"], {"not_checked": 6})
        self.assertNotIn("DO_NOT_LOG", (self.root / "image_availability.json").read_text())
        self.assertNotIn("https://", (self.root / "annotation_audit.json").read_text())

    def test_matching_handles_duplicates_and_missed_fish(self):
        box = [0, 0, 10, 10]
        self.assertEqual(match_counts([box, box], [box]), (1, 1, 0))
        self.assertEqual(match_counts([], [box]), (0, 0, 1))
        self.assertEqual(match_counts([box], []), (0, 1, 0))

    def test_preparation_keeps_local_pixels_and_boxes_without_downloading(self):
        from PIL import Image
        originals = self.root / "originals"
        originals.mkdir()
        records = copy.deepcopy(self.records)
        for index, record in enumerate(records):
            record.update(width=32, height=24)
            Image.new("RGB", (32, 24), (index * 30, 20, 30)).save(originals / record["file"])
        audit = self.audit(records)
        split = plan_split(audit, self.root)
        with patch("src.training.finetune_model1.urlopen", side_effect=AssertionError("unexpected network request")):
            dataset = prepare_dataset(audit, split, self.root, local_roots=[originals])
        self.assertTrue(dataset.is_file())
        validation = json.loads((self.root / "prepared_validation.json").read_text())
        self.assertEqual(validation["images"], 6)
        self.assertEqual(validation["failures"], [])
        for record in records:
            target = dataset.parent / "images" / split["assignments"][record["file"]] / record["file"]
            self.assertEqual(sha256(originals / record["file"]), sha256(target))
        # Stale files must never silently join a subsequent training run.
        (dataset.parent / "images/train/unexpected.jpg").write_bytes(b"untracked pixels")
        with self.assertRaises(ValueError):
            prepare_dataset(audit, split, self.root, local_roots=[originals])

    def test_corrupt_pixels_block_preparation_without_losing_records(self):
        originals = self.root / "originals"
        originals.mkdir()
        for record in self.records:
            (originals / record["file"]).write_bytes(b"corrupt image")
        audit = self.audit()
        split = plan_split(audit, self.root)
        with self.assertRaises(ValueError):
            prepare_dataset(audit, split, self.root, local_roots=[originals])
        validation = json.loads((self.root / "prepared_validation.json").read_text())
        self.assertEqual(len(validation["failures"]), 6)
        self.assertEqual(audit.report["boxes"], 6)

    def workflow_args(self):
        return SimpleNamespace(output=self.root, training_python=sys.executable,
                               weights=self.root / "trained_v2.pt", ndjson=self.root / "source.ndjson",
                               download_backend="urllib", local_images=[], allow_download=True,
                               epochs=30, batch=1, run_name="test", resume=None, no_amp=False, compare_after=True)

    def test_persistent_workflow_hands_off_in_order_after_validation(self):
        audit = self.audit()
        split = plan_split(audit, self.root)
        (self.root / "latest_candidate.json").write_text(json.dumps({"weights": str(self.root / "v3.pt")}))
        with patch("src.training.finetune_model1.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run:
            with patch("src.training.finetune_model1.prepare_dataset", return_value=self.root / "dataset/data.yaml") as prepare:
                run_workflow(self.workflow_args(), audit, split)
        self.assertEqual([call.args[0][4] for call in run.call_args_list], ["preflight", "train", "compare"])
        prepare.assert_called_once()
        state = json.loads((self.root / "workflow_status.json").read_text())
        self.assertEqual(state["phase"], "completed")
        self.assertFalse(state["production_promoted"])

    def test_persistent_workflow_never_downloads_or_trains_after_failed_preflight(self):
        audit = self.audit()
        split = plan_split(audit, self.root)
        with patch("src.training.finetune_model1.subprocess.run", return_value=SimpleNamespace(returncode=2)) as run:
            with patch("src.training.finetune_model1.prepare_dataset") as prepare:
                with self.assertRaises(RuntimeError):
                    run_workflow(self.workflow_args(), audit, split)
        prepare.assert_not_called()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(json.loads((self.root / "workflow_status.json").read_text())["phase"], "failed")

    def test_explicit_duplicate_exclusions_preserve_source_and_remaining_boxes(self):
        audit = self.audit()
        before = sha256(audit.path)
        manifest = self.root / "excluded.json"
        manifest.write_text(json.dumps({"source_sha256": before, "excluded_images": [
            {"file": self.records[1]["file"], "keep": self.records[0]["file"]}]}))
        selected = apply_exclusions(audit, manifest)
        self.assertEqual(selected.report["images"], 5)
        self.assertEqual(selected.report["boxes"], 5)
        self.assertEqual(selected.report["excluded_images"], 1)
        self.assertEqual(selected.report["excluded_boxes"], 1)
        self.assertEqual(selected.records[0], self.records[0])
        self.assertNotIn(self.records[1]["file"], {r["file"] for r in selected.records})
        self.assertEqual(sha256(audit.path), before)
        self.assertEqual(audit.report["images"], 6)

    def test_exclusion_manifest_rejects_stale_source_unknown_names_and_excluded_representatives(self):
        audit = self.audit()
        manifest = self.root / "excluded.json"
        cases = [
            {"source_sha256": "wrong", "excluded_images": []},
            {"source_sha256": sha256(audit.path), "excluded_images": [{"file": "missing.jpg"}]},
            {"source_sha256": sha256(audit.path), "excluded_images": [
                {"file": self.records[0]["file"], "keep": self.records[0]["file"]}]},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                manifest.write_text(json.dumps(payload))
                with self.assertRaises(ValueError):
                    apply_exclusions(audit, manifest)


if __name__ == "__main__":
    unittest.main()
