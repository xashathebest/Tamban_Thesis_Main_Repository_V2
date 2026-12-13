"""Real-checkpoint verification of features1.md, including CSV #23 width repair."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from src.evaluation.evaluate_whole_fish_strategy import runtime,evaluate_csv,evaluate_test
from src.evaluation.evaluate_weighted_grading import compact
from src.evaluation.collect_whole_fish_references import write_json
from src.evaluation.verify_whole_fish_strategy_qa import verify


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--calibration',type=Path,default=Path('configs/supporting_feature_calibration.json'))
    args=parser.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=True)
    analyzer,metadata=runtime(args.calibration);write_json(out/'runtime.json',metadata)
    summaries=[]
    for number in (23,21):
        source=Path.home()/f'Downloads/fish-inspection-upload-all ({number}).csv'
        comparison=evaluate_csv(source,Path('results/inspection_history.sqlite3'),Path('results/learning_media'),out,analyzer)
        checked=verify(out,f'csv{number}')
        summaries.append({'scene':f'csv{number}','detected':checked['detected'],'checks':checked['checks'],
            'before_counts':comparison['before_counts'],'after_counts':comparison['after_counts']})
    sources=[]
    for name in ('annotated_photo','crowded_photo'):
        baseline=json.loads((Path('results/qa/size_surface_calibration_20261112/live_api')/(name+'.response.json')).read_text())
        digest=baseline['segmentation_preview']['source']['image_sha256']
        data=(Path('results/learning_media')/(digest+'.source')).read_bytes()
        assert hashlib.sha256(data).hexdigest()==digest
        sources.append((name,cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)))
    sources.append(('isolated_photo_crop',sources[0][1][150:500,0:210].copy()))
    for name,frame in sources:
        result=analyzer.analyze(frame,segmentation_backend='mobilesam_experimental')
        write_json(out/(name+'_after.json'),compact(result))
        cv2.imwrite(str(out/(name+'_source.png')),frame)
        checked=verify(out,name)
        summary={'scene':name,'detected':checked['detected'],'checks':checked['checks'],
            'grades':dict(Counter(fish['quality'] for fish in result['fish']))}
        summaries.append(summary);print(json.dumps(summary),flush=True)
    test=evaluate_test(Path('Dried Fish Quality Grading.v7i.coco-segmentation'),out,analyzer)
    write_json(out/'features1_verification.json',{'scenes':summaries,'runtime':metadata,
        'locked_test':{key:value for key,value in test.items() if key not in ('rows','images')},
        'scope':'Source pixels, software consistency and repeated safeguard regression; not expert crack-cause validation or a prospective independent-fish accuracy study.'})


if __name__=='__main__':main()
