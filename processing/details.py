"""Additional M0.5 hypotheses from trusted 0.5.0 and arms experiment files."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch
from PIL import Image

from .adapters import Segmenter
from .analyze import digest, bbox
from .refine import read_mask


def components(mask, minimum):
    count, ids, stats, _ = cv2.connectedComponentsWithStats(mask.astype('uint8'))
    return np.isin(ids, [i for i in range(1,count) if stats[i,4] >= minimum])


def region_union(folder, doc, labels):
    result = np.zeros((doc['image']['height'],doc['image']['width']),bool)
    for r in doc['regions']:
        if set(r['label'].split()) & labels:
            result |= read_mask(folder/r['mask'])
    return result


def crossed_prompts(doc, arm):
    joints = doc['pose']['keypoints'][13:17]
    if any(p['xy'] is None or p['visibility'] < .6 for p in joints):
        return []
    el, er, wl, wr = np.array([p['xy'] for p in joints])
    if (el[0]-er[0])*(wl[0]-wr[0]) >= 0 or not arm.any():
        return []
    # Isolate the central connected patch, ignoring detached fingers.
    _, _, stats, _ = cv2.connectedComponentsWithStats(arm.astype('uint8'))
    x,y,w,h,_ = stats[1+np.argmax(stats[1:,4])]
    if w < 1.6*h or w < .4*abs(el[0]-er[0]):
        return []
    out = []
    def push(name, box, points):
        size = np.array(arm.shape[::-1])
        out.append(dict(name=name, box=np.clip(box,0,np.tile(size,2)).tolist(),
                        points=np.clip(points,0,size-1).tolist(), labels=[1,1,0]))
    for side, elbow in [('left',el),('right',er)]:
        sign = 1 if elbow[0] > x+w/2 else -1
        def at(t, v):
            return [x+w*(.5+sign*(.5-t)),y+h*v]
        edge = x+w if sign==1 else x
        near = at(.12,.57)
        far = at(.87,.57)
        push(side+'_forearm',[*np.minimum(at(0,0),at(.8,0)),*np.maximum(at(0,1),at(.8,1))],
             [near,at(.32,.6),far])
        start, end = elbow[0]+sign*.42*h, edge-sign*.25*h
        push(side+'_sleeve',[min(start,end),y-.6*h,max(start,end),y+1.25*h],
             [elbow,[(elbow[0]+edge)/2,elbow[1]],at(.25,.52)])
    for d in doc['detections']:
        if d['label'] != 'hand':
            continue
        a,b,c,e = d['box']
        if not min(el[0],er[0]) < (a+c)/2 < max(el[0],er[0]) or abs(b-y)>2*h:
            continue
        push('fingers',d['box'],[[(a+c)/2,(b+e)/2],[.3*a+.7*c,.4*b+.6*e],[a,e]])
        break
    return out


def segment_crop(model, image, prompts):
    boxes = np.array([p['box'] for p in prompts])
    low = boxes[:,:2].min(axis=0)
    high = boxes[:,2:].max(axis=0)
    pad = .3*max(high-low)
    origin = np.maximum(0,low-pad).astype(int)
    end = np.minimum(image.size,high+pad).astype(int)
    crop = image.crop((*origin,*end))
    results = model(crop,(boxes-np.tile(origin,2)).tolist(),
                    (np.array([p['points'] for p in prompts])-origin).tolist(),
                    [p['labels'] for p in prompts])
    for p,(mask,q) in zip(prompts,results,strict=True):
        m = np.zeros(image.size[::-1],bool)
        m[origin[1]:end[1],origin[0]:end[0]] = mask
        p.update(crop=[*origin.tolist(),*end.tolist()], predicted_iou=q)
        yield p,m


def enclosed_trim(mask, allowed, limit):
    # Only fill small, fully enclosed gaps. Keep touching skin, hair and gear out.
    _, ids, stats, _ = cv2.connectedComponentsWithStats((~mask).astype('uint8'))
    x,y,w,h,area = stats.T
    inside = (x>0) & (y>0) & (x+w<mask.shape[1]) & (y+h<mask.shape[0])
    return mask | (allowed & (inside & (area<limit))[ids])


def cloak(rgb, body, proposal, exclude):
    empty = np.zeros_like(body)
    if not body.any() or not proposal.any():
        return empty, 'absent'
    x,y,r,b = bbox(body)
    h,w = b-y,r-x
    _,top,_,bottom = bbox(proposal)
    if bottom-top < .5*h:
        return empty, 'short_or_ambiguous'
    yy,xx = np.indices(body.shape)
    side = np.abs((xx-x)/w-.5)
    lower = (yy>y+.5*h) & (yy<y+.93*h)
    whole = (body & proposal).sum() > .9*(body | proposal).sum()
    if whole:
        sample = body & lower & (side>.27) & ~exclude
    else:
        sample = proposal & ~exclude
    hsv = cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    hue,sat,val = cv2.split(hsv)
    colorful = (sat>55) & (val>38)
    hist = np.bincount(hue[sample & colorful],minlength=180)
    if hist.sum() < .005*body.sum():
        return empty, 'weak_color'
    peak = int(np.argmax(sum(np.roll(hist,i) for i in range(-4,5))))
    distance = np.abs(hue.astype(int)-peak)
    sat_min = np.median(sat[sample & colorful])*.75
    selected = (np.minimum(distance,180-distance)<=5) & (sat>sat_min) & (val>25)
    core = body & lower & (side<.12)
    if whole and (not core.any() or selected[sample].mean() < selected[core].mean()+.2):
        return empty, 'no_contrast'
    # Fill narrow trims and shadow gaps, without joining opposite sides.
    k = max(1,round(h*.009))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*k+1,2*k+1))
    candidate = selected & body & ~exclude & (yy>y+.13*h)
    opened = cv2.morphologyEx(candidate.astype('uint8'),cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
    closed = cv2.morphologyEx(opened,cv2.MORPH_CLOSE,kernel)>0
    result = components(closed & body & ~exclude, .004*body.sum())
    if not whole:
        result |= proposal & ~exclude
    result = enclosed_trim(result,body & ~exclude,.005*body.sum())
    return result, dict(whole=bool(whole), hue=peak, saturation_min=float(sat_min))


def previous_arms(folder, doc, arms, info):
    mask = region_union(folder,doc,{'arm','hand'})
    for p in info['estimates']:
        mask |= read_mask(arms/p['mask'])
        if p['use_cuff']:
            mask |= read_mask(arms/p['cuff_mask'])
    for p in info['upper']:
        if p['use']:
            mask |= read_mask(arms/p['mask'])
    return mask


def distinct_pair(a,b):
    smaller = min(a.sum(),b.sum())
    if smaller < 20 or (a & b).sum() > .1*smaller:
        return False
    gap = max(2,round(.1*np.sqrt(smaller)))
    return bool((cv2.dilate(a.astype('uint8'),np.ones((2*gap+1,)*2,'uint8')) & b).any())


def run(folder, arms, out, model):
    doc = json.loads((folder/'analysis.json').read_text())
    arm_path = arms/'refinement.json'
    arm_info = json.loads(arm_path.read_text())
    sha = digest(folder/'analysis.json')
    if doc['version'] != '0.5.0' or arm_info['analysis_sha256'] != sha:
        raise ValueError('Mismatched input bundles')
    target = out/folder.name
    target.mkdir(parents=True,exist_ok=False)
    start = perf_counter()
    def save(name,mask):
        Image.fromarray(mask.astype('uint8')*255).save(target/(name+'.png'))
    with Image.open(folder/doc['image']['original']) as src:
        image = Image.alpha_composite(Image.new('RGBA',src.size,'white'),src).convert('RGB')
    body = read_mask(folder/doc['character']['mask'])
    weapon = region_union(folder,doc,{'sword','spear'})
    save('weapon',weapon)
    save('foreground_with_weapon',body | weapon)
    arm = region_union(folder,doc,{'arm'})
    combined = previous_arms(folder,doc,arms,arm_info)
    prompts = crossed_prompts(doc,arm)
    separate = False
    if prompts:
        masks = {}
        for p,m in segment_crop(model,image,prompts):
            m = components(m,max(4,.01*m.sum()))
            masks[p['name']] = m
            save(p['name'], m)
        separate = distinct_pair(masks['left_forearm'],masks['right_forearm'])
        for p in prompts:
            m = masks[p['name']]
            x,y,u,v = map(int,p['box'])
            p['use'] = bool(separate and p['predicted_iou'] >= .6 and m.any()
                            and m[y:v,x:u].sum() >= .65*m.sum())
            if p['use']:
                combined |= m
    save('arm_coverage',combined)
    exclude = region_union(folder,doc,{'face','hand','hair'}) | weapon
    cape,reason = cloak(np.asarray(image),body,region_union(folder,doc,{'cape'}),exclude)
    save('cloak',cape)
    info = dict(analysis_sha256=sha, arms_sha256=digest(arm_path), prompts=prompts,
                input_sha256=doc['image']['sha256'], sam_sha256=doc['models']['sam']['sha256'],
                method_sha256=digest(Path(__file__)), runtime=dict(threads=4, seed=0, device='cpu'),
                distinct_forearms=separate, front=None, wrist_abstentions=arm_info['abstained'],
                cloak=reason, weapon_area=int(weapon.sum()), elapsed_ms=round((perf_counter()-start)*1000))
    (target/'details.json').write_text(json.dumps(info,indent=2,allow_nan=False))
    print(folder.name,reason,[(p['name'],round(p['predicted_iou'],2)) for p in prompts],flush=True)


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('arms',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.manual_seed(0)
    cv2.setNumThreads(1)
    paths = sorted(args.root.glob('*/analysis.json'))
    if not paths:
        parser.error('Missing analyses')
    sha = digest(Path('models/sam/model.safetensors'))
    model = Segmenter()
    for path in paths:
        if json.loads(path.read_text())['models']['sam']['sha256'] != sha:
            raise ValueError('Unexpected SAM checkpoint')
        run(path.parent,args.arms/path.parent.name,args.out,model)


if __name__ == '__main__':
    main()
