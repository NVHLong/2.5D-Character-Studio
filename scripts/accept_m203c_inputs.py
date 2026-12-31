"""C05 regression v1. Run from repository root. Only writes under a fresh runs/ directory."""
import json,sys,subprocess,tempfile,shutil,hashlib
from pathlib import Path
def read(f):
    return json.loads(f.read_text(encoding="utf8"))
idx=read(Path("runs/review-m203b-fix5-481a/inputs.json"))
src=Path(idx["source"])
manifest="m2_03b_manifest.json"
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
assert sha(src/manifest)==idx["manifest_sha256"]
assert all(sha(src/g["path"])==g["sha256"] for g in idx["graphs"])
base=Path(tempfile.mkdtemp(dir="runs",prefix="qa-c05-"))
print(base,flush=True)
failed=[]
for case in ["clean","material","missing_region","changed_key","missing_graph"]:
    root=base/case
    for sub in ["bundle","part_graphs"]:
        shutil.copytree(src/sub,root/sub)
    mf=root/manifest
    shutil.copyfile(src/manifest,mf)
    if case=="missing_graph":
        doc=read(mf)
        del doc["g1_part_graphs"]["real_crossed"]
        mf.write_text(json.dumps(doc),encoding="utf8")
    elif case!="clean":
        f=root/"part_graphs/front_fix1/part_graph.json"
        doc=read(f)
        if case in ("material","changed_key"):
            r=next(r for part in doc["parts"] for r in part["regions"] if r["id"]=="reg_belt_main")
            if case=="material": r["material"]="metal"
            else: r["id"]="reg_replaced"
        else:
            regs=next(part["regions"] for part in doc["parts"] if len(part["regions"])>1)
            print("removed",regs.pop()["id"])
        f.write_text(json.dumps(doc),encoding="utf8")
    out=root/"out"
    res=subprocess.run([sys.executable,"-B","-X","utf8","scripts/m2_03c_profiles.py","--source-manifest",str(mf),"--out-dir",str(out)],capture_output=True,encoding="utf8")
    report=out/"m2_03c_manifest.json"
    status=read(report)["status"] if report.exists() else None
    ok=(res.returncode==0 and status=="completed_verified") if case=="clean" else (res.returncode!=0 and status!="completed_verified")
    print(case,res.returncode,status,"PASS" if ok else "FAIL",(res.stdout+res.stderr)[:430],flush=True)
    if not ok: failed.append(case)
sys.exit(int(bool(failed)))
