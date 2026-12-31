"""Offline single-character analysis. Never writes inside the input file."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter
from PIL import Image
import transformers
from .adapters import Pose, Detector, Segmenter, Depth, PROMPT, torch, cv2, np
from scripts.models import REPOS, POSE

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def bbox(mask):
    x,y,w,h=cv2.boundingRect(mask.astype('uint8'))
    return [x,y,x+w,y+h] if w else None

def relations(regions,masks,depth):
    # Compare exclusive local depth samples around intersections. Retain ambiguity.
    edges=[]
    for i,a in enumerate(regions):
        for j in range(i):
            b=regions[j]
            if a['label']==b['label'] or 'person' in (a['label'],b['label']):
                continue
            common=masks[i]&masks[j]
            n=int(common.sum())
            if n<max(20,.025*min(a['area'],b['area'])):
                continue
            near=cv2.dilate(common.astype('uint8'),np.ones((21,21),'uint8')).astype(bool)
            da,db=[depth[near & m & ~common] for m in (masks[i],masks[j])]
            gap=float(np.median(da)-np.median(db))/65535 if min(da.size,db.size)>=30 else None
            front=None
            if gap is not None and abs(gap)>.055:
                front=(a if gap>0 else b)['id']
            edges.append(dict(pair=[a['id'],b['id']],overlap_px=n,front=front,
                              depth_delta=gap,status='hypothesis' if front else 'unknown'))
    return edges

def audit(regions,masks,silhouette):
    warnings=[]
    for i,(r,m) in enumerate(zip(regions,masks,strict=True)):
        def iou(other):
            return float((m&other).sum())/max(1,int((m|other).sum()))
        if iou(silhouette)>.9:
            warnings.append(f"{r['id']} {r['label']} matches almost the entire silhouette")
        if r['area'] and (m&~silhouette).sum()>.4*r['area']:
            warnings.append(f"{r['id']} {r['label']} extends outside the silhouette (>40%)")
        for j in range(i):
            if iou(masks[j])>.9:
                warnings.append(f"{r['id']} and {regions[j]['id']} nearly duplicate one another")
    return warnings

def analyze(src,out,models,provenance):
    with Image.open(src) as im:
        if im.format not in ('JPEG','PNG','WEBP') or getattr(im,'is_animated',False):
            raise ValueError('Expected a still PNG, JPEG or WebP')
        original=im.convert('RGBA')
    image=Image.alpha_composite(Image.new('RGBA',original.size,'white'),original).convert('RGB')
    folder=out/src.stem
    folder.mkdir(parents=True,exist_ok=False)
    raw='source'+src.suffix.lower()
    shutil.copyfile(src,folder/raw)
    original.save(folder/'original.png')
    elapsed={}
    def run(key,*args):
        start=perf_counter()
        value=models[key](image,*args)
        if key=='sam':
            value=list(value)
        elapsed[key]=round((perf_counter()-start)*1000)
        print(json.dumps(dict(image=src.name,stage=key,ms=elapsed[key])),flush=True)
        return value
    points,score,pose_mask=run('pose')
    detections=run('dino')
    primary=next((d for d in detections if d['label']=='person'),None)
    prompt=primary['box'] if primary else [0,0,*image.size]
    selected=[i for i,d in enumerate(detections) if d['label']!='person' and d['confidence']>=.3][:16]
    results=run('sam',[prompt]+[detections[i]['box'] for i in selected])
    depth=run('depth')
    Image.fromarray(depth).save(folder/'depth.png')
    def save(name,mask):
        Image.fromarray(mask.astype('uint8')*255).save(folder/name)
        return name
    silhouette,q=results[0]
    regions=[]
    masks=[]
    for i,(mask,quality) in zip(selected,results[1:],strict=True):
        region_id=f'r{i:02d}'
        regions.append(dict(id=region_id,detection=i,label=detections[i]['label'],
                            confidence=detections[i]['confidence'],predicted_iou=quality,
                            area=int(mask.sum()),box=bbox(mask),mask=save(region_id+'.png',mask)))
        masks.append(mask)
    warnings=audit(regions,masks,silhouette)
    if not primary:
        warnings.append('No exact person label. Full image prompted.')
    if score<.5:
        warnings.append('Pose rejected')
    if not silhouette.any():
        warnings.append('Empty silhouette')
    if any(not r['area'] for r in regions):
        warnings.append('Empty semantic proposal')
    doc=dict(version='0.5.0',image=dict(width=image.width,height=image.height,source=raw,
             sha256=digest(src),original='original.png'),models=provenance,elapsed_ms=elapsed,
             detections=detections,character=dict(box=bbox(silhouette),prompt=prompt,
             mask=save('silhouette.png',silhouette),predicted_iou=q),
             pose=dict(confidence=score,mask=save('pose.png',pose_mask),keypoints=points),
             regions=regions,depth=dict(path='depth.png',kind='relative_inverse_u16'),
             occlusions=relations(regions,masks,depth),warnings=warnings)
    (folder/'analysis.json').write_text(json.dumps(doc,indent=2,allow_nan=False),encoding='utf8')

@torch.inference_mode()
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('images',nargs='+',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    torch.set_num_threads(4)
    torch.manual_seed(0)
    cv2.setNumThreads(1)
    if digest(Path('models/pose.onnx'))!=POSE:
        raise ValueError('Unexpected pose model')
    info={k:dict(repo=r,revision=v,sha256=digest(Path('models')/k/'model.safetensors')) for k,(r,v) in REPOS.items()}
    info['pose']=dict(repo='opencv/pose_estimation_mediapipe',sha256=POSE,side_scale=1.12,threshold=.5)
    info['dino'].update(prompt=PROMPT,threshold=.23,text_threshold=.21)
    info['sam'].update(multimask=False,min_detection=.30,limit=16)
    info['runtime']=dict(device='cpu',threads=4,seed=0,torch=torch.__version__,opencv=cv2.__version__,transformers=transformers.__version__)
    models=dict(pose=Pose(),dino=Detector(),sam=Segmenter(),depth=Depth())
    for src in args.images:
        analyze(src,args.out,models,info)

if __name__=='__main__':
    main()
