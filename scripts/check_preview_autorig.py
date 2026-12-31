"""Regression checks using the actual portable worker, including Unicode paths."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import json
import hashlib
from PIL import Image
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() / "engine"


def test(source, out, expected=True):
    digest = hashlib.sha256(source.read_bytes()).digest()
    result = subprocess.run([ENGINE/"python.exe","-B",ENGINE/"worker.py",source,out,ENGINE/"models/pose.onnx"],
                            cwd=out.parent, timeout=90)
    assert digest == hashlib.sha256(source.read_bytes()).digest()
    if not expected:
        assert result.returncode and (out/"error.txt").exists() and not (out/"rig.json").exists()
        print(ascii(source.name),"rejected")
        return
    assert result.returncode==0
    data = json.loads((out/"rig.json").read_text())
    assert len(data["bones"])==len(list((out/"layers").glob("*.png")))==14
    w,h = data["source_size"]
    pad = data["padding"]
    rest = np.array(Image.open(out/"rest.png"))
    base = rest[pad:pad+h,pad:pad+w]
    seen = set()
    occupied = np.zeros((h,w),bool)
    for b in data["bones"]:
        assert b["parent"] is None or b["parent"] in seen
        seen.add(b["name"])
        part = np.array(Image.open(out/"layers"/(b["name"]+".png")))
        mask = part[:,:,3]>0
        assert mask.sum()==b["pixels"] and not (occupied & mask).any()
        assert np.array_equal(part[mask],base[mask])
        occupied |= mask
    assert np.array_equal(occupied,base[:,:,3]>0)
    assert len(data["lines"])==len(list((out/"frames").glob("*.png")))==48
    for start in range(0,48,12):
        poses=set()
        for i in range(start,start+12):
            frame=np.array(Image.open(out/"frames"/f"{i:02}.png"))
            assert frame.shape==rest.shape and (i!=start or np.array_equal(rest,frame))
            poses.add(hashlib.sha256(frame).digest())
        assert len(poses)>=5 and data["lines"][start]!=data["lines"][start+6]
    print(ascii(source.name),data["background"],"review",data["review"],"coverage OK, motion OK",flush=True)


with TemporaryDirectory(dir=ROOT/"runs/m2-preview",prefix="ảnh thử ") as folder:
    tmp=Path(folder)
    for name in ("front","armor","cape","crossed","spear"):
        test(ROOT/"fixtures"/(name+".png"),tmp/name)
    for ext in ("jpg","webp"):
        path=tmp/("nhân vật."+ext)
        Image.open(ROOT/"fixtures/front.png").convert("RGB").save(path,quality=95)
        test(path,tmp/ext)
    test(ENGINE.parent/"frames/06/after.png",tmp/"alpha")
    for name,size in [("blank",(400,400)),("wide",(8193,90))]:
        path=tmp/(name+".png")
        Image.new("RGB",size,"white").save(path)
        test(path,tmp/name,False)

