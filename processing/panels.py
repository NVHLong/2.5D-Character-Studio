"""Refine the clothing hypothesis and enumerate visible mask interfaces."""
import argparse
import json
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .ownership import adjacent, audit_graph, digest, local, read, stats, validate

COLORS = dict(torso='75bf84',plate='f5c557',hip='e39a45',hem='35abcd',train='8975e8')


def close(mask,r):
    return cv2.morphologyEx(mask.astype('uint8'),cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)))>0


def refine(doc,m,p,q):
    pts = [doc['baseline']['pose']['keypoints'][i]['xy'] for i in (11,12,23,24)]
    shoulders,hips = np.array(pts).reshape(2,2,2)
    top = shoulders.mean(axis=0)
    w = np.linalg.norm(shoulders[0]-shoulders[1])
    h = hips[:,1].mean()-top[1]
    yy,xx = np.indices(m['own_domain'].shape)
    y,x = (yy-top[1])/h,(xx-top[0])/w
    free = m['own_pending'] & ~m['unknown'] & ~m['own_disputed']
    old = m['own_garment']
    available = free | old
    long_dress = 'own_leg' not in m
    armored = (not long_dress and any(r['label']=='armor' for r in doc['baseline']['regions'])
               and all(q['plate_'+s]>.75 for s in 'lr'))
    waist = .56 if long_dress else .71
    if 'own_belt' in m:
        belt = y[m['own_belt'] & (y>.32) & (y<.99)]
        if len(belt)>50:
            waist = float(np.median(belt))
    if armored:
        waist -= .16
    def reliable(k,threshold,share):
        return q[k]>=threshold and (p[k]&available).sum()>=max(40,share*p[k].sum())
    upper = (y>-.37)&(y<waist)&(abs(x)<.52)
    torso = old & (y<waist)
    if reliable('vest',.60,.5):
        torso |= p['vest'] & upper & ((abs(x)<.26)&(y>0) if long_dress else True)
        if not long_dress:
            # Bridge holes between shoulder and belt only in supported rows.
            span = (abs(x)<.36)&(y>.14)&(y<waist-.06)
            evidence = (torso&span).sum(axis=1)>.3*w
            torso |= span & evidence[:,None]
    torso = close(torso,round(.055*w)) & available
    plate = np.zeros_like(old)
    hip = plate.copy()
    hem = old & ~torso
    if armored:
        plate = (p['plate_l']|p['plate_r']) & (abs(x)>.27)&(y<.35)&(y>-.48)
        plate = close(plate,3) & available
        # Side plates between the belt and thigh. Require symmetric armor evidence.
        zone = ((abs(x)>.22)|(y<.65))&(abs(x)<.8)&(y>waist)&(y<1.32)&available
        hip = zone & close(p['vest']|old|p['skirt']|p['flap_r']|p['flap_l'],round(w*.12))
        # Recover a truncated side only near its existing support on frontal poses.
        if abs(shoulders[0,1]-shoulders[1,1])<.1*w and abs(hips[:,0].mean()-top[0])<.1*w:
            mirror = cv2.warpAffine(hip.astype('uint8'),np.float32([[-1,0,2*top[0]],[0,1,0]]),
                                    (hip.shape[1],hip.shape[0]),flags=cv2.INTER_NEAREST)
            near = cv2.dilate(hip.astype('uint8'),np.ones((round(.6*w),)*2,'uint8'))
            hip |= zone & (mirror>0) & (near>0)
    if reliable('skirt',.7,.76):
        hem |= p['skirt'] & (y>waist) & (y<1.76)
    if reliable('tabard',.72,.75):
        hem |= p['tabard'] & (abs(x)<.37) & (y>waist)
    if reliable('train',.72,.65) and armored:
        hem |= p['train'] & (y>1.05)
    for s in 'lr':
        tail = 'tail_'+s
        if reliable(tail,.73,.70):
            # Long strips may instead depict an exposed thigh.
            if (p[tail]&p['thigh_'+s]).sum()<.35*p[tail].sum():
                hem |= p[tail] & (y>1)
    if long_dress:
        # No leg boundary to distinguish a dangling sleeve from the skirt.
        # Keep the original lower outline and only bridge small interior gaps.
        hem = old & ~torso
    hem = close(hem,round(w*.04)) & available
    torso &= ~plate
    hip &= ~(plate|torso)
    hem &= ~(plate|torso|hip)
    train = np.zeros_like(hem)
    if armored and reliable('train',.72,.65):
        train = hem & (y>1.23) & ~close(p['tabard'],3) & (p['train']|(y>1.6)|(abs(x)>.47))
    return dict(torso=torso,plate=plate,hip=hip,hem=hem&~train,train=train)


def interfaces(owners,edges):
    """Count shared pixel sides, excluding diagonal and gapped proximity."""
    names = sorted(owners)
    ids = np.zeros_like(owners[names[0]],dtype=np.int32)
    for i,k in enumerate(names,1):
        if (ids[owners[k]]!=0).any():
            raise ValueError('Duplicate ownership')
        ids[owners[k]]=i
    groups = {}
    for dy,dx in ((0,1),(1,0)):
        a = ids[:len(ids)-dy,:ids.shape[1]-dx]
        b = ids[dy:,dx:]
        ys,xs = np.where((a!=b)&(a>0)&(b>0))
        for y,x in zip(ys.tolist(),xs.tolist()):
            pair = tuple(sorted((names[a[y,x]-1],names[b[y,x]-1])))
            groups.setdefault(pair,[]).append((x,y,x+dx,y+dy))
    rows = []
    for pair,sides in sorted(groups.items()):
        line = np.zeros_like(ids,dtype='uint8')
        x,y,u,v = np.array(sides).T
        line[y,x]=line[v,u]=1
        n,labels,boxes,_ = cv2.connectedComponentsWithStats(line)
        index = labels[y,x]
        side_array = np.array(sides,dtype='int32')
        for i in range(1,n):
            a,b,w,h,_ = boxes[i].tolist()
            pixels = side_array[index==i]
            hits = []
            for e in edges:
                if set(e['pair'])!=set(pair) or e['front'] is None:
                    continue
                l,t,r,d = e['contact_box']
                inside = (pixels[:,0]>=l)&(pixels[:,1]>=t)&(pixels[:,2]<r)&(pixels[:,3]<d)
                if inside.any():
                    hits.append(e['front'])
            rows.append(dict(pair=list(pair),contact_box=[a,b,a+w,b+h],length=len(pixels),
                             prior=sorted(set(hits)),sides=pixels))
    return rows


def process(source,panels,target,marks):
    doc = json.loads((source/'analysis.json').read_text())
    validate(source,doc)
    own = doc['ownership']
    if 'garment' not in own['palette']:
        raise ValueError('Expected ownership baseline')
    m = {k:read(source/v['path']) for k,v in doc['masks'].items()}
    record = json.loads((panels/'core.json').read_text())
    if record['analysis_sha256']!=digest(source/'analysis.json') or record['sam_sha256']!=doc['baseline']['models']['sam']['sha256']:
        raise ValueError('Unexpected panel source')
    p,q = {},{}
    for item in record['prompts']:
        k = item['name']
        file = local(panels,k+'.png')
        if digest(file)!=item['sha256']:
            raise ValueError('Changed proposal')
        p[k],q[k] = read(file),item['predicted_iou']
        if p[k].shape!=m['own_domain'].shape:
            raise ValueError('Wrong size')
    if not p:
        raise ValueError('Insufficient pose evidence')
    old = {k:m['own_'+k] for k in own['palette']}
    prior = own['audit']['supported']
    before = interfaces(old,prior)
    parts = refine(doc,m,p,q)
    owners = {k:v for k,v in old.items() if k!='garment'}
    owners.update({k:v for k,v in parts.items() if v.any()})
    count = sum(owners.values())
    pending = m['own_domain'] & (count==0)
    if (pending&~m['own_pending']).any() or count.max()>1:
        raise ValueError('Ownership regression')
    rows = interfaces(owners,prior)
    review = review_contacts(rows,marks)
    previous = review_contacts(before,marks,baseline=True)
    observed = [dict(pair=r['pair'],front=r['front'],contact_box=obs['box'])
                for r in rows if r['front'] for obs in r['observations']]
    graph = audit_graph(owners,observed)
    target.mkdir()
    for name in doc['files']:
        shutil.copyfile(source/name,target/name)
    own['palette'].pop('garment')
    for k in parts:
        if k in owners:
            own['palette'][k]=COLORS[k]
    for k,mask in {**parts,'pending':pending}.items():
        key = 'own_'+k
        file = target/(key+'.png')
        Image.fromarray(mask.astype('uint8')*255).save(file)
        doc['files'][file.name]=digest(file)
        doc['masks'][key]=dict(path=file.name,stage='ownership',area=int(mask.sum()),enabled=bool(mask.any()))
    doc['masks']['own_garment']['enabled']=False
    audit = own['audit']
    audit['panel_baseline']=audit['after']
    audit.update(after=stats(count,m['own_domain']),foreground=stats(count,m['foreground_with_weapon']),
                 order_after=graph,contacts=adjacent(owners,graph))
    own['panels']=dict(source=record,code_sha256=digest(Path(__file__)),previous=previous,
                       review=review,interfaces=rows,method='manual_anchors',radius_px=10,min_sides=6)
    validate(target,doc)
    (target/'analysis.json').write_text(json.dumps(doc,indent=2,allow_nan=False))
    return dict(before=audit['panel_baseline'],after=audit['after'],previous=previous,review=review,
                order=graph,interfaces=rows)


def review_contacts(rows,marks,baseline=False):
    missing,weak = [],[]
    for r in rows:
        r.update(front=None,observations=[])
    for front,back,x,y in marks:
        a,b = [("garment" if baseline and k in COLORS else k) for k in (front,back)]
        matches = []
        for i,r in enumerate(rows):
            if set(r['pair'])!={a,b}:
                continue
            sides = r['sides']
            distance = np.hypot((sides[:,0]+sides[:,2])/2-x,(sides[:,1]+sides[:,3])/2-y)
            matches.append((float(distance.min()),i))
        strong = [(dist,i) for dist,i in matches if rows[i]['length']>=6 and dist<=10]
        if not strong and matches and min(matches)[0]<=10:
            weak.append([front,back,x,y])
            continue
        if not strong:
            missing.append([front,back,x,y])
            continue
        distance,i = min(strong)
        l,t,r,d = rows[i]['contact_box']
        box = [max(l,x-11),max(t,y-11),min(r,x+12),min(d,y+12)]
        rows[i]['observations'].append(dict(front=a,xy=[x,y],distance=round(distance,2),box=box))
    for r in rows:
        del r['sides']
        heads = {m['front'] for m in r['observations']}
        r['conflict']=len(heads)>1
        if len(heads)==1:
            r['front']=next(iter(heads))
    return dict(total=len(rows),length=sum(r['length'] for r in rows),marks=len(marks),
                missing=missing,weak=weak,reviewed=sum(bool(r['front']) for r in rows),
                matched=sum(len(r['observations']) for r in rows if r['front']),
                substantial=sum(r['length']>=6 for r in rows),
                conflicts=sum(r['conflict'] for r in rows),
                prior=sum(bool(r['prior']) for r in rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('panels',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--review',type=Path)
    args = parser.parse_args()
    inputs = sorted(args.source.glob('*/analysis.json'))
    if not inputs:
        parser.error('No baseline bundles')
    marks = json.loads(args.review.read_text()) if args.review else {}
    args.out.mkdir(parents=True,exist_ok=False)
    results = {}
    for f in inputs:
        name = f.parent.name
        annotations = marks.get(digest(f.parent/'original.png'),[])
        r = process(f.parent,args.panels/name,args.out/name,annotations)
        results[name]=r
        print(name,r['after'],r['review'])
    (args.out/'audit.json').write_text(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
