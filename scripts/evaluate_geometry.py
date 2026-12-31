"""Score occlusion recovery independently from unlabelled hidden joint candidates."""
import argparse
import json
import sys
import math
from pathlib import Path

import numpy as np
from scripts.evaluate import MARKS
from scripts.arm_marks import ARMS
from scripts.detail_marks import CLOAK
from scripts.evaluate_details import draw_mask
from processing.ownership import read, CHILDREN
from processing.joint_fit import wrist


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('baseline',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('candidates',type=Path)
    args=parser.parse_args()
    sys.path[:0]=[str(Path('models',d).resolve()) for d in ('geometry-deps','vitpose-deps')]
    scores={}
    all_errors=[]
    data=json.loads(args.candidates.read_text())
    for tag in ['hidden','oval']:
        errors=[]
        for n,(off,marks) in MARKS.items():
            if None in marks[2:]:
                continue
            for k,m in zip(('left_wrist','right_wrist'),marks[2:]):
                p=data[tag][n][k]
                fit=wrist(p['old'],p['vitpose'],p['dwpose'],p['elbow'])
                pair=[math.dist([m[0]-off,m[1]],q) for q in (p['old']['xy'] or p['old']['raw'],fit)]
                errors.append(pair)
        scores[tag]=dict(mean=np.mean(errors,axis=0).tolist(),median=np.median(errors,axis=0).tolist(),
                         worst=np.max(errors,axis=0).tolist(),errors=errors)
        all_errors+=errors
    scores['mean']=np.mean(all_errors,axis=0).tolist()
    scores['median']=np.median(all_errors,axis=0).tolist()
    for k,refs in [('arm',ARMS),('cloak',CLOAK)]:
        pairs=[]
        for n,polys in refs.items():
            values=[]
            for root in [args.baseline,args.out]:
                m=read(root/n/('own_'+k+'.png'))
                if k=='arm':
                    for child in CHILDREN:
                        file=root/n/('own_'+child+'.png')
                        if file.exists():
                            m |= read(file)
                ref=draw_mask(m.shape,polys)
                values.append(float((m&ref).sum()/(m|ref).sum()))
            pairs.append(values)
        scores[k]=np.mean(pairs,axis=0).tolist()
    (args.out/'geometry_scores.json').write_text(json.dumps(scores,indent=2))
    for k,v in scores.items():
        print(k,v if not isinstance(v,dict) else {a:b for a,b in v.items() if a!='errors'})


if __name__=='__main__':
    main()
