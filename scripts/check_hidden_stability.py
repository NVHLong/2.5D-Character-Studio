"""Test hidden candidates with mirrored inputs and perturbed person boxes."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
from processing.cpu_extra import session,dwpose
from processing.unify import digest,validate
from scripts.vitpose_model import ROOT,SHA


def check_joint(row,height):
    # Screen for agreement, not anatomical correctness. Scale tolerances to the subject.
    values=row['samples']
    centers={k:np.median([s['xy'] for s in values if s['model']==k],axis=0)
             for k in ('dw','vit')}
    gap=float(np.linalg.norm(centers['dw']-centers['vit']))
    tests=dict(models=gap<=.02*height,spread=row['p90']<=.025*height,
               support=row['distance_to_region']<=.015*height,
               proportion=.65<=row['limb_ratio']<=1.35)
    return dict(centers={k:v.tolist() for k,v in centers.items()},gap_px=gap,
                height=height,tests=tests,stable=all(tests.values()),verified=False)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    sys.path.insert(0,str(Path('models/vitpose-deps').resolve()))
    import torch
    from transformers import VitPoseForPoseEstimation,VitPoseImageProcessor
    if digest(ROOT/'model.safetensors')!=SHA or args.out.exists():
        raise ValueError('Check model or destination')
    torch.set_num_threads(4)
    proc=VitPoseImageProcessor.from_pretrained(ROOT,local_files_only=True)
    model=VitPoseForPoseEstimation.from_pretrained(ROOT,local_files_only=True,use_safetensors=True).eval()
    dw=session('dwpose')
    results={}
    for path in sorted(args.source.glob('*/analysis.json')):
        doc=json.loads(path.read_text())
        hidden=doc['geometry']['hidden']
        if not hidden:
            continue
        validate(path.parent,doc)
        src=Image.open(path.parent/'original.png').convert('RGB')
        w,h=src.size
        x,y,u,v=doc['baseline']['character']['box']
        samples={k:[] for k in hidden}
        for flip in (False,True):
            rgb=src.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if flip else src
            for scale,shift,gray in [(1,0,False),(.95,.012,False),(1.05,-.012,False),
                                     (1,0,True),(.9,-.018,True),(1.1,.018,True)]:
                if not flip and scale==1 and not gray:
                    continue
                image=rgb.convert('L').convert('RGB') if gray else rgb
                cx=(x+u)/2+shift*w
                cy=(y+v)/2
                if flip:
                    cx=w-cx
                bw,bh=(u-x)*scale,(v-y)*scale
                box=[cx-bw/2,cy-bh/2,cx+bw/2,cy+bh/2]
                boxes=[[[box[0],box[1],bw,bh]]]
                with torch.inference_mode():
                    raw=model(**proc(images=image,boxes=boxes,return_tensors='pt'),dataset_index=torch.tensor([0]))
                    vit=proc.post_process_pose_estimation(raw,boxes=boxes)[0][0]
                for i,p in enumerate(dwpose(dw,np.array(image),box)[:17]):
                    k=p['id']
                    if flip and '_' in k:
                        side,part=k.split('_')
                        k=('right_' if side=='left' else 'left_')+part
                    if k not in hidden:
                        continue
                    for source,xy in [('dw',p['xy']),('vit',vit['keypoints'][i].tolist())]:
                        if flip:
                            xy[0]=w-1-xy[0]
                        samples[k].append(dict(model=source,flip=flip,scale=scale,gray=gray,xy=xy))
        rows={}
        for k,values in samples.items():
            xy=hidden[k]['xy']
            pts=np.array([s['xy'] for s in values])
            distances=np.linalg.norm(pts-xy,axis=1)
            side,part=k.split('_')
            kp={p['id']:p['xy'] for p in doc['baseline']['pose']['keypoints']}
            if part=='wrist':
                elbow=kp[side+'_elbow']
                upper=np.linalg.norm(np.subtract(elbow,kp[side+'_shoulder']))
                ratio=np.linalg.norm(np.subtract(xy,elbow))/upper
                region=side+'_forearm'
            else:
                knee=hidden[side+'_knee']['xy']
                ratio=np.linalg.norm(np.subtract(hidden[side+'_ankle']['xy'],knee))/np.linalg.norm(np.subtract(knee,kp[side+'_hip']))
                region='hem'
            from scipy.ndimage import distance_transform_edt
            mask=np.asarray(Image.open(path.parent/('own_'+region+'.png')))>0
            ix,iy=np.clip(np.rint(xy).astype(int),0,[w-1,h-1])
            rows[k]=dict(xy=xy,median=float(np.median(distances)),p90=float(np.percentile(distances,90)),
                         limb_ratio=float(ratio),region=region,distance_to_region=float(distance_transform_edt(~mask)[iy,ix]),
                         samples=values)
            rows[k]['check']=check_joint(rows[k],v-y)
            print(k,xy,rows[k]['median'],rows[k]['p90'],ratio,rows[k]['distance_to_region'])
        results[path.parent.name]=dict(source=digest(path),joints=rows)
    args.out.write_text(json.dumps(results,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
