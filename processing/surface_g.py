"""Offline, reversible surface pass for front_fix1. All coordinates in canvas pixels."""
from pathlib import Path
import hashlib
import json
import cv2
import numpy as np
from PIL import Image, ImageDraw
from processing import motion_repair_f as f

ROOT = f.ROOT
SOURCE = ROOT / "runs/m2-03f/fix1/run_1"
LOCK = "8ffd59c069264bdfad69010f9e3b8e5cbc061cbd433b1ae2d2b9a3e8aaa5815d"
AUDIT = ROOT / "runs/review-m203f-fix1-a12c/audit.log"
DARK, LIGHT = (26,30,40), (245,245,245)
GROUPS = {
    "left_thigh":"patch_left_thigh_under_hem", "right_thigh":"patch_right_thigh_under_hem",
    "left_shin":"patch_left_shin_in_boot", "right_shin":"patch_right_shin_in_boot",
    "rear_hem":"patch_rear_hem_C"}
SHAPE = (940,540)
OFFSET = (96,24)
VARIANT = "B_axilla_C_rear_hem"
LUMA = np.array([.299,.587,.114], np.float32)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False), encoding="utf8")


def png(path, a):
    Image.fromarray(a.astype(np.uint8)*255 if a.dtype == bool else a).save(path, compress_level=2)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    require(f.sha256_file(AUDIT)=="3b92172d9bf605cfa90a0e622b95641b24cd9d5714fe0afec72368a7d6cd46bf","audit mismatch")
    require(f.sha256_file(SOURCE/"m2_03f_manifest.json")==LOCK,"F manifest mismatch")
    for line in AUDIT.read_text(encoding="utf-8-sig").splitlines():
        if ".json " in line:
            name, sha = line.split()
            require(f.sha256_file(SOURCE/name)==sha, name+" mismatch")
    d=f.load_and_verify_m2_03f_inputs()
    poses=f._read_json(SOURCE/"poses_48.json")
    require(poses==f.build_f02_48_poses(),"pose drift")
    return d, poses


def dilate(m, radius):
    return cv2.dilate(m.astype('uint8'),np.ones((2*radius+1,)*2,'uint8'))>0


def nearest(rgb, donors):
    require(donors.any(),"empty donor mask")
    _, labels=cv2.distanceTransformWithLabels((~donors).astype('uint8'),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    return rgb[donors][labels-1]


def fill(rgb, donors):
    # Extrapolate only within one material. Blend several local donors to limit streaks.
    base=nearest(rgb,donors)
    return cv2.GaussianBlur(base,(5,5),1.1)


def blind_test(tex, name, dest):
    inside=(tex[:,:,3]>245)&(tex[:,:,:3].max(2)<135)
    distance=cv2.distanceTransform(inside.astype('uint8'),cv2.DIST_L2,5)
    y,x=np.unravel_index(distance.argmax(),distance.shape)
    require(distance[y,x]>7,"no independent cut")
    cut=np.zeros_like(inside)
    cut[y-5:y+6,x-5:x+6]=True
    png(dest/(name+"_cut.png"),cut)
    truth=tex[cut].copy()
    lock=digest(truth.tobytes())
    save(dest/(name+"_lock.json"),dict(answer=lock,mask=digest(cut.tobytes())))
    masked=tex.copy()
    masked[cut]=0
    donors=masked[:,:,3]>245
    base=nearest(masked[:,:,:3],donors)
    pred=fill(masked[:,:,:3],donors)
    restored=masked.copy()
    restored[cut,:3]=pred[cut]
    restored[cut,3]=255
    png(dest/(name+"_masked.png"),masked)
    png(dest/(name+"_restored.png"),restored)
    def mae(p):
        return float(np.abs(p[cut].astype(float)-truth[:,:3]).mean())
    return dict(name=name,coverage=float((restored[cut,3]>=128).mean()),pixels=int(cut.sum()),
                nearest=mae(base),candidate=mae(pred),truth=lock)


def raster(tex,mesh,vertices):
    # F's affine sampler, cropped to the deformed mesh. Local offsets are integral.
    points=np.asarray(vertices,dtype=np.float32)
    x,y=np.floor(points.min(0)).astype(int)-2
    w,h=np.ceil(points.max(0)).astype(int)+3-(x,y)
    canvas=np.zeros((h,w,4),np.float32)
    f._warp_textured_mesh_onto_canvas(canvas,tex,np.asarray(mesh["uv_px"],np.float32),
                                    points,mesh['triangles'],-int(x),-int(y))
    x+=OFFSET[0]
    y+=OFFSET[1]
    require(x>=0 and y>=0 and x+w<=SHAPE[1] and y+h<=SHAPE[0],"clipped")
    return (slice(y,y+h),slice(x,x+w)),canvas


def over(buf, pos, layer):
    dst=buf[pos]
    a=layer[:,:,3:4]/255
    b=dst[:,:,3:4]/255*(1-a)
    dst[:,:,:3]=(layer[:,:,:3]*a+dst[:,:,:3]*b)/np.maximum(a+b,1e-6)
    dst[:,:,3:4]=(a+b)*255


def layers_for(d):
    specs=d['meshes_doc']['meshes']
    return {n:(m,f._load_rgba(d['bundle_dir']/m['texture'])) for n,m in
            sorted(specs.items(),key=lambda item:(item[1]['z_index'],item[0]))
            if VARIANT in m['variants'] and n not in f.EXCLUDED_MODE_C_THIGH_PATCHES}


def continuous(tex,mesh,vertices,pos):
    # Sample from the whole texture rather than zero padding each triangle's crop.
    # Preserve UV registration, including during rotations.
    yy,xx=pos
    h,w=yy.stop-yy.start,xx.stop-xx.start
    uv=np.asarray(mesh["uv_px"],np.float32)
    dst=np.asarray(vertices,np.float32)-np.array([xx.start-OFFSET[0],yy.start-OFFSET[1]],np.float32)
    maps=np.full((h,w,2),-10,np.float32)
    for tri in mesh['triangles']:
        pts=dst[tri]
        x,y,tw,th=cv2.boundingRect(pts)
        box=np.rint(pts-[x,y]).astype('int32')
        mask=cv2.fillConvexPoly(np.zeros((th+1,tw+1),'uint8'),box,1)
        v,u=np.where(mask)
        coords=np.stack([x+u,y+v],axis=1).astype('float32')
        maps[y+v,x+u]=cv2.transform(coords[None],cv2.getAffineTransform(pts,uv[tri]))[0]
    # Premultiply before filtering to avoid dark bleed from transparent texels.
    prem=tex.astype('float32')
    prem[:,:,:3]*=prem[:,:,3:4]/255
    a=cv2.remap(prem,maps,None,cv2.INTER_LINEAR)
    a[:,:,:3]*=255/np.maximum(a[:,:,3:4],1e-6)
    return a


def prepare(tex,n):
    out=tex.copy()
    if n.startswith('patch_'):
        return out
    rgb=tex[:,:,:3]
    edge=cv2.distanceTransform((tex[:,:,3]>=128).astype('uint8'),cv2.DIST_L2,5)<=5
    matte=(rgb.min(2)>107)&(np.ptp(rgb,axis=2)<39)
    if n=='hem_front':
        matte &= rgb.min(2)>190
    dirty=edge & (tex[:,:,3]>0) & matte
    donors=(tex[:,:,3]>245) & (rgb.max(2)<123) & (rgb.min(2)>10)
    if dirty.any():
        guide=nearest(rgb,donors)
        smoothed=cv2.GaussianBlur(guide,(9,9),2)
        out[dirty,:3]=smoothed[dirty]
    return out


def compose(layers,frame,cache,treated):
    before=np.zeros((*SHAPE,4),np.float32)
    after=np.zeros_like(before)
    masks={}
    owner=np.zeros(SHAPE,np.uint8)
    ids={}
    support=np.zeros(SHAPE,bool)
    for idx,(n,(mesh,tex)) in enumerate(layers.items(),1):
        v=frame['meshes'][n]
        key=n,np.asarray(v,np.float32).tobytes()
        if key not in cache:
            pos,src=raster(tex,mesh,v)
            dst=src
            if n in treated:
                smooth=continuous(treated[n],mesh,v,pos)
                # Preserve baseline alpha and details away from matte and UV sampling defects.
                dst=src.copy()
                edge=(src[:,:,3]>0)&(smooth[:,:,3]>0)
                diff=np.max(np.abs(smooth[:,:,:3]-src[:,:,:3]),axis=2)
                fix=edge & (diff>3) & ((smooth[:,:,3]>src[:,:,3]+1) |
                    (src[:,:,:3].min(2)>103) & (np.ptp(src[:,:,:3],axis=2)<42) |
                    (smooth[:,:,:3].mean(2)>src[:,:,:3].mean(2)+6))
                # Fill only subpixel coverage loss inside the same material. Never
                # grow an outline or close the gap between independent layers.
                opacity=smooth[:,:,3]
                inside=cv2.erode((opacity>=180).astype('uint8'),np.ones((3,3),'uint8'))>0
                pin=inside & edge & (src[:,:,3]<253)
                fix|=pin
                dst[fix,:3]=smooth[fix,:3]
                dst[fix,3]=np.maximum(dst[fix,3],smooth[fix,3])
                dst[pin,3]=255
            cache[key]=pos,src,dst
        pos,src,dst=cache[key]
        over(before,pos,src)
        over(after,pos,dst)
        owner[pos][src[:,:,3]>=64]=idx
        ids[n]=idx
        if n in treated:
            support[pos]|=src[:,:,3]>0
            a=np.zeros(SHAPE,bool)
            a[pos]=src[:,:,3]>=128
            masks[n]=a
    return np.rint(before).astype('uint8'),np.rint(after).astype('uint8'),masks,owner,ids,support


def pair_samples(native,patch):
    # Each pair crosses the same-material join at +/- 2px. No ground or third layer.
    pairs=[]
    for dy,dx in ((0,1),(0,-1),(1,0),(-1,0)):
        border=native & np.roll(patch,(-dy,-dx),(0,1))
        y,x=np.where(border)
        keep=native[y-2*dy,x-2*dx]&patch[y+2*dy,x+2*dx]
        y,x=y[keep],x[keep]
        pairs.extend(zip(y-2*dy,x-2*dx,y+2*dy,x+2*dx))
    return np.asarray(pairs,dtype=int).reshape(-1,4)


def plan(masks,owner,ids,before):
    fringe={}
    seams={}
    holes={}
    for n,k in GROUPS.items():
        native,patch=masks[n],masks[k]
        if n.endswith('thigh') or n=='rear_hem':
            edge=cv2.distanceTransform(native.astype('uint8'),cv2.DIST_L2,5)<=5
            y,x=np.where(native)
            yy,xx=np.ogrid[:SHAPE[0],:SHAPE[1]]
            region=yy>=y.min()+.25*np.ptp(y)
            if n!='rear_hem':
                region=region & ((xx<=np.median(x)) if n.startswith('left') else (xx>=np.median(x)))
            fringe[n]=edge & region & (owner==ids[n]) & (np.ptp(before[:,:,:3],axis=2)<55)
        # Under a boot the connection is measured in the isolated shin assembly.
        visible=np.isin(owner,[ids[n],ids[k]])
        view=np.ones_like(native) if n.endswith("shin") else visible
        a=native&view
        b=patch&~native&view
        pairs=pair_samples(a,b)
        missing=dilate(native,2)&dilate(patch,2)&~(native|patch)&(before[:,:,3]<128)
        # Require opposing material on a straight line, never bridge open background.
        bridge=np.zeros_like(native)
        for axis in (0,1):
            for j in (-2,-1,1,2):
                bridge|=np.roll(native,j,axis)&np.roll(patch,-j,axis)
        holes[n]=missing&bridge
        seams[n]=(a,b,pairs)
    return fringe,seams,holes


def seam_pass(rgb,a,b):
    # Normalized convolution over same-material samples, feathered along the join.
    zone=(a|b)&dilate(a,4)&dilate(b,4)
    out=rgb.copy()
    if zone.any():
        y,x=np.where(zone)
        sl=np.s_[max(0,y.min()-6):y.max()+7,max(0,x.min()-6):x.max()+7]
        weight=(a|b)[sl].astype(np.float32)
        blur=lambda z: cv2.GaussianBlur(z,(11,11),2.2)
        mean=blur(rgb[sl]*weight[:,:,None])/np.maximum(blur(weight)[:,:,None],1e-5)
        mix=cv2.GaussianBlur(zone[sl].astype('float32'),(5,5),1)[:,:,None]*.85
        out[sl]=np.rint(rgb[sl]*(1-mix)+mean*mix).clip(0,255).astype('uint8')
    return out,zone


def metric(rgb,pairs):
    u,v,w,z=pairs.T
    return np.abs((rgb[u,v].astype('float32')-rgb[w,z])@LUMA).tolist()


def on_bg(rgba,bg):
    a=rgba[:,:,3:4].astype('float32')/255
    return np.rint(rgba[:,:,:3]*a+np.asarray(bg,np.float32)*(1-a)).astype('uint8')


def luminance(a):
    alpha=a[:,:,3].astype(float)/255
    return alpha*(a[:,:,:3]@np.array([.299,.587,.114]))+(1-alpha)*np.dot(DARK,[.299,.587,.114])


def toggle(base,patch,mask,protected,enabled):
    require(base.shape==patch.shape and base.shape[2:]==(4,), "bad patch size")
    require(mask.shape==protected.shape==base.shape[:2], "bad mask size")
    require(mask.dtype==protected.dtype==bool and not np.any(mask&protected),"protected overlap")
    result=base.copy()
    if enabled:
        result[mask]=patch[mask]
    return result


def process(layers,frame,cache,treated,folder):
    before,after,masks,owner,ids,support=compose(layers,frame,cache,treated)
    fringe,seams,holes=plan(masks,owner,ids,before)
    region=np.logical_or.reduce(list(fringe.values()))
    allowed=np.isin(owner,[ids[n] for n in treated]+[0])
    editable=support & allowed & ((before[:,:,3]<254) | (before[:,:,:3].min(2)>103) &
              (np.ptp(before[:,:,:3],axis=2)<42))
    # A fully opaque texel can still sit on an internal triangle edge.
    for n in treated:
        mesh=layers[n][0]
        points=np.rint(np.asarray(frame['meshes'][n])+OFFSET).astype('int32')
        boundary=np.zeros(SHAPE,'uint8')
        cv2.polylines(boundary,list(points[np.asarray(mesh['triangles'])]),True,1,2)
        editable|=(boundary>0)&(owner==ids[n])
    for n,(a,b,pairs) in seams.items():
        editable|=(a|b)&dilate(a,4)&dilate(b,4)&allowed
        editable|=holes[n]
    protected=~editable
    require(region.any() and not (editable&~allowed).any(),"mask conflict")
    before_path=folder/'before.png'
    png(before_path,before)
    for key,m in [('fringe',region),('editable',editable),('protected',protected)]:
        png(folder/(key+'.png'),m)
    np.savez_compressed(folder/'contacts.npz',**{n:p for n,(_,_,p) in seams.items()},
                        **{'missing_'+n:m for n,m in holes.items()},**{'roi_'+n:m for n,m in fringe.items()})
    save(folder/'lock.json',{p.name:f.sha256_file(p) for p in folder.iterdir()})
    after[protected]=before[protected]
    # Tiny cracks in overlapping rear cloth remain translucent on a light
    # background even though the RGB no longer contains white.
    for n,k in GROUPS.items():
        interior=cv2.erode((masks[n]|masks[k]).astype('uint8'),np.ones((3,3),'uint8'))
        pin=editable & (interior>0) & np.isin(owner,[ids[n],ids[k]]) & (after[:,:,3]>=160)
        after[pin,3]=255
    data={}
    for n,(a,b,pairs) in seams.items():
        k=GROUPS[n]
        # Recover the isolated substrate beneath the opaque boot for diagnostic pairs.
        if n.endswith('shin'):
            orig=np.zeros((*SHAPE,4),np.float32)
            fixed=orig.copy()
            for mesh in (k,n):
                pos,src,dst=cache[mesh,np.asarray(frame['meshes'][mesh],np.float32).tobytes()]
                over(orig,pos,src)
                over(fixed,pos,dst)
            c0=orig[:,:,:3].astype('uint8')
            c1=fixed[:,:,:3].astype('uint8')
        else:
            c0=before[:,:,:3]
            c1=after[:,:,:3]
        smooth,zone=seam_pass(c1,a,b)
        show=zone&np.isin(owner,[ids[n],ids[k]])&editable
        after[show,:3]=smooth[show]
        if n.endswith('shin'):
            correction=np.zeros_like(before)
            correction[zone,:3]=smooth[zone]
            correction[zone,3]=255
            png(folder/(n+'_under_boot.png'),correction)
        gap=holes[n]
        if gap.any():
            after[gap,:3]=fill(smooth,a|b)[gap]
            after[gap,3]=255
        data[n]=dict(missing=int(gap.sum()),remaining=int((gap&(after[:,:,3]<128)).sum()),
                     patch_visible=int((owner==ids[k]).sum()),before=metric(c0,pairs),
                     after=metric(smooth if n.endswith('shin') else after[:,:,:3],pairs))
    require(np.array_equal(before[protected],after[protected]),'protected')
    delta=np.any(before!=after,axis=2)
    correction=np.zeros_like(after)
    correction[delta]=after[delta]
    for enabled,target in [(False,before),(True,after)]:
        require(np.array_equal(toggle(before,correction,delta,protected,enabled),target),'toggle mismatch')
    png(folder/'patch.png',correction)
    png(folder/'apply.png',delta)
    png(folder/'after.png',after)
    l0,l1=luminance(before),luminance(after)
    return dict(joins=data,fringe={n:[int((m&(l>180)).sum()) for l in (l0,l1)] for n,m in fringe.items()},
                changed=int(delta.sum()),before=f.sha256_file(before_path),after=f.sha256_file(folder/'after.png'))


def card(folder,i,bg,metrics):
    seg=i//12
    name=["Chân trái","Chân phải","Tà trước","Tà sau"][seg]
    rect=[(265,421,440,580),(112,421,287,580),(175,353,380,539),(210,425,350,552)][seg]
    sheet=Image.new("RGB",(1040,688),"#111a28")
    draw=ImageDraw.Draw(sheet)
    small=f._load_font(15)
    title=f._load_font(21,True)
    draw.text((21,12),"FRONT   /   "+name.upper(),font=title,fill="#f5f8ff")
    draw.text((1008,16),f"KIỂM TRA BỀ MẶT     {i+1:02d} / 48",anchor="ra",font=small,fill="#c8d4e6")
    rects=[rect,[(302,696,453,833),(99,696,250,833),(237,444,326,525),(252,466,330,537)][seg]]
    for j,(stage,label,color) in enumerate([("before","Trước xử lý","#ffbd91"),("after","Sau xử lý","#66dfc4")]):
        x=16+510*j
        canvas=Image.fromarray(on_bg(np.array(Image.open(folder/(stage+".png"))),bg))
        sheet.paste(canvas.crop((75,24,465,908)).resize((258,585),Image.Resampling.LANCZOS),(x,89))
        draw.text((x,51),label,font=title,fill=color)
        draw.line((x,82,x+496,82),fill=color,width=2)
        for k,crop in enumerate(rects):
            y=105+k*276
            draw.text((x+270,y),["Mép vải và mặt trong đùi" if seg<2 else "Mép tà áo",
                                      "Cổ ủng" if seg<2 else "Lớp vải phía sau"][k],font=small,fill="#dce7f4")
            sheet.paste(canvas.crop(crop).resize((226,205),Image.Resampling.BICUBIC),(x+270,y+30))
        count=sum(p[j] for p in metrics["fringe"].values())
        draw.text((x+270,642),f"Viền sáng trong vùng đo  ·  {count} px",font=small,fill=color)
    return sheet


def media(out,rows):
    worst=max(range(48),key=lambda i:sum(x[0] for x in rows[i]['fringe'].values()))
    for key,bg in [('dark',DARK),('light',LIGHT)]:
        seq=[]
        for i,row in enumerate(rows):
            im=card(out/'frames'/f'{i:02}',i,bg,row)
            if i in (6,18,30,42,worst):
                im.save(out/f'{key}_{i:02}.png')
            seq.append(im)
        # One palette for the full cycle to avoid temporal colour pumping.
        sample=Image.new('RGB',(520,344*5))
        for j,i in enumerate([0,6,18,30,42]):
            sample.paste(seq[i].resize((520,344)),(0,344*j))
        pal=sample.quantize(256)
        indexed=[a.quantize(palette=pal,dither=Image.Dither.NONE) for a in seq]
        indexed[0].save(out/f'comparison_{key}.gif',save_all=True,append_images=indexed[1:],
                        optimize=False,duration=100,loop=0,disposal=2)
    return worst


def summary(rows):
    result={}
    for n in GROUPS:
        contacts=[r['joins'][n] for r in rows]
        stats={}
        for field in ['before','after']:
            samples=[v for c in contacts for v in c[field]]
            if samples:
                stats[field]=dict(count=len(samples),mean=float(np.mean(samples)),
                                  p95=float(np.percentile(samples,95)),
                                  worst=rows[max(range(len(rows)),key=lambda i:max(contacts[i][field],default=0))]['step'])
        stats['gaps']=[sum(c[key] for c in contacts) for key in ('missing','remaining')]
        if n in rows[0]['fringe']:
            stats['fringe']=np.sum([r['fringe'][n] for r in rows],axis=0).tolist()
        result[n]=stats
    return result


def run(out):
    out=Path(out).resolve()
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    d,poses=verify()
    cv2.setNumThreads(1)
    out.mkdir(parents=True,exist_ok=True)
    source=f.run_godot_f48_probe(d['rig_spec'],d['meshes_doc'],poses,label='G-clean')
    (out/'godot.log').write_text(source['log_text'],encoding='utf8')
    require(source['validation']['mesh_health_summary']['all_zero'],'mesh health')
    trace=source['trace']
    save(out/'trace.json',trace)
    layers=layers_for(d)
    require(len(layers)==34,'missing layer')
    atlas=out/'atlas'
    atlas.mkdir()
    treated={}
    for n,(_,tex) in layers.items():
        if any(k in n for k in ('thigh','shin','hem','boot')):
            treated[n]=prepare(tex,n)
            png(atlas/(n+'.png'),treated[n])
    save(out/'config.json',dict(version=1,source=LOCK,poses=f.sha256_file(SOURCE/'poses_48.json'),
         trace=source['trace_sha256'],variant=VARIANT,offset=OFFSET,shape=SHAPE,
         inputs={n:digest(tex.tobytes()) for n,(_,tex) in layers.items()},groups=GROUPS,
         code=f.sha256_file(Path(__file__))))
    tests=[blind_test(layers[n][1],n,atlas) for n in GROUPS if n!='rear_hem']
    rows=[]
    cache={}
    errors=[]
    for i,frame in enumerate(trace['frames']):
        folder=out/'frames'/f'{i:02}'
        folder.mkdir(parents=True)
        row=process(layers,frame,cache,treated,folder)
        row['step']=i
        rows.append(row)
        save(folder/'metrics.json',row)
        if (i+1)%12==0:
            print('Frames',i+1,flush=True)
    save(out/'metrics.json',rows)
    stats=summary(rows)
    for n,s in stats.items():
        if 'after' not in s or s['after']['mean']>s['before']['mean']:
            errors.append(n+' seam')
        if s['gaps'][0] and s['gaps'][1]>=s['gaps'][0]:
            errors.append(n+' gap')
    if any(t['coverage']<.95 or t['candidate']>t['nearest'] for t in tests):
        errors.append('blind')
    for row in rows:
        if any(y>x for x,y in row['fringe'].values()):
            errors.append('fringe regression')
    fringe_sum=np.sum([v for row in rows for v in row['fringe'].values()],axis=0)
    if not fringe_sum[0] or 2*fringe_sum[1]>fringe_sum[0]:
        errors.append('fringe target')
    if sum(sum(j['before'])-sum(j['after']) for row in rows for j in row['joins'].values())<=0:
        errors.append('no aggregate seam improvement')
    worst=media(out,rows)
    verify()
    manifest=dict(version=1,source=LOCK,trace=source['validation'],summary=stats,
                  odd=summary(rows[1::2]),even=summary(rows[::2]),blind=tests,
                  worst_fringe_step=worst,errors=errors,
                  artifacts={p.name:f.sha256_file(p) for p in out.iterdir() if p.is_file()})
    manifest['status']='failed' if errors else 'completed_pending_review'
    save(out/'manifest.json',manifest)
    print(stats,flush=True)
    require(not errors,str(errors))

