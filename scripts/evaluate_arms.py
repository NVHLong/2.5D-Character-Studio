"""Score only the five development fixtures. Run as python -m scripts.evaluate_arms."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.refine import read_mask, digest
from scripts.arm_marks import ARMS
from scripts.evaluate import MARKS


def boundary_f(a, b, tolerance=3):
    def border(mask):
        m = mask.astype('uint8')
        return mask & ~cv2.erode(m, np.ones((3,3),'uint8'), borderValue=0).astype(bool)

    def coverage(x, y):
        distances = cv2.distanceTransform((~y).astype('uint8'), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        return float((distances[x] <= tolerance).mean())

    if not a.any() or not b.any():
        return 0.
    a, b = border(a), border(b)
    precision, recall = coverage(a,b), coverage(b,a)
    return 2*precision*recall / max(1e-12, precision+recall)


def score(folder, result):
    name = folder.name
    doc = json.loads((folder/'analysis.json').read_text())
    info = json.loads((result/'refinement.json').read_text())
    if (info['analysis_sha256'] != digest(folder/'analysis.json') or
            doc['image']['sha256'] != digest(Path('fixtures')/(name+'.png')) or
            digest(folder/doc['image']['source']) != doc['image']['sha256']):
        raise ValueError('Wrong fixture or mismatched analysis')
    with Image.open(folder/doc['image']['original']) as im:
        source = im.convert('RGB')
    ref = np.zeros((source.height,source.width), np.uint8)
    for polygon in ARMS[name]:
        cv2.fillPoly(ref, [np.array(polygon,np.int32)], 1)
    ref = ref.astype(bool)
    base = np.zeros_like(ref)
    for r in doc['regions']:
        if r['label'] in ('arm','hand'):
            base |= read_mask(folder/r['mask'])
    guided = base.copy()
    full = base.copy()
    estimates = {p['id']:p for p in info['estimates']}
    for p in estimates.values():
        guided |= read_mask(result/p['mask'])
        if p['use_cuff']:
            full |= read_mask(result/p['cuff_mask'])
    full |= guided
    cuffs = full.copy()
    for p in info['upper']:
        if p['use']:
            full |= read_mask(result/p['mask'])
    offset, marks = MARKS[name]
    row = dict(ms=info['elapsed_ms'], abstained=info['abstained'])
    views = []
    for key, mask in [('baseline',base), ('guided',guided), ('with_cuff',cuffs), ('refined',full)]:
        metrics = dict(iou=float((mask & ref).sum()/(mask | ref).sum()),
                       boundary_f=boundary_f(mask,ref), wrist_px=[])
        view = np.array(source,dtype=float)
        view[mask] = .46*view[mask]+.54*np.array([0,198,175])
        contours, _ = cv2.findContours(ref.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(view,contours,-1,(132,65,210),2)
        image = Image.fromarray(view.astype('uint8'))
        draw = ImageDraw.Draw(image)
        for pt, mark in zip(doc['pose']['keypoints'][15:17],marks[2:]):
            if mark is None:
                continue
            xy = pt['xy']
            if key != 'baseline':
                xy = estimates.get(pt['id'],{}).get('xy') or xy
            target = (mark[0]-offset, mark[1])
            metrics['wrist_px'].append(float(np.linalg.norm(np.subtract(xy,target))) if xy else None)
            draw.circle(target,9,None,'#ff3355',3)
            if xy:
                draw.circle(tuple(xy),4,'#fff332','black',1)
        row[key] = metrics
        if key in ('baseline','refined'):
            views.append(image.crop((0,130,source.width,510)))
    return row, views


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('results', type=Path)
    args = parser.parse_args()
    rows = {}
    sheet = Image.new('RGB',(1080,2100),'#142032')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(22)
    draw.text((24,18),'M0.5    /    ARM MASKS           Baseline                                      Refined',font=font)
    draw.text((24,56),'Mint = prediction     Purple = review outline     Yellow = wrist     Red = review mark',font=font)
    for i, name in enumerate(MARKS):
        rows[name], views = score(args.root/name, args.results/name)
        y = 100+400*i
        draw.text((12,y+12),name.upper(),font=font)
        for x, view in zip((365,845),views):
            sheet.paste(view,(x-view.width//2,y))
    summary = {}
    for key in ('baseline','guided','with_cuff','refined'):
        errors = [e for row in rows.values() for e in row[key]['wrist_px']]
        summary[key] = dict(
            mean_iou=float(np.mean([r[key]['iou'] for r in rows.values()])),
            mean_boundary_f=float(np.mean([r[key]['boundary_f'] for r in rows.values()])),
            median_wrist_px=float(np.median([e for e in errors if e is not None])),
            pck_20px=sum(e is not None and e <= 20 for e in errors)/len(errors))
    data = json.dumps(dict(summary=summary, cases=rows),indent=2,allow_nan=False)
    (args.results/'comparison.json').write_text(data)
    sheet.save(args.results/'comparison.png')
    print(data)


if __name__ == '__main__':
    main()
