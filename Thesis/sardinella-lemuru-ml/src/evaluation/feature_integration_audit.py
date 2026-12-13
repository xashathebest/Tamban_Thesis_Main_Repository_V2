"""Export reproducible per-fish feature evidence without running any models.

Accepts a saved Analyze Media response or the regression runner's model/scenario
JSON. Comparison is only against matching model/scenario records, never against
a different source image inferred from its displayed fish number.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def runs(document):
    if isinstance(document.get("models"), list):
        for model in document["models"]:
            for scenario in model["scenarios"]:
                for run in scenario["runs"]:
                    if not run.get("debug"):
                        yield model["model_id"], scenario["scenario"], run["result"]
    else:
        yield document.get("model2_id", "active_model"), document.get("source_metadata", {}).get("source_name", "saved_response"), document


def signature(result):
    return [{"id": f.get("id", f.get("track_id")), "bbox": f.get("bbox"), "quality": f.get("quality"),
        "confidence": f.get("quality_confidence"), "weighted_scores": f.get("analysis", {}).get("weighted_scores"),
        "effective_weights": f.get("analysis", {}).get("effective_weights"),
        "head_integrity": f.get("analysis", {}).get("head_integrity", {}).get("classification")}
        for f in result.get("fish", [])]


def audit(document, baseline=None):
    previous = {(model, scenario): result for model, scenario, result in runs(baseline)} if baseline else {}
    rows, comparisons = [], []
    for model, scenario, result in runs(document):
        if (model, scenario) in previous:
            comparisons.append({"model": model, "scenario": scenario,
                "original_grades_scores_weights_and_head_integrity_unchanged": signature(result) == signature(previous[model, scenario])})
        for fish in result.get("fish", []):
            analysis = fish.get("analysis") or {}
            geometry = analysis.get("fish_geometry") or {}
            measurements = geometry if geometry.get("measurement_validated") is True else geometry.get("candidate_measurements", {})
            color = analysis.get("color", {}).get("Whole Fish", {})
            damage = analysis.get("surface_damage") or {}
            fusion = analysis.get("feature_fusion") or {}
            rows.append({"Model": model, "Scene": scenario, "Fish ID": fish.get("id", fish.get("track_id")),
                "Original AI Grade": fish.get("quality"), "Color Status": color.get("status", "unavailable"),
                "Fish-only Color Pixels": color.get("foreground_only") is True,
                "Color Scope": color.get("mask_scope") or color.get("source"), "Color Pixels": color.get("foreground_pixel_count"),
                "Hue Mean (degrees)": color.get("mean_hue_deg"), "Saturation Mean": color.get("mean_saturation"), "Value Mean": color.get("mean_value"),
                "Geometry Status": geometry.get("status"), "Geometry Independently Validated": geometry.get("measurement_validated") is True,
                "Estimated Fish Length (px)": measurements.get("fish_length_px"), "Estimated Maximum Body Width (px)": measurements.get("max_body_width_px"),
                "Estimated Anatomical Height / Width": measurements.get("anatomical_height_to_width_ratio"),
                "Estimated Anatomical Width / Length": measurements.get("anatomical_width_to_length_ratio"),
                "Geometry Withholding Reasons": "; ".join(geometry.get("reasons", [])),
                "Crack Status": damage.get("status", "unavailable"), "Surface Candidates": len(damage.get("locations", [])),
                "Candidate Line Extent (px)": damage.get("estimated_length_px"), "Crack Mask Support": damage.get("mask_support_status", "unavailable"),
                "Crack Reason": damage.get("reason"), "Crack Cause Validated": damage.get("validation_status") == "validated",
                "Color Support Shift": fusion.get("color", {}).get("score_shift", 0.),
                "Color Contribution Reason": fusion.get("color", {}).get("contribution_reason", "not_calibrated"),
                "Width Support Shift": analysis.get("body_width", {}).get("applied_geometric_score_shift", 0.),
                "Width Contribution Reason": analysis.get("body_width", {}).get("contribution_reason"),
                "Structural Support Shift": fusion.get("structural", {}).get("score_shift", 0.),
                "Structural Contribution Reason": fusion.get("structural", {}).get("contribution_reason", "not_calibrated")})
    report = {"scope": "Real-image measurement and software-regression evidence, not independently labeled accuracy",
        "fish_records": len(rows), "color_status_counts": dict(Counter(r["Color Status"] for r in rows)),
        "crack_status_counts": dict(Counter(r["Crack Status"] for r in rows)),
        "anatomical_ratios_available": sum(r["Estimated Anatomical Width / Length"] is not None for r in rows),
        "comparisons": comparisons, "all_compared_grades_preserved": all(c["original_grades_scores_weights_and_head_integrity_unchanged"] for c in comparisons) if comparisons else None,
        "accuracy": None, "crack_precision": None, "crack_recall": None,
        "threshold_validation": "No independently reviewed biological grading calibration is installed; default feature shifts remain zero"}
    return rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    read = lambda p: json.loads(p.read_text(encoding="utf-8-sig"))
    rows, report = audit(read(args.results), read(args.baseline) if args.baseline else None)
    with args.csv.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["No fish records"])
        writer.writeheader()
        writer.writerows(rows)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "comparisons"}, indent=2))


if __name__ == "__main__":
    main()
