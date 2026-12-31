"""Optional offline CPU observations. Never change the M0.5 ownership bundle."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from scripts.cpu_models import MODELS, ROOT
from .unify import digest, validate

BODY = ['nose']+[s+'_'+p for p in ('eye','ear','shoulder','elbow','wrist','hip','knee','ankle')
                 for s in ('left','right')]


def session(key):
    path = ROOT/key/'model.onnx'
    if digest(path)!=MODELS[key][-1]:
        raise ValueError('Unexpected checkpoint '+key)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])


def tensor(rgb,matte=False):
    a = rgb.astype(np.float32)/255
    if matte:
        a = a*2-1
    else:
        a = (a-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    return np.ascontiguousarray(a.transpose(2,0,1)[None])


def pose_transform(box):
    x,y,r,b = box
    if r<=x or b<=y:
        raise ValueError('Invalid person box')
    scale = min(288/(r-x),384/(b-y))/1.25
    return np.float32([[scale,0,144-scale*(x+r)/2],[0,scale,192-scale*(y+b)/2]])


def dwpose(net,rgb,box):
    affine = pose_transform(box)
    crop = cv2.warpAffine(rgb,affine,(288,384))
    x,y = net.run(None,{'input':tensor(crop)})
    if x.shape!=(1,133,576) or y.shape!=(1,133,768):
        raise ValueError('Unexpected SimCC output')
    coords = np.stack([x.argmax(-1),y.argmax(-1)],axis=-1).astype('float32')/2
    coords = cv2.transform(coords,cv2.invertAffineTransform(affine))[0]
    scores = np.minimum(x.max(-1),y.max(-1))[0]
    return [dict(id=BODY[i] if i<len(BODY) else 'coco_wholebody_'+str(i),
                 xy=xy.tolist(),score=float(scores[i]),
                 in_frame=bool(0<=xy[0]<rgb.shape[1] and 0<=xy[1]<rgb.shape[0]))
            for i,xy in enumerate(coords)]


def parsing(net,rgb):
    inp = np.asarray(Image.fromarray(rgb).resize((512,512),Image.Resampling.BILINEAR))
    logits = net.run(None,{'pixel_values':tensor(inp)})[0][0]
    if len(logits)!=18 or not np.isfinite(logits).all():
        raise ValueError('Invalid parsing output')
    scores = cv2.resize(logits.transpose(1,2,0),rgb.shape[1::-1])
    return scores.argmax(axis=2).astype('uint8')


def matting(net,rgb):
    h,w = rgb.shape[:2]
    scale = min(512/min(h,w),1536/max(h,w))
    size = tuple(32*max(1,round(s*scale/32)) for s in (w,h))
    inp = cv2.resize(rgb,size,interpolation=cv2.INTER_LINEAR)
    alpha = net.run(None,{'input':tensor(inp,True)})[0][0,0]
    if not np.isfinite(alpha).all() or alpha.max()<=alpha.min():
        raise ValueError('Invalid matte')
    return np.rint(cv2.resize(alpha,(w,h)).clip(0,1)*255).astype('uint8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    paths = sorted(args.source.glob('*/analysis.json'))
    if not paths or args.out.exists():
        parser.error('Need input bundles and a new output folder')
    cv2.setNumThreads(1)
    nets = {k:session(k) for k in MODELS}
    args.out.mkdir(parents=True)
    for path in paths:
        doc = json.loads(path.read_text(encoding='utf8'))
        validate(path.parent,doc)
        base = doc['baseline']
        with Image.open(path.parent/base['image']['original']) as im:
            rgb = np.asarray(Image.alpha_composite(Image.new('RGBA',im.size,'white'),im).convert('RGB'))
        box = base['character']['box'] or [0,0,rgb.shape[1],rgb.shape[0]]
        t = perf_counter()
        pose = dwpose(nets['dwpose'],rgb,box)
        u = perf_counter()
        labels = parsing(nets['parsing'],rgb)
        v = perf_counter()
        alpha = matting(nets['matting'],rgb)
        times = dict(dwpose=round((u-t)*1000),parsing=round((v-u)*1000),
                     matting=round((perf_counter()-v)*1000))
        dest = args.out/path.parent.name
        dest.mkdir()
        files = {}
        for name,arr in [('labels.png',labels),('alpha.png',alpha)]:
            Image.fromarray(arr).save(dest/name)
            files[name] = digest(dest/name)
        record = dict(source=digest(path),models={k:m[-1] for k,m in MODELS.items()},
                      provider='CPUExecutionProvider',onnxruntime=ort.__version__,threads=4,
                      ms=times,files=files,box=box,candidates=pose)
        (dest/'observations.json').write_text(json.dumps(record,indent=2,allow_nan=False))
        print(dest,times,flush=True)


if __name__=='__main__':
    main()
