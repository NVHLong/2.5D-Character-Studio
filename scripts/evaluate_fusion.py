"""Paired measurements on the development fixtures, never used in inference."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.ownership import digest, read, validate
from processing.panels import COLORS
from scripts.evaluate import MARKS
from scripts.panel_marks import SURFACES
from scripts.evaluate_details import metrics, draw_mask
from scripts.detail_marks import WEAPON
from scripts.evaluate_visibility import ribbons, hair_metrics, TRACES
from scripts.evaluate_ownership import preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    page = Image.new('RGB',(1140,2000),'#111b2b')
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(19)
    for i,label in enumerate([args.source.name,args.out.name,'Added pixels','Alpha']):
        pen.text((214+i*260,20),label,font=font,anchor='mt')
    cases = {}
    for j,(n,(offset,marks)) in enumerate(MARKS.items()):
        src,dst = args.source/n,args.out/n
        doc = json.loads((dst/'analysis.json').read_text())
        validate(dst,doc)
        f = doc['fusion']
        if f['source']!=digest(src/'analysis.json') or digest(Path('fixtures')/(n+'.png'))!=doc['baseline']['image']['sha256']:
            raise ValueError('Wrong reference')
        own = doc['ownership']
        rgb = np.array(Image.open(src/'original.png').convert('RGB'))
        shape = rgb.shape[:2]
        prior = json.loads((src/'analysis.json').read_text())
        masks = [{k:read(folder/('own_'+k+'.png')) for k in palette}
                 for folder,palette in [(src,prior['ownership']['palette']),(dst,own['palette'])]]
        merged = dict(masks[1])
        if 'rear_hem' in merged:
            merged['hem'] = merged['hem'] | merged['rear_hem']
        if any((v&~merged[k]).any() for k,v in masks[0].items()):
            raise ValueError('Existing owner lost')
        proxy = rgb.min(2)<235
        silhouettes = [(np.asarray(Image.open(src/'fusion_alpha.png'))>=128 if 'fusion' in prior else read(src/'foreground_with_weapon.png')),np.asarray(Image.open(dst/'fusion_alpha.png'))>=128]
        roi = np.ones(shape,bool)
        if 'hem' not in SURFACES[n]:
            roi[321:]=False
        ref = sum(draw_mask(shape,g) for g in SURFACES[n].values())>0
        surfaces = [sum(m for k,m in group.items() if k in COLORS or k=='rear_hem')>0 for group in masks]
        review = own['panels']['review']
        row = dict(surface=[metrics(m&roi,ref&roi)['iou'] for m in surfaces],
                   before=f['before'],after=own['audit']['after'],wrist=[],
                   outline=[metrics(m,proxy) for m in silhouettes],
                   matched=[f['prior_review']['matched'],review['matched']],
                   remaining=review['substantial']-review['reviewed'],
                   cycles=own['audit']['order_after']['cyclic_pairs'])
        if n in TRACES:
            refs = ribbons(shape,TRACES[n])
            row['hair']=[hair_metrics((g['hair'],sum(g.get(k,False) for k in
                ['arm','cloak','left_sleeve','right_sleeve'])>0),refs)['correct'] for g in masks]
        if n in WEAPON:
            weapon = draw_mask(shape,WEAPON[n])
            row['weapon']=[float(m[weapon].mean()) for m in silhouettes]
        for k,mark in zip(('left_wrist','right_wrist'),marks[2:]):
            if mark:
                point = (mark[0]-offset,mark[1])
                row['wrist'].append([math.dist(point,xy) for xy in
                    [prior['fusion']['joints'][k]['selected'] if 'fusion' in prior else doc['visibility']['joints'][k]['xy'],f['joints'][k]['selected']]])
        cases[n]=row
        added = read(dst/'fusion_added.png')
        views = [preview(rgb,[(v,own['palette'][k]) for k,v in group.items()]+
                         [(read(folder/'own_pending.png'),'45516d')])
                 for group,folder in zip(masks,[src,dst])]
        views.extend([preview(rgb,[(added,'ff0066')]),Image.open(dst/'fusion_alpha.png').convert('RGB')])
        y = 68+j*385
        pen.text((9,y+10),n,font=font)
        for i,view in enumerate(views):
            view.thumbnail((236,375),Image.Resampling.LANCZOS)
            page.paste(view,(214+i*260-view.width//2,y))
        print(n,row['surface'],row.get('hair'),row.get('weapon'),row['matched'])
    errors = [v for r in cases.values() for v in r['wrist']]
    summary = dict(surface=np.mean([r['surface'] for r in cases.values()],axis=0).tolist(),
                   wrist_median=np.median(errors,axis=0).tolist(),wrist_mean=np.mean(errors,axis=0).tolist(),
                   matched=np.sum([r['matched'] for r in cases.values()],axis=0).tolist(),
                   remaining=sum(r['remaining'] for r in cases.values()),
                   single=[sum(r[k]['single'] for r in cases.values()) for k in ('before','after')])
    for key in ('iou','boundary_f'):
        summary[key]=np.mean([[m[key] for m in r['outline']] for r in cases.values()],axis=0).tolist()
    print(summary)
    page.save(args.out/'comparison.png')
    (args.out/'report.json').write_text(json.dumps(dict(summary=summary,cases=cases),indent=2))


if __name__=='__main__':
    main()
