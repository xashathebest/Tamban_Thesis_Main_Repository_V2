"""Read the latest frozen ZIP without relabeling the AI observations."""
import hashlib, json
from replay import inputs, resolve
from evaluate import OUT, write, table, read, key
from src.inference.decision_audit import unit


def main():
    archives = inputs()
    label,image,z = next(archives)
    final = read("final.json")[0]
    assert label == final["label"] and hashlib.sha256(image).hexdigest() == final["source"]
    assert z.testzip() is None
    records,measurements=[],[]
    for path in z.namelist():
        if not path.endswith("/recorded_ai_event.json"):
            continue
        event=resolve(z,json.loads(z.read(path)))
        match, = [f for f in final["fish"] if key(f)==key(event)]
        a=event["analysis"]
        assert event["quality"]==match["grade"]
        for name in ("provisional_grade","provisional_score","verdict_reason_code"):
            assert a[name]==match[name]
        features=a["supporting_feature_fusion"]["components"]
        parts={k:{field:v.get(field) for field in ("grade","grade_evidence","presence_confidence","present",
                     "original_weight","effective_weight","physical_missing","visibility_state","anatomical_state")}
                     for k,v in a["part_results"].items()}
        records.append(dict(id=event["id"],box=event["bbox"],archive_member=path,parts=parts,
            brightness=a.get("brightness"),orientation_degrees=a["head_integrity"].get("orientation_degrees"),
            orientation_reliable=a["head_integrity"].get("orientation_reliable"),
            detector=a.get("model1_detection"),surface={k:v for k,v in (a.get("surface_damage") or {}).items()
                                                    if isinstance(v,(str,int,float,bool))},
            features={k:{field:v.get(field) for field in ("measurement_method","measurement_scope","measurement_reason",
                "measurement_reliable","measurement_reliability","provisional_attributes","crack_hypothesis",
                "calibration_id","calibration_protocol_matches","calibration_exclusion_reason","validation_status",
                "configured_weight","effective_weight","applied_weight","class_evidence","weighted_contribution",
                "actual_weighted_contribution","used_in_final_decision","exclusion_reason")} for k,v in features.items()}))
        for name,c in features.items():
            for field,value in (c.get("raw_measurements") or {}).items():
                if isinstance(value,(int,float)) and not isinstance(value,bool):
                    measurements.append(dict(source=label,fish=event["id"],family=name,protocol=c.get("measurement_method"),
                        scope=c.get("measurement_scope"),metric=field,raw=value,unit=unit(field),eligible=c["eligible"],
                        reliability=c.get("measurement_reliability"),scoring_basis=c["scoring_basis"],
                        calibration_exclusion=c["calibration_exclusion_reason"],applied_family_weight=c["applied_weight"],
                        exclusion=c["exclusion_reason"]))
    assert len(records)==len(final["fish"])
    splits={p.split("/")[1]:len(json.loads(z.read(p))) for p in z.namelist() if p.endswith("/reference_records.json")}
    write("archive_decisions.json",dict(archive=label,sha256=final["source"],reference_records=splits,fish=records))
    table("archive_measurements.csv",measurements)
    print(len(records),"recorded observations,",len(measurements),"numeric measurements,",splits)


if __name__=="__main__":
    main()
