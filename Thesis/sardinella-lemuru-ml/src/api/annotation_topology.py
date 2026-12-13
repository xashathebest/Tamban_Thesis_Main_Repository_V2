"""Annotation-only mask attachment checks, always in original image pixels."""
from __future__ import annotations

from math import ceil, floor

from src.api.annotation_geometry import mask_bbox, validate_segmentation

VERSION = 1
MINIMUM_CONTACT_PIXELS = 5
MINIMUM_PARENT_SUPPORT = .90
MAXIMUM_PART_OVERLAP = .50


def raster_mask(segmentation, shape, origin=(0, 0)):
    import cv2
    import numpy as np

    mask = np.zeros(shape, np.uint8)
    contours = [np.rint(np.asarray(ring) - origin).astype(np.int32)
                for ring in segmentation["polygons"] + segmentation.get("holes", [])]
    cv2.fillPoly(mask, contours, 1)
    return mask


def component_count(mask):
    import cv2
    return cv2.connectedComponents(mask, connectivity=8)[0] - 1


def ownership_scorer(geometries, fish, width, height):
    """Augment the existing conservative association using every polygon and hole."""
    from dataclasses import replace
    from src.inference.association import score_part_parent
    import numpy as np

    cached = {}
    def score(part, parent, rules):
        base = score_part_parent(part.bbox, parent, rules, part.confidence)
        seg = geometries.get(id(part))
        if not seg:
            return base
        try:
            if id(part) not in cached:
                validate_segmentation(seg, width, height)
                a,b,c,d = mask_bbox(seg)
                x,y = max(0,floor(a)),max(0,floor(b))
                shape = (max(1,min(height,ceil(d)+1)-y),max(1,min(width,ceil(c)+1)-x))
                cached[id(part)] = (x,y,raster_mask(seg,shape,(x,y)))
            x,y,mask = cached[id(part)]
            owner = fish[parent.track_id-1]
            if owner.get("segmentation"):
                parent_mask = raster_mask(owner["segmentation"], mask.shape, (x,y))
                provenance = "Whole-fish mask containment of native anatomical mask"
            else:
                parent_mask = np.zeros_like(mask)
                a,b,c,d = parent.bbox
                top,bottom = max(0,ceil(b)-y),min(mask.shape[0],floor(d)-y+1)
                left,right = max(0,ceil(a)-x),min(mask.shape[1],floor(c)-x+1)
                if bottom>top and right>left:
                    parent_mask[top:bottom,left:right] = 1
                provenance = "Native anatomical mask containment in Model 1 box"
            support = int((mask & parent_mask).sum())/max(1,int(mask.sum()))
        except (ValueError, TypeError, KeyError):
            return replace(base, eligible=False, failed_checks=base.failed_checks+("invalid_anatomical_mask",))
        candidate_score = min(1.0,base.score + (.22*support if owner.get("segmentation") else 0))
        failed = tuple(f for f in base.failed_checks if f != "association_score_below_threshold")
        if candidate_score < rules.minimum_association_score:
            failed += ("association_score_below_threshold",)
        if support < MINIMUM_PARENT_SUPPORT:
            failed += ("native_mask_ownership_support",)
        return replace(base, score=candidate_score, eligible=not failed, failed_checks=failed,
                       mask_support=support, mask_provided=True, mask_provenance=provenance)
    return score


def _largest_component(mask):
    import cv2
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return int(stats[1:, cv2.CC_STAT_AREA].max()) if count > 1 else 0


def mask_contact(first, second):
    """Require a real interface; no dilation radius based on fish size or gap filling."""
    import cv2
    import numpy as np

    # A single four-neighbor step handles adjacent raster pixels. It cannot
    # bridge even one full background pixel between independently drawn masks.
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    edge_a = first & (1 - cv2.erode(first, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0))
    edge_b = second & (1 - cv2.erode(second, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0))
    interface_a = edge_a & cv2.dilate(second, kernel)
    interface_b = edge_b & cv2.dilate(first, kernel)
    contact = min(_largest_component(interface_a), _largest_component(interface_b))
    overlap = int(np.count_nonzero(first & second))
    fraction = overlap / max(1, min(int(first.sum()), int(second.sum())))
    attached = contact >= MINIMUM_CONTACT_PIXELS and fraction <= MAXIMUM_PART_OVERLAP
    result = {"attached": attached, "contact_pixels": contact,
              "overlap_fraction_of_smaller_part": round(fraction, 6)}
    if not attached and not overlap and first.any() and second.any():
        distance = cv2.distanceTransform(1 - second, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        result["minimum_pixel_distance"] = round(float(distance[first != 0].min()), 3)
    return result


def assess_connectivity(doc):
    """Report geometric evidence, not a claim of independently proven anatomy."""
    import numpy as np

    width, height = doc["width"], doc["height"]
    report = {"version": VERSION, "valid": True, "fish": [], "errors": [], "warnings": [],
              "rules": {"minimum_contact_pixels": MINIMUM_CONTACT_PIXELS,
                        "minimum_parent_support": MINIMUM_PARENT_SUPPORT,
                        "maximum_part_overlap": MAXIMUM_PART_OVERLAP,
                        "optional_tail_attachment": "warning",
                        "gap_filling": False},
              "scope": "Visible mask attachment and whole-fish containment; human review required"}
    whole_crops = []
    for fish in doc["fish"]:
        if fish.get("rejected"):
            continue
        parts = [p for p in doc["parts"] if not p.get("rejected") and p.get("fish_id") == fish["id"]]
        entry = {"fish_id": fish["id"], "anchor": "whole_fish_mask" if fish.get("segmentation") else "Model 1 / human whole-fish box",
                 "status": "Incomplete", "parts": [], "pairs": [], "errors": [], "warnings": []}
        report["fish"].append(entry)

        def issue(row, code, message):
            error = {"annotation_id": row["id"], "fish_id": fish["id"], "code": code,
                     "message": row["id"] + ": " + message}
            entry["errors"].append(error)
            report["errors"].append(error)

        def warning(row, code, message):
            value = {"annotation_id": row["id"], "fish_id": fish["id"], "code": code,
                     "message": row["id"] + ": " + message}
            entry["warnings"].append(value)
            report["warnings"].append(value)

        if len(parts) > 3 or len({p.get("part") for p in parts}) < len(parts):
            issue(fish, "duplicate_regions", "Resolve duplicate anatomical regions before checking attachment")
            entry["status"] = "Needs Review"
            continue
        geometries = {}
        for row in [fish, *parts]:
            seg = row.get("segmentation")
            if not seg:
                if row is not fish:
                    issue(row, "mask_required", "An anatomical mask is required to check attachment")
                continue
            try:
                validate_segmentation(seg, width, height)
                geometries[row["id"]] = seg
            except (ValueError, TypeError, KeyError) as exc:
                issue(row, "invalid_mask", str(exc))
        bounds = [fish["bbox"], *[mask_bbox(s) for s in geometries.values()]]
        x1 = max(0, floor(min(b[0] for b in bounds)) - 1)
        y1 = max(0, floor(min(b[1] for b in bounds)) - 1)
        x2 = min(width, ceil(max(b[2] for b in bounds)) + 2)
        y2 = min(height, ceil(max(b[3] for b in bounds)) + 2)
        shape = (max(1, y2-y1), max(1, x2-x1))
        masks = {}
        for row in [fish, *parts]:
            seg = geometries.get(row["id"])
            if seg is None:
                continue
            mask = raster_mask(seg, shape, (x1, y1))
            masks[row["id"]] = mask
            components = component_count(mask)
            if components != 1:
                warning(row, "disconnected_mask", "Mask has disconnected pieces; review the visible boundary")
            if seg.get("holes"):
                outer = raster_mask({"polygons": seg["polygons"]}, shape, (x1, y1))
                holes = raster_mask({"polygons": seg["holes"]}, shape, (x1, y1))
                if np.any(holes & (1-outer)):
                    issue(row, "hole_outside_mask", "Mask holes extend outside the visible region")
        parent = masks.get(fish["id"])
        if parent is not None:
            whole_crops.append((fish,entry,x1,y1,parent))
        if parent is None:
            parent = np.zeros(shape, np.uint8)
            a,b,c,d = fish["bbox"]
            parent[max(0,ceil(b)-y1):min(shape[0],floor(d)-y1+1),
                   max(0,ceil(a)-x1):min(shape[1],floor(c)-x1+1)] = 1
        by_region = {}
        for part in parts:
            mask = masks.get(part["id"])
            if mask is None:
                continue
            support = int((mask & parent).sum()) / max(1, int(mask.sum()))
            entry["parts"].append({"annotation_id": part["id"], "region": part["part"],
                                   "parent_support": round(support, 6)})
            if support < MINIMUM_PARENT_SUPPORT:
                warning(part, "outside_whole_fish", "Part mask extends beyond its whole-fish anchor; review its boundary or owner")
            by_region[part["part"]] = part
        for region in ("Head", "Tail"):
            part, body = by_region.get(region), by_region.get("Body")
            if not part or not body:
                continue
            result = mask_contact(masks[part["id"]], masks[body["id"]])
            entry["pairs"].append({"regions": [region, "Body"], "annotation_ids": [part["id"], body["id"]], **result})
            if result["overlap_fraction_of_smaller_part"] > MAXIMUM_PART_OVERLAP:
                warning(part, "excessive_part_overlap", region + " and Body masks overlap; review their anatomical boundaries")
            elif not result["attached"]:
                if region == "Tail":
                    warning(part, "optional_tail_detached_from_body",
                            "Optional Tail mask is not attached to the Body mask; verification may continue")
                else:
                    warning(part, "detached_from_body", region + " mask is not attached to the Body mask; review the anatomical boundary")
        if "Tail" in by_region and "Body" not in by_region:
            warning(by_region["Tail"], "optional_tail_without_body",
                    "Optional Tail attachment cannot be confirmed without a visible Body mask")
        entry["status"] = ("Needs Review" if entry["errors"] else "Review geometry"
                           if entry["warnings"] else "Connected"
                           if {"Head", "Body"} <= by_region.keys() else "Incomplete")
    # Recompute conflicts from current masks; an old inference warning must not
    # prevent a reviewer from correcting boundaries and verifying a new draft.
    for index,(first,entry_a,ax,ay,a) in enumerate(whole_crops):
        for second,entry_b,bx,by,b in whole_crops[index+1:]:
            left,top = max(ax,bx),max(ay,by)
            right,bottom = min(ax+a.shape[1],bx+b.shape[1]),min(ay+a.shape[0],by+b.shape[0])
            if right<=left or bottom<=top:
                continue
            overlap = int((a[top-ay:bottom-ay,left-ax:right-ax]&b[top-by:bottom-by,left-bx:right-bx]).sum())
            if overlap/max(1,min(int(a.sum()),int(b.sum()))) <= .20:
                continue
            for row,entry in ((first,entry_a),(second,entry_b)):
                value = {"annotation_id":row["id"],"fish_id":row["id"],"code":"overlapping_whole_fish_masks",
                         "message":row["id"]+": Whole-fish masks overlap; review their boundaries and ownership"}
                entry["warnings"].append(value);report["warnings"].append(value)
    report["valid"] = not report["errors"]
    return report


def apply_connectivity(doc):
    """Keep proposed owners visible, but withhold automatic acceptance of bad anatomy."""
    report = assess_connectivity(doc)
    doc["connectivity"] = report
    for entry in report["fish"]:
        fish = next(f for f in doc["fish"] if f["id"] == entry["fish_id"])
        fish["anatomical_status"] = entry["status"]
        if entry["errors"] or entry["warnings"]:
            fish["status"] = "Needs Review"
            for part in doc["parts"]:
                if not part.get("rejected") and part.get("fish_id") == fish["id"]:
                    part.update(status="Needs Review", association_status="ANATOMY_REVIEW")
    return report
