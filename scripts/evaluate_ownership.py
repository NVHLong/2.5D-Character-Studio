"""Development diagnostics. Reference polygons do not enter the ownership stage."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.ownership import CHILDREN, claims, digest, read, validate
from scripts.arm_marks import ARMS
from scripts.detail_marks import CLOAK, WEAPON
from scripts.evaluate_details import draw_mask, metrics
from scripts.evaluate_visibility import hair_metrics, ribbons
from scripts.visibility_marks import TRACES


def preview(rgb,colors):
    result = rgb.astype(float)
    for mask,color in colors:
        result[mask] = result[mask]*.28+np.array(bytes_to_rgb(color))*.72
    return Image.fromarray(result.astype('uint8'))


def bytes_to_rgb(code):
    return list(bytes.fromhex(code))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    args = parser.parse_args()
    page = Image.new('RGB',(1280,2100),'#131e31')
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(21)
    draw.text((18,16),'M0.5    /    Visible pixels       Pink = overlap     Slate = unassigned     Gold = still disputed',font=font)
    for i,label in enumerate(['Source','Unified-01','Ownership','Remaining gaps']):
        draw.text((250+280*i,68),label,font=font,anchor='mt')
    result = {}
    aggregate = {}
    for j,name in enumerate(ARMS):
        folder = args.source/name
        doc = json.loads((folder/'analysis.json').read_text(encoding='utf8'))
        validate(folder,doc)
        if digest(Path('fixtures')/(name+'.png'))!=doc['baseline']['image']['sha256']:
            raise ValueError('Wrong fixture for review marks')
        masks = {k:read(folder/v['path']) for k,v in doc['masks'].items()}
        record = doc['ownership']
        row = record['audit']
        before = claims(doc,masks)
        after = {k:masks['own_'+k] for k in record['palette']}
        tests = {}
        for k,polys in [('arm',ARMS),('cloak',CLOAK),('weapon',WEAPON)]:
            if name not in polys:
                continue
            ref = draw_mask(masks['arm'].shape,polys[name])
            new = after[k].copy()
            if k=='arm':
                for child in CHILDREN:
                    new |= after.get(child,False)
            tests[k] = [metrics(z,ref) for z in (masks[k],new)]
        if name in TRACES:
            targets = ribbons(masks['arm'].shape,TRACES[name])
            tests['boundary'] = [hair_metrics(pair,targets) for pair in
                ((masks['hair'],masks['apparel_contact']),
                 (after['hair'],after.get('cloak',False)|after['arm']|
                  after.get('left_sleeve',False)|after.get('right_sleeve',False)))]
        result[name] = tests
        for k in ('before','semantic','resolved','after','foreground'):
            group = aggregate.setdefault(k,{})
            for key,x in row[k].items():
                group[key] = group.get(key,0)+x
        for k in ('contacts_before','contacts'):
            group = aggregate.setdefault(k,dict(total=0,constrained=0))
            group['total']+=len(row[k])
            group['constrained']+=sum(t['constrained'] for t in row[k])
        with Image.open(folder/'original.png') as image:
            rgb = np.array(image.convert('RGB'))
        palette = record['palette']
        old = [(v,palette[k]) for k,v in before.items()]
        old += [(masks['own_overlap'],'ff1469'),(masks['own_domain']&(sum(before.values())==0),'45516d')]
        current = [(v,palette[k]) for k,v in after.items()]
        gaps = [(masks['own_pending'],'45516d'),(masks['own_disputed'],'ffd44a')]
        views = [Image.fromarray(rgb),preview(rgb,old),preview(rgb,current+gaps),preview(rgb,gaps)]
        y = 110+j*396
        draw.text((10,y+18),name.upper(),font=ImageFont.load_default(16),fill='#60e6ce')
        for i,view in enumerate(views):
            view.thumbnail((260,380),Image.Resampling.LANCZOS)
            page.paste(view,(250+280*i-view.width//2,y))
    for k in ('arm','cloak','weapon'):
        aggregate[k+'_iou'] = np.mean([[x['iou'] for x in row[k]] for row in result.values() if k in row],axis=0).tolist()
    page.save(args.source/'comparison.png')
    (args.source/'comparison.json').write_text(json.dumps(dict(summary=aggregate,cases=result),indent=2))
    print(aggregate)


if __name__=='__main__':
    main()
