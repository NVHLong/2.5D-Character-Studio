"""Compare the temporary decomposition against the saved geometry baseline."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from processing.ownership import read,digest,CHILDREN
from processing.panels import COLORS
from scripts.evaluate_details import draw_mask
from scripts.detail_marks import CLOAK
from scripts.arm_marks import ARMS
from scripts.panel_marks import SURFACES


def verify(folder,src,d):
    rgba=np.array(Image.open(src/'original.png').convert('RGBA'))
    rgba[:,:,3]=np.array(Image.open(src/'fusion_alpha.png'))
    rgba[rgba[:,:,3]==0]=0
    coverage=np.zeros(rgba.shape[:2],bool)
    joined=Image.new('RGBA',rgba.shape[1::-1])
    for k,m in reversed(list(d['layers'].items())):
        file=folder/'layers'/(k+'.png')
        if digest(file)!=m['sha256']:
            raise ValueError('Wrong layer')
        with Image.open(file) as im:
            active=np.array(im)[:,:,3]>0
            if (coverage&active).any() or active.sum()!=m['pixels']:
                raise ValueError('Layer duplication')
            coverage|=active
            joined=Image.alpha_composite(joined,im)
    if not np.array_equal(np.asarray(joined),np.asarray(Image.open(folder/'parts_only.png'))):
        raise ValueError('Layer order changed pixels')
    with Image.open(folder/'residual.png') as im:
        if not np.array_equal(np.asarray(Image.alpha_composite(joined,im)),rgba):
            raise ValueError('Reassembly mismatch')
    return int(((rgba[:,:,3]>=128)&~coverage).sum())


def score_contacts(src,doc,new,d,labels):
    from processing.trial import auto_order,assess
    base=doc['baseline']
    depth=np.asarray(Image.open(src/base['depth']['path'])).astype('float32')/65535
    rows=auto_order(new,depth,[q['xy'] for q in base['pose']['keypoints']])
    for r,saved in zip(rows,d['order'],strict=True):
        if any(r[k]!=saved[k] for k in ('pair','contact_box','predicted','length')):
            raise ValueError('Changed prediction')
    marks=labels[digest(src/'original.png')]
    return assess(rows,dict(review=dict(missing=marks,weak=[]),interfaces=[]))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    evaluate(args.source,args.out,args.out)


def evaluate(source,trial,report,labels=None):
    page=Image.new('RGB',(1260,1970),'#132133')
    draw=ImageDraw.Draw(page)
    font=ImageFont.load_default(19)
    for i,label in enumerate(['Original','Added in pink','Named parts only','Residual','Reassembled']):
        draw.text((180+235*i,14),label,font=font,anchor='mt')
    cases={}
    totals={}
    for j,(name,groups) in enumerate(SURFACES.items()):
        src=source/name
        out=trial/name
        d=json.loads((out/'trial.json').read_text())
        doc=json.loads((src/'analysis.json').read_text())
        if d['source']!=digest(src/'analysis.json') or digest(Path('fixtures')/(name+'.png'))!=doc['baseline']['image']['sha256']:
            raise ValueError('Wrong fixture')
        missing=verify(out,src,d)
        old={k:read(src/('own_'+k+'.png')) for k in doc['ownership']['palette']}
        new={k:read(out/('own_'+k+'.png')) for k in d['owners']}
        pending=read(out/'pending.png')
        retained=dict(new)
        if 'rear_hem' in new and 'rear_hem' not in old:
            retained['hem']=new['hem']|new['rear_hem']
        if (not np.array_equal(sum(new.values())+pending,read(src/'own_domain.png'))
                or any((v&~retained[k]).any() for k,v in old.items())):
            raise ValueError('Ownership regression')
        shape=pending.shape
        ref={'surface':sum(draw_mask(shape,g) for g in groups.values())>0,'arm':draw_mask(shape,ARMS[name])}
        if name in CLOAK:
            ref['cloak']=draw_mask(shape,CLOAK[name])
        tests={}
        for k,target in ref.items():
            keys={'surface':list(COLORS)+['rear_hem'],'arm':['arm',*CHILDREN],'cloak':['cloak']}[k]
            roi=np.ones(shape,bool)
            if k=='surface' and 'hem' not in groups:
                roi[321:]=False
            tests[k]=[]
            for group in (old,new):
                m=sum(group.get(part,False) for part in keys)>0
                tests[k].append(float((m&target&roi).sum()/(roi&(m|target)).sum()))
        check=d['review'] if labels is None else score_contacts(src,doc,new,d,labels)
        row=dict(before=d['before'],pending=d['pending'],layers=len(d['layers']),opaque_missing=missing,
                 residual=d['missing'],visible=d['visible'],outer_added=d['outer_added'],
                 **{k:check[k] for k in ['matched','correct','answered','automatic','substantial']})
        for key,val in row.items():
            totals[key]=totals.get(key,0)+val
        cases[name]=dict(**row,iou=tests,cycles=d['graph']['cyclic_pairs'])
        print(name,row,tests)
        rgb=Image.open(src/'original.png').convert('RGB')
        added=rgb.copy()
        added.paste('#ff0066',(0,0,*rgb.size),Image.open(out/'added.png'))
        views=[rgb,added]+[Image.open(out/(s+'.png')) for s in ('parts_only','residual','reassembled')]
        y=65+j*378
        draw.text((6,y),name,font=font)
        for i,v in enumerate(views):
            v.thumbnail((221,365),Image.Resampling.LANCZOS)
            page.paste(v,(180+235*i-v.width//2,y),v if v.mode=='RGBA' else None)
    for key in ('surface','arm','cloak'):
        totals[key]=np.mean([c['iou'][key] for c in cases.values() if key in c['iou']],axis=0).tolist()
    print(totals)
    page.save(report/'comparison.png')
    (report/'report.json').write_text(json.dumps(dict(summary=totals,cases=cases),indent=2))


if __name__=='__main__':
    main()
