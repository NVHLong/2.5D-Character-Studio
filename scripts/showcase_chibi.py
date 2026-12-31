"""Post-processing only. The authored Idle GIF is opened after the Studio run."""
from pathlib import Path
from PIL import Image,ImageFont,ImageDraw
import json,numpy as np,sys,shutil
base=Path(__file__).resolve().parents[1]
job=Path(sys.argv[1])
out=base/'docs/showcase/chibi'
out.mkdir(parents=True,exist_ok=True)
data=json.loads((job/'rig.json').read_text())
assert data['profile']=='chibi_idle'
pad=data['padding']
rest=np.array(Image.open(job/'rest.png'))[pad:-pad,pad:-pad]
layers=[np.array(Image.open(job/'layers'/(b['name']+'.png'))) for b in data['bones']]
assert np.array_equal(np.sum(layers,axis=0)[rest[:,:,3]>0],rest[rest[:,:,3]>0])
assert np.max(sum((a[:,:,3]>0).astype(int) for a in layers))==1
src=base/'runs/m2-preview/chibi-auto/input.png'
shutil.copyfile(src,out/'input.png')
original=Image.open(base/'runs/m2-preview/chibi-lantern/idle.gif')
font=ImageFont.truetype('segoeuib.ttf',18)
bg='#182234'
def panel(img):
    result=Image.new('RGB',(460,450),bg)
    result.paste(img,(0,0),img)
    return result
auto=[]
duo=[]
for i in range(48):
    f=Image.open(job/'frames'/f'{i:02}.png')
    x=pad-round(36*600/368)
    y=pad-round(28*600/368)
    frame=panel(f.crop((x,y,x+750,y+734)).resize((460,450),Image.Resampling.LANCZOS))
    auto.append(frame)
    original.seek(i)
    card=Image.new('RGB',(924,500),'#101625')
    card.paste(original.convert('RGB'),(0,50))
    card.paste(frame,(464,50))
    draw=ImageDraw.Draw(card)
    draw.text((22,13),'01    /    Dựng lớp và xương thủ công',font=font,fill='#ffbf78')
    draw.text((486,13),'02    /    Studio tự tách từ một PNG',font=font,fill='#7bf4d1')
    duo.append(card)
for name,frames in [('idle',auto),('comparison',duo)]:
    path=out/(name+'.gif')
    frames[0].save(path,save_all=True,append_images=frames[1:],duration=80,loop=0)
    assert Image.open(path).n_frames==48
    print(name,path.stat().st_size)
duo[12].save(out/'preview.png')
shutil.copyfile(job/'rig.json',out/'rig.json')

