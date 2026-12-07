"""Reproducible, exploratory study of independently graded Body instances.

Only split-audited calibration/validation references are examined. No test
images are opened. Rectangle-prompted GrabCut masks are estimates, not new
ground truth. This script cannot promote a grading artifact.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

import cv2
import numpy as np

from src.evaluation.research_archive import ResearchArchive
from src.features.body_evidence import measure_body_evidence


SIZE_METRICS = ["body_max_width_to_extent", "body_median_width_to_extent",
                "body_p90_width_to_extent", "body_area_to_extent_squared"]
COLOR_METRICS = ["color.mean_value", "color.specular_ratio_proxy", "color.yellow_ratio_proxy",
                 "color.brown_ratio_proxy", "color.mean_saturation"]
TEXTURE_METRICS = ["texture.glcm_entropy", "texture.glcm_homogeneity", "texture.glcm_contrast",
                   "texture.lbp_nonuniform_ratio", "texture.mean_gradient_proxy"]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_body_records(archive, root):
    datasets, records, skipped = {}, [], Counter()
    for role in ("calibration_reference", "validation"):
        accepted, excluded = archive.records(role)
        skipped[role + "_split_excluded"] += len(excluded)
        for record in accepted:
            match = re.search(r"[\\/](train|valid|test)[\\/]_annotations.coco.json#annotations=([0-9,]+)", record.get("annotation_reference", ""))
            if not match:
                skipped["unresolved_annotation_reference"] += 1
                continue
            split, identifiers = match.groups()
            # A contradictory source split cannot make a test image available
            # for model selection merely by declaring a different research role.
            if split == "test":
                skipped["test_source_not_opened"] += 1
                continue
            if split not in datasets:
                folder = root / "Dried Fish Quality Grading.v7i.coco-segmentation" / split
                data = json.loads((folder / "_annotations.coco.json").read_text(encoding="utf-8"))
                datasets[split] = (folder, {a["id"]: a for a in data["annotations"]},
                                   {i["id"]: i for i in data["images"]}, {c["id"]: c["name"] for c in data["categories"]})
            folder, annotations, images, categories = datasets[split]
            parts = [annotations[int(i)] for i in identifiers.split(",") if int(i) in annotations]
            bodies = [a for a in parts if categories[a["category_id"]].endswith("_Body")]
            if len(bodies) != 1:
                skipped["requires_one_body_annotation"] += 1
                continue
            body = bodies[0]; label = categories[body["category_id"]]
            grade = "Rejected" if label.startswith("Rejected") else "Class " + label.split("_")[1]
            image = images[body["image_id"]]
            records.append({"record": record, "body": body, "grade": grade, "role": role,
                            "source_path": folder / image["file_name"], "image": image,
                            "key": f"{split}_{body['image_id']}_{body['id']}",
                            "source_group": record.get("capture_group") or image["file_name"],
                            "acquisition": record.get("acquisition_family") or "unknown"})
    # Exclude any linked capture identity spanning the two roles before looking
    # at measurements; no orientation of train/validation silently wins.
    roles = defaultdict(set)
    for row in records:
        for key in ("image_sha256", "pixel_sha256", "capture_group"):
            value = row["record"].get(key)
            if value: roles[(key, value)].add(row["role"])
    clean = []
    for row in records:
        if any(len(roles[(key, row["record"].get(key))]) > 1 for key in ("image_sha256", "pixel_sha256", "capture_group") if row["record"].get(key)):
            skipped["cross_role_source_identity"] += 1
        else: clean.append(row)
    return clean, dict(skipped)


def estimated_body_mask(image_bgr, bbox, parent_bbox=None):
    """Deterministic diagnostic segmentation; box never becomes foreground."""
    x, y, width, height = bbox
    h, w = image_bgr.shape[:2]
    left, top = max(0, int(np.floor(x))), max(0, int(np.floor(y)))
    right, bottom = min(w, int(np.ceil(x+width))), min(h, int(np.ceil(y+height)))
    # Segment the complete annotated fish extent first. Initializing GrabCut
    # with only the Body box incorrectly teaches it that the contiguous Head
    # and Tail are background of the same color as the Body.
    parent = parent_bbox or [left, top, right, bottom]
    pl,pt = max(0,int(np.floor(parent[0]))),max(0,int(np.floor(parent[1])))
    pr,pb = min(w,int(np.ceil(parent[2]))),min(h,int(np.ceil(parent[3])))
    bounds = [max(0, pl-8), max(0, pt-8), min(w, pr+8), min(h, pb+8)]
    a, b, c, d = bounds
    crop = image_bgr[b:d, a:c].copy()
    region = np.zeros(crop.shape[:2], bool)
    region[top-b:bottom-b, left-a:right-a] = True
    mask = np.zeros_like(region, dtype=np.uint8)
    rect = (pl-a, pt-b, pr-pl, pb-pt)
    if min(rect[2:]) < 3 or region.all():
        return crop, region, mask.astype(bool), bounds
    cv2.setRNGSeed(61206)
    cv2.grabCut(crop, mask, rect, np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_RECT)
    foreground = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)) & region
    return crop, region, foreground, bounds


def extract(records, output, *, segmentation_service=None):
    import pandas as pd
    output.mkdir(parents=True, exist_ok=True)
    masks = output / "estimated_body_masks"; masks.mkdir(exist_ok=True)
    by_image = defaultdict(list)
    for row in records: by_image[str(row["source_path"])].append(row)
    rows, examples = [], defaultdict(list)
    for number, (filename, instances) in enumerate(by_image.items()):
        image = cv2.imread(filename)
        if image is None:
            raise ValueError(f"Unavailable source image: {filename}")
        source_sha = hashlib.sha256(Path(filename).read_bytes()).hexdigest()
        sam_candidates={}
        if segmentation_service is not None:
            with segmentation_service.open_frame(image,source_sha) as session:
                for row in instances:
                    sam_candidates[row["key"]]=session.predict(row["key"],row["record"]["parent_bbox"])
        candidates = []
        for row in instances:
            expected = row["record"].get("image_sha256")
            if expected != source_sha:
                raise ValueError(f"Source bytes differ from audited export: {filename}")
            if segmentation_service is None:
                crop, region, foreground, bounds = estimated_body_mask(image, row["body"]["bbox"], row["record"]["parent_bbox"])
            else:
                x,y,w,h=row["body"]["bbox"];ih,iw=image.shape[:2]
                left,top=max(0,int(np.floor(x))),max(0,int(np.floor(y)))
                right,bottom=min(iw,int(np.ceil(x+w))),min(ih,int(np.ceil(y+h)))
                bounds=[max(0,left-8),max(0,top-8),min(iw,right+8),min(ih,bottom+8)]
                a,b,c,d=bounds;crop=image[b:d,a:c].copy();region=np.zeros(crop.shape[:2],bool)
                region[top-b:bottom-b,left-a:right-a]=True
                native=sam_candidates[row["key"]].get("mask")
                foreground=(native[b:d,a:c]&region) if isinstance(native,np.ndarray) else np.zeros_like(region)
            full = np.zeros(image.shape[:2], bool)
            a,b,c,d = bounds; full[b:d,a:c] = foreground
            candidates.append((row, crop, region, foreground, bounds, full))
        # All annotated bodies in this image, including those outside exported
        # references, can own pixels. Their rectangles conservatively withhold
        # disputed samples; rectangles never supply positive tissue evidence.
        annotation_path = Path(filename).parent / "_annotations.coco.json"
        data = json.loads(annotation_path.read_text(encoding="utf-8"))
        category_names = {c["id"]:c["name"] for c in data["categories"]}
        all_bodies = [a for a in data["annotations"] if a["image_id"] == instances[0]["body"]["image_id"] and category_names[a["category_id"]].endswith("_Body")]
        for row, crop, region, foreground, bounds, full in candidates:
            a,b,c,d = bounds
            excluded_full = np.zeros(image.shape[:2], bool)
            for neighbor in all_bodies:
                if neighbor["id"] == row["body"]["id"]: continue
                x,y,w,h = neighbor["bbox"]
                excluded_full[max(0,int(y)):min(image.shape[0],int(np.ceil(y+h))), max(0,int(x)):min(image.shape[1],int(np.ceil(x+w)))] = True
            excluded = excluded_full[b:d,a:c]
            evidence = measure_body_evidence(crop[..., ::-1], foreground, region, excluded_mask=excluded,
                metadata={"body_region_source":"independent_body_annotation_rectangle", "ownership_validated":False})
            owned = foreground & ~excluded
            n, components, stats, _ = cv2.connectedComponentsWithStats(owned.astype(np.uint8))
            largest_fraction = float(stats[1:, cv2.CC_STAT_AREA].max() / owned.sum()) if owned.any() else 0.
            blockers = []
            if int(owned.sum()) < 128: blockers.append("fewer_than_128_native_body_pixels")
            if largest_fraction < .98: blockers.append("fragmented_body_foreground")
            if (foreground & excluded).any(): blockers.append("neighbor_pixels_removed_from_body_extent")
            # Engineering screening only. No successful mask is called reviewed.
            cv2.imwrite(str(masks / (row["key"] + ".png")), owned.astype(np.uint8)*255)
            item = {"instance_id":row["key"], "record_id":row["record"]["research_record_id"],
                    "role":row["role"], "body_grade":row["grade"], "source_group":row["source_group"],
                    "acquisition":row["acquisition"], "source_image":filename, "source_sha256":source_sha,
                    "crop_bounds":json.dumps(bounds), "mask_path":str(Path("estimated_body_masks")/(row["key"]+".png")),
                    "measurement_status":evidence["status"], "body_mask_reviewed":False,
                    "mask_backend":"mobilesam_experimental" if segmentation_service else "grabcut_whole_parent",
                    "physical_specimen_identity_verified":False, "body_pixels":int(owned.sum()),
                    "neighbor_pixels_withheld":int((foreground & excluded).sum()),
                    "largest_component_fraction":largest_fraction,
                    "comparison_eligible":not blockers,"measurement_blockers":";".join(blockers),
                    "opening_candidate_count":evidence.get("belly_openings",{}).get("candidate_count"),
                    **evidence.get("values",{})}
            # Original complete-silhouette ratios are a separate family. They
            # must never be presented as independent Body measurements.
            for family in ("size", "color", "texture"):
                entry=row["record"].get("features",{}).get(family,{})
                if entry.get("measurement_reliable") is True:
                    for key,value in entry.get("raw_measurements",{}).items():
                        if isinstance(value,(int,float)) and not isinstance(value,bool) and np.isfinite(value):
                            item["export_whole."+family+"."+key]=value
            rows.append(item)
            if row["role"] == "calibration_reference":
                examples[row["grade"]].append((row["key"],row["source_group"], crop, owned, evidence))
        if number % 50 == 0: print(f"Body extraction: {number+1}/{len(by_image)} images",flush=True)
    frame = pd.DataFrame(rows); frame.to_csv(output/"body_measurements.csv",index=False)
    for grade, entries in examples.items():
        # Fixed-seed selection across distinct captures, without selecting on
        # outcomes, width, brightness, or apparent defects.
        rng=np.random.default_rng(61206); order=rng.permutation(len(entries)); chosen=[]; groups=set()
        for index in order:
            entry=entries[index]
            if entry[1] in groups: continue
            chosen.append(entry);groups.add(entry[1])
            if len(chosen)==12:break
        sheet=np.full((len(chosen)//4*250+(250 if len(chosen)%4 else 0),1000,3),245,np.uint8)
        for i,(key,group,crop,mask,evidence) in enumerate(chosen):
            tile=crop.copy(); contours,_=cv2.findContours(mask.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(tile,contours,-1,(0,210,0),1)
            for line in (evidence.get("geometry",{}).get("width_axis"),evidence.get("geometry",{}).get("representative_width_axis")):
                if line: cv2.line(tile,tuple(np.rint(line[0]).astype(int)),tuple(np.rint(line[1]).astype(int)),(0,170,255),1)
            scale=min(240/tile.shape[1],200/tile.shape[0]);tile=cv2.resize(tile,None,fx=scale,fy=scale)
            y=(i//4)*250+22;x=(i%4)*250+5
            sheet[y:y+tile.shape[0],x:x+tile.shape[1]]=tile
            cv2.putText(sheet,key,(x,y-5),cv2.FONT_HERSHEY_SIMPLEX,.42,(20,20,20),1)
            ratio=evidence.get("values",{}).get("body_median_width_to_extent")
            cv2.putText(sheet,f"median W / Body L: {ratio:.3f}" if ratio else "unavailable",(x,(i//4)*250+240),cv2.FONT_HERSHEY_SIMPLEX,.38,(20,20,20),1)
        cv2.imwrite(str(output/(grade.replace(" ","_")+"_body_contact_sheet.png")),sheet)
        write_json(output/(grade.replace(" ","_")+"_contact_index.json"),[{"instance_id":e[0],"source_group":e[1]} for e in chosen])
    return frame


def score(y, predictions):
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix
    return {"n":len(y),"accuracy":float(accuracy_score(y,predictions)),
            "balanced_accuracy":float(balanced_accuracy_score(y,predictions)),
            "macro_f1":float(f1_score(y,predictions,average="macro",zero_division=0)),
            "confusion_matrix":confusion_matrix(y,predictions,labels=sorted(set(y))).tolist(),
            "classes":sorted(set(y))}


def grouped_uncertainty(truth, prediction, groups):
    """Descriptive source bootstrap; not specimen independence proof."""
    from sklearn.metrics import balanced_accuracy_score
    truth=np.asarray(truth);prediction=np.asarray(prediction);groups=np.asarray(groups)
    unique=np.unique(groups);rng=np.random.default_rng(61206);values=[]
    for _ in range(1000):
        sampled=rng.choice(unique,len(unique),replace=True)
        indices=np.concatenate([np.flatnonzero(groups==group) for group in sampled])
        if len(np.unique(truth[indices]))<2:continue
        values.append(float(balanced_accuracy_score(truth[indices],prediction[indices])))
    return {"method":"source-group bootstrap, 1000 draws; single-class draws omitted",
            "valid_draws":len(values),"balanced_accuracy_ci95":np.quantile(values,[.025,.975]).tolist() if values else None}


def grouped_comparisons(frame, output):
    import pandas as pd
    from sklearn.model_selection import GroupKFold
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    groups={"ratio:"+key:[key] for key in SIZE_METRICS}
    groups.update({"brightness_only":["color.mean_value"],"sheen_only":["color.specular_ratio_proxy"],
                   "color":COLOR_METRICS,"texture":TEXTURE_METRICS,"body_size_color_texture":SIZE_METRICS+COLOR_METRICS+TEXTURE_METRICS})
    # One shared complete-case cohort for a fair descriptor comparison.
    cohort=frame[frame.body_grade.isin(["Class A","Class B","Class C"]) & frame.comparison_eligible.eq(True)].dropna(subset=SIZE_METRICS+COLOR_METRICS+TEXTURE_METRICS)
    train=cohort[cohort.role=="calibration_reference"].copy(); validation=cohort[cohort.role=="validation"].copy()
    results=[];predictions=[]
    y=(train.body_grade=="Class C").astype(int).to_numpy()
    group=train.source_group.to_numpy(); cv=GroupKFold(min(5,len(set(group))))
    for name, features in groups.items():
        model=DecisionTreeClassifier(max_depth=1,class_weight="balanced",random_state=61206) if name.startswith("ratio:") else make_pipeline(StandardScaler(),LogisticRegression(class_weight="balanced",max_iter=1000,random_state=61206))
        x=train[features].to_numpy();out=np.zeros(len(train),int)
        for fit,hold in cv.split(x,y,group): model.fit(x[fit],y[fit]);out[hold]=model.predict(x[hold])
        model.fit(x,y)
        result={"configuration":name,"features":features,"target":"independent Body Class C versus A/B; Rejected excluded",
                "grouped_training_oof":score(y.tolist(),out.tolist()),"validated_for_grading":False}
        if name.startswith("ratio:"):
            result["training_only_threshold"]=float(model.tree_.threshold[0]) if model.tree_.node_count>1 else None
            result["greater_than_threshold_predicts_C"]=bool(model.predict([[train[features[0]].max()+1]])[0])
        if len(validation):
            pred=model.predict(validation[features].to_numpy())
            truth=(validation.body_grade=="Class C").astype(int).to_numpy()
            result["fixed_validation"]=score(truth.tolist(),pred.tolist())
            result["fixed_validation_uncertainty"]=grouped_uncertainty(truth,pred,validation.source_group.to_numpy())
            result["fixed_validation"]["uncalibrated_candidate_brier"]=float(np.mean((model.predict_proba(validation[features].to_numpy())[:,list(model.classes_).index(1)]-truth)**2))
            all_count=int(((frame.role=="validation") & frame.body_grade.isin(["Class A","Class B","Class C"])).sum())
            result["all_eligible_validation"]={"n":all_count,"measured_n":len(validation),
                "measurement_coverage":len(validation)/all_count,
                "accuracy_counting_missing_as_incorrect":float(np.count_nonzero(pred==truth)/all_count),
                "measurement_abstention_rate":1-len(validation)/all_count}
            for instance,truth,p in zip(validation.instance_id,validation.body_grade,pred):
                predictions.append({"instance_id":instance,"configuration":name,"body_grade":truth,"prediction_C_vs_AB":int(p)})
        acquisition_results=[]
        for acquisition in sorted(train.acquisition.unique()):
            held=(train.acquisition==acquisition).to_numpy(); fit=~held
            if len(set(y[fit]))<2 or not held.any():continue
            model.fit(x[fit],y[fit]); acquisition_results.append({"held_acquisition":str(acquisition),**score(y[held].tolist(),model.predict(x[held]).tolist())})
        result["training_acquisition_holdouts"]=acquisition_results
        results.append(result)
    ratios=[r for r in results if r["configuration"].startswith("ratio:")]
    chosen=max(ratios,key=lambda r:r["grouped_training_oof"]["balanced_accuracy"])
    width_chosen=max(ratios[:3],key=lambda r:r["grouped_training_oof"]["balanced_accuracy"])
    multiclass=[]
    for name,features in (("color",COLOR_METRICS),("texture",TEXTURE_METRICS),("body_size_color_texture",SIZE_METRICS+COLOR_METRICS+TEXTURE_METRICS)):
        model=make_pipeline(StandardScaler(),LogisticRegression(class_weight="balanced",max_iter=1000,random_state=61206))
        x=train[features].to_numpy();target=train.body_grade.to_numpy();out=np.empty(len(train),dtype=object)
        for fit,hold in cv.split(x,target,group):model.fit(x[fit],target[fit]);out[hold]=model.predict(x[hold])
        model.fit(x,target);pred=model.predict(validation[features].to_numpy())
        multiclass.append({"configuration":name,"target":"independent Body A/B/C, not defect severity",
             "grouped_training_oof":score(target.tolist(),out.tolist()),
             "fixed_validation":score(validation.body_grade.tolist(),pred.tolist()),"validated_for_grading":False})
    result={"schema_version":"exploratory_body_candidates_v1","approved":False,"runtime_installable":False,
            "selection_rule":"Highest source-grouped training OOF balanced accuracy among four predeclared Body ratios; validation never selects threshold or ratio",
            "selected_ratio":chosen,"selected_width_ratio":width_chosen,"comparisons":results,
            "three_class_comparisons":multiclass,"train_n":len(train),"validation_n":len(validation),
            "train_source_groups":train.source_group.nunique(),"validation_source_groups":validation.source_group.nunique(),
            "source_role_counts":frame.groupby(["role","body_grade"]).size().to_dict().__str__(),
            "train_acquisitions":dict(Counter(train.acquisition)),"validation_acquisitions":dict(Counter(validation.acquisition)),
            "coverage_by_body_grade":[{"role":role,"body_grade":grade,"all_instances":len(group),
                 "complete_comparison_instances":int(group.instance_id.isin(cohort.instance_id).sum()),
                 "coverage":float(group.instance_id.isin(cohort.instance_id).mean())} for (role,grade),group in frame.groupby(["role","body_grade"])],
            "exclusions":{"non_ABC_or_incomplete_measurements":len(frame)-len(cohort)},
            "limitations":["No reviewed Body tissue masks or specimen identities; source groups are not guaranteed independent fish",
                           "Class C does not identify normal width, belly defect cause, brightness cause, or texture severity",
                           "No comparison with Model 2 on verified whole-fish labels; no incremental grading benefit established",
                           "PCA Body extent is a straight-axis measurement; curvature and annotation endpoint conventions affect ratios",
                           "GrabCut and live MobileSAM are different segmentation sources; thresholds cannot transfer without validation",
                           "No held-out test images or measurements opened; acquisition and lighting are not randomized"]}
    write_json(output/"candidate_ratio_and_comparisons.json",result)
    pd.DataFrame(predictions).to_csv(output/"validation_candidate_predictions.csv",index=False)
    return result


def plots_and_report(frame, result, output, skipped):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    metrics=SIZE_METRICS+COLOR_METRICS+TEXTURE_METRICS
    rows=[]
    for (role,grade), group in frame[frame.comparison_eligible.eq(True)].groupby(["role","body_grade"]):
        for metric in metrics:
            values=group[metric].dropna()
            if not len(values):continue
            q1,q3=values.quantile([.25,.75])
            rows.append({"role":role,"body_grade":grade,"metric":metric,"n":len(values),"mean":values.mean(),"median":values.median(),"std":values.std(),"q25":q1,"q75":q3,"iqr":q3-q1})
    pd.DataFrame(rows).to_csv(output/"body_grade_statistics.csv",index=False)
    train=frame[(frame.role=="calibration_reference") & frame.comparison_eligible.eq(True)]
    fig,axes=plt.subplots(2,4,figsize=(17,8))
    displayed=SIZE_METRICS+["color.mean_value","color.specular_ratio_proxy","texture.glcm_entropy","texture.glcm_homogeneity"]
    grades=["Class A","Class B","Class C","Rejected"]
    for ax,metric in zip(axes.flat,displayed):
        ax.boxplot([train.loc[train.body_grade==g,metric].dropna() for g in grades],tick_labels=grades,showfliers=False)
        ax.set_title(metric.replace("body_", "").replace("color.","").replace("texture.",""),fontsize=9)
    fig.suptitle("Independently annotated Body grades; estimated masks; calibration partition only")
    fig.tight_layout();fig.savefig(output/"body_distributions.png",dpi=150);plt.close(fig)
    corr=train[metrics].corr(method="spearman");corr.to_csv(output/"body_feature_correlations.csv")
    fig,ax=plt.subplots(figsize=(12,11));im=ax.imshow(corr,vmin=-1,vmax=1,cmap="coolwarm")
    ax.set_xticks(range(len(metrics)),metrics,rotation=90,fontsize=8);ax.set_yticks(range(len(metrics)),metrics,fontsize=8)
    fig.colorbar(im,ax=ax);fig.tight_layout();fig.savefig(output/"body_correlation_heatmap.png",dpi=130);plt.close(fig)
    comparisons=result["comparisons"]
    fig,ax=plt.subplots(figsize=(12,5));x=np.arange(len(comparisons))
    ax.bar(x-.18,[r["grouped_training_oof"]["balanced_accuracy"] for r in comparisons],.36,label="Source-grouped train OOF")
    ax.bar(x+.18,[r.get("fixed_validation",{}).get("balanced_accuracy",np.nan) for r in comparisons],.36,label="Fixed validation")
    ax.axhline(.5,color="gray",linestyle="--");ax.set_ylim(0,1);ax.set_xticks(x,[r["configuration"].replace("ratio:body_","") for r in comparisons],rotation=35,ha="right",fontsize=8)
    ax.set_ylabel("Body C vs A/B balanced accuracy");ax.set_title("Exploratory descriptors; no whole-fish fusion benefit demonstrated");ax.legend();fig.tight_layout();fig.savefig(output/"body_candidate_comparison.png",dpi=150);plt.close(fig)
    selected=result["selected_ratio"]
    lines=["BODY FEATURE STUDY — 2026-12-06", "",f"Audited source rows: {len(frame)}; exclusions: {skipped}",
           f"Shared ABC comparison cohort: {result['train_n']} calibration / {result['validation_n']} validation.",
           "Targets come directly from each Body annotation; Head/Tail labels are never substituted.",
           "Masks: deterministic whole-parent rectangle-prompted GrabCut, then restricted to Body window; 3 iterations, seed 61206, native pixels; all neighbor Body boxes withheld.",
           "Comparison screen: at least 128 Body pixels, >=98% in largest connected component, and no neighbor-removal truncation. These are engineering screens, not quality thresholds or independent mask validation.",
           "Green contact-sheet outlines are estimated foreground; orange lines are measured perpendicular sections.",
           "No examples have been relabeled. Contact sheets use a fixed-seed sample of distinct calibration captures.", "",
           f"Exploratory ratio selected on grouped training only: {selected['configuration']}",
           f"Training-only threshold: {selected.get('training_only_threshold')}; greater predicts C: {selected.get('greater_than_threshold_predicts_C')}",
           f"Grouped training: {selected['grouped_training_oof']}", f"Fixed validation: {selected.get('fixed_validation')}",
           "This candidate is stored with approved=false and cannot be loaded as a runtime grading artifact.",
           "A larger Body ratio is a shape descriptor, not a defect or automatic rejection. Size does not measure physical size without camera calibration.",
           "", "Belly opening implementation measures enclosed segmentation voids separately from thin surface crack candidates.",
           "It excludes ownership cuts and never confirms a defect or establishes an intact belly from zero proposals.",
           "Real tears, exposed tissue and normal processing openings need localized, reviewed positive/negative annotations.",
           "Bright/shiny pixels and surface texture remain measurable descriptors; they do not independently establish Class C or flawless tissue.",
           "", "POLICY: owner approved Body 60%, Head 25%, Tail 15%. This is an operating policy, not an empirical optimum.",
           "Optional Tail is renormalized away when absent; essential anatomy and rejection safeguards remain active.", "", "LIMITATIONS", *result["limitations"]]
    (output/"findings.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    write_json(output/"admission_audit.json",{"exclusions":skipped,"held_out_test_opened":False,"production_calibration_promoted":False})
    width=result["selected_width_ratio"]
    val_total=sum(row["all_instances"] for row in result["coverage_by_body_grade"] if row["role"]=="validation" and row["body_grade"]!="Rejected")
    interpretation=["IMPLEMENTATION AND INTERPRETATION", "",
        "The approved 60% Body / 25% Head / 15% Tail policy is active in configuration 4.2.",
        "Live Body diagnostics now extract masked size, color and texture and expose separate enclosed-opening proposals. None is falsely marked calibrated.", "",
        f"Best width-ratio candidate on grouped training: {width['configuration']}.",
        f"Training balanced accuracy: {width['grouped_training_oof']['balanced_accuracy']:.4f}; fixed validation: {width['fixed_validation']['balanced_accuracy']:.4f}.",
        "No width cutoff demonstrated reliable transfer. The selected exploratory threshold is retained for audit, not installed.",
        f"Only {result['validation_n']} of {val_total} validation A/B/C Body instances have complete screened measurements.",
        "Successful measurements are strongly enriched for Class A. Complete-case accuracy must not be generalized to all fish.",
        "The reported all-eligible accuracy counts missing measurements as incorrect; these are descriptor predictions, not production grades.",
        "Color and sheen show promising associations on the measured subset. They still need reviewed masks and source-separated validation before grade influence.",
        "Visual examination found reflective silver surfaces in A, B and C crops. C examples include broad yellowish bodies, but broadness and brightness are not unique grade labels.",
        "Texture entropy overlaps between B and C. Independent part grades do not establish an ordered flawless / damaged / wrecked texture ground truth.",
        "The retained training cohort has only one acquisition family, so leave-acquisition-out training validation cannot be estimated.",
        "There are no localized expert belly-hole labels in this study. Enclosed mask voids remain candidates; open tears, exposed flesh and filled-in holes can be missed.", "",
        "Needed annotations: native Body tissue masks and consistent endpoints; normal-broad C versus damaged C attributes; localized holes/tears versus acceptable processing openings; verified texture severity; exposure/specular controls; physical specimen IDs across independent captures.",
        "Do not infer physical size, defective tissue or a whole-fish ground-truth label from the available part annotations.",
        "No neural-model weights or original exported events were changed. The separate ten-fish policy replay is not a new inference run or accuracy evaluation."]
    (output/"interpretation.txt").write_text("\n".join(interpretation)+"\n",encoding="utf-8")
    import html
    document='<!doctype html><html lang="en"><meta charset="utf-8"><title>Body feature study</title><style>body{font:16px/1.55 system-ui;max-width:1100px;margin:30px auto;padding:20px;color:#17343a}img{max-width:100%}pre{white-space:pre-wrap}a{color:#087184}</style><h1>Body feature study</h1><pre>'+html.escape("\n".join(interpretation))+'</pre>'
    for filename in ("body_candidate_comparison.png","body_distributions.png","body_correlation_heatmap.png","Class_A_body_contact_sheet.png","Class_B_body_contact_sheet.png","Class_C_body_contact_sheet.png","Rejected_body_contact_sheet.png"):
        document+=f'<h2>{html.escape(filename)}</h2><img src="{filename}" alt="{html.escape(filename)}">'
    document+='<p><a href="candidate_ratio_and_comparisons.json">Candidate metrics, uncertainty and coverage</a> · <a href="body_measurements.csv">All measurements</a> · <a href="body_weight_policy_replay.json">Ten-fish policy replay</a> · <a href="qa_log.txt">Full QA log</a></p></html>'
    (output/"report.html").write_text(document,encoding="utf-8")


def replay_weight_policy(archive, output):
    """Score-policy replay only; keep mandatory recorded holds and events intact."""
    import pandas as pd
    from src.inference.grading_engine import load_grading_config
    from src.inference.grading_policy import FishGradingInput, grade_fish
    policy=load_grading_config().to_policy();rows=[]
    for name in archive.zip.namelist():
        if not name.endswith("/recorded_ai_event.json"):continue
        event=archive.read_json(name);analysis=event["analysis"];parts=analysis.get("part_results",{})
        quality=analysis.get("frame_quality",{});temporal=analysis.get("temporal_stability",{})
        verdict=grade_fish(FishGradingInput(
            part_scores={part:data.get("grade_evidence",{}) for part,data in parts.items()},
            presence_confidence={part:data.get("presence_confidence",0) for part,data in parts.items()},
            observation_count=analysis.get("observation_count",1),temporal_ready=temporal.get("ready",True),
            parent_usable=quality.get("parent_usable",True),association_status=quality.get("association_status"),
            model2_available=quality.get("model2_available",True),out_of_frame=quality.get("out_of_frame",False)),policy)
        old=analysis.get("final_grade") or "Ungraded"
        mandatory=[reason for reason in analysis.get("reason_codes",[]) if reason.startswith("UG_") and reason not in {"UG_LOW_GRADE_SUPPORT","UG_LOW_MARGIN"}]
        after="Rejected" if old=="Rejected" else "Ungraded" if mandatory else verdict.final_grade or "Ungraded"
        rows.append({"fish_id":event.get("id"),"recorded_grade":old,"replayed_grade":after,
            "classification_changed":old!=after,"recorded_support":analysis.get("final_support"),
            "replayed_top_support":verdict.top_support,"replayed_top_grade":verdict.top_grade,
            "configured_part_weights":policy.to_dict()["part_weights"],"effective_part_weights":verdict.effective_weights,
            "combined_scores":verdict.weighted_scores,"preserved_mandatory_holds":mandatory,
            "policy_reasons":list(verdict.reason_codes),"supporting_features_applied":False,
            "scope":"Frozen part-score policy replay; no neural inference or accuracy claim"})
    write_json(output/"body_weight_policy_replay.json",rows)
    pd.DataFrame(rows).to_csv(output/"body_weight_policy_replay.csv",index=False)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--archive",required=True,type=Path);parser.add_argument("--output",required=True,type=Path);parser.add_argument("--reuse-measurements",action="store_true")
    args=parser.parse_args();root=Path(__file__).resolve().parents[2];args.output.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1)
    archive=ResearchArchive(args.archive)
    try:
        records,skipped=load_body_records(archive,root)
        if args.reuse_measurements:
            import pandas as pd
            frame=pd.read_csv(args.output/"body_measurements.csv")
        else:frame=extract(records,args.output)
        results=grouped_comparisons(frame,args.output);plots_and_report(frame,results,args.output,skipped)
        replay_weight_policy(archive,args.output)
        print(json.dumps({"rows":len(frame),"selected_ratio":results["selected_ratio"],"skipped":skipped},indent=2))
    finally:archive.close()


if __name__=="__main__":main()
