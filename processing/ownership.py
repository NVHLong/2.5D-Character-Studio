"""Disjoint visible-region hypotheses. No layer extraction or inpainting."""
import argparse
import json
import shutil
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .unify import digest, local, order_conflicts, validate

PALETTE = dict(hair='36cbb2',face='ffe3b3',arm='ff915b',hand='ffcb68',
               left_forearm='ef6288',right_forearm='ffb055',fingers='ffda93',
               left_sleeve='de809a',right_sleeve='da7344',cloak='a789ef',
               weapon='4faeff',leg='90b9e6',boot='5766b3',bag='a29d48',
               belt='c68739',garment='6eae64')
CHILDREN = ('hand','left_forearm','right_forearm','left_sleeve','right_sleeve','fingers')


def read(path):
    with Image.open(path) as img:
        return np.asarray(img)>0


def claims(doc,masks):
    # Same-label duplicate proposals are one vote. Never count a parent against its child.
    output = {k:masks[k].copy() for k in ('hair','face','arm','cloak','weapon')}
    for r in doc['baseline']['regions']:
        k = r['label']
        if k in ('leg','leg boot','boot','bag','belt'):
            k = k.split()[0]
            output[k] = output.get(k,False) | masks[r['id']]
    hands = np.zeros_like(output['arm'])
    for p in doc['arms']['estimates']:
        if p['xy']:
            hands |= masks[p['hand']]
    for k in CHILDREN:
        if k=='hand':
            m = hands
        elif k in masks and doc['masks'][k]['enabled']:
            m = masks[k]
        else:
            continue
        output[k] = m & masks['arm']
        output['arm'] &= ~m
    return {k:v for k,v in output.items() if v.any()}


def audit_graph(nodes,edges):
    nodes = sorted(set(nodes))
    reach = {k:set() for k in nodes}
    known = []
    for e in edges:
        a,b = e['pair']
        if a==b or e['front'] not in (a,b,None) or a not in reach or b not in reach:
            raise ValueError('Inconsistent order endpoints')
        if e['front'] is not None:
            front = e['front']
            reach[front].add(b if front==a else a)
            known.append(e)
    for k in nodes:
        for a in nodes:
            if k in reach[a]:
                reach[a].update(reach[k])
    unknown,cycles,ordered = [],[],[]
    for a,b in combinations(nodes,2):
        ab,ba = b in reach[a],a in reach[b]
        if ab and ba:
            cycles.append([a,b])
        elif ab or ba:
            ordered.append([a,b] if ab else [b,a])
        else:
            unknown.append([a,b])
    return dict(nodes=nodes,local_cycles=list(order_conflicts(known)),cyclic_pairs=cycles,
                comparable=ordered,unconstrained=unknown,global_acyclic=not cycles,
                unique_order=bool(nodes) and not (unknown or cycles))


def contacts(candidates,edges):
    # A relation must still have adjacent support inside the reported box.
    accepted,unsupported = [],[]
    for edge in edges:
        a,b = edge['pair']
        if a in candidates and b in candidates:
            x,y,u,v = edge['contact_box']
            radius = max(2,round(len(candidates[a])*.006))
            near = cv2.dilate(candidates[b].astype('uint8'),np.ones((2*radius+1,)*2,'uint8'))
            if (candidates[a][y:v,x:u] & near[y:v,x:u]).sum()>=8:
                accepted.append(edge)
                continue
        unsupported.append(edge)
    return accepted,unsupported


def resolve(candidates,edges,unknown):
    # Decisions use the original claims simultaneously, never iteration order.
    count = sum(candidates.values())
    blocked = np.zeros_like(unknown)
    votes = {k:np.zeros_like(unknown) for k in candidates}
    cycles = list(order_conflicts(edges))
    for e in edges:
        a,b = e['pair']
        if not e['front']:
            continue
        x,y,u,v = e['contact_box']
        sl = np.s_[y:v,x:u]
        if any(a in cycle and b in cycle for cycle in cycles):
            blocked[sl] |= candidates[a][sl] & candidates[b][sl]
            continue
        votes[e['front']][sl] |= candidates[a][sl] & candidates[b][sl]
    cycle_pixels = blocked.copy()
    if 'boot' in votes and 'leg' in votes:
        votes['boot'] |= candidates['leg'] & candidates['boot']
    # The aggregate arm includes broad sleeve prompts. A local front edge is
    # not a pixel mask. Defer to the finer hair/apparel decision at this seam.
    if 'hair' in votes and 'arm' in votes:
        shared = candidates['hair'] & candidates['arm']
        votes['arm'] &= ~shared
        votes['hair'] |= shared
    single_vote = sum(votes.values())==1
    permitted = ~(unknown | blocked)
    return ({k:m & permitted & ((count==1) | ((count==2) & single_vote & votes[k]))
             for k,m in candidates.items()}, cycle_pixels)


def local_support(rgb,candidates,owners,unknown):
    """Two-sided nearest examples. No growth through previously inferred pixels."""
    lab = cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32')
    count = sum(candidates.values())
    open_pair = (count==2) & (sum(owners.values())==0) & ~unknown
    result = {k:m.copy() for k,m in owners.items()}
    radius = max(4,round(.018*len(rgb)))
    def examples(m):
        y,x = np.nonzero(m)
        return np.column_stack((lab[m],1.5*y,1.5*x)).astype('float32')
    for a,b in combinations(candidates,2):
        shared = open_pair & candidates[a] & candidates[b]
        if not shared.any():
            continue
        zone = cv2.dilate(shared.astype('uint8'),np.ones((radius*2+1,)*2,'uint8'))>0
        seeds = [examples(owners[k] & (count==1) & zone) for k in (a,b)]
        if min(map(len,seeds))<5:
            continue
        query = examples(shared)
        distances = [cv2.batchDistance(query,s,cv2.CV_32F,K=5)[0].mean(1) for s in seeds]
        for k,best,other in ((a,*distances),(b,*distances[::-1])):
            result[k][shared] = (best<.65*other) & (best<30)
    return result


def adjacent(owners,graph):
    comparable = {frozenset(p) for p in graph['comparable']}
    counts = []
    near = {k:cv2.dilate(owners[k].astype('uint8'),np.ones((5,5),'uint8'))>0 for k in graph['nodes']}
    for a,b in combinations(graph['nodes'],2):
        size = int(min((near[a]&owners[b]).sum(),(near[b]&owners[a]).sum()))
        if size>=8:
            counts.append(dict(pair=[a,b],near_px=size,constrained=frozenset((a,b)) in comparable))
    return counts


def garment(core,shape,fg):
    record = json.loads((core/'core.json').read_text())
    union = np.zeros(shape,bool)
    for p in record['prompts']:
        file = local(core,p['name']+'.png')
        if digest(file)!=p['sha256']:
            raise ValueError('Changed torso proposal')
        raw = read(file)
        if raw.shape!=shape:
            raise ValueError('Incorrect torso dimensions')
        x,y,u,v = map(round,p['box'])
        area = int(raw.sum())
        p['accepted'] = bool(p['predicted_iou']>=.55 and area and
                             raw[y:v,x:u].sum()>=.72*area and area<.7*fg.sum())
        if p['accepted']:
            union |= raw
    return union & fg,record


def stats(count,domain):
    return dict(single=int((domain & (count==1)).sum()),overlap=int((domain & (count>1)).sum()),
                unclaimed=int((domain & (count==0)).sum()),total=int(domain.sum()))


def process(source,core,target):
    doc = json.loads((source/'analysis.json').read_text(encoding='utf8'))
    validate(source,doc)
    if 'ownership' in doc:
        raise ValueError('Expected unmodified unified bundle')
    masks = {k:read(source/m['path']) for k,m in doc['masks'].items()}
    fg = masks['foreground_with_weapon']
    extra,record = garment(core,fg.shape,fg)
    if record['analysis_sha256']!=digest(source/'analysis.json') or record['sam_sha256']!=doc['baseline']['models']['sam']['sha256']:
        raise ValueError('Unrelated torso proposals')
    base = claims(doc,masks)
    count = sum(base.values())
    domain = fg | (count>0)
    edges,unsupported = contacts(base,doc['visibility']['relations'])
    graph = audit_graph(base,edges)
    owners,cycle_pixels = resolve(base,edges,masks['unknown'])
    initial = sum(owners.values())
    with Image.open(source/doc['baseline']['image']['original']) as src:
        rgb = np.asarray(src.convert('RGB'))
    owners = local_support(rgb,base,owners,masks['unknown'] | cycle_pixels)
    resolved = sum(owners.values())
    # Secondary proposals can fill omissions only, never overrule stronger observations.
    owners['garment'] = extra & (count==0) & ~masks['unknown']
    final = sum(owners.values())
    if final.max()>1 or ((final>0)&~domain).any():
        raise ValueError('Invalid partition')
    pending = domain & (final==0)
    overlaps = count>1
    target.mkdir()
    for name in doc['files']:
        shutil.copyfile(local(source,name),target/name)
    def save(name,m):
        filename = 'own_'+name+'.png'
        if filename in doc['files']:
            raise ValueError('Mask name collision')
        Image.fromarray(m.astype('uint8')*255).save(target/filename)
        doc['files'][filename] = digest(target/filename)
        doc['masks']['own_'+name] = dict(path=filename,stage='ownership',area=int(m.sum()),enabled=True)
    for k,m in owners.items():
        save(k,m)
    save('pending',pending)
    save('overlap',overlaps)
    save('disputed',pending & overlaps)
    save('domain',domain)
    save('outside',domain & ~fg)
    final_edges,lost = contacts(owners,edges)
    final_graph = audit_graph([k for k,v in owners.items() if v.any()],final_edges)
    checks = []
    for edge in final_edges:
        a,b = edge['pair']
        front = edge['front']
        if front is None:
            continue
        back = b if front==a else a
        x,y,u,v = edge['contact_box']
        shared = (base[a] & base[b])[y:v,x:u]
        checks.append(dict(pair=[a,b],front=front,shared=int(shared.sum()),
                           front_owned=int((shared & owners[front][y:v,x:u]).sum()),
                           back_owned=int((shared & owners[back][y:v,x:u]).sum())))
    pair_stats = []
    for a,b in combinations(base,2):
        shared = base[a] & base[b]
        if shared.any():
            pair_stats.append(dict(pair=[a,b],pixels=int(shared.sum()),
                                   remaining=int((pending & shared).sum())))
    report = dict(before=stats(count,domain),semantic=stats(initial,domain),
                  resolved=stats(resolved,domain),after=stats(final,domain),
                  contacts_before=adjacent(base,graph),contacts=adjacent(owners,final_graph),
                  foreground=stats(final,fg),outside=int((domain&~fg).sum()),
                  contested_remaining=int((pending & overlaps).sum()),pairs=pair_stats,
                  order_before=graph,order_after=final_graph,unsupported=unsupported+lost,
                  supported=final_edges,order_checks=checks,weapon_proposal=int(masks['weapon'].sum()),
                  weapon_owned=int(owners.get('weapon',np.zeros_like(fg)).sum()))
    doc['ownership'] = dict(palette={k:PALETTE[k] for k in owners},audit=report,core=record,
                            code_sha256=digest(Path(__file__)))
    validate(target,doc)
    (target/'analysis.json').write_text(json.dumps(doc,indent=2,allow_nan=False),encoding='utf8')
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('core',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    names = sorted(p.parent.name for p in args.source.glob('*/analysis.json'))
    if not names or set(names)!={p.parent.name for p in args.core.glob('*/core.json')}:
        parser.error('Expected matching sets of analyses and SAM proposals')
    args.out.mkdir(parents=True,exist_ok=False)
    reports = {n:process(args.source/n,args.core/n,args.out/n) for n in names}
    (args.out/'audit.json').write_text(json.dumps(reports,indent=2))
    for n,row in reports.items():
        print(n,row['before'],row['after'],row['contested_remaining'],len(row['supported']))


if __name__=='__main__':
    main()
