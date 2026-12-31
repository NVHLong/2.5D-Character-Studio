from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont
import cv2, numpy as np
root=Path(__file__).resolve().parents[1]
out=root/"runs/asf-wolf/fix1-review"
out.mkdir(exist_ok=True)
cv2.setNumThreads(2)
report={}
for ver in ("v1","fix1"):
    for clip,count in (("wave",60),("idle",60),("combined",110)):
        stats=[]
        for i in range(count):
            p=root/f"runs/wolf-lab/{ver}/A/frames_{clip}/{i:03}.png"
            rgba=cv2.imread(str(p),-1)
            assert rgba.shape==(840,675,4)
            alpha=(rgba[:,:,3]>=128).astype(np.uint8)
            st=cv2.connectedComponentsWithStats(alpha,8)[2][1:]
            main=st[:,4].argmax()
            others=np.delete(st,main,axis=0)
            stats.append((int(others[:,4].sum()),i,others[others[:,4].argmax()].tolist() if len(others) else [],int(st[main,1]+st[main,3])))
        result=dict(worst=max(stats),frames_with_islands=sum(v[0]>0 for v in stats),foot_range=[min(v[3] for v in stats),max(v[3] for v in stats)])
        report[ver+clip]=result
        print(ver,clip,result,flush=True)
(out/'audit.json').write_text(json.dumps(report,indent=2))
font=ImageFont.truetype("segoeuib.ttf",20)
small=ImageFont.truetype("segoeui.ttf",16)
c=Image.open(root/'runs/asf-wolf/v3/C.gif')
assert c.n_frames==60
frames=[]
for i in range(60):
    c.seek(i)
    assert c.info['duration']==50
    f=Image.open(root/f'runs/wolf-lab/fix1/A/frames_wave/{i:03}.png').convert('RGBA')
    f=f.crop((104,28,634,825)).resize((346,520),Image.Resampling.LANCZOS)
    card=Image.new('RGB',(718,618),'#0d1625')
    d=ImageDraw.Draw(card)
    d.text((22,12),'WOLF-01   /   FIX1',font=font,fill='#ffca89')
    d.text((376,12),'C   /   ASF + Rig',font=font,fill='#76edd2')
    d.rectangle((9,49,354,568),fill=c.convert('RGB').getpixel((0,0)))
    card.paste(f,(9,49),f)
    card.paste(c.convert('RGB'),(363,49))
    d.text((22,579),'RED SCARF    /    WAVE',font=small,fill='#bed2ea')
    d.text((490,579),f'{i/20:.2f}s    ·    20 FPS    ·    {i+1:02}/60',font=small,fill='#bed2ea')
    d.rectangle((9,611,9+round(699*(i+1)/60),614),fill='#76edd2')
    if i in (15,25,35,55):card.save(out/f'wave{i}.png')
    frames.append(card.quantize(256,method=Image.Quantize.FASTOCTREE))
target=out/'FIX1-vs-C.gif'
frames[0].save(target,save_all=True,append_images=frames[1:],duration=50,loop=0,optimize=False)
g=Image.open(target)
assert g.n_frames==60
for i in range(60):
    g.seek(i)
    assert g.info['duration']==50
print(target.stat().st_size)
close=[]
for i in range(60):
    c.seek(i)
    f=Image.open(root/f'runs/wolf-lab/fix1/A/frames_wave/{i:03}.png').convert('RGBA')
    crop=f.crop((184,164,560,494)).resize((470,413),Image.Resampling.LANCZOS)
    card=Image.new('RGB',(964,470),'#0d1625')
    d=ImageDraw.Draw(card)
    d.rectangle((8,49,477,461),fill='#f4f4f4')
    card.paste(crop,(8,49),crop)
    card.paste(c.convert('RGB').crop((52,89,298,305)).resize((470,413),Image.Resampling.LANCZOS),(486,49))
    d.text((16,10),f'FIX1    /    Wave {i:03}',font=font,fill='#ffca89')
    d.text((495,10),'C    /    Hybrid',font=font,fill='#76edd2')
    if i==35:card.save(out/'detail035.png')
    close.append(card.quantize(256,method=Image.Quantize.FASTOCTREE))
close[0].save(out/'detail.gif',save_all=True,append_images=close[1:],duration=50,loop=0,optimize=False)
assert Image.open(out/'detail.gif').n_frames==60
