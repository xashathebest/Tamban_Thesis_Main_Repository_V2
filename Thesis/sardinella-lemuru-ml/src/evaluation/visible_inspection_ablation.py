"""Leakage-aware ablation on independently reviewed, frozen fish events.

Diagnostic exports without verified fish-level labels produce an audit, not
accuracy numbers. Manual corrections are never substituted for predictions.
"""
from __future__ import annotations
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from src.inference.inspection_policy import apply_inspection_policy,load_size_references

GRADES=("Class A","Class B","Class C","Rejected")


def evaluate(rows, *, calibration_specimens=(), calibration_hashes=()):
    excluded=Counter();accepted=[];seen=set()
    for row in rows:
        review=row.get("verified_ground_truth",{})
        identity=row.get("specimen_id");digest=row.get("image_sha256")
        if row.get("quarantined") or row.get("split_conflict"):
            excluded["quarantined_or_conflicting_split"]+=1;continue
        if row.get("role")!="independent_test" or not identity or not review.get("reviewer") or review.get("grade") not in GRADES:
            excluded["missing_independent_review_or_specimen_identity"]+=1;continue
        if identity in calibration_specimens or digest in calibration_hashes:
            excluded["calibration_overlap"]+=1;continue
        if identity in seen:excluded["duplicate_specimen"]+=1;continue
        if row.get("manual_correction") and not row.get("original_automatic_analysis"):
            excluded["original_automatic_snapshot_missing"]+=1;continue
        analysis=row.get("original_automatic_analysis") or row.get("analysis",{})
        if not analysis.get("inspection_evidence") or row.get("automatic_model2_only_grade") not in (*GRADES,"Ungraded"):
            excluded["missing_frozen_automatic_evidence"]+=1;continue
        seen.add(identity);accepted.append((row,analysis))
    configurations={"model2_only":(),"all":("size","crack","color","texture"),
                    **{f"without_{name}":tuple(k for k in ("size","crack","color","texture") if k!=name) for name in ("size","crack","color","texture")}}
    results={};refs=load_size_references()
    for name,enabled in configurations.items():
        confusion=Counter();correct=graded=0
        for row,source in accepted:
            if name=="model2_only":prediction=row["automatic_model2_only_grade"]
            else:
                analysis=deepcopy(source);analysis.pop("supporting_feature_fusion",None)
                analysis["final_grade"]=row["automatic_model2_only_grade"]
                analysis["reason_codes"]=list(row.get("model2_reason_codes",source.get("reason_codes",[])))
                for feature in ("size","crack","color","texture"):
                    if feature not in enabled:
                        key="geometry" if feature=="size" else feature
                        analysis["inspection_evidence"][key]={"calculated":False}
                        if feature=="crack":analysis["inspection_evidence"].pop("positive_damage_observation",None)
                        if feature=="texture":
                            existing=analysis.get("feature_fusion",{}).get("experimental_body_features",{}).get("features",{}).get("texture",{})
                            existing["used_for_grading"]=False
                prediction=apply_inspection_policy(analysis,size_references=refs)["final_grade"]
            truth=row["verified_ground_truth"]["grade"]
            confusion[truth+" -> "+prediction]+=1;correct+=prediction==truth;graded+=prediction!="Ungraded"
        results[name]={"count":len(accepted),"accuracy":correct/len(accepted) if accepted else None,
                       "automatic_coverage":graded/len(accepted) if accepted else None,"confusion":dict(confusion)}
    counts=Counter(row["verified_ground_truth"]["grade"] for row,_ in accepted)
    return {"schema":"visible_inspection_ablation_v1","accuracy_claim_available":bool(accepted),
            "held_out_grade_counts":dict(counts),"missing_grades":[g for g in GRADES if not counts[g]],
            "excluded":dict(excluded),"results":results,"manual_corrections_counted_as_automatic_success":False,
            "policy_status":"experimental_unvalidated","limitation":"Requires independent specimen IDs and verified fish-level labels; ablation does not validate crack localization."}


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("events");parser.add_argument("output");args=parser.parse_args()
    reference=Path(__file__).resolve().parents[2]/"configs/visible_geometry_references.json"
    references=json.loads(reference.read_text(encoding="utf-8")) if reference.exists() else {}
    report=evaluate(json.loads(Path(args.events).read_text(encoding="utf-8")),
        calibration_specimens={r.get("specimen_id") for r in references.get("records",[]) if r.get("specimen_id")},
        calibration_hashes={r["image_sha256"] for r in references.get("records",[])})
    Path(args.output).write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
