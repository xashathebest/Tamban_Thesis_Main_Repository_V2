"""SAM 2.1 annotation prompts, with bounded cross-request image embedding reuse.

Models are annotation-only; this module never changes the camera pipeline.
Checkpoint: Ultralytics assets v8.4.0, sam2.1_t.pt (Meta SAM 2.1 tiny).
"""
from collections import OrderedDict
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
from threading import RLock
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT_SHA256 = '3c1e81ca9b037dd39d70a014ddb9a813d6c4c4e12555420db7eaff31689bd4e3'


class Sam2Service:
    def __init__(self, checkpoint=None, device=None, cache_size=2):
        self.checkpoint = Path(checkpoint or os.getenv('FISH_ANNOTATION_SAM_CHECKPOINT') or ROOT / 'models/annotation/sam2.1_t.pt')
        self.device = device or os.getenv('FISH_ANNOTATION_DEVICE', 'auto')
        self.cache_size = cache_size
        self.predictor = None
        self.cache = OrderedDict()
        self.lock = RLock()
        self.digest = None
        self.fallback = None

    def load(self):
        if self.predictor is not None:
            return
        if not self.checkpoint.is_file():
            raise RuntimeError(f'SAM 2.1 checkpoint is missing: {self.checkpoint}. Run python -m src.annotation.setup_models.')
        self.digest = hashlib.sha256(self.checkpoint.read_bytes()).hexdigest()
        if self.checkpoint.name == 'sam2.1_t.pt' and self.digest != CHECKPOINT_SHA256:
            raise RuntimeError('SAM 2.1 checkpoint checksum mismatch.')
        import torch
        from ultralytics.models.sam import SAM2Predictor
        if self.device == 'auto':
            self.device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
        self.predictor = SAM2Predictor(overrides={'model': str(self.checkpoint), 'device': self.device,
            'task': 'segment', 'mode': 'predict', 'imgsz': 1024, 'conf': 0.0, 'save': False, 'verbose': False})
        self.predictor.setup_model(verbose=False)

    @contextmanager
    def open_frame(self, frame, frame_key):
        if not isinstance(frame, np.ndarray) or frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError('SAM 2.1 requires a BGR uint8 image.')
        with self.lock:
            self.load()
            session = Sam2Frame(self, frame, frame_key)
            yield session


class Sam2Frame:
    def __init__(self, service, frame, frame_key):
        self.service, self.frame, self.frame_key = service, frame, frame_key
        self.key = (frame.shape, hashlib.blake2b(frame, digest_size=16).hexdigest())
        self.embedded = False
        self.embedding_calls = self.prompt_calls = self.hits = 0
        self.elapsed = 0.

    def _embed(self):
        if self.embedded:
            return
        predictor, cache = self.service.predictor, self.service.cache
        cached = cache.pop(self.key, None)
        if cached is None:
            predictor.reset_image()
            predictor.set_image(self.frame)
            predictor.im = predictor.preprocess([self.frame])
            cached = (predictor.features, predictor.im)
            self.embedding_calls += 1
        else:
            predictor.setup_source(self.frame)
            predictor.features, predictor.im = cached
            self.hits += 1
        cache[self.key] = cached
        while len(cache) > self.service.cache_size:
            cache.popitem(last=False)
        self.embedded = True

    def predict(self, parent_id, bbox_global=None, *, point_coords=None, point_labels=None, **_):
        height, width = self.frame.shape[:2]
        provenance = {'backend': 'sam2.1', 'source': 'sam2.1_prompt', 'frame_key': self.frame_key,
            'frame_pixels_digest': self.key[1], 'parent_id': parent_id, 'coordinate_space': 'original_frame',
            'mask_shape': [height, width], 'checkpoint_sha256': self.service.digest, 'device': self.service.device}
        result = {'parent_id': parent_id, 'provenance': provenance, 'mask': None, 'score': None}
        points = None if point_coords is None else np.asarray(point_coords, dtype=np.float32)
        labels = None if point_labels is None else np.asarray(point_labels)
        box = None if bbox_global is None else np.asarray(bbox_global, dtype=np.float32)
        if points is not None and (points.ndim != 2 or points.shape[1] != 2 or not 1 <= len(points) <= 32 or
                labels is None or labels.shape != (len(points),) or not np.isin(labels, [0, 1]).all() or
                not np.isfinite(points).all() or (points < 0).any() or (points[:, 0] >= width).any() or (points[:, 1] >= height).any()):
            return {**result, 'reason': 'Invalid positive/negative points.'}
        if box is not None and (box.shape != (4,) or not np.isfinite(box).all() or box[2] <= box[0] or box[3] <= box[1]):
            return {**result, 'reason': 'Invalid box prompt.'}
        if box is not None:
            box = np.clip(box, [0, 0, 0, 0], [width, height, width, height])
        if points is None and box is None:
            return {**result, 'reason': 'A point or box prompt is required.'}
        import torch
        started = perf_counter()
        for attempt in range(2):
            try:
                with torch.inference_mode():
                    self._embed()
                    predictions = self.service.predictor(source=None,
                        bboxes=None if box is None else box[None],
                        points=None if points is None else points[None],
                        labels=None if labels is None else labels[None], multimask_output=False, stream=False)
                self.prompt_calls += 1
                if not predictions or predictions[0].masks is None:
                    return {**result, 'reason': 'SAM 2.1 returned no mask.'}
                mask = predictions[0].masks.data[0].detach().cpu().numpy().astype(bool)
                if mask.shape != (height, width):
                    return {**result, 'reason': 'SAM 2.1 returned an invalid mask shape.'}
                provenance['device'] = self.service.device
                provenance['fallback'] = self.service.fallback
                return {**result, 'mask': mask, 'score': float(predictions[0].boxes.conf[0]), 'reason': 'Unverified SAM 2.1 candidate.'}
            except torch.cuda.OutOfMemoryError:
                if attempt or self.service.device == 'cpu':
                    raise
                self.service.cache.clear()
                self.service.predictor = None
                self.service.device = 'cpu'
                self.service.fallback = 'GPU memory exhausted; same checkpoint continued on CPU.'
                torch.cuda.empty_cache()
                self.service.load()
                self.embedded = False
            finally:
                self.elapsed += perf_counter() - started

    def diagnostics(self):
        return {'backend': 'sam2.1', 'embedding_calls': self.embedding_calls, 'embedding_cache_hits': self.hits,
                'prompt_calls': self.prompt_calls, 'elapsed_ms': round(self.elapsed * 1000, 2),
                'device': self.service.device, 'fallback': self.service.fallback}


_SERVICE = None
_LOCK = RLock()


def get_sam2_service():
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = Sam2Service()
        return _SERVICE
