"""Experimental front chibi with a long staff on the viewer's right. No art inputs except source."""
from preview_autorig import load_image,rotation,require
from pathlib import Path
from PIL import Image
import cv2, numpy as np, json,sys

def split(a):
    h,w=a.shape[:2]
    fg=a[:,:,3]>128
    # Find the isolated lower shaft by its narrow horizontal cross sections.
    samples=[]
    for y in range(int(.71*h),int(.94*h)):
        spans=np.flatnonzero(np.diff(np.r_[0,fg[y],0])).reshape(-1,2)
        if len(spans)>1:
            l,r=spans[-1]
            if .018*h<r-l<.07*h and l>.65*w:samples.append((y,(l+r)/2))
    require(len(samples)>.06*h,"pose")
    slope,off=np.polyfit(*np.array(samples).T,1)
    require(abs(slope)<.5,"pose")
    yy,xx=np.indices(fg.shape)
    # Main upper silhouette gives the head axis. Dark line art separates color islands.
    n,ids,stats,centers=cv2.connectedComponentsWithStats(((a[:,:,:3].max(2)>85)&fg).astype('uint8'))
    face=1+np.argmax(stats[1:,4])
    cx=centers[face,0]
    neck=int(sum(stats[face,[1,3]]))
    require(.39*h<neck<.62*h and .2*w<cx<.65*w,"pose")
    seeds=np.zeros_like(ids)
    for i in range(1,n):
        x,y=centers[i]
        if stats[i,4]<h*h*.00015:continue
        u,v=(x-cx)/h,(y-neck)/h
        shaft=(x-slope*y-off)/h
        if abs(shaft)<.17 and v<-.085 or abs(shaft)<.035 and v>.145:k=8
        elif v<-.02:k=2
        elif v<.10 and u<-.235:k=3
        elif v>.35 and abs(u)<.16:k=11 if u<0 else 12
        elif v<.17 and abs(shaft)<.055 and v>.045:k=7
        elif u<-.19 and .18<v<.26:k=6
        elif v<.16 and abs(u)>.12:k=4 if u<0 else 5
        elif abs(u)<.135 and v<.085:k=14
        elif abs(u)<.09 and .14<v<.20:k=13
        elif abs(u)>.095 and v>.16:k=9 if u<0 else 10
        else:k=1
        seeds[ids==i]=k
    # Preserve the thin outline and all antialiased pixels by nearest connected fill.
    hit=seeds>0
    _,nearest=cv2.distanceTransformWithLabels((~hit).astype('uint8'),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    labels=seeds[hit][nearest-1]
    labels[(abs(xx-slope*yy-off)<.033*h)&((yy<neck+.04*h)|(yy>neck+.151*h))]=8
    lower=yy>neck+.18*h
    dist=xx-slope*yy-off
    labels[lower&(dist<-.022*h)&(labels==8)&(yy<.90*h)]=10
    labels[a[:,:,3]==0]=0
    require(all((labels==k).sum()>30 for k in range(1,15)),"pose")
    return labels,cx,neck,slope,off

def generate(path,out):
    out.mkdir(parents=True)
    (out/'frames').mkdir()
    (out/'layers').mkdir()
    im,bg=load_image(path)
    require(bg=='alpha','pose')
    a=np.asarray(im)
    labels,cx,neck,slope,off=split(a)
    w,h=im.size
    pad=round(h*.24)
    size=(w+2*pad,h+2*pad)
    centers=[None]+[np.array(np.where(labels==k)[::-1]).mean(1) for k in range(1,15)]
    grip=[slope*centers[7][1]+off,centers[7][1]]
    names='torso head scarf sleeve_L sleeve_R glove_L glove_R staff coat_L coat_R boot_L boot_R belt collar'.split()
    parents=[0,1,1,1,1,4,5,5,1,1,0,0,1,1]
    pivots=[[cx,neck+.27*h],[cx,neck],[cx-.16*h,neck+.03*h],
            [cx-.14*h,neck+.045*h],[cx+.14*h,neck+.045*h],centers[6],grip,grip,
            [cx-.12*h,neck+.12*h],[cx+.12*h,neck+.12*h],
            *[[p[0],neck+.33*h] for p in centers[11:13]],centers[13],centers[14]]
    bones=[]
    textures={}
    order=[3,11,12,1,9,10,13,4,5,8,6,7,14,2]
    for k,name in enumerate(names,1):
        mask=labels==k
        tex=np.where(mask[:,:,None],a,0)
        Image.fromarray(tex).save(out/'layers'/(name+'.png'))
        tip=centers[k] if k!=8 else [off+.19*h*slope,.19*h]
        bones.append(dict(name=name,parent=names[parents[k-1]-1] if parents[k-1] else None,
                          pixels=int(mask.sum()),pivot=list(pivots[k-1]),tip=list(tip),z=order.index(k)))
        x,y,u,v=cv2.boundingRect(mask.astype('uint8'))
        textures[k]=np.asarray(Image.fromarray(tex[y:y+v,x:x+u]).convert('RGBa')),x,y
    still=Image.new('RGBA',size)
    still.paste(im,(pad,pad))
    still.save(out/'rest.png')
    lines=[]
    for i in range(48):
        t=i*np.pi/24
        s=np.sin(t)
        lag=np.sin(t-.8)+np.sin(.8)
        angles=[1.3*s,-2.5*s,5*lag,3*s,-4*s,0,0,0,1.8*lag,-1.8*lag,0,0,0,0]
        mats=[np.eye(3)]
        segments=[]
        for b,parent,angle in zip(bones,parents,angles):
            mat=mats[parent]@rotation(b['pivot'],angle)
            if b['name']=='torso':mat[1,2]-=h*.008*s
            mats.append(mat)
            segments.append(np.concatenate([(mat@[*b[key],1])[:2]+pad for key in ('pivot','tip')]).tolist())
        assert np.allclose(mats[8],mats[7]) and np.allclose(mats[8][:2,:2].T@mats[8][:2,:2],np.eye(2))
        lines.append(segments)
        canvas=np.zeros((size[1],size[0],4),np.uint8)
        for k in order:
            src,x,y=textures[k]
            m=mats[k][:2].copy()
            m[:,2]+=m[:,:2]@[x,y]+pad
            tile=cv2.warpAffine(src,m,size)
            cv2.add(tile,cv2.multiply(canvas,np.repeat((255-tile[:,:,3:4]),4,2),scale=1/255),dst=canvas)
        # Bridge only narrow cracks inside the original silhouette.
        alpha=canvas[:,:,3]
        gaps=cv2.morphologyEx(alpha,cv2.MORPH_CLOSE,np.ones((9,9),'uint8'))
        holes=(gaps>192)&(alpha<128)&(np.asarray(still)[:,:,3]>192)
        if holes.any():
            canvas[holes,:3]=cv2.inpaint(canvas[:,:,:3],holes.astype('uint8'),3,cv2.INPAINT_TELEA)[holes]
            canvas[holes,3]=255
        frame=Image.fromarray(canvas,'RGBa').convert('RGBA') if i else still
        frame.save(out/'frames'/f'{i:02}.png',compress_level=1)
    (out/'rig.json').write_text(json.dumps(dict(profile='chibi_idle',frames=48,bones=bones,lines=lines,
        review=True,source_size=list(im.size),padding=pad,background=bg),indent=1))

if __name__=='__main__':
    path,out=map(Path,sys.argv[1:3])
    try:generate(path,out)
    except ValueError:
        (out/'error.txt').write_text('pose')
        sys.exit(1)
