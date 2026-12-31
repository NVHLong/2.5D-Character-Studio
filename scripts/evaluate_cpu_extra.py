"""Local diagnostics only. Do not overwrite the primary observations."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.ownership import read, digest, validate
from processing.panels import COLORS
from scripts.cpu_models import MODELS
from scripts.evaluate import MARKS
from scripts.panel_marks import SURFACES
from scripts.evaluate_details import draw_mask, metrics
from scripts.evaluate_visibility import ribbons, hair_metrics, TRACES
from scripts.detail_marks import WEAPON
from scripts.evaluate_ownership import preview


def evaluate(base,root,vit):
    page = Image.new('RGB',(1260,2000),'#111b2b')
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(19)
    pen.text((15,10),'M0.5     CPU     /     Wrist marks: mint = DWPose, yellow = current, pink = reference',font=font)
    for i,label in enumerate(['DWPose','Surfaces-05','SegFormer','MODNet alpha']):
        pen.text((225+i*285,48),label,font=font,anchor='mt')
    cases = {}
    errors = {k:[] for k in ['mediapipe','vitpose','dwpose','current']}
    for j,(name,(offset,marks)) in enumerate(MARKS.items()):
        src,dest = base/name,root/name
        a = json.loads((src/'analysis.json').read_text())
        validate(src,a)
        obs = json.loads((dest/'observations.json').read_text())
        v = json.loads((vit/(name+'.json')).read_text())
        if (obs['source']!=digest(src/'analysis.json') or v['source_sha256']!=obs['source']
            or a['baseline']['image']['sha256']!=digest(Path('fixtures')/(name+'.png'))
            or obs['models']!={k:m[-1] for k,m in MODELS.items()}
            or any(digest(dest/f)!=sha for f,sha in obs['files'].items())):
            raise ValueError('Changed inputs for '+name)
        rgb = np.asarray(Image.open(src/'original.png').convert('RGB'))
        labels = np.asarray(Image.open(dest/'labels.png'))
        alpha = np.asarray(Image.open(dest/'alpha.png'))
        if labels.shape!=rgb.shape[:2] or alpha.shape!=labels.shape or labels.max()>17:
            raise ValueError('Invalid prediction')
        pose = Image.fromarray(rgb)
        draw = ImageDraw.Draw(pose)
        points = {p['id']:p for p in obs['candidates']}
        row = dict(ms=obs['ms'],wrist={})
        for k,mark in zip(['left_wrist','right_wrist'],marks[2:]):
            old = a['visibility']['joints'][k]
            choices = dict(mediapipe=old['raw'],vitpose=v['points'][k]['candidate'],
                           dwpose=points[k]['xy'],current=old['xy'])
            if mark:
                ref = [mark[0]-offset,mark[1]]
                draw.circle(tuple(ref),15,outline='#ff0066',width=4)
                for method,xy in choices.items():
                    err = math.dist(xy,ref)
                    errors[method].append(err)
                    row['wrist'].setdefault(k,{})[method]=err
            if choices['current']:
                draw.circle(tuple(choices['current']),9,outline='#ffc600',width=4)
            draw.circle(tuple(choices['dwpose']),6,fill='#00ffd4',outline='black',width=1)
        def mask(k):
            return read(src/a['masks'][k]['path'])
        owned = {k:mask('own_'+k) for k in a['ownership']['palette']}
        current = sum(m for k,m in owned.items() if k in COLORS)>0
        garment = np.isin(labels,[4,5,7])
        groups = SURFACES[name]
        target = sum(draw_mask(labels.shape,g) for g in groups.values())>0
        roi = np.ones_like(target)
        if 'hem' not in groups:
            roi[321:]=False
        fill = garment & mask('own_pending') & ~mask('own_disputed') & ~mask('unknown')
        row['surface_iou'] = [metrics(m&roi,target&roi)['iou'] for m in (current,garment,current|fill)]
        row['fill_px'] = int(fill.sum())
        if name in TRACES:
            cloth = sum(owned.get(k,False) for k in ['arm','left_sleeve','right_sleeve','cloak'])>0
            refs = ribbons(labels.shape,TRACES[name])
            row['hair_boundary'] = [hair_metrics(pair,refs) for pair in
                    [(owned['hair'],cloth),(labels==2,garment|np.isin(labels,[14,15,17]))]]
        proxy = rgb.min(2)<235
        fg = mask('foreground_with_weapon')
        matte = alpha>=128
        protected_alpha = np.where(mask('weapon'),np.uint8(255),alpha)
        Image.fromarray(protected_alpha).save(dest/'alpha_protected.png')
        protected = protected_alpha>=128
        row['foreground_proxy'] = [metrics(m,proxy) for m in (fg,matte,protected)]
        row['soft_px'] = int(((alpha>0)&(alpha<255)).sum())
        if name in WEAPON:
            ref = draw_mask(labels.shape,WEAPON[name])
            row['weapon_recall'] = [float(m[ref].mean()) for m in (fg,matte,protected)]
        cases[name] = row
        parsed = preview(rgb,[(labels==2,'36cbb2'),(garment,'75bf84'),(np.isin(labels,[14,15]),'ff915b'),
                              (np.isin(labels,[6,12,13]),'90b9e6'),(labels==0,'37445a')])
        old = preview(rgb,[(owned['hair'],'36cbb2'),(current,'75bf84'),(owned['arm'],'ff915b'),
                           (mask('own_pending'),'45516d')])
        views = [pose,old,parsed,Image.fromarray(alpha).convert('RGB')]
        y = 82+j*382
        pen.text((12,y+10),name,font=font)
        for i,view in enumerate(views):
            view.thumbnail((250,370),Image.Resampling.LANCZOS)
            page.paste(view,(225+i*285-view.width//2,y))
    summary = dict(wrist_px={k:dict(n=len(e),median=float(np.median(e)),mean=float(np.mean(e)),worst=max(e))
                             for k,e in errors.items()},
                   time_ms={k:float(np.mean([r['ms'][k] for r in cases.values()])) for k in MODELS},
                   surface_iou=np.mean([r['surface_iou'] for r in cases.values()],axis=0).tolist())
    for key in ('iou','boundary_f'):
        summary['proxy_'+key]=np.mean([[t[key] for t in r['foreground_proxy']] for r in cases.values()],axis=0).tolist()
    page.save(root/'comparison.png')
    (root/'report.json').write_text(json.dumps(dict(summary=summary,cases=cases),indent=2,allow_nan=False))
    print(summary)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('root',type=Path)
    parser.add_argument('vit',type=Path)
    args = parser.parse_args()
    evaluate(args.base,args.root,args.vit)
