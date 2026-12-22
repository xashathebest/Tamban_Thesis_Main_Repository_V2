"""Produce run and event comparisons from the replay traces. Run from the application directory."""
import csv, json, statistics, sys
from collections import Counter,defaultdict
from math import isfinite
import numpy as np
from events import read,write,original,analyze,emit,out,prev,folder,grades,families
def stats(values):
    arr=np.asarray(values,dtype=float)
    if not len(arr):return {}
    assert np.all(np.isfinite(arr))
    return dict(n=len(arr),**{k:round(float(v),4) for k,v in zip(("mean","p50","p95","p99","max"),
                   (arr.mean(),*np.percentile(arr,[50,95,99]),arr.max()))})
def overlap(a,b):
    i=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return i/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-i)
def paired(first,second):
    before,_,traces=first
    after,_,tracks=second
    candidates=defaultdict(list)
    other=Counter()
    for a in before:
        for b in after:
            if a['source_loop']!=b['source_loop'] or a['source_frame'] is None or b['source_frame'] is None:continue
            left=traces[a["physical_track"]]["boxes"]
            right=tracks[b["physical_track"]]["boxes"]
            shared=left.keys() & right.keys()
            scores=[overlap(left[k],right[k]) for k in shared]
            if len(scores)<2 or statistics.median(scores)<.7 or sum(s>=.7 for s in scores)<2:continue
            candidates[a['number']].append((b,len(scores),round(statistics.median(scores),4)))
            other[b['number']]+=1
    matches=[]
    for a in before:
        choices=candidates[a['number']]
        ok=len(choices)==1 and other[choices[0][0]['number']]==1
        b,n,iou=choices[0] if ok else ({},None,None)
        matches.append(dict(before_number=a['number'],previous=a['grade'],previous_reason=a['primary'],
                      before_loop=a['source_loop'],before_frame=a['source_frame'],before_usable=a['usable'],
                      candidate_count=len(choices),alignment="unique common-frame geometry" if ok else "unresolved",
                      matched_frames=n,median_iou=iou,after_number=b.get('number'),after_frame=b.get('source_frame'),
                      after_grade=b.get('grade'),after_reason=b.get('primary'),after_usable=b.get('usable'),
                      after_regions=b.get('regions'),after_eligible=b.get('eligibility'),after_crop_recovered=b.get('recovered_regions'),
                      verified_physical_identity=False,independent_grade_verified=False))
    write('fresh_event_alignment.csv',matches)
    print("common-frame pairings",Counter((m["previous"]=="Ungraded",m["after_grade"] or "unknown") for m in matches))
def prior_comparison(old,after):
    # A count bracket measures wall-clock proximity only. Never treat it as verified correspondence.
    base=json.loads((out/'baseline.json').read_text())
    start=base['offset']
    length=base['frames']-1-start
    brackets=[]
    for a in old:
        if a['grade']!='Ungraded':continue
        low=a['previous_source_counter'];high=a['next_source_counter']
        temporal=[b for b in after if b.get('source_frame') is not None and
                  low<=b['source_loop']*length+b['source_frame']-start+1<=high]
        brackets.append({**a,'alignment':'unverified - no original geometry or reference labels',
            'possible_temporal_neighbors_only':[b["number"] for b in temporal],
            'neighbor_results_only':[b['grade'] for b in temporal],
            'neighbor_reasons_only':[b['primary'] for b in temporal],
            'new_result':None,'recovered_evidence':None,'new_decision_reason':None,
            'independently_verified':False})
    assert len(brackets)==30
    write("UNGRADED_EVENT_COMPARISON.csv",brackets)
def summarize(labels,data):
    stages=[];density=[];memory=[];times=[];before_after=[];weights=[];reasons=[]
    for label in labels:
        case={"original":prev/"gpu_soak.json","soak60_30":out/"soak60_first1800.json"}.get(label,out/(label+'.json'))
        meta=json.loads(case.read_text())
        run="soak60" if label=="soak60_30" else label
        dur=meta['seconds']
        perf=meta.get('performance',meta.get('runtime'))
        c=perf['counters']
        q=meta['quality']
        events,features=data[label][:2]
        assert len(events)==sum(q.values())==meta["saved"]
        assert Counter(x["grade"] for x in events)==Counter(q)
        occurrence=Counter(x["primary"] for x in events if x["grade"]=="Ungraded")
        for k,v in occurrence.items():reasons.append(dict(run=label,reason=k,count=v))
        for name in families:
            ff=[m for m in features if m['feature']==name]
            assert len(ff)==len(events)
            weights.append(dict(run=label,feature=name,events=len(ff),recorded_measurement_status=sum(bool(m["calculated"]) for m in ff),
                measured=sum(m['calculated']=='measured' for m in ff),reliable=sum(m["reliable"] is True for m in ff),
                eligible=sum(m["eligible"] is True for m in ff),positive=sum((m['applied'] or 0)>0 for m in ff),
                eligible_recorded=sum(m["eligible"] is not None for m in ff),
                mean_applied=round(statistics.mean([m["applied"] for m in ff if m["applied"] is not None]),6)
                    if any(m["applied"] is not None for m in ff) else None,
                nonzero_support_delta=sum(bool(m["final_support_delta"]) for m in ff),
                counterfactual_recorded=sum(m["counterfactual_class_changed"] is not None for m in ff),
                class_changed=sum(m["counterfactual_class_changed"] is True for m in ff),
                exclusions=Counter(m.get("excluded") for m in ff if m.get("excluded"))))
        stage=defaultdict(list);by_min=defaultdict(list);series=[];mem=[];dens=defaultdict(list)
        if label!='original':
            with (folder(run)/'stage.csv').open() as f:
                for x in csv.reader(f):
                    if x[0]=="elapsed":continue
                    t=float(x[0])
                    if label=="soak60_30" and t>dur:break
                    stage[x[1]].append(float(x[2]))
                    if x[1]=='capture_to_publish':by_min[int(t//60)].append(float(x[2]))
            with (folder(run)/'trace.jsonl').open() as f:
                for line in f:
                    if not line.endswith('\n'):break
                    v=json.loads(line)
                    if label=='soak60_30' and v['t']>dur:break
                    if v['kind']!='frame':continue
                    n=len(v['detections']); dt=v['timings']['total_processing_ms']
                    dens[str(n) if n<5 else '5+'].append(dt)
                    dens['overlap' if v.get('overlap') else 'no_overlap'].append(dt)
                    dens['scheduled' if v['attempts'] else 'no_submission'].append(dt)
            for k,s in dens.items():density.append(dict(run=label,scope=k,**stats(s)))
            for k,s in stage.items():stages.append(dict(run=label,stage=k,unit='ms',**stats(s)))
            mem=[x for x in read(folder(run)/'memory.csv') if float(x["seconds"])<=dur+.1]
            write(label+'_memory.csv',mem)
            for lower,upper in ((0,dur),(600,dur),(max(0,dur-600),dur)):
                selected=[r for r in mem if lower<=float(r["seconds"])<=upper]
                for field in list(mem[0])[1:]:
                    vs=[float(x[field]) for x in selected]
                    slope=np.polyfit([float(x['seconds'])/60 for x in selected],vs,1)[0] if len(vs)>1 else None
                    memory.append(dict(run=label,start=lower,end=round(upper,2),metric=field,
                        first=vs[0],last=vs[-1],slope_per_min=round(slope,5) if slope is not None else None,**stats(vs)))
            prior=mem[0]
            for x in mem[1:]:
                t=float(x["seconds"])
                delta=t-float(prior["seconds"])
                series.append(dict(run=label,seconds=t,
                    processed_fps=round((int(x["published"])-int(prior["published"]))/delta,3),
                    preview_fps=round((int(x["preview"])-int(prior["preview"]))/delta,3),
                    last_frame_age_ms=x["latest_age_ms"],rss_mib=x['rss_mib'],private_mib=x['private_mib'],
                    gpu_mib=x['gpu_allocated_mib'],reserved_mib=x['gpu_reserved_mib'],active=x['active_ids']))
                prior=x
            times.extend(series)
            for minute,vs in by_min.items():
                if minute*60<dur-1:stages.append(dict(run=label,stage="age_minute_"+str(minute+1),unit="ms",**stats(vs)))
        def p95(key):
            if label=='original':return perf['timings'].get(key,{}).get('p95')
            return stats(stage.get(key,[])).get("p95")
        def peak(key):return max((float(x[key]) for x in mem),default=None)
        before_after.append(dict(run=label,seconds=round(dur,2),reference_fish=None,counted=sum(q.values()),saved=meta["saved"],
            unique_physical_fish=None,duplicate_db_keys=len(events)-len(set(x["physical_track"] for x in events)),
            duplicate_physical_events=None,missed_physical=None,max_internal_id=max(x['physical_track'] for x in events),
            **q,coverage_pct=round(100*(len(events)-q['Ungraded'])/len(events),2),ungraded_pct=round(100*q['Ungraded']/len(events),2),
            verified_accuracy=None,missing_temporal=occurrence["UG_TEMPORAL_EVIDENCE"],missing_anatomy=occurrence["UG_MISSING_PART_EVIDENCE"],
            any_measured=sum(any(v=="measured" for v in (r.get("availability") or {}).values()) for r in events),
            measurement_status_known=sum(bool(r.get("availability")) for r in events),
            any_positive_weight=sum(r['any_positive'] for r in events),large_crack_rule=sum(r['crack_rule'] for r in events),
            processed_frames=c['processed_frame'],preview_frames=c["raw_preview_received"],
            processing_fps=round(c['processed_frame']/dur,3),preview_fps=round(c["raw_preview_received"]/dur,3),
            p95_age_ms=p95("capture_to_publish"),p95_processing_ms=p95("total_processing"),p95_quality_result_ms=p95("capture_to_quality_result"),
            p95_quality_batch_ms=p95("quality_batch"),p95_first_to_count_ms=p95("first_detection_to_decision"),
            latency_scope='last 600 per stage' if label=='original' else 'all recorded samples',
            peak_gpu_allocated_mib=peak('gpu_peak_mib'),peak_rss_mib=peak('rss_mib'),peak_private_mib=peak('private_mib'),
            reconnects=meta['audit_events'].get('camera_recovered',0),unexpected_reconnects=max(0,meta['audit_events'].get('camera_recovered',0)-1)))
    for name,items in [('BEFORE_AFTER_COMPARISON',before_after),('FEATURE_SUMMARY',weights),('REASONS',reasons),
                       ('STAGE_LATENCY',stages),('DENSITY',density),('MEMORY_SUMMARY',memory),('SERIES',times)]:
        write(name+'.csv',items)
if __name__=='__main__':
    data={'original':original()}
    emit('original',*data['original'])
    for label in ('baseline','soak60_30','soak60'):
        if label!='baseline' and not (out/('soak60_first1800.json' if label=='soak60_30' else 'soak60.json')).exists():continue
        data[label]=analyze(label.replace('_30',''),label.endswith('_30'))
        emit(label,*data[label][:2])
    if 'soak60_30' in data:
        paired(data['baseline'],data['soak60_30'])
        prior_comparison(data['original'][0],data['soak60_30'][0])
    summarize(list(data),data)

