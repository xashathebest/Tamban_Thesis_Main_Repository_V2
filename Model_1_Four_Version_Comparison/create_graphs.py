"""Generate comparison figures from the saved evaluation results."""
import csv
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault('MPLCONFIGDIR', str(HERE / '.matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

OUT = HERE / 'Graphs'
OUT.mkdir(exist_ok=True)
rows = list(csv.DictReader((HERE / 'comparison.csv').open(encoding='utf-8', newline='')))
results = json.loads((ROOT / 'THESIS_MODEL_ANALYSIS/12_Raw_Evaluation_Data/common_model1_results.json').read_text(encoding='utf-8'))
results.append(json.loads((HERE / 'v4_results.json').read_text(encoding='utf-8')))
colors = ['#66788a', '#4e90b2', '#e5a243', '#16846d']
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False,
                     'axes.spines.right': False, 'svg.fonttype': 'none', 'figure.dpi': 140})

def save(fig, name):
    fig.savefig(OUT / f'{name}.png', dpi=220, bbox_inches='tight', facecolor='white')
    fig.savefig(OUT / f'{name}.svg', bbox_inches='tight', facecolor='white')
    plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout='constrained')
for ax, fields, labels, title in [
    (axes[0], ['precision', 'recall', 'f1'], ['Precision', 'Recall', 'F1'], 'At confidence 0.70'),
    (axes[1], ['map50', 'map50_95'], ['mAP50', 'mAP50–95'], 'Average precision')]:
    x = np.arange(len(fields)); width = .19
    for i, row in enumerate(rows):
        bars = ax.bar(x + (i - 1.5) * width, [float(row[f]) for f in fields], width,
                      label=row['version'], color=colors[i])
        ax.bar_label(bars, fmt='%.2f', padding=3, fontsize=8, rotation=90)
    ax.set(xticks=x, xticklabels=labels, ylim=(0, 1.18), ylabel='Score', title=title)
    ax.grid(axis='y', alpha=.2); ax.set_axisbelow(True)
fig.suptitle('Model 1: detection performance by version', fontsize=16, weight='bold')
fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in colors], [r['version'] for r in rows],
           loc='outside lower center', ncols=4, frameon=False, title='Model version')
save(fig, '01_detection_metrics')

fig, ax = plt.subplots(figsize=(9, 5.5), layout='constrained')
for result, color in zip(results, colors):
    curves = result['metrics']['curves']
    ax.plot([p['confidence'] for p in curves], [p['f1_micro'] for p in curves],
            label=result['version'], color=color, linewidth=2.2)
ax.axvline(.7, color='#555555', linestyle='--', linewidth=1, label='Comparison threshold (0.70)')
ax.set(xlabel='Confidence threshold', ylabel='F1 score', xlim=(0, 1), ylim=(0, 1),
       title='F1 across confidence thresholds')
ax.grid(alpha=.2); ax.legend(frameon=False)
save(fig, '02_f1_by_confidence')

fig, ax = plt.subplots(figsize=(9, 5.5), layout='constrained')
names = [r['version'] for r in results]
tp = [r['metrics']['per_class'][0]['tp'] for r in results]
fn = [r['metrics']['per_class'][0]['fn'] for r in results]
fp = [r['metrics']['per_class'][0]['fp'] for r in results]
x = np.arange(len(names)); width = .23
for values, label, color, offset in [(tp, 'Matched fish (TP)', '#16846d', -width),
                                      (fn, 'Missed fish (FN)', '#dd7958', 0),
                                      (fp, 'False detections (FP)', '#66788a', width)]:
    bars = ax.bar(x + offset, values, width, label=label, color=color)
    ax.bar_label(bars, padding=3, fontsize=9)
ax.set(xticks=x, xticklabels=names, ylabel='Number of boxes', ylim=(0, 2600),
       title='Detection outcomes at confidence 0.70 and IoU 0.50')
ax.grid(axis='y', alpha=.2); ax.set_axisbelow(True); ax.legend(frameon=False)
save(fig, '03_detection_outcomes')
print('Saved PNG and SVG figures to', OUT)
