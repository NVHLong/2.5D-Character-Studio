"""Compare the new clothing masks with their unsplit predecessor."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageFont

from processing.ownership import digest,read,validate
from processing.panels import COLORS
from scripts.panel_marks import SURFACES
from scripts.evaluate_details import draw_mask,metrics
from scripts.evaluate_ownership import preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline',type=Path)
    parser.add_argument('source',type=Path)
    args = parser.parse_args()
    page = Image.new('RGB',(1260,2060),'#131e31')
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(19)
    draw.text((14,12),'M0.5   |   Green: torso     Gold: shoulders     Orange: hips     Blue: hem     Purple: train     Grey: pending',font=font)
    for i,k in enumerate(['Original','Ownership-05','New surfaces','Review anchors']):
        draw.text((220+i*290,52),k,font=font,anchor='mt')
    result = {}
    for j,(name,groups) in enumerate(SURFACES.items()):
        f = args.source/name
        b = args.baseline/name
        doc = json.loads((f/'analysis.json').read_text())
        validate(f,doc)
        record = doc['ownership']['panels']
        if digest(b/'analysis.json')!=record['source']['analysis_sha256'] or digest(Path('fixtures')/(name+'.png'))!=doc['baseline']['image']['sha256']:
            raise ValueError('Unexpected benchmark')
        old = read(b/'own_garment.png')
        masks = {k:read(f/('own_'+k+'.png')) for k in COLORS}
        ref = {k:draw_mask(old.shape,polys) for k,polys in groups.items()}
        for k in json.loads((b/'analysis.json').read_text())['ownership']['palette']:
            if k!='garment' and digest(f/('own_'+k+'.png'))!=digest(b/('own_'+k+'.png')):
                raise ValueError('Protected part changed')
        new = sum(masks.values())>0
        target = sum(ref.values())>0
        # Exclude the unmarked lower body on the spear case.
        roi = np.ones_like(old)
        if 'hem' not in ref:
            roi[321:]=False
        masks['hem'] |= masks['train']
        result[name]=dict(union=[metrics(z&roi,target&roi) for z in (old,new)],
                          parts={k:metrics(masks[k],v) for k,v in ref.items()})
        masks['hem'] &= ~masks['train']
        rgb = np.asarray(Image.open(f/'original.png').convert('RGB'))
        views = [Image.fromarray(rgb),preview(rgb,[(old,'75bf84'),(read(b/'own_pending.png'),'45516d')]),
                 preview(rgb,[(masks[k],c) for k,c in COLORS.items()]+[(read(f/'own_pending.png'),'45516d')]),
                 Image.fromarray(rgb)]
        pen = ImageDraw.Draw(views[-1])
        for row in record['interfaces']:
            for obs in row['observations']:
                x,y=obs['xy']
                pen.ellipse((x-7,y-7,x+7,y+7),outline='#00ff96',width=4)
        for _,_,x,y in record['review']['missing']:
            pen.ellipse((x-7,y-7,x+7,y+7),outline='#fa1164',width=4)
        for _,_,x,y in record['review']['weak']:
            pen.ellipse((x-7,y-7,x+7,y+7),outline='#ffa500',width=4)
        y = 85+394*j
        draw.text((8,y+10),name,font=font)
        for i,img in enumerate(views):
            img.thumbnail((270,383),Image.Resampling.LANCZOS)
            page.paste(img,(220+290*i-img.width//2,y))
    page.save(args.source/'comparison.png')
    average = np.mean([[s['iou'] for s in r['union']] for r in result.values()],axis=0).tolist()
    print(average)
    (args.source/'comparison.json').write_text(json.dumps(dict(mean_iou=average,cases=result),indent=2))


if __name__=='__main__':
    main()
