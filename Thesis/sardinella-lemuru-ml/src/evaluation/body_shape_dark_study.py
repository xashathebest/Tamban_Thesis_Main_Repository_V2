"""Source-grouped Body shape/dark-pixel experiments on frozen part labels.

Uses existing MobileSAM weights; no model training, relabeling, test-image
access, or production feature promotion. The reused validation partition is
development validation, never a fresh held-out test.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict
import hashlib
import html
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from src.data_pipeline.audit.near_duplicates import find_near_duplicate_groups, _UnionFind
from src.evaluation.body_feature_study import load_body_records, extract, score, grouped_uncertainty, write_json
from src.evaluation.research_archive import ResearchArchive
from src.features.body_evidence import measure_body_evidence


SHAPE=["body_central_to_shoulders_ratio","body_positive_bulge_area_fraction",
       "body_max_side_bulge_to_shoulder_width","body_side_straightness_residual"]
DARK=["dark.dark_fraction","dark.largest_dark_component_fraction",
      "dark.mean_dark_to_body_contrast","dark.dark_light_mean_separation"]
TARGETS=("Body_C_vs_AB","Body_B_vs_A","Rejected_Body_vs_ABC")


def group_sources(records, root, output):
    """Conservative transitive grouping; similarity never proves specimen ID."""
    paths=sorted({str(r["source_path"].relative_to(root)) for r in records})
    union=_UnionFind(paths);identities={};by_path={str(r["source_path"].relative_to(root)):r for r in records}
    for row in records:
        path=str(row["source_path"].relative_to(root))
        for field in ("image_sha256","pixel_sha256","capture_group"):
            value=row["record"].get(field)
            if not value:continue
            key=(field,value)
            if key in identities:union.union(path,identities[key])
            else:identities[key]=path
    inventory=[{"image_path":path,"valid":"true","class":"independent_parts",
                "hash":by_path[path]["record"]["image_sha256"]} for path in paths]
    matches=find_near_duplicate_groups(root,inventory)
    for row in matches.rows:union.union(row["image_path"],row["canonical_image"])
    components=defaultdict(list)
    for path in paths:components[union.find(path)].append(path)
    names={path:"capture_cluster_"+hashlib.sha256("\n".join(sorted(members)).encode()).hexdigest()[:16]
           for members in components.values() for path in members}
    roles=defaultdict(set)
    for row in records:roles[names[str(row["source_path"].relative_to(root))]].add(row["role"])
    kept=[];audit=[]
    for row in records:
        group=names[str(row["source_path"].relative_to(root))];conflict=len(roles[group])>1
        audit.append({"instance_id":row["key"],"role":row["role"],"capture_cluster":group,
                      "original_capture":row["source_group"],"excluded_cross_role_cluster":conflict})
        if not conflict:kept.append({**row,"source_group":group})
    pd.DataFrame(audit).to_csv(output/"source_group_admission.csv",index=False)
    write_json(output/"duplicate_audit.json",{**asdict(matches),"connected_source_groups":len(components),
        "excluded_records":len(records)-len(kept),"admitted_records":len(kept),"test_images_opened":False,
        "interpretation":"Exact hashes, original capture names and conservative perceptual similarities grouped transitively. Similarity does not identify the same fish across different poses; physical specimen identity remains unknown."})
    return kept


def evaluate(frame, output):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier
    bundles={"middle_vs_shoulders":[SHAPE[0]],"bulge_area":[SHAPE[1]],"side_bulge":[SHAPE[2]],
             "side_straightness":[SHAPE[3]],"all_shape":SHAPE,"dark_pixel_regions":DARK,
             "absolute_dark_pixels":["color.dark_patch_ratio_proxy"],
             "shape_plus_dark":SHAPE+DARK}
    results=[];predictions=[]
    for target in TARGETS:
        eligible=frame if target.startswith("Rejected") else frame[frame.body_grade.isin(["Class A","Class B","Class C"])]
        if target=="Body_B_vs_A":eligible=eligible[eligible.body_grade.isin(["Class A","Class B"])]
        cohort=eligible[eligible.comparison_eligible.eq(True)].dropna(subset=SHAPE+DARK+["color.dark_patch_ratio_proxy"])
        train=cohort[cohort.role=="calibration_reference"];val=cohort[cohort.role=="validation"]
        positive="Rejected" if target.startswith("Rejected") else "Class B" if target=="Body_B_vs_A" else "Class C"
        y=(train.body_grade==positive).astype(int).to_numpy();truth=(val.body_grade==positive).astype(int).to_numpy()
        acquisition_table=pd.crosstab(train.acquisition,train.body_grade).to_dict(orient="index")
        mixed_acquisitions=sum(len(set((group.body_grade==positive).astype(int)))==2 for _,group in train.groupby("acquisition"))
        if len(set(y))<2 or len(set(truth))<2 or train.source_group.nunique()<2:
            results.append({"target":target,"status":"insufficient_grouped_class_coverage"});continue
        cv=GroupKFold(min(5,train.source_group.nunique()))
        all_validation=int((eligible.role=="validation").sum())
        for name,features in bundles.items():
            model=DecisionTreeClassifier(max_depth=1,class_weight="balanced",random_state=61206) if len(features)==1 else make_pipeline(StandardScaler(),LogisticRegression(class_weight="balanced",max_iter=1000,random_state=61206))
            x=train[features].to_numpy();out=np.zeros(len(train),int)
            for fit,hold in cv.split(x,y,train.source_group):
                if len(set(y[fit]))<2:raise ValueError("A grouped fitting fold has no positive/negative contrast.")
                model.fit(x[fit],y[fit]);out[hold]=model.predict(x[hold])
            model.fit(x,y);pred=model.predict(val[features].to_numpy())
            row={"target":target,"configuration":name,"features":features,"train_n":len(train),"validation_n":len(val),
                 "training_grouped_oof":score(y.tolist(),out.tolist()),"development_validation":score(truth.tolist(),pred.tolist()),
                 "validation_uncertainty":grouped_uncertainty(truth,pred,val.source_group.to_numpy()),
                 "all_validation_n":all_validation,"measurement_coverage":len(val)/all_validation,
                 "accuracy_missing_as_incorrect":float((pred==truth).sum()/all_validation),
                 "training_capture_clusters":train.source_group.nunique(),"validation_capture_clusters":val.source_group.nunique(),
                 "training_acquisition_by_grade":acquisition_table,
                 "training_acquisitions_containing_both_target_classes":mixed_acquisitions,
                 "grade_and_acquisition_confounded":mixed_acquisitions==0,
                 "approved_for_grading":False,"mask_ownership_independently_validated":False}
            if len(features)==1:
                row["training_only_threshold"]=float(model.tree_.threshold[0]) if model.tree_.node_count>1 else None
                row["higher_value_predicts_positive"]=bool(model.predict([[train[features[0]].max()+1]])[0])
            results.append(row)
            for key,prediction,actual in zip(val.instance_id,pred,truth):predictions.append({"instance_id":key,"target":target,"configuration":name,"truth":int(actual),"prediction":int(prediction)})
    selections=[]
    for target in TARGETS:
        choices=[r for r in results if r["target"]==target and r.get("configuration") in {"middle_vs_shoulders","bulge_area","side_bulge","side_straightness"}]
        if choices:selections.append(max(choices,key=lambda r:r["training_grouped_oof"]["balanced_accuracy"]))
    write_json(output/"comparisons.json",{"results":results,"selected_shape_candidates":selections,
        "selection_rule":"Highest grouped training OOF balanced accuracy among four predeclared shape descriptors; validation does not choose thresholds.",
        "production_calibration_promoted":False,"validation_partition_reused":True,"held_out_test_opened":False})
    pd.DataFrame(predictions).to_csv(output/"validation_predictions.csv",index=False)
    return results,selections


def report(frame, results, selections, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    train=frame[(frame.role=="calibration_reference") & frame.comparison_eligible.eq(True)]
    grades=["Class A","Class B","Class C","Rejected"]
    stats=[]
    for (role,grade),group in frame[frame.comparison_eligible.eq(True)].groupby(["role","body_grade"]):
        for key in SHAPE+DARK:
            v=group[key].dropna()
            if len(v):stats.append({"role":role,"grade":grade,"metric":key,"n":len(v),"mean":v.mean(),"median":v.median(),"std":v.std(),"q25":v.quantile(.25),"q75":v.quantile(.75)})
    pd.DataFrame(stats).to_csv(output/"shape_dark_distributions.csv",index=False)
    fig,axes=plt.subplots(2,4,figsize=(17,8))
    for ax,key in zip(axes.flat,SHAPE+DARK):
        ax.boxplot([train.loc[train.body_grade==grade,key].dropna() for grade in grades],tick_labels=grades,showfliers=False)
        ax.set_title(key.replace("body_","").replace("dark.",""),fontsize=9)
    fig.suptitle("Calibration partition only; independently graded Body labels; MobileSAM masks unreviewed")
    fig.tight_layout();fig.savefig(output/"shape_dark_distributions.png",dpi=150);plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(18,5))
    for ax,target in zip(axes,TARGETS):
        subset=[r for r in results if r["target"]==target and "configuration" in r];x=np.arange(len(subset))
        ax.bar(x-.18,[r["training_grouped_oof"]["balanced_accuracy"] for r in subset],.36,label="Grouped training")
        ax.bar(x+.18,[r["development_validation"]["balanced_accuracy"] for r in subset],.36,label="Development validation")
        ax.set_xticks(x,[r["configuration"] for r in subset],rotation=45,ha="right",fontsize=8);ax.set_ylim(0,1);ax.axhline(.5,color="gray",linestyle="--");ax.set_title(target);ax.legend()
    fig.tight_layout();fig.savefig(output/"shape_dark_comparison.png",dpi=150);plt.close(fig)
    # Deterministic visual audit, without selecting on success or agreement.
    for grade in grades:
        sample=frame[(frame.body_grade==grade)&(frame.role=="calibration_reference")].drop_duplicates("source_group").sample(n=min(8,train[train.body_grade==grade].source_group.nunique()),random_state=61206)
        sheet=np.full((len(sample)*190,750,3),245,np.uint8)
        for index,row in enumerate(sample.to_dict("records")):
            a,b,c,d=json.loads(row["crop_bounds"]);rgb=cv2.imread(row["source_image"])[b:d,a:c,::-1].copy();mask=cv2.imread(str(output/row["mask_path"]),0)>0
            evidence=measure_body_evidence(rgb,mask,np.ones_like(mask))
            display=rgb[...,::-1].copy();dark=np.zeros(mask.shape,np.uint8)
            for y,x,length in evidence.get("dark_regions",{}).get("binary_mask",{}).get("runs",[]):dark[y,x:x+length]=1
            overlay=display.copy();overlay[dark>0]=(80,30,235)
            for section in evidence.get("geometry",{}).get("shape_measurement_axes",[]):
                line=np.rint(section["axis"]).astype(int)
                cv2.line(overlay,tuple(line[0]),tuple(line[1]),(235,220,0),1)
            for column,tile in enumerate((display,np.repeat((mask*255).astype(np.uint8)[...,None],3,axis=2),overlay)):
                scale=min(240/tile.shape[1],155/tile.shape[0]);tile=cv2.resize(tile,None,fx=scale,fy=scale)
                sheet[index*190+25:index*190+25+tile.shape[0],column*250:column*250+tile.shape[1]]=tile
            ratio=evidence.get("values",{}).get(SHAPE[0]);label=f"{row['instance_id']} middle / shoulders: {ratio:.3f}" if ratio else f"{row['instance_id']} unavailable"
            cv2.putText(sheet,label,(3,index*190+17),cv2.FONT_HERSHEY_SIMPLEX,.42,(10,10,10),1)
        if len(sample):cv2.imwrite(str(output/(grade.replace(" ","_")+"_shape_dark_examples.png")),sheet)
    coverage=frame.groupby(["role","body_grade"]).agg(all_instances=("instance_id","size"),screened_masks=("comparison_eligible","sum")).reset_index()
    coverage.to_csv(output/"measurement_coverage.csv",index=False)
    pd.crosstab([frame.role,frame.acquisition],frame.body_grade).to_csv(output/"acquisition_grade_counts.csv")
    train[SHAPE+DARK+["color.dark_patch_ratio_proxy"]].corr(method="spearman").to_csv(output/"feature_correlations.csv")
    class_c=next((r for r in results if r.get("target")=="Body_C_vs_AB" and r.get("configuration")=="middle_vs_shoulders"),None)
    rejected=next((r for r in results if r.get("target")=="Rejected_Body_vs_ABC" and r.get("configuration")=="shape_plus_dark"),None)
    conclusions=[]
    if class_c:
        conclusions += [f"The middle/shoulder shape candidate reaches {class_c['development_validation']['balanced_accuracy']:.1%} balanced accuracy on {class_c['validation_n']} measured A/B/C validation bodies. This does not establish a reliable Class C cutoff."]
    if rejected:
        conclusions += [f"Shape plus dark descriptors reach {rejected['development_validation']['balanced_accuracy']:.1%} balanced accuracy on {rejected['validation_n']} measured validation bodies for Rejected versus A/B/C. Measurement coverage is {rejected['measurement_coverage']:.1%}."]
        if rejected["grade_and_acquisition_confounded"]:
            conclusions += ["CRITICAL LIMITATION: Rejected and A/B/C fitting examples come from different acquisition families with no mixed-class acquisition. Appearance differences may reflect capture conditions. This result cannot establish defect-specific rejection ability or justify activating a rejection rule."]
    conclusions += ["Visual audit: the dark masks also highlight scales and shaded sides on Class A bodies. Rejected examples include missing/broken tissue whose shape is not a belly-hole annotation. More black pixels alone is not a verified crack rule.",
                    "All reported accuracy is descriptor classification against independent Body labels, not an incremental Model 2 whole-fish fusion benefit."]
    lines=["BODY SHAPE AND DARK PIXELS", "",*conclusions,"",
        "Expert Body class annotations are the targets. Photos supply measured pixels; neither black pixels nor model masks are new defect ground truth.",
        "Middle/shoulders = median width at 35–65% of observed Body extent divided by the mean median widths at 10–25% and 75–90%.",
        "A ratio near 1 indicates similar central/shoulder widths; larger values indicate a wider middle. The ratio itself does not assign a grade.",
        "Positive bulge area compares the width profile with a line between shoulder widths. Side bulge and straightness describe the silhouette without guessing anatomical belly orientation.",
        "Dark regions use an Otsu threshold learned from the current owned Body pixels. Shadows, scales, dried coloration and openings can all enter this mask.",
        "Source grouping uses exact image/pixel hashes, original capture names and pHash/secondary hash/SSIM matches. Cross-role connected groups are excluded before fitting.",
        "These checks reduce repeated-image leakage; they cannot prove physical fish identity across different poses.",
        "No held-out test images opened. Development validation has been examined previously and is not a fresh independent test.",
        "The existing MobileSAM checkpoint is unchanged. Predicted foreground is restricted to the associated Body window; neighbor Body boxes are withheld.",
        "No feature rule is installed from these experiments; masks remain unreviewed and whole-fish benefit has not been demonstrated.", "", "MEASUREMENT COVERAGE",coverage.to_string(index=False),"", "TRAINING-SELECTED SHAPE CANDIDATES",json.dumps(selections,indent=2)]
    (output/"findings.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    document='<!doctype html><html lang="en"><meta charset="utf-8"><title>Body shape and dark-pixel study</title><style>body{font:16px/1.5 system-ui;max-width:1100px;margin:30px auto;padding:15px}img{max-width:100%}pre{white-space:pre-wrap}</style><h1>Body shape and dark-pixel study</h1><pre>'+html.escape("\n".join(lines))+'</pre>'
    for filename in ("shape_dark_comparison.png","shape_dark_distributions.png",*[g.replace(" ","_")+"_shape_dark_examples.png" for g in grades]):document+=f'<h2>{html.escape(filename)}</h2><img src="{filename}" alt="{html.escape(filename)}">'
    document+='<p><a href="comparisons.json">All comparisons</a> · <a href="source_group_admission.csv">Source grouping</a> · <a href="body_measurements.csv">Measurements</a></p></html>'
    (output/"report.html").write_text(document,encoding="utf-8")


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--archive",required=True,type=Path);parser.add_argument("--output",required=True,type=Path);parser.add_argument("--reuse",action="store_true");parser.add_argument("--device",default="cpu")
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True);root=Path(__file__).resolve().parents[2]
    cv2.setNumThreads(1)
    if args.reuse:frame=pd.read_csv(args.output/"body_measurements.csv")
    else:
        archive=ResearchArchive(args.archive)
        try:records,skipped=load_body_records(archive,root)
        finally:archive.close()
        records=group_sources(records,root,args.output)
        print(f"Admitted {len(records)} Body instances after source grouping",flush=True)
        from src.inference.mobilesam_backend import MobileSamService,MobileSamSettings
        service=MobileSamService(MobileSamSettings(device=args.device))
        frame=extract(records,args.output,segmentation_service=service)
        write_json(args.output/"segmentation_provenance.json",service.status())
    results,selected=evaluate(frame,args.output);report(frame,results,selected,args.output)
    print(json.dumps({"rows":len(frame),"selected":selected},indent=2))


if __name__=="__main__":main()
