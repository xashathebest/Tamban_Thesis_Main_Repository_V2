"""Check dark-opening review on fixed body textures and compare grading inputs."""
import json
import subprocess
import sys
import types
from pathlib import Path

import cv2
import numpy as np

from validate import bodies, revision
from src.features.masked_damage import analyze_masked_damage
from src.inference.inspection_runtime import decode_runs

original = types.ModuleType("previous_masked_damage")
sys.modules[original.__name__] = original
code = subprocess.check_output(["git","show",f"{revision}:./src/features/masked_damage.py"])
exec(compile(code,"previous_masked_damage","exec"),original.__dict__)


def scenes(image, owned):
    # Offset the target from a deep interior point along a short axis of the
    # available patch. Only test positions fully covered by annotated Body.
    dist = cv2.distanceTransform(np.pad(owned.astype(np.uint8),1),cv2.DIST_L2,5)[1:-1,1:-1]
    _, radius, _, (cx,cy) = cv2.minMaxLoc(dist)
    y,x = np.indices(owned.shape)
    q = ((x-cx)/(.44*radius))**2 + ((y-cy-.52*radius)/(.21*radius))**2
    target = q <= 1
    assert owned[target].all()
    patch = image.copy()
    patch[target] = (patch[target]*.12).astype(np.uint8)
    shadow = np.rint(image*(1-.87*np.exp(-.5*q))[...,None]).astype(np.uint8)
    return target, {"original":image, "dark_patch":patch, "soft_shadow":shadow}


def run():
    cv2.setNumThreads(1)
    cases = []
    keys = ("accepted_candidate_count","dark_damage_coverage_percent","assessment_reliable",
            "measurement_reliability","positive_evidence_reliable","damage_area_px")
    for image_id, image, mask, _, _ in bodies():
        target, inputs = scenes(image, mask)
        for kind, sample in inputs.items():
            before = original.analyze_masked_damage(sample, mask, body_mask=mask)
            after = analyze_masked_damage(sample, mask, body_mask=mask)
            assert np.array_equal(before["overlay_mask"],after["overlay_mask"])
            assert all(before[k] == after[k] for k in keys)
            openings = after["body_openings"]
            spots = decode_runs(openings["binary_mask"])
            assert not (spots & ~mask).any()
            assert not openings["damage_cause_verified"] and not openings["used_for_grading"]
            def overlap(pixels):
                return round(float(np.mean(pixels[target] > 0)),4)
            cases.append(dict(id=image_id,kind=kind,patch_coverage=overlap(spots),
                              old_line_coverage=overlap(decode_runs(before["linear_crack_mask"])),
                              new_line_coverage=overlap(decode_runs(after["linear_crack_mask"])),
                              marked_elsewhere=int((spots & ~target).sum()),status=openings["status"]))
    summary = {}
    for kind in ("original","dark_patch","soft_shadow"):
        rows = [c for c in cases if c["kind"] == kind]
        summary[kind] = dict(cases=len(rows), over_half=sum(c["patch_coverage"]>=.5 for c in rows),
                             any_patch=sum(c["status"]=="review_required" for c in rows),
                             old_line_over_half=sum(c["old_line_coverage"]>=.5 for c in rows),
                             median_coverage=float(np.median([c["patch_coverage"] for c in rows])))
    print(summary)
    Path(__file__).with_suffix(".json").write_text(json.dumps(
        dict(baseline=revision,unchanged_grading_inputs=len(cases),summary=summary,cases=cases),indent=2))


if __name__ == "__main__":
    run()
