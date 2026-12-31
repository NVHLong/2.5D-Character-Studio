"""Offline Studio preview job -> ASF -> Godot and Aseprite JSON."""
import argparse, hashlib, json, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

ASF = Path(__file__).resolve().parents[1]/"third_party/asf/export_engine.py"


def export(job, out, name, ms, target):
    if out.exists():
        raise FileExistsError(out)
    source = job/"rig.json"
    rig = json.loads(source.read_bytes())
    count = rig["frames"]
    if count != 48 or ms <= 0:
        raise ValueError("Expected Studio 48-frame job and positive frame duration")
    if rig.get("profile") == "chibi_idle":
        names = ["idle"]
    elif rig.get("version") in (1,2) and not rig.get("profile"):
        names = ["idle","left_arm","right_arm","legs"]
    else:
        raise ValueError("Unknown Studio clip layout")
    paths = [job/"frames"/f"{i:02}.png" for i in range(count)]
    boxes = []
    for path in paths:
        with Image.open(path) as im:
            if boxes and im.size != size:
                raise ValueError("Changing frame size")
            size = im.size
            box = im.convert("RGBA").getbbox()
            if not box:
                raise ValueError(f"Empty frame {path}")
            boxes.append(box)
    x,y,r,b = zip(*boxes)
    crop = (min(x),min(y),max(r),max(b))
    w,h = crop[2]-crop[0],crop[3]-crop[1]
    anchor = [(x[0]+r[0])//2-crop[0],b[0]-crop[1]]
    scale = min(1.,576/max(w,h)) if len(names)==1 and target!="godot-sprite3d" else 1.
    w,h = round(w*scale),round(h*scale)
    anchor = [round(v*scale) for v in anchor]
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        records = []
        for i,path in enumerate(paths):
            with Image.open(path) as im:
                frame = im.convert("RGBA").crop(crop).resize((w,h),Image.Resampling.LANCZOS)
            frame.save(stage/path.name,compress_level=1)
            records.append(dict(index=i,name=f"pose-{i}",file=path.name,
                                rgba_pixel_sha256=hashlib.sha256(frame.tobytes()).hexdigest()))
        n = count//len(names)
        clips = {key:dict(frames=list(range(i*n,(i+1)*n)),duration_ms=[ms]*n,
                         total_duration_ms=ms*n,loop=True)
                 for i,key in enumerate(names)}
        doc = dict(schema="generate2dsprite.animation_clips.v1",frame_size=[w,h],
                   source_manifest=dict(path="rig.json",file_sha256=hashlib.sha256(source.read_bytes()).hexdigest()),
                   anchor_px=anchor,frames=records,clips=clips,states=dict(idle="idle"))
        manifest = stage/"animation-clips.json"
        manifest.write_text(json.dumps(doc))
        subprocess.run([sys.executable,"-B",ASF,"--clips",manifest,"--name",name,
                        "--output-dir",out,"--target",target],check=True,stdout=subprocess.DEVNULL)
    (out/"studio.json").write_text(json.dumps(dict(crop=crop,frame_size=[w,h],anchor=anchor,clips=clips),indent=2))
    print(out,names,w,h,anchor)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--name",default="Hero")
    p.add_argument("--ms",default=100,type=int)
    p.add_argument("--target",choices=["all","godot-spriteframes","aseprite-json","godot-sprite3d"],default="godot-spriteframes")
    a=p.parse_args()
    export(a.job.resolve(),a.out.resolve(),a.name,a.ms,a.target)


