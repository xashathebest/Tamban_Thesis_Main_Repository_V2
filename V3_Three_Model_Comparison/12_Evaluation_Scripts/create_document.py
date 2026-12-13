from pathlib import Path
import csv, hashlib, json, datetime
from docx import Document
from docx.shared import Inches, Pt
R=Path(__file__).resolve().parents[2]; O=R/'V3_Three_Model_Comparison'; D=O/'11_Raw_CSV_Data'
models={'YOLO26':'YOLO26_Model2_V3.pt','ResNet50':'resnet50_maskrcnn_v3.pt','EfficientNet':'efficientnet_maskrcnn_v3.pt'}
metrics={r['model']:r for r in csv.DictReader((D/'overall_metrics.csv').open(encoding='utf-8',newline=''))}
classes=list(csv.DictReader((D/'per_class_metrics.csv').open(encoding='utf-8',newline='')))
def h(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
checks=[]
for name,filename in models.items():
 p=R/'Models _matrix'/filename
 checks.append({'model':name,'file':filename,'size_bytes':p.stat().st_size,'sha256':h(p),'prediction_records':sum(1 for _ in (D/({'YOLO26':'yolo','ResNet50':'resnet','EfficientNet':'efficientnet'}[name]+'_predictions.jsonl')).open(encoding='utf-8'))})
(D/'checkpoint_identity.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
rank=sorted(metrics,key=lambda n:float(metrics[n]['mask_mAP50_95']),reverse=True)
f1=sorted(metrics,key=lambda n:float(metrics[n]['F1']),reverse=True)
verdict=(f"{rank[0]} has the highest mask AP50–95 on this test split; {f1[0]} has the highest F1 at the fixed operating threshold. "+(f"{rank[0]} is the overall accuracy candidate because it leads both measures." if rank[0]==f1[0] else 'The measures disagree, so a single overall winner depends on application priorities.'))
lines=['# V3 model comparison and verdict','','## Verdict',verdict,'This is a provisional accuracy verdict for the available split, not proof of deployment superiority. Independence of specimens and prior training exposure is not established. Runtime and hardware efficiency require a separate controlled benchmark.','', '## Checkpoints and identity','All checkpoint files are under `Models _matrix`. SHA-256 hashes were recalculated for this comparison.']
for x in checks:lines.append(f"- {x['model']}: `{x['file']}`, {x['size_bytes']:,} bytes; SHA-256 `{x['sha256']}`; {x['prediction_records']} image records.")
lines += ['', '## Evaluation method','The same 150 prepared test images and 2,039 annotated instances were used, covering 12 grade/part classes. Source: `C:/Users/User/Downloads/Tamban_Training/tamban_mask_comparison_400_v3/tamban_prepared_6luue6o9/prepared/datasets/test.coco.json`. Categories are aligned to IDs 1–12. COCO AP uses class-aware matching across mask IoUs 0.50–0.95; precision, recall and F1 use confidence 0.25 and mask IoU 0.50. Candidate threshold 0.001, maximum 100 detections, NMS IoU 0.7; Mask R-CNN masks are thresholded at 0.5. Model-specific preprocessing remains in place.','The exact YOLO26 file was evaluated previously on CPU and its stored predictions reused; the two exact V3 Mask R-CNN files were evaluated for this report on an NVIDIA RTX 2050 GPU. Differences in hardware and execution time mean the stored time columns cannot support a speed ranking. No model training was performed.','', '| Model | Precision | Recall | F1 | Mask AP50 | Mask AP50–95 | TP | FP | FN |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for n in models:
 r=metrics[n];lines.append('| '+n+' | '+' | '.join(f"{float(r[k]):.4f}" for k in ['precision','recall','F1','mask_mAP50','mask_mAP50_95'])+' | '+' | '.join(r[k] for k in ['TP','FP','FN'])+' |')
lines+=['','Precision measures the share of predicted instances that match the correct class; recall measures the share of reference instances recovered. F1 balances both. AP summarizes ranking across confidence levels; AP50–95 also tests progressively stricter mask overlap. TP/FP/FN depend on the fixed confidence and IoU.','', '## Per-class checks']
for n in models:
 rows=[r for r in classes if r['model']==n and r['recall']]; worst=min(rows,key=lambda x:float(x['recall'])); best=max(rows,key=lambda x:float(x['F1']))
 lines.append(f"- {n}: lowest recall is {worst['class']} ({float(worst['recall']):.3f}; support {worst['support']}); highest F1 is {best['class']} ({float(best['F1']):.3f}).")
lines+=['','Per-class scores and support are in `11_Raw_CSV_Data/per_class_metrics.csv`. Confusion matrices use class-agnostic mask matching and therefore differ from the class-aware TP counts. Low-support class estimates can be unstable.','','## Limits and follow-up','- The split is provisional: no identical image bytes across prepared splits were reported in the earlier audit, but that does not prove distinct fish, sessions, altered photos, or absence of previous model exposure.','- Thresholds and preprocessing are fixed from the existing protocol; no confidence intervals or statistical significance tests were calculated. AP depends on the supplied annotations and category mappings.','- The two files named `*_best.pt` are different checkpoints and their results must not be substituted for the requested V3 weights.','- For a deployment decision, evaluate a new specimen/session-separated test set, select thresholds on validation data, inspect rejected-grade mistakes, and repeat a standardized end-to-end latency and resource benchmark on the target hardware.','', '## Files and reproducibility','`11_Raw_CSV_Data` contains predictions, metrics, per-image counts and confusion matrices. `01_Performance_Metrics`, `03_Per_Class_Analysis` and `08_Error_Analysis` contain figures. `12_Evaluation_Scripts/predict_v3.py` and `analyze_v3.py` are adapted from the prior comparison; they require the original source script and prepared dataset at the absolute paths in the scripts, Python packages from the original environment, and CUDA for the V3 runs. Prediction JSONL is resumable by image ID.','The YOLO prediction file was reused from `Model_2_Comparative_Analysis/11_Raw_CSV_Data/yolo_predictions.jsonl`. Its checkpoint hash matches the prior `checkpoint_audit.json`; the comparison protocol is documented in the prior `evaluation_protocol.json`.','']
text='\n'.join(lines);(O/'README.md').write_text(text,encoding='utf-8')
doc=Document();doc.add_heading('Three-model V3 comparison and verdict',0);doc.add_paragraph('Prepared 4 December 2026 | Model 2 instance segmentation')
for line in lines[2:]:
 if not line:continue
 if line.startswith('## '): doc.add_heading(line[3:],level=1)
 elif line.startswith('|---'):continue
 elif line.startswith('|'):
  cells=[x.strip() for x in line.strip('|').split('|')]
  if cells[0]=='Model':table=doc.add_table(rows=1, cols=len(cells));table.style='Light Shading Accent 1'; [setattr(c,'text',v) for c,v in zip(table.rows[0].cells,cells)]
  else:[setattr(c,'text',v) for c,v in zip(table.add_row().cells,cells)]
 elif line.startswith('- '):doc.add_paragraph(line[2:].replace('`',''),style='List Bullet')
 else:doc.add_paragraph(line.replace('`',''))
for file,title in [('01_Performance_Metrics/F1.png','F1 at the fixed operating point'),('01_Performance_Metrics/mask_mAP50_95.png','Mask AP50–95')]:
 p=O/file
 if p.exists():doc.add_heading(title,level=2);doc.add_picture(str(p),width=Inches(5.8))
doc.save(O/'V3_Model_Comparison_and_Verdict.docx')
print(verdict)

