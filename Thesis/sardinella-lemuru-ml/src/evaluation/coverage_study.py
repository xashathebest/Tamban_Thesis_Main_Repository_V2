"""Offline matched policy study. Never write a runtime configuration or select on test."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from zipfile import ZipFile

from src.evaluation.build_whole_fish_calibration import feature_rows, split_records
from src.evaluation.collect_whole_fish_references import deployment_observation, write_json
from src.inference.grading_engine import load_grading_config
from src.inference.grading_policy import (GRADE_NAMES, UNGRADED, FishGradingInput,
    grade_fish, recoverable_score_hold)
from src.inference.supporting_feature_fusion import load_supporting_fusion_config
from src.inference.whole_fish_normalization import CALIBRATION_METRICS

REGIONS = ("Body", "Head", "Tail")
PROFILES = {"50/25/25": (.50, .25, .25), "60/25/15": (.60, .25, .15),
            "70/20/10": (.70, .20, .10), "adaptive": None}
# Exploratory sensitivity grid only. Never passed to a deployed engine.
FLOORS = (.50, .49, .475, .45)
MIN_GAP = .15
PHYSICAL = {"confirmed_physical_head_absence", "validated_severe_damage"}


def metrics(predictions, truth=None):
    count = len(predictions)
    graded = count - predictions.count(UNGRADED)
    result = dict(n=count, automatic=graded, coverage=graded/count if count else None,
                  ungraded=count-graded, ungraded_rate=(count-graded)/count if count else None,
                  predictions=dict(Counter(predictions)), correct=None, accuracy_graded=None,
                  correct_per_fish=None, incorrect_acceptance=None, incorrect_rejection=None,
                  false_accept_rate=None, false_reject_rate=None)
    if truth is None:
        return result
    if any(g not in GRADE_NAMES for g in truth):
        raise ValueError("Invalid whole-fish reference grade")
    pairs = list(zip(predictions, truth, strict=True))
    correct = sum(p == g for p, g in pairs)
    bad = truth.count("Rejected")
    fa = sum(g == "Rejected" and p in GRADE_NAMES[:3] for p, g in pairs)
    fr = sum(g != "Rejected" and p == "Rejected" for p, g in pairs)
    result.update(correct=correct, accuracy_graded=correct/graded if graded else None,
                  correct_per_fish=correct/count if count else None,
                  rejected_truth=bad, quality_truth=count-bad, incorrect_acceptance=fa,
                  incorrect_rejection=fr, false_accept_rate=fa/bad if bad else None,
                  false_reject_rate=fr/(count-bad) if bad < count else None)
    return result


def replay(row, policy, profile, floor):
    """Change only model scoring. Preserve downstream holds and independent rejection."""
    audit = row["decision_audit"]
    original = row["pre_fusion_grade"]
    published = row["original_ai_grade"]
    result = dict(grade=original, reason="fixed_gate")
    if audit.get("physical_assessment") in PHYSICAL:
        return dict(grade="Rejected", reason="physical_rejection")
    reasons = set(row["pipeline_analysis"].get("reason_codes") or [])
    if (published == UNGRADED and not audit.get("score_only_hold")
            or any(code.startswith("UG_") and code not in {"UG_LOW_GRADE_SUPPORT", "UG_LOW_MARGIN"}
                   for code in reasons)):
        return dict(grade=UNGRADED, reason="withheld")
    parts = {r: v["presence_confidence"] for r, v in audit.get("regions", {}).items()
             if r in REGIONS and v.get("eligible") and v.get("presence_confidence")}
    if not {"Head", "Body"} <= parts.keys():
        return result
    inputs = FishGradingInput(row["region_scores"], parts)
    baseline = grade_fish(inputs, policy)
    if (baseline.final_grade or UNGRADED) != original:
        return dict(grade=original, reason="unreconstructed")
    if not baseline.final_grade and not recoverable_score_hold(baseline, policy):
        return result
    weights = PROFILES[profile]
    if weights is None:
        mass = [policy.weight(r)*parts.get(r, 0.) for r in REGIONS]
        weights = [m/sum(mass) for m in mass]
    candidate = replace(policy, **{r.lower()+"_weight": w for r, w in zip(REGIONS, weights)})
    decision = grade_fish(inputs, candidate)
    applied = .50
    if (floor < .50 and set(decision.observed_regions) == set(REGIONS)
            and recoverable_score_hold(decision, candidate)
            and decision.top_grade in GRADE_NAMES[:3] and (decision.grade_margin or 0) >= MIN_GAP):
        applied = floor
        decision = grade_fish(inputs, replace(candidate, final_verdict_threshold=floor))
    return dict(grade=decision.final_grade or UNGRADED, reason="scored",
                weights=decision.effective_weights, support=decision.top_support,
                margin=decision.grade_margin, threshold=applied, winner=decision.top_grade)


def compare(rows, policy, *, labelled):
    if (policy.final_verdict_threshold != .5 or policy.grading_mode != "tail_optional_v1"
            or tuple(policy.weight(r) for r in REGIONS) != PROFILES["50/25/25"]):
        raise ValueError("Study requires the declared baseline policy")
    labels = [r["grade"] for r in rows] if labelled else None
    published = [r["original_ai_grade"] for r in rows]
    result = dict(published=metrics(published, labels),
                  before_fusion=metrics([r["pre_fusion_grade"] for r in rows], labels),
                  score_only_holds=sum(bool(r["decision_audit"].get("score_only_hold")) for r in rows),
                  profiles={})
    for profile in PROFILES:
        for floor in FLOORS:
            decisions = [replay(r, policy, profile, floor) for r in rows]
            grades = [d["grade"] for d in decisions]
            # Separate additive fallback experiment. It cannot replace a committed
            # grade, create a new rejection or undo a physical rejection.
            fallback = [g if p == UNGRADED and g in GRADE_NAMES[:3] and d["reason"] == "scored" else p
                        for p, g, d in zip(published, grades, decisions)]
            result["profiles"][f"{profile} @ {floor:g}"] = dict(
                model=metrics(grades, labels), fallback=metrics(fallback, labels),
                replay_counts=dict(Counter(d["reason"] for d in decisions)),
                changed=[dict(index=i, before=p, after=f, **d)
                         for i, (p, f, d) in enumerate(zip(published, fallback, decisions), 1) if p != f])
    return result


def archive_rows(path):
    from src.evaluation.replay_grade_resolution import expand
    with ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if name.endswith("/recorded_ai_event.json"):
                a = expand(archive, json.loads(archive.read(name)))["analysis"]
                yield dict(deployment_observation(dict(analysis=a, quality=a["final_grade"], bbox=[])),
                           fish_id=a["fish_id"])


def study(rows, archive=None):
    policy = load_grading_config().to_policy()
    cohorts, excluded = split_records(rows)
    report = dict(policy=policy.to_dict(), high_margin_minimum=MIN_GAP, excluded=excluded,
                  activated=False, held_out_test_used=False, cohorts={}, features={})
    checkpoints = {r.get("model2_checkpoint_sha256") for role in ("reference", "validation") for r in cohorts[role]}
    if len(checkpoints) > 1 or None in checkpoints:
        raise ValueError("Use a single identified deployment checkpoint for each study")
    report["model2_checkpoint_sha256"] = next(iter(checkpoints), None)
    for role in ("reference", "validation"):
        subset = cohorts[role]
        for r in subset:
            if not (r.get("reviewer") and r.get("annotation_reference") and r.get("annotation_verified") is True
                    and r.get("verification_status") == "verified" and r.get("source_kind") in
                    {"verified_learning_review", "blind_whole_fish_review"}):
                raise ValueError("Missing independent human review provenance")
            if role == "validation" and not (r.get("source_kind") == "blind_whole_fish_review"
                    and r.get("physical_specimen_id") and r.get("training_exposure") == "unseen"
                    and r.get("packet_sha256")):
                raise ValueError("Validation requires unseen, source-bound blind reviews")
        report["cohorts"][role] = dict(groups=len({r["capture_group"] for r in subset}),
            classes=dict(Counter(r["grade"] for r in subset)), **compare(subset, policy, labelled=True))
    for name, calibration in load_supporting_fusion_config().calibrations.items():
        entry = dict(active=bool(calibration["enabled"] and calibration["calibration_validated"]),
                     failures=calibration.get("validation_failure_reasons", []),
                     metrics=CALIBRATION_METRICS[name])
        for role in ("reference", "validation"):
            eligible = feature_rows(cohorts[role], name)
            entry[role] = dict(usable=len(eligible), groups=len({r["capture_group"] for r in eligible}),
                               classes=dict(Counter(r["grade"] for r in eligible)))
        report["features"][name] = entry
    validation = report["cohorts"]["validation"]
    report["promotion_blockers"] = []
    if set(validation["classes"]) != set(GRADE_NAMES):
        report["promotion_blockers"].append("missing_independent_validation_grades")
    if not validation["score_only_holds"]:
        report["promotion_blockers"].append("no_validation_score_holds_to_resolve")
    if not any(f["active"] for f in report["features"].values()):
        report["promotion_blockers"].append("no_approved_feature_calibrations")
    if archive:
        cases = sorted(archive_rows(archive), key=lambda r: r["fish_id"])
        report["unlabelled"] = dict(archive=archive.name, fish_order=[r["fish_id"] for r in cases],
                                    **compare(cases, policy, labelled=False))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    records = [r for path in args.records for r in json.loads(path.read_text(encoding="utf-8"))]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, study(records, args.archive))
