"""Independent, sparse review marks in sheet pixels. Not used during inference."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# left eye, right eye, left wrist, right wrist from the character's perspective
MARKS = {
    'front': (0,[(197,121),(166,121),(317,411),(43,410)]),
    'armor': (348,[(536,67),(508,67),(656,389),(385,389)]),
    'cape': (669,[(907,80),(875,88),(1010,400),(841,274)]),
    'spear': (1070,[(1309,88),(1291,79),(1348,402),(1135,251)]),
    'crossed': (1445,[(1627,103),(1600,94),None,None])
}
LINKS=[(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28),(27,31),(28,32)]

def iou(a,b):
    return round(float((a&b).sum()/(a|b).sum()),4)

def inspect(folder,offset,marks):
    doc=json.loads((folder/'analysis.json').read_text())
    source=Image.open(folder/'original.png').convert('RGB')
    def mask(file):
        return np.asarray(Image.open(folder/file))>0
    proxy=np.min(np.asarray(source),axis=2)<235
    sam=mask(doc['character']['mask'])
    mp=mask(doc['pose']['mask'])
    pose=source.copy()
    draw=ImageDraw.Draw(pose)
    pts=doc['pose']['keypoints']
    for a,b in LINKS:
        if pts[a]['xy'] and pts[b]['xy']:
            draw.line(pts[a]['xy']+pts[b]['xy'],'#16459a',6)
    for p in pts:
        if p['xy']:
            draw.circle(tuple(p['xy']),6,'#31eccb' if p['visibility']>.7 else '#ff8040','black',2)
    errors=[]
    for i,mark in zip([2,5,15,16],marks):
        if mark:
            xy=(mark[0]-offset,mark[1])
            draw.circle(xy,10,None,'#ef2960',3)
            errors.append(round(float(np.linalg.norm(np.subtract(xy,pts[i]['xy']))),1) if pts[i]['xy'] else None)
    comparison=np.full((*sam.shape,3),[24,33,50],np.uint8)
    comparison[sam & mp]=[198,212,223]
    comparison[sam & ~mp]=[42,222,186]
    comparison[~sam & mp]=[255,125,82]
    semantic=Image.blend(source,Image.new('RGB',source.size,'#101a2c'),.62)
    seen=set()
    for r in doc['regions']:
        if r['label'] in seen:
            continue
        seen.add(r['label'])
        col={'hair':'#20dfb2','face':'#ffce62','hand':'#fa7087','cape':'#aa83fa','sword spear':'#6ab8ff'}.get(r['label'])
        if col:
            semantic.paste(col,(0,0,*source.size),Image.fromarray(mask(r['mask']).astype('uint8')*175))
            if r['box']:
                ImageDraw.Draw(semantic).rectangle(r['box'],outline=col,width=2)
    depth=np.asarray(Image.open(folder/'depth.png'))
    view=Image.fromarray(cv2.applyColorMap((depth>>8).astype('uint8'),cv2.COLORMAP_MAGMA)[:,:,::-1])
    metrics=dict(sam=iou(proxy,sam),pose=iou(proxy,mp),point_errors=errors,
                 proposals=len(doc['regions']),overlaps=len(doc['occlusions']),
                 ordered=sum(e['front'] is not None for e in doc['occlusions']),
                 ms=doc['elapsed_ms'])
    return [source,Image.fromarray(comparison),semantic,pose,view],metrics

def build(root):
    page=Image.new('RGB',(1120,1810),'#101925')
    draw=ImageDraw.Draw(page)
    font=lambda size:ImageFont.truetype('arial.ttf',size) if Path('C:/Windows/Fonts/arial.ttf').exists() else ImageFont.load_default(size)
    draw.text((22,16),'Character analysis    /    0.5',font=font(30),fill='#50e5c6')
    draw.text((22,62),'Masks    Grey = both     Mint = SAM only     Coral = Pose only                  Landmarks    Red rings = review marks',font=font(17))
    for j,label in enumerate(['Source','Masks','Selected proposals','Landmarks','Relative depth']):
        draw.text((160+210*j,105),label,font=font(18),anchor='mt')
    table={}
    for i,(name,(offset,marks)) in enumerate(MARKS.items()):
        views,row=inspect(root/name,offset,marks)
        table[name]=row
        y=138+i*332
        draw.text((9,y+6),name.upper(),font=font(15),fill='#50e5c6')
        for j,im in enumerate(views):
            im.thumbnail((195,319),Image.Resampling.LANCZOS)
            page.paste(im,(162+j*210-im.width//2,y))
        draw.line((16,y+325,1104,y+325),'#314358')
    page.save(root/'review.png')
    (root/'metrics.json').write_text(json.dumps(table,indent=2))
    print(table)

if __name__=='__main__':
    build(Path(sys.argv[1]))
