"""Stage an isolated Windows CPU worker using only the pinned local dependencies."""
from pathlib import Path
from importlib.metadata import distribution
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def stage_engine(dst):
    base = Path(sys.base_prefix)
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Run with project Python 3.12")
    dst.mkdir()
    for name in ("python.exe", "pythonw.exe", "python312.dll", "python3.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copyfile(base/name, dst/name)
    (dst/"DLLs").mkdir()
    for p in (base/"DLLs").iterdir():
        if p.suffix.lower() in (".dll", ".pyd") and not p.name.startswith(("_test","_tk","tk","tcl")):
            shutil.copyfile(p, dst/"DLLs"/p.name)
    (dst/"python312._pth").write_text("python312.zip\n.\nDLLs\npackages\n",encoding="ascii")
    with zipfile.ZipFile(dst/"python312.zip","x") as z:
        lib = base/"Lib"
        for p in lib.rglob("*.py"):
            rel = p.relative_to(lib)
            if not set(rel.parts).intersection({"site-packages","test","tests","idlelib","tkinter",
                                               "ensurepip","turtledemo","venv","lib2to3","sitecustomize.py","usercustomize.py"}):
                z.write(p,rel)
    ignore = shutil.ignore_patterns("tests","__pycache__","*.pyc","include","*.pdb")
    packages = dst/"packages"
    for name,version,dirs in [("numpy","2.5.5",["numpy","numpy.libs"]),("pillow","13.0.0",["PIL"]),
                              ("onnxruntime","1.32.0",["onnxruntime/capi"])]:
        dist = distribution(name)
        if dist.version != version:
            raise RuntimeError(name+" version changed")
        for folder in dirs:
            shutil.copytree(dist.locate_file(folder), packages/folder, ignore=ignore)
        if name=="onnxruntime":
            for f in ["__init__.py","LICENSE","Privacy.md","ThirdPartyNotices.txt"]:
                shutil.copyfile(dist.locate_file(name+"/"+f),packages/name/f)
        else:
            shutil.copytree(dist._path/"licenses",dst/"licenses"/name)
    cv = distribution("opencv-python")
    if cv.version != "5.1.0.95":
        raise RuntimeError("OpenCV version changed")
    shutil.copytree(cv.locate_file("cv2"),packages/"cv2",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyi", "data", "samples", "opencv_videoio*.dll"))
    shutil.copyfile(ROOT/"processing/preview_mesh.py",dst/"preview_mesh.py")
    shutil.copyfile(ROOT/"processing/preview_autorig.py",dst/"worker.py")
    for rel in ("models/pose.onnx","models/cpu-extra/dwpose/model.onnx"):
        (dst/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/rel,dst/rel)
    shutil.copyfile(distribution("flatbuffers")._path/"licenses/LICENSE",dst/"models/Apache-2.0.txt")
    (dst/"models/NOTICES.txt").write_text("""Unmodified ONNX models. See Apache-2.0.txt.
DWPose dw-ll_ucoco_384.onnx (DWPose authors, yzd-v)
https://huggingface.co/yzd-v/DWPose/tree/1a7144101628d69ee7a3768d1ee3a094070dc388
MediaPipe Pose Estimation (Google, OpenCV Zoo), pose_estimation_mediapipe_2023mar.onnx
https://github.com/opencv/opencv_zoo/tree/main/models/pose_estimation_mediapipe
""",encoding="ascii")
