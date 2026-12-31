"""Paired diagnostics for the five local fixtures and four synthetic occlusions."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.evaluate import MARKS
from scripts.visibility_marks import ORDER, TRACES, HIDDEN
from processing.details import digest, region_union, read_mask


def ribbons(shape,traces):
    sides = [np.zeros(shape,bool) for _ in range(2)]
    for side,line in traces:
        xs,ys = zip(*line)
        y = np.arange(ys[0],ys[-1]+1)
        x = np.rint(np.interp(y,ys,xs)).astype(int)
        delta = np.arange(3,12)*(-1 if side=='left' else 1)
        for m,sign in zip(sides,(1,-1)):
            m[y[:,None],x[:,None]+sign*delta] = True
    return sides


def hair_metrics(pair,refs):
    hair,cloth = pair
    region = refs[0] | refs[1]
    return dict(samples=int(region.sum()),conflict=int((region & hair & cloth).sum()),
                missing=int((region & ~hair & ~cloth).sum()),
                correct=float(((refs[0]&hair&~cloth)|(refs[1]&cloth&~hair)).sum()/region.sum()),
                hair_recall=float(hair[refs[0]].mean()),cloth_recall=float(cloth[refs[1]].mean()))


def order_scores(doc,info,name):
    labels = {r['id']:('cloak' if r['label']=='cape' else
              'weapon' if 'spear' in r['label'] else r['label']) for r in doc['regions']}
    rows = []
    for front,back,(x,y) in ORDER[name]:
        base = {labels[e['front']] for e in doc['occlusions']
                if e['front'] and {labels[k] for k in e['pair']}=={front,back}}
        now = set()
        for edge in info['relations']:
            a,b,u,v = edge['contact_box']
            if (set(edge['pair'])=={front,back} and edge['front'] and
                    a-5<=x<u+5 and b-5<=y<v+5):
                now.add(edge['front'])
        rows.append(dict(name=name,expected=front,behind=back,anchor=[x,y],
                         previous=next(iter(base)) if len(base)==1 else None,
                         current=next(iter(now)) if len(now)==1 else None))
    return rows


def order_panel(rows):
    page = Image.new('RGB',(1120,700),'#121e30')
    draw = ImageDraw.Draw(page)
    draw.text((20,15),'Local order hypotheses   /   front > back',font=ImageFont.load_default(25))
    for i,r in enumerate(rows):
        x,y = r['anchor']
        u,v = 15+278*(i%4),68+316*(i//4)
        with Image.open(Path('fixtures')/(r['name']+'.png')) as im:
            crop = im.crop((x-55,y-47,x+55,y+47)).resize((250,214))
        page.paste(crop,(u,v))
        draw.text((u,v+219),r['name'].upper()+'   /   prior: '+str(r['previous'] or 'unknown'),
                  font=ImageFont.load_default(16))
        other = r['behind'] if r['current']==r['expected'] else r['expected']
        label = (r['current']+' > '+other) if r['current'] else 'unknown'
        draw.text((u,v+248),label.replace('_',' '),font=ImageFont.load_default(17),fill='#65e7cc')
    return page


def errors(folder,baseline,name):
    info = json.loads((folder/'visibility.json').read_text())
    prev = json.loads((baseline/'refinement.json').read_text())
    if info['analysis_sha256']!=prev['analysis_sha256'] or info['arms_sha256']!=digest(baseline/'refinement.json'):
        raise ValueError('Wrong arm benchmark')
    old = {p['id']:p['xy'] for p in prev['estimates'] if p['xy']}
    offset,marks = MARKS[name]
    rows = []
    for key,mark in zip(('left_wrist','right_wrist'),marks[2:]):
        if mark is None:
            continue
        j = info['joints'][key]
        target = [mark[0]-offset,mark[1]]
        def error(xy):
            return float(np.linalg.norm(np.subtract(xy,target))) if xy else None
        before = old.get(key,j['raw'])
        after = j['xy'] or j['raw']
        rows.append(dict(name=name,joint=key,method=j['method'],target=target,
                         previous=error(before),current=error(after),before=before,after=after))
    return rows


def summary(rows):
    result = {}
    for k in ('previous','current'):
        vals = [r[k] for r in rows if r[k] is not None]
        result[k] = dict(median_px=float(np.median(vals)),max_px=max(vals),
                         within_20=sum(v<=20 for v in vals),total=len(rows))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('original',type=Path)
    parser.add_argument('hidden',type=Path)
    parser.add_argument('--oval',type=Path)
    args = parser.parse_args()
    root = Path('runs')
    page = Image.new('RGB',(1120,1210),'#121e30')
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(22)
    draw.text((24,18),'Hair and clothing     /     Previous                                      Current',font=font)
    draw.text((24,54),'Mint = hair     Orange = cloak or arm     Pink = both     Grey = uncertain',font=ImageFont.load_default(18))
    pairs,clean,hidden,hair,oval = [],[],[],{},[]
    all_masks = [[],[]]
    refs = []
    flags = {}
    for name in MARKS:
        base = root/'review'/name
        details = root/'details-3'/name
        vis = args.original/name
        doc = json.loads((base/'analysis.json').read_text())
        info = json.loads((vis/'visibility.json').read_text())
        if (digest(base/'analysis.json')!=info['analysis_sha256'] or
                digest(details/'details.json')!=info['details_sha256'] or
                digest(Path('fixtures')/(name+'.png'))!=doc['image']['sha256']):
            raise ValueError('Wrong review or details input')
        pairs.extend(order_scores(doc,info,name))
        clean.extend(errors(vis,root/'arms-04'/name,name))
        if name in HIDDEN:
            flags[name] = {k:info['joints'][k]['method'] for k in HIDDEN[name]}
        if name in TRACES:
            old = (region_union(base,doc,{'hair'}),(read_mask(details/'arm_coverage.png') |
                   read_mask(details/'cloak.png')) & ~region_union(base,doc,{'hand'}))
            new = (read_mask(vis/'hair.png'),read_mask(vis/'apparel_contact.png'))
            masks = ribbons(old[0].shape,TRACES[name])
            hair[name] = [hair_metrics(p,masks) for p in (old,new)]
            refs.append([m.flatten() for m in masks])
            for i,(h,c) in enumerate((old,new)):
                all_masks[i].append([h.flatten(),c.flatten()])
                rgb = np.array(Image.open(base/'original.png').convert('RGB'),float)
                for mask,color in [(h,[0,215,169]),(c,[255,132,48]),(h&c,[255,21,135])]:
                    rgb[mask] = .38*rgb[mask]+.62*np.array(color)
                if i:
                    rgb[read_mask(vis/'unknown.png')] = [143,145,155]
                box = (65,125,235,325) if name=='cape' else (15,120,185,320)
                page.paste(Image.fromarray(rgb.astype('uint8')).crop(box).resize((255,300)),
                           (24+550*i+262*int(name=='crossed'),95))
        if name!='crossed':
            panel = Image.open(root/'hidden-input'/(name+'.png')).convert('RGB')
            if digest(root/'hidden-input'/(name+'.png'))!=json.loads((root/'hidden-arms'/name/'refinement.json').read_text())['input_sha256']:
                raise ValueError('Wrong synthetic image')
            hidden.extend(errors(args.hidden/name,root/'hidden-arms'/name,name))
            if args.oval:
                if digest(root/'oval-input'/(name+'.png'))!=json.loads((root/'oval-arms'/name/'refinement.json').read_text())['input_sha256']:
                    raise ValueError('Wrong oval input')
                oval.extend(errors(args.oval/name,root/'oval-arms'/name,name))
            for r in hidden[-2:]:
                x,y = r['target']
                i = len(hidden)-2+int(r['joint']=='right_wrist')
                crop = panel.crop((x-71,y-70,x+71,y+70)).resize((250,246))
                painter = ImageDraw.Draw(crop)
                for point,color in [(r['before'],'#ff653f'),(r['after'],'#17fadb')]:
                    if point:
                        u,v = np.subtract(point,[x-71,y-70])*[250/142,246/140]
                        painter.circle((u,v),6,color,'black',1)
                painter.circle((125,123),10,None,'#ffff55',3)
                xx,yy = 24+272*(i%4),558+320*(i//4)
                page.paste(crop,(xx,yy))
                draw.text((xx,yy-29),name+' / '+r['joint'],font=ImageFont.load_default(18))
                draw.text((xx,yy+251),f"{r['previous']:.1f}  >  {r['current']:.1f} px",font=font)
    draw.text((24,425),'Synthetic wrist occlusion    /    Orange = previous     Mint = current     Ring = reference',font=font)
    draw.text((24,466),'Markers outside the crop are omitted. Coincident markers appear mint.',font=ImageFont.load_default(18))
    page.save(args.original/'comparison.png')
    order_panel(pairs).save(args.original/'order.png')
    ref = np.concatenate(refs,axis=1)
    hair['all'] = [hair_metrics(np.concatenate(p,axis=1),ref) for p in all_masks]
    stats = {k:dict(correct=sum(r[k]==r['expected'] for r in pairs),
                    answered=sum(bool(r[k]) for r in pairs),total=len(pairs)) for k in ['previous','current']}
    data = dict(order=stats,pairs=pairs,hair=hair,clean=summary(clean),hidden=summary(hidden),
                synthetic_wrist_errors=hidden,occluded_joint_status=flags)
    if oval:
        data.update(oval=summary(oval),oval_wrist_errors=oval)
        print(data['oval'])
    (args.original/'comparison.json').write_text(json.dumps(data,indent=2,allow_nan=False))
    print(stats,hair,data['clean'],data['hidden'])


if __name__=='__main__':
    main()
