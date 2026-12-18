"""Verify both historic archives, shared records and counterfactual score mixtures."""
from collections import Counter
import csv, hashlib, json, re, sys
from pathlib import Path
from zipfile import ZipFile

AUDIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUDIT.parent/'global_detection_grading_performance_repair'))
from read_research_record import resolve


def write(path, rows):
    with (AUDIT/path).open('w', newline='', encoding='utf-8') as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def inspect(path):
    with ZipFile(path) as z:
        assert z.testzip() is None
        for row in json.loads(z.read('artifact_manifest.json'))['artifacts']:
            if row.get('sha256'):
                assert hashlib.sha256(z.read(row['path'])).hexdigest()==row['sha256']
        original, = [k for k in z.namelist() if k.startswith('images/original/')]
        categories=Counter()
        for item in z.infolist():
            categories['npz' if item.filename.endswith('.npz') else '/'.join(item.filename.split('/')[:2]) if item.filename.startswith('images/') else item.filename.split('/')[0]]+=item.compress_size
        events=[]
        hashes=[]
        for name in z.namelist():
            if not name.endswith('/recorded_ai_event.json'):
                continue
            event=resolve(z,json.loads(z.read(name)))
            features=resolve(z,json.loads(z.read(name.replace('recorded_ai_event','features'))))
            assert all(event['analysis'].get(k)==v for k,v in features.items())
            hashes.append(hashlib.sha256(json.dumps(features,sort_keys=True).encode()).hexdigest())
            events.append(event)
        a=events[0]['analysis']
        info=dict(archive=path.name,bytes=path.stat().st_size,files=len(z.namelist()),integrity='CRC and artifact hashes passed',
                  profile=a['inspection_source']['analysis_profile'],execution=a['measurement_execution'],
                  export=json.loads(z.read('manifest.json'))['export_detail'],compressed_member_bytes=categories,
                  sha256=hashlib.sha256(z.read(original)).hexdigest(),feature_hashes=hashes,
                  frame=a['frame_performance'],fish_times=[v['analysis']['performance'] for v in events])
        return info,events


def main():
    directory=Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'Downloads'
    paths=[]
    for stamp in ['071233','071541']:
        paths.append(sorted(p for p in directory.glob(f'fish-research-dataset_20261217_{stamp}*.zip')
                            if re.fullmatch(r'fish-research-dataset_20261217_'+stamp+r'(?: *\(\d+\))?\.zip', p.name))[0])
    (quick,q),(full,f)=map(inspect,paths)
    assert quick['sha256']==full['sha256'] and quick['feature_hashes']==full['feature_hashes']
    assert [(x['bbox'],x['quality']) for x in q]==[(x['bbox'],x['quality']) for x in f]
    (AUDIT/'01_baseline/archives.json').write_text(json.dumps([quick,full],indent=2),encoding='utf8')
    masks,ablations,components=[],[],[]
    for event in q:
        a=event['analysis']
        whole=a['whole_fish_feature_measurements']
        size=whole['features']['size']
        body=a.get('scoped_body_geometry',{})
        fusion=a['supporting_feature_fusion']
        comp=fusion['components']
        masks.append(dict(fish=event['id'],grade=event['quality'],reason='|'.join(a['reason_codes']),
                          mask_review='|'.join(a['segmentation']['reasons']),owned_pixels=whole['sample_pixel_count'],
                          shared_excluded=whole['mask_metadata'].get('shared_pixels_excluded'),
                          brightness_pct=100*whole['features']['color']['raw_measurements']['mean_value'],
                          silhouette_reliable=size['measurement_reliable'],silhouette_reason=size['measurement_reason'],
                          visible_length=size['raw_measurements'].get('fish_length_px'),
                          body_method=body.get('measurement_method'),body_reliable=body.get('measurement_reliable'),
                          body_length=body.get('raw_measurements',{}).get('body_region_length_px'),
                          body_width=body.get('raw_measurements',{}).get('body_region_max_width_px'),
                          strong_crack_count=comp['crack']['provisional_attributes']['strong_candidate_count'],
                          crack_density=comp['crack']['provisional_attributes']['candidate_skeleton_density']))
        for name,c in comp.items():
            components.append({'fish':event['id'],'component':name,**{k:json.dumps(c.get(k)) for k in
                ('measurement_method','measurement_scope','raw_measurements','measurement_reliable','measurement_reliability',
                 'calibration_validated','scoring_basis','eligible','configured_weight','effective_weight','applied_weight',
                 'class_evidence','actual_weighted_contribution','used_in_final_decision','exclusion_reason','actual_influence')}})
        for variant in ('model2_only','anatomy','size','color','texture','crack','existing','preserved_policy'):
            selected=['model2']+(['size','color','texture','crack'] if variant in ('existing','preserved_policy') else
                                [variant] if variant in comp else [])
            mass={k:comp[k]['effective_weight'] or 0 for k in selected}
            if not mass['model2']:
                mass={'model2':1.}
            scores={g:sum(w*comp[k]['class_evidence'].get(g,0.) for k,w in mass.items())/sum(mass.values())
                    for g in comp['model2']['class_evidence']}
            top=max(scores,key=scores.get)
            verdict=top if scores[top]>=a['grading_config']['final_verdict_threshold'] else 'Ungraded'
            if variant!='model2_only' and any(k.startswith('RJ_CONFIRMED_') for k in a['reason_codes']):
                verdict='Rejected'
            if variant in ('existing','preserved_policy'):
                assert verdict==event['quality']
                if event['quality_confidence'] is not None:
                    assert abs(scores[top]-event['quality_confidence'])<1e-9
            ablations.append(dict(fish=event['id'],variant=variant,score_leader=top,threshold_plus_override=verdict,**scores))
    write('05_geometry_and_masks/masks.csv',masks)
    write('04_feature_contributions/components.csv',components)
    write('04_feature_contributions/ablations.csv',ablations)
    print('Archive pair, hashes, saved feature equality and ablation reconstruction passed.')


if __name__=='__main__':
    main()
