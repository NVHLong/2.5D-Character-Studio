"""Package offline Studio, Auto Rig engine and reviewed frames."""
from preview_runtime import stage_engine
import argparse
from pathlib import Path
import json
import hashlib
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "runs/m2-03g/v1/run_2"
BUILD = ROOT / "runs/m2-preview/build"
NAME = "StudioPreview-0.3.0-windows-x64"
TEMPLATE_SHA = "d34d36f3be1a6c49c56525ae86469b92e4f417ddf0b43cf00dd80c385c4b0562"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def run(cmd, log, marker=None):
    result = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    output = result.stdout.decode("utf-8", errors="replace")
    if log.exists():
        output += log.read_text(encoding="utf-8", errors="replace")
    log.with_suffix(".txt").write_text(output, encoding="utf-8")
    require(result.returncode == 0 and "SCRIPT ERROR" not in output and
            (not marker or marker in output), f"Check {log.with_suffix('.txt')}")


def build(godot, template, out):
    require(sha(template) == TEMPLATE_SHA, "Expected Godot 4.7.2 stable official x64 release template")
    metrics = SOURCE / "metrics.json"
    require(sha(metrics) == "d9c0047b7122287c5ad2c3ef924ac84ddb471ff9f8d1f77caeb183d2b2ecd1dd",
            "Unverified G frames")
    out.mkdir(parents=True, exist_ok=False)
    logs = out / "logs"
    logs.mkdir()
    release = out / NAME
    release.mkdir()
    stage = out / "project"
    (stage / "studio").mkdir(parents=True)
    for suffix in ("gd", "tscn"):
        shutil.copyfile(ROOT / f"godot/studio/surface_preview.{suffix}", stage / f"studio/surface_preview.{suffix}")
    (stage / "project.godot").write_text("""config_version=5
[application]
config/name="StudioPreview"
config/version="0.3.0"
run/main_scene="res://studio/surface_preview.tscn"
[display]
window/size/viewport_width=1280
window/size/viewport_height=760
window/size/window_width_override=1280
window/size/window_height_override=760
[rendering]
renderer/rendering_method="gl_compatibility"
""", encoding="utf-8")
    (stage / "export_presets.cfg").write_text("""[preset.0]
name="Windows"
platform="Windows Desktop"
runnable=true
export_filter="all_resources"
include_filter=""
exclude_filter=""
script_export_mode=1
[preset.0.options]
binary_format/architecture="x86_64"
binary_format/embed_pck=false
application/modify_resources=false
""", encoding="utf-8")
    for tag, args in [("import", ["--import"]),
                      ("export", ["--export-pack", "Windows", str(release / "StudioPreview.pck")]),
                      ("notices", ["-s", str(ROOT/"scripts/preview_notices.gd"), "--",
                                   str(release / "THIRD_PARTY_NOTICES.txt")])]:
        log = logs / (tag+".log")
        run([godot, "--headless", "--path", stage, "--log-file", log, *args], log)
    require((release/"THIRD_PARTY_NOTICES.txt").stat().st_size > 50000, "Godot notices missing")
    exe = release / "StudioPreview.exe"
    shutil.copyfile(template, exe)
    shutil.copyfile(ROOT / "docs/preview/README.txt", release / "README.txt")
    stage_engine(release/"engine")
    rows = json.loads(metrics.read_text(encoding="utf-8"))
    require(len(rows)==48, "Missing poses")
    for i, row in enumerate(rows):
        target = release / "frames" / f"{i:02}"
        target.mkdir(parents=True)
        for kind in ("before","after"):
            png = SOURCE / "frames" / target.name / (kind+".png")
            require(row["step"]==i and sha(png)==row[kind], str(png))
            shutil.copyfile(png, target / png.name)
    for kind in ("packed","unpacked"):
        if kind=="unpacked":
            zipped = out / (NAME+".zip")
            with zipfile.ZipFile(zipped,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for p in sorted(release.rglob("*")):
                    if p.is_file():
                        z.write(p,p.relative_to(out))
            with zipfile.ZipFile(zipped) as z:
                require(len([p for p in z.namelist() if "/engine/" not in p])==100 and not any(p.endswith((".log",".pyc",".pth")) for p in z.namelist()) and not z.testzip(), "bad archive")
                z.extractall(out / "Offline Test")
            exe = out / "Offline Test" / NAME / exe.name
            for p in release.rglob("*"):
                if p.is_file():
                    require(sha(p)==sha(exe.parent/p.relative_to(release)),p.name)
        log = logs / (kind+".log")
        args = ["--check-rig"] if kind=="unpacked" else []
        run([exe,"--headless","--log-file",log,"--","--preview-check",*args],log,"PREVIEW_OK")
        if args:
            require("RIG_OK" in log.with_suffix(".txt").read_text(encoding="utf8"),"missing rig check")
    (out / (NAME+".zip.sha256")).write_text(sha(zipped)+"  "+zipped.name+"\n",encoding="ascii")
    shutil.copyfile(ROOT/"docs/preview/RELEASE.md",out/"RELEASE.md")
    print(zipped, zipped.stat().st_size, sha(zipped))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--godot", type=Path, default=Path("D:/Godot_v4.7.2-stable_win64_console.exe"))
    parser.add_argument("--template", type=Path, default=BUILD/"windows_release_x86_64.exe")
    parser.add_argument("--out", type=Path, required=True)
    args=parser.parse_args()
    build(args.godot.resolve(),args.template.resolve(),args.out.resolve())
