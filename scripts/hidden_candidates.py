"""Replay DWPose and ViTPose on the existing synthetic occlusions only."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
from processing.cpu_extra import session, dwpose
from processing.unify import digest
from scripts.vitpose_model import ROOT, SHA


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new file')
    sys.path.insert(0,str(Path('models/vitpose-deps').resolve()))
    import torch
    from transformers import VitPoseForPoseEstimation, VitPoseImageProcessor
    if digest(ROOT/'model.safetensors')!=SHA:
        raise ValueError('Checkpoint mismatch')
    torch.set_num_threads(4)
    proc = VitPoseImageProcessor.from_pretrained(ROOT,local_files_only=True)
    vit = VitPoseForPoseEstimation.from_pretrained(ROOT,local_files_only=True,use_safetensors=True).eval()
    dw = session('dwpose')
    out = {}
    for tag in ['hidden','oval']:
        out[tag]={}
        for path in Path('runs',tag+'-base').glob('*/analysis.json'):
            n=path.parent.name
            base=json.loads(path.read_text())
            vis=json.loads(Path('runs',tag+'-6',n,'visibility.json').read_text())
            image=Path('runs',tag+'-input',n+'.png')
            if vis['analysis_sha256']!=digest(path) or base['image']['sha256']!=digest(image):
                raise ValueError('Occlusion mismatch')
            rgb=Image.open(image).convert('RGB')
            box=base['character']['box']
            x,y,u,v=box
            boxes=[[[x,y,u-x,v-y]]]
            with torch.inference_mode():
                res=vit(**proc(images=rgb,boxes=boxes,return_tensors='pt'),dataset_index=torch.tensor([0]))
                pose=proc.post_process_pose_estimation(res,boxes=boxes)[0][0]
            d=dwpose(dw,np.array(rgb),box)
            out[tag][n]={}
            for i in [9,10]:
                key=d[i]['id']
                out[tag][n][key]=dict(vitpose=pose['keypoints'][i].tolist(),dwpose=d[i]['xy'],
                    old=vis['joints'][key],elbow=base['pose']['keypoints'][i+4]['xy'])
    args.output.write_text(json.dumps(out,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
