from pathlib import Path
import zipfile,json,collections,sys
sys.path.insert(0,str(Path.cwd()))
from src.inference.crack_shadow import assess
path=Path.home()/'Downloads/fish-research-dataset_20261222_032135.zip'
z=zipfile.ZipFile(path)
def read(n):return json.loads(z.read(n))
names=z.namelist()
sid='ddcf92d8e5804aaf9da27d5f9c37f04a'
rows=[r for r in (read(n) for n in names if n.endswith('/recorded_ai_event.json')) if r['session_id']==sid]
e={r['track_id']:r for r in rows}
assert len(e)==len(rows)==50
a={k:v['analysis'] for k,v in e.items()}
logs=[r for f in sorted(Path('data/consolidated/live_diagnostics').glob('live*'),reverse=True) for l in f.read_text().splitlines() if (r:=json.loads(l))['session_id']==sid]
q=[r for r in logs if r['kind']=='quality_result']
def resolve(r):
 if isinstance(r,dict) and '$tamban_ref' in r:return resolve(read(r['$tamban_ref']))
 return r

import numpy as np
import hashlib
def summary(v):
    v=[float(x) for x in v if x is not None]
    return dict(n=len(v),**dict(zip(['p50','p90','p95','max'],np.round(np.percentile(v,[50,90,95,100]),3)))) if v else {}
out=dict(session=sid,archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),records=len(e),
    grades=collections.Counter(r['quality'] for r in e.values()),
    triggers=collections.Counter(a[k]['inspection_trigger'] for k in e),
    skips=sum((collections.Counter(a[k]['live_evidence']['skipped']) for k in e),collections.Counter()),
    record_ms=summary(a[k]['conveyor_timing']['first_detection_to_decision_ms'] for k in e))
ps=[a[k]['performance'] for k in e]
out['record_p90_nearest_rank_ms']=float(np.percentile(
    [v['conveyor_timing']['first_detection_to_decision_ms'] for v in a.values()], 90, method="inverted_cdf"))
out['crossing_first']={k:dict(record_ms=v["conveyor_timing"]["first_detection_to_decision_ms"],
    grade_received_ms=round((v["live_evidence"]["grade_received_monotonic"]-
        v["live_evidence"]["first_detection_monotonic"])*1000,3)
        if v["live_evidence"].get("grade_received_monotonic") is not None else None)
    for k,v in a.items() if v["inspection_trigger"]=="directional_crossing"}
out['quality_receipt_ms']=summary((v['grade_received_monotonic']-v['first_detection_monotonic'])*1000
    for v in [a[k]['live_evidence'] for k in e] if v.get('grade_received_monotonic') is not None)
out['legacy_fusion_modes']=collections.Counter(resolve(resolve(v.get('feature_fusion',{})).get('decision_fusion',{})).get('mode','absent') for v in a.values())
out['applied_weights']={k:{family:c.get('applied_weight') for family,c in resolve(v.get('supporting_feature_fusion',{})).get('components',{}).items()} for k,v in a.items()}
out['per_record_ms']={key:summary(p.get(key) for p in ps) for key in ['capture_to_evidence_ms','model2_inference_ms','structural_damage_ms','grading_engine_ms']}
out['per_record_ms']['segmentation_ms']=summary(p.get('mask_context',{}).get('segmentation_ms') for p in ps)
out['nonzero_segmentation_ms']=summary(v for p in ps if (v:=p.get('mask_context',{}).get('segmentation_ms')))
frames={p['observation_frame_id']:p for p in ps if 'observation_frame_id' in p}
out['selected_shared_frames_ms']={key:summary(p.get('mask_context',{}).get(key,p.get(key)) for p in frames.values()) for key in ['model2_inference_ms','segmentation_ms']}
out['tracks']={}
for k in (14,19,48,76):
    v=a[k]['live_evidence']
    t=a[k]['temporal_stability']
    out['tracks'][k]=dict(trigger=a[k]['inspection_trigger'],grade=e[k]['quality'],
        first_complete=v.get('single_observation_audit'), detections=v['detection_observations'],
        evidence_frames=t['evidence_bearing_frame_count'],reason=a[k].get('verdict_reason_code'),
        support=a[k].get('final_support'),record_ms=a[k]['conveyor_timing']['first_detection_to_decision_ms'],
        candidates=t['candidate_frame_count'],complete=t['complete_observations'],uncertainty=t['historical_uncertainty_counts'],
        crops=v['crop_outcomes'],attempts=v['model2_attempts'],results=v['model2_results'],skips=v['skipped'],
        final_frame=a[k]['performance']['observation_frame_id'],
        available_log=[{i:r.get(i) for i in ('frame_id','observations','reason','final_support','grade_locked','age_ms')} for r in q if str(r['identity'])==str(k)])
out['crack_review']={}
for k in (15,26,46,93):
    case={key:resolve(value) for key,value in a[k].items() if key in ('supporting_feature_fusion','whole_fish_feature_measurements','fish_id')}
    out['crack_review'][k]=assess(case,k,a[k]['inspection_source']['frame_id'])
print({k:v for k,v in out.items() if k not in ('tracks','crack_review','applied_weights')})
target=Path(__file__).with_name('session.json')
if target.exists():
    prior=json.loads(target.read_text())
    if prior['archive_sha256']==out['archive_sha256']:
        for k,track in out['tracks'].items():
            old=prior['tracks'][str(k)]['available_log']
            if len(old)>len(track['available_log']):
                track['available_log']=old
target.write_text(json.dumps(out,indent=2)+'\n')


