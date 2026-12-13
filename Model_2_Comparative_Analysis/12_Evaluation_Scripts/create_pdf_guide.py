"""Build a readable illustrated PDF guide from the existing evaluation results."""
from pathlib import Path
import textwrap
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.image import imread

O=Path(__file__).resolve().parents[1];G=O/'Graphs';df=pd.read_csv(O/'11_Raw_CSV_Data/overall_metrics.csv').set_index('model')
out=O/'Model_2_Graphs_and_Data_Guide.pdf'
plt.rcParams.update({'font.family':'DejaVu Sans','pdf.fonttype':42,'font.size':10})
pdf=PdfPages(out,metadata={'Title':'Model 2 Graphs and Data Guide','Author':'Tamban Fish Quality Assessment','Subject':'How to navigate and interpret the three-model segmentation comparison'})
n=0
def page(title,subtitle=''):
    global n
    n+=1;fig=plt.figure(figsize=(11.7,8.3),facecolor='white')
    fig.text(.06,.94,title,fontsize=21,weight='bold',color='#153451',va='top')
    if subtitle:fig.text(.06,.885,subtitle,fontsize=10,color='#4a6175',va='top')
    fig.add_artist(plt.Line2D([.06,.94],[.855,.855],transform=fig.transFigure,color='#d9e3ea',lw=1))
    fig.text(.06,.035,'Model 2 comparative analysis | Provisional test results',fontsize=8,color='#627486')
    fig.text(.94,.035,str(n),fontsize=8,color='#627486',ha='right')
    return fig
def text(fig,x,y,s,width=95,size=10,color='#243b53',bold=False,linespace=1.35):
    wrapped='\n'.join(textwrap.fill(part,width=width,break_long_words=False,break_on_hyphens=False) if part else '' for part in s.split('\n'))
    fig.text(x,y,wrapped,fontsize=size,color=color,va='top',weight='bold' if bold else 'normal',linespacing=linespace)
def image(fig,relative,box):
    ax=fig.add_axes(box);ax.imshow(imread(G/relative));ax.set_axis_off()
def done(fig):pdf.savefig(fig,dpi=160);plt.close(fig)

fig=page('Model 2: graphs and data guide','A practical guide to the three trained segmentation checkpoints')
text(fig,.06,.82,'What was evaluated',bold=True,size=13)
text(fig,.06,.77,'YOLO26 segmentation, ResNet50 Mask R-CNN and EfficientNet Mask R-CNN were evaluated on the same 150 test-split images, containing 2,039 annotated masks across 12 grade-and-body-part classes.',width=110,size=11)
text(fig,.06,.67,'At a confidence threshold of 0.25 and mask IoU threshold of 0.50:',bold=True,size=11)
columns=['Model','Precision','Recall','F1','Mask AP50-95']
rows=[[v]+[f'{100*df.loc[v,c]:.1f}%' for c in ['precision','recall','F1','mask_mAP50_95']] for v in ['YOLO26','ResNet50','EfficientNet']]
ax=fig.add_axes([.06,.41,.88,.22]);ax.axis('off');t=ax.table(cellText=rows,colLabels=columns,loc='center',cellLoc='center',colColours=['#e5eff5']*5);t.auto_set_font_size(False);t.set_fontsize(11);t.scale(1,1.9)
text(fig,.06,.36,'Read this carefully',bold=True,size=12)
text(fig,.06,.32,'YOLO26 has the highest measured F1 and mask AP in this comparison. The test split is provisional: independent fish and complete training-set separation have not been established. The results do not prove real-time conveyor readiness.',width=110,size=10)
text(fig,.06,.18,'Your graph folder: Desktop > Model_2_Comparative_Graphs',bold=True,size=11)
text(fig,.06,.135,'Detailed report and Excel workbook: Downloads > Tamban_Thesis_Main_Repository > Model_2_Comparative_Analysis',width=105,size=9)
done(fig)

fig=page('How to read a confusion matrix','All three matrices use the same mask-matching settings')
text(fig,.06,.82,'1. Read the rows as the actual annotated class. Read the columns as the class predicted by the model. A_Body means Grade A Body; R_Head means Rejected Head.',width=112,size=11)
text(fig,.06,.73,'2. Diagonal cells show matches where the class agrees. An off-diagonal cell shows a matched mask assigned a different class. The Background column contains unmatched ground-truth masks; the Background row contains unmatched predictions.',width=112,size=11)
text(fig,.06,.62,'3. Matching uses predicted confidence >= 0.25, mask IoU >= 0.50, and one-to-one matching in descending score order. The normalized matrix shows each actual-class row as a percentage.',width=112,size=11)
text(fig,.06,.52,'4. Background / Background is undefined in object detection. It is intentionally blank; no true-negative count or ordinary classification accuracy was invented.',width=112,size=11)
text(fig,.06,.42,'Why do matrix diagonals differ from the TP table?',bold=True,size=12)
text(fig,.06,.37,'The matrices match masks without requiring the classes to agree, so misclassifications can appear off the diagonal. The overall TP, FP and FN metrics use class-aware matching. Both use the same masks and thresholds but answer different questions.',width=112,size=11)
text(fig,.06,.23,'Open the full-resolution comparison: 02_Confusion_Matrices > Side_by_Side > counts.png or normalized.png',width=110,size=10)
done(fig)

matrix_notes={
'YOLO26':'1,597 diagonal class matches; 328 off-diagonal matches; 257 unmatched predictions; 114 unmatched annotated masks. A frequent confusion is Grade B Body predicted as Grade C Body (28).',
'ResNet50':'1,380 diagonal class matches; 559 off-diagonal matches; 1,486 unmatched predictions; 100 unmatched annotated masks. A frequent confusion is Grade A Head predicted as Grade C Head (66).',
'EfficientNet':'1,407 diagonal class matches; 551 off-diagonal matches; 789 unmatched predictions; 81 unmatched annotated masks. A frequent confusion is Grade C Head predicted as Grade A Head (82).'}
for model in ['YOLO26','ResNet50','EfficientNet']:
    fig=page(model+' confusion matrix','Raw counts | Actual class = row | Predicted class = column')
    image(fig,f'02_Confusion_Matrices/{model}/confusion.png',[.20,.19,.60,.64])
    text(fig,.06,.17,matrix_notes[model],width=125,size=9.5)
    text(fig,.06,.09,f'Graph files: 02_Confusion_Matrices > {model} > confusion.png; normalized version: 02_Confusion_Matrices > Normalized > {model}.png',width=130,size=8.5)
    done(fig)

fig=page('Overall results and model tradeoffs','The bars compare the three models on the same images')
image(fig,'09_Overall_Model_Comparison/grouped_metrics.png',[.04,.31,.62,.51])
text(fig,.68,.78,'How to read the graph',bold=True,size=11,width=36)
text(fig,.68,.72,'Precision: of predicted masks, how many match the right class. Recall: of annotated masks, how many are recovered. F1 balances both.',width=37,size=10)
text(fig,.68,.53,'YOLO26 has the highest precision, F1 and mask AP50-95. ResNet50 has slightly higher recall but substantially more false positives.',width=37,size=10)
text(fig,.06,.24,'Mask AP summarizes ranked detections over confidence levels. AP50 uses mask IoU 0.50; AP75 uses 0.75; AP50-95 averages IoUs from 0.50 to 0.95. Box AP is a separate metric and must not be described as mask AP.',width=125,size=10)
text(fig,.06,.12,'Graph files: 09_Overall_Model_Comparison > grouped_metrics.png; 01_Performance_Metrics contains the individual bars.',width=125,size=9)
done(fig)

fig=page('Class-level performance','Use support counts before judging how reliable a class result is')
image(fig,'03_Per_Class_Analysis/F1.png',[.04,.29,.62,.52])
text(fig,.68,.78,'What the bars mean',bold=True,size=11,width=35)
text(fig,.68,.72,'Each group is one grade and anatomical part. Compare the blue, orange and green bars for the same class.',width=37,size=10)
text(fig,.68,.55,'Rejected Head has only 27 annotated masks. Its lower recall is a useful warning, but this small support limits certainty.',width=37,size=10)
text(fig,.06,.23,'Use ground_truth_support.png to see how many annotated masks each class contributes. Precision, recall, F1 and mask AP50-95 are available separately; the workbook contains exact per-class values.',width=125,size=10)
text(fig,.06,.12,'Folder: 03_Per_Class_Analysis. Workbook sheet: Per class. Counts: 11_Raw_CSV_Data > ground_truth_class_support.csv.',width=125,size=9)
done(fig)

fig=page('Confidence curves and error counts','Different thresholds change the balance between misses and false predictions')
image(fig,'05_Precision_Recall_Curves/F1_confidence.png',[.04,.29,.60,.52])
text(fig,.67,.78,'Reading the curves',bold=True,size=11,width=36)
text(fig,.67,.72,'The x-axis is the minimum prediction confidence; the y-axis is F1. Higher thresholds discard more predictions. Compare precision and recall curves before changing a threshold.',width=38,size=10)
text(fig,.67,.51,'Choose any new threshold using separate validation data, then evaluate it on independent test data.',width=38,size=10)
text(fig,.06,.22,'TP = correctly matched class and mask. FP = a predicted mask that does not find a correct match. FN = an annotated mask without a correct match. An unmatched prediction can be a duplicate or an annotation mismatch.',width=125,size=10)
text(fig,.06,.12,'Folders: 05_Precision_Recall_Curves and 08_Error_Analysis. Fixed-threshold scores use confidence 0.25.',width=125,size=9)
done(fig)

fig=page('Inspecting segmentation examples','Each example compares the same image across all three checkpoints')
image(fig,'07_Segmentation_Comparison/example_1.png',[.025,.33,.95,.45])
text(fig,.06,.27,'The panels show the original image, annotated masks, YOLO26, ResNet50 and EfficientNet. Colors and class IDs identify the grade/part class; predicted labels include confidence. Four examples were selected by their mean model F1: two lower and two higher.',width=125,size=10)
text(fig,.06,.15,'Folder: 07_Segmentation_Comparison > example_1.png through example_4.png. These examples illustrate behavior; they do not establish performance for lighting, pose or overlapping fish.',width=125,size=9)
done(fig)

fig=page('Speed, size and limitations','The timing graphs are not live-conveyor benchmarks')
image(fig,'06_Computational_Performance/wall_time.png',[.04,.30,.59,.48])
text(fig,.66,.77,'What was timed',bold=True,size=11,width=37)
text(fig,.66,.71,'CPU wall time includes image decoding, prediction, mask pasting and RLE encoding. Other work was running, and controlled warmup was not established.',width=39,size=10)
text(fig,.66,.51,'The plotted time does not include the full camera, tracking, grading and display pipeline. It cannot establish conveyor FPS.',width=39,size=10)
text(fig,.06,.23,'File size and parameter count describe model footprint, not measured RAM or VRAM. GPU latency, utilization, peak memory and independently verified fish-level separation are unavailable (N/A).',width=125,size=10)
text(fig,.06,.12,'Folder: 06_Computational_Performance. For the performance/speed tradeoff: 09_Overall_Model_Comparison > mask_ap_vs_wall_time.png.',width=125,size=9)
done(fig)

fig=page('Find the files quickly','The numbered folders follow the questions you may want to answer')
items=[('01_Performance_Metrics','Overall precision, recall, F1, mask and box AP, conditional IoU and Dice.'),('02_Confusion_Matrices','Individual and side-by-side counts and normalized matrices.'),('03_Per_Class_Analysis','Performance and annotation support for each grade/part class.'),('04_Training_Comparison','Available YOLO training history; not a controlled cross-model comparison.'),('05_Precision_Recall_Curves','Precision, recall and F1 versus confidence; precision-recall curve.'),('06_Computational_Performance','CPU wall time, throughput, file size and parameter count.'),('07_Segmentation_Comparison','Four same-image examples showing ground truth and model masks.'),('08_Error_Analysis','True positives, false positives, false negatives and error rates.'),('09_Overall_Model_Comparison','Grouped scores and performance tradeoff graphs.'),('10_Final_Model_Recommendation','Observed metric leaders; deployment still requires validation.')]
y=.82
for name,description in items:
    fig.text(.06,y,name,fontsize=9.3,weight='bold',color='#153451',va='top');fig.text(.36,y,description,fontsize=9.2,color='#243b53',va='top');y-=.058
text(fig,.06,.205,'For the actual numbers: Model_2_Comparison.xlsx and 11_Raw_CSV_Data. For methods, limitations and model-specific discussion: Model_2_Analysis_Report.md.',width=125,size=9.5)
text(fig,.06,.13,'All graphs are provided as PNG (300 DPI) and SVG. Existing checkpoints and annotations were not changed.',width=125,size=9)
done(fig)
pdf.close();print('Created',out,'pages',n)
