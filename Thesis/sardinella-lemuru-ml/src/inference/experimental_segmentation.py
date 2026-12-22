"""Frame-owned MobileSAM candidates with explicit unvalidated-mask provenance.

The optional experimental Body scorer may use engineering-checked candidates;
this does not validate the masks for calibrated fusion or defect claims.
"""
from __future__ import annotations
from src.inference.inspection_timing import timed

from collections.abc import Mapping
import hashlib
import json
import os
from time import perf_counter

import cv2
import numpy as np


BACKENDS = {"grabcut", "mobilesam_experimental", "geometry_only"}


def segmentation_backend(value=None):
    name = str(value if value is not None else os.getenv("SEGMENTATION_BACKEND", "grabcut")).strip().lower()
    if name not in BACKENDS:
        raise ValueError("Segmentation backend must be grabcut, mobilesam_experimental or geometry_only.")
    return name


def inspection_segmentation_backend(value=None):
    """Automatic inspection uses SAM; explicit operators can select fallback."""
    return segmentation_backend(value if value is not None else os.getenv("SEGMENTATION_BACKEND", "mobilesam_experimental"))


class ExperimentalFrameSegmentation:
    def __init__(self, frame, frame_id, *, service=None):
        self.frame, self.frame_id = frame, frame_id
        self.service = service
        self.parents = []
        self.parts = []
        self.associations = ()
        self.trusted_parts = []
        self.reviewed_instances = {}
        self.reviewed_ownership = {}
        self.frame_key = None
        self.candidates, self.ownership = {}, {}
        self.shadow = {"applied_to_grading": False, "reason": "No candidate analysis has run."}
        self._generation_key = None
        self._immutable_digest = None
        self._reports = {}
        self._diagnostics = {"backend": "mobilesam_experimental", "experimental": True,
                             "embedding_calls": 0, "prompt_calls": 0, "segmentation_ms": 0.0,
                             "used_for_grading": False, "validation_status": "Not validated"}

    @timed("segmentation_and_ownership")
    def prepare(self, parents, parts=(), associations=None, *, trusted_parts=(), reviewed_instances=None,
                ownership_only=False, additional_parts=False, refine_crowded=False):
        from src.inference.mask_ownership import validate_candidate_masks, shadow_mask_associations, trusted_prompt_points
        parents = list(parents)
        parts = list(parts)
        associations = tuple(associations) if associations is not None else None
        self.trusted_parts = list(trusted_parts)
        self.reviewed_instances = dict(reviewed_instances or {})
        self.reviewed_ownership = {}
        point_prompts = {p.track_id: trusted_prompt_points(p.track_id, self.trusted_parts, self.frame.shape) for p in parents}
        # Estimated retry seeds depend on accepted part ownership as well as
        # pixels and parent boxes. Diagnostic-only raw candidates are excluded.
        part_signature = json.dumps([part.to_dict() if hasattr(part, "to_dict") else part for part in parts],
                                    sort_keys=True, separators=(",", ":"))
        def field(value, name, default=None):
            return value.get(name, default) if isinstance(value, Mapping) else getattr(value, name, default)
        association_signature = tuple((field(row, "status"), field(row, "track_id"),
            tuple(field(field(row, "part"), "bbox", ()))) for row in (associations or ()))
        generation_key = (self._pixel_digest(),
                          tuple((p.track_id, tuple(p.bbox),
                                 tuple(map(tuple, point_prompts[p.track_id]["point_coords"])),
                                 tuple(point_prompts[p.track_id]["point_labels"])) for p in parents),
                          part_signature, association_signature, refine_crowded)
        if ownership_only:
            # Association scores refer to these exact foreground pixels.
            # Rechecking their ownership must not replace the supporting mask
            # with a new prompt result midway through the same decision.
            matching = self._generation_key is not None and self._generation_key[:3] == generation_key[:3]
            if additional_parts:
                matching = (self._generation_key is not None and self._generation_key[:2]==generation_key[:2]
                    and len(parts)>len(self.parts) and parts[:len(self.parts)]==self.parts)
            if not matching:
                raise ValueError("Ownership-only revalidation requires identical source, parents, prompts and parts.")
            self._diagnostics["ownership_revalidation_runs"] = self._diagnostics.get("ownership_revalidation_runs", 0) + 1
        if self._generation_key != generation_key and not ownership_only:
            self.parents = parents
            self.frame_key = f"{self.frame_id}:{generation_key[0]}"
            self.candidates, self._reports = {}, {}
            started = perf_counter()
            self._diagnostics["candidate_generation_runs"] = self._diagnostics.get("candidate_generation_runs", 0) + 1
            if parents:
                try:
                    if self.service is None:
                        from src.inference.mobilesam_backend import get_mobilesam_service
                        self.service = get_mobilesam_service()
                    with self.service.open_frame(self.frame, self.frame_key) as session:
                        for parent in parents:
                            # Detector rectangles are box prompts. Their centers
                            # are not invented anatomical positive/negative points.
                            points = point_prompts[parent.track_id]
                            options = ({"point_coords": points["point_coords"], "point_labels": points["point_labels"]}
                                       if points["point_coords"] else {})
                            try:
                                self.candidates[parent.track_id] = session.predict(
                                    parent.track_id, parent.bbox, detection_version=generation_key[0], **options)
                                self.candidates[parent.track_id]["reviewed_point_prompts"] = points
                            except Exception as error:
                                self.candidates[parent.track_id] = self._unavailable(error)
                        if refine_crowded:
                            refinement_started = perf_counter()
                            # A second prompt is useful only for a segmentation
                            # failure. Missing Model 2 parts or a clipped tail are
                            # not repaired by choosing a different silhouette.
                            from src.inference.crowded_segmentation import estimated_refinement_prompts, select_refined_candidates
                            initial_checks = validate_candidate_masks(self.candidates, parents, parts,
                                associations=associations, frame_shape=self.frame.shape, expected_frame_key=self.frame_key)
                            plans = estimated_refinement_prompts(self.candidates, parents, parts,
                                associations=associations, frame_shape=self.frame.shape, ownership=initial_checks)
                            proposals = {}
                            association_only = {"required_body_evidence_unavailable", "required_head_evidence_unavailable",
                                                "required_anatomical_ownership_ambiguous", "mask_touches_frame_boundary",
                                                "parent_touches_frame_boundary"}
                            for parent in parents:
                                plan = plans.get(parent.track_id, {})
                                failures = set(initial_checks.get(parent.track_id, {}).get("reasons") or [])
                                if plan.get("status") != "planned" or not failures - association_only or len(proposals) >= 8:
                                    continue
                                try:
                                    proposed = session.predict(parent.track_id, parent.bbox,
                                        detection_version=f"{generation_key[0]}:crowded-refinement",
                                        point_coords=plan["point_coords"], point_labels=plan["point_labels"],
                                        point_prompt_source=plan["source"])
                                    proposed["estimated_point_prompts"] = plan
                                    proposals[parent.track_id] = proposed
                                except Exception as error:
                                    plan["retry_error"] = type(error).__name__
                            if proposals:
                                self.candidates, _, selection = select_refined_candidates(self.candidates, proposals,
                                    parents, parts, associations=associations, frame_shape=self.frame.shape,
                                    expected_frame_key=self.frame_key)
                            else:
                                selection = {"selected_variant": "initial", "replaced_parent_ids": [],
                                             "reason": "No unresolved native segmentation defect with safe refinement prompts."}
                            self._diagnostics["crowded_refinement"] = {"plans": plans, "selection": selection,
                                "retry_count": len(proposals), "maximum_refined_parents": 8,
                                "same_model_and_device": True, "native_pixels_modified": False}
                            self._diagnostics["refinement_ms"] = round((perf_counter()-refinement_started)*1000, 3)
                        measured = session.diagnostics()
                        for key in ("embedding_calls", "embedding_ms", "actual_encoder_forward_calls", "prompt_calls",
                                    "prompt_ms", "prompt_cache_hits", "cpu_fallbacks", "prompt_requests", "decoder_attempts"):
                            value = measured.get(key)
                            if isinstance(value, (int, float)):
                                measured[key] = value + (self._diagnostics.get(key) or 0)
                        self._diagnostics.update(measured)
                except Exception as error:
                    for parent in parents:
                        self.candidates.setdefault(parent.track_id, self._unavailable(error))
                    self._diagnostics.update(status="unavailable", reason=str(error), error_type=type(error).__name__)
            self._diagnostics["segmentation_ms"] = round(self._diagnostics.get("segmentation_ms", 0)
                                                         + (perf_counter() - started) * 1000, 3)
            self._generation_key = generation_key
        self.parts = list(parts)
        self.associations = associations or ()
        ownership_started = perf_counter()
        try:
            self.ownership = validate_candidate_masks(self.candidates, parents, self.parts,
                                                      associations=associations, frame_shape=self.frame.shape,
                                                      expected_frame_key=self.frame_key)
            self.shadow = shadow_mask_associations(self.candidates, self.ownership, parents, parts)
            reviewed_candidates = {identity: {"mask": row["whole_mask"], "parent_id": identity,
                "bbox_global": next(p.bbox for p in parents if p.track_id == identity),
                "provenance": {"frame_key": self.frame_key, "coordinate_space": "original_frame",
                    "mask_shape": list(self.frame.shape[:2]), "source": "reviewed_native_instance_mask",
                    "parent_id": identity,
                    "original_bbox_global": list(next(p.bbox for p in parents if p.track_id == identity)),
                    "validation_provenance": row.get("validation_provenance")}}
                for identity, row in self.reviewed_instances.items()}
            self.reviewed_ownership = (validate_candidate_masks(
                {**self.candidates, **reviewed_candidates}, parents, self.parts, associations=associations,
                frame_shape=self.frame.shape, expected_frame_key=self.frame_key) if reviewed_candidates else {})
        except Exception as error:
            # Optional mask diagnostics must not discard the original weighted
            # verdict if an ownership validator cannot process a candidate.
            self.ownership = {p.track_id: {"status": "unavailable", "engineering_checks_passed": False,
                "ownership_validated": False, "approved_for_grading": False,
                "reasons": ["Mask ownership processing failed; candidate withheld."],
                "error_type": type(error).__name__} for p in parents}
            self.shadow = {"applied_to_grading": False, "reason": "Ownership validation unavailable."}
        self._diagnostics["ownership_ms"] = round(self._diagnostics.get("ownership_ms", 0.)
                                                  + (perf_counter()-ownership_started)*1000, 3)
        self._reports.clear()
        self._surface_results = {}

    @staticmethod
    def _unavailable(error):
        return {"status": "unavailable", "mask": None, "reason": "MobileSAM inference unavailable.",
                "error_type": type(error).__name__, "detail": str(error), "score": None}

    def _pixel_digest(self):
        # A read-only flag alone is insufficient: a writable alias could edit
        # its backing array. Only cache when the entire base chain ends in
        # immutable bytes, as with an owned still-image snapshot.
        cached = self._immutable_digest
        if cached is not None and cached[0] is self.frame:
            return cached[1]
        base = self.frame
        while isinstance(base, np.ndarray):
            base = base.base
        digest = hashlib.blake2b(memoryview(np.ascontiguousarray(self.frame)), digest_size=16).hexdigest()
        if isinstance(base, bytes):
            self._immutable_digest = (self.frame, digest)
        return digest

    def is_current(self):
        # The shared embedding depends on every source pixel, including pixels
        # outside a particular fish ROI. Never reuse it after an in-place edit.
        return self._generation_key is not None and self._generation_key[0] == self._pixel_digest()

    @staticmethod
    def _crop_integrity(mask, bounds, ownership):
        """Keep an analysis crop from manufacturing a severed terminal face.

        Native-mask ownership and crop completeness are separate checks. This
        copied record adds the crop check without editing or reassigning any
        native pixels, changing native ownership, or relaxing its safeguards.
        """
        from src.inference.mask_ownership import head_integrity_mask_eligibility
        checked = dict(ownership)
        metrics = dict(checked.get("metrics") or {})
        reasons = list(checked.get("reasons") or [])
        native_pixels = int(np.count_nonzero(mask))
        valid_bounds = (0 <= bounds.x1 < bounds.x2 <= mask.shape[1]
                        and 0 <= bounds.y1 < bounds.y2 <= mask.shape[0])
        retained = int(np.count_nonzero(mask[bounds.y1:bounds.y2, bounds.x1:bounds.x2])) if valid_bounds else 0
        complete = valid_bounds and native_pixels > 0 and retained == native_pixels
        crop_check = {
            "native_foreground_pixels": native_pixels,
            "crop_foreground_pixels": retained,
            "omitted_native_foreground_pixels": native_pixels - retained,
            "retained_foreground_fraction": retained / max(1, native_pixels),
            "contains_complete_native_silhouette": complete,
            "analysis_crop_truncated": valid_bounds and retained < native_pixels,
            "valid_analysis_crop_bounds": valid_bounds,
            "native_silhouette_frame_clipped": bool(
                mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any()),
        }
        metrics["analysis_crop_retention"] = crop_check
        if not valid_bounds:
            reasons.append("invalid_analysis_crop_bounds")
        elif not complete:
            reasons.append("analysis_crop_truncates_silhouette")
        checked.update(metrics=metrics, reasons=sorted(set(reasons)))
        if not complete:
            checked.update(mask_geometry_checks_passed=False, engineering_checks_passed=False)
        return checked, head_integrity_mask_eligibility(checked), crop_check

    def get(self, parent_id, bounds):
        reviewed = self.reviewed_instances.get(parent_id)
        if reviewed is not None and self.is_current() and self.reviewed_ownership.get(parent_id, {}).get("engineering_checks_passed"):
            native = reviewed["whole_mask"]
            local = native[bounds.y1:bounds.y2, bounds.x1:bounds.x2]
            x, y, width, height = cv2.boundingRect(native.astype(np.uint8))
            return local, {"source": "reviewed_native_instance_mask", "status": "reviewed_for_features",
                "measurement_validated": True, "ownership_validated": True,
                "validation_provenance": reviewed["validation_provenance"], "parent_track_id": parent_id,
                "source_id": reviewed.get("source_id"), "frame_pixels_sha256": reviewed.get("frame_pixels_sha256"),
                "coordinate_space": "crop_local_native_pixels", "frame_id": self.frame_id,
                "full_frame_foreground_bbox": [x,y,x+width,y+height], "full_frame_foreground_pixels": int(native.sum()),
                "native_frame_shape": list(native.shape), "full_frame_native_mask": True,
                "sampling": {"estimated": False, "native_output_shape": list(local.shape)},
                "crop_bounds": [bounds.x1,bounds.y1,bounds.x2,bounds.y2]}
        candidate = self.candidates.get(parent_id, {})
        ownership = self.ownership.get(parent_id, {})
        mask = candidate.get("mask")
        current = self.is_current()
        usable = current and ownership.get("engineering_checks_passed") is True
        if not isinstance(mask, np.ndarray) or mask.shape != self.frame.shape[:2] or not usable:
            local = None
        else:
            local = np.asarray(mask[bounds.y1:bounds.y2, bounds.x1:bounds.x2], dtype=bool)
        metadata = {"source": "mobilesam_experimental_candidate", "status": "estimated_candidate" if local is not None else "unavailable",
            "reason": "; ".join(str(reason) for reason in ownership.get("reasons", [])) or candidate.get("reason") or "Experimental candidate; ownership is not independently validated.",
            "backend": "mobilesam_experimental", "experimental": True, "ownership_validated": False,
            "parent_isolation_reliable": usable, "parent_isolation_reasons": ownership.get("reasons", []),
            "measurement_validated": False, "mask_validated_for_cracks": False, "approved_for_grading": False,
            "sampling": {"mode": "mobilesam_candidate", "estimated": True,
                         "native_shape": list(self.frame.shape[:2]),
                         "native_output_shape": [bounds.height, bounds.width], "native_boundary_validated": False},
            "candidate_provenance": candidate.get("provenance", {}), "ownership": ownership,
            "full_frame_foreground_bbox": ownership.get("metrics", {}).get("foreground_bbox"),
            "full_frame_foreground_pixels": ownership.get("metrics", {}).get("foreground_pixels"),
            "native_frame_shape": list(self.frame.shape[:2]), "full_frame_native_mask": True,
            "crop_foreground_pixels": int(local.sum()) if local is not None else 0,
            "frame_id": self.frame_id, "parent_track_id": parent_id,
            "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
            "coordinate_space": "crop_local_native_pixels", "segmentation_ms": 0.0}
        if not current:
            metadata.update(reason="Source frame changed; recompute candidates before reuse.", stale_source_frame=True,
                            parent_isolation_reliable=False)
        if current and isinstance(mask, np.ndarray) and mask.shape == self.frame.shape[:2]:
            checked, eligibility, retention = self._crop_integrity(mask, bounds, ownership)
            metadata.update(ownership=checked, native_ownership=ownership,
                            head_integrity_eligibility=eligibility, analysis_crop_retention=retention)
        return local, metadata

    def head_integrity_mask(self, parent_id, bounds):
        """Return a candidate for Head-absence review without requiring a Head detection.

        The normal ``get`` path still withholds masks that fail engineering
        checks. Those checks require Head evidence, which a headless fish cannot
        supply. Geometry, isolation, clipping, and neighbor contamination stay
        in force through a separate eligibility decision.
        """

        from src.inference.mask_ownership import head_integrity_mask_eligibility
        ownership = self.ownership.get(parent_id, {})
        eligibility = head_integrity_mask_eligibility(ownership)
        candidate = self.candidates.get(parent_id, {})
        mask = candidate.get("mask")
        current = self.is_current()
        metadata = {
            "source": "mobilesam_experimental_candidate",
            "backend": "mobilesam_experimental",
            "experimental": True,
            "ownership_validated": False,
            "approved_for_grading": False,
            "measurement_validated": False,
            "used_for_grading": False,
            "parent_track_id": parent_id,
            "ownership": ownership,
            "head_integrity_eligibility": eligibility,
            "parent_isolation_reliable": eligibility["eligible"] and current,
            "parent_isolation_reasons": list(ownership.get("reasons") or []),
            "candidate_provenance": candidate.get("provenance", {}),
        }
        if not current or not isinstance(mask, np.ndarray) or mask.shape != self.frame.shape[:2]:
            metadata.update(status="unavailable", reason="MobileSAM candidate is unavailable for Head-integrity review.")
            return None, metadata
        checked, eligibility, retention = self._crop_integrity(mask, bounds, ownership)
        metadata.update(ownership=checked, native_ownership=ownership,
                        head_integrity_eligibility=eligibility, analysis_crop_retention=retention,
                        parent_isolation_reliable=eligibility["eligible"])
        if not retention["valid_analysis_crop_bounds"]:
            metadata.update(status="unavailable", reason="Analysis crop bounds do not match the native frame.")
            return None, metadata
        local = np.asarray(mask[bounds.y1:bounds.y2, bounds.x1:bounds.x2], dtype=bool)
        metadata.update(
            status="eligible" if eligibility["eligible"] else "withheld",
            reason=eligibility["withheld_category"],
            full_frame_foreground_bbox=ownership.get("metrics", {}).get("foreground_bbox"),
            full_frame_foreground_pixels=ownership.get("metrics", {}).get("foreground_pixels"),
            native_frame_shape=list(self.frame.shape[:2]),
            crop_bounds=[bounds.x1, bounds.y1, bounds.x2, bounds.y2],
        )
        return local, metadata

    def anatomical_candidate(self, parent_id, bounds):
        """Expose a current candidate without requiring the missing detection.

        The usual feature accessor requires Head AND Body ownership evidence.
        Geometry checks can independently gate an anatomy investigation while
        preserving the fact that SAM has not validated anatomical identity.
        """
        candidate = self.candidates.get(parent_id, {})
        ownership = self.ownership.get(parent_id, {})
        mask = candidate.get("mask")
        metadata = {"source": "mobilesam_anatomy_candidate", "frame_id": self.frame_id,
                    "parent_track_id": parent_id, "parent_isolation_reliable": False,
                    "ownership_validated": False, "validated_for_absence": False,
                    "coordinate_space": "crop_local_native_pixels",
                    "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
                    "reason": "; ".join(ownership.get("reasons", [])) or candidate.get("reason", "Fish mask unavailable.")}
        if (not self.is_current() or ownership.get("mask_geometry_checks_passed") is not True
                or not isinstance(mask, np.ndarray) or mask.shape != self.frame.shape[:2]):
            return None, metadata
        # Any pixel in another parent's box is withheld conservatively, even
        # when that neighboring fish's own SAM proposal is unavailable.
        for parent in self.parents:
            if parent.track_id == parent_id:
                continue
            left, top, right, bottom = parent.bbox
            left, top = max(0, int(np.floor(left))), max(0, int(np.floor(top)))
            right, bottom = min(mask.shape[1], int(np.ceil(right))), min(mask.shape[0], int(np.ceil(bottom)))
            if right > left and bottom > top and mask[top:bottom, left:right].any():
                metadata.update(overlapping=True, reason="Neighboring fish may own pixels in this silhouette.")
                return None, metadata
        local = mask[bounds.y1:bounds.y2, bounds.x1:bounds.x2]
        clipped = bool(int(np.count_nonzero(local)) != int(np.count_nonzero(mask))
                       or mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
        metadata.update(parent_isolation_reliable=True, clipped=clipped,
                        reason="Current fish-specific mask passed geometry checks; anatomical identity remains unvalidated.")
        return local, metadata

    def body_mask(self, parent_id, bounds):
        from src.inference.mask_ownership import body_support_mask
        if not self.is_current():
            return None, {"source": "unavailable", "validated": False, "reason": "Source frame changed; Body pixels withheld."}
        reviewed = self.reviewed_instances.get(parent_id)
        if reviewed is not None and self.reviewed_ownership.get(parent_id, {}).get("engineering_checks_passed"):
            return reviewed["body_mask"][bounds.y1:bounds.y2,bounds.x1:bounds.x2], {
                "source": "reviewed_native_body_mask", "validated": True,
                "body_region_validated": reviewed.get("body_region_validated") is True,
                "expected_parent_id": parent_id, "validation_provenance": reviewed["validation_provenance"],
                "full_body_pixel_count": int(reviewed['body_mask'].sum()),
                "source_id": reviewed.get('source_id'), "frame_pixels_sha256": reviewed.get('frame_pixels_sha256')}
        mask, metadata = body_support_mask(parent_id, self.candidates.get(parent_id, {}),
                                          self.ownership.get(parent_id, {}), self.trusted_parts, self.frame.shape)
        if mask is None:
            return None, metadata
        return mask[bounds.y1:bounds.y2, bounds.x1:bounds.x2], {**metadata,
            "full_body_pixel_count": int(mask.sum())}

    @timed("exclusive_pixels")
    def experimental_fish_mask(self, parent_id, bounds, *, visible_surface=False):
        """Exclusive native pixels for diagnostics, never reviewed anatomy.

        Missing detector Head/Body labels alone do not contaminate a silhouette.
        All geometric, provenance, foreign-anatomy and association conflicts
        remain blockers. Shared pixels are omitted from this derived feature
        mask only; original SAM candidates and their ownership stay untouched.
        """
        if parent_id in self.reviewed_instances and self.is_current() and self.reviewed_ownership.get(parent_id, {}).get("engineering_checks_passed"):
            mask, metadata = self.get(parent_id, bounds)
            return mask, {**metadata, "feature_pixels_reliable": True, "feature_scope": "reviewed_native_fish_pixels",
                          "native_pixels_modified": False, "shared_pixels_excluded": 0, "feature_mask_blockers": []}
        mask, metadata = self.head_integrity_mask(parent_id, bounds)
        ownership = metadata.get("native_ownership", metadata.get("ownership", {}))
        reasons = set(ownership.get("reasons") or [])
        allowed = {"required_head_evidence_unavailable", "required_body_evidence_unavailable"}
        clipping = {"mask_touches_frame_boundary", "parent_touches_frame_boundary"}
        if visible_surface:
            # Clipping withholds complete anatomical dimensions, not all
            # independently owned visible surface pixels. Ownership approval
            # and the strict whole-anatomy/head-integrity path stay unchanged.
            allowed |= clipping
        metrics = ownership.get("metrics", {})
        if not metrics.get("mask_touches_frame_boundary"):
            allowed.add("parent_touches_frame_boundary")
        blockers = sorted(reasons - allowed)
        clipping_only = visible_surface and bool(reasons & clipping) and not blockers
        if ownership.get("mask_geometry_checks_passed") is not True and not clipping_only:
            blockers.append("native_mask_geometry_checks_failed")
        if mask is None or not self.is_current():
            blockers.append("current_source_mask_unavailable")
        retention = metadata.get("analysis_crop_retention") or {}
        if retention and retention.get("valid_analysis_crop_bounds") is not True:
            blockers.append("invalid_feature_crop_bounds")
        metadata = {**metadata, "source": "mobilesam_exclusive_native_feature_pixels", "experimental": True,
            "measurement_validated": False, "ownership_validated": False, "approved_for_grading": False,
            "feature_pixels_reliable": False, "feature_mask_blockers": sorted(set(blockers)),
            "feature_scope": "visible_exclusive_fish_pixels", "native_pixels_modified": False}
        if visible_surface:
            metadata.update(clipped=bool(reasons & clipping),
                full_fish_measurements_allowed=not bool(reasons & clipping))
        metadata["feature_mask_partial_crop"] = retention.get("analysis_crop_truncated") is True
        if metadata["feature_mask_partial_crop"]:
            metadata["feature_scope"] = "visible_exclusive_crop_pixels"
        if blockers:
            metadata.update(status="unavailable", reason="; ".join(sorted(set(blockers))))
            return None, metadata
        exclusive = mask.copy()
        shared = np.zeros(exclusive.shape, bool)
        neighbor_box_pixels = 0
        for parent in self.parents:
            if parent.track_id == parent_id:
                continue
            other = self.candidates.get(parent.track_id, {}).get("mask")
            if isinstance(other, np.ndarray) and other.shape == self.frame.shape[:2]:
                shared |= mask & (other[bounds.y1:bounds.y2, bounds.x1:bounds.x2] != 0)
            elif (parent.bbox[0] < bounds.x2 and parent.bbox[2] > bounds.x1
                  and parent.bbox[1] < bounds.y2 and parent.bbox[3] > bounds.y1):
                left = max(bounds.x1, int(np.floor(parent.bbox[0])))-bounds.x1
                top = max(bounds.y1, int(np.floor(parent.bbox[1])))-bounds.y1
                right = min(bounds.x2, int(np.ceil(parent.bbox[2])))-bounds.x1
                bottom = min(bounds.y2, int(np.ceil(parent.bbox[3])))-bounds.y1
                unknown = mask[top:bottom, left:right]
                if unknown.any():
                    if not visible_surface:
                        metadata.update(status="unavailable", reason="neighbor_mask_unavailable",
                                        feature_mask_blockers=["neighbor_mask_unavailable"])
                        return None, metadata
                    # A failed prompt elsewhere in the frame must not erase
                    # this fish's features. Withhold only pixels that could
                    # belong to that neighbor; no ownership is reassigned.
                    shared[top:bottom, left:right] |= unknown
                    neighbor_box_pixels += int(unknown.sum())
        exclusive &= ~shared
        if not exclusive.any():
            metadata.update(status="unavailable", reason="no_exclusive_foreground_pixels")
            return None, metadata
        exclusive.flags.writeable = False
        metadata.update(status="estimated_feature_support", feature_pixels_reliable=True,
            parent_isolation_reliable=True, shared_pixels_excluded=int(shared.sum()),
            neighbor_box_pixels_excluded=neighbor_box_pixels,
            feature_foreground_pixels=int(exclusive.sum()), reason="Native exclusive foreground; independent mask validation is pending.")
        return exclusive, metadata

    def _body_axis_evidence(self, parent_id):
        """Only exclusive current-frame parent pixels can orient a short Body."""
        from src.inference.body_axis import parent_axis_evidence
        if not self.is_current():
            return None
        reviewed = self.reviewed_instances.get(parent_id) or {}
        native = reviewed.get('whole_mask') if self.reviewed_ownership.get(parent_id, {}).get('engineering_checks_passed') else None
        if native is None:
            native = self.candidates.get(parent_id, {}).get('mask')
        if not isinstance(native, np.ndarray) or native.shape != self.frame.shape[:2]:
            return None
        exclusive = native.astype(bool).copy()
        for neighbor in self.parents:
            if neighbor.track_id == parent_id:
                continue
            other = self.candidates.get(neighbor.track_id, {}).get('mask')
            if isinstance(other, np.ndarray) and other.shape == native.shape:
                exclusive &= ~other.astype(bool)
            else:
                left, top, right, bottom = [int(v) for v in neighbor.bbox]
                if exclusive[max(0,top):max(0,bottom),max(0,left):max(0,right)].any():
                    return None
        return parent_axis_evidence(exclusive, parent_id, self.frame_id)

    def experimental_body_mask(self, parent_id, bounds):
        reviewed, metadata = self.body_mask(parent_id, bounds)
        if reviewed is not None:
            source_body = self.reviewed_instances.get(parent_id, {}).get("body_mask")
            total = metadata.get('full_body_pixel_count')
            complete = isinstance(total, int) and total > 0 and total == int(reviewed.sum())
            return reviewed, {**metadata, "parent_track_id": parent_id, "frame_id": self.frame_id, "native_pixels_modified": False,
                "body_longitudinal_axis": self._body_axis_evidence(parent_id),
                "source": "reviewed_native_body_mask", "body_region_validated": metadata.get('validated') is True,
                "frame_id": self.frame_id, "native_frame_shape": list(self.frame.shape[:2]),
                "frame_pixels_sha256": hashlib.sha256(memoryview(np.ascontiguousarray(self.frame))).hexdigest(),
                "feature_pixels_reliable": True, "feature_mask_blockers": [], "body_window_complete": complete,
                "body_window_clipped": False, "measurement_scope": "assigned_body_observation_window"}
        whole, metadata = self.experimental_fish_mask(parent_id, bounds)
        metadata = {**metadata, "validated": False, "body_region_validated": False,
                    "body_region_source": "estimated_owned_model2_body_roi", "parent_track_id": parent_id}
        def field(item, name, default=None):
            return item.get(name, default) if isinstance(item, Mapping) else getattr(item, name, default)
        parts = [field(row, "part") for row in self.associations
                 if field(row, "status") == "ASSIGNED" and field(row, "track_id") == parent_id
                 and field(field(row, "part"), "region") == "Body"]
        if whole is None and len(parts) == 1:
            scoped, scoped_metadata = self._visible_body_window(parent_id, bounds, field(parts[0], "bbox"))
            if scoped is not None:
                return scoped, scoped_metadata
        if whole is None or len(parts) != 1:
            return None, {**metadata, "reason": "One independently assigned Body detection is required for estimated Body support."}
        box = field(parts[0], "bbox")
        if not isinstance(box, (tuple, list)) or len(box) != 4:
            return None, {**metadata, "reason": "Body box is unavailable."}
        left, top = max(bounds.x1, int(np.floor(box[0]))), max(bounds.y1, int(np.floor(box[1])))
        right, bottom = min(bounds.x2, int(np.ceil(box[2]))), min(bounds.y2, int(np.ceil(box[3])))
        body = np.zeros(whole.shape, bool)
        if left < right and top < bottom:
            body[top-bounds.y1:bottom-bounds.y1, left-bounds.x1:right-bounds.x1] = whole[top-bounds.y1:bottom-bounds.y1, left-bounds.x1:right-bounds.x1]
        if not body.any():
            return None, {**metadata, "reason": "Assigned Body does not intersect exclusive fish pixels."}
        height, width = self.frame.shape[:2]
        body_clipped = box[0] <= 0 or box[1] <= 0 or box[2] >= width or box[3] >= height
        body.flags.writeable = False
        return body, {**metadata, "status": "estimated_body_support", "source": "mobilesam_exclusive_body_roi_pixels",
                      "frame_id": self.frame_id,
                      "frame_pixels_sha256": hashlib.sha256(memoryview(np.ascontiguousarray(self.frame))).hexdigest(),
                      "body_longitudinal_axis": self._body_axis_evidence(parent_id),
                      "body_window_complete": bool(box[0] >= bounds.x1 and box[1] >= bounds.y1
                          and box[2] <= bounds.x2 and box[3] <= bounds.y2),
                      "body_window_clipped": body_clipped, "measurement_scope": "assigned_body_observation_window",
                      "reason": "Owned Body ROI intersected with exclusive fish pixels; not a validated Body segmentation."}

    def _visible_body_window(self, parent_id, bounds, box):
        """Allow a complete visible Body window when only other anatomy clips.

        This does not approve the whole fish, its length, its Head endpoint or
        ambiguous parts. Every non-clipping native ownership failure remains.
        """
        unavailable = {"source": "unavailable", "feature_pixels_reliable": False}
        if not self.is_current() or not isinstance(box, (tuple, list)) or len(box) != 4:
            return None, unavailable
        checks = self.ownership.get(parent_id, {})
        allowed = {"mask_touches_frame_boundary", "parent_touches_frame_boundary", "required_head_evidence_unavailable"}
        reasons = set(checks.get("reasons") or [])
        if not reasons.intersection({'mask_touches_frame_boundary', 'parent_touches_frame_boundary'}) or reasons-allowed:
            return None, {**unavailable, "reason": "Non-clipping whole-mask ownership failure remains."}
        height, width = self.frame.shape[:2]
        if not (0 < box[0] < box[2] < width and 0 < box[1] < box[3] < height
                and bounds.x1 <= box[0] and bounds.y1 <= box[1] and bounds.x2 >= box[2] and bounds.y2 >= box[3]):
            return None, {**unavailable, "reason": "The Body observation window is itself clipped."}
        native = self.candidates.get(parent_id, {}).get("mask")
        if not isinstance(native, np.ndarray) or native.shape != (height, width):
            return None, unavailable
        left, top, right, bottom = int(np.floor(box[0])), int(np.floor(box[1])), int(np.ceil(box[2])), int(np.ceil(box[3]))
        support = native[top:bottom, left:right].astype(bool).copy()
        initial_area = int(support.sum())
        for other in self.parents:
            if other.track_id == parent_id: continue
            neighbor = self.candidates.get(other.track_id, {}).get("mask")
            if isinstance(neighbor, np.ndarray) and neighbor.shape == (height, width):
                support &= ~neighbor[top:bottom, left:right].astype(bool)
            elif min(right, other.bbox[2]) > max(left, other.bbox[0]) and min(bottom, other.bbox[3]) > max(top, other.bbox[1]):
                return None, {**unavailable, "reason": "Neighbor mask is unavailable in the Body observation window."}
        retained = int(support.sum())
        from src.inference.mask_ownership import MaskOwnershipConfig
        rules = MaskOwnershipConfig()
        if (retained < rules.minimum_mask_pixels or 1-retained/max(1, initial_area) > rules.maximum_pair_overlap_fraction):
            return None, {**unavailable, "reason": "Insufficient exclusive Body-window pixels."}
        body = np.zeros((bounds.height, bounds.width), bool)
        body[top-bounds.y1:bottom-bounds.y1, left-bounds.x1:right-bounds.x1] = support
        body.flags.writeable = False
        return body, {"source": "mobilesam_exclusive_body_roi_pixels", "status": "visible_body_window_only",
            "body_longitudinal_axis": self._body_axis_evidence(parent_id),
            "frame_id": self.frame_id, "native_frame_shape": list(self.frame.shape[:2]),
            "parent_track_id": parent_id, "feature_pixels_reliable": True, "feature_mask_blockers": [],
            "measurement_scope": "assigned_body_observation_window", "body_window_complete": True,
            "body_window_clipped": False, "full_fish_frame_clipped": True, "clipped": True,
            "full_fish_measurements_allowed": False, "body_region_validated": False, "validated": False,
            "measurement_validated": False, "ownership_validated": False, "native_pixels_modified": False,
            "frame_pixels_sha256": hashlib.sha256(memoryview(np.ascontiguousarray(self.frame))).hexdigest(),
            "candidate_provenance": self.candidates[parent_id].get("provenance", {}),
            "source_whole_fish_withholding_reasons": sorted(reasons), "shared_pixels_excluded": initial_area-retained,
            "feature_foreground_pixels": retained, "crop_bounds": [bounds.x1, bounds.y1, bounds.x2, bounds.y2],
            "reason": "Complete exclusive Body observation; clipped full-fish anatomy remains withheld."}

    @timed("mask_report")
    def report(self, parent_id, *, include_visuals=True):
        if not self.is_current():
            return {"backend": "mobilesam_experimental", "experimental": True, "status": "unavailable",
                    "ownership_status": "unavailable", "validation_status": "Not validated", "used_for_grading": False,
                    "parent_track_id": parent_id, "frame_id": self.frame_id,
                    "reasons": ["Source frame changed or no candidates prepared; recompute before reuse."]}
        if include_visuals and parent_id in self._reports:
            return self._reports[parent_id]
        candidate = self.candidates.get(parent_id, {})
        ownership = self.ownership.get(parent_id, {})
        mask = candidate.get("mask")
        def polygons(binary, vertex_budget=4096):
            contours = []
            found, _ = cv2.findContours(binary.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            for item in sorted(found, key=cv2.contourArea, reverse=True)[:64]:
                polygon = cv2.approxPolyDP(item, 1.0, True).reshape(-1, 2)
                if len(polygon) >= 3 and len(polygon) <= vertex_budget:
                    contours.append(polygon.astype(int).tolist())
                    vertex_budget -= len(polygon)
            return contours
        contours, conflicts, visual_pixels = [], [], {}
        if include_visuals and isinstance(mask, np.ndarray) and mask.shape == self.frame.shape[:2]:
            from src.inference.feature_pixels import whole_fish_visual_pixels
            visual, visual_pixels = whole_fish_visual_pixels(mask, self.parents, self.candidates, parent_id)
            contours = polygons(visual)
            overlap = np.zeros(mask.shape, dtype=bool)
            for neighbor_id in ownership.get("conflicting_parent_ids", []):
                neighbor = self.candidates.get(neighbor_id, {}).get("mask")
                if isinstance(neighbor, np.ndarray) and neighbor.shape == mask.shape:
                    overlap |= (mask != 0) & (neighbor != 0)
            if overlap.any():
                conflicts = polygons(overlap, vertex_budget=2048)
        own_shadow = {**self.shadow,
            "parts": [row for row in self.shadow.get("parts", []) if row.get("proposed_track_id") == parent_id
                      or any(support.get("parent_id") == parent_id for support in row.get("supports", []))],
            "parents": {parent_id: self.shadow.get("parents", {}).get(parent_id, {})}} if include_visuals else {}
        reasons = list(ownership.get("reasons") or [])
        if not reasons:
            if ownership.get("engineering_checks_passed") is True:
                reasons = ["Engineering checks passed; candidate remains unvalidated for anatomical ownership and grading."]
            else:
                reasons = [candidate.get("reason") or "Candidate mask ownership checks unavailable; candidate remains withheld."]
        report = {"backend": "mobilesam_experimental", "experimental": True,
            "status": candidate.get("status", "unavailable"),
            "ownership_status": ownership.get("status", "unavailable"),
            "engineering_checks_passed": ownership.get("engineering_checks_passed", False),
            "validation_status": "Not validated", "used_for_grading": False,
            "parent_track_id": parent_id, "frame_id": self.frame_id,
            "source_parent_bbox": next((list(parent.bbox) for parent in self.parents if parent.track_id == parent_id), None),
            "mask_score_unvalidated": candidate.get("score"),
            "checkpoint_sha256": candidate.get("provenance", {}).get("checkpoint_sha256"),
            "reviewed_point_prompts": candidate.get("reviewed_point_prompts", {}),
            "reasons": reasons,
            "ownership": ownership, "provenance": candidate.get("provenance", {}),
            "shadow_association": own_shadow,
            "mask_overlay": {"coordinate_space": "original_frame", "frame_id": self.frame_id,
                             "frame_width_px": self.frame.shape[1], "frame_height_px": self.frame.shape[0],
                             "parent_track_id": parent_id, **visual_pixels,
                             "contours": contours, "conflict_contours": conflicts, "candidate_only": True},
            "overlay_presentation": {"schema": "fish_feature_overlay_v2", "primary_region": "whole_fish_sam_visual_context",
                "cracks": "localized_red_only", "suspected": "light_dashed_red", "validated": "solid_red_with_recorded_validation",
                "graded_measurements": "Primary features use exclusive whole-fish native pixels; Body evidence is supplementary; protocol-specific calibration is required"},
            "timings": {"embedding_ms": candidate.get("embedding_ms", candidate.get("shared_embedding_ms")), "prompt_ms": candidate.get("prompt_ms")}}
        if candidate.get("detail") or candidate.get("error_type"):
            report["backend_error"] = {"type": candidate.get("error_type"), "detail": candidate.get("detail")}
        if include_visuals:
            self._reports[parent_id] = report
        return report

    def diagnostics(self):
        return {**self._diagnostics, "candidate_count": len(self.candidates),
                "engineering_checks_passed": sum(v.get("engineering_checks_passed") is True for v in self.ownership.values()),
                "applied_to_grading": False}
