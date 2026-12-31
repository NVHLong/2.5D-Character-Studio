"""Codex G v1. Check paired renders and review media. Run from repository root."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(a, b, roi, editable, protected):
    require(a.shape == b.shape == (*roi.shape, 4), "canvas")
    require(roi.shape == editable.shape == protected.shape, "mask size")
    changed = np.any(a != b, axis=2)
    require(not np.any(changed & (~editable | protected)), "unauthorized change")
    require(not np.any((a[:,:,3] >= 128) & (b[:,:,3] < 128)), "lost silhouette")
    def count(x):
        alpha = x[:,:,3:4].astype(float) / 255
        comp = x[:,:,:3] * alpha + np.array([26,30,40]) * (1-alpha)
        return int(np.sum(roi & ((comp @ [0.299,0.587,0.114]) > 180)))
    return count(a), count(b)


def inspect(root):
    totals = np.zeros(2, dtype=int)
    for i in range(48):
        def load(name, mode):
            with Image.open(root / "frames" / f"{i:02d}" / (name+".png")) as im:
                require(im.mode == mode, name)
                return np.asarray(im)
        a,b = [load(n,"RGBA") for n in ("before","after")]
        masks = [load(n,"L") > 0 for n in ("fringe","editable","protected")]
        require(masks[0].any() and masks[2].any(), "empty region")
        x,y = measure(a,b,*masks)
        require(y <= x, f"fringe regression at {i}")
        totals += (x,y)
    print("fringe pixels", totals.tolist())
    require(totals[0] > 0 and 2*totals[1] <= totals[0], "fringe reduction")
    for name in ("comparison_dark","comparison_light"):
        with Image.open(root/(name+".gif")) as im:
            require(im.format=="GIF" and im.n_frames==48 and im.info.get("loop")==0, name)
            for i in range(48):
                im.seek(i)
                im.load()
                require(im.info.get("duration")==100, name)
    print("Paired frames OK. Review masks, reconstruction and seams separately.")


if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        a=np.full((2,2,4),255,dtype=np.uint8)
        b=a.copy()
        b[0,0,:3]=30
        m=np.ones((2,2),bool)
        require(measure(a,b,m,m,~m)==(4,3),"counts")
        try:
            measure(a,b,m,m,m)
        except ValueError as err:
            require(str(err)=="unauthorized change","wrong error")
            print("CHECKER_ONLY. No product verdict.")
        else:
            raise RuntimeError("missed protected change")
    else:
        inspect(Path(sys.argv[1]))
