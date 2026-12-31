"""Original layered fixture. Mask-guided split, authored hidden pixels and FK rig."""
from PIL import Image,ImageDraw,ImageFont
import numpy as np, cv2, math, json
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'runs/m2-preview/chibi-lantern'
out.mkdir(exist_ok=True,parents=True)
S=3
size=(460*S,450*S)
ink='#192039'
gold='#ffa742'
lit='#ffe6a1'
teal='#31868b'
dark='#244359'
mint='#81ffdc'
skin='#ffdbb9'
hair='#eb6349'
layers={}
rig={}

def part(name,parent,x,y):
    global d
    layers[name]=Image.new('RGBA',size)
    d=ImageDraw.Draw(layers[name])
    rig[name]=dict(parent=parent,pivot=[x,y])

def pts(p):return [(round(x*S),round(y*S)) for x,y in p]
def line(c,w,*p):d.line(pts(p),c,width=round(S*w),joint='curve')
def poly(c,*p,w=3):
    d.polygon(pts(p),c)
    if w:line(ink,w,*p,p[0])
def el(x,y,a,b,c,w=3):
    d.ellipse(pts([(x-a,y-b),(x+a,y+b)]),c,ink if w else None,round(w*S))

part('scarf','chest',169,212)
poly(gold,(181,211),(141,208),(109,227),(63,214),(36,230),(59,238),(43,251),(88,262),(137,246),(175,229))
poly('#dc583b',(46,249),(98,249),(146,224),(124,248),(87,260),w=0)
line(lit,4,(62,224),(105,237),(119,233))
line(ink,3,(74,220),(66,254))
part('coat_back','chest',197,246)
poly(dark,(158,241),(238,238),(304,341),(254,355),(161,353),(101,329))
line(gold,5,(109,327),(166,346),(254,348),(297,339))
for x in (167,222):
    part('boot_'+str(x),None,x,306)
    poly(ink,(x-16,292),(x+16,291),(x+14,375),(x-16,375))
    poly('#805052',(x-22,339),(x+21,338),(x+18,370),(x+27,382),(x+24,394),(x-26,394),(x-28,382),(x-19,370))
    line(ink,6,(x-25,389),(x+24,389))
    line(gold,5,(x-19,349),(x+18,346))
    line('#d38659',4,(x-17,377),(x-8,373),(x+14,374))
    el(x+9,350,6,6,lit,2)
part('chest',None,195,304)
poly(teal,(154,211),(231,211),(251,307),(225,327),(193,315),(165,326),(135,306))
poly(dark,(176,217),(209,223),(216,313),(191,319),(174,312))
line(lit,3,(192,221),(194,308))
poly('#7a4243',(141,277),(244,269),(246,286),(141,294))
poly(gold,(177,275),(207,273),(208,291),(179,292))
line(ink,4,(186,283),(200,282))
for sign in (-1,1):
    x=194+sign*41
    part('coat_'+str(sign),'chest',x,251)
    poly(teal,(x-14*sign,248),(x+10*sign,240),(x+50*sign,322),(x+17*sign,337),(x-12*sign,319))
    line(gold,5,(x+8*sign,252),(x+41*sign,319),(x+17*sign,329),(x-8*sign,315))
    line('#60bbb2',3,(x+4*sign,270),(x+20*sign,310))
    el(x+4*sign,291,6,6,lit,2)
part('sleeve_L','chest',153,232)
poly(teal,(142,216),(160,242),(142,289),(105,277),(113,239))
poly(dark,(104,266),(145,277),(137,298),(97,282))
line(gold,4,(105,273),(140,286))
el(115,296,17,17,'#77434a')
line('#d58c58',3,(106,296),(120,302))
part('sleeve_R','chest',232,232)
poly(teal,(223,229),(246,218),(267,244),(298,238),(306,274),(257,289),(232,276))
poly(dark,(280,236),(308,231),(317,276),(286,281))
line(gold,4,(289,237),(297,277))
part('weapon','sleeve_R',312,252)
poly('#8b4a46',(292,382),(337,98),(350,100),(305,385),(297,394))
line(gold,3,(300,371),(340,122))
for k in range(4):
    y=215+k*16;x=317-(y-215)*.16
    line(ink,7,(x-7,y),(x+11,y+3))
el(298,377,10,10,gold)
poly(dark,(300,77),(332,79),(323,110),(344,139),(374,122),(378,91),(404,101),(398,147),(351,177),(324,171),(292,129))
line(gold,5,(304,90),(300,127),(328,161),(352,168),(391,143),(397,110))
poly(mint,(350,54),(371,91),(346,125),(332,99))
line('#edfff4',5,(348,74),(343,95))
el(339,158,22,22,gold)
el(339,158,13,13,dark)
el(339,158,7,7,mint,0)
for x,y in [(311,119),(384,132),(327,190)]:
    el(x,y,5,5,lit,2)
part('glove','sleeve_R',312,252)
el(313,253,20,20,'#874845')
el(303,246,10,11,'#ba6954')
line(lit,3,(315,242),(327,246))
line(ink,2,(316,252),(330,255))
part('collar','chest',194,220)
poly(gold,(133,193),(252,194),(243,231),(197,253),(154,237))
poly('#d65237',(144,210),(198,225),(249,210),(235,235),(202,243),(166,229),w=0)
el(199,242,12,12,gold)
el(199,242,7,7,mint,2)
part('head','chest',195,216)
el(187,145,98,83,'#a63942')
el(193,152,85,68,skin)
el(116,173,14,14,'#f29b7c')
for x in (153,233):
    el(x,185,13,5,'#ffad8c',0)
line(ink,2,(190,194),(197,197),(203,193))
poly(hair,(107,183),(85,158),(100,153),(92,106),(127,72),(208,60),(273,97),(289,168),(271,155),(263,188),(246,135),(235,144),(215,115),(173,153),(180,126),(139,151),(125,185),(118,163))
line('#ffb362',5,(130,126),(155,101),(194,94))
line('#af3842',3,(204,104),(191,124),(177,136))
poly(teal,(91,131),(87,92),(111,49),(156,29),(222,35),(264,55),(281,100),(268,120),(213,97),(140,111),(104,143))
poly(dark,(92,107),(154,79),(223,70),(279,88),(283,106),(225,95),(156,102),(97,127))
line('#72d0bd',5,(108,81),(126,58),(158,46))
for x,y in [(159,85),(226,78)]:
    el(x,y,34,28,gold)
    el(x,y,27,22,dark)
    el(x,y,21,16,'#3ca2ab',0)
    line(mint,5,(x-14,y+3),(x-2,y-9))
    line(lit,3,(x-7,y+9),(x+6,y-5))
el(103,145,21,26,dark)
el(103,145,13,17,gold)
line(ink,4,(94,147),(112,142))
part('eyes','head',194,165)
for x in (159,231):
    el(x,166,12,17,ink,0)
    el(x,172,8,9,teal,0)
    el(x-3,159,4,5,'white',0)
    line(ink,4,(x-13,153),(x,149),(x+10,152))
part('blink','head',194,165)
for x in (159,231):line(ink,4,(x-11,168),(x,164),(x+11,168))

# Flatten, then separate visible pixels using the authored contours in z order.
flat=Image.new('RGBA',size)
owner=np.zeros(size[::-1],np.uint8)
for i,(n,im) in enumerate(layers.items(),1):
    if n=='blink':continue
    flat.alpha_composite(im)
    owner[np.asarray(im)[:,:,3]>0]=i
flat.save(out/'source.png')
rgb=np.asarray(flat)
assets={}
for i,(n,im) in enumerate(layers.items(),1):
    visible=np.where((owner==i)[:,:,None],rgb,0).astype('uint8')
    Image.fromarray(visible).save(out/(n+'.png'))
    arr=np.asarray(im)
    patch=np.where((owner!=i)[:,:,None],arr,0).astype('uint8')
    Image.fromarray(patch).save(out/(n+'_hidden.png'))
    merged=visible+patch
    assert np.array_equal(merged,arr)
    x,y,u,v=im.getbbox()
    assets[n]=(merged[y:v,x:u],x,y)
(out/'rig.json').write_text(json.dumps(rig,indent=2))

frames=[]
for k in range(48):
    t=2*math.pi*k/48
    s=math.sin(t)
    angles={'chest':1.6*s,'head':-3*math.sin(t-.5),'scarf':8*math.sin(t-1.3),
            'coat_back':2*math.sin(t-1),'coat_-1':4*math.sin(t-.8),'coat_1':-5*math.sin(t-.8),
            'sleeve_L':6*math.sin(t-.4),'sleeve_R':-6*s,'weapon':2*math.sin(t-.2)}
    transforms={}
    buf=np.full((450*S,460*S,3),(24,34,52),np.uint8)
    cv2.ellipse(buf,(195*S,396*S),(106*S,10*S),0,0,360,(12,21,37),-1)
    for n,b in rig.items():
        pivot=np.array(b['pivot'])*S
        mat=np.eye(3)
        mat[:2]=cv2.getRotationMatrix2D(tuple(map(float,pivot)),angles.get(n,0),1.)
        if n=='chest':mat[1,2]-=5*S*s
        mat=transforms.get(b['parent'],np.eye(3))@mat
        transforms[n]=mat
        if n in ('blink','eyes') and (n=='blink')!=(k in (31,32,33)):continue
        if n=='weapon':
            assert abs(np.linalg.det(mat[:2,:2])-1)<1e-8
            assert np.allclose(mat@[*pivot,1],transforms['sleeve_R']@[*pivot,1])
        src,x,y=assets[n]
        h,w=src.shape[:2]
        corners=np.array([[x,y,1],[x+w,y,1],[x,y+h,1],[x+w,y+h,1]])@mat.T
        lo=np.floor(corners.min(0)[:2]).astype(int)-1
        hi=np.ceil(corners.max(0)[:2]).astype(int)+1
        assert np.all(lo>=0) and np.all(hi<=size)
        m=mat[:2].copy()
        m[:,2]+=m[:,:2]@[x,y]-lo
        tile=cv2.warpAffine(src,m,tuple(hi-lo),flags=cv2.INTER_NEAREST)
        cv2.copyTo(tile[:,:,:3],tile[:,:,3],buf[lo[1]:hi[1],lo[0]:hi[0]])
    frames.append(Image.fromarray(cv2.resize(buf,(460,450),interpolation=cv2.INTER_AREA)))
frames[0].save(out/'idle.gif',save_all=True,append_images=frames[1:],loop=0,duration=80,disposal=2)
print(len(layers),Image.open(out/'idle.gif').n_frames)
