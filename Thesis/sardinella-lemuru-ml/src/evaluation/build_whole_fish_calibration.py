"""Fit transparent whole-fish reference histograms and evaluate frozen holdouts.

Model/feature selection uses grouped reference CV only. Phone-gallery sources
are an acquisition holdout; official test images are never used for fitting,
bin selection or approval. Rejected distributions are reported separately:
supporting quality descriptors cannot establish anatomical headless rejection.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

from src.evaluation.build_body_calibration import predict,select_candidate
from src.inference.grading_policy import GRADE_NAMES
from src.inference.supporting_feature_fusion import SupportingFusionConfig,NORMALIZED_IMPLEMENTATION_SHA256,balanced_reference_weights,WHOLE_VALIDATION_WEIGHTING
from src.inference.whole_fish_normalization import CALIBRATION_METHODS,CALIBRATION_METRICS,NORMALIZATION_ID
from src.inference.whole_fish_distributions import fit_density,density_prediction,DENSITY_SCHEMA


QUALITY=GRADE_NAMES[:3]


def balanced_loss(rows,predictions):
    """Equal class mass and equal original-source mass within each class.

    A source containing extra B fish must not reduce its A evidence weight.
    Missing test classes remain absent rather than acquiring synthetic rows.
    """
    truth=np.array([[float(row['grade']==grade) for grade in QUALITY] for row in rows])
    losses=np.sum((predictions-truth)**2,axis=1)
    class_losses=[]
    for grade in QUALITY:
        selected=np.array([row['grade']==grade for row in rows])
        if not selected.any():continue
        counts=Counter(row['capture_group'] for row in rows if row['grade']==grade)
        weights=np.array([1/counts[row['capture_group']] for row in rows if row['grade']==grade])
        class_losses.append(np.average(losses[selected],weights=weights))
    return float(np.mean(class_losses))


def fit(rows,metric,count):
    values=np.array([row['metrics'][metric] for row in rows]);weights=np.array(balanced_reference_weights(rows))
    if len(values)==0 or values.min()==values.max() or not weights.sum():return None
    order=np.argsort(values);positions=(np.cumsum(weights[order])-weights[order]/2)/weights.sum()
    cuts=np.interp(np.linspace(0,1,count+1),positions,values[order])
    edges=np.unique(np.r_[values.min(),cuts[1:-1],np.nextafter(values.max(),np.inf)])
    prior=np.ones(3)/3.;bins=[]
    for lower,upper in zip(edges[:-1],edges[1:]):
        selected=(values>=lower)&(values<upper)
        if not selected.any():continue
        frequency=np.array([weights[selected&np.array([row['grade']==grade for row in rows])].sum() for grade in QUALITY])
        probability=(frequency+prior)/(frequency.sum()+1.)
        bins.append({'lower':float(lower),'upper':float(upper),'probabilities':probability.tolist(),
            'groups':len({row['capture_group'] for row,keep in zip(rows,selected) if keep})})
    return {'metric':metric,'bins':bins,'prior':prior.tolist()}


def predict_model(model,rows):
    if model.get('schema')!=DENSITY_SCHEMA:return predict(model,rows)
    pairs=[density_prediction(model,row['metrics']) for row in rows]
    return np.array([p for p,_ in pairs]),np.array([covered for _,covered in pairs])


def validate_model(model,rows,bootstrap=500):
    predicted,covered=predict_model(model,rows);prior=np.tile(model['prior'],(len(rows),1))
    loss=balanced_loss(rows,predicted);baseline=balanced_loss(rows,prior)
    groups=sorted({r['capture_group'] for r in rows});rng=np.random.default_rng(20261117);improvements=[]
    group_array=np.array([r['capture_group'] for r in rows])
    for _ in range(bootstrap):
        chosen=rng.choice(groups,len(groups),replace=True)
        blocks=[np.flatnonzero(group_array==group) for group in chosen];ids=np.concatenate(blocks)
        sampled=[{**rows[i],'capture_group':f'bootstrap-draw-{draw}'} for draw,block in enumerate(blocks) for i in block]
        improvements.append(balanced_loss(sampled,prior[ids])-balanced_loss(sampled,predicted[ids]))
    truth=np.array([QUALITY.index(r['grade']) for r in rows]);decision=predicted.argmax(axis=1)
    return {'records':len(rows),'source_groups':len(groups),'class_counts':dict(Counter(r['grade'] for r in rows)),
        'weighting_protocol':WHOLE_VALIDATION_WEIGHTING,
        'balanced_brier':loss,'prior_balanced_brier':baseline,'brier_improvement':baseline-loss,
        'source_group_bootstrap_improvement_90_interval':list(map(float,np.quantile(improvements,[.05,.95]))),
        'reference_support_coverage':float(covered.mean()),'whole_fish_grade_accuracy':float((truth==decision).mean()),
        'whole_fish_confusion_matrix':[[int(((truth==i)&(decision==j)).sum()) for j in range(3)] for i in range(3)],
        'crack_cause_accuracy_measured':False}


def split_records(records):
    """Keep derivatives and HITL sources in their declared source group."""
    cohorts={'reference':[],'validation':[],'test':[]};excluded=Counter();group_split={};hash_split={}
    for row in records:
        if row.get('measurement_implementation_sha256')!=NORMALIZED_IMPLEMENTATION_SHA256:
            excluded['stale_measurement_protocol']+=1;continue
        if row.get('label_scope')!='annotator_verified_whole_fish_grade':
            excluded['whole_fish_label_provenance_missing']+=1;continue
        split=row.get('source_split')
        if split not in {'train','valid','test','learning_train','validation','held_out_test'}:
            raise ValueError('Unknown declared reference/validation/test split')
        cohort=('test' if split in {'test','held_out_test'} else 'validation' if split in {'valid','validation'}
            or row.get('acquisition_family')=='phone_gallery' else 'reference')
        # Official validation/test retain their assigned role. In particular,
        # missing classes never justify moving test labels into calibration.
        group=row['capture_group'];digest=row['image_sha256']
        if group_split.get(group,cohort)!=cohort or hash_split.get(digest,cohort)!=cohort:
            raise ValueError('Source group or source image crosses calibration/holdout splits')
        group_split[group]=cohort;hash_split[digest]=cohort
        cohorts[cohort].append(row)
    return cohorts,dict(excluded)


def feature_rows(rows,name,metric=None):
    output=[]
    for row in rows:
        feature=(row.get('features') or {}).get(name) or {}
        raw=feature.get('raw_measurements') or {};metadata=row.get('mask_metadata') or {}
        if (not feature.get('measurement_reliable') or metadata.get('feature_mask_blockers')
                or metadata.get('feature_pixels_reliable') is not True):continue
        if metric and (not isinstance(raw.get(metric),(int,float)) or not np.isfinite(raw[metric])):continue
        output.append({**row,'metrics':raw})
    return output


def distributions(rows,name):
    output={}
    for grade in GRADE_NAMES:
        subset=[r for r in feature_rows(rows,name) if r['grade']==grade]
        metrics={}
        for key in CALIBRATION_METRICS[name]:
            usable=[r for r in subset if isinstance(r['metrics'].get(key),(int,float)) and np.isfinite(r['metrics'][key])]
            if not usable:
                metrics[key]={'available':False,'reason':'no_verified_usable_class_measurements'};continue
            counts=Counter(r['capture_group'] for r in usable);w=np.array([1/counts[r['capture_group']] for r in usable])
            values=np.array([r['metrics'][key] for r in usable]);order=np.argsort(values)
            positions=(np.cumsum(w[order])-w[order]/2)/w.sum()
            q=np.interp([.05,.25,.5,.75,.95],positions,values[order])
            metrics[key]={'available':True,'records':len(values),'capture_groups':len(counts),
                'minimum':float(values.min()),'maximum':float(values.max()),'mean':float(np.average(values,weights=w)),
                'standard_deviation':float(np.sqrt(np.average((values-np.average(values,weights=w))**2,weights=w))),
                'q05':float(q[0]),'q25':float(q[1]),'median':float(q[2]),'q75':float(q[3]),'q95':float(q[4])}
        output[grade]={'records':len(subset),'capture_groups':len({r['capture_group'] for r in subset}),'metrics':metrics,
            'interpretation':'Observed whole-fish grade distribution, not proof of crack cause or physical anatomy'}
    return output


def reference_record(row):
    return {**{key:row[key] for key in ('specimen_id','image_sha256','capture_group','grade','annotation_reference','metrics')},
        'reviewer':row.get('reviewer') or 'Dataset annotators; whole-fish class provenance confirmed by dataset owner',
        'annotation_verified':True,'measurement_validated':True,'ownership_validated':True,
        'mask_manually_verified':row.get('mask_manually_verified',False),
        'ownership_validation_basis':'source-bound annotated instance; native mask engineering checks and exclusive pixels; not expert mask approval',
        'label_scope':'annotator_verified_whole_fish_grade','normalization':row.get('normalization') or {}}


def build(records,output,*,bootstrap=500):
    output.mkdir(parents=True,exist_ok=True)
    cohorts,excluded=split_records(records)
    report={'schema_version':'whole_fish_calibration_report_v1','normalization_protocol':NORMALIZATION_ID,
        'validation_weighting_protocol':WHOLE_VALIDATION_WEIGHTING,
        'reference_cohort':{key:dict(Counter(r['grade'] for r in rows)) for key,rows in cohorts.items()},
        'reference_source_groups':{key:len({r['capture_group'] for r in rows}) for key,rows in cohorts.items()},
        'excluded':excluded,'test_used_for_selection':False,'physical_specimen_independence_known':False,
        'neural_training_independence':'Official test split is unseen to feature fitting; train-phone acquisition validation may have been seen by the frozen neural models',
        'features':{}}
    artifact={'schema_version':'supporting_feature_calibration_v1','description':'Source-bound normalized whole-fish reference histograms; native readouts remain separate','features':{}}
    for name,metrics in CALIBRATION_METRICS.items():
        candidates=[]
        for metric in metrics:
            reference=[r for r in feature_rows(cohorts['reference'],name,metric) if r['grade'] in QUALITY]
            if set(r['grade'] for r in reference)!=set(QUALITY) or len({r['capture_group'] for r in reference})<15:continue
            for bins in (2,4,8):
                losses=[];baselines=[]
                for fold in range(5):
                    is_fold=lambda row:hashlib.sha256(row['capture_group'].encode()).digest()[0]%5==fold
                    train=[r for r in reference if not is_fold(r)];held=[r for r in reference if is_fold(r)]
                    if not held or set(r['grade'] for r in train)!=set(QUALITY):break
                    model=fit(train,metric,bins)
                    if model is None:break
                    predicted,_=predict(model,held)
                    losses.append(balanced_loss(held,predicted));baselines.append(balanced_loss(held,np.tile(model['prior'],(len(held),1))))
                if len(losses)==5:candidates.append({'metric':metric,'bins':bins,'cv_brier':float(np.mean(losses)),'cv_prior_brier':float(np.mean(baselines))})
        # H/W is the reciprocal of W/L, so it cannot supply independent mass.
        density_features=[key for key in metrics if key!='anatomical_height_to_width_ratio'] if name=='size' else metrics
        density_rows=[r for r in feature_rows(cohorts['reference'],name) if r['grade'] in QUALITY
            and all(isinstance(r['metrics'].get(k),(int,float)) and np.isfinite(r['metrics'][k]) for k in density_features)]
        if set(r['grade'] for r in density_rows)==set(QUALITY) and len({r['capture_group'] for r in density_rows})>=15:
            for pooling in (.25,.75):
                for temperature in (1.,2.,4.):
                    losses=[];baselines=[]
                    for fold in range(5):
                        is_fold=lambda row:hashlib.sha256(row['capture_group'].encode()).digest()[0]%5==fold
                        train=[r for r in density_rows if not is_fold(r)];held=[r for r in density_rows if is_fold(r)]
                        model=fit_density(train,density_features,pooling,temperature)
                        if model is None or not held:break
                        predicted,_=predict_model(model,held)
                        losses.append(balanced_loss(held,predicted));baselines.append(balanced_loss(held,np.tile(model['prior'],(len(held),1))))
                    if len(losses)==5:candidates.append({'kind':DENSITY_SCHEMA,'metric':density_features[0],
                        'features':density_features,'pooling':pooling,'temperature':temperature,'bins':1,
                        'cv_brier':float(np.mean(losses)),'cv_prior_brier':float(np.mean(baselines))})
        cfg={'enabled':False,'calibration_validated':False,'calibration_id':f'whole_fish_normalized_{name}_20261117',
            'source_id':'uploaded_photo','measurement_method':CALIBRATION_METHODS[name],
            'measurement_implementation_sha256':NORMALIZED_IMPLEMENTATION_SHA256,'normalization_protocol':NORMALIZATION_ID,
            'label_scope':'annotator_verified_whole_fish_grade','class_reference_ranges':distributions(cohorts['reference'],name),
            'validation_failure_reasons':[],'supported_visibility_scopes':[],
            'review_provenance':{'reviewer':'Dataset annotators; class-label provenance confirmed by dataset owner',
                'review_reference':'Dried Fish Quality Grading.v7i.coco-segmentation + verified HITL source reviews',
                'validation_report':str((output/'whole_fish_calibration_report.json').resolve())}}
        entry={'candidates':candidates,'accepted':False,'distribution':cfg['class_reference_ranges']}
        if candidates:
            best=select_candidate(candidates);metric=best['metric']
            reference=[r for r in feature_rows(cohorts['reference'],name,metric) if r['grade'] in QUALITY]
            held=[r for r in feature_rows(cohorts['validation'],name,metric) if r['grade'] in QUALITY]
            density=best.get('kind')==DENSITY_SCHEMA
            if density:
                usable=lambda r:all(isinstance(r['metrics'].get(k),(int,float)) and np.isfinite(r['metrics'][k]) for k in best['features'])
                reference=[r for r in reference if usable(r)];held=[r for r in held if usable(r)]
            model=fit_density(reference,best['features'],best['pooling'],best['temperature']) if density else fit(reference,metric,best['bins'])
            checked=validate_model(model,held,bootstrap=bootstrap) if held else None
            failures=[]
            if not checked or set(checked['class_counts'])!=set(QUALITY):failures.append('missing_quality_classes_in_acquisition_validation')
            if checked and checked['brier_improvement']<=0:failures.append('no_validation_improvement_over_class_prior')
            if checked and checked['source_group_bootstrap_improvement_90_interval'][0]<=0:failures.append('validation_improvement_not_statistically_demonstrated')
            if best['cv_brier']>=best['cv_prior_brier']:failures.append('reference_cross_validation_not_predictive')
            in_support=(lambda r:density_prediction(model,r['metrics'])[1]) if density else (lambda r:any(b['lower']<=r['metrics'][metric]<b['upper'] for b in model['bins']))
            # A partial visible region is eligible only if all quality classes
            # were actually represented in this scope in the holdout.
            scopes=sorted({r.get('normalization',{}).get('visibility_scope') for r in reference+held if r.get('normalization',{}).get('visibility_scope')})
            scopes=[scope for scope in scopes if set(r['grade'] for r in held if r.get('normalization',{}).get('visibility_scope')==scope)==set(QUALITY)]
            if not scopes:failures.append('no_visibility_scope_with_complete_validation_class_coverage')
            accepted=not failures
            cfg.update(enabled=accepted,calibration_validated=accepted,validation_failure_reasons=failures,
                selected_metric=metric,supported_visibility_scopes=scopes,source_balanced=True,class_balanced=True,prior_strength=1.,
                class_prior={g:float(model['prior'][i]) for i,g in enumerate(QUALITY)},
                bins=([{'ranges':{key:[model['minimum'][i],float(np.nextafter(model['maximum'][i],np.inf))]
                    for i,key in enumerate(model['features'])}}] if density else
                    [{'ranges':{metric:[b['lower'],b['upper']]}} for b in model['bins']]),
                reference_records=[reference_record(r) for r in reference if in_support(r)],
                validation_records=[reference_record(r) for r in held if in_support(r)],validation_metrics=checked,
                validation_basis='whole_fish_group_cv_and_disjoint_source_acquisition_holdout_brier')
            if density:cfg['evidence_model']=model
            entry.update(selected=best,validation=checked,accepted=accepted,reference_records=len(reference),validation_records=len(held))
            # The official test is evaluated once, after the feature/bin choice
            # is frozen. Missing classes remain visible in its report.
            test=[r for r in feature_rows(cohorts['test'],name,metric) if r['grade'] in QUALITY]
            entry['locked_test']=validate_model(model,test,bootstrap=bootstrap) if test else None
        else:
            cfg['validation_failure_reasons']=['no_predictive_verified_whole_fish_reference_variation']
        cfg['additional_evidence_needed']=None if cfg['enabled'] else 'See validation failures; collect additional disjoint source groups with verified whole-fish grades and reliable normalized measurements across A/B/C and visibility scopes. Statistical approval requires a positive source-bootstrap lower bound.'
        artifact['features'][name]=cfg;report['features'][name]=entry
        print(json.dumps({'feature':name,'accepted':cfg['enabled'],'failure_reasons':cfg['validation_failure_reasons'],'selected':entry.get('selected'),'validation':entry.get('validation')}),flush=True)
    SupportingFusionConfig(enabled=True,calibrations=artifact['features'])
    (output/'whole_fish_calibration_proposal.json').write_text(json.dumps(artifact,indent=2,allow_nan=False),encoding='utf-8')
    (output/'whole_fish_calibration_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    return artifact,report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--records',type=Path,required=True)
    parser.add_argument('--learning-records',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();records=json.loads(args.records.read_text(encoding='utf-8'))
    if args.learning_records:records+=json.loads(args.learning_records.read_text(encoding='utf-8'))
    build(records,args.output)


if __name__=='__main__':main()
