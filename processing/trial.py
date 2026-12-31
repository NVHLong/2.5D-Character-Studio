"""Visible cutout trial. No hidden texture synthesis or rigging."""
import argparse
from pathlib import Path
import json
import sys
import cv2
import numpy as np
from PIL import Image
from processing.ownership import read,validate,digest,audit_graph
from processing.panels import interfaces,review_contacts
from processing.geometry import anchors


def fill(old,free,labels,pts):
    from scipy.ndimage import distance_transform_edt
    from skimage.measure import label,regionprops
    out={k:m.copy() for k,m in old.items()}
    y,x=np.indices(free.shape)
    shoulder=np.mean(pts[11:13],axis=0)
    hip=np.mean(pts[23:25],axis=0)
    w=np.linalg.norm(np.subtract(*pts[11:13]))
    h=hip[1]-shoulder[1]
    if w<10 or h<20:
        return out
    def add(k,mask):
        chosen=free&mask
        if chosen.any():
            out[k]=out.get(k,False)|chosen
            free[chosen]=False
    # Skin below the lower face, restricted to the neck and neckline.
    bottom=np.where(old['face'])[0].max()
    add('neck',(labels==11)&(y>=bottom-.07*h)&(y<shoulder[1]+.12*h)&
        (abs(x-shoulder[0])<.38*w)&(distance_transform_edt(~old['face'])<.38*h))
    # A dangling sleeve must meet an arm, extend below the hand, and stay lateral.
    if 'leg' not in old and 'cloak' in old:
        pieces=label(free&np.isin(labels,[4,7,17]),connectivity=2)
        arm_dist=distance_transform_edt(~old['arm'])
        for r in regionprops(pieces):
            t,l,b,u=r.bbox
            if (b-t>h*.7 and b-t>2*(u-l) and t<hip[1] and b>hip[1]
                and abs(r.centroid[1]-hip[0])>.25*w and arm_dist[pieces==r.label].min()<.09*w):
                add('drape',pieces==r.label)
    for k,ids,radius in [('boot',[9,10],.55),('leg',[6,12,13],.65),('bag',[16],.23),
                         ('belt',[8],.25),('arm',[14,15],.17),('hair',[2],.1)]:
        if k in old:
            add(k,np.isin(labels,ids)&(distance_transform_edt(~old[k])<radius*w))
    # Recover small enclosed holes only when surrounded by one visible surface.
    regions=label(free,connectivity=1)
    for r in regionprops(regions):
        if r.area>max(20,.008*w*w):
            continue
        t,l,b,u=r.bbox
        sl=np.s_[max(0,t-1):b+1,max(0,l-1):u+1]
        patch=regions[sl]==r.label
        border=(cv2.dilate(patch.astype('uint8'),np.ones((3,3),'uint8'))>0)&~patch
        for k,m in old.items():
            if k!='weapon' and border.sum()>=5 and (border&m[sl]).sum()>=.82*border.sum():
                out[k][sl] |= patch
                break
    return out


# General overlap priors for visible costume parts. Never inspect reference direction.
PRIOR={
 'hair':{'face','neck'},'face':{'neck'},'plate':{'arm','torso','neck'},
 'hip':{'torso','leg'},'belt':{'torso','hem','leg','hip','cloak'},
 'bag':{'belt','hem','leg','torso','cloak'},'boot':{'leg'},
 'hand':{'weapon','torso','leg','cloak','hem','hair','drape'},
 'fingers':{'left_sleeve','right_sleeve','torso'},
 'arm':{'cloak','hair','torso','hem'},'cloak':{'torso','hair'},
 'leg':{'train'},'hem':{'hip','train'},'torso':{'neck'},
 'left_forearm':{'torso'},'right_forearm':{'torso'},
 'left_sleeve':{'torso'},'right_sleeve':{'torso'}
}


def secondary_order(a,b):
    # Neighbouring segments of the same limb/garment can meet without hiding one another.
    if (a,b) in [('arm','hand'),('hem','torso')]:
        return None,'seam'
    if a=='arm' and b.endswith(('_forearm','_sleeve')):
        return None,'limb_boundary'
    prior={('arm','belt'):'arm',('arm','leg'):'arm',('arm','drape'):'arm',
           ('arm','fingers'):'fingers',('hair','torso'):'hair',
           ('hip','train'):'hip',('cloak','hem'):'hem'}
    if (a,b) in prior:
        return prior[a,b],'costume_prior'
    return None,'uncertain'


def boundary_depth(row,owners,depth):
    # Compare strips on the two actual surfaces, excluding the shared edge itself.
    l,t,r,b=row['contact_box']
    l,t=max(0,l-10),max(0,t-10)
    region=np.s_[t:b+10,l:r+10]
    line=np.zeros(depth[region].shape,'uint8')
    x,y,u,v=row['sides'].T
    line[y-t,x-l]=line[v-t,u-l]=1
    values=[]
    for radius in (3,6,10):
        zone=(cv2.dilate(line,np.ones((2*radius+1,)*2,'uint8'))>0)&(line==0)
        a,b=[depth[region][zone&owners[k][region]] for k in row['pair']]
        values.append(round(float(np.median(a)-np.median(b)),5) if min(a.size,b.size)>=8 else None)
    row['strip_depth']=values
    valid=[v for v in values if v is not None]
    for sign,key in zip((1,-1),row['pair']):
        if sum(v*sign>=.025 for v in valid)>=2 and min(v*sign for v in valid)>0:
            return key
    return None


def auto_order(owners,depth,pts):
    # Remove the manual front/back fragment distinction before making predictions.
    group=dict(owners)
    if 'rear_hem' in group:
        group['hem']=group['hem']|group.pop('rear_hem')
    rows=[]
    threshold=np.mean(pts[23:27],axis=0)[1]
    for r in interfaces(group,[]):
        # Local cloth can change direction at mid-thigh. Never use marked coordinates.
        if r['pair']==['hem','leg'] and 'train' not in group:
            upper=r['sides'][:,1]<threshold
            if min(int(upper.sum()),int((~upper).sum()))>=6:
                for part in (upper,~upper):
                    s=r['sides'][part]
                    box=s[:,:2].min(0).tolist()+(s[:,2:].max(0)+1).tolist()
                    rows.append(dict(r,sides=s,length=len(s),contact_box=box))
                continue
        rows.append(r)
    masks={k:cv2.erode(m.astype('uint8'),np.ones((3,3),'uint8'))>0 for k,m in group.items()}
    for r in rows:
        a,b=r['pair']
        x,y,u,v=r['contact_box']
        sl=np.s_[max(0,y-7):v+7,max(0,x-7):u+7]
        sides=[depth[sl][masks[k][sl]] for k in (a,b)]
        delta=float(np.median(sides[0])-np.median(sides[1])) if min(map(len,sides))>=10 else 0.
        front=None
        reason='weak'
        if r['length']>=6:
            if b in PRIOR.get(a,set()) or a in PRIOR.get(b,set()):
                front=a if b in PRIOR.get(a,set()) else b
                reason='part'
            elif (a,b)==('hem','leg'):
                # Below the middle thigh a trailing side panel may pass behind a leg.
                hip=np.mean(pts[23:25],axis=0)
                knee=np.mean(pts[25:27],axis=0)
                if knee[1]>hip[1]:
                    mid=np.median(r['sides'][:,1])
                    front='hem' if 'train' in group or mid<hip[1]+.5*(knee[1]-hip[1]) else 'leg'
                    reason='height'
            elif abs(delta)>=.025:
                front=a if delta>0 else b
                reason='depth'
            else:
                front=boundary_depth(r,group,depth)
                if front:
                    reason='strip'
                else:
                    front,reason=secondary_order(a,b)
        r.update(predicted=front,reason=reason,depth_delta=round(delta,5))
    return rows


def separate_tail(owners,rows,pts,rgb):
    from processing.geometry import split_hem
    if 'rear_hem' in owners or 'hem' not in owners or 'leg' not in owners:
        return {}
    mask=owners['hem']
    knee=np.mean(pts[25:27],axis=0)[1]
    if mask[int(knee):].sum()<.05*mask.sum():
        return {}
    # Demand a depth reversal in addition to the thigh-based direction estimate.
    seeds={'hem':[],'leg':[]}
    for row in rows:
        if row['pair']!=['hem','leg'] or not row['predicted']:
            continue
        front=row['predicted']
        if row['depth_delta']*(1 if front=='hem' else -1)<.025:
            continue
        x,y,u,v=row['sides'].T
        xy=np.where(mask[y,x,None],np.column_stack((x,y)),np.column_stack((u,v)))
        seeds[front].append(xy[np.argmin(np.linalg.norm(xy-np.median(xy,axis=0),axis=1))].tolist())
    if not all(seeds.values()):
        return {}
    if min(np.linalg.norm(np.subtract(a,b)) for a in seeds['hem'] for b in seeds['leg'])<=20:
        return {}
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(float)
    facing,rear=split_hem(mask,lab,seeds['hem'],seeds['leg'])
    if min(facing.sum(),rear.sum())<.05*mask.sum() or rear[int(knee):].sum()<=facing[int(knee):].sum():
        return {}
    owners.update(hem=facing,rear_hem=rear)
    return dict(seeds=seeds,rear_pixels=int(rear.sum()),front_pixels=int(facing.sum()))


def fragment_graph(owners,rows,depth):
    edges=[]
    contacts=[]
    for r in rows:
        if not r['predicted']:
            continue
        if 'rear_hem' in owners and 'hem' in r['pair']:
            continue
        edges.append(dict(pair=r['pair'],front=r['predicted'],contact_box=r['contact_box']))
    if 'rear_hem' in owners:
        for r in interfaces(owners,[]):
            if r['length']<6 or not {'hem','rear_hem'}.intersection(r['pair']):
                continue
            front=boundary_depth(r,owners,depth)
            reason='strip' if front else 'uncertain'
            if not front and 'rear_hem' not in r['pair']:
                x,y,u,v=r['sides'].T
                hits=set()
                for old in rows:
                    if old['pair']==r['pair'] and old['predicted']:
                        l,t,b,h=old['contact_box']
                        if ((x>=l)&(y>=t)&(u<b)&(v<h)).any():
                            hits.add(old['predicted'])
                if len(hits)==1:
                    front=hits.pop()
                    reason='inherited'
            item=dict(pair=r['pair'],front=front,contact_box=r['contact_box'],
                      length=r['length'],reason=reason,strip_depth=r['strip_depth'])
            contacts.append(item)
            if front:
                edges.append(item)
    return dict(audit_graph(owners,edges),fragment_contacts=contacts)


def assess(rows,panels):
    # Predictions already fixed. Use the inherited marks only to measure matches.
    marks=[['hem' if k=='rear_hem' else k for k in m] for m in anchors(panels)]
    result=review_contacts(rows,marks)
    checked=[(r['predicted'],o['front']) for r in rows for o in r['observations']]
    result.update(answered=sum(a is not None for a,b in checked),
                  correct=sum(a==b for a,b in checked),
                  automatic=sum(r['predicted'] is not None for r in rows))
    return result


def bilateral(owners,pts,selected):
    # Split broad symmetric labels by distance to the corresponding bone chain.
    result={}
    chains={'arm':[11,13,15],'hand':[15],'leg':[23,25,27],'boot':[27,31],
            'plate':[11],'hip':[23]}
    for k,m in owners.items():
        if k not in chains:
            result[k]=m
            continue
        y,x=np.where(m)
        pixels=np.column_stack([x,y])
        distances=[]
        for i,side in enumerate(('left','right')):
            chain=[np.array((selected[side+'_wrist']['selected'] if j==15 else None) or pts[j+i])
                   for j in chains[k]]
            dist=np.linalg.norm(pixels-chain[0],axis=1)
            for a,b in zip(chain,chain[1:]):
                d=b-a
                t=np.clip((pixels-a)@d/max(1,d@d),0,1)
                dist=np.minimum(dist,np.linalg.norm(pixels-a-t[:,None]*d,axis=1))
            distances.append(dist)
        left=np.zeros_like(m)
        left[y,x]=distances[0]<=distances[1]
        for i,(side,part) in enumerate([('left',left),('right',m&~left)]):
            if not part.any():
                continue
            if k in ('arm','leg'):
                a,b,c=[np.asarray(pts[j+i]) for j in chains[k]]
                if k=='arm' and selected[side+'_wrist']['selected']:
                    c=np.asarray(selected[side+'_wrist']['selected'])
                if k=='arm' and side+'_forearm' in owners:
                    result[side+'_upper_arm']=part
                    continue
                direction=(b-a)/max(np.linalg.norm(b-a),1)+(c-b)/max(np.linalg.norm(c-b),1)
                lower=np.zeros_like(m)
                lower[y,x]=((pixels-b)@direction)>0
                names=('upper_arm','forearm') if k=='arm' else ('thigh','shin')
                for tag,zone in zip(names,(part&~lower,part&lower)):
                    if zone.any():
                        result[side+'_'+tag]=zone
            else:
                result[side+'_'+k]=part
    return result


def fringe(parts,domain,alpha):
    from scipy.ndimage import distance_transform_edt
    ids=np.zeros_like(alpha)
    for i,m in enumerate(parts.values(),1):
        ids[m&(alpha>0)]=i
    distance,indices=distance_transform_edt(ids==0,return_indices=True)
    nearest=ids[tuple(indices)]
    # Preserve the original measurement domain and never absorb internal gaps.
    outside=~domain & (alpha>0)
    expanded={}
    for i,(k,m) in enumerate(parts.items(),1):
        limit=12 if k=='hair' else 5
        expanded[k]=m|(outside&(distance<=limit)&(nearest==i))
    return expanded


def export(folder,rgb,alpha,parts):
    folder.mkdir()
    coverage=np.zeros(alpha.shape,bool)
    manifest={}
    for k,m in parts.items():
        if (coverage&m).any():
            raise ValueError('Overlapping layers')
        coverage |= m
        pixels=np.zeros((*alpha.shape,4),'uint8')
        active=m&(alpha>0)
        if not active.any():
            continue
        pixels[active,:3]=rgb[active]
        pixels[active,3]=alpha[active]
        file=folder/(k+'.png')
        Image.fromarray(pixels).save(file)
        manifest[k]=dict(file=file.name,pixels=int(active.sum()),sha256=digest(file))
    joined=Image.new('RGBA',alpha.shape[::-1])
    for record in manifest.values():
        with Image.open(folder/record['file']) as im:
            joined=Image.alpha_composite(joined,im)
    joined.save(folder.parent/'parts_only.png')
    # Shift each part independently, with no wrap at the right edge.
    for k,record in manifest.items():
        with Image.open(folder/record['file']) as im:
            active=np.asarray(im)[:,:,3]>=128
        shift=max(1,round(.01*len(active)))
        moved=np.zeros_like(active)
        moved[:,shift:]=active[:,:-shift]
        record['shift_px']=shift
        record['vacated']=int((active&~moved).sum())
        record['collision']=int((moved&~active&coverage&(alpha>=128)).sum())
        record['clipped']=int(active[:,-shift:].sum())
    residual=np.zeros((*alpha.shape,4),'uint8')
    missing=(alpha>0)&~coverage
    residual[missing,:3]=rgb[missing]
    residual[missing,3]=alpha[missing]
    Image.fromarray(residual).save(folder.parent/'residual.png')
    with Image.open(folder.parent/'residual.png') as rest:
        rebuilt=Image.alpha_composite(joined,rest)
    rebuilt.save(folder.parent/'reassembled.png')
    reference=np.dstack([rgb,alpha])
    reference[alpha==0]=0
    if not np.array_equal(np.asarray(rebuilt),reference):
        raise ValueError('Reassembly differs')
    return dict(layers=manifest,visible=int((alpha>0).sum()),missing=int(missing.sum()),
                missing_opaque=int((missing&(alpha>=128)).sum()),mismatched_rgba=0)


def process(src,extra,out,stability):
    path=src/'analysis.json'
    doc=json.loads(path.read_text())
    validate(src,doc)
    if digest(extra/'observations.json')!=doc['fusion']['extra']:
        raise ValueError('Wrong parsing source')
    obs=json.loads((extra/'observations.json').read_text())
    if digest(extra/'labels.png')!=obs['files']['labels.png']:
        raise ValueError('Changed parsing map')
    if doc['geometry']['hidden'] and stability['source']!=digest(path):
        raise ValueError('Wrong joint candidates')
    base=doc['baseline']
    own=doc['ownership']
    old={k:read(src/('own_'+k+'.png')) for k in own['palette']}
    pending=read(src/'own_pending.png')
    alpha=np.asarray(Image.open(src/'fusion_alpha.png'))
    labels=np.asarray(Image.open(extra/'labels.png'))
    rgb=np.asarray(Image.open(src/'original.png').convert('RGB'))
    pts=[q['xy'] for q in base['pose']['keypoints']]
    free=pending & (alpha>=128) & ~read(src/'unknown.png') & ~read(src/'own_disputed.png')
    owners=fill(old,free.copy(),labels,pts)
    count=sum(owners.values())
    added=pending&(count>0)
    if count.max()>1 or (added&~free).any():
        raise ValueError('Invalid trial')
    depth=np.asarray(Image.open(src/base['depth']['path'])).astype('float32')/65535
    rows=auto_order(owners,depth,pts)
    split=separate_tail(owners,rows,pts,rgb)
    graph=fragment_graph(owners,rows,depth)
    review=assess(rows,own['panels'])
    out.mkdir()
    for k,m in owners.items():
        Image.fromarray(m.astype('uint8')*255).save(out/('own_'+k+'.png'))
    Image.fromarray((pending&~added).astype('uint8')*255).save(out/'pending.png')
    Image.fromarray(added.astype('uint8')*255).save(out/'added.png')
    parts=bilateral(owners,pts,doc['fusion']['joints'])
    domain=read(src/'own_domain.png')
    expanded=fringe(parts,domain,alpha)
    result=export(out/'layers',rgb,alpha,expanded)
    result['outer_added']=int(((sum(expanded.values())>0)&~domain).sum())
    result.update(source=digest(path),code=digest(Path(__file__)),before=int(pending.sum()),
                  pending=int((pending&~added).sum()),order=rows,graph=graph,review=review,split=split,
                  joints=stability.get('joints',{}),owners=list(owners),
                  additions={k:int((m&pending).sum()) for k,m in owners.items()})
    (out/'trial.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print(src.name,result['pending'],len(result['layers']),result['missing'],review['correct'],review['answered'],
          review['automatic'],review['substantial'],graph['cyclic_pairs'],flush=True)


def main():
    parser=argparse.ArgumentParser()
    for name in ('source','extra','stability'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    sys.path[:0]=[str(Path('models',d).resolve()) for d in ('geometry-deps','vitpose-deps')]
    paths=sorted(args.source.glob('*/analysis.json'))
    if not paths:
        parser.error('Missing source')
    stability=json.loads(args.stability.read_text())
    args.out.mkdir(parents=True)
    for path in paths:
        n=path.parent.name
        process(path.parent,args.extra/n,args.out/n,stability.get(n,{}))


if __name__=='__main__':
    main()
