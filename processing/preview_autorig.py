"""Portable CPU auto-rig for one upright humanoid. See processing.adapters.Pose.
No network, downloads, user plugins or saved input paths.
"""
import sys
import json
import math
import hashlib
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageFilter, ImageOps

MODEL_SHA = "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f"
MAX_PIXELS = 16777216


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load_image(path):
    require(path.stat().st_size <= 20_000_000, "size")
    with Image.open(path, formats=("PNG", "JPEG", "WEBP")) as raw:
        w, h = raw.size
        require(w*h <= MAX_PIXELS and max(w,h) <= 8192 and min(w,h) >= 64, "size")
        require(not getattr(raw, "is_animated", False), "animated")
        im = ImageOps.exif_transpose(raw).convert("RGBA")
    im.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    # Strip metadata including camera and location information.
    im.info.clear()
    a = np.array(im)
    alpha = a[:,:,3]
    transparent = np.mean(alpha < 16) > .01
    border = np.concatenate([a[0],a[-1],a[:,0],a[:,-1]])[:,:3].astype(float)
    base = np.median(border, axis=0)
    plain = np.mean(np.max(np.abs(border-base), axis=1)<25) >= .85
    if transparent:
        fg = alpha > 32
    elif plain:
        dist = np.max(np.abs(a[:,:,:3].astype(np.float32)-base), axis=2)
        fg = dist>28
        # Retain light details enclosed by the silhouette. Flood only the outer background.
        from PIL import ImageDraw
        seed = ImageOps.expand(Image.fromarray(fg.astype(np.uint8)*255),1)
        ImageDraw.floodfill(seed,(0,0),128)
        outside = np.asarray(seed)[1:-1,1:-1]==128
        alpha[outside] = np.clip((dist[outside]-10)*14,0,255)
        # Enclosed pockets of a near-white studio background around bent arms.
        if base.min()>235:
            neutral=(dist<17)&(a[:,:,:3].min(2)>234)
            core=np.asarray(Image.fromarray(neutral.astype('uint8')*255).filter(ImageFilter.MinFilter(7)))
            pocket=np.asarray(Image.fromarray(core).filter(ImageFilter.MaxFilter(9)))>0
            alpha[neutral & pocket]=0
        fg = alpha > 32
    else:
        fg = alpha > 32
    # Ignore tiny isolated noise when sizing the pose crop.
    mask = Image.fromarray(fg.astype(np.uint8)*255).filter(ImageFilter.MedianFilter(5))
    box = mask.getbbox()
    require(box is not None and fg.sum()>=1500, "empty")
    im = Image.fromarray(a).crop(box)
    require(im.height>=128 and im.width>=40, "size")
    im.thumbnail((600, 720), Image.Resampling.LANCZOS)
    return im, "alpha" if transparent else ("flat" if plain else "model")


def dwpose(im,model):
    require(hashlib.sha256(model.read_bytes()).hexdigest()=="724f4ff2439ed61afb86fb8a1951ec39c6220682803b4a8bd4f598cd913b1843","model")
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=4
    net=ort.InferenceSession(str(model),sess_options=opts,providers=["CPUExecutionProvider"])
    w,h=im.size
    scale=min(288/w,384/h)/1.25
    dx,dy=144-w*scale/2,192-h*scale/2
    white=Image.new("RGB",(w,h),"white")
    white.paste(im,(0,0),im.getchannel('A'))
    crop=white.transform((288,384),Image.Transform.AFFINE,
                         (1/scale,0,-dx/scale,0,1/scale,-dy/scale),Image.Resampling.BILINEAR)
    data=(np.asarray(crop,dtype=np.float32)/255-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    x,y=net.run(None,{"input":np.ascontiguousarray(data.transpose(2,0,1)[None])})
    points=np.stack([x.argmax(-1),y.argmax(-1)],axis=-1)[0]/2
    return (points-[dx,dy])/scale,np.minimum(x.max(-1),y.max(-1))[0]

def pose(im, model):
    require(hashlib.sha256(model.read_bytes()).hexdigest()==MODEL_SHA, "model")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    ort.disable_telemetry_events()
    net = ort.InferenceSession(str(model), sess_options=opts, providers=["CPUExecutionProvider"])
    w,h = im.size
    side = round(max(w,h)*1.12)
    x,y = (side-w)//2,(side-h)//2
    canvas = Image.new("RGB",(side,side),"white")
    canvas.paste(im,(x,y),im.getchannel("A"))
    small = canvas.resize((256,256), Image.Resampling.BILINEAR)
    raw,score,logits = net.run(["Identity","Identity_1","Identity_2"],
                               {"input_1":np.asarray(small,dtype=np.float32)[None]/255})
    # MediaPipe supplies the foreground estimate, DWPose locates the limbs.
    dw, scores = dwpose(im, model.parent/"cpu-extra/dwpose/model.onnx")
    require(np.isfinite(dw).all() and np.isfinite(scores).all() and scores[5:17].mean()>.36,"pose")
    joints = np.zeros((33,2))
    joints[0]=dw[0]
    joints[11:17]=dw[5:11]
    joints[23:29]=dw[11:17]
    for i in range(2):
        joints[31+i]=dw[17+i*3]
        base=91+21*i
        wrist=dw[9+i]
        fingers=dw[base+9]
        delta=fingers-wrist
        if scores[base+9]<.28 or not .018*h<np.linalg.norm(delta)<.095*h:
            delta=(wrist-dw[7+i])*.45
        joints[[17+i,19+i,21+i]]=wrist+delta
    # Torso and knees must be ordered. Reject cropped portraits rather than
    # manufacturing a lower skeleton from fixed percentages.
    neck = joints[11:13].mean(0)
    hips = joints[23:25].mean(0)
    knees = joints[25:27].mean(0)
    ankles = joints[27:29].mean(0)
    require(neck[1]<hips[1]<knees[1]<ankles[1] and ankles[1]-neck[1]>.47*h
            and ankles[1]<1.03*h and neck[1]>.04*h, "full_body")
    matte = Image.fromarray(logits.squeeze()).resize((side,side),Image.Resampling.BILINEAR)
    matte = np.asarray(matte.crop((x,y,x+w,y+h)))
    return joints.clip([0,0],[w-1,h-1]), float(scores[5:17].mean()), matte


def parts(j):
    neck = j[11:13].mean(0)
    hips = j[23:25].mean(0)
    chin = neck*.76 + j[0]*.24
    bones = []
    def add(name, parent, p, q, radius, z):
        bones.append(dict(name=name, parent=parent, pivot=p.tolist(), tip=q.tolist(),
                          radius=radius, z=z))
    add("torso",None,hips,neck,.31,2)
    add("head","torso",chin,j[0],.32,3)
    for i, side in enumerate(("left_", "right_")):
        shoulder, elbow, wrist, hip, knee, ankle = j[[11+i,13+i,15+i,23+i,25+i,27+i]]
        fingers = j[[17+i,19+i,21+i]].mean(0)
        add(side+"upper_arm","torso",shoulder,elbow,.123,4)
        add(side+"forearm",side+"upper_arm",elbow,wrist,.106,5)
        add(side+"hand",side+"forearm",wrist,fingers,.118,6)
        add(side+"thigh",None,hip,knee,.19,0)
        add(side+"shin",side+"thigh",knee,ankle,.156,1)
        add(side+"foot",side+"shin",ankle,j[31+i],.155,2)
    return bones


def ownership(im, bones):
    # Weighted distance to limb segments in the inferred body coordinate system.
    a = np.array(im)
    y,x = np.where(a[:,:,3]>0)
    xy = np.column_stack((x,y)).astype(np.float32)
    root,neck = np.array(bones[0]["pivot"]),np.array(bones[0]["tip"])
    length = np.linalg.norm(root-neck)
    owner = np.zeros(len(x),np.int16)
    best = np.full(len(x),np.inf)
    for idx,bone in enumerate(bones):
        start = np.array(bone["pivot"])
        v = np.array(bone["tip"])-start
        t = ((xy-start)*v).sum(1)/max(1.,v@v)
        nearest = start+np.clip(t,0,1)[:,None]*v
        d = np.linalg.norm(xy-nearest,axis=1)
        name = bone["name"]
        # Discourage the larger torso from stealing elbows and the pelvis
        # from stealing the entire upper thigh.
        cost = d-.66*length*bone["radius"]*np.clip(1.3-abs(t-.5),.2,1)
        if name=="head":
            cost[xy[:,1]<start[1]-.04*length]-=length*.25
            cost[xy[:,1]>start[1]]+=length*.2
        elif name=="torso":
            cost[xy[:,1]>root[1]+length*.08]+=length*.18
        elif name.endswith(("foot","hand")):
            cost[t>0]-=.025*length
        use = cost<best
        best[use],owner[use] = cost[use],idx
    # Remove isolated labels, maintaining exclusive coverage including AA.
    labels = np.zeros(a.shape[:2],np.uint8)
    labels[y,x]=owner+1
    smooth=np.asarray(Image.fromarray(labels).filter(ImageFilter.ModeFilter(5)))
    change=(labels!=0)&(smooth!=0)
    labels[change]=smooth[change]
    return reconnect(labels)


def reconnect(labels):
    """Remove detached chips from neighboring body parts with scanline union-find."""
    parent=[]
    spans=[]
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    prev=[]
    for y,line in enumerate(labels):
        changes=np.flatnonzero(np.diff(np.r_[0,line,0]))
        current=[]
        for l,r in zip(changes,changes[1:]):
            if not line[l]:
                continue
            i=len(parent)
            parent.append(i)
            for a,b,j in prev:
                if l<=b and a<=r and line[l]==labels[y-1,a]:
                    parent[root(j)]=i
            current.append((l,r,i))
            spans.append((y,l,r,i))
        prev=current
    areas={}
    for y,l,r,i in spans:
        key=(labels[y,l],root(i))
        areas[key]=areas.get(key,0)+r-l
    large={v:max((n,i) for (k,i),n in areas.items() if k==v)[1] for v in np.unique(labels) if v}
    pruned=labels.copy()
    for y,l,r,i in spans:
        if root(i)!=large[labels[y,l]]:
            pruned[y,l:r]=0
    for _ in range(40):
        unknown=(labels>0)&(pruned==0)
        if not unknown.any():
            break
        ext=np.asarray(Image.fromarray(pruned).filter(ImageFilter.MaxFilter(3)))
        give=unknown&(ext>0)
        if not give.any():
            break
        pruned[give]=ext[give]
    return np.where(pruned>0,pruned,labels)


def rotation(p, degrees):
    angle=math.radians(degrees)
    c,s=math.cos(angle),math.sin(angle)
    x,y=p
    return np.array([[c,-s,x-c*x+s*y],[s,c,y-s*x-c*y],[0.,0.,1.]])


def drive(bones, step, strength=1.):
    # Four separate loops, each beginning at bind pose.
    phase = 2*math.pi*(step%12)/12
    swing = math.sin(phase)
    ease = .5-.5*math.cos(phase)
    clip = step//12
    if clip==0:
        angles={"torso":1.8*swing,"head":-3*swing,"left_upper_arm":-4*ease,
                "right_upper_arm":4*ease}
    elif clip in (1,2):
        side,sign=("left_",-1) if clip==1 else ("right_",1)
        angles={side+"upper_arm":sign*13*ease,side+"forearm":sign*15*ease,
                side+"hand":sign*8*swing,"head":-sign*2*ease}
    else:
        angles={"left_thigh":-5*ease,"left_shin":9*ease,"left_foot":-4*ease,
                "right_thigh":5*ease,"right_shin":-9*ease,"right_foot":4*ease}
    transforms={}
    for b in bones:
        parent=transforms.get(b["parent"],np.eye(3))
        transforms[b["name"]]=parent@rotation(b["pivot"],angles.get(b["name"],0)*strength)
    return transforms


def animation(im,bones,labels,out,strength,flat):
    import preview_mesh as mesh
    (out/"patches").mkdir()
    w,h = im.size
    pad = round(.24*h)
    size = (w+2*pad,h+2*pad)
    a = np.array(im)
    require(np.array_equal(labels>0,a[:,:,3]>0),"coverage")
    layers = [mesh.prepare(a,labels,bones,i,out,flat) for i in range(len(bones))]
    layers = [layers[i] for i in sorted(range(len(bones)),key=lambda i:bones[i]["z"]) if layers[i]]
    still = Image.new("RGBA",size)
    still.paste(im,(pad,pad))
    still.save(out/"rest.png")
    skeleton,metrics,cache = [],[],{}
    for step in range(48):
        transform = drive(bones,step,strength)
        lines = []
        for layer in layers:
            b = next(b for b in bones if b["name"]==layer[0])
            line = [(transform[b["name"]]@[*b[k],1])[:2]+pad for k in ("pivot","tip")]
            lines.append([*line[0],*line[1]])
        if step%12==0:
            frame,visible,damped = still,0,{}
        else:
            frame,visible,damped = mesh.compose(layers,transform,size,pad,cache)
        frame.save(out/"frames"/("%02d.png"%step),compress_level=1)
        skeleton.append(np.round(lines,3).tolist())
        metrics.append(dict(visible_patch_px=visible,damping=damped))
    return pad,skeleton,metrics


def generate(path,out,model):
    out.mkdir(parents=True,exist_ok=False)
    (out/"layers").mkdir()
    (out/"frames").mkdir()
    im,background=load_image(path)
    joints,confidence,matte=pose(im,model)
    alpha=np.array(im.getchannel('A'))
    if background=="model":
        alpha=np.uint8(np.clip(.5+matte/6,0,1)*255)
    elif background=="flat":
        # Remove unrelated props well outside the person estimate only.
        keep=np.asarray(Image.fromarray(np.uint8(matte>-2)*255).filter(ImageFilter.MaxFilter(17)))
        alpha[keep==0]=0
    require((alpha>128).sum()>1000,"empty")
    im.putalpha(Image.fromarray(alpha))
    bones=parts(joints)
    labels=ownership(im,bones)
    require(all(np.count_nonzero(labels==i+1)>25 for i,b in enumerate(bones)
                if b['name'] in ('head','torso','left_thigh','right_thigh','left_upper_arm','right_upper_arm')),
            "full_body")
    crossed=(joints[15,0]-joints[16,0])*(joints[11,0]-joints[12,0])<0
    pad,lines,metrics=animation(im,bones,labels,out,.45 if crossed or confidence<.58 else 1.,background=="flat")
    result=dict(version=2,surface=metrics,strength=.45 if crossed or confidence<.58 else 1.,source_size=list(im.size),padding=pad,background=background,
                score=confidence,bones=bones,lines=lines,review=bool(crossed or confidence<.58 or background=="model"
                or any(b["pixels"]<25 for b in bones)),frames=48)
    (out/"rig.json").write_text(json.dumps(result,indent=1),encoding="utf8")


if __name__=="__main__":
    source,out,model=map(Path,sys.argv[1:])
    try:
        generate(source,out,model)
    except Exception as exc:
        reason=str(exc) if isinstance(exc,ValueError) and str(exc) in {
            "size","animated","empty","pose","full_body","coverage","model"} else "decode"
        if out.is_dir() and not isinstance(exc,FileExistsError):
            (out/"error.txt").write_text(reason,encoding="utf8")
        print(type(exc).__name__,reason)
        sys.exit(1)
