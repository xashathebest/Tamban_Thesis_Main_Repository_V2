"""Inference only, CPU, one model at a time; resumable original-pixel COCO RLE."""
import os,sys,json,ast,time,hashlib,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'V3_Three_Model_Comparison'
os.environ['YOLO_CONFIG_DIR']=str(OUT/'12_Evaluation_Scripts/runtime_settings');os.environ['YOLO_OFFLINE']='true';os.environ['OMP_NUM_THREADS']='3';os.environ['MKL_NUM_THREADS']='3'
import numpy as np,torch,torchvision,cv2
from PIL import Image
from torch import nn
from torchvision.transforms.functional import pil_to_tensor
from pycocotools import mask as mask_utils
from ultralytics import YOLO
from ultralytics.data.augment import LetterBox
from ultralytics.models.yolo.segment.predict import SegmentationPredictor
from ultralytics.engine.results import Results
from ultralytics.utils import ops
torch.set_num_threads(3)
source=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\single_cell_source.py')
tree=ast.parse(source.read_text(encoding='utf-8'))
names={'build_torch_segmenter','_seg_forward_rois','_seg_output_rows','CocoMaskPredictor','_predict_yolo_model'}
functions=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
assert len(functions)==len(names)
TORCH_SEGMENTER_NAMES={'efficientnet_maskrcnn':'EfficientNetV2-S + FPN Mask R-CNN','resnet_maskrcnn':'Mask R-CNN ResNet50-FPN V2'}
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),globals())
DATA=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets')
truth=json.loads((DATA/'test.coco.json').read_text(encoding='utf-8'));classes=[x['name'] for x in truth['categories']]
modelname=sys.argv[1];limit=int(sys.argv[2]) if len(sys.argv)>2 else len(truth['images'])
paths={'efficientnet':ROOT/'Models _matrix/efficientnet_maskrcnn_v3.pt','resnet':ROOT/'Models _matrix/resnet50_maskrcnn_v3.pt','yolo':ROOT/'Models _matrix/YOLO26_Model2_V3.pt'}
path=paths[modelname]; target=OUT/'11_Raw_CSV_Data'/f'{modelname}_predictions.jsonl';target.parent.mkdir(exist_ok=True)
existing={json.loads(line)['image_id'] for line in target.read_text(encoding='utf-8').splitlines()} if target.exists() else set()
if modelname=='yolo':
    y=YOLO(str(path));model=y.model.float().cpu().eval();assert list(model.names.values())==classes;cfg={'detector_size':1024,'max_detections':100,'nms_iou':.7}
else:
    ck=torch.load(path,map_location='cpu',weights_only=False);assert [c['name'] for c in ck['categories']]==classes
    cfg=ck['config'].copy();cfg.update(detector_size=1024,evaluation_confidence=.001,max_detections=100,nms_iou=.7)
    model=build_torch_segmenter(ck['kind'],ck['categories'],cfg,pretrained=False);model.load_state_dict(ck['model_state'],strict=True);del ck;model.cuda().eval()
print('model',modelname,'parameters',sum(p.numel() for p in model.parameters()),'completed',len(existing),flush=True)
for i,im in enumerate(truth['images'][:limit]):
    if im['id'] in existing:continue
    image_path=DATA/im['file_name'];assert image_path.is_file(),image_path
    start=time.perf_counter()
    if modelname=='yolo':rows=_predict_yolo_model(model,image_path,cfg,conf=.001,image_id=im['id'])
    else:
        with Image.open(image_path) as src: image=src.convert('RGB')
        original=image.size;max_side=1920;scale=min(1,max_side/max(original));size=tuple(max(1,round(d*scale)) for d in original)
        if size!=original:image=image.resize(size,Image.Resampling.BILINEAR)
        with torch.inference_mode():output=_seg_forward_rois(model,[pil_to_tensor(image).float().div(255).cuda()])[0]
        rows=_seg_output_rows(output,im['id'],original_size=original,conf=.001)
    elapsed=time.perf_counter()-start
    with target.open('a',encoding='utf-8') as f:f.write(json.dumps({'image_id':im['id'],'elapsed_seconds_including_decode_rle':elapsed,'predictions':rows},separators=(',',':'))+'\n')
    print(modelname,i+1,'/',len(truth['images']),'predictions',len(rows),'seconds',round(elapsed,2),flush=True)
