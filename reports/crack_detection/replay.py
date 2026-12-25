"""Replay the existing GPU benchmark against the original, fixed schedules."""
from collections import Counter
from pathlib import Path
import json
import os
import runpy
import sys

here = Path(__file__).resolve().parent
prior = here.parent / "tamban_batch_profile"
sys.path[:0] = [str(Path.cwd()), str(prior)]
os.environ["FISH_EXPERIMENTAL_BATCH_OPTIONS"] = ""
from src.inference import crack_screen

counts = Counter()
openings = Counter()
original = crack_screen.screen_native_surface
original_openings = crack_screen.attach_live_openings


def record_openings(damage, frame, parts, bounds, track_id, frame_id):
    original_openings(damage, frame, parts, bounds, track_id, frame_id)
    assessment = damage.get("body_openings") or {}
    openings[assessment.get("status", "missing_eligible_source")] += 1
    if assessment:
        from src.inference.inspection_runtime import decode_runs
        owner = decode_runs(damage["brightness"]["owned_mask"])
        spots = decode_runs(assessment["binary_mask"])
        assert not (spots & ~owner).any() and assessment["used_for_grading"] is False


def record(analysis, frame, mask, track_id, frame_id):
    original(analysis, frame, mask, track_id, frame_id)
    group = analysis["whole_fish_feature_measurements"]
    rows = (group.get("surface_evidence") or {}).get("locations") or []
    for row in rows:
        proof = row["crack_structure"]
        assert proof["parent_track_id"] == track_id and proof["frame_id"] == frame_id
        counts[proof["reason"]] += 1


crack_screen.screen_native_surface = record
crack_screen.attach_live_openings = record_openings
sys.argv = ["benchmark.py", "inspection", "--options", "none", "--output", str(here),
            "--modes", "fixed", "single", "dense"]
runpy.run_path(str(prior / "benchmark.py"), run_name="__main__")
from summarize import compare
before = json.loads((prior / "a1.json").read_text())
before["runs"] = [r for r in before["runs"] if r["mode"] != "paced"]
after = json.loads((here / "inspection.json").read_text())
assert counts, "No native candidates observed"
assert openings["review_required"] and openings["not_detected"], "Missing live Body review coverage"
result = dict(differences=compare(before, after), native_candidates_including_warmups=counts,
              live_body_reviews_including_warmups=openings)
(here / "replay_summary.json").write_text(json.dumps(result, indent=2))
print(result)
