"""CPU inference. Every adapter returns estimates in the input canvas frame."""
import cv2
import numpy as np
import torch
from transformers import (AutoProcessor, AutoModelForZeroShotObjectDetection,
                          Sam2Processor, Sam2Model, AutoImageProcessor, AutoModelForDepthEstimation)

PROMPT = "person. face. hair. arm. hand. leg. boot. cape. sword. spear. bag. armor. belt."
NAMES = "nose left_eye_inner left_eye left_eye_outer right_eye_inner right_eye right_eye_outer left_ear right_ear mouth_left mouth_right".split()
NAMES += [side+"_"+part for part in "shoulder elbow wrist pinky index thumb hip knee ankle heel foot_index".split() for side in ('left','right')]

class Pose:
    def __init__(self):
        self.net = cv2.dnn.readNet("models/pose.onnx")

    def __call__(self, image):
        w,h = image.size
        side = round(max(w,h)*1.12)
        x0,y0 = (side-w)//2,(side-h)//2
        square = np.full((side,side,3),255,np.uint8)
        square[y0:y0+h,x0:x0+w] = image
        self.net.setInput(cv2.resize(square,(256,256),interpolation=cv2.INTER_AREA)[None].astype('float32')/255)
        data,score,logits,_,_ = self.net.forward(self.net.getUnconnectedOutLayersNames())
        points=[]
        for name,(x,y,z,v,p) in zip(NAMES,data.reshape(-1,5)):
            x,y=float(x)*side/256-x0,float(y)*side/256-y0
            visibility,presence=(1/(1+np.exp(-np.clip([v,p],-60,60)))).tolist()
            usable = score.item()>=.5 and presence>=.5 and 0<=x<w and 0<=y<h
            points.append(dict(id=name,xy=[x,y] if usable else None,
                               uv=[x/w,y/h] if usable else None,visibility=visibility,
                               confidence=presence,status='estimated' if usable else 'missing'))
        mask=cv2.resize(logits.squeeze(),(side,side))[y0:y0+h,x0:x0+w]>0
        return points,score.item(),mask

class Detector:
    def __init__(self):
        self.proc=AutoProcessor.from_pretrained('models/dino',local_files_only=True)
        self.net=AutoModelForZeroShotObjectDetection.from_pretrained('models/dino',local_files_only=True).eval()

    def __call__(self,image):
        w,h=image.size
        inputs=self.proc(images=image,text=PROMPT,return_tensors='pt')
        result=self.proc.post_process_grounded_object_detection(
            self.net(**inputs),inputs.input_ids,threshold=.23,text_threshold=.21,target_sizes=[(h,w)])[0]
        boxes=[]
        for label,box,score in zip(result['text_labels'],result['boxes'].tolist(),result['scores'].tolist()):
            x,y,r,b=np.clip(box,0,[w,h,w,h]).tolist()
            if label and r>x and b>y:
                boxes.append(dict(label=label,box=[x,y,r,b],confidence=score))
        return sorted(boxes,key=lambda a:-a['confidence'])

class Segmenter:
    def __init__(self):
        self.proc=Sam2Processor.from_pretrained('models/sam',local_files_only=True)
        self.net=Sam2Model.from_pretrained('models/sam',local_files_only=True).eval()

    def __call__(self,image,boxes,points=None,labels=None):
        prompts = {} if points is None else dict(input_points=[points], input_labels=[labels])
        batch=self.proc(images=image,input_boxes=[boxes],return_tensors='pt',**prompts)
        out=self.net(**{k:v for k,v in batch.items() if k.startswith('input_') or k=='pixel_values'},
                     multimask_output=False)
        for low,quality in zip(out.pred_masks[0],out.iou_scores[0]):
            mask=torch.nn.functional.interpolate(low[None],size=image.size[::-1],mode='bilinear',align_corners=False)
            yield mask[0,0].numpy()>0,quality.item()

class Depth:
    def __init__(self):
        self.proc=AutoImageProcessor.from_pretrained('models/depth',use_fast=False,local_files_only=True)
        self.net=AutoModelForDepthEstimation.from_pretrained('models/depth',local_files_only=True).eval()

    def __call__(self,image):
        raw=self.net(**self.proc(images=image,return_tensors='pt')).predicted_depth[0].numpy()
        resized=cv2.resize(raw,image.size,interpolation=cv2.INTER_CUBIC)
        return cv2.normalize(resized,None,0,65535,cv2.NORM_MINMAX,dtype=cv2.CV_16U)
