"""Write operational evidence separately from experimental Body-label metrics."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def report(output: Path, artifact_path: Path):
    artifact = json.loads(artifact_path.read_text(encoding="utf8"))
    evaluations = json.loads((output / "training_evaluation.json").read_text(encoding="utf8"))
    runs = json.loads((output / "real_pipeline_qa.json").read_text(encoding="utf8"))
    rows = []
    exclusions = Counter()
    for run in runs:
        for fish in run["fish"]:
            scoring = fish["scoring"]
            exclusions.update(scoring.get("exclusion_reasons", []))
            rows.append({"source_image": run["source_image"], "fish_id": fish["fish_id"],
                "model2_grade": scoring.get("model_only_prediction"), "final_grade": fish["final_grade"],
                "contributing": scoring.get("used_for_grading", False),
                "classification_changed": scoring.get("classification_changed", False),
                "replay_status": fish["replay_status"],
                "effective_weights": json.dumps(scoring.get("effective_whole_fish_weights", {})),
                "model2_scores": json.dumps(scoring.get("model_only_scores", {})),
                "combined_scores": json.dumps(scoring.get("combined_scores", {})),
                "exclusion_reasons": "; ".join(scoring.get("exclusion_reasons", []))})
    with (output / "before_after_decisions.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    graded = sum(r["final_grade"] != "Ungraded" for r in rows)
    summary = {"purpose": "Operational check on calibration images; not independent accuracy evaluation",
        "images": len(runs), "detected_fish": len(rows), "feature_contributing_fish": sum(r["contributing"] for r in rows),
        "classification_changes": sum(r["classification_changed"] for r in rows), "graded_fish": graded,
        "grading_coverage": graded / len(rows), "ungraded_rate": 1 - graded / len(rows),
        "replays_verified": sum(r["replay_status"] == "matches" for r in rows),
        "no_regional_evidence_to_replay": sum(r["replay_status"] != "matches" for r in rows),
        "exclusion_counts": dict(exclusions), "per_image_processing_ms": [r["latency_ms"] for r in runs],
        "latency_includes": "Detection, part inference, segmentation, feature extraction, grading, and payload creation; includes cold start",
        "accuracy_all_detected": None, "accuracy_graded_only": None, "false_rejection_rate": None,
        "reason_accuracy_unavailable": "Independent part annotations are not matched whole-fish truth",
        "artifact_sha256": hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        "source_model_weights_modified": False, "test_images_opened": False}
    (output / "operational_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")

    plt.rcParams.update({"figure.dpi": 140, "font.size": 10})
    fig, ax = plt.subplots(figsize=(7, 3.5))
    weights = {"Model 2": .7, **artifact["body_feature_weights"]}
    bars = ax.bar(weights.keys(), [100*v for v in weights.values()], color=["#36546b", "#aaa", "#a07720", "#517c65", "#aaa"])
    ax.bar_label(bars, fmt="%.2f%%", padding=3); ax.set_ylim(0, 85)
    ax.set_ylabel("Share of Body score (%)")
    ax.set_title("Experimental Body score pool\nHead 25% and Tail 15% remain Model 2 evidence")
    fig.tight_layout(); fig.savefig(output / "body_score_weights.png"); plt.close(fig)
    active = [f["scoring"] for run in runs for f in run["fish"] if f["scoring"]["used_for_grading"]]
    if active:
        example = active[0]; labels = list(example["model_only_scores"]); x = np.arange(len(labels))
        fig, ax = plt.subplots(figsize=(7, 3.5))
        ax.bar(x-.18, [100*example["model_only_scores"][g] for g in labels], .36, label="Model 2 only")
        ax.bar(x+.18, [100*example["combined_scores"][g] for g in labels], .36, label="With Body features")
        ax.set_xticks(x, labels); ax.set_ylabel("Whole-fish support points")
        ax.set_title("Actual checkpoint pipeline: eligible fish\nScore change demonstrates operation, not improved accuracy")
        ax.legend(); fig.tight_layout(); fig.savefig(output / "actual_score_contributions.png"); plt.close(fig)
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.2))
    for ax, family in zip(axes, evaluations["families"]):
        matrix = np.array(family["development_validation"]["confusion_matrix"])
        ax.imshow(matrix, cmap="Blues")
        for (i, j), value in np.ndenumerate(matrix): ax.text(j, i, str(value), ha="center", va="center")
        ax.set_xticks(range(4), ["A", "B", "C", "R"]); ax.set_yticks(range(4), ["A", "B", "C", "R"])
        ax.set_title(family["family"]); ax.set_xlabel("Predicted Body grade")
    axes[0].set_ylabel("Annotated Body grade")
    fig.suptitle("Feature-only development validation: same 99 measurable Bodies; excludes 88 unavailable records")
    fig.tight_layout(); fig.savefig(output / "body_feature_confusion_matrices.png"); plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.bar(range(1, len(runs)+1), [r["latency_ms"] / 1000 for r in runs])
    ax.set_xlabel("Calibration image in QA order"); ax.set_ylabel("Processing time (seconds)")
    ax.set_title("Checkpoint-backed image processing, including cold start")
    fig.tight_layout(); fig.savefig(output / "processing_latency.png"); plt.close(fig)

    def table(headers, data):
        return "<table><tr>" + "".join("<th>"+html.escape(str(h))+"</th>" for h in headers) + "</tr>" + "".join(
            "<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in row)+"</tr>" for row in data) + "</table>"
    decisions = table(["Fish", "Model 2", "Final", "Points active", "Exclusions"],
        [(f'{Path(r["source_image"]).name}: {r["fish_id"]}',r["model2_grade"],r["final_grade"],r["contributing"],r["exclusion_reasons"]) for r in rows])
    findings = f"""<!doctype html><html><meta charset="utf-8"><title>Experimental Body feature scoring</title>
    <style>body{{font:16px/1.5 system-ui;max-width:1100px;margin:36px auto;padding:0 18px;color:#23313d}} img{{max-width:100%}} table{{border-collapse:collapse;width:100%;font-size:13px}} td,th{{border:1px solid #ccd3d8;padding:8px;text-align:left;overflow-wrap:anywhere}} .note{{background:#fff3d3;padding:16px}} code{{background:#f0f2f4}}</style>
    <h1>Annotation-trained Body feature scoring</h1><p class="note">Enabled experimentally at the owner's explicit request. Independent Body grade annotations are the training targets. Improved whole-fish accuracy, physical belly-hole detection, and calibrated probabilities have not been established.</p>
    <h2>Implemented behavior</h2><p>V2 configuration 4.2 uses Body 60%, Head 25%, Tail 15%. Features redistribute up to 30% of the observed Body evidence; Head and Tail keep their Model 2 scores. A missing optional Tail renormalizes the present parts. Unavailable feature weights return to Model 2. Mandatory rejection, essential anatomy, association, ownership, current-frame identity, and measured training-range checks remain in force.</p>
    <p>Let b be the original four Body scores, m = max(b), p the feature's four class supports, and w its Body weight. Adjusted Body scores are b + sum(w * (m*p - b)). Multiply by the effective Body part weight, then add unchanged Head and Tail contributions. This can add points to competing classes and subtract points from the original winner; it cannot create missing anatomical detections.</p>
    <img src="body_score_weights.png"><p>Size and dark-region candidates received zero weights in the jointly fitted feature pool. Their available measurements remain visible. Zero weight is not proof that these traits are useless; this dataset did not justify including them in this pool. Dark pixels remain candidates, not confirmed cracks or belly holes.</p>
    <h2>Training and validation</h2><p>Fit on 555 screened Body records from admitted calibration source groups. Quarantined/cross-role groups are excluded through the source admission ledger. Five-fold source-grouped training predictions select nonnegative pool weights by multiclass Brier loss. Final classifier coefficients fit calibration records only. Reused development validation contains 99 measurable Bodies out of 187 records. No test image was opened. Runtime NumPy predictions were checked against the fitting pipeline to numerical tolerance.</p>
    <p>These confusion matrices evaluate feature-only Body predictions, not Model 2 fusion or whole-fish grades. They must not be cited as final application accuracy. Selection, repeated specimen identity, mask quality, and capture-day confounding prevent an independent benefit claim.</p>
    <img src="body_feature_confusion_matrices.png">
    <h2>Actual detection QA</h2><p>Four admitted calibration images produced {len(rows)} detected fish. Features supplied points for {summary['feature_contributing_fish']}; {graded} received a final grade and {len(rows)-graded} remained Ungraded. There were {summary['classification_changes']} final classification changes in this operational sample. Saved regional evidence replay matched for {summary['replays_verified']} fish; {summary['no_regional_evidence_to_replay']} had no regional evidence to replay. Synthetic regression fixtures separately demonstrate a genuine A-to-B change and resolution of a score-margin hold.</p>
    <img src="actual_score_contributions.png"><img src="processing_latency.png">
    <p>Low contribution coverage is reported explicitly. Most exclusions are missing Head/Body associations or unavailable exclusive masks. Disabling these requirements would mix unverified fish evidence. Accuracy and false-rejection rate are unavailable because the QA records lack matched whole-fish truth; no correctness improvement is inferred from enabling points.</p>
    <h2>Limitations and next evidence</h2><ul>""" + "".join("<li>"+html.escape(item)+"</li>" for item in artifact["limitations"]) + """</ul>
    <p>Reliable improvement needs specimen-grouped captures spanning every grade across multiple acquisition days and lighting conditions, reviewed Body-mask evidence, and matched independent part annotations on an untouched evaluation set. The detector can learn associations from the current labels, but those labels do not identify which dark patch is a belly tear. No unverified dark patch is reported as a confirmed defect.</p>
    <p>QA environment: Python 3.14, OpenCV 5, CUDA on RTX 2050; missing lap used the existing IoU tracker fallback. This is not certification of the pinned OpenCV &lt;5 deployment environment. Trained model checkpoints and original exported ZIP events were unchanged.</p>
    <h2>Controls and reproduction</h2><p>Set <code>enabled: false</code> in <code>configs/body_feature_scoring.json</code> and restart the app to disable experimental points. Frozen parameters and their fingerprint are saved with grading configurations for replay. Older configurations keep their recorded behavior.</p>
    <pre>py -3.14 -X utf8 -B -m src.evaluation.fit_body_feature_scoring --source ../../supporting_feature_contribution_analysis/body_shape_dark_study --output ../../supporting_feature_contribution_analysis/active_body_scoring --artifact configs/body_feature_scoring.json
    # Set MOBILESAM_DEVICE=cuda for the following checkpoint QA:
py -3.14 -X utf8 -B -m src.evaluation.verify_active_body_scoring --source ../../supporting_feature_contribution_analysis/body_shape_dark_study --output ../../supporting_feature_contribution_analysis/active_body_scoring --device cuda:0
py -3.14 -X utf8 -B -m src.evaluation.report_active_body_scoring --output ../../supporting_feature_contribution_analysis/active_body_scoring --artifact configs/body_feature_scoring.json
py -3.14 -X utf8 -B tests/run_model_free_isolated.py</pre>
    <p>Machine-readable outputs: <a href="operational_summary.json">operational summary</a>, <a href="before_after_decisions.csv">per-fish CSV</a>, <a href="real_pipeline_qa.json">complete point ledgers</a>, <a href="training_evaluation.json">Body-only development evaluation</a>, <a href="qa_log.txt">regression log</a>.</p>
    <h2>Per-fish decisions</h2>""" + decisions + "</html>"
    (output / "report.html").write_text(findings, encoding="utf8")
    print(json.dumps({k:summary[k] for k in ("detected_fish","feature_contributing_fish","graded_fish","classification_changes","replays_verified")}))


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path,required=True);parser.add_argument("--artifact",type=Path,required=True)
    args=parser.parse_args();report(args.output,args.artifact)
