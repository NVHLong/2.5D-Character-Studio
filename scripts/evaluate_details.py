"""Compare trusted development bundles with the fixed five-case review marks."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.details import region_union, previous_arms, read_mask, digest
from scripts.arm_marks import ARMS
from scripts.detail_marks import CLOAK, WEAPON, FOREARMS, FINGERS
from scripts.evaluate_arms import boundary_f


def draw_mask(shape, polys):
    m = np.zeros(shape,'uint8')
    for polygon in polys:
        cv2.fillPoly(m,[np.array(polygon,np.int32)],1)
    return m>0


def metrics(mask, ref):
    tp = int((mask & ref).sum())
    return dict(iou=tp/int((mask | ref).sum()), recall=tp/int(ref.sum()),
                precision=tp/max(1,int(mask.sum())), boundary_f=boundary_f(mask,ref),
                extra_px=int((mask & ~ref).sum()))


def overlay(rgb, masks, ref):
    view = rgb.astype(float)
    for m,c in zip(masks,[(0,225,180),(255,105,68),(110,150,255)]):
        view[m] = .4*view[m]+.6*np.array(c)
    if ref is not None:
        edges,_ = cv2.findContours(ref.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(view,edges,-1,(236,182,255),1)
    return Image.fromarray(view.astype('uint8'))


def evaluate(folder, arms, target, sheet):
    name = folder.name
    doc = json.loads((folder/'analysis.json').read_text())
    info = json.loads((target/'details.json').read_text())
    if (digest(Path('fixtures')/(name+'.png')) != doc['image']['sha256']
            or digest(folder/'analysis.json') != info['analysis_sha256']
            or digest(arms/'refinement.json') != info['arms_sha256']):
        raise ValueError('Mismatched benchmarks')
    rgb = np.array(Image.open(folder/doc['image']['original']).convert('RGB'))
    old = previous_arms(folder,doc,arms,json.loads((arms/'refinement.json').read_text()))
    new = read_mask(target/'arm_coverage.png')
    shape = old.shape
    ref = draw_mask(shape, ARMS[name])
    row = dict(ms=info['elapsed_ms'], arms=[metrics(m,ref) for m in (old,new)])
    if name == 'crossed':
        accepted = {p['name'] for p in info['prompts'] if p['use']}
        def accepted_mask(label):
            return read_mask(target/(label+'.png')) if label in accepted else np.zeros(shape,bool)
        parts = [accepted_mask(side+'_forearm') for side in FOREARMS]
        fingers = accepted_mask('fingers')
        row['forearms'] = {side:metrics(m,draw_mask(shape,FOREARMS[side]))
                           for side,m in zip(FOREARMS,parts)}
        row['overlap_px'] = int((parts[0]&parts[1]).sum())
        row['fingers'] = metrics(fingers,draw_mask(shape,FINGERS))
        for i,view in enumerate([overlay(rgb,[old],ref),overlay(rgb,[new],ref),
                                 overlay(rgb,parts+[fingers],None)]):
            sheet.paste(view.crop((50,145,300,315)).resize((400,272)),(20+i*420,83))
    cape = read_mask(target/'cloak.png')
    raw = region_union(folder,doc,{'cape'})
    row['cape_px'] = [int(m.sum()) for m in (raw,cape)]
    if name in CLOAK:
        gt = draw_mask(shape,CLOAK[name])
        row['cape'] = [metrics(m,gt) for m in (raw,cape)]
        for i,m in enumerate((raw,cape)):
            view = overlay(rgb,[m],gt)
            view.thumbnail((286,570))
            x = 160+310*(i+2*int(name=='spear'))
            sheet.paste(view,(x-view.width//2,430))
    weapon = read_mask(target/'weapon.png')
    proposal = region_union(folder,doc,{'sword','spear'})
    body = read_mask(folder/doc['character']['mask'])
    cover = read_mask(target/'foreground_with_weapon.png')
    if not np.array_equal(cover,body|weapon) or not np.array_equal(weapon,proposal):
        raise ValueError('Weapon or silhouette changed')
    row['weapon_px'] = int(weapon.sum())
    if name in WEAPON:
        gt = draw_mask(shape,WEAPON[name])
        row['weapon'] = dict(original=metrics(proposal,gt), retained=metrics(weapon,gt),
                             clipped=metrics(proposal & body,gt),
                             coverage=[float(m[gt].mean()) for m in (body,cover)],
                             outside_px=int((weapon & ~body).sum()))
        crop = (180,305,320,605) if name=='crossed' else (0,0,115,855)
        for i,m in enumerate((proposal & body,weapon)):
            view = overlay(rgb,[m],gt).crop(crop)
            x = 20+600*i
            if name=='crossed':
                sheet.paste(view.resize((224,480)),(x+255,1100))
            else:
                for j,top in enumerate((0,590)):
                    sheet.paste(view.crop((0,top,115,top+265)).resize((112,258)),(x+120*j,1200))
    return row


def main():
    parser = argparse.ArgumentParser()
    for field in ('root','arms','out'):
        parser.add_argument(field,type=Path)
    args = parser.parse_args()
    page = Image.new('RGB',(1280,1620),'#131e31')
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(23)
    draw.text((20,25),'Arms-04                                      New coverage                               Visible forearms and fingers',font=font)
    draw.text((20,380),'Cape / original                Refined                           Spear / original                 Refined',font=font)
    draw.text((20,1020),'Weapon clipped to silhouette (simulation)                    Independent weapon (preserved)',font=font)
    draw.text((20,1060),'Mint = proposal     Violet outline = approximate reference     Spear shown at tip and base',font=ImageFont.load_default(18))
    rows = {n:evaluate(args.root/n,args.arms/n,args.out/n,page) for n in ARMS}
    rows['mean_arm_iou'] = [float(np.mean([rows[n]['arms'][i]['iou'] for n in ARMS])) for i in (0,1)]
    (args.out/'comparison.json').write_text(json.dumps(rows,indent=2,allow_nan=False))
    page.save(args.out/'comparison.png')
    print(rows['mean_arm_iou'])


if __name__=='__main__':
    main()
