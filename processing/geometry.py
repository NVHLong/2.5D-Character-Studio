"""Optional M0.5 postprocess. Use separate geometry dependencies on CPU."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import cv2
import numpy as np
from PIL import Image

from processing.ownership import adjacent,audit_graph,stats,validate,read,digest,claims
from processing.panels import interfaces,review_contacts
from processing.joint_fit import hypotheses
from scripts.review_geometry import review as review_seams


def propagate(owners,free,labels,lab):
    from scipy.spatial import cKDTree
    from skimage.measure import label
    from skimage.segmentation import find_boundaries
    from scipy.ndimage import binary_dilation
    out = {k:m.copy() for k,m in owners.items()}
    # No inferred pixel can seed another inference. Rank competing local surfaces.
    regions = {'hair':[2],'leg':[6,12,13],'boot':[9,10],'belt':[8],'bag':[16],
               'arm':[14,15],'torso':[4,7],'hem':[4,5,7,17],
               'cloak':[4,7,17],'hip':[4,7],'plate':[4,7]}
    y,x = np.where(free)
    if not len(y):
        return out
    def features(y,x):
        return np.column_stack((.85*y,.85*x,lab[y,x]))
    query = features(y,x)
    costs = []
    keys = []
    for k,m in owners.items():
        if k not in regions or not m.any():
            continue
        # A long dress merges the sleeves and torso in the parsing model.
        if 'leg' not in owners and k in ('torso','hem'):
            continue
        # Avoid growing the cloak over exposed trousers at overlapping hems.
        if k=='cloak' and 'leg' in owners:
            continue
        sy,sx = np.where(find_boundaries(m,mode='inner'))
        if len(sy)<4:
            continue
        cost = cKDTree(features(sy,sx)).query(query,k=4)[0].mean(1)
        cost[~np.isin(labels[y,x],regions[k])]=np.inf
        keys.append(k)
        costs.append(cost)
    if not keys:
        return out
    order = np.argsort(costs,axis=0)
    best = np.min(costs,axis=0)
    runner = np.sort(costs,axis=0)[1] if len(keys)>1 else np.inf
    for i,k in enumerate(keys):
        threshold = 38 if k in ('leg','boot') else 21
        good = (order[0]==i)&(best<threshold)&(best<.76*runner)
        candidate = np.zeros_like(free)
        candidate[y[good],x[good]]=True
        components = label(candidate,connectivity=1)
        supported = np.unique(components[binary_dilation(owners[k]) & candidate])
        out[k] |= np.isin(components,supported)
    return out


def split_hem(mask,lab,front,back):
    """Minimum cut with hard local orientation anchors and a soft spatial prior."""
    import maxflow
    y,x = np.where(mask)
    coords = np.column_stack((x,y))
    if len(coords)<2:
        raise ValueError('Insufficient hem')
    def distances(points):
        return np.min([np.linalg.norm(coords-p,axis=1) for p in points],axis=0)
    df,db = distances(front),distances(back)
    if np.any((df<=10)&(db<=10)) or min(df)>10 or min(db)>10:
        raise ValueError('Incompatible hem anchors')
    g = maxflow.Graph[float]()
    ids = g.add_nodes(len(x))
    index = np.full(mask.shape,-1,int)
    index[y,x] = ids
    for i,(u,v) in enumerate(coords):
        bias = .08*(db[i]-df[i])/(df[i]+db[i]+1)
        g.add_tedge(i,100 if df[i]<=10 else max(0,bias),100 if db[i]<=10 else max(0,-bias))
        for a,b in ((u-1,v),(u,v-1)):
            if a>=0 and b>=0 and index[b,a]>=0:
                delta = lab[b,a]-lab[v,u]
                weight = .1+np.exp(-np.dot(delta,delta)/800)
                g.add_edge(i,index[b,a],weight,weight)
    g.maxflow()
    rear = np.zeros_like(mask)
    rear[y,x] = [g.get_segment(i) for i in ids]
    return mask&~rear,rear


def anchors(panels):
    old = panels['review']
    marks = old['missing']+old['weak']
    for r in panels['interfaces']:
        for obs in r['observations']:
            back = next(k for k in r['pair'] if k!=obs['front'])
            marks.append([obs['front'],back,*obs['xy']])
    return marks


def contacts(owners,prior,marks):
    rows = interfaces(owners,prior)
    review = review_contacts(rows,marks)
    edges = [dict(pair=r['pair'],front=r['front'],contact_box=o['box'])
             for r in rows if r['front'] for o in r['observations']]
    return rows,review,audit_graph(owners,edges)


def process(src,extra,dst,cache):
    doc = json.loads((src/'analysis.json').read_text())
    validate(src,doc)
    f = doc['fusion']
    if 'geometry' in doc or digest(extra/'observations.json')!=f['extra']:
        raise ValueError('Wrong source')
    obs = json.loads((extra/'observations.json').read_text())
    if digest(extra/'labels.png')!=obs['files']['labels.png']:
        raise ValueError('Changed labels')
    labels = np.asarray(Image.open(extra/'labels.png'))
    own = doc['ownership']
    panels,audit = own['panels'],own['audit']
    masks = {k:read(src/v['path']) for k,v in doc['masks'].items()}
    old = {k:masks['own_'+k] for k in own['palette']}
    shape = masks['own_domain'].shape
    with Image.open(src/'original.png') as im:
        lab = cv2.cvtColor(np.asarray(im.convert('RGB')),cv2.COLOR_RGB2LAB).astype('float32')
    alpha = np.asarray(Image.open(src/'fusion_alpha.png'))
    free = masks['own_pending'] & ~masks['unknown'] & ~masks['own_disputed'] & (alpha>=128)
    owners = propagate(old,free,labels,lab)
    seams = review_seams(src,cache)
    codes = np.asarray(Image.open(cache/(src.name+'.png')))
    for i,k in enumerate(seams['codes'][1:],1):
        owners[k] |= codes==i
    marks = anchors(panels)
    rows,review,graph = contacts(owners,audit['supported'],marks)
    pre_split = audit['order_after']['cyclic_pairs'] or graph['cyclic_pairs']
    if ['hem','leg'] in pre_split:
        front,back = [[o['xy'] for r in rows if r['pair']==['hem','leg']
                       for o in r['observations'] if o['front']==k] for k in ('hem','leg')]
        if not (front and back):
            raise ValueError('Lost direction anchor')
        if front and back:
            owners['hem'],owners['rear_hem'] = split_hem(owners['hem'],lab,front,back)
            own['palette']['rear_hem']='973faf'
            # Relabel by closest actual fragment, never by desired edge direction.
            coords = [np.column_stack(np.where(owners[k]))[:,::-1] for k in ('hem','rear_hem')]
            mapped = []
            for a,b,x,y in marks:
                if 'hem' in (a,b):
                    ds = [np.min(np.linalg.norm(c-[x,y],axis=1)) for c in coords]
                    if ds[1]<ds[0]:
                        a,b = ['rear_hem' if k=='hem' else k for k in (a,b)]
                mapped.append([a,b,x,y])
            rows,review,graph = contacts(owners,audit['supported'],mapped)
            if review['matched']<panels['review']['matched'] or graph['cyclic_pairs']:
                raise ValueError('Inconsistent split')
    count = sum(owners.values())
    pending = masks['own_domain'] & (count==0)
    added = masks['own_pending'] & ~pending
    if count.max()>1 or (added & masks['unknown']).any():
        raise ValueError('Invalid geometry')
    doc['geometry']=dict(source=digest(src/'analysis.json'),code=digest(Path(__file__)),
                         joint_code=digest(Path(__file__).with_name('joint_fit.py')),
                         seams=seams,pre_split=pre_split,hidden=hypotheses(doc,shape),
                         inherited=f['source'],original_parts=f['parts'])
    f.update(before=audit['after'],source=doc['geometry']['source'],prior_review=panels['review'],
             parts={k:dict(added=int((added&m).sum()),source='geometry' if (added&m).any() else 'fusion')
                    for k,m in owners.items()})
    panels.update(interfaces=rows,review=review)
    disputed = pending & masks['own_overlap']
    audit.update(after=stats(count,masks['own_domain']),foreground=stats(count,masks['foreground_with_weapon']),
                 contested_remaining=int(disputed.sum()),order_after=graph,contacts=adjacent(owners,graph))
    base = claims(doc,masks)
    for pair in audit['pairs']:
        a,b = pair['pair']
        pair['remaining']=int((base[a]&base[b]&pending).sum())
    dst.mkdir()
    for file in doc['files']:
        shutil.copyfile(src/file,dst/file)
    updates = {'own_'+k:m for k,m in owners.items() if k not in old or not np.array_equal(m,old[k])}
    updates.update(own_pending=pending,own_disputed=disputed,fusion_added=added)
    for k,m in updates.items():
        filename=k+'.png'
        Image.fromarray(m.astype('uint8')*255).save(dst/filename)
        doc['files'][filename]=digest(dst/filename)
        doc['masks'][k]=dict(path=filename,stage='ownership',area=int(m.sum()),enabled=True)
    validate(dst,doc)
    (dst/'analysis.json').write_text(json.dumps(doc,indent=2,allow_nan=False))
    print(src.name,int(added.sum()),int(disputed.sum()),review['matched'],pre_split,graph['cyclic_pairs'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('extra',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    sys.path[:0]=[str(Path('models',d).resolve()) for d in ('geometry-deps','vitpose-deps')]
    paths=sorted(args.source.glob('*/analysis.json'))
    if not paths:
        parser.error('Missing source')
    args.out.mkdir(parents=True)
    cache=args.out/'seams'
    cache.mkdir()
    for path in paths:
        n=path.parent.name
        process(path.parent,args.extra/n,args.out/n,cache)


if __name__=='__main__':
    main()
