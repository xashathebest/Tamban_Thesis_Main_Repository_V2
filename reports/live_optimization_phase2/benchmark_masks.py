"""In-process adapter output compared with native validation and held-out COCO RLE.
Run from the application directory with model ID and inference size, one process per case.
"""
from pathlib import Path
import collections,csv,hashlib,json,sys,time,zipfile
import cv2,psutil,numpy as np,torch
from pycocotools import mask as coco
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,str(Path.cwd()))
from src.inference.model_registry import get_model_registry
from src.inference.model_adapters import create_part_adapter
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES

out=Path(__file__).resolve().parent
mid=sys.argv[1]
size=int(sys.argv[2])
tag=f"{mid}_{size}"
reg=get_model_registry()
entry=reg.get_model(mid)
p=reg.resolve_checkpoint_path(entry)
assert mid in {"yolo26_v3_seg","resnet50_maskrcnn_v3","efficientnet_maskrcnn_v3","yolo26n_seg_exp4"}
assert entry.sha256 and hashlib.file_digest(p.open("rb"),"sha256").hexdigest()==entry.sha256
assert torch.cuda.is_available()
adapter=create_part_adapter(entry,p)
assert adapter.load(device='cuda:0',fp16=False),adapter.error
adapter.benchmark_stages=True
if not mid.startswith("yolo"):assert size==entry.input_size
proc=psutil.Process()
z=zipfile.ZipFile(Path.home()/'Downloads/Tamban_Training/tamban_mask_comparison_400_v3/Cleaned_Training_Dataset.zip')
splits=['val','test'] if size==entry.input_size else ['val']
trace=[]
conf=[]
regions=('Body','Head','Tail')
grades=('Class A','Class B','Class C','Rejected')
def predict(image,floor):
    torch.cuda.synchronize()
    start=time.perf_counter()
    selected,raw=adapter.predict(image,floor,size)
    torch.cuda.synchronize()
    return selected,(time.perf_counter()-start)*1e3,dict(adapter.last_stage_ms)

def rle(item,h,w):
    if item.mask and len(item.mask)>=3:
        xy=np.rint(np.array(item.mask)).astype(np.int32)
        x,y,bw,bh=cv2.boundingRect(xy)
        # Encode exactly the deployed native polygon on the original image grid.
        image=np.zeros((h,w),np.uint8)
        cv2.fillPoly(image,[xy],1)
        return coco.encode(np.asfortranarray(image))
    return {'size':[h,w],'counts':coco.encode(np.zeros((h,w),dtype=np.uint8,order='F'))['counts']}

def decode(image):
    a=cv2.imdecode(np.frombuffer(z.read("datasets/"+image["file_name"]),np.uint8),cv2.IMREAD_COLOR)
    assert a.shape[:2]==(image['height'],image['width'])
    return a

for split in splits:
    data=json.loads(z.read('datasets/'+split+'.coco.json'))
    assert all(SOURCE_CLASSES[c["id"]-1]==c["name"] for c in data["categories"])
    anns=collections.defaultdict(list)
    for a in data['annotations']:anns[a['image_id']].append(a)
    images=sorted(data["images"],key=lambda a:a["id"])
    floor=.2 if split=="val" else .25
    thresholds=(.2,.25,.30,.4) if split=="val" else (.25,)
    matrix={value:np.zeros((3,5,5),dtype=np.int64) for value in thresholds}
    assert all('size' in a['segmentation'] for a in data['annotations'])
    for item in images[:5]:predict(decode(item),floor)
    torch.cuda.reset_peak_memory_stats()
    for ix,item in enumerate(images):
        image=decode(item)
        truth=anns[item["id"]]
        gt=np.array([a['category_id']-1 for a in truth],dtype=int)
        pred,ms,stages=predict(image,floor)
        scores=np.array([a.confidence for a in pred])
        ids=np.array([a.source_class_id for a in pred],dtype=int)
        obs=[]
        for a in truth:
            v=dict(a['segmentation'])
            if isinstance(v['counts'],str):v['counts']=v['counts'].encode('ascii')
            obs.append(v)
        masks=[rle(x,*image.shape[:2]) for x in pred]
        ious=(np.asarray(coco.iou(masks,obs,[0]*len(truth))) if masks and truth else np.zeros((len(pred),len(gt))))
        for threshold,counts in matrix.items():
            for region in range(3):
                actual=np.nonzero(gt%3==region)[0]
                proposed=np.nonzero((ids%3==region)&(scores>=threshold))[0]
                overlap=ious[np.ix_(proposed,actual)]
                loss=np.where(overlap>=.5,1-overlap,1e6)
                pi,gi=linear_sum_assignment(loss)
                matched_a,matched_b=set(),set()
                for i,j in zip(pi,gi):
                    if overlap[i,j]<.5:continue
                    a,b=actual[j],proposed[i]
                    counts[region,gt[a]//3,ids[b]//3]+=1
                    matched_a.add(a);matched_b.add(b)
                for a in set(actual)-matched_a:counts[region,gt[a]//3,4]+=1
                for b in set(proposed)-matched_b:counts[region,4,ids[b]//3]+=1
        trace.append(dict(model=mid,size=size,split=split,frame=item['file_name'],floor=floor,
            preprocess_ms=stages.get('preprocess'),native_inference_ms=stages.get('inference'),
            postprocess_ms=stages.get('postprocess'),mask_projection_ms=stages.get('mask_projection'),
            adapter_ms=ms,parts_at_025=int((scores>=.25).sum()),
            retained_polygons=sum(bool(p.mask) and p.confidence>=.25 for p in pred),
            rss_mib=proc.memory_info().rss/2**20,private_mib=proc.memory_info().private/2**20,
            allocated_mib=torch.cuda.memory_allocated()/2**20,reserved_mib=torch.cuda.memory_reserved()/2**20,
            peak_mib=torch.cuda.max_memory_allocated()/2**20))
        if (ix+1)%50==0:print(mid,size,split,ix+1,flush=True)
    for t,m in matrix.items():
        assert m[:,:4,:].sum()==len(data["annotations"])
        for ri,region in enumerate(regions):
            for i,label in enumerate([*grades,'unmatched prediction']):
                for j,response in enumerate([*grades,'missed region']):
                    conf.append(dict(model=mid,size=size,split=split,threshold=t,region=region,
                                     reference=label,predicted=response,count=m[ri,i,j]))
    for suffix,items in [('adapter',trace),('confusion',conf)]:
        with (out/f'{tag}_{suffix}.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
    print('done',tag,split,len(images),len(data["annotations"]),flush=True)

