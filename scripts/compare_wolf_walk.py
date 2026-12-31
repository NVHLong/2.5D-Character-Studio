"""Synchronize two CPU renders at 20 fps with shared framing."""
from PIL import Image, ImageFont, ImageDraw
from pathlib import Path
import numpy as np
import json

a = Path(__file__).resolve().parents[1]/'runs/wolf-lab/fix4/A'
old, new = a/'walk_before_ik', a/'frames_walk'
font = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',22)
out = a.parent/'comparison'
names = ('TRƯỚC   /   Walk','SAU   /   Walk + IK')
seq = [[Image.open(folder/f'{i:03}.png').convert('RGBA') for folder in (old,new)] for i in range(24)]
bb = np.array([im.getbbox() for pair in seq for im in pair])
x,y = bb[:,:2].min(0)-12
r,b = bb[:,2:].max(0)+12
for detail in (False,True):
    crop = (x if not detail else x+75,y if not detail else y+443,r,b)
    w = int(crop[2]-crop[0])
    h = int(crop[3]-crop[1])
    frames = []
    for pair in seq:
        frame = Image.new('RGB',(w*2+3,h+48),'#152337')
        draw = ImageDraw.Draw(frame)
        for j,im in enumerate(pair):
            left = j*(w+3)
            draw.text((left+w//2,23),names[j],anchor='mm',font=font,fill=['#ffd18a','#78efce'][j])
            draw.rectangle((left,48,left+w-1,h+47),fill='#adbfd1')
            fg = im.crop(crop)
            frame.paste(fg,(left,48),fg.getchannel('A'))
        frames.append(frame)
    file = out/('walk_ik_legs.gif' if detail else 'walk_ik_compare.gif')
    frames[0].save(file,save_all=True,append_images=frames[1:],duration=50,loop=0)
    with Image.open(file) as gif:
        assert gif.n_frames == 24 and gif.info['loop']==0
        for i in range(24):
            gif.seek(i)
            assert gif.info['duration']==50
    print(file,frame.size)
