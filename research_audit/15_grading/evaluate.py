"""Compare frozen observations. A detection, a frame and a specimen are different units."""
from pathlib import Path
from collections import Counter
import csv, hashlib, json, sqlite3, statistics
import numpy as np

OUT = Path(__file__).resolve().parent
APP = OUT.parents[1]/"Thesis/sardinella-lemuru-ml"
FAMILIES = ("size","color","texture","crack")


def read(name):
    return json.loads((OUT/name).read_bytes())


def write(name,obj):
    (OUT/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8")


def table(name,rows):
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as fp:
        writer = csv.DictWriter(fp,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def key(row):
    return tuple(row["bbox"])


def unique_quick(runs):
    result = {}
    for r in runs:
        if r["mode"]=="quick":
            result.setdefault(r["source"],r["fish"])
    return result


def stats(rows):
    n=len(rows)
    counts=Counter(f["grade"] for f in rows)
    holds=[r for r in rows if r["grade"]=="Ungraded"]
    features={}
    for family in FAMILIES:
        entries=[r["components"].get(family,{}) for r in rows]
        features[family]=dict(reliable=sum((c.get("measurement_reliability") or 0)>0 for c in entries),
            eligible=sum(c.get("eligible") is True for c in entries),
            positive_weight=sum((c.get("applied_weight") or 0)>0 for c in entries))
    resolved={"PRESENT","CONFIRMED_ABSENT","MISSING"}
    resolved_count=sum(all(r["anatomy"].get(k) in resolved for k in ("Head","Body")) for r in rows)
    return dict(detections=n,grades=counts,finalized=n-len(holds),coverage=1-len(holds)/n,
        ungraded_rate=len(holds)/n,required_anatomy_resolved=resolved_count,anatomy_resolution_rate=resolved_count/n,
        primary_holds=Counter(r["verdict_reason_code"] for r in holds),
        all_holds=Counter(code for r in holds for code in set(r["reason_codes"])),
        weighted_supplement_count=sum(any((r["components"].get(k,{}).get("applied_weight") or 0)>0 for k in FAMILIES) for r in rows),
        feature_families=features,accuracy=None,selective_accuracy=None,macro_f1=None,confusion_matrix=None,
        false_acceptance_rate=None,false_rejection_rate=None,human_reference_count=0)


def latency(runs):
    def describe(values):
        return dict(n=len(values),seconds=values,mean=statistics.mean(values),median=statistics.median(values),
                    p95_linear=float(np.percentile(values,95)) if len(values)>1 else None)
    same=[r for r in runs if r["source"]==runs[0]["source"]]
    quick=[r["seconds"] for r in same if r["mode"]=="quick"]
    return dict(first_quick=quick[0],warm_quick=describe(quick[1:]),
        full=describe([r["seconds"] for r in same if r["mode"]=="full"]),
        first_quick_each_source=describe([next(r["seconds"] for r in runs if r["source"]==s and r["mode"]=="quick")
                                          for s in unique_quick(runs)]))


def inventory():
    out={}
    for stem in ["supporting_feature_calibration","body_feature_calibration_reference"]:
        path=APP/"configs"/(stem+".json")
        raw=path.read_bytes()
        features=json.loads(raw)["features"]
        out[stem]=dict(sha256=hashlib.sha256(raw).hexdigest(),
            families={k:dict(enabled=v["enabled"],validated=v["calibration_validated"],protocol=v.get("measurement_method"),
                             reference_rows=len(v["reference_records"]),validation_rows=len(v["validation_records"]),
                             failures=v.get("validation_failure_reasons")) for k,v in features.items()})
    out["whole_fish_calibration_installed"]=(APP/"configs/decision_fusion_calibration.json").is_file()
    for filename in ("data/consolidated/inspection_history.sqlite3","data/annotation_workspace/annotations.sqlite3",
                     "dataset/annotation_workspace/annotations.sqlite3"):
        path=APP/filename
        if not path.is_file():
            continue
        with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as conn:
            if "consolidated" in filename:
                out["source_inventory"]=conn.execute(
                    "SELECT split,count(*),count(distinct group_id) FROM learning_sources GROUP BY 1").fetchall()
                out["observations"]=conn.execute("SELECT count(*) FROM learning_observations").fetchone()[0]
                out["review_counts_by_split_status_grade_ready"]=conn.execute("""
                    SELECT s.split,json_extract(review_json,'$.verification_status'),json_extract(review_json,'$.grade'),
                    c.ready,count(*) FROM learning_cases c JOIN learning_observations o USING(observation_id)
                    JOIN learning_sources s USING(source_id) WHERE NOT c.excluded AND NOT c.deleted GROUP BY 1,2,3,4""").fetchall()
            else:
                out[filename]=dict(conn.execute("SELECT json_extract(document,'$.status'),count(*) FROM images GROUP BY 1"))
        conn.close()
    return out


def main():
    old,new=read("before.json"),read("final.json")
    assert len(old)==len(new) and [(r["mode"],r["source"]) for r in old]==[(r["mode"],r["source"]) for r in new]
    pairs=[]
    families=[]
    previous,updated=unique_quick(old),unique_quick(new)
    assert previous.keys()==updated.keys()
    for source,rows in updated.items():
        label=next(r["label"] for r in new if r["source"]==source)
        saved=read(label+".json")
        assert saved["sha256"]==source
        frozen={key(f):f for f in saved["fish"]}
        prior={key(f):f for f in previous[source]}
        assert len(prior)==len(rows)==len(previous[source]) and set(prior)==set(map(key,rows))
        for f in rows:
            a=f["decision_audit"]
            history=frozen.get(key(f),{})
            b=prior[key(f)]
            assert a["final_grade"]==f["grade"] and b["traceability"]==f["traceability"]
            used=[k for k,c in a["features"].items() if c["used"]]
            active=[k for k in FAMILIES if k in used]
            before_after="unchanged" if b["grade"]==f["grade"] else f["verdict_reason_text"]
            pairs.append(dict(source=label,source_sha256=source,fish=f["id"],box=key(f),archive_grade=history.get("grade"),
                previous_final=b["grade"],previous_provisional=b["provisional_grade"],previous_support=b["provisional_score"],
                previous_reason=b["verdict_reason_code"],updated_final=f["grade"],updated_provisional=f["provisional_grade"],
                updated_support=f["provisional_score"],updated_reason=f["verdict_reason_code"],
                blockers=" | ".join(f["reason_codes"]) if f["grade"]=="Ungraded" else "",
                explanation=f["verdict_reason_text"],after_vs_before=before_after,decision_rule=a["gate"],
                region_status=" | ".join(k+" "+v["state"] for k,v in a["regions"].items()),
                required_present=a["required_completeness"],eligible_weight=a["eligible_weight"],
                normalized_for_recorded_provisional=a["available_region_support"].get(f["provisional_grade"]),
                margin=a["recorded_ranking"].get("margin"),applied_sources=" | ".join(used),
                applied_supplements=" | ".join(active),human_verified_grade=""))
            for name,c in f["components"].items():
                families.append(dict(source=label,fish=f["id"],family=name,method=c["measurement_method"],
                    reliability=c["measurement_reliability"],eligible=c["eligible"],basis=c["scoring_basis"],
                    calibration_exclusion=c["calibration_exclusion_reason"],configured=c["configured_weight"],
                    effective=c["effective_weight"],applied=c["applied_weight"],used=name in used,
                    changed=a["features"][name]["changed"],reason=a["features"][name]["reason"],
                    **{prefix+"_"+grade:value for field,prefix in (("class_evidence","evidence"),
                       ("weighted_contribution","candidate"),("actual_weighted_contribution","applied"))
                       for grade,value in ((grade,(c.get(field) or {}).get(grade)) for grade in ("Class A","Class B","Class C","Rejected"))}))
    reference=new[0]["fish"]
    for r in new[1:]:
        if r["source"]!=new[0]["source"]:
            continue
        assert [(key(f),f["grade"],f["verdict_reason_code"],f["provisional_grade"],f["provisional_score"]) for f in r["fish"]]==[
            (key(f),f["grade"],f["verdict_reason_code"],f["provisional_grade"],f["provisional_score"]) for f in reference]
    table("comparison.csv",pairs)
    table("feature_contributions.csv",families)
    write("reference_inventory.json",inventory())
    metrics={"unit":"first Quick observation per exact source SHA256 and bounding box, independent physical identity unknown",
        "before":stats(sum(previous.values(),[])), "after":stats(sum(updated.values(),[])),
        "latest":stats(reference),"changed":sum(r["previous_final"]!=r["updated_final"] for r in pairs),
        "latency_before":latency(old),"latency_after":latency(new),
        "after_resource_samples":[dict(label=r["label"],mode=r["mode"],**r["metrics"]) for r in new]}
    write("metrics.json",metrics)
    print("Paired",len(pairs),"changed",metrics["changed"],"contribution rows",len(families))


if __name__=="__main__":
    main()
