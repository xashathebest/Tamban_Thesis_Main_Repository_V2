"""Compare immutable AI proposals with explicit human-verified documents."""
from __future__ import annotations

from collections import Counter
from statistics import mean

from src.api.dataset_annotation_store import validate

SCENARIOS = {"individual", "multiple", "crowded", "overlapping", "difficult anatomy"}


def iou(a, b):
    intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - intersection
    return intersection / union if union > 0 else 0


def match(proposed, reference, threshold=0.5):
    """Confidence-ordered one-to-one localization; classes scored separately."""
    used, pairs = set(), []
    for p in sorted(proposed, key=lambda r: r.get("confidence") or 0, reverse=True):
        candidates = [(iou(p["bbox"], r["bbox"]), i) for i, r in enumerate(reference) if i not in used]
        if not candidates:
            continue
        overlap, index = max(candidates)
        if overlap >= threshold:
            used.add(index)
            pairs.append((p, reference[index], overlap))
    return pairs


def ratio(n, d):
    return n/d if d else None


def evaluate_documents(documents):
    totals = Counter()
    scenes = Counter()
    fish_ious, part_ious, timings, memory = [], [], [], []
    excluded, references = [], []
    for doc in documents:
        if doc["status"] != "Human Verified" or validate(doc, trusted=True) or not doc.get("ai_original"):
            excluded.append(doc["id"])
            continue
        references.append(doc["id"])
        scenes[doc.get("scenario", "unclassified")] += 1
        ai = doc["ai_original"]
        pf, pp = ai["fish"], ai["parts"]
        rf = [r for r in doc["fish"] if not r.get("rejected")]
        rp = [r for r in doc["parts"] if not r.get("rejected")]
        fm, pm = match(pf, rf), match(pp, rp)
        owner_map = {p["id"]: r["id"] for p, r, _ in fm}
        totals.update(fish_tp=len(fm), fish_fp=len(pf)-len(fm), fish_fn=len(rf)-len(fm),
                      parts_tp=len(pm), parts_fp=len(pp)-len(pm), parts_fn=len(rp)-len(pm))
        fish_ious.extend(s for _, _, s in fm)
        part_ious.extend(s for _, _, s in pm)
        for p, r, _ in pm:
            totals["anatomy_correct"] += p["part"] == r["part"]
            totals["grade_correct"] += p["grade"] == r["grade"]
            totals["association_correct"] += (p.get("association_status") == "ASSIGNED"
                and owner_map.get(p.get("fish_id")) == r.get("fish_id"))
            totals["association_evaluated"] += 1
        for p, r, _ in fm:
            for part in ("Head", "Body"):
                predicted_present = any(a["part"] == part and a.get("fish_id") == p["id"]
                                        and a.get("association_status") == "ASSIGNED" for a in pp)
                reference_present = any(a["part"] == part and a.get("fish_id") == r["id"] for a in rp)
                totals[part + "_false_missing_warnings"] += (not predicted_present and reference_present)
                totals[part + "_verified_present"] += reference_present
                totals[part + "_correct_absence_warnings"] += (not predicted_present and not reference_present)
                totals[part + "_verified_absent"] += not reference_present
        original_rows = {r["id"]: r for r in [*pf, *pp]}
        edited = False
        current_rows = [*doc["fish"], *doc["parts"]]
        for r in current_rows:
            before = original_rows.get(r["id"])
            if not before or r.get("rejected") or any(r.get(k) != before.get(k) for k in
                        ("bbox", "part", "grade", "fish_id", "missing")):
                edited = True
        totals["images_corrected"] += edited
        t = doc.get("provenance", {}).get("elapsed_seconds")
        if t is not None:
            timings.append(t)
        memory.append(doc.get("provenance", {}).get("gpu_peak_allocated_mib", 0))
    n = len(references)
    ready = n == 50 and SCENARIOS.issubset(scenes)
    return {
        "reference_images": n, "reference_image_ids": references, "excluded_image_ids": excluded,
        "scenario_counts": dict(scenes), "representative_50_reference_set_ready": ready,
        "full_dataset_enabled": False, "matching_iou": 0.5,
        "whole_fish_precision": ratio(totals["fish_tp"], totals["fish_tp"]+totals["fish_fp"]),
        "whole_fish_recall": ratio(totals["fish_tp"], totals["fish_tp"]+totals["fish_fn"]),
        "part_localization_precision": ratio(totals["parts_tp"], totals["parts_tp"]+totals["parts_fp"]),
        "part_localization_recall": ratio(totals["parts_tp"], totals["parts_tp"]+totals["parts_fn"]),
        "anatomical_accuracy_on_localized_parts": ratio(totals["anatomy_correct"], totals["parts_tp"]),
        "grade_accuracy_on_localized_parts": ratio(totals["grade_correct"], totals["parts_tp"]),
        "association_accuracy_on_localized_parts": ratio(totals["association_correct"], totals["association_evaluated"]),
        "whole_fish_mean_matched_iou": mean(fish_ious) if fish_ious else None,
        "part_mean_matched_iou": mean(part_ious) if part_ious else None,
        "images_requiring_correction_fraction": ratio(totals["images_corrected"], n),
        "processing_seconds_mean_including_load": mean(timings) if timings else None,
        "max_annotation_gpu_allocated_mib": max(memory) if memory else None,
        "counts": dict(totals), "incorrect_tail_required_warnings": 0,
        "limitations": ["Human review is the reference; independently audit reviewed labels before deployment.",
            "Localized part accuracy excludes missed/unmatched parts; localization recall reports those misses.",
            "Missing-part warning counts cover matched fish; unmatched fish are in fish_fn/fish_fp.",
            "Tail absence is never a required-part warning. Masks have no verified segmentation reference.",
            "No accuracy claim or automatic deployment approval is implied by this report."],
    }
