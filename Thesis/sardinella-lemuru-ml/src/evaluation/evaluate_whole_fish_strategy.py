"""Reproduce CSV #21, collect verified HITL measurements and score unseen sources.

All database access is read-only. Human grades are used only after source
inference and instance matching, never as model prompts or runtime inputs.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3

import cv2
import numpy as np

from src.evaluation.collect_whole_fish_references import collect_learning,write_json,annotated_instances
from src.evaluation.evaluate_weighted_grading import compact,iou,metrics


def runtime(calibration=None):
    import torch
    from src.api.image_analysis import StillImageAnalyzer
    from src.inference.model_registry import ModelRegistry
    from src.inference.yolo_fish_detector import YoloFishDetector
    from src.inference.yolo_quality_model import YoloQualityModel
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    cv2.setNumThreads(1);torch.set_num_threads(1)
    root=Path(__file__).resolve().parents[2];registry=ModelRegistry(root)
    selected=registry.get_persisted_model2_id();device='cuda:0' if torch.cuda.is_available() else 'cpu'
    detector=YoloFishDetector(registry.resolve_checkpoint_path('fish_parent_detector'),confidence_threshold=.5,image_size=768,device=device)
    quality=YoloQualityModel(registry.resolve_checkpoint_path(selected),model_id=selected,confidence_threshold=.25,
        image_size=registry.get_model(selected).input_size,quality_inference_mode='full_frame',device=device)
    assert detector.load(),detector.error
    assert quality.load(),quality.error
    if calibration:
        artifact=json.loads(Path(calibration).read_text(encoding='utf-8'))
        quality._grading_engine.supporting_fusion_config=SupportingFusionConfig(enabled=True,calibrations=artifact['features'])
    return StillImageAnalyzer(detector,quality),{'model2':selected,'device':device,
        'model2_checkpoint_sha256':quality.checkpoint_sha256_full,'neural_weights_retrained':False}


def csv_baseline(path):
    csv.field_size_limit(2**31-1)
    rows=list(csv.DictReader(path.open(encoding='utf-8-sig',newline='')))
    return [json.loads(row['Complete fish event']) for row in rows]


def match_instances(parents,result):
    """One prediction cannot count as two correctly classified specimens."""
    proposed={}
    for parent in parents:
        ranked=sorted(((iou(parent.bbox,fish['bbox']),index) for index,fish in enumerate(result['fish'])),reverse=True)
        if ranked and ranked[0][0]>=.5 and (len(ranked)==1 or ranked[0][0]-ranked[1][0]>=.05):
            proposed[parent.track_id]=ranked[0]
    counts=Counter(index for _,index in proposed.values())
    return {identity:(score,result['fish'][index],index) for identity,(score,index) in proposed.items() if counts[index]==1}


def evaluate_csv(path,database,media,output,analyzer):
    number=re.search(r'\((\d+)\)\.csv$',path.name)
    stem='csv'+number.group(1) if number else 'inspection'
    before=csv_baseline(path)
    source_id=(before[0].get('learning') or {}).get('source_id')
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        source=db.execute('SELECT * FROM learning_sources WHERE source_id=?',(source_id,)).fetchone()
        if source is None:raise ValueError('CSV source is not retained in the learning database')
    data=(Path(media)/(source['content_sha256']+'.source')).read_bytes()
    assert hashlib.sha256(data).hexdigest()==source['content_sha256']
    frame=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    assert hashlib.sha256(frame.tobytes()).hexdigest()==source['pixel_sha256']
    result=analyzer.analyze(frame,segmentation_backend='mobilesam_experimental')
    checks=[]
    for old in before:
        ranked=sorted(((iou(old['bbox'],fish['bbox']),fish) for fish in result['fish']),key=lambda row:-row[0])
        if not ranked or ranked[0][0]<.90:
            checks.append({'source_id':old['id'],'status':'instance_match_unresolved'});continue
        score,fish=ranked[0];analysis=fish['analysis'];whole=analysis.get('whole_fish_feature_measurements') or {}
        checks.append({'source_id':old['id'],'display_id':fish['id'],'bbox_iou':score,
            'before_grade':old.get('quality') or 'Ungraded','after_grade':fish['quality'],
            'before_regions':old.get('analysis',{}).get('observed_regions'), 'after_regions':analysis.get('observed_regions'),
            'before_size':{k:v for k,v in old.get('analysis',{}).get('whole_fish_feature_measurements',{}).get('features',{}).get('size',{}).get('raw_measurements',{}).items()
                if k in {'fish_length_px','max_perpendicular_width_px','median_perpendicular_width_px'}},
            'after_size':{k:v for k,v in whole.get('features',{}).get('size',{}).get('raw_measurements',{}).items()
                if k in {'fish_length_px','max_perpendicular_width_px','median_perpendicular_width_px'}},
            'sample_pixel_count':whole.get('sample_pixel_count'),
            'crop_recovery':(analysis.get('quality_inference',{}).get('association') or {}).get('crop_recovery'),
            'head_clipping':(analysis.get('head_integrity') or {}).get('clipping_checks'),
            'feature_exclusions':{name:entry.get('reason') for name,entry in analysis.get('supporting_feature_fusion',{}).get('components',{}).items()},
            'feature_calculation':{name:entry.get('measurement_reliable') for name,entry in whole.get('calibration_features',{}).items()}})
    report={'baseline_csv':str(path),'baseline_csv_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'source_sha256':source['content_sha256'],'before_counts':dict(Counter(f.get('quality') or 'Ungraded' for f in before)),
        'after_counts':result['quality_counters'],'fish':checks,'accuracy':None,
        'accuracy_reason':'This comparison does not supply independently verified instance-matched validation labels; fewer Ungraded results alone are not an accuracy estimate.'}
    write_json(output/(stem+'_comparison.json'),report);write_json(output/(stem+'_after.json'),compact(result))
    write_json(output/(stem+'_before.json'),compact({'fish':before}))
    cv2.imwrite(str(output/(stem+'_source.png')),frame)
    from src.api.export import make_csv,DEFAULT_EXPORT_FIELDS
    (output/(stem+'_after.csv')).write_bytes(make_csv(result['fish'],DEFAULT_EXPORT_FIELDS))
    print(json.dumps({stem+'_before':report['before_counts'],stem+'_after':report['after_counts']}),flush=True)
    return report


def evaluate_test(dataset,output,analyzer):
    document=json.loads((dataset/'test/_annotations.coco.json').read_text(encoding='utf-8'))
    groups={}
    for image in document['images']:
        key=image.get('extra',{}).get('name',image['file_name'].split('.rf.')[0]);groups.setdefault(key,[]).append(image)
    rows=[];predictions=[]
    from src.inference.supporting_feature_fusion import SupportingFusionConfig
    cfg=analyzer.quality_model._grading_engine.supporting_fusion_config
    for name,images in sorted(groups.items()):
        image=min(images,key=lambda row:row['file_name']);frame=cv2.imread(str(dataset/'test'/image['file_name']))
        parents,_,_,labels=annotated_instances(document,image['id'])
        analyzer.quality_model._grading_engine.supporting_fusion_config=SupportingFusionConfig(enabled=False)
        previous=os.environ.get('FISH_MODEL2_CROP_RETRY');os.environ['FISH_MODEL2_CROP_RETRY']='0'
        try:baseline=analyzer.analyze(frame,segmentation_backend='mobilesam_experimental')
        finally:
            if previous is None:os.environ.pop('FISH_MODEL2_CROP_RETRY',None)
            else:os.environ['FISH_MODEL2_CROP_RETRY']=previous
        analyzer.quality_model._grading_engine.supporting_fusion_config=cfg
        improved=analyzer.analyze(frame,segmentation_backend='mobilesam_experimental')
        matched={'baseline':match_instances(parents,baseline),'improved':match_instances(parents,improved)}
        for parent in parents:
            entry={'specimen_id':f'test:{image["id"]}:{parent.track_id}','capture_group':name,'true_grade':labels[parent.track_id]['grade']}
            for label,result in (('baseline',baseline),('improved',improved)):
                match=matched[label].get(parent.track_id)
                entry[label+'_grade']=(match[1]['quality'] or 'Ungraded') if match else 'Undetected'
                entry[label+'_match_iou']=match[0] if match else 0.
                entry[label+'_detection_id']=match[1]['id'] if match else None
            rows.append(entry)
        unmatched={}
        for label,result in (('baseline',baseline),('improved',improved)):
            used={value[2] for value in matched[label].values()}
            unmatched[label]=dict(Counter(fish['quality'] for index,fish in enumerate(result['fish']) if index not in used))
        predictions.append({'image':name,'before':baseline['quality_counters'],'after':improved['quality_counters'],
            'unmatched_prediction_counts':unmatched})
        print(json.dumps({'test_image':name,'before':baseline['quality_counters'],'after':improved['quality_counters']}),flush=True)
    before_metrics=metrics([{**r,'predicted_grade':r['baseline_grade']} for r in rows])
    after_metrics=metrics([{**r,'predicted_grade':r['improved_grade']} for r in rows])
    report={'schema':'whole_fish_locked_test_v1','label_authority':'Dataset-owner confirmed supplied whole-fish grades inherited by part annotations',
        'rows':rows,'images':predictions,'baseline':before_metrics,'improved':after_metrics,
        'class_counts':dict(Counter(r['true_grade'] for r in rows)),
        'selection_used_test_labels':False,'physical_specimen_independence_known':False,
        'test_role':'Repeated safeguard regression; feature fitting and hyperparameter selection exclude test labels',
        'prospective_independent_accuracy_study':False,
        'limits':'Small class-imbalanced official test; absent classes have no test accuracy. Matching uses geometry only and reports undetected instances.'}
    write_json(output/'locked_test_comparison.json',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv',type=Path,default=Path.home()/'Downloads/fish-inspection-upload-all (21).csv')
    parser.add_argument('--database',type=Path,default=Path('results/inspection_history.sqlite3'))
    parser.add_argument('--media',type=Path,default=Path('results/learning_media'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--calibration',type=Path)
    parser.add_argument('--collect-learning',action='store_true');parser.add_argument('--test',action='store_true')
    parser.add_argument('--skip-csv',action='store_true');parser.add_argument('--dataset',type=Path,default=Path('Dried Fish Quality Grading.v7i.coco-segmentation'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    analyzer,config=runtime(args.calibration);write_json(args.output/'runtime.json',config)
    if args.collect_learning:collect_learning(args.database,args.media,args.output,analyzer)
    if not args.skip_csv:evaluate_csv(args.csv,args.database,args.media,args.output,analyzer)
    if args.test:evaluate_test(args.dataset,args.output,analyzer)


if __name__=='__main__':main()
