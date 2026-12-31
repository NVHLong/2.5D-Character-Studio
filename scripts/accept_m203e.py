"""M2-03E v1. Check the exported evidence without importing the product."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle"
PARTS = [s+"_"+p for s in ("left","right") for p in
         ("upper_arm","forearm","hand","thigh","shin")] + ["hem_front","rear_hem"]
POSES = [p["id"] for p in json.loads((B/"codex_sweep_poses.json").read_text("utf8"))["poses"]]


def check(rows):
    expected = {("clean", "reg_"+p+"_main", i) for p in PARTS for i in range(25)}
    expected |= {("offset","reg_"+p+"_main",12) for p in PARTS}
    if len(rows) != len(expected):
        raise ValueError("Incorrect row count")
    clean = {}
    for row in sorted(rows, key=lambda x: x["case"]):
        case, region, i = row["case"], row["region_id"], row["step"]
        expected.remove((case,region,i))
        if type(i) is not int or row["pose_id"] != POSES[i]:
            raise ValueError("Invalid step")
        vertices = row["vertices"]
        ids = [v["index"] for v in vertices]
        if not ids or len(set(ids)) != len(ids) or any(type(j) is not int or j < 0 for j in ids):
            raise ValueError("Invalid vertex IDs")
        for v in vertices:
            for xy in (v["expected_xy"], v["actual_xy"]):
                if len(xy)!=2 or not all(type(n) in (float,int) and math.isfinite(n) for n in xy):
                    raise ValueError("Invalid coordinates")
        errors = {v["index"]:math.dist(v["actual_xy"],v["expected_xy"]) for v in vertices}
        peak = max(errors.values())
        if not math.isclose(peak,row["max_error_px"],abs_tol=1e-5):
            raise ValueError("Peak mismatch")
        if row["status"] != ("fail" if peak>1.0 else "pass"):
            raise ValueError("Status mismatch")
        if case=="clean":
            clean[region,i]={v["index"]:v for v in vertices}
        else:
            source=clean[region,i]
            if set(ids)!=set(source) or peak<=1.0:
                raise ValueError("Missed offset")
            for v in vertices:
                orig=source[v["index"]]
                x,y=orig["actual_xy"]
                if v["expected_xy"]!=orig["expected_xy"] or math.dist(v["actual_xy"],[x+3,y])>1e-5:
                    raise ValueError("Incorrect probe")
    if expected:
        raise ValueError("Missing observations")


if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        test=[]
        for p in PARTS:
            for i in range(25):
                for case,dx in ([("clean",0),("offset",3)] if i==12 else [("clean",0)]):
                    test.append(dict(case=case,region_id="reg_"+p+"_main",step=i,pose_id=POSES[i],
                        vertices=[dict(index=0,actual_xy=[dx,0],expected_xy=[0,0])],
                        max_error_px=dx,status="fail" if dx else "pass"))
        check(test)
        test[-1]["status"]="fail"
        try:
            check(test)
        except ValueError:
            print("CHECKER_ONLY 312 rows and invalid verdict. No product verdict.")
        else:
            raise RuntimeError("Missed wrong verdict")
    else:
        check(json.loads(Path(sys.argv[1]).read_text("utf8")))
        print("E evidence 300 frames by region + 12 probes OK")
