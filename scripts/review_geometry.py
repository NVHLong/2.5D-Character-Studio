"""Isolated CPU experiment on unresolved two-label seams. No edits to bundles."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image

from processing.ownership import claims, digest, read, validate


def cut(lab,patch,a,b,sigma):
    import maxflow
    graph = maxflow.Graph[float]()
    ids = graph.add_nodes(int(patch.sum()))
    lookup = np.full(patch.shape,-1,int)
    lookup[patch] = ids
    support = [0,0]
    for y,x in zip(*np.where(patch)):
        i = lookup[y,x]
        for dy,dx in ((-1,0),(0,-1),(1,0),(0,1)):
            v,u = y+dy,x+dx
            if not (0<=v<len(patch) and 0<=u<patch.shape[1]):
                continue
            delta = lab[y,x]-lab[v,u]
            w = float(.001 + np.exp(-np.dot(delta,delta)/(2*sigma**2)))
            if patch[v,u]:
                if i<lookup[v,u]:
                    graph.add_edge(i,lookup[v,u],w,w)
            elif a[v,u]:
                graph.add_tedge(i,w,0)
                support[0]+=1
            elif b[v,u]:
                graph.add_tedge(i,0,w)
                support[1]+=1
    if not min(support):
        return None
    graph.maxflow()
    return np.array([graph.get_segment(i) for i in ids])


def review(folder,out):
    from skimage.measure import label, regionprops
    doc = json.loads((folder/'analysis.json').read_text())
    validate(folder,doc)
    masks = {k:read(folder/m['path']) for k,m in doc['masks'].items()}
    proposals = claims(doc,masks)
    disputed = masks['own_disputed']
    eligible = disputed & ~masks['unknown'] & (sum(proposals.values())==2)
    rgb = np.asarray(Image.open(folder/'original.png').convert('RGB'))
    lab = cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32')
    palette = list(doc['ownership']['palette'])
    result = np.zeros(disputed.shape,'uint8')
    rows = []
    for a,b in combinations(sorted(proposals),2):
        both = eligible & proposals[a] & proposals[b]
        if not both.any():
            continue
        groups = label(both,connectivity=1)
        for region in regionprops(groups):
            y,x,v,u = region.bbox
            area = np.s_[max(0,y-1):v+1,max(0,x-1):u+1]
            patch = groups[area]==region.label
            samples = [cut(lab[area],patch,masks['own_'+a][area],masks['own_'+b][area],s)
                       for s in (10,20,40)]
            selected = 0
            if samples[0] is not None:
                # Abstain on ties as well as sensitivity to the edge scale.
                reverse = cut(lab[area],patch,masks['own_'+b][area],masks['own_'+a][area],20)
                stable = (samples[0]==samples[1]) & (samples[1]==samples[2]) & (reverse!=samples[1])
                codes = np.array([palette.index(a)+1,palette.index(b)+1])
                result[area][patch] = np.where(stable,codes[samples[1]],0)
                selected = int(stable.sum())
            rows.append(dict(pair=[a,b],box=[x,y,u,v],pixels=int(region.area),selected=selected,
                             bilateral=samples[0] is not None))
    if ((result>0)&~eligible).any():
        raise ValueError('Proposal outside eligible area')
    Image.fromarray(result).save(out/(folder.name+'.png'))
    return dict(source=digest(folder/'analysis.json'),codes=['unresolved']+palette,
                disputed=int(disputed.sum()),selected=int((result>0).sum()),regions=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    sys.path[:0]=[str(Path('models',d).resolve()) for d in ('geometry-deps','vitpose-deps')]
    import maxflow
    import skimage
    files = sorted(args.source.glob('*/analysis.json'))
    if not files:
        parser.error('Missing input bundles')
    args.out.mkdir(parents=True)
    report = {}
    print(maxflow.__version__,skimage.__version__)
    for f in files:
        row = review(f.parent,args.out)
        report[f.parent.name]=row
        print(f.parent.name,len(row['regions']),row['selected'],row['disputed'])
    (args.out/'report.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
