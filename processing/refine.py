"""Experimental review overlays for trusted 0.5.0 bundles. No benchmark labels."""
import argparse
import json
from itertools import permutations
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image
import torch

from .adapters import Segmenter
from .analyze import digest


def read_mask(path):
    with Image.open(path) as image:
        return np.asarray(image) > 0


def match(doc):
    # Keep only two distinct, high-ranking hand proposals. Reject ambiguous sides.
    hands = []
    h = doc['image']['height']
    for r in doc['regions']:
        if r['label'] != 'hand' or not r['area']:
            continue
        x, y, u, v = r['box']
        if max(u-x, v-y) > .16*h:
            continue
        center = np.array([(x+u)/2, (y+v)/2])
        if all(np.linalg.norm(center-c) > .06*h for _, c in hands):
            hands.append((r, center))
        if len(hands) == 2:
            break
    joints = doc['pose']['keypoints']
    elbows, wrists = joints[13:15], joints[15:17]
    if len(hands) < 2 or any(not p['xy'] or p['visibility'] < .5 for p in elbows+wrists):
        return []
    def cost(order):
        return sum(np.linalg.norm(c-w['xy']) + .5*np.linalg.norm(c-e['xy'])
                   for (_, c), w, e in zip(order, wrists, elbows))
    best, other = sorted(permutations(hands), key=cost)
    if cost(other)-cost(best) < .08*h or any(
            np.linalg.norm(c-w['xy']) > .25*h for (_, c), w in zip(best, wrists)):
        return []
    return [(r, c, np.array(e['xy']), w) for (r,c), e,w in zip(best, elbows, wrists)]


def proximal_edge(pixels, anchor):
    distance = np.linalg.norm(pixels-anchor, axis=1)
    return pixels[distance <= np.quantile(distance, .07)].mean(axis=0)


def supported_wrist(hand, arm):
    pixels = np.argwhere(hand)[:, ::-1]
    other = np.argwhere(arm & ~hand)[:, ::-1]
    if not len(pixels) or not len(other):
        return None
    span = np.ptp(pixels, axis=0).max()
    dist = np.linalg.norm(other-pixels.mean(axis=0), axis=1)
    near = other[dist <= 1.5*span]
    if len(near) < .1*len(pixels):
        return None
    return proximal_edge(pixels, near.mean(axis=0)).tolist()


def make_prompt(doc, hand, center, elbow, wrist, mask):
    candidates = []
    for i, det in enumerate(doc['detections']):
        if det['label'] != 'arm':
            continue
        x,y,u,v = det['box']
        if x <= center[0] < u and y <= center[1] < v and u-x < .3*doc['image']['height']:
            candidates.append((i, det['box']))
    if not candidates:
        return None
    i, box = max(candidates, key=lambda c: c[1][3]-c[1][1])
    lo, hi = np.split(np.array(box), 2)
    # Clamp the elbow to the detector box. A pose elbow can fall outside a sleeve.
    anchor = np.clip(elbow, lo+.18*(hi-lo), hi-.18*(hi-lo))
    pixels = np.argwhere(mask)[:, ::-1]
    joint = proximal_edge(pixels, anchor)
    palm = pixels.mean(axis=0)
    mid = .35*anchor+.65*joint
    points = [anchor, mid, palm]
    # A separate, tight prompt for cuffs that the full-arm prompt may skip.
    start = .75*anchor+.25*joint
    radius = .26*max(np.ptp(pixels, axis=0))
    cuff = np.r_[np.maximum(lo, np.minimum(start,joint)-radius),
                 np.minimum(hi, np.maximum(start,joint)+radius)]
    return dict(id=wrist['id'], raw=wrist['xy'], hand=hand['id'], detection=i,
                box=box, points=np.array(points).tolist(), labels=[1,1,0], seed=joint.tolist(),
                cuff_box=cuff.tolist(), cuff_points=np.array([mid, start, palm]).tolist())


def upper_prompts(doc):
    joints = doc['pose']['keypoints'][11:15]
    if any(not p['xy'] or p['visibility'] < .65 for p in joints):
        return []
    shoulders = np.array([p['xy'] for p in joints[:2]])
    radius = .22*np.linalg.norm(shoulders[0]-shoulders[1])
    if radius < 2:
        return []
    prompts = []
    for shoulder, joint in zip(shoulders, joints[2:]):
        elbow = np.array(joint['xy'])
        mid = (shoulder+elbow)/2
        boxes = [d['box'] for d in doc['detections'] if d['label']=='arm']
        def contains(box, pt):
            return box[0] <= pt[0] < box[2] and box[1] <= pt[1] < box[3]
        if not any(contains(b, elbow) for b in boxes) or any(contains(b, (shoulder+mid)/2) for b in boxes):
            continue
        lo = np.maximum(0,np.minimum(shoulder,elbow)-radius)
        hi = np.minimum([doc['image']['width'],doc['image']['height']],np.maximum(shoulder,elbow)+radius)
        # Discourage selecting a large pauldron above the shoulder.
        above = np.maximum(shoulder-[0,radius],0)
        prompts.append(dict(box=np.r_[lo,hi].tolist(), labels=[1,1,0],
                            points=np.array([mid,elbow,above]).tolist(), id=joint['id']))
    return prompts


def refine(folder, out, model):
    start = perf_counter()
    path = folder/'analysis.json'
    doc = json.loads(path.read_text())
    target = out/folder.name
    target.mkdir(parents=True, exist_ok=False)
    prompts = []
    hands = {}
    for hand, center, elbow, wrist in match(doc):
        hands[hand['id']] = read_mask(folder/hand['mask'])
        prompt = make_prompt(doc, hand, center, elbow, wrist, hands[hand['id']])
        if prompt:
            prompts.append(prompt)
    upper = upper_prompts(doc)
    if prompts or upper:
        with Image.open(folder/doc['image']['original']) as src:
            image = Image.alpha_composite(Image.new('RGBA',src.size,'white'),src).convert('RGB')
        cuffs = [dict(box=p['cuff_box'], points=p['cuff_points'], labels=p['labels']) for p in prompts]
        batch = prompts + cuffs + upper
        boxes = [p['box'] for p in batch]
        pts = [p['points'] for p in batch]
        labels = [p['labels'] for p in batch]
        results = list(model(image, boxes, pts, labels))
        n = len(prompts)
        for p, (mask, quality) in zip(upper, results[2*n:], strict=True):
            p['predicted_iou'] = quality
            p['mask'] = p['id']+'.png'
            x,y,u,v = map(int,p['box'])
            p['use'] = bool(mask.sum() and mask[y:v,x:u].sum() >= .8*mask.sum())
            Image.fromarray(mask.astype('uint8')*255).save(target/p['mask'])
        for p, (mask, quality), (cuff, score) in zip(prompts, results[:n], results[n:2*n], strict=True):
            p['cuff_score'] = score
            p['cuff_mask'] = p['id']+'_cuff.png'
            Image.fromarray(cuff.astype('uint8')*255).save(target/p['cuff_mask'])
            p['use_cuff'] = bool(score >= .7 and 0 < cuff.sum() < 3*hands[p['hand']].sum())
            p['xy'] = supported_wrist(hands[p['hand']], mask)
            p['predicted_iou'] = quality
            p['mask'] = p['id'].replace('wrist','arm')+'.png'
            Image.fromarray(mask.astype('uint8')*255).save(target/p['mask'])
    missing = sorted({'left_wrist','right_wrist'} - {p['id'] for p in prompts if p['xy']})
    info = dict(input_sha256=doc['image']['sha256'], analysis_sha256=digest(path),
                sam_sha256=doc['models']['sam']['sha256'], estimates=prompts, abstained=missing, upper=upper,
                elapsed_ms=round((perf_counter()-start)*1000))
    (target/'refinement.json').write_text(json.dumps(info, indent=2, allow_nan=False))
    print(folder.name, info['elapsed_ms'], [(p['id'],p['xy']) for p in prompts],flush=True)


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.manual_seed(0)
    cv2.setNumThreads(1)
    paths = sorted(args.root.glob('*/analysis.json'))
    if not paths:
        parser.error('Expected a directory containing analysis bundles')
    sha = digest(Path('models/sam/model.safetensors'))
    for path in paths:
        doc = json.loads(path.read_text())
        if doc.get('version') != '0.5.0' or doc['models']['sam']['sha256'] != sha:
            raise ValueError(f'Unsupported bundle or different SAM checkpoint in {path}')
    model = Segmenter()
    for path in paths:
        refine(path.parent, args.out, model)


if __name__ == '__main__':
    main()
