"""Compare two real portable worker runs with identical source masks and kinematics."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"processing"))
from preview_autorig import drive
import numpy as np
import cv2
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]/"runs/m2-preview"
OUT=ROOT/"mesh-v3-comparison"
OUT.mkdir(exist_ok=True)
bold=ImageFont.truetype("segoeuib.ttf",18)
small=ImageFont.truetype("segoeui.ttf",16)
bg="#172231"
mint="#70ecc4"


def gaps(img):
    # Only small enclosed transparent islands. Open contours are not measured.
    n,_,stats,_=cv2.connectedComponentsWithStats((np.asarray(img)[:,:,3]<128).astype('uint8'),8)
    x,y,w,h,area=stats[1:].T
    valid=(area<=256)&(x>0)&(y>0)&(x+w<img.width)&(y+h<img.height)
    return int(area[valid].sum())


def compare(name):
    before,after=[ROOT/d/name for d in ("rig-baseline","mesh-v3")]
    old,new=[json.loads((p/"rig.json").read_text()) for p in (before,after)]
    assert old["lines"]==new["lines"] and old["source_size"]==new["source_size"]
    assert (before/"rest.png").read_bytes()==(after/"rest.png").read_bytes()
    assert len(new["bones"])==14 and len(new["surface"])==48
    poses=[drive(new["bones"],i,new["strength"]) for i in range(48)]
    ratios=[]
    counts=[0,0]
    ntri=0
    for bone in new["bones"]:
        path="layers/"+bone["name"]+".png"
        assert (before/path).read_bytes()==(after/path).read_bytes()
        if not bone["pixels"]:
            continue
        m=bone["mesh"]
        uv=np.asarray(m["uv_px"])
        weights=np.array(list(m["weights"].values()))
        assert weights.min()>=0 and np.allclose(weights.sum(0),1)
        tri=np.asarray(m["triangles"])
        assert tri.min()>=0 and tri.max()<len(uv)
        def area(v):
            p,q,r=v[tri].transpose(1,0,2)
            return (q[:,0]-p[:,0])*(r[:,1]-p[:,1])-(q[:,1]-p[:,1])*(r[:,0]-p[:,0])
        initial=area(uv)
        assert np.all(initial>0)
        for i,mats in enumerate(poses):
            def apply(k):
                return uv@mats[k][:2,:2].T+mats[k][:2,2]
            dest=sum(apply(k)*np.array(v)[:,None] for k,v in m["weights"].items())
            rigid=apply(bone["name"])
            scale=new["surface"][i]["damping"].get(bone["name"],1)
            dest=rigid+(dest-rigid)*scale
            ratios.append(float(np.min(area(dest)/initial)))
        assert min(ratios)>=.249999
        ntri+=len(tri)
        patch=np.asarray(Image.open(after/"patches"/(bone["name"]+".png")))
        assert (patch[:,:,3]>0).sum()==bone["patch_pixels"]
        assert not np.any((patch[:,:,3]>0)&(np.asarray(Image.open(after/path))[:,:,3]>0))
    frames=[]
    for i in range(48):
        ims=[Image.open(p/"frames"/f"{i:02}.png").convert("RGBA") for p in (before,after)]
        if i%12==0:
            assert np.array_equal(*[np.asarray(im) for im in ims])
        w,h=ims[0].size
        card=Image.new("RGB",(880,722),"#0c1521")
        draw=ImageDraw.Draw(card)
        for j,im in enumerate(ims):
            counts[j]+=gaps(im)
            x=10+435*j
            draw.rectangle((x,48,x+424,670),fill=bg)
            draw.text((x+14,10),["TRƯỚC    /    0.2    Xoay lớp","SAU    /    0.3    Mesh + bù vùng khuất"][j],font=bold,fill=["#ffc394",mint][j])
            im=im.crop((w//2-268,h//2-393,w//2+268,h//2+393)).resize((424,622),Image.Resampling.LANCZOS)
            card.paste(im,(x,48),im)
        label=["Thở","Tay trái","Tay phải","Hai chân"][i//12]
        draw.text((24,681),name.upper()+"    /    "+label,font=bold,fill="white")
        draw.text((650,682),f"M2-PREVIEW       {i+1:02} / 48",font=small,fill=mint)
        draw.rectangle((10,716,10+860*(i+1)//48,719),fill=mint)
        frames.append(card.quantize(256,method=Image.Quantize.MEDIANCUT))
    target=OUT/(name+".gif")
    frames[0].save(target,save_all=True,append_images=frames[1:],duration=100,loop=0,optimize=False)
    assert Image.open(target).n_frames==48
    return dict(min_area_ratio=round(min(ratios),4),small_holes_px=counts,triangles=ntri,
                patch_px=sum(b["patch_pixels"] for b in new["bones"]),
                visible_px_frames=sum(x["visible_patch_px"] for x in new["surface"]),
                damping=sum(len(x["damping"]) for x in new["surface"]))


def details():
    """Use the same camera for both versions. Zoom is constant within each clip."""
    frames=[]
    for name,start,label,delta in [
            ("front",12,"FRONT    /    Vai và nách",(54,-182)),
            ("front",36,"FRONT    /    Hông và tà áo",(0,42)),
            ("armor",36,"ARMOR    /    Vải bên đầu gối",(92,136))]:
        for i in range(start,start+12):
            card=Image.new("RGB",(880,436),"#0c1521")
            draw=ImageDraw.Draw(card)
            for j,folder in enumerate(("rig-baseline","mesh-v3")):
                src=Image.open(ROOT/folder/name/"frames"/f"{i:02}.png").convert("RGBA")
                x=10+435*j
                cx,cy=src.width//2+delta[0],src.height//2+delta[1]
                im=src.crop((cx-106,cy-84,cx+106,cy+84)).resize((424,336),Image.Resampling.LANCZOS)
                draw.rectangle((x,46,x+424,382),fill=bg)
                card.paste(im,(x,46),im)
                draw.text((x+14,9),["TRƯỚC    /    0.2    Xoay lớp","SAU    /    0.3    Mesh + bù vùng khuất"][j],font=bold,fill=["#ffc394",mint][j])
            draw.text((24,392),label,font=bold,fill="white")
            draw.text((665,394),f"2×     •     {i+1:02} / 48",font=small,fill=mint)
            frames.append(card.quantize(256,method=Image.Quantize.MEDIANCUT))
    target=OUT/"details.gif"
    frames[0].save(target,save_all=True,append_images=frames[1:],
                   duration=[150 if i%12!=6 else 500 for i in range(len(frames))],loop=0,optimize=False)
    assert Image.open(target).n_frames==36


if __name__=="__main__":
    details()
    rows={}
    for name in ("front","armor","cape","crossed","spear"):
        rows[name]=compare(name)
        print(name,rows[name],flush=True)
    (OUT/"metrics.json").write_text(json.dumps(rows,indent=2))
