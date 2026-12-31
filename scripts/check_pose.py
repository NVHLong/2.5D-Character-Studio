"""Run the optional local ViTPose+ checkpoint without modifying source bundles."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time

from scripts.vitpose_model import ROOT, SHA
from processing.unify import digest, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--inference-only',action='store_true')
    args = parser.parse_args()
    paths = sorted(args.source.glob('*/analysis.json'))
    if not paths or args.out.exists():
        parser.error('Need input bundles and a new output folder')
    sys.path.insert(0,str(Path('models/vitpose-deps').resolve()))
    import scipy
    import torch
    from PIL import Image
    from transformers import VitPoseForPoseEstimation, VitPoseImageProcessor
    if digest(ROOT/'model.safetensors')!=SHA:
        raise ValueError('Unexpected checkpoint')
    torch.set_num_threads(4)
    processor = VitPoseImageProcessor.from_pretrained(ROOT,local_files_only=True)
    model = VitPoseForPoseEstimation.from_pretrained(ROOT,local_files_only=True,use_safetensors=True).eval()
    args.out.mkdir(parents=True)
    errors = dict(raw=[],xy=[],vitpose=[])
    timings = []
    MARKS = {}
    if not args.inference_only:
        from scripts.evaluate import MARKS
    for path in paths:
        doc = json.loads(path.read_text(encoding='utf8'))
        validate(path.parent,doc)
        base = doc['baseline']
        with Image.open(path.parent/base['image']['original']) as im:
            image = Image.alpha_composite(Image.new('RGBA',im.size,'white'),im).convert('RGB')
        x,y,r,b = base['character']['box'] or [0,0,*image.size]
        boxes = [[[x,y,r-x,b-y]]]
        start = time.perf_counter()
        with torch.inference_mode():
            inputs = processor(images=image,boxes=boxes,return_tensors='pt')
            outputs = model(**inputs,dataset_index=torch.tensor([0]))
            pose = processor.post_process_pose_estimation(outputs,boxes=boxes)[0][0]
        timings.append(round((time.perf_counter()-start)*1000,1))
        points = {}
        for i,(xy,score) in enumerate(zip(pose['keypoints'].tolist(),pose['scores'].tolist(),strict=True)):
            k = model.config.id2label[i].lower().replace('l_','left_').replace('r_','right_')
            previous = doc['visibility']['joints'].get(k,{})
            points[k] = dict(candidate=xy,score=score,previous=previous.get('xy'))
        name = path.parent.name
        fixture = Path('fixtures')/(name+'.png')
        if name in MARKS and fixture.exists() and digest(fixture)==base['image']['sha256']:
            offset,marks = MARKS[name]
            for k,mark in zip(('left_wrist','right_wrist'),marks[2:]):
                if mark is None:
                    continue
                ref = [mark[0]-offset,mark[1]]
                old = doc['visibility']['joints'][k]
                for method in errors:
                    pt = points[k]['candidate'] if method=='vitpose' else old[method]
                    if pt is not None:
                        errors[method].append(math.dist(pt,ref))
        record = dict(source_sha256=digest(path),checkpoint=SHA,ms=timings[-1],points=points)
        (args.out/(name+'.json')).write_text(json.dumps(record,indent=2,allow_nan=False))
        print(name,timings[-1],len(points))
    report = dict(scipy=scipy.__version__,mean_ms=statistics.mean(timings),
                  wrist={k:dict(n=len(v),median_px=statistics.median(v),mean_px=statistics.mean(v))
                         for k,v in errors.items() if v})
    print(report)
    (args.out/'report.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
