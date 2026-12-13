"""Source-balanced class-conditional reference densities; no neural training."""
import hashlib
from pathlib import Path
import numpy as np

CLASSES=('Class A','Class B','Class C')
DENSITY_SCHEMA='whole_fish_diagonal_gaussian_v1'
DENSITY_IMPLEMENTATION_SHA256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def fit_density(rows,features,pooling=.5,temperature=2.):
    from src.inference.supporting_feature_fusion import balanced_reference_weights
    rows=[r for r in rows if r['grade'] in CLASSES and all(isinstance(r['metrics'].get(k),(int,float)) and np.isfinite(r['metrics'][k]) for k in features)]
    if set(r['grade'] for r in rows)!=set(CLASSES):return None
    values=np.array([[r['metrics'][key] for key in features] for r in rows],float)
    weights=np.array(balanced_reference_weights(rows));center=np.average(values,axis=0,weights=weights)
    scale=np.sqrt(np.average((values-center)**2,axis=0,weights=weights))
    active=scale>1e-6
    if not active.any():return None
    features=[key for key,keep in zip(features,active) if keep];values=values[:,active]
    center=center[active];scale=scale[active];z=(values-center)/scale
    means=[];variances=[]
    for grade in CLASSES:
        selected=np.array([r['grade']==grade for r in rows]);mass=weights[selected]
        mean=np.average(z[selected],axis=0,weights=mass)
        variance=np.average((z[selected]-mean)**2,axis=0,weights=mass)
        means.append(mean);variances.append(variance)
    pooled=np.mean(variances,axis=0)
    variances=[np.maximum((1-pooling)*v+pooling*pooled,.05) for v in variances]
    return {'schema':DENSITY_SCHEMA,'implementation_sha256':DENSITY_IMPLEMENTATION_SHA256,
        'features':features,'center':center.tolist(),'scale':scale.tolist(),
        'means':np.array(means).tolist(),'variances':np.array(variances).tolist(),
        'minimum':values.min(axis=0).tolist(),'maximum':values.max(axis=0).tolist(),
        'pooling':pooling,'temperature':temperature,'prior':[1/3]*3,
        'class_order':list(CLASSES),'reference_records':len(rows),
        'independent_source_groups':len({r['capture_group'] for r in rows})}


def density_prediction(model,metrics):
    try:values=np.array([metrics[key] for key in model['features']],float)
    except (KeyError,ValueError,TypeError):return np.array(model['prior']),False
    lower,upper=np.array(model['minimum']),np.array(model['maximum'])
    # No extrapolation beyond measurements represented by actual references.
    if not np.isfinite(values).all() or np.any(values<lower-1e-9) or np.any(values>upper+1e-9):
        return np.array(model['prior']),False
    z=(values-np.array(model['center']))/np.array(model['scale'])
    variance=np.array(model['variances']);means=np.array(model['means'])
    log_likelihood=-.5*np.sum((z-means)**2/variance+np.log(variance),axis=1)/model['temperature']
    log_likelihood+=np.log(model['prior']);p=np.exp(log_likelihood-log_likelihood.max());p/=p.sum()
    return p,True


def validate_density(model,allowed_metrics):
    if (model.get('schema')!=DENSITY_SCHEMA or model.get('implementation_sha256')!=DENSITY_IMPLEMENTATION_SHA256
            or model.get('class_order')!=list(CLASSES) or not model.get('features')
            or set(model['features'])-set(allowed_metrics)):
        raise ValueError('Whole-fish density schema, implementation or feature mismatch')
    n=len(model['features'])
    for key in ('center','scale','minimum','maximum'):
        array=np.asarray(model.get(key),float)
        if array.shape!=(n,) or not np.isfinite(array).all():raise ValueError('Invalid whole-fish density parameters')
    for key in ('means','variances'):
        array=np.asarray(model.get(key),float)
        if array.shape!=(3,n) or not np.isfinite(array).all():raise ValueError('Invalid whole-fish class distribution')
    temperature=model.get('temperature',0);pooling=model.get('pooling',-1)
    prior=np.asarray(model.get('prior'),float)
    if (np.any(np.array(model['scale'])<=0) or np.any(np.array(model['variances'])<=0)
            or not isinstance(temperature,(int,float)) or not np.isfinite(temperature) or temperature<=0
            or not isinstance(pooling,(int,float)) or not np.isfinite(pooling) or not 0<=pooling<=1
            or np.any(np.array(model['minimum'])>np.array(model['maximum']))
            or prior.shape!=(3,) or not np.isfinite(prior).all() or not np.allclose(prior,[1/3]*3)):
        raise ValueError('Unsafe whole-fish density normalization or prior')
