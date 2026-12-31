from pathlib import Path
import numpy as np,cv2,sys,math,json
from PIL import Image,ImageFont,ImageDraw,ImageFilter
from asf_motion import build
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'processing'))
from preview_mesh import raster
from preview_autorig import rotation
out=Path(sys.argv[1])
base=root/'runs/wolf-lab/v1/A/frames_wave'
# Same 3-second timeline as the WOLF-01 Wave. Key numbers denote positions on the sheet.
seq=[0]*7+[1]*3+[2]*3+[3]*5+[4]*4+[5]*4+[4]*4+[3]*4+[4]*4+[5]*4+[4]*3+[3]*3+[2]*3+[1]*3+[0]*6
assert len(seq)==60
poses=build(root/'runs/asf-wolf/sheet.png',out,2,3,470,seq,50)
assert poses[0].size==(266,480)
# Hand-authored FK controls for this particular sheet only.
def weight(uv,p,r):
    t=np.clip(1-np.linalg.norm((uv-p)/r,axis=1),0,1)
    return t*t*(3-2*t)

def mesh(im,pivots):
    x,y=np.meshgrid(np.linspace(0,im.width,22),np.linspace(0,im.height,35))
    uv=np.stack((x.ravel(),y.ravel()),1)
    ids=np.arange(x.size).reshape(x.shape)[:-1,:-1].ravel()
    tri=np.vstack([ids[:,None]+[0,1,23],ids[:,None]+[0,23,22]])
    tex=np.asarray(im.convert("RGBa"),dtype='float32')/255
    return ('sprite',uv,tri,None,[tex],np.zeros(2,np.float32))

def draw_mesh(layer,dst):
    tri=layer[2]
    a,b,c=dst[tri].transpose(1,0,2)
    assert (((b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1]))>0).all()
    lo,parts=raster(layer,dst)
    return Image.fromarray(np.uint8(np.clip(parts[0]*255+.5,0,255)),'RGBa').convert('RGBA'),tuple(lo)

def apply(m,uv):
    return uv@m[:2,:2].T+m[:2,2]

def render(i):
    t=2*np.pi*i/60
    swing=np.sin(t)
    raised=13<=i<48
    idx=4 if raised else seq[i]
    body=poses[idx].copy()
    if raised:
        # Separate foreground arm from hair. The resting sprite restores hair underneath.
        poly=[(25,141),(49,132),(62,134),(67,142),(71,137),(78,137),(81,141),(81,167),(87,163),(93,163),(98,169),(95,173),(88,178),(81,190),(83,202),(89,214),(86,224),(76,232),(68,232),(61,225),(54,210),(48,207),(40,182),(27,160)]
        mask=Image.new('L',body.size)
        ImageDraw.Draw(mask).polygon(poly,255)
        arm=Image.new('RGBA',body.size)
        arm.paste(body,(0,0),mask)
        under=poses[0].copy()
        under.paste((0,0,0,0),(0,205,101,242))
        body.paste(under,(0,0),mask.filter(ImageFilter.MaxFilter(3)))
        # A round sleeve cap keeps the shared pivot covered throughout the wave.
        d=ImageDraw.Draw(body)
        d.ellipse((63,205,92,235),fill='#33303e',outline='#14121c',width=2)
        if i in [23,24,25,26]:
            blink=Image.new('L',body.size)
            ImageDraw.Draw(blink).polygon([(120,124),(215,124),(215,181),(146,181),(135,160),(123,139)],255)
            body.paste(poses[5],(0,0),blink)
    body.paste(poses[0].crop((0,384,266,480)),(0,384))
    # Torso and head share a parent. Two overlapping sections carry the tail.
    chest=rotation([153,281],1.25*swing)
    chest[1,2]-=2.5*swing
    head=chest@rotation([162,183],-2.3*np.sin(t-.25))
    tail=rotation([116,318],6*np.sin(t-.6))
    tip=tail@rotation([65,353],7*np.sin(t-1.3))
    layer=mesh(body,None)
    uv=layer[1]
    x,y=uv.T
    upper=np.clip((318-y)/70,0,1)[:,None]
    hair=np.clip((208-y)/58,0,1)[:,None]
    dst=uv+(apply(chest,uv)-uv)*upper+(apply(head,uv)-apply(chest,uv))*hair
    wt=(np.clip((118-x)/43,0,1)*np.clip((y-304)/24,0,1)*np.clip((409-y)/38,0,1))[:,None]
    dst+=wt*(apply(tail,uv)-uv+np.clip((70-x)/46,0,1)[:,None]*(apply(tip,uv)-apply(tail,uv)))
    for side in [97,213]:
        mov=head@rotation([side,58],(5 if side<130 else -4)*np.sin(2*t)**5)
        dst+=weight(uv,[side,22],[52,68])[:,None]*(apply(mov,uv)-apply(head,uv))
    f=Image.new('RGBA',(346,520))
    tex,lo=draw_mesh(layer,dst)
    f.alpha_composite(tex,(40+lo[0],20+lo[1]))
    if raised:
        phase=4*np.pi*(i-13)/34
        theta=12-25*np.cos(phase)
        elbow=chest@rotation([78,220],theta)
        wrist=elbow@rotation([66,201],-9*np.cos(phase-.3))
        layer=mesh(arm,None)
        uv=layer[1]
        dst=apply(elbow,uv)+(np.clip((212-uv[:,1])/22,0,1)*np.clip((100-abs(uv[:,0]-66))/60,0,1))[:,None]*(apply(wrist,uv)-apply(elbow,uv))
        tex,lo=draw_mesh(layer,dst)
        f.alpha_composite(tex,(40+lo[0],20+lo[1]))
    return f
font=ImageFont.truetype('segoeuib.ttf',18)
small=ImageFont.truetype('segoeui.ttf',16)
frames=[]
hybrid=[]
for i in range(60):
    a=Image.open(base/f'{i:03}.png').convert('RGBA').crop((104,28,634,825)).resize((346,520),Image.Resampling.LANCZOS)
    b=Image.new("RGBA",a.size)
    b.alpha_composite(poses[seq[i]],(40,20))
    c=render(i)
    card=Image.new("RGB",(1070,622),"#0b1220")
    d=ImageDraw.Draw(card)
    for j,(img,title) in enumerate(zip((a,b,c),("A    /    WOLF-01   ·   Rig v1","B    /    ASF   ·   6 poses","C    /    ASF + Rig   ·   Hybrid"))):
        x=8+j*354
        d.text((x+10,14),title,font=font,fill=("#ffbf82","#aacbff","#79eed0")[j])
        d.rectangle((x,52,x+345,571),fill="#243147")
        card.paste(img,(x,52),img)
    d.text((18,583),"RED SCARF     /     WAVE                                2.5D CHARACTER STUDIO",font=small,fill='#cad6e7')
    d.text((875,583),f'20 FPS     •     {i+1:02} / 60',font=small,fill='#79eed0')
    d.rectangle((8,615,8+(i+1)*1054//60,618),fill='#79eed0')
    if i in (0,13,18,24,30,40,47):card.save(out/f'check{i}.png')
    frames.append(card.quantize(256,method=Image.Quantize.FASTOCTREE))
    if i==24: c.save(out/"test.png")
    hybrid.append(card.crop((716,52,1062,572)))
for label,imgs in [('ABC',frames),('C',hybrid)]:
    imgs[0].save(out/(label+'.gif'),save_all=True,append_images=imgs[1:],duration=50,loop=0,optimize=False)
    print(label,Image.open(out/(label+'.gif')).n_frames)

