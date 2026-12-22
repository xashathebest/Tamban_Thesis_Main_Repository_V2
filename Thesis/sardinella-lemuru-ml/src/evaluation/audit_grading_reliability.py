"""Verify a full research export, replay recorded decisions and stress its owned samples."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from src.evaluation.replay_grade_resolution import expand, replay
from src.inference.grading_engine import load_grading_config
from src.inference.owned_color_profile import measure_owned_color
from src.inference.supporting_feature_fusion import (
    load_supporting_fusion_config, NORMALIZED_IMPLEMENTATION_SHA256, POLYGON_IMPLEMENTATION_SHA256, POLYGON_SOURCE)
from src.inference.whole_fish_measurements import measure_whole_fish


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf8")


def variants(frame):
    yield "original", frame
    yield "gain_075", np.rint(frame * .75).astype(np.uint8)
    yield "blur_sigma_2", cv2.GaussianBlur(frame, (0, 0), 2.)
    yield "jpeg_60", cv2.imdecode(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 60])[1], 1)
    yield "half_resolution", cv2.resize(frame, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)


def pixel_test(frame, mask, meta):
    """Perturb image quality while holding instance ownership fixed."""
    if frame.shape[:2] != mask.shape or not mask.any():
        raise ValueError("Missing or misregistered owned sample")
    x, y, w, h = cv2.boundingRect(mask.view(np.uint8))
    bounds = np.s_[max(0,y-8):y+h+8, max(0,x-8):x+w+8]
    image, owned = frame[bounds], mask[bounds]
    results = {}
    for name, pixels in variants(image):
        sample = owned if pixels.shape == image.shape else cv2.resize(
            owned.view(np.uint8), pixels.shape[1::-1], interpolation=cv2.INTER_NEAREST).astype(bool)
        profile = measure_owned_color(pixels, sample, meta)
        diffuse = profile.get("diffuse_interior") or {}
        whole = measure_whole_fish(pixels, sample, meta)
        normalized = whole["calibration_features"]
        texture = normalized["texture"]["raw_measurements"]
        size = normalized["size"]
        results[name] = dict(yellow=diffuse.get("yellow_fraction"), brightness=diffuse.get("brightness_median"),
            relative_brightness=diffuse.get("relative_brightness_median"), shine=profile.get("specular_ratio_proxy"),
            width_length=size["raw_measurements"].get("anatomical_width_to_length_ratio") if size["measurement_reliable"] else None,
            native_lines=whole["features"]["crack"]["raw_measurements"].get("candidate_count"),
            canonical_edges=texture.get("normalized_edge_density_proxy"),
            canonical_contrast=texture.get("normalized_glcm_contrast"))
    return results


def summarize(samples):
    original = [s["original"] for s in samples]
    def correlation(a, b):
        pairs = [(r[a], r[b]) for r in original if r[a] is not None and r[b] is not None]
        values = np.asarray(pairs)
        return dict(n=len(pairs), pearson=float(np.corrcoef(values.T)[0,1])
                    if len(pairs) > 2 and np.std(values, axis=0).min() > 0 else None)
    drift = {}
    for name in samples[0]:
        if name == "original":
            continue
        drift[name] = {}
        for metric in original[0]:
            delta = [abs(s[name][metric] - s["original"][metric]) for s in samples
                     if None not in (s[name][metric], s["original"][metric])]
            drift[name][metric] = dict(n=len(delta), median_absolute_change=float(np.median(delta)) if delta else None,
                                       maximum_absolute_change=max(delta, default=None))
    return dict(absolute_changes=drift, within_image_correlations={
        a+"_"+b:correlation(a,b) for a,b in (("brightness","shine"),("brightness","yellow"),
                                            ("shine","yellow"),("canonical_edges","native_lines"))})


def deployment_references(records):
    """Separate candidate ranges by actual pixel producer and declared split. Never promote a fit."""
    groups = defaultdict(list)
    for r in records:
        if r.get("verification_status") != "verified" or r.get("label_scope") != "annotator_verified_whole_fish_grade":
            continue
        if r["source_split"] not in {"train","learning_train","valid","validation"}:
            continue
        for family, c in r["deployment_features"].items():
            if not c["measurement_reliable"]:
                continue
            key = (family,c["measurement_method"],c["measurement_scope"],c["body_region_source"],r["source_split"])
            groups[key].append((r,c["raw_measurements"]))
    output = []
    for (family,method,scope,source,split), rows in groups.items():
        stats = {}
        for grade in sorted({r["grade"] for r,_ in rows}):
            items = [m for r,m in rows if r["grade"] == grade]
            metrics = {}
            for k in sorted(set().union(*(m.keys() for m in items))):
                values = [m[k] for m in items if type(m.get(k)) in (float,int) and np.isfinite(m[k])]
                if values:
                    metrics[k] = dict(n=len(values), median=float(np.median(values)), min=min(values), max=max(values))
            stats[grade] = dict(n=len(items), metrics=metrics)
        output.append(dict(family=family, measurement_method=method, scope=scope, body_region_source=source,
                           polygon_implementation=POLYGON_IMPLEMENTATION_SHA256 if source==POLYGON_SOURCE else None,
                           split=split, groups=len({r["capture_group"] for r,_ in rows}), by_grade=stats, enabled=False))
    return output


def infer(frame):
    """Run the configured photo route offline. No camera, training or database submission."""
    from src.api import app
    from src.api.image_analysis import complete_inspection_payload
    from src.api.export import inspection_row
    if app.model.model is None and not app.model.load():
        raise RuntimeError(app.model.error)
    payload = app.image_analyzer.analyze(frame, segmentation_backend="mobilesam_experimental", analysis_profile="full")
    result = complete_inspection_payload(payload, frame_shape=frame.shape)
    records = []
    for event in result["fish"]:
        a = event["analysis"]
        v = a["final_verdict"]
        grade = v["grade"]
        projections = dict(event=event["quality"], export=inspection_row(event)["original_ai_grade"],
                           analysis=a["final_grade"], trace=a["grade_trace"]["final_classification"])
        for stage in ("feature_fusion","supporting_feature_fusion","inspection_evidence","decision_audit"):
            if a.get(stage):
                projections[stage] = a[stage]["final_grade"]
        if set(projections.values()) != {grade}:
            raise ValueError(projections)
        mixture = a.get("supporting_feature_fusion") or {}
        components = mixture.get("components") or {}
        measurements = {name: {key: c.get(key) for key in (
            "measurement_method", "measurement_scope", "body_region_source", "measurement_reliable",
            "measurement_reliability", "scoring_basis", "calibration_exclusion_reason",
            "used_in_final_decision", "applied_weight", "decision_rule")}
            for name, c in components.items() if name != "model2"}
        records.append(dict(id=event["id"], bbox=event["bbox"], verdict=v, regions=a.get("observed_regions"),
                            original_grade=mixture.get("original_grade"), gate=mixture.get("reason"),
                            measurements=measurements, crack=(components.get("crack") or {}).get("crack_hypothesis"),
                            projections=projections, trace=a.get("traceability")))
    if Counter(r["verdict"]["grade"] for r in records) != Counter(result["quality_counters"]):
        raise ValueError("Grade count mismatch")
    return dict(counts=result["quality_counters"], records=records)


def audit(path, out, fit, run_inference=False):
    out.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1)
    policy = load_grading_config().to_policy()
    config = load_supporting_fusion_config()
    with ZipFile(path) as z:
        def load(key):
            return json.loads(z.read(key))
        def decode(key):
            data = cv2.imdecode(np.frombuffer(z.read(key), np.uint8), cv2.IMREAD_UNCHANGED)
            if data is None:
                raise ValueError(key)
            return data
        artifacts = load("artifact_manifest.json")["artifacts"]
        checks = {row["path"]:row["sha256"] for row in artifacts if row.get("sha256")}
        if len(z.namelist()) != len(checks)+1 or set(z.namelist()) != set(checks)|{"artifact_manifest.json"}:
            raise ValueError("Archive inventory mismatch")
        for name, digest in checks.items():
            if sha256(z.read(name)).hexdigest() != digest:
                raise ValueError("Bad digest for "+name)
        truth = list(csv.DictReader(io.StringIO(z.read("summary/ground_truth_index.csv").decode("utf-8-sig"))))
        frames = {}
        for name in checks:
            if name.startswith("images/decoded/"):
                frame = decode(name)
                frames[sha256(frame.tobytes()).hexdigest()] = frame
        calibration = load("calibration/snapshots/configs__supporting_feature_calibration.json")["features"]
        refs = {k:dict(method=v["measurement_method"], failures=v.get("validation_failure_reasons"),
                    metrics=v["validation_metrics"], implementation_matches=v.get("measurement_implementation_sha256")==NORMALIZED_IMPLEMENTATION_SHA256)
                for k,v in calibration.items()}
        decisions, pixels, exclusions, coverage = [], {}, defaultdict(Counter), Counter()
        for key in checks:
            if not key.endswith("/recorded_ai_event.json"):
                continue
            event = expand(z,load(key))
            a = event["analysis"]
            record = replay(event,config,policy)
            fusion = a["supporting_feature_fusion"]
            association = a["quality_inference"]["association"]
            proposals = [row for row in association.get("parts", []) if (row.get("part") or {}).get("region") == "Head"]
            candidates = [c for row in proposals for c in row.get("candidates", []) if c.get("track_id") == a["fish_id"]]
            record["head"] = dict(state=a["anatomical_verification"]["parts"]["Head"]["state"],
                integrity=a.get("head_integrity",{}).get("classification"), scene_proposals=len(proposals),
                eligible_for_parent=sum(bool(c.get("eligible")) for c in candidates),
                failed=Counter(check for c in candidates for check in c.get("failed_checks",[])),
                crop_recovery=(association.get("crop_recovery") or {}).get("status"))
            record.update(original_reason=a["verdict_reason_code"], regions=a.get("observed_regions"),
                          original_gate=fusion["reason"], original_grade=fusion["original_grade"],
                          association=a["quality_inference"]["association"].get("status"),
                          crack=fusion["components"]["crack"].get("crack_hypothesis"))
            decisions.append(record)
            for k,c in fusion["components"].items():
                if k != "model2":
                    exclusions[k][c.get("calibration_exclusion_reason") or "eligible"] += 1
                    coverage[k+"_used"] += int(bool(c.get("used_in_final_decision")))
            meta = a["whole_fish_feature_measurements"]["mask_metadata"]
            identifier = key.split("/")[1]
            record["sample_id"] = identifier
            sample = f"masks/{identifier}/exclusive_feature_sample.png"
            if sample in checks and meta.get("feature_pixels_reliable"):
                mask = decode(sample)>0
                if meta["parent_track_id"] != a["fish_id"] or mask.sum() != a["whole_fish_feature_measurements"]["sample_pixel_count"]:
                    raise ValueError("Sample ownership or count mismatch")
                pixels[identifier] = pixel_test(frames[meta["frame_pixels_sha256"]],mask,meta)
    if run_inference:
        save(out/"fresh_inference.json", {digest:infer(frame) for digest,frame in frames.items()})
    records = json.loads((fit/"learning_reference_records.json").read_text(encoding="utf8"))
    for filename in ("learning_collection_audit.json", "whole_fish_calibration_report.json",
                     "whole_fish_calibration_proposal.json"):
        data = json.loads((fit/filename).read_text(encoding="utf8"))
        if filename.endswith("proposal.json"):
            for entry in data["features"].values():
                entry["review_provenance"]["validation_report"] = "whole_fish_calibration_report.json"
        save(out/filename, data)
    save(out/"deployment_ranges.json",deployment_references(records))
    save(out/"pixel_stress.json",dict(summary=summarize(list(pixels.values())), samples=pixels))
    save(out/"audit.json",dict(archive_sha256=sha256(path.read_bytes()).hexdigest(), verified_files=len(checks),
         decoded_frames=len(frames), ground_truth=Counter(r["verification_status"] or r["unavailable_reason"] for r in truth),
         calibration=refs, excluded=exclusions, used=coverage, decisions=decisions,
         learning=json.loads((fit/"review_comparison.json").read_text(encoding="utf8"))))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("archive","output","fit"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--infer", action="store_true")
    args=parser.parse_args()
    audit(args.archive,args.output,args.fit,args.infer)
