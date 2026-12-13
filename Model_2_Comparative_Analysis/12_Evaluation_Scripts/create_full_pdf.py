from pathlib import Path
import sys,textwrap,zipfile,csv,json,math,re,io
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.image import imread
O=Path(__file__).resolve().parents[1]; ROOT=O.parent; GRAPHS=O/'Graphs';RAW=O/'11_Raw_CSV_Data'; S=O/'12_Evaluation_Scripts';sys.path.insert(0,str(S/'pdf_dependencies'))
from pypdf import PdfReader,PdfWriter
dest=O/'Model_2_Complete_Comparison_and_Data_Final.pdf';intermediate=O/'12_Evaluation_Scripts/_complete_pdf_pages.tmp.pdf';archive=O/'12_Evaluation_Scripts/_complete_pdf_data.tmp.zip'
if dest.exists():raise FileExistsError(dest)
test=Path(r'C:\Users\User\Downloads\Tamban_Training\tamban_mask_comparison_400_v3\tamban_prepared_6luue6o9\prepared\datasets\test.coco.json')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
    for f in sorted(RAW.glob('*')):
        if f.is_file():z.write(f,'11_Raw_CSV_Data/'+f.name)
    for f in sorted(S.iterdir()):
        if f.is_file() and f.suffix in ['.py','.json'] and not f.name.startswith('_'):z.write(f,'12_Evaluation_Scripts/'+f.name)
    for f in sorted(GRAPHS.rglob('*')):
        if f.is_file() and f.suffix.lower() in ['.png','.svg']:z.write(f,'Graphs/'+f.relative_to(GRAPHS).as_posix())
    for f in [O/'Model_2_Comparison.xlsx',O/'Model_2_Analysis_Report.md',O/'README.md',test]:
        if f.exists():z.write(f,'source_test_annotations/test.coco.json' if f==test else f.name)
graphs=sorted(GRAPHS.rglob('*.png'));assert len(graphs)==45
plt.rcParams.update({'font.family':'DejaVu Sans','pdf.fonttype':42,'font.size':9})
pdf=PdfPages(intermediate,metadata={'Title':'Model 2 Complete Comparison, Graphs and Data','Author':'Tamban Fish Quality Assessment'})
page_num=0;bookmarks=[]
def base(title,subtitle=''):
    global page_num
    page_num+=1;fig=plt.figure(figsize=(11.7,8.3),facecolor='white');fig.text(.045,.955,title,fontsize=16,weight='bold',color='#123453',va='top')
    if subtitle:fig.text(.045,.91,subtitle,fontsize=9,color='#496275',va='top')
    fig.add_artist(plt.Line2D([.045,.955],[.88,.88],transform=fig.transFigure,color='#d9e3ea',lw=.8))
    fig.text(.045,.025,'Model 2 | 150-image provisional test split | Exact source data attached',fontsize=7.5,color='#687987');fig.text(.955,.025,str(page_num),ha='right',fontsize=8,color='#687987');return fig
def addline(fig,x,y,value,width=125,size=9,color='#263f52',weight='normal'):
    wrapped='\n'.join(textwrap.fill(a,width=width,break_long_words=False,break_on_hyphens=False) if a else '' for a in str(value).splitlines());fig.text(x,y,wrapped,fontsize=size,va='top',color=color,weight=weight,linespacing=1.3)
def close(fig):pdf.savefig(fig,dpi=150);plt.close(fig)
def mark(title):bookmarks.append((title,page_num))
mark('Start here')
fig=base('Model 2: complete comparison and data','All generated figures, the full discussion, numerical tables, and exact data files')
addline(fig,.05,.83,'The three supplied checkpoints were evaluated on 150 common test-split images with 2,039 annotated part masks. This PDF collects every generated graph and every CSV table from the comparison. It also contains the original machine-readable evidence as an attached ZIP.',width=125,size=11)
addline(fig,.05,.70,'How to navigate',size=12,weight='bold')
addline(fig,.05,.65,'Use the PDF bookmarks for the report, each graph category, each individual graph, and each data table. Every chart page includes its original filename and a reading note. The data tables are rounded for readability; the exact original values and prediction-mask encodings are in the attachment.',width=125,size=10)
addline(fig,.05,.52,'Open the attachment',size=12,weight='bold')
addline(fig,.05,.47,'Open this PDF in a reader that supports PDF attachments (for example Adobe Acrobat), then look for the paperclip / attachments panel. The attached ZIP contains all original graphs, CSV and JSONL prediction files, checkpoint and split audits, analysis scripts, report, Excel workbook, and test COCO annotations. Some browser PDF viewers do not show attachments.',width=125,size=10)
addline(fig,.05,.32,'Scientific limits',size=12,weight='bold')
addline(fig,.05,.27,'The test split is provisional: specimen-level independence and all historical training memberships could not be established. CPU timing is not a controlled live-conveyor benchmark. The original model checkpoints and source images are not embedded; they remain in their original folders.',width=125,size=10)
close(fig)
mark('Complete written report')
report=(O/'Model_2_Analysis_Report.md').read_text(encoding='utf8')
reportlines=[]
for line in report.splitlines():
    clean=line.replace('**','').replace('`','').replace('–','-').replace('≥','>=')
    if clean.startswith('|---'):continue
    if clean.startswith('|'):clean=clean.strip('|').replace('|','  |  ')
    if clean.startswith('#'):clean=clean.lstrip('#').strip().upper()
    reportlines.extend(textwrap.wrap(clean,width=125,break_long_words=False,break_on_hyphens=False) or [''])
for start in range(0,len(reportlines),40):
    fig=base('Complete results and discussion',f'Report text | Part {start//40+1}')
    fig.text(.05,.85,'\n'.join(reportlines[start:start+40]),fontsize=8.9,va='top',family='DejaVu Sans',linespacing=1.22,color='#263f52');close(fig)

def describe(path):
    section=path.parts[0];name=path.stem
    if section=='02_Confusion_Matrices':
        s='Rows are actual classes; columns are predicted classes. Matching is one-to-one using mask IoU >= 0.50 and confidence >= 0.25. Off-diagonal entries show class mismatches; background column/row show unmatched truth/predictions.'
        if 'Normalized' in path.parts or name=='normalized':s+=' Percentages are row-normalized; the background row and background/background cell are undefined, not zero.'
        else:s+=' Values are raw counts. Background/background is undefined.'
        return s+' The class-agnostic confusion-matrix matching can give diagonal counts different from the class-aware TP metric.'
    if section=='01_Performance_Metrics':
        d={'precision':'Fraction of retained predictions matched to a truth mask of the same class.','recall':'Fraction of annotated masks correctly matched by class.','F1':'Harmonic mean of class-aware micro precision and recall.','mask_mAP50':'COCO mask AP at mask IoU 0.50, averaged across supported classes.','mask_mAP75':'COCO mask AP at mask IoU 0.75, a stricter localization threshold.','mask_mAP50_95':'COCO mask AP averaged across IoU thresholds 0.50 through 0.95.','box_mAP50':'Bounding-box AP at IoU 0.50; this is not segmentation mask AP.','mean_matched_mask_IoU':'Mean mask IoU among correctly classified matches only; misses and false positives are excluded.','mean_matched_Dice':'Mean Dice among correctly classified matched masks only; this is not a whole-dataset Dice score.'}
        return d[name]+' Precision, recall and F1 use confidence 0.25 and mask IoU 0.50; AP integrates ranked predictions.'
    if section=='03_Per_Class_Analysis':return 'Comparison by the 12 grade-and-part classes. Inspect the support graph and the per-class CSV before interpreting differences; Rejected Head has only 27 ground-truth masks.'
    if section=='04_Training_Comparison':return 'Historical YOLO26 training and validation record only. The two Mask R-CNN best checkpoints do not include comparable complete histories; these curves are not a fair three-model convergence comparison.'
    if section=='05_Precision_Recall_Curves':return 'The curves show how class-aware micro precision, recall or F1 changes with the confidence threshold on this provisional test split. Do not select and validate a new threshold on the same test set.'
    if section=='06_Computational_Performance':return 'File size and parameter count describe model footprint. Measured CPU wall time includes decoding, prediction, mask pasting and RLE encoding; system contention and nonstandard warmup limit speed comparisons. This is not end-to-end conveyor FPS.'
    if section=='07_Segmentation_Comparison':return 'The same test image is shown with ground truth and each model output. Two examples were selected from the lowest and two from the highest mean per-image model F1. Colors and numeric IDs identify the class; predicted labels include confidence.'
    if section=='08_Error_Analysis':return 'TP, FP and FN use class-aware one-to-one matching at confidence 0.25 and mask IoU 0.50. False detection rate is FP/(TP+FP); missed detection rate is FN/(TP+FN). Counts are relative to the supplied annotations.'
    if section=='09_Overall_Model_Comparison':return 'Side-by-side metrics and tradeoffs for the common provisional split. AP uses ranked detections; fixed-threshold precision, recall and F1 use confidence 0.25. CPU timing includes decoding and mask encoding.'
    if section=='10_Final_Model_Recommendation':return 'Observed leaders for these measured metrics. YOLO26 is the leading candidate on this split for F1 and mask AP; independently verified testing and a representative end-to-end conveyor benchmark are still needed.'
    raise ValueError(path)
last=''
for f in graphs:
    rel=f.relative_to(GRAPHS);section=rel.parts[0]
    if section!=last:mark('Graphs: '+section);last=section
    mark('Graph: '+str(rel).replace('\\',' / '))
    fig=base(f'Graph {graphs.index(f)+1} of {len(graphs)}',str(rel).replace('\\',' / '));ax=fig.add_axes([.055,.24,.89,.61]);ax.imshow(imread(f));ax.axis('off')
    addline(fig,.055,.20,describe(rel),width=133,size=9);close(fig)

mark('All CSV data tables')
def formatted(v):
    if pd.isna(v):return 'N/A'
    if isinstance(v,float):return f'{v:.6f}'.rstrip('0').rstrip('.')
    return str(v)
for f in sorted(RAW.glob('*.csv')):
    data=pd.read_csv(f,keep_default_na=False);mark('Data: '+f.name)
    if data.empty:
        fig=base('Data table: '+f.name,'No data rows');close(fig);continue
    if f.name in ['availability.csv','checkpoint_provenance.csv']:
        for start in range(0,len(data),4):
            fig=base('Data: '+f.name,'Full exact values are also in the attached original CSV')
            y=.85
            for _,row in data.iloc[start:start+4].iterrows():
                for key,value in row.items():
                    s=f'{key}: {formatted(value)}';wrapped=textwrap.wrap(s,width=135,break_long_words=True,break_on_hyphens=False) or [''];fig.text(.05,y,'\n'.join(wrapped),fontsize=8.2,va='top',color='#263f52',linespacing=1.2);y-=.019*len(wrapped)
                y-=.018
            close(fig)
        continue
    keys=[k for k in ['Unnamed: 0','model','class','image_id','epoch','confidence'] if k in data.columns]
    other=[c for c in data.columns if c not in keys];chunks=[other[i:i+6] for i in range(0,len(other),6)] or [[]]
    for group_i,chunk in enumerate(chunks,1):
        cols=keys+chunk
        for start in range(0,len(data),25):
            fig=base('Data: '+f.name,f'Columns {group_i}/{len(chunks)} | Rows {start+1}-{min(start+25,len(data))} of {len(data)} | Full precision in attached CSV')
            display=[[formatted(v) if len(formatted(v))<=27 else formatted(v)[:24]+'...' for v in row] for row in data.loc[:,cols].iloc[start:start+25].itertuples(index=False,name=None)]
            ax=fig.add_axes([.04,.08,.92,.77]);ax.axis('off');t=ax.table(cellText=display,colLabels=[str(c)[:28] for c in cols],loc='upper center',cellLoc='center',colColours=['#e6eff5']*len(cols));t.auto_set_font_size(False);t.set_fontsize(7.0 if len(cols)>5 else 7.8);t.scale(1,1.20);close(fig)
pdf.close()
reader=PdfReader(str(intermediate));assert len(reader.pages)==page_num
writer=PdfWriter();writer.append(reader);writer.add_metadata({'/Title':'Model 2 Complete Comparison, Graphs and Data','/Subject':'Full evaluation report with 45 figures and exact data attachment'})
for label,index in bookmarks:writer.add_outline_item(label,index)
writer.add_attachment('Model_2_Exact_Data_and_Evidence.zip',archive.read_bytes())
with dest.open('wb') as stream:writer.write(stream)
check=PdfReader(str(dest));assert len(check.pages)==page_num and 'Model_2_Exact_Data_and_Evidence.zip' in check.attachments
intermediate.unlink();archive.unlink();print('Created',dest,'pages',page_num,'graph pages',len(graphs),'attachments',list(check.attachments))
