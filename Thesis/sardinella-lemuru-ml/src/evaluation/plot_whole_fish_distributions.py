"""Plot observed class distributions without implying validated grade boundaries."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path

import numpy as np


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--directory',type=Path,required=True)
    args=parser.parse_args();directory=args.directory
    os.environ.setdefault('MPLCONFIGDIR',str(Path('tmp/whole_fish_matplotlib').resolve()))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from src.evaluation.build_whole_fish_calibration import split_records,feature_rows
    records=json.loads((directory/'whole_fish_reference_records.json').read_text(encoding='utf-8'))
    if (directory/'learning_reference_records.json').exists():
        records+=json.loads((directory/'learning_reference_records.json').read_text(encoding='utf-8'))
    cohorts,_=split_records(records);classes=('Class A','Class B','Class C','Rejected')
    colors=('#19856a','#3486c9','#c28b22','#b64c58')
    selected=[('size','anatomical_width_to_length_ratio','Whole silhouette width / length'),
        ('crack','normalized_crack_count_density','Crack-candidate density (canonical 128 px)'),
        ('color','chromatic_red_green_log_ratio','Red / green log chromaticity'),
        ('texture','normalized_glcm_entropy','Texture entropy (canonical 128 px)')]
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
    for ax,(feature,metric,title) in zip(axes.flat,selected):
        groups=defaultdict(list)
        for row in feature_rows(cohorts['reference'],feature,metric):
            groups[(row['grade'],row['capture_group'])].append(row['metrics'][metric])
        values=[[float(np.median(v)) for (grade,_),v in groups.items() if grade==target] for target in classes]
        box=ax.boxplot(values,positions=range(4),patch_artist=True,showfliers=False)
        for patch,color in zip(box['boxes'],colors):patch.set_facecolor(color);patch.set_alpha(.6)
        ax.set_xticks(range(4),[f'{grade}\n{len(v)} groups' for grade,v in zip(classes,values)])
        ax.set_title(title);ax.grid(axis='y',alpha=.2)
    fig.suptitle('Whole-fish reference distributions by annotator-supplied grade',fontsize=15)
    fig.supxlabel('One median per source group and class. Overlap is visible; these are not approved grading thresholds.',fontsize=10)
    fig.savefig(directory/'whole_fish_class_distributions.png',dpi=170)
    fig.savefig(directory/'whole_fish_class_distributions.svg')
    print(str(directory/'whole_fish_class_distributions.png'))


if __name__=='__main__':main()
