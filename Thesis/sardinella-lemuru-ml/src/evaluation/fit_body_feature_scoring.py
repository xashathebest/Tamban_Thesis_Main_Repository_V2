"""Fit experimental Body feature scores from split-admitted expert part labels.

No held-out test rows, whole-fish label conversion, or validation promotion.
Pool weights use source-grouped training predictions, including their joint
errors, instead of multiplying correlated feature likelihoods.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.evaluation.body_feature_study import score, write_json
from src.inference.body_feature_scoring import FAMILY_KEYS,SCHEMA,validate_artifact,predict_family
from src.inference.grading_policy import GRADE_NAMES


def fit(source, output, artifact_path):
    source=Path(source);output=Path(output);output.mkdir(parents=True,exist_ok=True)
    frame=pd.read_csv(source/"body_measurements.csv")
    admission=pd.read_csv(source/"source_group_admission.csv")
    allowed=admission[~admission.excluded_cross_role_cluster].set_index("instance_id")
    # Re-read the admission ledger, rather than trusting the numeric CSV alone.
    frame=frame[frame.instance_id.isin(allowed.index)].copy()
    for _,row in frame.iterrows():
        guard=allowed.loc[row.instance_id]
        if guard.role!=row.role or guard.capture_cluster!=row.source_group:raise ValueError("Source admission mismatch")
    all_keys=list(dict.fromkeys(k for keys in FAMILY_KEYS.values() for k in keys))
    cohort=frame[frame.comparison_eligible.eq(True)].dropna(subset=all_keys)
    train=cohort[cohort.role=="calibration_reference"];val=cohort[cohort.role=="validation"]
    if set(train.body_grade)!=set(GRADE_NAMES):raise ValueError("All four expert Body grades are required")
    if set(train.source_group)&set(val.source_group):raise ValueError("Capture groups cross roles")
    y=np.array([GRADE_NAMES.index(g) for g in train.body_grade]);vtruth=[GRADE_NAMES.index(g) for g in val.body_grade]
    families={};oof=[];validation=[];evaluations=[]
    for family,keys in FAMILY_KEYS.items():
        x=train[keys].to_numpy();pred=np.zeros((len(train),4));model=make_pipeline(StandardScaler(),LogisticRegression(class_weight="balanced",max_iter=1500,random_state=61207))
        for fitted,held in GroupKFold(5).split(x,y,train.source_group):
            if set(y[fitted])!=set(range(4)):raise ValueError("Group fold lacks a Body grade")
            model.fit(x[fitted],y[fitted]);pred[held]=model.predict_proba(x[held])
        model.fit(x,y);vp=model.predict_proba(val[keys].to_numpy());oof.append(pred);validation.append(vp)
        scaler,classifier=model.steps[0][1],model.steps[1][1]
        families[family]={"keys":keys,"mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist(),
            "coefficients":classifier.coef_.tolist(),"intercept":classifier.intercept_.tolist(),
            "minimum":x.min(axis=0).tolist(),"maximum":x.max(axis=0).tolist()}
        runtime=np.array([predict_family(dict(zip(keys,row)),families[family])[0] for row in x])
        np.testing.assert_allclose(runtime,model.predict_proba(x),rtol=1e-12,atol=1e-12)
        evaluations.append({"family":family,"grouped_training":score(y.tolist(),pred.argmax(axis=1).tolist()),
                            "development_validation":score(vtruth,vp.argmax(axis=1).tolist()),
                            "probabilities_calibrated":False})
    matrices=np.stack(oof);target=np.eye(4)[y]
    objective=lambda weights:float(np.mean(np.sum((np.tensordot(weights,matrices,axes=(0,0))-target)**2,axis=1)))
    initial=np.array([.5,1/6,1/6,1/6])
    solution=minimize(objective,initial,bounds=[(0,1)]*4,constraints={"type":"eq","fun":lambda w:w.sum()-1},method="SLSQP",options={"ftol":1e-10,"maxiter":500})
    if not solution.success:raise ValueError(solution.message)
    weights=np.maximum(solution.x,0);weights[weights<1e-8]=0;weights/=weights.sum()
    pooled=np.tensordot(weights,np.stack(validation),axes=(0,0))
    artifact={"schema_version":SCHEMA,"artifact_id":"body_annotations_20261207_v1","enabled":True,
        "target":"independent_body_grade","classes":list(GRADE_NAMES),"extractor_version":"owned_body_measurements_v2",
        "mask_backend":"mobilesam_experimental","deployment_status":"experimental_user_requested",
        "accuracy_improvement_validated":False,"body_feature_weights":dict(zip(FAMILY_KEYS,(.30*weights).tolist())),
        "families":families,"texture_native_extent_range":[float(train.body_axial_extent_px.min()),float(train.body_axial_extent_px.max())],
        "training_records":len(train),"training_capture_groups":train.source_group.nunique(),
        "source_measurements_sha256":hashlib.sha256((source/"body_measurements.csv").read_bytes()).hexdigest(),
        "source_admission_sha256":hashlib.sha256((source/"source_group_admission.csv").read_bytes()).hexdigest(),
        "training_only_weight_selection":{"method":"nonnegative convex pool minimizing source-grouped OOF multiclass Brier; sum one; final Body budget 0.30",
            "baseline_oof_brier":objective(initial),"selected_oof_brier":objective(weights),
            "baseline_relative_weights":dict(zip(FAMILY_KEYS,initial.tolist()))},
        "limitations":["Experimental scoring explicitly requested by owner; no validated whole-fish accuracy improvement claim",
            "Rejected and other grades are confounded with capture day in admitted training examples",
            "Unreviewed MobileSAM masks and unknown physical specimen identities",
            "Calibration uses annotation-prompted Body masks; runtime restricts whole-fish SAM masks to detected Body regions; this domain shift is unvalidated",
            "Validation has been reused for development; held-out test images were not opened",
            "Dark-region support is Body appearance evidence, not confirmed crack or belly-hole detection",
            "Feature outputs redistribute observed Body evidence; Head and Tail remain Model 2-only",
            "Correlated predictions are pooled with weights fitted jointly on grouped training errors; they are not multiplied as independent evidence"]}
    validate_artifact(artifact)
    write_json(artifact_path,artifact)
    write_json(output/"training_evaluation.json",{"families":evaluations,"feature_pool_validation":score(vtruth,pooled.argmax(axis=1).tolist()),
        "body_weights":artifact["body_feature_weights"],"train_n":len(train),"validation_n":len(val),
        "all_validation_n":int((frame.role=="validation").sum()),"measurement_coverage":len(val)/int((frame.role=="validation").sum()),
        "whole_fish_accuracy":None,"incremental_model2_benefit":None,"accuracy_improvement_validated":False,
        "selection_partition":"calibration_reference only","test_images_opened":False})
    pd.DataFrame({"instance_id":val.instance_id,"body_truth":val.body_grade,"pooled_body_prediction":[GRADE_NAMES[i] for i in pooled.argmax(axis=1)]}).to_csv(output/"body_validation_predictions.csv",index=False)
    print(json.dumps({"body_weights":artifact["body_feature_weights"],"training":len(train),"validation":len(val),"artifact":str(artifact_path)},indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--source",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--artifact",type=Path,required=True);args=parser.parse_args()
    fit(args.source,args.output,args.artifact)
