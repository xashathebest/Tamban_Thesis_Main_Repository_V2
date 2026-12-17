"""Explicit opt-in check of the registered local checkpoints on a synthetic frame."""
from __future__ import annotations

import os
import unittest

import numpy as np
import pytest

from src.inference.model_registry import ModelRegistry
from src.inference.yolo_fish_detector import YoloFishDetector
from src.inference.yolo_quality_model import YoloQualityModel
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES
from src.preprocessing.dataset_utils import project_root


def test_maskrcnn_local_contours_match_full_frame_paste():
    cv2 = pytest.importorskip("cv2")
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from torchvision.models.detection.roi_heads import expand_boxes, expand_masks, paste_masks_in_image
    from src.inference.model_adapters import _maskrcnn_part_contour

    boxes = torch.tensor([[-3., 4., 82., 70.], [53., 40., 127., 99.],
                          [32.7, 21.1, 37.4, 26.8], [17., 3., 52., 63.]])
    masks = torch.rand((len(boxes), 1, 28, 28), generator=torch.Generator().manual_seed(20))
    height, width = 96, 120
    full_masks = paste_masks_in_image(masks, boxes, (height, width))
    padded, scale = expand_masks(masks, padding=1)
    expanded = expand_boxes(boxes, scale).to(dtype=torch.int64)
    for full, roi, box in zip(full_masks, padded, expanded):
        contours, _ = cv2.findContours((full[0].numpy() >= .5).astype(np.uint8),
                                       cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        points = max(contours, key=cv2.contourArea).reshape(-1, 2) if contours else []
        expected = [(float(x), float(y)) for x, y in points] if len(points) >= 3 else None
        assert _maskrcnn_part_contour(roi[0], box, height, width) == expected


@unittest.skipUnless(os.getenv("RUN_CHECKPOINT_SMOKE", "").lower() in {"1", "true", "yes", "on"},
                     "Set RUN_CHECKPOINT_SMOKE=1 and provide registered checkpoints to run real inference.")
class CheckpointSmokeTests(unittest.TestCase):
    def test_registered_models_load_and_infer_on_synthetic_frame(self):
        registry = ModelRegistry(project_root())
        detector = YoloFishDetector(registry.resolve_checkpoint_path(registry.get_default_model1_id()), device="cpu")
        model_id = registry.get_default_model2_id()
        quality = YoloQualityModel(registry.resolve_checkpoint_path(model_id), model_id=model_id, device="cpu")
        self.assertTrue(detector.load(), detector.error)
        self.assertTrue(quality.load(), quality.error)
        self.assertEqual(quality.class_names, dict(SOURCE_CLASSES))
        self.assertEqual(quality.active_model_id, model_id)
        frame = np.zeros((256, 256, 3), dtype=np.uint8)
        self.assertIsInstance(detector.detect(frame), list)
        selected, raw = quality.adapter.predict(image=frame, conf_threshold=quality.confidence_threshold, image_size=quality.image_size)
        self.assertIsInstance(selected, (list, tuple))
        self.assertIsInstance(raw, (list, tuple))


    def test_retrained_models_verify_and_produce_reference_evidence(self):
        import cv2

        registry = ModelRegistry(project_root())
        image = cv2.imread(str(registry.repo_root / "Dried Fish Quality Grading.v7i.coco-segmentation" /
                               "test" / "1000094989_jpg.rf.1d74954df700ee6583602358fb7c70ed.jpg"))
        self.assertIsNotNone(image)
        detector = YoloFishDetector(registry.resolve_checkpoint_path("fish_parent_detector"), device="cpu", image_size=768)
        self.assertTrue(detector.load(), detector.error)
        self.assertEqual(detector.checkpoint_sha256_full, registry.get_model("fish_parent_detector").sha256)
        self.assertEqual(detector.class_names, ("Fish", "Rejected"))
        self.assertTrue(detector.detect(image))
        for model_id in ("yolo26_v3_seg", "resnet50_maskrcnn_v3", "efficientnet_maskrcnn_v3"):
            with self.subTest(model=model_id):
                entry = registry.get_model(model_id)
                quality = YoloQualityModel(registry.resolve_checkpoint_path(entry), model_id=model_id, device="cpu")
                self.assertTrue(quality.load(), quality.error)
                self.assertTrue(quality.supports_masks)
                self.assertEqual(quality.image_size, entry.input_size)
                self.assertEqual(quality.class_names, dict(SOURCE_CLASSES))
                self.assertEqual(quality.checkpoint_integrity, "verified")
                selected, _ = quality.adapter.predict(
                    image=image, conf_threshold=quality.confidence_threshold, image_size=quality.image_size,
                )
                self.assertTrue(any(part.mask for part in selected))
                quality.adapter.unload()


if __name__ == "__main__":
    unittest.main()
