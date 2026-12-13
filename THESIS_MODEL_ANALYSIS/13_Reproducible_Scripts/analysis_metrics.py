"""Transparent box metrics from saved detections; no model inference here."""
import numpy as np

def ious(box, boxes):
    boxes=np.asarray(boxes,dtype=float).reshape(-1,4)
    box=np.asarray(box,dtype=float)
    inter=np.maximum(0,np.minimum(box[2:],boxes[:,2:])-np.maximum(box[:2],boxes[:,:2])).prod(axis=1)
    return inter/np.maximum(np.maximum(0,boxes[:,2:]-boxes[:,:2]).prod(axis=1)+np.maximum(0,box[2:]-box[:2]).prod()-inter,1e-12)

def evaluate(truth,predictions,names,confidence=.25,max_det=100):
    targets={r['image']:r for r in truth}
    capped=[]
    for row in predictions:
        keep=sorted(range(len(row['scores'])),key=lambda i:-row['scores'][i])[:max_det]
        capped.append({'image':row['image'],'boxes':[row['boxes'][i] for i in keep],
            'labels':[row['labels'][i] for i in keep],'scores':[row['scores'][i] for i in keep]})
    clsrows, curves, pooled=[],[],[]
    for cid,name in enumerate(names):
        gt={k:[b for b,l in zip(r['boxes'],r['labels']) if l==cid] for k,r in targets.items()}
        total=sum(map(len,gt.values()))
        ranked=sorted([(s,r['image'],i,b) for r in capped for i,(s,l,b) in enumerate(zip(r['scores'],r['labels'],r['boxes'])) if l==cid],key=lambda p:(-p[0],p[1],p[2]))
        aps=[]
        for threshold in np.linspace(.5,.95,10):
            used={k:set() for k in gt}; hits=[]
            for s,im,i,b in ranked:
                overlaps=ious(b,gt[im]); cand=[j for j,x in enumerate(overlaps) if j not in used[im] and x>=threshold-1e-9]
                match=max(cand,key=lambda j:overlaps[j]) if cand else None
                hits.append(int(match is not None))
                if match is not None: used[im].add(match)
            tp=np.cumsum(hits); prec=tp/np.arange(1,len(hits)+1); recall=tp/max(total,1)
            aps.append(float(np.mean([max(prec[recall>=r],default=0) for r in np.linspace(0,1,101)])) if total else None)
            if threshold==.5:
                pooled.extend((r[0],h,cid) for r,h in zip(ranked,hits))
                sel=[h for r,h in zip(ranked,hits) if r[0]>=confidence]
                num_tp=sum(sel); num_fp=len(sel)-num_tp; num_fn=total-num_tp
                p=num_tp/len(sel) if sel else 0.; rr=num_tp/total if total else None
                f1=2*num_tp/(2*num_tp+num_fp+num_fn) if total else None
        clsrows.append({'class_id':cid,'class':name,'support':total,'Precision':p if total else None,'Recall':rr,
            'F1':f1,'mAP50':aps[0],'mAP50_95':float(np.mean(aps)) if total else None,
            'tp':num_tp,'fp':num_fp,'fn':num_fn})
    for threshold in np.linspace(0,1,101):
        selected=[x for x in pooled if x[0]>=threshold]
        tp=sum(x[1] for x in selected); total=sum(len(r['labels']) for r in truth)
        p=tp/len(selected) if selected else 0; rr=tp/total if total else None
        curves.append({'confidence':float(threshold),'precision_micro':p,'recall_micro':rr,
            'f1_micro':2*tp/(total+len(selected)) if total else None})
    available=[r for r in clsrows if r['support']]
    overall={k:float(np.mean([r[k] for r in available])) if available else None for k in ['Precision','Recall','F1','mAP50','mAP50_95']}
    total=sum(r['support'] for r in available)
    overall.update({'weighted_'+k:sum(r[k]*r['support'] for r in available)/total if total else None for k in ['Precision','Recall','F1']})
    per_image=[]
    for row in capped:
        gt=targets[row['image']]; used=set();tp=0; predcount=0
        for s,l,b in sorted(zip(row['scores'],row['labels'],row['boxes']),reverse=True):
            if s<confidence: continue
            predcount+=1; overlaps=ious(b,gt['boxes'])
            cand=[i for i,x in enumerate(overlaps) if i not in used and x>=.5 and gt['labels'][i]==l]
            if cand: used.add(max(cand,key=lambda i:overlaps[i]));tp+=1
        per_image.append({'image':row['image'],'gt_instances':len(gt['labels']),'predicted_instances':predcount,
            'tp':tp,'fp':predcount-tp,'fn':len(gt['labels'])-tp})
    return {'overall':overall,'per_class':clsrows,'curves':curves,'per_image':per_image}

def confusion(truth,predictions,nclasses,confidence=.25,max_det=100):
    """Class-agnostic greedy IoU .5 association; rows truth, columns prediction.

    Unmatched detections/labels map to background. Background/background is N/A.
    This diagnostic is distinct from class-aware AP matching.
    """
    matrix=np.zeros((nclasses+1,nclasses+1),dtype=float)
    targets={r['image']:r for r in truth}
    for row in predictions:
        gt=targets[row['image']];used=set()
        for j in sorted(range(len(row['scores'])),key=lambda j:-row['scores'][j])[:max_det]:
            if row['scores'][j]<confidence: continue
            overlaps=ious(row['boxes'][j],gt['boxes']);cand=[i for i,x in enumerate(overlaps) if i not in used and x>=.5]
            if cand:
                i=max(cand,key=lambda i:overlaps[i]);used.add(i);matrix[gt['labels'][i],row['labels'][j]]+=1
            else: matrix[nclasses,row['labels'][j]]+=1
        for i,label in enumerate(gt['labels']):
            if i not in used:matrix[label,nclasses]+=1
    matrix[-1,-1]=np.nan
    return matrix
