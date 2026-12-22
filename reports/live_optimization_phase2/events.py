"""Reconstruct only supported facts from archived summaries, frame traces and committed snapshots."""
import ast,csv,collections,json,math,sqlite3,statistics,sys
from pathlib import Path
from collections import defaultdict,Counter
out=Path(__file__).resolve().parent
prev=out.parent/"live_stability_audit"
app=out.parents[1]/'Thesis/sardinella-lemuru-ml'
families=('size','crack','color','texture')
grades=('Class A','Class B','Class C','Rejected','Ungraded')
def dump(v):return json.dumps(v,separators=(',',':'),sort_keys=True) if isinstance(v,(list,tuple,dict)) else v
def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write(name,rows):
    if not rows:raise ValueError("No rows for "+name)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (out/name).open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for r in rows:w.writerow({k:dump(v) for k,v in r.items()})
def explain(primary):
    return {
        'UG_TEMPORAL_EVIDENCE':('Qualifying independent samples below the configured minimum','Possibly with more independent owned views'),
        'UG_MISSING_PART_EVIDENCE':('Required part support absent from usable window','Possibly with clearer owned Head and Body views'),
        'UG_LOW_GRADE_SUPPORT':('Winning support below the operating floor','Uncertain until stronger consistent support or review'),
        'UG_HEAD_NOT_VISIBLE':('Head visibility or clipping veto','Requires another clear view or reviewer'),
        'UG_ANATOMICAL_REJECTION_PENDING':('Physical rejection lacks independent confirmation','Requires repeat native confirmation or review'),
        'UG_ASSOCIATION_AMBIGUOUS':('Contested ownership','Requires another unambiguous sample'),
    }.get(primary,('See recorded gates','Not established'))
def feature_row(run,number,name,part,mode,rule=None):
    applied=part.get('applied_weight')
    influence=part.get("actual_influence") or {}
    return dict(run=run,number=number,feature=name,requested=part.get('requested'),
                calculated=part.get("calculation_status"),measurement_method=part.get("measurement_method"),
                scope=part.get("measurement_scope"),reliable=part.get("measurement_reliable"),
                reliability=part.get("measurement_reliability"),eligible=part.get("eligible"),
                configured=part.get("configured_weight"),effective=part.get("effective_weight"),
                applied=applied,positive=applied>0 if applied is not None else None,
                included=part.get("used_in_final_decision"),
                actual_class_contribution=part.get("actual_weighted_contribution"),
                counterfactual_grade=influence.get("grade_without_feature"),
                counterfactual_class_changed=influence.get("changed_classification"),
                final_support_delta=influence.get("final_class_support_delta"),
                other_rule=rule if name=="crack" else None,mode=mode,
                measurement_reason=part.get("measurement_reason"),measurement_issues=part.get("measurement_issues"),
                calibration_exclusion=part.get("calibration_exclusion_reason"),excluded=part.get("exclusion_reason"))
def original():
    rows=read(prev/'completed_decisions.csv')
    meta={(r['operator_number'],r['persistent_id']):r for r in read(prev/'replay_decision_sample.csv')}
    current={r['identity']:r for r in read(prev/'gpu_soak_samples.csv')}
    polling=read(prev/'gpu_soak.csv')
    ranges={}
    for x,y in zip(polling,polling[1:]):
        for i in range(int(x['total'])+1,int(y['total'])+1):
            ranges[i]=(float(x['seconds']),float(y['seconds']),int(x["source"]),int(y["source"]))
    assert len(rows)==len(ranges)
    facts=[];features=[]
    for r in rows:
        k=r['operator_number'];n=int(k);identity=r['identity'];g=r['quality'] or 'Ungraded'
        d=meta.get((k,identity),{})
        if d:assert (d['quality'],d['primary'])==(g,r['reason'])
        a=json.loads(r["applied"]);ex=json.loads(r["exclusions"])
        start,end,first,last=ranges[n]
        q=json.loads(d.get("features") or "{}")
        for name in families:
            f=dict(q.get(name,{}) or {})
            f['applied_weight']=a.get(name)
            f['exclusion_reason']=ex.get(name)
            features.append(feature_row('original',n,name,f,current[identity].get("mode"),"large_crack_limit" if r['reason']=='GR_LARGE_CRACK_CLASS_B' else None))
        cause,recover=explain(r["reason"])
        facts.append(dict(run='original',session_id=None,number=n,physical_track=int(identity),native_tracker=None,
            first_capture_monotonic=None,crossing_utc=None,decision_monotonic=None,visible_seconds=None,
            poll_previous_elapsed_s=start,poll_next_elapsed_s=end,previous_source_counter=first,next_source_counter=last,
            detected_frames=None,opportunities=None,attempts=None,results=None,usable=r['observations'],
            track_seconds=d.get('track_seconds'),skips=None,head_views=None,body_views=None,tail_views=None,
            best_confidence=None,grade=g,primary=r['reason'],secondary=d.get('secondary'),failed=d.get("failed_gates"),
            gate_details=d.get('gate_details'),provisional=r["provisional"],support=r["provisional_support"],
            runner_up=d.get("second_grade"),second_support=d.get("second_support"),margin=d.get("grade_margin"),
            regions=ast.literal_eval(r["regions"]),missing=ast.literal_eval(r["missing"]),coverage=d.get('coverage'),
            association=d.get('association'),first_to_count_ms=r['decision_ms'],
            availability={k:v.get('calculation_status') for k,v in q.items() if k in families} if q else None,
            eligibility={k:v.get('eligible') for k,v in q.items() if k in families} if q else None,
            applied=a,exclusions=ex,any_positive=any(a.get(k,0)>0 for k in families),
            crack_rule=r['reason']=='GR_LARGE_CRACK_CLASS_B',observed_failure=cause if g=='Ungraded' else None,
            recovery_requirement=recover if g=='Ungraded' else None,independent_grade_verified=False,
            record_basis="final + matching in-flight audit" if d else "final summary only"))
    return facts,features

def folder(tag):return app/'tmp'/('phase2-'+tag)
def trace(tag,ids,limit):
    records={k:dict(first=None,last=None,attempts=0,results=0,seen=0,boxes={},native=set(),grades=[],early=[],
                    ungraded_reasons=Counter(),observations=[],skips=Counter(),original=None) for k in ids}
    with (folder(tag)/"trace.jsonl").open() as f:
        for line in f:
            if not line.endswith("\n"):break
            v=json.loads(line)
            if v["t"]>limit+.5:break
            if v["kind"]=="frame":
                for d in v['detections']:
                    key=d['identity']
                    if key not in records:continue
                    t=records[key]
                    if t["first"] is None:t['first']=v['capture']
                    t["last"]=v['capture']
                    t['seen']+=1
                    if d.get('native_id') is not None:t["native"].add(d["native_id"])
                    t['boxes'][v["loop"],v["position"]]=d['bbox']
                    if key in v['attempts']:t['attempts']+=1
                    elif v['pending']:t['skips']['pending_at_publication']+=1
                    else:t['skips']['not_scheduled_unknown']+=1
                for c in v['crossings']:
                    if c['identity'] not in records:continue
                    t=records[c['identity']]
                    assert t['original'] is None
                    t['original']=dict(loop=v['loop'],position=v['position'],frame=v['frame_id'],
                         elapsed_s=v['t'],capture=v['capture'],number=c['fish_number'])
            elif v['kind']=='quality_result' and v['identity'] in records:
                t=records[v['identity']]
                t['results']+=1
                if v['grade'] in grades[:-1]:t['grades'].append((v['t'],v["grade"]))
                else:t['ungraded_reasons'][v.get("reason") or 'no_reason']+=1
                t["observations"].append({k:v.get(k) for k in ('t','frame_id','reason','grade','observations','regions',
                        'qualified_regions','assignment','head_state','required_deficit','age_ms')})
    return records

def inspect_association(event):
    a=event['analysis']
    own=event["track_id"]
    assoc=(a.get("quality_inference") or {}).get("association") or {}
    debug=a.get('model2_debug') or {}
    clip=assoc.get("clipping") or {}
    crop=assoc.get("crop_recovery") or {}
    width=debug.get("frame_width_px")
    height=debug.get("frame_height_px")
    edge=None
    if width and height:
        l,t,r,b=event["bbox"]
        edge=round(min(l,t,width-r,height-b),4)
    stats=dict(number=event["fish_number"],track=own,result=event.get('quality') or 'Ungraded',
        code=a.get("verdict_reason_code"),crossing_box=event['bbox'],nearest_frame_edge_px=edge,
        evidence_frame=debug.get("frame_id"),frame_size=[width,height],
        selected_frame_box_contact=clip.get("parent_box_frame_contact"),
        analysis_crop_contact=clip.get("analysis_crop_frame_contact"),clipped_silhouette=clip.get("native_silhouette_clipped"),
        association=assoc.get("status"),ambiguous=assoc.get("required_regions_ambiguous"),
        crop_result=crop.get("status"),crop_reason=crop.get("reason"),crop_missing_before=crop.get("missing_before"),
        crop_missing_after=crop.get("missing_after"),crop_rejected=[p.get("reason") for p in (crop.get("rejected") or []) if isinstance(p,dict)],
        raw_floor=debug.get("raw_confidence_floor"),part_floor=debug.get("selection_threshold"))
    for region in ("Head","Body","Tail"):
        proposals=[p for p in (assoc.get("parts") or []) if (p.get("part") or {}).get("region")==region]
        relevant=[(p,c) for p in proposals for c in (p.get("candidates") or []) if c.get("track_id")==own]
        assigned=[p for p in proposals if p.get("track_id")==own and p.get("status")=="ASSIGNED"]
        m=dict(raw_scene=sum(p.get("region")==region for p in debug["raw_detections"]) if "raw_detections" in debug else None,
               checked_for_parent=len(relevant),eligible=sum(bool(c.get("eligible")) for p,c in relevant),
               assigned=len(assigned),best_assigned=max(((p.get("part") or {}).get("confidence") or 0 for p in assigned),default=None),
               other_owner=sum(p.get("status")=="ASSIGNED" and p.get("track_id")!=own for p,c in relevant),
               failed_checks=Counter(str(k) for p,c in relevant for k in (c.get("failed_checks") or [])),
               decisions=Counter(p.get("reason") or p.get("status") or "unknown" for p,c in relevant))
        stats.update({region.lower()+"_"+k:v for k,v in m.items()})
    return stats

def analyze(tag,first_half=False):
    label=tag+"_30" if first_half else tag
    dbfile=folder(tag)/("first1800.sqlite3" if first_half else "paced.sqlite3")
    db=sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)
    assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
    sessions=db.execute('select session_id,model1_sha256,model2_sha256,tracker_backend from inspection_sessions').fetchall()
    assert len(sessions)==1
    sid=sessions[0][0]
    ids={int(r[0]) for r in db.execute("select track_id from fish_inspections")}
    traces=trace(tag,ids,1800 if first_half else 1e9)
    facts=[];features=[];observations=[];associations=[]
    for sid2,key,raw in db.execute('SELECT session_id,track_id,event_json FROM fish_inspections'):
        assert sid2==sid
        r=json.loads(raw);a=r['analysis'];t=traces[key];n=r['fish_number']
        associations.append(inspect_association(r))
        audit=a.get("inspection_audit") or {}
        live=a.get("live_evidence") or {}
        stab=a.get("temporal_stability") or {}
        assoc=(a.get("quality_inference") or {}).get("association") or {}
        g=r.get("quality") or 'Ungraded'
        code=audit.get("primary") or a.get("verdict_reason_code")
        track=a.get("track_stability") or {}
        fusion=a.get('supporting_feature_fusion') or {}
        parts=fusion.get("components") or {}
        all_config=(fusion.get("configuration") or {}).get("scoring_families")
        crossing=t["original"] or {}
        if crossing:assert crossing["number"]==n
        for name in families:
            part=dict(parts.get(name,{}) or {})
            if all_config is not None:part['requested']=name in all_config
            fr=feature_row(label,n,name,part,a.get("grading_evidence_mode"),"large_crack_limit" if code=="GR_LARGE_CRACK_CLASS_B" else None)
            raw_values=part.get("raw_measurements") or {}
            fr.update(source_frame=fusion.get("feature_observation_frame_id"),
                      raw_scalars={k:x for k,x in raw_values.items() if type(x) in (int,float) and math.isfinite(x)},
                      best_observation=(live.get("best_reliable_measurements") or {}).get(name),
                      grade=g,reason=code,fusion_reason=fusion.get("reason"))
            features.append(fr)
        for observation in t['observations']:observations.append(dict(number=n,physical_track=key,**observation))
        cause,recover=explain(code)
        times=t['grades']
        actual_applied={k:v.get("applied_weight") for k,v in parts.items()}
        view_counts=live.get("regional_observations")
        stats=(a.get("frame_quality") or {}).get("latest") or {}
        visibility=(a.get("head_integrity") or {}).get('classification')
        facts.append(dict(run=label,session_id=sid,number=n,physical_track=key,native_tracker=track.get('native_track_id'),
            native_ids=sorted(t['native']),first_capture_monotonic=t["first"],last_capture_monotonic=t["last"],
            crossing_utc=r["timestamp"],count_capture_monotonic=crossing.get("capture"),crossing_elapsed_s=crossing.get("elapsed_s"),
            source_loop=crossing.get("loop"),source_frame=crossing.get("position"),
            decision_monotonic=live.get("grade_received_monotonic"),last_quality_result_monotonic=live.get("last_result_at_monotonic"),
            first_graded_result_elapsed_s=times[0][0] if times else None,
            visible_seconds=round(t['last']-t['first'],5) if t["first"] is not None else None,
            track_seconds=track.get('track_duration_seconds'),detected_frames=t['seen'],
            opportunities=live.get("detection_observations",t['seen']),attempts=live.get('model2_attempts',t['attempts']),
            results=live.get('model2_results',t['results']),usable=audit.get('model2_observations',a.get("observation_count")),
            quality_usable_frames=stab.get("usable_frame_count"),candidate_frames=stab.get("candidate_frame_count"),
            skips=live.get('skipped'),trace_unscheduled=t['skips'],crop_attempts=live.get('crop_attempts'),
            crop_outcomes=live.get('crop_outcomes'),recovered_regions=live.get('crop_recovered_regions'),
            **{k.lower()+"_views":view_counts.get(k,0) if view_counts is not None else None for k in ('Head','Body','Tail')},
            best_confidence=live.get('best_assigned_parts'),regional_counts=stab.get('regional_observations'),
            grade=g,primary=code,secondary=audit.get('secondary'),failed=audit.get("failed_gates"),gate_details=audit.get('gate_details'),
            provisional=audit.get('provisional_grade'),support=audit.get('provisional_score'),runner_up=audit.get("second_grade"),
            second_support=audit.get("second_support"),margin=audit.get("grade_margin"),regions=audit.get("observed_regions"),
            missing=audit.get("missing_required_regions"),coverage=audit.get('coverage'),association=audit.get("association"),
            head_state=visibility,sampling=(stats.get('adaptive_segmentation') or {}).get("last_reason"),
            historical_uncertainty=stab.get('historical_uncertainty_counts'),
            first_to_count_ms=(a.get('conveyor_timing') or {}).get("first_detection_to_decision_ms"),
            availability={k:v.get('calculation_status') for k,v in parts.items() if k in families},
            eligibility={k:v.get('eligible') for k,v in parts.items() if k in families},
            applied=actual_applied,exclusions={k:v.get('exclusion_reason') for k,v in parts.items() if k in families},
            any_positive=any((actual_applied.get(k) or 0)>0 for k in families),crack_rule=code=='GR_LARGE_CRACK_CLASS_B',
            class_changed_by_fusion=fusion.get('changed_classification'),grade_samples=len(times),
            observed_failure=cause if g=='Ungraded' else None,recovery_requirement=recover if g=='Ungraded' else None,
            pre_decision_reasons=t['ungraded_reasons'],single_observation_audit=live.get('single_observation_audit'),
            independent_grade_verified=False,record_basis='committed event and trace'))
    db.close()
    facts.sort(key=lambda x:x['number'])
    assert len(facts)==len(ids)
    assert [x['number'] for x in facts]==list(range(1,len(facts)+1))
    write(label+"_graded_observations.csv",observations)
    write(label+"_anatomical_association.csv",sorted(associations,key=lambda r:r["number"]))
    return facts,features,traces
def emit(label,rows,features):
    write(label+'_audit.csv',rows)
    write(label+'_feature_detail.csv',features)
    print(label,len(rows),Counter(r['grade'] for r in rows),Counter(r['primary'] for r in rows),
        'weighted',sum(r['any_positive'] for r in rows),'crack',sum(r['crack_rule'] for r in rows))
if __name__=='__main__':
    emit('original',*original())
    for tag in sys.argv[1:]:
        rows,features,trace_info=analyze(tag.replace('_30',''),tag.endswith('_30'))
        emit(tag,rows,features)

