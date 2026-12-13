"""Replay diagnostic pixels without fitting, relabeling, or rerunning models."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter
import zipfile

import cv2
import numpy as np

from src.inference.inspection_runtime import measure_inspection, decode_runs
from src.inference.inspection_policy import apply_inspection_policy,load_size_references
from src.inference.inspection_evidence import utilization_totals


def _image(archive,name,flags=cv2.IMREAD_COLOR):
    return cv2.imdecode(np.frombuffer(archive.read(name),np.uint8),flags)


def draw_example(image,record):
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    damage=record["crack"];mask=decode_runs(damage["binary_mask"])
    grayscale=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
    overlay=grayscale.copy();overlay[mask]=(.45*overlay[mask]+.55*np.array((20,20,255))).astype(np.uint8)
    for c in damage["candidates"]:
        if c["accepted"]:
            contours=[np.asarray(p,np.int32) for p in c["contours"] if len(p)>=2]
            cv2.polylines(overlay,contours,True,(20,20,255),2)
    geometry=overlay.copy();g=record["geometry"];v=g.get("visualization",{})
    offset=np.asarray(record["source"]["crop_bounds"][:2])
    for key,color,thickness in (("centerline",(255,210,20),3),("width_axis",(50,230,70),3)):
        points=np.asarray(v.get(key,[]))
        if points.ndim==2 and len(points)>1:
            points=np.rint(points-offset).astype(np.int32);cv2.polylines(geometry,[points],False,color,thickness)
            for p in (points[0],points[-1]):cv2.circle(geometry,tuple(p),5,(20,230,255),-1)
    for transect in v.get("transects",[]):
        points=np.rint(np.asarray(transect)-offset).astype(np.int32);cv2.polylines(geometry,[points],False,(50,230,70),1)
    return grayscale,overlay,geometry


def replay(path,output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    refs=load_size_references();rows=[];events=[];before=Counter();after=Counter()
    with zipfile.ZipFile(path) as archive:
        names=archive.namelist()
        original=next(n for n in names if n.startswith("images/decoded/"))
        frame=_image(archive,original)
        identities=[json.loads(archive.read(n)) for n in names if n.endswith("/identity.json")]
        masks={r["fish_id"]:_image(archive,f"masks/{r['fish_id']}/raw_mobilesam.png",cv2.IMREAD_GRAYSCALE)>0 for r in identities}
        occupancy=np.sum(list(masks.values()),axis=0)
        start=perf_counter();baseline_timings=None
        for identity in identities:
            uid=identity["fish_id"];event=json.loads(archive.read(f"fish/{uid}/recorded_ai_event.json"))
            analysis=event["analysis"];track=identity["track_id"]
            if baseline_timings is None:
                baseline_timings={k:v for k,v in analysis.get("frame_performance",{}).items() if isinstance(v,(int,float))}
            for name,c in (analysis.get("supporting_feature_fusion",{}).get("components") or {}).items():
                before[name+"_eligible"]+=int(c.get("eligible",False));before[name+"_applied"]+=int(c.get("used_in_final_decision",False))
            before["legacy_whole_geometry_available"]+=int(analysis.get("fish_geometry",{}).get("status")=="measured")
            before["scoped_body_calculated"]+=int(bool(analysis.get("scoped_body_geometry",{}).get("raw_measurements")))
            raw=masks[uid];owned=raw & (occupancy==1)
            body_names=[n for n in names if n.startswith(f"masks/{uid}/anatomical_Body_")]
            head_names=[n for n in names if n.startswith(f"masks/{uid}/anatomical_Head_")]
            body=_image(archive,body_names[0],cv2.IMREAD_GRAYSCALE)>0 if body_names else None
            head=_image(archive,head_names[0],cv2.IMREAD_GRAYSCALE)>0 if head_names else None
            x,y,w,h=cv2.boundingRect(raw.astype(np.uint8))
            crop=frame[y:y+h,x:x+w]
            crop_owned=owned[y:y+h,x:x+w]
            body_complete=bool(body is not None and np.count_nonzero(body & owned)>=.95*body.sum()
                               and not (body[0].any() or body[-1].any() or body[:,0].any() or body[:,-1].any()))
            reasons=analysis.get("segmentation",{}).get("ownership",{}).get("reasons",[])
            fatal={"fragmented_or_merged_foreground_components","candidate_parent_identity_mismatch","candidate_frame_identity_mismatch",
                   "candidate_prompt_box_mismatch","candidate_native_coordinates_mismatch","required_anatomical_ownership_ambiguous",
                   "candidate_contains_neighbor_anatomical_evidence","foreground_in_neighbor_exclusive_region"}
            metadata={"frame_id":"diagnostic-replay","parent_track_id":track,"crop_bounds":[x,y,x+w,y+h],
                "mask_backend":"mobilesam_experimental","ownership_ambiguous":bool(fatal.intersection(reasons)),
                "ownership_exclusion_reasons":sorted(fatal.intersection(reasons)),
                "frame_width_px":frame.shape[1],"frame_height_px":frame.shape[0],
                "clipped":bool(raw[0].any() or raw[-1].any() or raw[:,0].any() or raw[:,-1].any()),
                "body_complete":body_complete,"body_clipped":not body_complete,
                "ambiguous_pixel_count":int(np.count_nonzero(raw & (occupancy>1))),"source":"diagnostic_native_masks_exclusive_union",
                "whole_fish_complete":False,"image_sha256":identity["image_sha256"]}
            measured=measure_inspection(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB),crop_owned,
                body=body[y:y+h,x:x+w] if body is not None else None,head=head[y:y+h,x:x+w] if head is not None else None,
                metadata=metadata,cache=False)
            replay_analysis={k:deepcopy(analysis[k]) for k in ("part_results","grading_config","weighted_scores","final_grade","reason_codes","feature_fusion","segmentation") if k in analysis}
            replay_analysis["inspection_evidence"]=measured
            replay_analysis=apply_inspection_policy(replay_analysis,size_references=refs)
            event={"id":track,"quality":replay_analysis["final_grade"],"analysis":replay_analysis}
            events.append(event)
            g=measured["geometry"];damage=measured["crack"]
            row={"fish":track,"before_grade":analysis.get("final_grade"),"replayed_grade":event["quality"],
                "before_scoped_available":bool(analysis.get("scoped_body_geometry",{}).get("raw_measurements")),
                "measurement_scope":g.get("measurement_scope"),"calculated":g["calculated"],"partial":g["partial"],
                "visible_length_px":g.get("values",{}).get("length_px"),"width_px":g.get("values",{}).get("max_width_px"),
                "damage_candidates":damage.get("accepted_candidate_count",0),"linear_crack_candidates":damage.get("accepted_crack_candidate_count",0),
                "damage_coverage_percent":damage.get("dark_damage_coverage_percent"),"performance":measured["performance"],
                "utilization":replay_analysis["inspection_evidence"].get("utilization",{})}
            rows.append(row)
            after["geometry_calculated"]+=int(g["calculated"]);after["partial_geometry"]+=int(g["partial"])
            grayscale,overlay,geometry=draw_example(crop,measured)
            for label,pixels in (("original",crop),("grayscale",grayscale),("damage",overlay),("geometry",geometry)):
                scale=min(1.,600/max(pixels.shape[:2]));display=cv2.resize(pixels,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA) if scale<1 else pixels
                cv2.imwrite(str(output/f"fish_{track:02d}_{label}.png"),display)
            print(json.dumps({"fish":track,"scope":row["measurement_scope"],"damage_candidates":row["damage_candidates"],"feature_ms":round(measured["performance"]["total_ms"],2)}),flush=True)
        split=json.loads(archive.read("provenance/split_audit.json"))
        manifest=json.loads(archive.read("manifest.json"))
    report={"diagnostic_only":True,"models_rerun":False,"diagnostic_used_for_calibration":False,"before":dict(before),"after":dict(after),
        "before_recorded_frame_latency_ms":baseline_timings,"after_pixel_feature_ms":sum(r["performance"]["total_ms"] for r in rows),
        "after_replay_including_visualization_ms":(perf_counter()-start)*1000,
        "latency_comparability":"Pixel replay excludes neural inference, ownership validation, database and UI; not an end-to-end FPS claim.",
        "after_feature_utilization":utilization_totals(events),"fish":rows,
        "calibration":{"validated":False,"size_reference_protocols":list(refs),"held_out_accuracy_available":False,
                       "split_conflicts":split.get("conflicts"),"quarantined_records":sum(v.get("quarantined",False) for v in split.get("records",{}).values()),
                       "manual_corrections_counted_as_automatic_success":False,"diagnostic_sample_count":manifest["fish_count"]}}
    (output/"comparison.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    (output/"replayed_events.json").write_text(json.dumps(events,allow_nan=False),encoding="utf-8")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("archive");parser.add_argument("output")
    args=parser.parse_args();report=replay(args.archive,args.output)
    print(json.dumps({k:report[k] for k in ("before","after","after_pixel_feature_ms","after_feature_utilization")},indent=2))
