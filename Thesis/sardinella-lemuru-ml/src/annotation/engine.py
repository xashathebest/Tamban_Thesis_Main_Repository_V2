"""Annotation-only model instances, reused by a persistent batch worker."""
from copy import deepcopy
from pathlib import Path
import os
import time
from threading import RLock

import cv2

from src.annotation.primary_baseline import primary_profile
from src.annotation.quality import polygons_from_mask, assess
from src.api.annotation_automation import generate_annotations, _boxlike_mask
from src.preprocessing.dataset_utils import project_root

_engines = {}
_engines_lock = RLock()


def needs_fish_mask_refresh(document):
    """Only untouched output from the older part-only pipeline can be replaced."""
    automation = document.get('automation') or {}
    metadata = document.get('metadata') or {}
    return (document.get('status') == 'unreviewed' and not document.get('baseline')
            and not metadata.get('human_review') and not metadata.get('library_review_status')
            and bool(automation.get('models')) and automation.get('mask_pipeline_version', 0) < 4
            and all(a.get('status') == 'unreviewed' and a.get('source') == 'automated'
                    for a in document.get('annotations', [])))


def get_annotation_engine(store):
    """Reuse annotation models across button clicks; keep camera models independent."""
    with _engines_lock:
        key = str(store.root)
        if key not in _engines:
            _engines[key] = AnnotationEngine(store)
        return _engines[key]


class AnnotationEngine:
    def __init__(self, store):
        self.store = store
        self.detector = self.parts = self.sam = None
        self.geometry = None
        self._lock = RLock()
        self.version = 'existing-segmentation'
        self._model_check_at = 0

    def load(self):
        if self.parts is not None and (not hasattr(self.parts, 'weights_path') or time.monotonic() - self._model_check_at < 30):
            return
        from src.inference.yolo_fish_detector import YoloFishDetector
        from src.inference.model_registry import DEFAULT_ANNOTATION_MODEL_ID, ModelRegistry
        from src.inference.part_model import YoloPartModel
        from src.annotation.sam2 import get_sam2_service
        root = project_root()
        registry = ModelRegistry(root)
        default_parts = registry.get_model(DEFAULT_ANNOTATION_MODEL_ID)
        default_checkpoint = registry.resolve_checkpoint_path(default_parts)
        override = os.getenv('FISH_ANNOTATION_CHECKPOINT')
        checkpoint = Path(override) if override else default_checkpoint
        from src.api.annotation_review import get_learning_service
        learner = get_learning_service(self.store)
        deployed = learner.deployed_checkpoint()
        if deployed and not override:
            checkpoint = Path(deployed)
        self.version = learner.deployed_version()
        import json
        import hashlib
        with self.store.connection() as db:
            row = db.execute("SELECT value FROM meta WHERE key='validated_anatomy_model'").fetchone()
        descriptor = json.loads(row[0]) if row else None
        geometry_path = None
        if descriptor:
            profile = primary_profile(self.store)
            if profile and descriptor.get('baseline_sha256') == profile['source_sha256']:
                geometry_path = Path(descriptor['checkpoint'])
                if (descriptor.get('accepted') is not True
                        or hashlib.sha256(geometry_path.read_bytes()).hexdigest() != descriptor['candidate_sha256']):
                    raise RuntimeError('Anatomical checkpoint validation or integrity check failed.')
                self.version += ':' + descriptor['version']
        self._model_check_at = time.monotonic()
        if self.parts is not None and self.parts.weights_path == checkpoint and getattr(self.geometry, 'weights_path', None) == geometry_path:
            return
        detector_entry = registry.get_model(registry.get_default_model1_id())
        detector = YoloFishDetector(registry.resolve_checkpoint_path(detector_entry), image_size=detector_entry.input_size)
        detector.load()  # Foreground proposals and native parts still work if this auxiliary model fails.
        default_size = checkpoint == default_checkpoint or (
            not override and self.version.split(':', 1)[0] in {
                prefix + (default_parts.sha256 or '')[:12] for prefix in ('original-', 'builtin-')
            }
        )
        parts = YoloPartModel(checkpoint, confidence=.08, imgsz=default_parts.input_size if default_size else 640)
        parts.fp16 = False
        if not parts.load():
            raise RuntimeError(parts.error)
        parts.fp16 = False
        parts.infer_crop = parts.predict
        self.detector, self.parts = detector, parts
        self.geometry = None
        if geometry_path:
            self.geometry = YoloPartModel(geometry_path, confidence=.2)
            if not self.geometry.load():
                raise RuntimeError(self.geometry.error)
            self.geometry.fp16 = False
        self.sam = get_sam2_service()
        self.sam.load()

    def __call__(self, document, frame, classes):
        with self._lock:
            return self._predict(document, frame, classes)

    def _predict(self, document, frame, classes):
        self.load()
        profile = primary_profile(self.store)
        if profile and profile.get('status') != 'ready':
            raise RuntimeError('Import and validate the cleaned primary baseline before batch inference.')
        detector, parts, recovery = self.detector, self.parts, {}
        if hasattr(self.parts, 'predict'):
            from src.annotation.hybrid import prepare_predictions
            detector, parts, recovery = prepare_predictions(frame, self.detector, self.parts, geometry=self.geometry)
        output = generate_annotations(document, frame, classes, detector=detector, quality_model=parts,
            sam_service=self.sam, reference_root=self.store.root / profile['reference_profile_path'] if profile else self.store.manual_source, preserve_part_boundaries=True)
        from src.annotation.masks import segmentation_to_mask, mask_to_rle
        whole_classes = {c['id'] for c in classes if c.get('kind') == 'whole_fish' and c.get('active', True)}
        mappings = {m['registry_class_id']: m for m in profile['category_mapping']} if profile else {
            c['id']: {'source_category_id': c['id'], 'source_name': c['name']} for c in classes if c.get('kind') == 'anatomy' and c.get('active')}
        retained, unresolved = [], []
        for ann in output['annotations']:
            # The part baseline controls grade labels, not whether a genuine
            # whole-fish silhouette is retained for review and segmentation.
            mapping = mappings.get(ann['class_id'])
            whole_fish = ann['class_id'] in whole_classes
            if mapping is None and not whole_fish:
                # Absent grade examples must never erase anatomical geometry.
                ann.setdefault('flags', []).append('grade_not_represented_in_baseline')
            try:
                mask = segmentation_to_mask(ann['segmentation'], document['height'], document['width'])
                if _boxlike_mask(mask):
                    raise ValueError('No usable foreground silhouette; a bounding box is not a fish mask.')
                # Pixel contours and COCO polygons rasterize differently at
                # edges. RLE preserves the complete predicted mask exactly.
                ann['segmentation'] = mask_to_rle(mask)
                ann['bbox'] = list(cv2.boundingRect(mask))
            except (ValueError, TypeError) as error:
                unresolved.append({'id': ann['id'], 'reason': str(error), 'bbox': ann['bbox']})
                continue
            ann.setdefault('metadata', {})['fish_instance_id'] = ann.get('parent_id')
            ann['metadata']['anatomy'] = ann['metadata'].get('region')
            ann['metadata']['suggested_grade'] = ann['metadata'].get('grade')
            ann['metadata']['grade_uncertain'] = bool(recovery.get('separate_geometry_model')) or (ann.get('confidence') or 0) < .7 or mapping is None
            if recovery.get('separate_geometry_model'):
                ann.setdefault('flags', []).append('grade_suggestion_requires_review')
            if mapping is not None:
                ann['metadata']['baseline_category'] = {'id': mapping['source_category_id'], 'name': mapping['source_name']}
            retained.append(ann)
        # One region must not become two training objects merely because the
        # detector proposed competing grades. Keep its highest-scoring proposal
        # unreviewed and retain the alternatives explicitly for human inspection.
        unique, replaced_parents = [], {}
        for ann in sorted(retained, key=lambda a: a['confidence'] or 0, reverse=True):
            mask = segmentation_to_mask(ann['segmentation'], document['height'], document['width'])
            duplicate = False
            for other, pixels in unique:
                if (ann['class_id'] in whole_classes) != (other['class_id'] in whole_classes):
                    continue  # A body region may overlap its whole-fish mask.
                intersection = cv2.countNonZero(mask & pixels)
                union = cv2.countNonZero(mask | pixels)
                iou = intersection / max(1, union)
                if iou > (.95 if ann['class_id'] == other['class_id'] else .98):
                    if ann['class_id'] != other['class_id']:
                        other['flags'] = list(dict.fromkeys([*other.get('flags', []), 'conflicting_class_candidates_require_review']))
                        other['metadata'].setdefault('alternative_classes', []).append({
                            'class_id': ann['class_id'], 'confidence': ann['confidence'], 'prediction_id': ann['id']})
                    duplicate = True
                    if ann['class_id'] in whole_classes:
                        replaced_parents[ann['id']] = other['id']
                    break
            if not duplicate:
                unique.append((ann, mask))
        parents = {a['id']: mask for a, mask in unique if a['class_id'] in whole_classes}
        for ann, mask in unique:
            parent_id = replaced_parents.get(ann.get('parent_id'), ann.get('parent_id'))
            if parent_id is not None and (parent_id not in parents or not cv2.countNonZero(mask & parents[parent_id])):
                ann.setdefault('flags', []).append('fish_association_requires_review')
                parent_id = None
            ann['parent_id'] = parent_id
        # Whole silhouettes provide association/recovery evidence, not invented
        # Head/Body/Tail labels. Retain uncovered ones as explicit review regions.
        final=[]
        import numpy as np
        for ann, mask in unique:
            if ann['class_id'] in whole_classes:
                covered = np.zeros(mask.shape, np.uint8)
                for child, pixels in unique:
                    # Coverage asks whether pixels already have anatomical
                    # proposals, independently of uncertain fish ownership.
                    # Ambiguous associations must not duplicate a complete
                    # part mask as a second whole-fish review object.
                    if child['class_id'] not in whole_classes:
                        covered |= pixels
                missing = float(np.count_nonzero(mask & ~covered)) / max(1,np.count_nonzero(mask))
                if missing < .3:
                    continue
                ann['metadata']['requires_anatomy_assignment'] = True
                ann['metadata']['uncovered_fraction'] = missing
                ann['flags'].append('recovered_region_requires_anatomy_assignment')
                # Only the genuinely uncovered pixels remain, never overlap a
                # complete body with an identical whole-fish final object.
                remaining = mask & ~covered
                if np.count_nonzero(remaining) > 20:
                    ann['segmentation'] = mask_to_rle(remaining)
                    ann['bbox'] = list(cv2.boundingRect(remaining))
            ann['metadata']['fish_instance_id'] = ann.get('parent_id') or (ann['id'] if ann['class_id'] in whole_classes else None)
            ann['parent_id'] = None
            final.append(ann)
        output['annotations'] = final
        output['automation']['unresolved_detections'] = unresolved
        output['automation']['errors'].extend(u['reason'] for u in unresolved)
        output['automation']['baseline_dataset_id'] = profile['dataset_id'] if profile else None
        output['automation']['mask_pipeline_version'] = 4
        output['automation']['prediction_model_version'] = self.version
        output['automation']['recovery'] = recovery
        if not final:
            output['automation']['errors'].append('No usable masks after primary, crop and foreground/SAM recovery. Human review required; absence of fish is unconfirmed.')
        output['automation']['difficult'] = not final or bool(unresolved) or any(a['metadata'].get('requires_anatomy_assignment') for a in final)
        output['automation']['status'] = 'difficult_requires_review' if output['automation']['difficult'] else 'predictions_require_review'
        output['automation']['whole_fish_masks'] = sum(a['class_id'] in whole_classes for a in final)
        output['automation']['internal_fish_silhouettes'] = len(parents)
        output['automation']['pixel_masks'] = len(final)
        output['automation']['review_quality'] = assess({**document, **output})
        return output


def refine(store, image_id, payload):
    """Return a proposal; optimistic saving and undo remain owned by the editor."""
    from src.annotation.store import AnnotationError
    from src.annotation.sam2 import get_sam2_service
    from src.api.annotation_automation import _usable_mask
    document = store.get(image_id)
    store._check_revision(document, payload.get('expected_revision'))
    selected = next((a for a in document['annotations'] if a['id'] == payload.get('annotation_id')), None)
    if selected and selected['status'] in {'approved', 'manual_verified'}:
        raise AnnotationError('Approved masks are protected. Explicitly edit and save before regeneration.')
    bbox = payload.get('box') or (selected.get('bbox') if selected else None)
    if bbox is not None:
        import math
        if not isinstance(bbox, list) or len(bbox) != 4 or any(isinstance(v, bool) or not isinstance(v,(float,int)) or not math.isfinite(v) for v in bbox) or min(bbox) < 0 or min(bbox[2:]) <= 0:
            raise AnnotationError('Box prompts must be finite [x, y, width, height] coordinates.')
        x,y,w,h=bbox
        bbox=[max(0,x-w*.1),max(0,y-h*.1),min(document['width'],x+w*1.1),min(document['height'],y+h*1.1)]
    points, labels = payload.get('points', []), payload.get('labels', [])
    if not selected and not points and bbox is None:
        raise AnnotationError('Click a positive point or draw a rough box to add a missing region.')
    frame = store.frame(image_id)
    key = f"refine:{image_id}:{document['revision']}"
    identity = selected['id'] if selected else 'new-region'
    with get_sam2_service().open_frame(frame, key) as session:
        candidate = session.predict(identity, bbox,
                                    point_coords=points or None, point_labels=labels or None)
        mask = _usable_mask(candidate, frame.shape[:2], frame_key=key, prompt_id=identity)
    if mask is None:
        raise AnnotationError('No usable foreground mask: ' + str(candidate.get('reason', 'Try additional positive/negative points.')))
    from src.annotation.masks import mask_to_rle
    return {'segmentation': mask_to_rle(mask), 'bbox': list(cv2.boundingRect(mask.astype('uint8'))),
            'expected_revision': document['revision'], 'provenance': candidate.get('provenance'), 'status': 'unreviewed'}
