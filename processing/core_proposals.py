"""Optional SAM evidence for the visible torso and long central garment."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from PIL import Image

from .adapters import Segmenter
from .unify import digest, validate


def prompts(base):
    pts = base['pose']['keypoints']
    joints = pts[11:13]+pts[23:25]
    if any(not p['xy'] or p['visibility']<.5 for p in joints):
        return []
    shoulders,hips = np.array([p['xy'] for p in joints]).reshape(2,2,2)
    top,bottom = shoulders.mean(axis=0), hips.mean(axis=0)
    width = np.linalg.norm(shoulders[0]-shoulders[1])
    h = bottom[1]-top[1]
    if width<10 or h<20:
        return []
    canvas = np.array([base['image']['width'],base['image']['height']])
    def prompt(name,a,b,points):
        return dict(name=name, box=np.clip([a,b],0,canvas).flatten().tolist(),
                    points=np.clip(points,0,canvas-1).tolist(),labels=[1,1,0,0])
    mid = .5*(top+bottom)
    result = [prompt('torso',top-[width*.6,h*.2],bottom+[width*.6,h*.15],
                     [.8*top+.2*bottom,.4*top+.6*bottom,
                      mid-[.75*width,0],mid+[.75*width,0]])]
    if not any('leg' in r['label'].split() for r in base['regions']) and base['character']['box']:
        hem = base['character']['box'][3]
        height = hem-bottom[1]
        if height > h:
            result.append(prompt('lower_cloth',bottom-[width,h*.45],
                                 [bottom[0]+width,hem],
                                 [bottom+[0,.2*height],bottom+[0,.8*height],
                                  bottom+[-width,.5*height],bottom+[width,.5*height]]))
    result.append(prompt('bodice',top-[width*.55,h*.15],mid+[width*.55,h*.22],
                         [.7*top+.3*bottom,.55*top+.45*bottom,
                          top-[0,.4*h],bottom+[0,.2*h]]))
    return result


def panels(base):
    pts = [base['pose']['keypoints'][i] for i in (11,12,23,24)]
    if any(not p['xy'] or p['visibility']<.5 for p in pts):
        return []
    shoulders,hips = np.array([p['xy'] for p in pts]).reshape(2,2,2)
    top,bottom = shoulders.mean(axis=0),hips.mean(axis=0)
    width = np.linalg.norm(shoulders[0]-shoulders[1])
    h = bottom[1]-top[1]
    if width<10 or h<20:
        return []
    size = np.array([base['image']['width'],base['image']['height']])
    result = []
    def add(name,box,points):
        def xy(x,y):
            return top+(bottom-top)*y+[x*width,0]
        a,b,c,d = box
        result.append(dict(name=name,box=np.clip([xy(a,b),xy(c,d)],0,size).flatten().tolist(),
                           points=np.clip([xy(*p) for p in points],0,size-1).tolist(),labels=[1,1,0,0]))
    add('vest',(-.53,-.22,.53,.82),[(0,.18),(0,.59),(0,-.45),(0,1.1)])
    add('skirt',(-.88,.65,.88,1.65),[(0,.96),(0,1.27),(-.35,1.7),(.35,1.7)])
    add('tabard',(-.3,.8,.3,1.86),[(0,1.06),(0,1.5),(-.38,1.3),(.38,1.3)])
    add('train',(-1.2,1,1.2,2.57),[(0,2.1),(-.87,1.99),(-.4,2),(.4,2)])
    for s,side in [(-1,'l'),(1,'r')]:
        add('plate_'+side,(s*.65-.49,-.45,s*.65+.49,.31),
            [(s*.55,-.12),(s*.81,.04),(0,.13),(s*.66,.44)])
        add('flap_'+side,(s*.5-.4,.63,s*.5+.4,1.6),
            [(s*.45,1),(s*.61,1.28),(0,1.32),(s*.38,1.72)])
        add('tail_'+side,(s*.72-.54,.94,s*.72+.54,2.51),
            [(s*.68,1.55),(s*.82,1.97),(0,1.2),(0,2)])
        add('thigh_'+side,(s*.36-.29,.97,s*.36+.29,2.17),
            [(s*.35,1.49),(s*.4,1.77),(0,1.3),(s*.8,1.6)])
    return result


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--panels',action='store_true')
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.manual_seed(0)
    model = Segmenter()
    sha = digest(Path('models/sam/model.safetensors'))
    paths = sorted(args.source.glob('*/analysis.json'))
    if not paths:
        parser.error('No unified bundles')
    args.out.mkdir(parents=True,exist_ok=False)
    for path in paths:
        doc = json.loads(path.read_text(encoding='utf8'))
        validate(path.parent,doc)
        base = doc['baseline']
        if base['models']['sam']['sha256']!=sha:
            raise ValueError('SAM checkpoint mismatch')
        with Image.open(path.parent/base['image']['original']) as src:
            rgb = Image.alpha_composite(Image.new('RGBA',src.size,'white'),src).convert('RGB')
        stage = args.out/path.parent.name
        stage.mkdir()
        requests = panels(base) if args.panels else prompts(base)
        start = perf_counter()
        if requests:
            result = model(rgb,*[[p[k] for p in requests] for k in ('box','points','labels')])
            for p,(mask,quality) in zip(requests,result,strict=True):
                file = stage/(p['name']+'.png')
                Image.fromarray(mask.astype('uint8')*255).save(file)
                p.update(predicted_iou=quality,sha256=digest(file))
        record = dict(analysis_sha256=digest(path),sam_sha256=sha,prompts=requests,
                      elapsed_ms=round((perf_counter()-start)*1000))
        (stage/'core.json').write_text(json.dumps(record,indent=2,allow_nan=False))
        print(path.parent.name,[(p['name'],p['predicted_iou']) for p in requests],flush=True)


if __name__=='__main__':
    main()
