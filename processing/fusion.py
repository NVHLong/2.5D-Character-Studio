"""Conservative per-region fusion of existing local M0.5 observations."""
import argparse
import json
import math
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from processing.ownership import read, stats, digest, validate, adjacent, audit_graph
from processing.panels import interfaces, review_contacts
from scripts.cpu_models import MODELS
from scripts.vitpose_model import SHA


def near(mask,r):
    return cv2.dilate(mask.astype('uint8'),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,)*2))>0


def outline(fg,hair,weapon,alpha):
    # Only admit remote detail along existing strands. Avoid bridging leg gaps.
    r = max(2,round(len(fg)*.005))
    fringe = near(hair,3*r)
    band = (near(fg,r)&near(~fg,r)) | fringe
    fused = np.where(band,alpha,fg.astype('uint8')*255)
    fused[weapon] = 255
    return fused


def select_joints(doc,vit,obs):
    dw = {p['id']:p for p in obs['candidates']}
    result = {}
    for k,old in doc['visibility']['joints'].items():
        v = vit['points'][k]['candidate']
        d = dw[k]['xy']
        # Agreement alone cannot make an invisible pivot a measured one.
        agreement = math.dist(v,d)
        selected,method = old['xy'],old['method']
        limit = doc['baseline']['image']['height']*.015
        if (selected and k.endswith('_wrist') and dw[k]['in_frame'] and
                max(agreement,math.dist(selected,d),math.dist(selected,v))<=limit):
            selected = (.7*np.array(selected)+.15*np.array(d)+.15*np.array(v)).tolist()
            method = 'consensus'
        result[k]=dict(selected=selected,method=method,vitpose=v,dwpose=d,
                       separation=round(agreement,2),dw_score=dw[k]['score'],
                       vit_score=vit['points'][k]['score'])
    return result


def extend(owners,free,labels,alpha,pts):
    result = {k:m.copy() for k,m in owners.items()}
    free = free & (alpha>=128)
    y,x = np.indices(labels.shape)
    shoulder = np.mean(pts[:2],axis=0)
    hip = np.mean(pts[2:],axis=0)
    h = hip[1]-shoulder[1]
    w = np.linalg.norm(pts[0]-pts[1])
    if h<20 or w<10:
        return result
    t = (y-shoulder[1])/h
    center = shoulder[0]+(hip[0]-shoulder[0])*np.clip(t,0,1)
    lateral = abs(x-center)/w
    cloth = np.isin(labels,[4,5,7])
    # Separate body from loose sleeves and floor-length dresses.
    upper = (t>.05)&(t<.66)&(lateral<.48)
    plans = [('leg',np.isin(labels,[6,12,13]) & (t>.95) & (t<2.3),.34),
             ('boot',np.isin(labels,[9,10]) & (t>1.6),.12),
             ('hair',(labels==2),.035)]
    if 'leg' in owners and 'plate' not in owners:
        plans.append(('torso',cloth & upper,.23))
        plans.append(('hem',cloth & (t>=.66)&(t<1.7),.065))
    for k,region,radius in plans:
        if k in owners:
            result[k] |= free & region & near(owners[k],max(1,round(radius*w)))
    return result


def process(src,extra,vitfile,out):
    path = src/'analysis.json'
    doc = json.loads(path.read_text())
    validate(src,doc)
    if 'fusion' in doc:
        raise ValueError('Already fused')
    obs = json.loads((extra/'observations.json').read_text())
    vit = json.loads(vitfile.read_text())
    if (digest(path)!=obs['source'] or obs['source']!=vit['source_sha256'] or vit['checkpoint']!=SHA
        or obs['models']!={k:m[-1] for k,m in MODELS.items()}
        or any(digest(extra/f)!=obs['files'][f] for f in ('alpha.png','labels.png'))):
        raise ValueError('Wrong observations')
    m = {k:read(src/v['path']) for k,v in doc['masks'].items()}
    own = doc['ownership']
    audit,panels = own['audit'],own['panels']
    old = {k:m['own_'+k] for k in own['palette']}
    labels = np.asarray(Image.open(extra/'labels.png'))
    alpha = np.asarray(Image.open(extra/'alpha.png'))
    domain = m['own_domain']
    if labels.shape!=domain.shape or alpha.shape!=domain.shape or labels.max()>17:
        raise ValueError('Misaligned observations')
    matte = outline(m['foreground_with_weapon'],old['hair'],m['weapon'],alpha)
    free = m['own_pending'] & ~m['own_disputed'] & ~m['unknown']
    pts = [doc['baseline']['pose']['keypoints'][i]['xy'] for i in (11,12,23,24)]
    owners = extend(old,free,labels,alpha,np.array(pts)) if all(pts) else old
    count = sum(owners.values())
    pending = domain & (count==0)
    added = m['own_pending'] & ~pending
    if count.max()>1 or (added & ~free).any():
        raise ValueError('Contradictory owners')
    changes = {k:int((owners[k]&~v).sum()) for k,v in old.items()}
    decisions = {k:dict(added=n,source='surfaces+segformer+modnet' if n else 'surfaces')
                 for k,n in changes.items()}
    # Recheck contacts only AFTER masks are finalized.
    review = panels['review']
    marks = review['missing']+review['weak']
    for row in panels['interfaces']:
        for o in row['observations']:
            back = next(k for k in row['pair'] if k!=o['front'])
            marks.append([o['front'],back,*o['xy']])
    rows = interfaces(owners,audit['supported'])
    updated = review_contacts(rows,marks)
    edges = [dict(pair=row['pair'],front=row['front'],contact_box=o['box'])
             for row in rows if row['front'] for o in row['observations']]
    graph = audit_graph(owners,edges)
    doc['fusion']=dict(before=audit['after'],prior_review=review,parts=decisions,
                       joints=select_joints(doc,vit,obs),source=digest(path),
                       extra=digest(extra/'observations.json'),vitpose=digest(vitfile),
                       code=digest(Path(__file__)))
    audit.update(after=stats(count,domain),foreground=stats(count,m['foreground_with_weapon']),
                 order_after=graph,contacts=adjacent(owners,graph))
    panels.update(review=updated,interfaces=rows)
    out.mkdir()
    for f in doc['files']:
        shutil.copyfile(src/f,out/f)
    masks = {'own_'+k:owners[k] for k,n in changes.items() if n}
    masks.update(own_pending=pending,fusion_added=added)
    for k,v in masks.items():
        file = k+'.png'
        Image.fromarray(v.astype('uint8')*255).save(out/file)
        doc['files'][file]=digest(out/file)
        doc['masks'][k]=dict(path=file,enabled=True,stage='ownership',area=int(v.sum()))
    Image.fromarray(matte).save(out/'fusion_alpha.png')
    doc['files']['fusion_alpha.png']=digest(out/'fusion_alpha.png')
    validate(out,doc)
    (out/'analysis.json').write_text(json.dumps(doc,indent=2,allow_nan=False))
    print(src.name,changes,updated['matched'],graph['cyclic_pairs'])


def main():
    parser = argparse.ArgumentParser()
    for name in ('source','extra','vit'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args = parser.parse_args()
    paths = sorted(args.source.glob('*/analysis.json'))
    if not paths:
        parser.error('Missing bundles')
    args.out.mkdir(parents=True)
    for p in paths:
        n = p.parent.name
        process(p.parent,args.extra/n,args.vit/(n+'.json'),args.out/n)


if __name__=='__main__':
    main()
