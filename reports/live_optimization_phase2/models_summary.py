"""Summarize matched-region detection, grading and operating latency without reclassifying missed references."""
from collections import defaultdict
import numpy as np
from run_benchmarks import cases
from events import read,write,out,grades
from compare import stats

def div(x,n):
    return round(float(x/n),6) if n else None

def scores(m):
    out={}
    f1=[]
    for i,k in enumerate(['A','B','C','Rejected']):
        tp=m[i,i]
        out[k+'_precision']=div(tp,m[:,i].sum())
        out[k+'_recall']=div(tp,m[i,:].sum())
        f1.append(div(2*tp,m[i,:].sum()+m[:,i].sum()))
    hits=m[:4,:4].sum()
    correct=m[:4,:4].trace()
    total=m[:4,:].sum()
    out.update(reference_parts=int(total),predictions=int(m[:,:4].sum()),matched=int(hits),
               unmatched_predictions=int(m[4,:4].sum()),missed=int(m[:4,4].sum()),
               region_recall=div(hits,total),region_precision=div(hits,m[:,:4].sum()),
               grade_accuracy_matched=div(correct,hits),grade_correct_all_gt=div(correct,total),
               macro_f1=round(float(np.mean(f1)),6) if None not in f1 else None,
               rejected_predicted_as_accepted=div(m[3,:3].sum(),m[3,:].sum()))
    return out

def main():
    frames=[];outcomes=[];stages=[];matrices=[];recs=[];combined=[]
    for mid,size in cases:
        tag=mid+'_'+str(size)
        framefile=out/(tag+'_frames.csv')
        video=read(framefile) if framefile.exists() else []
        results=read(out/(tag+'_outcomes.csv')) if framefile.exists() else []
        if video:
            files=[(x["file"],x["sample"]) for x in video]
            if frames:assert frames==files
            frames=files
            assert len(frames)==72
        if not (out/(tag+'_confusion.csv')).exists():continue
        adapter=read(out/(tag+'_adapter.csv'))
        rows=read(out/(tag+'_confusion.csv'))
        matrix=defaultdict(lambda:np.zeros((5,5),dtype=int))
        for r in rows:
            i=(*grades[:4],'unmatched prediction').index(r['reference'])
            j=(*grades[:4],'missed region').index(r['predicted'])
            for k in ('All',r['region']):
                matrix[r['split'],r['threshold'],k][i,j]+=int(r['count'])
            combined.append(r)
        for (split,threshold,region),m in matrix.items():
            recs.append(dict(model=mid,size=size,split=split,threshold=threshold,region=region,**scores(m)))
        for split in sorted(set(r['split'] for r in adapter)):
            a=[r for r in adapter if r['split']==split]
            latency={}
            for stage in ('preprocess_ms','native_inference_ms','postprocess_ms','mask_projection_ms','adapter_ms'):
                times=[float(r[stage]) for r in a if r[stage]]
                if times:
                    stage_stats=stats(times)
                    stages.append(dict(model=mid,size=size,split=split,stage=stage,**stage_stats))
                    latency[stage]=stage_stats['mean']
            recall={region+'_mask_recall':scores(matrix[split,"0.25",region])['region_recall'] for region in ('Head','Body','Tail')}
            extras={}
            if video:
                def count(key):return sum(int(r[key]) for r in video)
                total=count("tracked_evidence")
                times=[float(r["ms"]) for r in video]
                t=stats(times)
                stages.append(dict(model=mid,size=size,split="replay",stage="synchronous_process_frame",**t))
                extras=dict(inline_frames=len(times),inline_processing_mean_ms=t['mean'],inline_p95_ms=t['p95'],
                    inline_fps=div(1000,t['mean']),inline_peak_rss_mib=max(float(r['rss_mib']) for r in video),
                    inline_peak_gpu_mib=max(float(r['peak_allocated_mib']) for r in video),
                    track_frame_samples=total,graded_track_frame_fraction=div(count('graded_samples'),total),
                    eligible_track_frame_fraction=div(count('eligible_samples'),total),
                    ambiguous_track_frame_fraction=div(count('ambiguous_sample'),total),
                    sampled_crossings=len(results),ungraded_crossings=sum(r['grade']=='Ungraded' for r in results),
                    sampled_crossing_coverage=div(sum(r['grade']!='Ungraded' for r in results),len(results)))
            outcomes.append(dict(model=mid,size=size,split=split,adapter_floor=a[0]['floor'],evaluation_floor=.25,images=len(a),
                **latency,native_fps=div(1000,latency.get('native_inference_ms')),adapter_fps=div(1000,latency['adapter_ms']),
                peak_allocated_mib=max(float(r['peak_mib']) for r in a),peak_rss_mib=max(float(r['rss_mib']) for r in a),
                peak_private_mib=max(float(r['private_mib']) for r in a),**recall,**scores(matrix[split,'0.25','All']),
                **extras,verified_part_owner_accuracy=None,verified_whole_fish_accuracy=None,verified_whole_fish_coverage=None))
    if outcomes:
        write('MODEL_BENCHMARKS.csv',outcomes)
        write('MODEL2_SENSITIVITY.csv',recs)
        write('MODEL2_CONFUSION.csv',combined)
        write('MODEL_LATENCY.csv',stages)
    print(len(outcomes),'model/size/split evaluations')
if __name__=='__main__':main()

