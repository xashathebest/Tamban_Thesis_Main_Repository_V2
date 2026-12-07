"""Reproducible, read-only contribution audit; never treats AI grades as truth.

Run from the project directory with --archive and --output. Export labels are
described under their recorded scope, not admitted as whole-fish ground truth.
No calibration, weights, records, model checkpoints or splits are rewritten.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter

import cv2
import numpy as np

from src.evaluation.research_archive import ResearchArchive, calibration_admission
from src.inference.decision_fusion import DecisionFusionConfig, fuse_decision
from src.inference.grading_policy import FishPolicyVerdict, GRADE_NAMES

FAMILIES = ("size", "crack", "color", "texture")
METRICS = {
    "size": "silhouette_area_to_length_squared",
    "crack": "normalized_crack_count_density",
    "color": "chromatic_red_green_log_ratio",
    "texture": "normalized_glcm_entropy",
}
VARIANTS = ("Model 2 only", "Model 2 + Size", "Model 2 + Color", "Model 2 + Crack",
            "Model 2 + Texture", "Model 2 + All", "Model 2 + Optimized validated combination")


def exported_effective_weights(fusion):
    """Keep reported score weights separate from acceptance/applied ledgers.

    Mandatory holds may retain Model 2 scores at effective weight one while no
    component is applied to an accepted decision. The export records both.
    """
    result = {family: fusion['components'][family].get('effective_weight', fusion['components'][family]['applied_weight'])
              for family in ('model2', *FAMILIES)}
    original = fusion.get('original_model2_decision') or {}
    if fusion.get('contribution_applied') is False and original.get('used') is True:
        result['model2'] = original['applied_weight']
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def grading_metrics(truth, predictions):
    """Abstentions stay in the all-fish denominator; absent classes stay null."""
    if len(truth) != len(predictions):
        raise ValueError("Truth and predictions must be paired.")
    labelled = [(t, p) for t, p in zip(truth, predictions) if t in GRADE_NAMES]
    graded = [(t, p) for t, p in labelled if p in GRADE_NAMES]
    result = {"total_fish": len(truth), "verified_label_count": len(labelled),
              "graded_count": sum(p in GRADE_NAMES for p in predictions),
              "grading_coverage": sum(p in GRADE_NAMES for p in predictions) / len(truth) if truth else None,
              "ungraded_rate": sum(p not in GRADE_NAMES for p in predictions) / len(truth) if truth else None}
    for name, pairs in (("all_eligible_fish", labelled), ("successfully_graded_fish", graded)):
        matrix = [[sum(t == g and p == h for t, p in pairs) for h in (*GRADE_NAMES, "Ungraded")]
                  for g in GRADE_NAMES]
        per_class = {}
        for i, g in enumerate(GRADE_NAMES):
            tp = matrix[i][i]
            actual = sum(matrix[i]); predicted = sum(row[i] for row in matrix)
            precision = tp / predicted if predicted else (0. if actual else None)
            recall = tp / actual if actual else None
            f1 = 2 * tp / (actual + predicted) if actual + predicted else None
            per_class[g] = {"precision": precision, "recall": recall, "f1": f1, "support": actual}
        available = lambda key: [v[key] for v in per_class.values() if v[key] is not None]
        nonreject = sum(t != "Rejected" for t, _ in pairs)
        result[name] = {"denominator": len(pairs),
            "accuracy": sum(t == p for t, p in pairs) / len(pairs) if pairs else None,
            "precision_macro": float(np.mean(available("precision"))) if available("precision") else None,
            "recall_macro": float(np.mean(available("recall"))) if available("recall") else None,
            "macro_f1": float(np.mean(available("f1"))) if available("f1") else None,
            "balanced_accuracy": float(np.mean(available("recall"))) if available("recall") else None,
            "false_rejection_rate": sum(t != "Rejected" and p == "Rejected" for t, p in pairs) / nonreject if nonreject else None,
            "false_rejection_denominator": nonreject, "per_class": per_class,
            "confusion_matrix": matrix if pairs else None,
            "confusion_columns": [*GRADE_NAMES, "Ungraded"],
            "macro_scope": "classes with reference support or predictions; missing reference classes are not a measured success"}
    return result


def recorded_baseline(analysis):
    scores = analysis["feature_fusion"]["primary_anatomical"]["scores"]
    primary = analysis["feature_fusion"]["primary_anatomical"]
    ordered = sorted(GRADE_NAMES, key=lambda g: -scores[g])
    parts = analysis.get("part_results", {})
    weights = primary["effective_weights"]
    return FishPolicyVerdict(
        weighted_scores=scores, observed_regions=tuple(analysis["observed_regions"]),
        evidence_coverage=analysis["original_weight_coverage"], effective_weights=weights,
        contributions={part: {g: weights.get(part, 0) * details.get("raw_grade_evidence", details.get("adjusted_grade_evidence", {})).get(g, 0)
                              for g in GRADE_NAMES} for part, details in parts.items()},
        top_grade=ordered[0], top_support=scores[ordered[0]], second_grade=ordered[1],
        second_support=scores[ordered[1]], grade_margin=scores[ordered[0]]-scores[ordered[1]],
        final_grade=None if primary["grade"] == "Ungraded" else primary["grade"],
        final_support=primary["support"], reason_codes=tuple(analysis.get("reason_codes", [])), override=analysis.get("override"))


def descriptive_references(archive, output):
    import pandas as pd
    rows, audit_rows, full_records = [], [], []
    for role in ("calibration_reference", "validation", "held_out_test", "quarantine"):
        accepted, excluded = archive.records(role)
        full_records.extend(accepted)
        audit_rows.append({"role": role, "accepted_for_descriptive_audit": len(accepted), "excluded": len(excluded),
                           "exclusion_details": excluded,
                           "recorded_grade_counts": dict(Counter(r.get("grade") for r in accepted)),
                           "verified_physical_specimens": sum(r.get("physical_specimen_identity_verified") is True for r in accepted),
                           "admitted_to_whole_fish_fitting": 0})
        # Preserve the untouched test partition: inventory only, no feature
        # exploration, tuning, importance ranking or fit on test records.
        if role not in ("calibration_reference", "validation"):
            continue
        for row in accepted:
            reasons = calibration_admission(row, archive.audit, confirmed_label_scope="independent_parts")
            item = {"record_id": row["research_record_id"], "role": role, "recorded_grade": row.get("grade"),
                    "capture_group": row.get("capture_group"), "acquisition_family": row.get("acquisition_family"),
                    "label_scope": "export_declared_whole_fish_NOT_confirmed_by_owner",
                    "fit_admission_reasons": ";".join(reasons)}
            for family, entry in row.get("features", {}).items():
                for key, value in entry.get("raw_measurements", {}).items():
                    if isinstance(value, (float, int)) and not isinstance(value, bool) and np.isfinite(value):
                        item[f"{family}.{key}"] = value if entry.get("measurement_reliable") is True else None
            rows.append(item)
    frame = pd.DataFrame(rows)
    frame.to_csv(output / "reference_measurements.csv", index=False)
    stats = []
    for (role, grade), group in frame.groupby(["role", "recorded_grade"]):
        for metric in (k for k in frame if "." in k):
            values = group[metric].dropna()
            if values.empty:
                continue
            q1, q3 = values.quantile([.25, .75]); iqr = q3-q1
            stats.append({"role": role, "export_recorded_grade": grade, "metric": metric, "n": len(values),
                          "mean": values.mean(), "median": values.median(), "standard_deviation": values.std(ddof=1),
                          "q25": q1, "q75": q3, "iqr": iqr,
                          "tukey_outlier_count": int(((values < q1-1.5*iqr) | (values > q3+1.5*iqr)).sum()),
                          "interpretation": "descriptive annotation-instance statistics; not independent whole-fish references"})
    pd.DataFrame(stats).to_csv(output / "per_class_feature_statistics.csv", index=False)
    write_json(output / "split_admission.json", audit_rows)
    return frame, full_records


def audit_annotation_targets(records, root, output):
    datasets = {}
    rows = []
    for record in records:
        ref = record.get("annotation_reference", "")
        match = re.search(r"[\\/](train|valid|test)[\\/]_annotations.coco.json#annotations=([0-9,]+)", ref)
        if not match:
            continue
        split, identifiers = match.groups()
        if split not in datasets:
            path = root / "Dried Fish Quality Grading.v7i.coco-segmentation" / split / "_annotations.coco.json"
            if not path.exists():
                datasets[split] = ({}, {})
            else:
                data = json.loads(path.read_text(encoding="utf-8"))
                datasets[split] = ({a["id"]: a for a in data["annotations"]}, {c["id"]: c["name"] for c in data["categories"]})
        annotations, categories = datasets[split]
        labels = [categories.get(annotations.get(int(i), {}).get("category_id")) for i in identifiers.split(",")]
        rows.append({"record_id": record["research_record_id"], "role": record["research_role"],
                     "export_declared_grade": record.get("grade"), "annotation_ids": identifiers,
                     "local_part_labels": labels, "all_annotation_ids_resolved": all(labels),
                     "whole_fish_target_authorized": False})
    write_json(output / "annotation_target_audit.json", {"owner_confirmed_scope": "independent_part_grades",
        "whole_fish_calibration_allowed": False, "rows": rows,
        "conclusion": "Neither agreeing part labels nor a weighted policy outcome is an independently verified whole-fish target."})


def analyze_fish(archive, output):
    import pandas as pd
    identities = [n for n in archive.zip.namelist() if n.endswith("/identity.json") and n.startswith("fish/")]
    fish_rows, detailed, masks, latency_rows, replay_cases = [], [], {}, [], []
    image_name = next(n for n in archive.zip.namelist() if n.startswith("images/decoded/") and n.endswith(".png"))
    image = cv2.imdecode(np.frombuffer(archive.zip.read(image_name), np.uint8), cv2.IMREAD_COLOR)
    for name in identities:
        identity = archive.read_json(name); fish_id = identity["fish_id"]; prefix = name.rsplit("/", 1)[0]
        event = archive.read_json(prefix + "/recorded_ai_event.json")
        analysis = event["analysis"]
        decision = archive.read_json(prefix + "/grading_decision.json")
        features = archive.read_json(prefix + "/features.json")
        fusion = decision["supporting_feature_fusion"]
        components = fusion["components"]
        effective_weights = exported_effective_weights(fusion)
        baseline = recorded_baseline(analysis)
        replay_cases.append((baseline, event["id"], analysis["frame_quality"]["latest"].get("frame_id")))
        replay, report = fuse_decision(baseline, {}, DecisionFusionConfig(), None,
            fish_id=event["id"], frame_id=analysis["frame_quality"]["latest"].get("frame_id"),
            calibration_error="Archive calibration uses a different extractor and unconfirmed whole-fish labels; all four families failed validation.")
        # Respect the export's mandatory final anatomical gate after replay.
        head = analysis.get("head_integrity", {})
        preserved_mandatory = event["quality"] == "Rejected" and head.get("used_for_grading") is True
        final = "Rejected" if preserved_mandatory else replay.final_grade or "Ungraded"
        row = {"fish_id": fish_id, "track_id": event["id"], "original_grade": event["quality"],
               "model2_grade": baseline.final_grade or "Ungraded", "model2_support": baseline.final_support,
               "updated_grade": final, "classification_changed": final != event["quality"],
               "contribution_applied_original": fusion["contribution_applied"], "contribution_applied_updated": False,
               "human_whole_fish_grade": None, "physical_specimen_id": identity.get("physical_specimen_id"),
               "original_reason": fusion["reason"], "final_reason": decision.get("verdict_reason_text"),
               "replay_scope": "recorded Model 2 score replay; no neural inference or unsupported schema conversion"}
        for family in ("model2", *FAMILIES):
            entry = components[family]
            row[f"configured_{family}"] = fusion["configuration"]["weights"][family]
            row[f"effective_{family}"] = effective_weights[family]
            if family != "model2":
                row[f"{family}_exclusion"] = entry.get("reason") or entry.get("exclusion_reason")
        whole = features.get("whole_fish_feature_measurements") or {}
        row["visibility_scope"] = whole.get("normalization", {}).get("visibility_scope")
        row["whole_measurement_validated"] = whole.get("measurement_validated")
        row["body_tissue_manually_verified"] = (features.get("body_feature_measurements") or {}).get("body_tissue_manually_verified")
        mask_name = f"masks/{fish_id}/exclusive_feature_sample.png"
        mask = None
        raw_name = f"masks/{fish_id}/raw_mobilesam.png"
        raw_mask = cv2.imdecode(np.frombuffer(archive.zip.read(raw_name), np.uint8), cv2.IMREAD_GRAYSCALE)>0 if raw_name in archive.zip.namelist() else None
        row['raw_mask_pixels'] = int(raw_mask.sum()) if raw_mask is not None else None
        if mask_name in archive.zip.namelist():
            mask = cv2.imdecode(np.frombuffer(archive.zip.read(mask_name), np.uint8), cv2.IMREAD_GRAYSCALE) > 0
            if mask.shape != image.shape[:2]:
                raise ValueError("Exported owned mask does not match native frame coordinates")
            masks[fish_id] = mask
            row["exclusive_mask_pixels"] = int(mask.sum())
            row["recorded_sample_pixels"] = whole.get("sample_pixel_count")
            row["pixel_count_matches"] = row["exclusive_mask_pixels"] == row["recorded_sample_pixels"]
            row['raw_pixels_removed_for_exclusivity'] = int((raw_mask & ~mask).sum()) if raw_mask is not None else None
            ys, xs = np.nonzero(mask)
            row["touches_frame_edge"] = bool((xs == 0).any() or (ys == 0).any() or (xs == mask.shape[1]-1).any() or (ys == mask.shape[0]-1).any())
            rgb = image[mask][:, ::-1].astype(float) / 255
            row["recomputed_mean_value"] = float(rgb.max(axis=1).mean())
            native_color = whole.get("features", {}).get("color", {}).get("raw_measurements", {})
            row["recorded_mean_value"] = native_color.get("mean_value")
            row["mean_value_absolute_error"] = abs(row["recomputed_mean_value"]-row["recorded_mean_value"]) if row["recorded_mean_value"] is not None else None
        x1,y1,x2,y2 = np.asarray(identity["bbox"], float).astype(int)
        x1,y1 = max(0,x1),max(0,y1);x2,y2 = min(image.shape[1],x2),min(image.shape[0],y2)
        base = image[y1:y2,x1:x2].copy()
        overlays = [("exclusive_feature_sample", (0,220,90)), ("color_yellow_proxy", (0,220,255)),
                    ("crack_candidates", (20,20,255)), ("supplementary_body_sample", (255,130,30))]
        tiles = []
        for label, color in overlays:
            overlay = base.copy(); path = f"masks/{fish_id}/{label}.png"
            if path in archive.zip.namelist():
                selected = cv2.imdecode(np.frombuffer(archive.zip.read(path),np.uint8),cv2.IMREAD_GRAYSCALE)[y1:y2,x1:x2] > 0
                overlay[selected] = (.55*overlay[selected]+.45*np.asarray(color)).astype(np.uint8)
                caption = label.replace("_", " ")
            else:
                caption = "Unavailable: " + label.replace("_", " ")
            target = cv2.resize(overlay, (360, max(80, round(360*overlay.shape[0]/overlay.shape[1]))))
            cv2.putText(target, caption, (5,20), cv2.FONT_HERSHEY_SIMPLEX, .42, (255,255,255), 1, cv2.LINE_AA)
            tiles.append(target)
        body = features.get('body_feature_measurements') or {}
        geometry = body.get('body_geometry_visualization') or {}
        axis = np.asarray(geometry.get('width_axis', []), float)
        overlay=base.copy(); bounds=body.get('mask_metadata',{}).get('crop_bounds')
        if axis.shape == (2,2) and bounds and geometry.get('offset_to_crop'):
            offset=np.asarray(bounds[:2])+np.asarray(geometry['offset_to_crop'])-np.array([x1,y1])
            line=np.rint(axis+offset).astype(int)
            cv2.line(overlay,tuple(line[0]),tuple(line[1]),(0,220,255),3,cv2.LINE_AA)
            centerline=np.asarray(geometry.get('centerline',[]),float)
            if centerline.ndim==2 and centerline.shape[1]==2:
                cv2.polylines(overlay,[np.rint(centerline+offset).astype(np.int32)],False,(0,255,80),2,cv2.LINE_AA)
            row['body_reported_width_px']=geometry.get('width_px')
            row['body_width_endpoint_span_plus_one_px']=float(np.linalg.norm(axis[1]-axis[0])+1)
            row['body_width_endpoint_error_px']=abs(row['body_reported_width_px']-row['body_width_endpoint_span_plus_one_px'])
            row['body_width_ratio_identity_error']=abs(geometry['width_to_length_ratio']-geometry['width_px']/geometry['length_px'])
            caption='Recorded Body geometry; NOT validated'
        else:caption='Body width line unavailable'
        target=cv2.resize(overlay,(360,tiles[0].shape[0]));cv2.putText(target,caption,(5,20),cv2.FONT_HERSHEY_SIMPLEX,.42,(255,255,255),1,cv2.LINE_AA);tiles.append(target)
        overlay=base.copy()
        if mask is not None:
            interior=cv2.erode(mask.astype(np.uint8),np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)[y1:y2,x1:x2]>0
            overlay[interior]=(.55*overlay[interior]+.45*np.array([220,70,220])).astype(np.uint8)
        target=cv2.resize(overlay,(360,tiles[0].shape[0]));cv2.putText(target,'Derived native texture interior' if mask is not None else 'Texture region unavailable',(5,20),cv2.FONT_HERSHEY_SIMPLEX,.42,(255,255,255),1,cv2.LINE_AA);tiles.append(target)
        panel=np.vstack((np.hstack(tiles[:3]),np.hstack(tiles[3:])))
        cv2.imwrite(str(output / "visual_evidence" / f"fish_{event['id']:02d}.png"), panel)
        perf = analysis.get("frame_performance", {})
        latency_rows.append({"source_pixel_sha256":identity['pixel_sha256'],
            "frame_id":analysis["frame_quality"]["latest"].get("frame_id"),
            **{k:v for k,v in perf.items() if isinstance(v,(float,int,str))}})
        # Keep the compact decision trace, not megabytes of nested mask arrays.
        detailed.append({**row, "configured_weights": fusion["configuration"]["weights"],
                         "effective_weights": effective_weights,
                         "proposed_component_applied_weights": {k:components[k]['applied_weight'] for k in ('model2',*FAMILIES)},
                         "original_model2_decision_ledger": fusion.get('original_model2_decision'),
                         "original_model2_scores": baseline.weighted_scores, "updated_combined_scores": replay.weighted_scores,
                         "features": {k:{key:value for key,value in components[k].items()
                            if key not in {"class_reference_ranges","reference_records","validation_records"}} for k in FAMILIES},
                         "updated_fusion_report": report,
                         "raw_measurements": {k:v.get("raw_measurements", {}) for k,v in whole.get("features",{}).items()},
                         "normalized_measurements": {k:v.get("raw_measurements", {}) for k,v in whole.get("calibration_features",{}).items()},
                         "body_measurements": {k:v.get("raw_measurements", {}) for k,v in (features.get("body_feature_measurements") or {}).get("features",{}).items()},
                         "mask_metadata": {k:v for k,v in whole.get("mask_metadata",{}).items() if not isinstance(v,(dict,list))},
                         "visual_evidence": f"visual_evidence/fish_{event['id']:02d}.png"})
        fish_rows.append(row)
    overlaps = [{"first":a,"second":b,"shared_exclusive_pixels":int((masks[a]&masks[b]).sum())}
                for i,a in enumerate(masks) for b in list(masks)[i+1:]]
    write_json(output / "mask_ownership_audit.json", {"exclusive_masks_available": len(masks),"pairs":overlaps,
        "claim_limit":"Zero shared pixels establishes exclusivity, not anatomical correctness."})
    pd.DataFrame(fish_rows).to_csv(output / "before_after_fish.csv",index=False)
    pd.DataFrame(latency_rows).drop_duplicates().to_csv(output / "recorded_latency.csv",index=False)
    write_json(output / "per_fish_decisions.json",detailed)
    return fish_rows, detailed, latency_rows, replay_cases


def replay_ablations(cases):
    """Execute each declared variant on identical cached baseline evidence.

    There is no admissible calibration in this archive. Timings below are
    fusion-policy CPU timings only; they are never reported as inference FPS.
    """
    enabled=[(),('size',),('color',),('cracks',),('texture',),('size','cracks','color','texture'),()]
    results=[];base=DecisionFusionConfig()
    for name,families in zip(VARIANTS,enabled):
        weights={k:(v if k in families else 0.) for k,v in base.weights.items() if k!='model2'}
        weights['model2']=1.-sum(weights.values());config=replace(base,weights=weights)
        durations=[];predictions=[]
        for baseline,fish_id,frame_id in cases:
            samples=[]
            for _ in range(30):
                start=perf_counter();decision,report=fuse_decision(baseline,{},config,None,fish_id=fish_id,frame_id=frame_id)
                samples.append((perf_counter()-start)*1000)
            durations.append(float(np.median(samples[5:])))
            predictions.append(decision.final_grade or 'Ungraded')
        results.append({'variant':name,**grading_metrics([None]*len(cases),predictions),
            'configured_weights':weights,'supporting_contribution_count':0,
            'policy_replay_median_ms_per_fish':float(np.median(durations)),
            'policy_replay_p95_ms_per_fish':float(np.quantile(durations,.95)),
            'policy_replay_protocol':'30 repetitions per fish; first 5 discarded; median per fish; same archived scores, no extraction or neural inference',
            'calibration_reliability':None,'inference_latency_ms':None,'total_processing_latency_ms':None,'fps':None,
            'optimized_weights':None,'status':'safe_fallback_score_replay' if 'Optimized' not in name else 'optimization_withheld_invalid_targets_and_no_paired_validation',
            'comparison_scope':'same recorded fish; excluded nominal family budgets return to Model 2; no calibrated supporting evidence',
            'predictions':predictions,'accuracy_unavailable_reason':'No annotator-confirmed whole-fish truth for these inspections'})
    return results


def plots(output, frame, calibration, fish_rows, results):
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size":9,"savefig.dpi":150})
    def save(fig,name):
        fig.tight_layout();fig.savefig(output/"graphs"/(name+".png"));plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4));x=np.arange(5)
    configured=[.7,.15,.05,.05,.05];effective=[np.mean([r[f'effective_{f}'] for r in fish_rows]) for f in ('model2',*FAMILIES)]
    ax.bar(x-.18,configured,.36,label='Configured');ax.bar(x+.18,effective,.36,label='Actual: 10 recorded fish')
    ax.set(xticks=x,xticklabels=['Model 2','Size','Crack','Color','Texture'],ylabel='Fraction of decision',ylim=(0,1.1));ax.legend()
    save(fig,'configured_vs_effective_weights')
    fig,ax=plt.subplots(figsize=(8,4));values=[];low=[];high=[]
    for f in FAMILIES:
        m=calibration['features'][f]['validation_metrics'];v=m['brier_improvement'];lo,hi=m['source_group_bootstrap_improvement_90_interval'];values.append(v);low.append(v-lo);high.append(hi-v)
    ax.errorbar(FAMILIES,values,yerr=[low,high],fmt='o',capsize=5);ax.axhline(0,color='black',linewidth=1)
    ax.set(ylabel='Brier improvement over class prior',title='Historical snapshot: 90% source-bootstrap intervals\nUnconfirmed whole-fish targets; NOT fusion accuracy')
    save(fig,'historical_calibration_intervals')
    selected=[f'{f}.{m}' for f,m in METRICS.items()]
    selected=[c for c in selected if c in frame]
    fit=frame[frame.role=='calibration_reference']
    fit[[c for c in fit if '.' in c]].corr(method='spearman',min_periods=3).to_csv(output/'feature_correlations.csv')
    corr=fit[selected].corr(method='spearman',min_periods=3)
    fig,ax=plt.subplots(figsize=(8,5));im=ax.imshow(corr,vmin=-1,vmax=1,cmap='coolwarm');ax.set(xticks=range(len(selected)),yticks=range(len(selected)),xticklabels=[s.split('.')[0] for s in selected],yticklabels=[s.split('.')[0] for s in selected],title='Calibration-reference Spearman correlation\nPairwise complete, descriptive only');fig.colorbar(im,ax=ax)
    for i in range(len(selected)):
        for j in range(len(selected)):ax.text(j,i,f'{corr.iloc[i,j]:.2f}',ha='center',va='center')
    save(fig,'feature_correlation_heatmap')
    fig,axes=plt.subplots(2,2,figsize=(11,7))
    for ax,column in zip(axes.flat,selected):
        groups=[fit.loc[fit.recorded_grade==g,column].dropna().values for g in GRADE_NAMES]
        ax.boxplot(groups,tick_labels=GRADE_NAMES,showfliers=True);ax.set_title(column,fontsize=9);ax.tick_params(axis='x',rotation=20)
    fig.suptitle('Export-declared label distributions — independent part labels are not whole-fish truth')
    save(fig,'per_class_feature_distributions')
    # A measured association effect is not predictive or causal importance.
    effects=[]
    for column in selected:
        subset=fit[['recorded_grade',column]].dropna();mean=subset[column].mean();den=((subset[column]-mean)**2).sum()
        effects.append(sum(len(g)*(g[column].mean()-mean)**2 for _,g in subset.groupby('recorded_grade'))/den if den else 0.)
    pd.DataFrame({'metric':selected,'descriptive_eta_squared':effects,'predictive_importance_established':False}).to_csv(output/'feature_importance.csv',index=False)
    fig,ax=plt.subplots(figsize=(8,4));ax.bar([s.split('.')[0] for s in selected],effects);ax.set(ylabel='Descriptive between-label variance fraction',title='Association only: predictive feature importance is NOT established');save(fig,'feature_importance')
    fig,axes=plt.subplots(2,2,figsize=(9,7))
    for ax,f in zip(axes.flat,FAMILIES):
        matrix=np.array(calibration['features'][f]['validation_metrics']['whole_fish_confusion_matrix']);ax.imshow(matrix,cmap='Blues')
        for i in range(3):
            for j in range(3):ax.text(j,i,str(matrix[i,j]),ha='center',va='center')
        ax.set(title=f+' historical feature-only',xticks=range(3),yticks=range(3),xticklabels=['A','B','C'],yticklabels=['A','B','C'],xlabel='Predicted',ylabel='Export-declared label')
    fig.suptitle('Historical confusion matrices: target scope invalid for whole-fish inference')
    save(fig,'historical_confusion_matrices')
    for name,title in [('model_only_vs_fusion','Paired grading accuracy: seven variants'),('accuracy_vs_latency','Accuracy versus end-to-end processing latency'),('confusion_matrices','Updated whole-fish confusion matrices')]:
        fig,ax=plt.subplots(figsize=(9,3));ax.axis('off');ax.text(.5,.65,title,ha='center',fontsize=14)
        ax.text(.5,.3,'Not estimable: no verified whole-fish labels for the 10 inspections.\nReference records lack paired Model 2 predictions and verified specimen identities.\nNo invented accuracy, confusion counts, or per-variant end-to-end timing.',ha='center',va='center');save(fig,name)


def main():
    import pandas as pd
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--archive',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    for folder in ('graphs','visual_evidence'): (output/folder).mkdir(exist_ok=True)
    root=Path(__file__).resolve().parents[2];archive=ResearchArchive(args.archive)
    integrity=archive.verify()
    if integrity['failures']: raise ValueError('Archive integrity failed; see artifact manifest')
    write_json(output/'archive_integrity.json',integrity)
    write_json(output/'export_manifest.json',archive.manifest)
    current={p:hashlib.sha256((root/p).read_bytes()).hexdigest() if (root/p).is_file() else None for p in archive.manifest['implementation_sha256']}
    write_json(output/'implementation_comparison.json',{p:{'export_sha256':h,'v2_sha256':current[p],'matches':h==current[p]} for p,h in archive.manifest['implementation_sha256'].items()})
    calibration=archive.read_json('calibration/snapshots/configs__supporting_feature_calibration.json')
    write_json(output/'calibration_audit.json',{'owner_confirmed_label_scope':'independent_parts','promotion_allowed':False,
        'reason':'Part grades were declared whole-fish targets without an authorized mapping; statistical failures also remain.',
        'families':{f:{k:v for k,v in c.items() if k not in ['reference_records','validation_records','bins','class_reference_ranges','evidence_model']} for f,c in calibration['features'].items()}})
    frame,records=descriptive_references(archive,output);audit_annotation_targets(records,root,output)
    fish_rows,detailed,latency,cases=analyze_fish(archive,output)
    results=replay_ablations(cases)
    write_json(output/'ablation_results.json',results)
    pd.json_normalize(results,sep='.').to_csv(output/'ablation_results.csv',index=False)
    plots(output,frame,calibration,fish_rows,results)
    inventory=[]
    for folder in ('src','configs','frontend','tests'):
        for path in sorted((root/folder).rglob('*')):
            if path.is_file() and path.suffix in {'.py','.js','.html','.css','.json','.yaml'}:
                inventory.append({'path':str(path.relative_to(root)), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
    write_json(output/'repository_inventory.json',inventory)
    from src.evaluation.supporting_feature_report import write_reports
    write_reports(output,fish_rows,calibration,integrity,latency)
    archive.close()
    print(json.dumps({'output':str(output),'fish':len(fish_rows),'contributing':sum(r['contribution_applied_updated'] for r in fish_rows),'changed':sum(r['classification_changed'] for r in fish_rows),'artifacts_verified':integrity['verified_artifacts']}))


if __name__=='__main__':
    main()
