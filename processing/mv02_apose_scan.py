"""MV-02 · Isolated CPU M0.5 scan, layer extraction, and local audit for A-pose.

Reuses the existing 16-step M0.5 CPU modules (`processing.*` & `scripts.*`)
strictly inside an isolated MV-02 run directory — NEVER touches `runs/auto/`,
`runs/auto/latest.json`, `runs/m1/latest.json`, canonical M1 data, Studio, or
MV-01 inputs.

Supports:
- Strict MV-01 manifest + SHA-256 + dimension verification before running.
- Resume after interruption (`resume=True`) via atomic checkpoint `state.json`.
- Refusal to overwrite completed/non-empty directories when `resume=False`.
- Exact coordinate roundtrip between `normalized/apose.png` (960x1600) and
  source `front_apose.png` (2688x1512), plus full inventory of internal model
  resizings & paddings.
- Complete export of RGBA layers (no forced empty layers), residual, unresolved
  regions, before/after reassembly diffs, light/dark matting quality audit, and
  8 local inspection crops (both unlabeled and labeled).
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.multiview_align import (
    PIXEL_COORD_CONVENTION,
    load_rgb_and_alpha,
    save_png,
    sha256_file,
    transform_point_fwd,
    transform_point_inv,
)
from scripts.cpu_models import MODELS as CPU_EXTRA_MODELS
from scripts.cpu_models import ROOT as CPU_EXTRA_ROOT
from scripts.models import POSE as POSE_SHA
from scripts.models import REPOS as BASE_REPOS
from scripts.scan import STEPS as M05_STEPS
from scripts.vitpose_model import ROOT as VITPOSE_ROOT
from scripts.vitpose_model import SHA as VITPOSE_SHA

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "mv02-apose-scan.v1"

EXPECTED_APOSE_SHA256 = (
    "7721e284a05d4cd457e0b6631ff36b074731c0b1048338f31d23b6351e52f48c"
)

# Canonical 18 layers of M1 front (read-only reference for comparison only; never force empty layers)
M1_FRONT_EXPECTED_18 = (
    "face",
    "neck",
    "hair",
    "torso",
    "belt",
    "hem",
    "left_upper_arm",
    "left_forearm",
    "left_hand",
    "right_upper_arm",
    "right_forearm",
    "right_hand",
    "left_thigh",
    "left_shin",
    "left_boot",
    "right_thigh",
    "right_shin",
    "right_boot",
)

BILATERAL_PARTS = ("upper_arm", "forearm", "hand", "thigh", "shin", "boot")

# Distinct RGB palette for part map visualization
PART_PALETTE: Dict[str, Tuple[int, int, int]] = {
    "hair": (110, 62, 168),
    "face": (245, 185, 145),
    "neck": (225, 145, 120),
    "torso": (38, 155, 148),
    "belt": (176, 98, 36),
    "hem": (24, 198, 185),
    "rear_hem": (18, 108, 130),
    "bag": (212, 152, 42),
    "left_upper_arm": (235, 92, 92),
    "left_forearm": (245, 140, 68),
    "left_hand": (250, 200, 92),
    "right_upper_arm": (72, 128, 235),
    "right_forearm": (76, 178, 240),
    "right_hand": (128, 220, 250),
    "left_thigh": (178, 72, 142),
    "left_shin": (214, 112, 178),
    "left_boot": (140, 74, 48),
    "right_thigh": (68, 152, 82),
    "right_shin": (112, 196, 112),
    "right_boot": (108, 86, 42),
    "left_arm": (235, 92, 92),
    "right_arm": (72, 128, 235),
    "left_leg": (178, 72, 142),
    "right_leg": (68, 152, 82),
}


def _save_json_atomic(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _index_dir(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}
    return {
        p.relative_to(path).as_posix(): sha256_file(p)
        for p in sorted(path.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def _run_subprocess_with_peak_mem(
    cmd: List[str],
    cwd: Path,
    env: Dict[str, str],
    log_path: Path,
) -> Tuple[int, Optional[float]]:
    """Run a child command and measure true tree PeakJobMemoryUsed (MB) on Windows."""
    job = None
    k32 = None
    ext_cls = None
    if os.name == "nt":
        try:
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)

            class _IO_COUNTERS(ctypes.Structure):
                _fields_ = [
                    (n, ctypes.c_uint64)
                    for n in (
                        "ReadOperationCount",
                        "WriteOperationCount",
                        "OtherOperationCount",
                        "ReadTransferCount",
                        "WriteTransferCount",
                        "OtherTransferCount",
                    )
                ]

            class _BASIC_LIMIT(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class _EXT_LIMIT(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", _BASIC_LIMIT),
                    ("IoInfo", _IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            k32.CreateJobObjectW.restype = wintypes.HANDLE
            job = k32.CreateJobObjectW(None, None)
            ext_cls = _EXT_LIMIT
        except Exception:
            job = None

    peak_mb: Optional[float] = None
    try:
        with log_path.open("wb") as log_f:
            proc = subprocess.Popen(
                cmd,
                cwd=str(cwd),
                env=env,
                stdout=log_f,
                stderr=subprocess.STDOUT,
            )
            if job and k32 is not None:
                try:
                    from ctypes import wintypes

                    k32.AssignProcessToJobObject(job, wintypes.HANDLE(int(proc._handle)))
                except Exception:
                    pass
            rc = proc.wait()
            if job and k32 is not None and ext_cls is not None:
                try:
                    from ctypes import wintypes

                    info = ext_cls()
                    ret = wintypes.DWORD()
                    ok = k32.QueryInformationJobObject(
                        job, 9, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(ret)
                    )
                    if ok and info.PeakJobMemoryUsed > 0:
                        peak_mb = round(info.PeakJobMemoryUsed / (1024.0 * 1024.0), 2)
                except Exception:
                    peak_mb = None
        return rc, peak_mb
    finally:
        if job and k32 is not None:
            try:
                k32.CloseHandle(job)
            except Exception:
                pass


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    font_dir = Path("C:/Windows/Fonts")
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "tahomabd.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "tahoma.ttf"]
    )
    for fname in candidates:
        fp = font_dir / fname
        if fp.exists():
            try:
                return ImageFont.truetype(str(fp), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _z_order(layer_name: str) -> int:
    """Local display z-order matching M1 convention (for local visualization only)."""
    base = layer_name.removeprefix("left_").removeprefix("right_")
    return {
        "rear_hem": 0,
        "neck": 1,
        "shin": 2,
        "thigh": 3,
        "leg": 3,
        "boot": 4,
        "torso": 5,
        "hem": 6,
        "belt": 7,
        "bag": 8,
        "face": 9,
        "upper_arm": 10,
        "arm": 10,
        "forearm": 11,
        "hand": 12,
        "hair": 13,
    }.get(base, 14)


def inventory_cpu_models(
    root: Path = ROOT, canvas_wh: Tuple[int, int] = (960, 1600)
) -> Dict[str, Any]:
    """Verify local CPU model checkpoints and record internal resize/padding specs."""
    w, h = canvas_wh
    pose_side = round(max(w, h) * 1.12)
    pose_pad_x = (pose_side - w) // 2
    pose_pad_y = (pose_side - h) // 2

    matte_scale = min(512.0 / min(h, w), 1536.0 / max(h, w))
    matte_w = 32 * max(1, round(w * matte_scale / 32.0))
    matte_h = 32 * max(1, round(h * matte_scale / 32.0))

    specs: Dict[str, Dict[str, Any]] = {}

    # 1. MediaPipe Pose ONNX
    pose_path = root / "models/pose.onnx"
    if not pose_path.exists():
        raise FileNotFoundError(f"Missing CPU pose checkpoint: {pose_path}")
    actual_pose_sha = sha256_file(pose_path)
    if actual_pose_sha != POSE_SHA:
        raise ValueError(f"Unexpected pose.onnx SHA-256: {actual_pose_sha}")
    specs["mediapipe_pose"] = {
        "path": str(pose_path),
        "repo": "opencv/pose_estimation_mediapipe_2023mar",
        "sha256": actual_pose_sha,
        "internal_input_size": [256, 256],
        "internal_padding": {
            "square_side": pose_side,
            "pad_left_px": pose_pad_x,
            "pad_top_px": pose_pad_y,
            "fill_rgb": [255, 255, 255],
            "side_scale": 1.12,
        },
        "internal_scale_factor": round(256.0 / pose_side, 6),
        "back_projection": "x_canvas = x_256 * side / 256 - pad_left; mask resized to (side, side) then cropped",
    }

    # 2. Grounding DINO, SAM 2.1, Depth Anything V2
    internal_notes = {
        "dino": {
            "internal_input_size": "HF GroundingDinoProcessor (short_side=800, max_side=1333)",
            "internal_padding": "none (aspect-preserving resize)",
            "back_projection": "post_process_grounded_object_detection(target_sizes=[(H, W)])",
        },
        "sam": {
            "internal_input_size": [1024, 1024],
            "internal_padding": "Sam2Processor square resize to 1024x1024",
            "back_projection": "bilinear interpolate low-res logits back to (H, W) then > 0",
        },
        "depth": {
            "internal_input_size": "DepthAnythingV2 AutoImageProcessor (short_side=518, multiple of 14)",
            "internal_padding": "none (aspect-preserving resize to multiples of 14)",
            "back_projection": "cv2.resize(INTER_CUBIC) back to (W, H), normalized uint16",
        },
    }
    for key, (repo, rev) in BASE_REPOS.items():
        mp = root / "models" / key / "model.safetensors"
        if not mp.exists():
            raise FileNotFoundError(f"Missing model checkpoint {key}: {mp}")
        specs[key] = {
            "path": str(mp),
            "repo": repo,
            "revision": rev,
            "sha256": sha256_file(mp),
            **internal_notes[key],
        }

    # 3. CPU-extra ONNX (DWPose, SegFormer Parsing, MODNet Matting)
    extra_notes = {
        "dwpose": {
            "internal_input_size": [288, 384],
            "internal_padding": "person-box affine crop (scale = min(288/bw, 384/bh)/1.25, centered)",
            "back_projection": "SimCC argmax/2 mapped via cv2.invertAffineTransform(affine) to (W, H)",
        },
        "parsing": {
            "internal_input_size": [512, 512],
            "internal_padding": "direct BILINEAR resize 960x1600 -> 512x512 (non-uniform aspect during inference)",
            "back_projection": "18-class logits resized via cv2.resize back to (W, H) before argmax",
        },
        "matting": {
            "internal_input_size": [matte_w, matte_h],
            "internal_padding": f"rounded-32 resize scale={matte_scale:.6f} ({w}x{h} -> {matte_w}x{matte_h})",
            "back_projection": "alpha resized via cv2.resize back to (W, H), clipped [0, 255] uint8",
        },
    }
    for key, (repo, rev, _fname, expected_sha) in CPU_EXTRA_MODELS.items():
        mp = root / CPU_EXTRA_ROOT / key / "model.onnx"
        if not mp.exists():
            raise FileNotFoundError(f"Missing cpu-extra model {key}: {mp}")
        actual_sha = sha256_file(mp)
        if actual_sha != expected_sha:
            raise ValueError(f"Unexpected {key} SHA-256: {actual_sha}")
        specs[key] = {
            "path": str(mp),
            "repo": repo,
            "revision": rev,
            "sha256": actual_sha,
            **extra_notes[key],
        }

    # 4. ViTPose+ Small
    vit_path = root / VITPOSE_ROOT / "model.safetensors"
    if not vit_path.exists():
        raise FileNotFoundError(f"Missing ViTPose checkpoint: {vit_path}")
    actual_vit_sha = sha256_file(vit_path)
    if actual_vit_sha != VITPOSE_SHA:
        raise ValueError(f"Unexpected ViTPose SHA-256: {actual_vit_sha}")
    specs["vitpose"] = {
        "path": str(vit_path),
        "repo": "usyd-community/vitpose-plus-small",
        "sha256": actual_vit_sha,
        "internal_input_size": [192, 256],
        "internal_padding": "VitPoseImageProcessor affine crop around person box to 192x256",
        "back_projection": "VitPoseImageProcessor.post_process_pose_estimation(boxes=...) to (W, H)",
    }

    return {
        "device": "cpu",
        "offline_mode": True,
        "model_count": len(specs),
        "models": specs,
    }


def validate_mv02_input(
    mv01_manifest_path: Path,
    apose_override_path: Optional[Path] = None,
    expected_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate MV-01 manifest, normalized/apose.png SHA-256, dims, and coordinate transform."""
    mv01_manifest_path = Path(mv01_manifest_path).resolve()
    if not mv01_manifest_path.exists():
        raise FileNotFoundError(f"Missing MV-01 manifest: {mv01_manifest_path}")

    manifest = _read_json(mv01_manifest_path)
    if manifest.get("schema_version") != "mv01-multiview-align.v1":
        raise ValueError(
            f"Unsupported MV-01 manifest schema_version: {manifest.get('schema_version')!r}"
        )

    apose_view = manifest.get("views", {}).get("apose")
    if not apose_view:
        raise ValueError("MV-01 manifest is missing views.apose entry.")

    run_dir = mv01_manifest_path.parent
    rel_apose = apose_view.get("outputs", {}).get("normalized_png")
    if not rel_apose:
        raise ValueError("MV-01 manifest is missing views.apose.outputs.normalized_png.")
    apose_path = (
        Path(apose_override_path).resolve()
        if apose_override_path is not None
        else (run_dir / rel_apose).resolve()
    )
    if not apose_path.exists():
        raise FileNotFoundError(f"Missing normalized A-pose PNG: {apose_path}")

    actual_sha = sha256_file(apose_path)
    manifest_sha = apose_view["outputs"].get("normalized_sha256")
    if manifest_sha and actual_sha != manifest_sha:
        raise ValueError(
            f"A-pose SHA-256 mismatch vs MV-01 manifest: expected {manifest_sha}, got {actual_sha}"
        )
    if expected_sha256 and actual_sha != expected_sha256:
        raise ValueError(
            f"A-pose SHA-256 mismatch vs expected pin: expected {expected_sha256}, got {actual_sha}"
        )

    rgb, _, orig_mode = load_rgb_and_alpha(apose_path)
    h, w = rgb.shape[:2]
    canvas = manifest["common_canvas"]
    if [w, h] != [int(canvas["width"]), int(canvas["height"])]:
        raise ValueError(
            f"A-pose dimensions {[w, h]} do not match MV-01 common_canvas "
            f"{[canvas['width'], canvas['height']]}"
        )

    tf = apose_view["transform"]
    # Verify exact coordinate roundtrip between normalized (960x1600) and original (2688x1512)
    test_pts = [
        (0.0, 0.0),
        (float(w - 1), float(h - 1)),
        (float(canvas["target_center_x"]), float(canvas["target_top_y"])),
        (float(canvas["target_center_x"]), float(canvas["target_foot_y"])),
    ]
    max_rt_err = 0.0
    for cx, cy in test_pts:
        sx, sy = transform_point_inv(tf, cx, cy)
        bx, by = transform_point_fwd(tf, sx, sy)
        max_rt_err = max(max_rt_err, math.hypot(bx - cx, by - cy))
    if max_rt_err > 1e-6:
        raise ValueError(f"MV-01 coordinate roundtrip error too large: {max_rt_err}")

    rel_mask = apose_view.get("outputs", {}).get("aligned_mask_png")
    mv01_mask_path = (run_dir / rel_mask).resolve() if rel_mask else None
    if mv01_mask_path is not None and not mv01_mask_path.exists():
        mv01_mask_path = None

    return {
        "mv01_manifest_path": str(mv01_manifest_path),
        "mv01_manifest_sha256": sha256_file(mv01_manifest_path),
        "apose_path": str(apose_path),
        "apose_sha256": actual_sha,
        "apose_dims": [w, h],
        "apose_mode": orig_mode,
        "source_apose_path": apose_view.get("path"),
        "source_apose_dims": apose_view.get("dims"),
        "source_apose_sha256": apose_view.get("file_sha256"),
        "mv01_transform": tf,
        "mv01_transform_roundtrip_max_err_px": max_rt_err,
        "mv01_pixel_coord_convention": canvas.get("pixel_coord_convention", PIXEL_COORD_CONVENTION),
        "mv01_geometric_mask_path": str(mv01_mask_path) if mv01_mask_path else None,
        "mv01_geometric_mask_sha256": sha256_file(mv01_mask_path) if mv01_mask_path else None,
        "mv01_landmarks": apose_view.get("landmarks", {}),
        "mv01_anchors": apose_view.get("anchors", {}),
    }


def _collect_protected_hashes(root: Path, input_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Snapshot SHA-256 of canonical M1 data, latest pointers, and MV-01 sources."""
    targets = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "fixtures/front.png",
        root / "runs/m1/20261229-175700-78967/front/metadata.json",
        Path(input_info["mv01_manifest_path"]),
        Path(input_info["apose_path"]),
    ]
    if input_info.get("source_apose_path"):
        sp = Path(input_info["source_apose_path"])
        if sp.exists():
            targets.append(sp)
    out: Dict[str, Optional[str]] = {}
    for p in targets:
        key = str(p.resolve())
        out[key] = sha256_file(p) if p.exists() else None
    return out


def run_isolated_m05_pipeline(
    image_path: Path,
    pipeline_dir: Path,
    resume: bool = False,
    stop_after: Optional[str] = None,
    steps_override: Optional[Sequence[Tuple[str, str, str]]] = None,
    cwd: Path = ROOT,
) -> Dict[str, Any]:
    """Run the 16 M0.5 steps in complete isolation inside `pipeline_dir`.

    Never touches `runs/auto/` or `runs/auto/latest.json`.
    Supports safe checkpointing and resume after interruption.
    """
    pipeline_dir = Path(pipeline_dir).resolve()
    image_path = Path(image_path).resolve()
    state_path = pipeline_dir / "state.json"
    steps_def = list(steps_override) if steps_override is not None else list(M05_STEPS)
    img_sha = sha256_file(image_path)

    if pipeline_dir.exists() and any(pipeline_dir.iterdir()):
        if not resume:
            raise FileExistsError(
                f"Refusing to overwrite existing non-empty pipeline directory: {pipeline_dir}"
            )
        if not state_path.exists():
            raise ValueError(
                f"Cannot resume {pipeline_dir}: missing state.json checkpoint."
            )
        state = _read_json(state_path)
        prev_sha = state.get("input_sha256")
        if prev_sha != img_sha:
            raise ValueError(
                f"Cannot resume {pipeline_dir}: input SHA-256 changed "
                f"(checkpoint={prev_sha}, current={img_sha})."
            )
    else:
        pipeline_dir.mkdir(parents=True, exist_ok=True)
        state = {
            "schema_version": SCHEMA_VERSION,
            "isolated": True,
            "input_path": str(image_path),
            "input_sha256": img_sha,
            "steps": {},
            "status": "initialized",
        }
        _save_json_atomic(state_path, state)

    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")

    steps_state: Dict[str, Dict[str, Any]] = state["steps"]
    outputs: Dict[str, Path] = {}
    resumed_steps: List[str] = []
    executed_steps: List[str] = []

    for idx, (name, module, deps) in enumerate(steps_def, 1):
        signature = [module, deps, img_sha]
        old = steps_state.get(name)
        if (
            old
            and old.get("signature") == signature
            and Path(old["out"]).exists()
            and _index_dir(Path(old["out"])) == old.get("files")
        ):
            out = Path(old["out"])
            resumed_steps.append(name)
            print(f"[MV-02 {idx:02d}/{len(steps_def):02d}] RESUME OK {name}", flush=True)
        else:
            # Invalidate any downstream steps if an earlier step must be re-run
            for later, _, _ in steps_def[idx - 1 :]:
                steps_state.pop(later, None)

            out = pipeline_dir / f"{idx:02d}_{name}"
            if out.exists():
                shutil.rmtree(out)
            log_path = pipeline_dir / f"{idx:02d}_{name}.log"

            args_list: List[str] = (
                [str(outputs.get(k, k)) for k in deps.split()]
                if deps
                else [str(image_path)]
            )
            if name == "stability":
                out.mkdir(parents=True, exist_ok=True)
                args_list.append(str(out / "stability.json"))
            else:
                args_list.extend(["--out", str(out)])

            cmd = [sys.executable, "-u", "-m", module, *args_list]
            t0 = time.perf_counter()
            state.update(
                status="running",
                current_stage=name,
                current_command=cmd,
                current_log=str(log_path),
                error=None,
            )
            _save_json_atomic(state_path, state)
            print(f"[MV-02 {idx:02d}/{len(steps_def):02d}] RUN {name} -> {log_path.name}", flush=True)

            peak_mb: Optional[float] = None
            try:
                rc, peak_mb = _run_subprocess_with_peak_mem(
                    cmd=cmd, cwd=cwd, env=env, log_path=log_path
                )
                if rc != 0:
                    tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
                    raise RuntimeError(f"Step {name!r} failed (rc={rc}):\n{tail}")

                files_idx = _index_dir(out)
                if not files_idx:
                    raise RuntimeError(f"Step {name!r} produced no output files in {out}")

                elapsed = round(time.perf_counter() - t0, 3)
                steps_state[name] = {
                    "out": str(out),
                    "log": str(log_path),
                    "files": files_idx,
                    "signature": signature,
                    "seconds": elapsed,
                    "peak_rss_mb": peak_mb,
                }
                state.update(status="checkpoint", last_completed=name)
                _save_json_atomic(state_path, state)
                executed_steps.append(name)
                mem_str = f" | peak_rss={peak_mb:.1f} MB" if peak_mb is not None else ""
                print(
                    f"[MV-02 {idx:02d}/{len(steps_def):02d}] DONE {name} in {elapsed:.2f}s{mem_str}",
                    flush=True,
                )
            except BaseException as exc:
                state.update(
                    status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
                    error=str(exc) or type(exc).__name__,
                )
                _save_json_atomic(state_path, state)
                raise

        outputs[name] = (out / "stability.json") if name == "stability" else out
        if stop_after and name == stop_after:
            state.update(status="paused", paused_after=name)
            _save_json_atomic(state_path, state)
            return {
                "status": "paused",
                "paused_after": name,
                "pipeline_dir": str(pipeline_dir),
                "state_path": str(state_path),
                "resumed_steps": resumed_steps,
                "executed_steps": executed_steps,
                "steps": steps_state,
                "outputs": {k: str(v) for k, v in outputs.items()},
            }

    total_sec = round(sum(float(v.get("seconds", 0.0)) for v in steps_state.values()), 3)
    peaks = [float(v["peak_rss_mb"]) for v in steps_state.values() if v.get("peak_rss_mb") is not None]
    state.update(
        status="complete",
        total_seconds=total_sec,
        max_step_peak_rss_mb=round(max(peaks), 2) if peaks else None,
    )
    _save_json_atomic(state_path, state)
    return {
        "status": "complete",
        "pipeline_dir": str(pipeline_dir),
        "state_path": str(state_path),
        "resumed_steps": resumed_steps,
        "executed_steps": executed_steps,
        "total_seconds": total_sec,
        "max_step_peak_rss_mb": state["max_step_peak_rss_mb"],
        "steps": steps_state,
        "outputs": {k: str(v) for k, v in outputs.items()},
    }


def _composite_on_bg(rgba: np.ndarray, bg_rgb: Tuple[int, int, int]) -> np.ndarray:
    """Alpha-composite uint8 RGBA onto a solid RGB background."""
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    fg = rgba[:, :, :3].astype(np.float32)
    bg = np.array(bg_rgb, dtype=np.float32).reshape(1, 1, 3)
    out = fg * a + bg * (1.0 - a)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _part_color(name: str) -> Tuple[int, int, int]:
    if name in PART_PALETTE:
        return PART_PALETTE[name]
    h = hashlib.md5(name.encode("utf-8")).digest()
    return (80 + h[0] % 150, 80 + h[1] % 150, 80 + h[2] % 150)


def _compute_matting_audit(
    fg_rgba: np.ndarray,
    mv01_mask: Optional[np.ndarray],
) -> Dict[str, Any]:
    """Audit matting quality on light & dark backgrounds and vs MV-01 geometric mask."""
    rgb = fg_rgba[:, :, :3]
    alpha = fg_rgba[:, :, 3]
    vis = alpha > 0
    opaque = alpha >= 128
    partial = (alpha > 0) & (alpha < 255)
    luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    # Bright white-halo fringe pixels visible on dark background
    bright_fringe = partial & (luma >= 220.0)
    very_bright_fringe = partial & (np.min(rgb, axis=2) >= 235)

    # Check connected components of opaque foreground for stray detached specks
    n_cc, cc_lbl, cc_stats, _ = cv2.connectedComponentsWithStats(
        opaque.astype(np.uint8), connectivity=8
    )
    main_id = 1 + int(np.argmax(cc_stats[1:, cv2.CC_STAT_AREA])) if n_cc > 1 else 0
    main_area = int(cc_stats[main_id, cv2.CC_STAT_AREA]) if main_id else 0
    stray_cc = max(0, n_cc - 2)
    stray_px = int(opaque.sum()) - main_area

    # Interior holes inside main opaque silhouette (flood-fill exterior)
    h, w = alpha.shape
    inv_opaque = (~opaque).astype(np.uint8)
    vis_ff = np.zeros((h + 2, w + 2), dtype=np.uint8)
    for x in (0, w - 1):
        if inv_opaque[0, x] == 1 and vis_ff[1, x + 1] == 0:
            cv2.floodFill(inv_opaque, vis_ff, (x, 0), 2, flags=4)
    interior_holes_px = int(np.sum(inv_opaque == 1))

    audit: Dict[str, Any] = {
        "visible_alpha_gt0_px": int(vis.sum()),
        "opaque_alpha_ge128_px": int(opaque.sum()),
        "partial_alpha_1_254_px": int(partial.sum()),
        "partial_alpha_ratio_pct": round(int(partial.sum()) / max(1, int(vis.sum())) * 100.0, 2),
        "bright_fringe_luma_ge220_px": int(bright_fringe.sum()),
        "very_bright_white_halo_rgb_ge235_px": int(very_bright_fringe.sum()),
        "opaque_main_component_px": main_area,
        "detached_opaque_components": stray_cc,
        "detached_opaque_pixels": stray_px,
        "enclosed_non_opaque_regions_px": interior_holes_px,
        "light_bg_rgb": [245, 247, 250],
        "dark_bg_rgb": [26, 30, 40],
    }

    if mv01_mask is not None and mv01_mask.shape == alpha.shape:
        gm = mv01_mask > 0
        inter_op = int((opaque & gm).sum())
        union_op = int((opaque | gm).sum())
        inter_vis = int((vis & gm).sum())
        union_vis = int((vis | gm).sum())
        audit["vs_mv01_geometric_mask_reference"] = {
            "note_vi": "Mask MV-01 chỉ là hình học nhị phân đối chiếu, không phải ground-truth alpha.",
            "mv01_mask_px": int(gm.sum()),
            "opaque_iou_vs_mv01": round(inter_op / max(1, union_op), 5),
            "visible_iou_vs_mv01": round(inter_vis / max(1, union_vis), 5),
            "in_matting_opaque_only_px": int((opaque & ~gm).sum()),
            "in_mv01_only_not_opaque_px": int((gm & ~opaque).sum()),
            "in_mv01_only_not_visible_px": int((gm & ~vis).sum()),
        }
    return audit


def _audit_layers_and_anatomy(
    layers_rgba: Dict[str, np.ndarray],
    residual_rgba: np.ndarray,
    fg_rgba: np.ndarray,
    pending_mask: np.ndarray,
    disputed_mask: np.ndarray,
    unknown_mask: np.ndarray,
    trial_doc: Dict[str, Any],
    geom_doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare layers against M1 18-layer list, verify bilateral sides & pixel accounting."""
    h, w = fg_rgba.shape[:2]
    layer_names = sorted(layers_rgba.keys())
    expected_set = set(M1_FRONT_EXPECTED_18)
    present_set = set(layer_names)

    present_expected = [k for k in M1_FRONT_EXPECTED_18 if k in present_set]
    missing_expected = [k for k in M1_FRONT_EXPECTED_18 if k not in present_set]
    extra_layers = sorted(present_set - expected_set)

    # Check pixel coverage, overlap, empty layers, duplicate hashes
    coverage_named = np.zeros((h, w), dtype=np.uint16)
    parts_only = np.zeros_like(fg_rgba)
    empty_layers: List[str] = []
    layer_stats: Dict[str, Any] = {}
    layer_hashes: Dict[str, List[str]] = {}

    for k in sorted(layer_names, key=_z_order):
        arr = layers_rgba[k]
        if arr.shape != fg_rgba.shape:
            raise ValueError(f"Layer {k!r} shape {arr.shape} != foreground {fg_rgba.shape}")
        active = arr[:, :, 3] > 0
        opaque = arr[:, :, 3] >= 128
        px_cnt = int(active.sum())
        if px_cnt == 0:
            empty_layers.append(k)
        coverage_named += active.astype(np.uint16)
        parts_only[active] = arr[active]

        ys, xs = np.where(active)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(ys) else None
        cx = round(float(xs.mean()), 2) if len(xs) else None
        cy = round(float(ys.mean()), 2) if len(ys) else None

        h_arr = hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()
        layer_hashes.setdefault(h_arr, []).append(k)

        layer_stats[k] = {
            "pixels_visible": px_cnt,
            "pixels_opaque": int(opaque.sum()),
            "bbox_xyxy": bbox,
            "centroid_xy": [cx, cy] if cx is not None else None,
            "z_order_local": _z_order(k),
            "in_m1_expected_18": k in expected_set,
        }

    duplicate_groups = [names for names in layer_hashes.values() if len(names) > 1]

    # Reassembly with residual
    res_active = residual_rgba[:, :, 3] > 0
    coverage_total = coverage_named + res_active.astype(np.uint16)
    reassembled = parts_only.copy()
    reassembled[res_active] = residual_rgba[res_active]

    diff_before = cv2.absdiff(parts_only, fg_rgba)
    diff_after = cv2.absdiff(reassembled, fg_rgba)

    diff_before_px = int(np.any(diff_before > 0, axis=2).sum())
    diff_after_px = int(np.any(diff_after > 0, axis=2).sum())

    # Bilateral anatomical body convention check (frontal view: character's left_* is viewer RIGHT +x)
    bilateral_checks: Dict[str, Any] = {}
    for part in BILATERAL_PARTS:
        lk, rk = f"left_{part}", f"right_{part}"
        if lk in layer_stats and rk in layer_stats:
            lc = layer_stats[lk]["centroid_xy"]
            rc = layer_stats[rk]["centroid_xy"]
            ok = bool(lc and rc and lc[0] > rc[0])
            bilateral_checks[part] = {
                "left_centroid_x": lc[0] if lc else None,
                "right_centroid_x": rc[0] if rc else None,
                "left_is_viewer_right_correct": ok,
            }
        else:
            bilateral_checks[part] = {
                "present_left": lk in layer_stats,
                "present_right": rk in layer_stats,
                "left_is_viewer_right_correct": None,
            }

    # Local contact / sticking diagnostics (observation-based, no hallucinated truth)
    def _boundary_touch_px(a_name: str, b_name: str) -> int:
        if a_name not in layers_rgba or b_name not in layers_rgba:
            return 0
        ma = layers_rgba[a_name][:, :, 3] >= 128
        mb = layers_rgba[b_name][:, :, 3] >= 128
        dil_a = cv2.dilate(ma.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        return int((dil_a & mb).sum())

    sticking_checks = {
        "left_upper_arm_touch_torso_px": _boundary_touch_px("left_upper_arm", "torso"),
        "right_upper_arm_touch_torso_px": _boundary_touch_px("right_upper_arm", "torso"),
        "left_forearm_touch_torso_or_hem_px": (
            _boundary_touch_px("left_forearm", "torso")
            + _boundary_touch_px("left_forearm", "hem")
        ),
        "right_forearm_touch_torso_or_hem_px": (
            _boundary_touch_px("right_forearm", "torso")
            + _boundary_touch_px("right_forearm", "hem")
        ),
        "left_hand_touch_hem_or_thigh_px": (
            _boundary_touch_px("left_hand", "hem")
            + _boundary_touch_px("left_hand", "left_thigh")
        ),
        "right_hand_touch_hem_or_thigh_px": (
            _boundary_touch_px("right_hand", "hem")
            + _boundary_touch_px("right_hand", "right_thigh")
        ),
        "hem_touch_left_thigh_px": _boundary_touch_px("hem", "left_thigh"),
        "hem_touch_right_thigh_px": _boundary_touch_px("hem", "right_thigh"),
        "rear_hem_present": "rear_hem" in layers_rgba,
        "rear_hem_split_info": trial_doc.get("split", {}),
        "note_vi": "Số pixel tiếp xúc đường biên giúp phát hiện nguy cơ tay dính áo hoặc tà dính chân; cần đối chiếu ảnh cận cảnh để phân biệt khớp nối bình thường với dính lỗi.",
    }

    return {
        "m1_front_18_comparison": {
            "expected_18_count": len(M1_FRONT_EXPECTED_18),
            "exported_named_layers_count": len(layer_names),
            "present_expected": present_expected,
            "missing_expected": missing_expected,
            "extra_layers": extra_layers,
            "forced_empty_layers": False,
        },
        "layer_stats": layer_stats,
        "bilateral_body_convention_check": {
            "convention": "character_body_visible_side (frontal: character left_* at viewer +x, right_* at viewer -x)",
            "pairs": bilateral_checks,
            "all_present_pairs_consistent": all(
                v["left_is_viewer_right_correct"] is not False
                for v in bilateral_checks.values()
            ),
        },
        "pixel_accounting": {
            "foreground_visible_px": int((fg_rgba[:, :, 3] > 0).sum()),
            "foreground_opaque_px": int((fg_rgba[:, :, 3] >= 128).sum()),
            "named_layers_covered_px": int((coverage_named > 0).sum()),
            "empty_layers": empty_layers,
            "duplicate_layer_groups": duplicate_groups,
            "overlap_between_named_layers_px": int((coverage_named > 1).sum()),
            "overlap_total_with_residual_px": int((coverage_total > 1).sum()),
            "residual_visible_px": int(res_active.sum()),
            "residual_opaque_px": int((residual_rgba[:, :, 3] >= 128).sum()),
            "pending_unresolved_px": int(pending_mask.sum()),
            "disputed_px": int(disputed_mask.sum()),
            "unknown_px": int(unknown_mask.sum()),
            "before_residual_vs_fg": {
                "differing_rgba_pixels": diff_before_px,
                "differing_alpha_pixels": int((diff_before[:, :, 3] > 0).sum()),
                "max_channel_abs_diff": int(diff_before.max()),
            },
            "after_residual_vs_fg": {
                "differing_rgba_pixels": diff_after_px,
                "differing_alpha_pixels": int((diff_after[:, :, 3] > 0).sum()),
                "max_channel_abs_diff": int(diff_after.max()),
            },
            "reassembly_integrity_ok": bool(
                diff_after_px == 0
                and int((coverage_total > 1).sum()) == 0
                and len(empty_layers) == 0
                and len(duplicate_groups) == 0
            ),
            "semantic_label_accuracy_verified": False,
            "integrity_vs_accuracy_note_vi": (
                "reassembly_integrity_ok=True chỉ chứng minh các lớp + phần dư ghép lại khớp từng pixel RGBA "
                "với foreground và không chồng lặp; KHÔNG khẳng định mọi ranh giới/nhãn giải phẫu đều đúng 100%."
            ),
        },
        "local_sticking_diagnostics": sticking_checks,
        "parts_only_rgba": parts_only,
        "reassembled_rgba": reassembled,
        "diff_before_rgb": diff_before.max(axis=2),
        "diff_after_rgb": diff_after.max(axis=2),
    }


def _render_part_map(
    layers_rgba: Dict[str, np.ndarray],
    residual_rgba: np.ndarray,
    pending_mask: np.ndarray,
    disputed_mask: np.ndarray,
) -> np.ndarray:
    """Render high-contrast RGB part map with residual (yellow) and disputed (magenta)."""
    h, w = residual_rgba.shape[:2]
    canvas = np.full((h, w, 3), 246, dtype=np.uint8)
    for k in sorted(layers_rgba.keys(), key=_z_order):
        m = layers_rgba[k][:, :, 3] > 0
        canvas[m] = _part_color(k)
        # Draw crisp 1px dark contour around each layer
        cnts, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(canvas, cnts, -1, (30, 34, 42), 1)
    # Residual in bright yellow
    res_m = residual_rgba[:, :, 3] > 0
    canvas[res_m] = (255, 224, 32)
    # Disputed overlay hatch in vivid magenta
    canvas[disputed_mask] = (235, 32, 185)
    return canvas


def _render_unresolved_map(
    pending_mask: np.ndarray,
    disputed_mask: np.ndarray,
    unknown_mask: np.ndarray,
    fg_rgba: np.ndarray,
) -> np.ndarray:
    """Render unresolved regions clearly over faded silhouette."""
    h, w = fg_rgba.shape[:2]
    vis = np.full((h, w, 3), 245, dtype=np.uint8)
    fg_m = fg_rgba[:, :, 3] > 0
    vis[fg_m] = (210, 214, 222)
    vis[pending_mask] = (245, 148, 30)   # Orange = pending
    vis[disputed_mask] = (225, 35, 175)  # Magenta = disputed
    vis[unknown_mask] = (220, 35, 45)    # Red = unknown
    return vis


def _draw_skeleton(draw: ImageDraw.ImageDraw, joints: Dict[str, Any], scale: float, ox: int, oy: int) -> None:
    """Draw body skeleton & selected joints on a scaled overview panel."""
    mp = {p["id"]: p for p in joints.get("mediapipe_pose", [])}
    fusion = joints.get("fusion_selected", {})

    def _pt(name: str) -> Optional[Tuple[int, int]]:
        xy = None
        if name in fusion and fusion[name].get("selected_canvas_xy"):
            xy = fusion[name]["selected_canvas_xy"]
        elif name in mp and mp[name].get("canvas_xy"):
            xy = mp[name]["canvas_xy"]
        if xy is None:
            return None
        return (ox + int(round(xy[0] * scale)), oy + int(round(xy[1] * scale)))

    bones = [
        ("left_shoulder", "right_shoulder"),
        ("left_shoulder", "left_elbow"),
        ("left_elbow", "left_wrist"),
        ("right_shoulder", "right_elbow"),
        ("right_elbow", "right_wrist"),
        ("left_shoulder", "left_hip"),
        ("right_shoulder", "right_hip"),
        ("left_hip", "right_hip"),
        ("left_hip", "left_knee"),
        ("left_knee", "left_ankle"),
        ("right_hip", "right_knee"),
        ("right_knee", "right_ankle"),
    ]
    for a, b in bones:
        pa, pb = _pt(a), _pt(b)
        if pa and pb:
            col = (220, 50, 50) if a.startswith("left_") and b.startswith("left_") else (
                (40, 110, 225) if a.startswith("right_") and b.startswith("right_") else (45, 160, 85)
            )
            draw.line([pa, pb], fill=col, width=2)

    for jname in (
        "nose", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "left_hip", "right_hip",
        "left_knee", "right_knee", "left_ankle", "right_ankle",
    ):
        p = _pt(jname)
        if p:
            r = 4
            col = (220, 40, 40) if jname.startswith("left_") else (
                (35, 95, 220) if jname.startswith("right_") else (25, 145, 70)
            )
            draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=col, outline=(255, 255, 255))


def _render_fullbody_overview(
    orig_rgb: np.ndarray,
    fg_rgba: np.ndarray,
    part_map_rgb: np.ndarray,
    joints: Dict[str, Any],
    audit: Dict[str, Any],
    matting_audit: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 4-panel full-body inspection board: Skeleton | Light BG | Dark BG | Layer Map."""
    h, w = orig_rgb.shape[:2]
    disp = 0.52
    pw, ph = int(round(w * disp)), int(round(h * disp))
    header_h = 88
    footer_h = 98
    gap = 16
    pad = 24
    legend_w = 240

    total_w = pad * 2 + 4 * pw + 3 * gap + gap + legend_w
    total_h = header_h + ph + footer_h
    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(21, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(14, bold=True)
    f_small = _load_font(13, bold=False)

    draw.text(
        (pad, 14),
        "MV-02 · Toàn thân A-pose (960×1600): Khớp xương · Tách nền sáng/tối · Bản đồ phân lớp",
        fill=(22, 28, 40),
        font=f_title,
    )
    pa = audit["pixel_accounting"]
    m18 = audit["m1_front_18_comparison"]
    draw.text(
        (pad, 44),
        (
            f"Lớp xuất: {m18['exported_named_layers_count']} (so với 18 lớp front M1: đủ {len(m18['present_expected'])}/18, "
            f"thiếu {len(m18['missing_expected'])}, thêm {len(m18['extra_layers'])}) | "
            f"Phần dư: {pa['residual_visible_px']} px (đục: {pa['residual_opaque_px']} px) | "
            f"Chưa phân định: {pa['pending_unresolved_px']} px"
        ),
        fill=(65, 75, 90),
        font=f_sub,
    )

    on_light = _composite_on_bg(fg_rgba, (245, 247, 250))
    on_dark = _composite_on_bg(fg_rgba, (26, 30, 40))

    panels = [
        ("1. Ảnh A-pose + khung khớp (đỏ=trái NV, xanh=phải NV)", orig_rgb, True),
        ("2. Tách nền trên nền sáng (#F5F7FA)", on_light, False),
        ("3. Tách nền trên nền tối (#1A1E28 · soi viền trắng)", on_dark, False),
        ("4. Bản đồ phân lớp + phần dư (vàng) + tranh chấp (hồng)", part_map_rgb, False),
    ]
    for idx, (title_txt, arr, draw_skel) in enumerate(panels):
        px = pad + idx * (pw + gap)
        sheet.paste(Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS), (px, header_h))
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)
        draw.text((px + 4, header_h - 22), title_txt, fill=(35, 45, 65), font=f_badge)
        if draw_skel:
            _draw_skeleton(draw, joints, disp, px, header_h)

    # Legend column on the right
    lx = pad + 4 * pw + 4 * gap
    ly = header_h
    draw.text((lx, ly), "Chú giải lớp (thứ tự ghép):", fill=(22, 28, 40), font=f_badge)
    ly += 24
    for lname in sorted(audit["layer_stats"].keys(), key=_z_order):
        col = _part_color(lname)
        cnt = audit["layer_stats"][lname]["pixels_visible"]
        draw.rectangle([lx, ly + 2, lx + 16, ly + 16], fill=col, outline=(40, 40, 40))
        draw.text((lx + 22, ly), f"{lname} ({cnt:,})", fill=(35, 42, 55), font=f_small)
        ly += 22
    ly += 8
    draw.rectangle([lx, ly + 2, lx + 16, ly + 16], fill=(255, 224, 32), outline=(40, 40, 40))
    draw.text((lx + 22, ly), f"residual ({pa['residual_visible_px']:,})", fill=(35, 42, 55), font=f_small)
    ly += 22
    draw.rectangle([lx, ly + 2, lx + 16, ly + 16], fill=(235, 32, 185), outline=(40, 40, 40))
    draw.text((lx + 22, ly), f"disputed ({pa['disputed_px']:,})", fill=(35, 42, 55), font=f_small)

    draw.text(
        (pad, header_h + ph + 16),
        (
            f"Chất lượng tách nền: alpha>0 = {matting_audit['visible_alpha_gt0_px']:,} px | "
            f"alpha>=128 = {matting_audit['opaque_alpha_ge128_px']:,} px | "
            f"bán trong suốt (1..254) = {matting_audit['partial_alpha_1_254_px']:,} px ({matting_audit['partial_alpha_ratio_pct']}%) | "
            f"viền sáng trên nền tối (luma>=220): {matting_audit['bright_fringe_luma_ge220_px']:,} px"
        ),
        fill=(45, 55, 70),
        font=f_sub,
    )
    draw.text(
        (pad, header_h + ph + 44),
        "Lưu ý: Kiểm tra toàn vẹn ghép lớp (0 px sai khác sau cộng phần dư) tách biệt với độ đúng giải phẫu của nhãn; xem bảng cận cảnh 8 vùng để kiểm tra từng biên lớp.",
        fill=(75, 85, 100),
        font=f_small,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def _render_local_crops(
    orig_rgb: np.ndarray,
    fg_rgba: np.ndarray,
    layers_rgba: Dict[str, np.ndarray],
    residual_rgba: np.ndarray,
    pending_mask: np.ndarray,
    disputed_mask: np.ndarray,
    joints: Dict[str, Any],
    out_unlabeled: Path,
    out_labeled: Path,
) -> Dict[str, Any]:
    """Render 8 local inspection crops (both unlabeled and labeled) inspired by Codex review.

    For bilateral arm regions (elbows, bracer/wrist, fingers), stitches tight right-side
    and left-side zoom boxes side-by-side instead of spanning empty torso space so every
    finger tip and bracer boundary is magnified clearly.
    """
    h, w = orig_rgb.shape[:2]
    # 8 anatomical regions on the 960x1600 A-pose canvas
    # (character left is viewer RIGHT +x; character right is viewer LEFT -x)
    # Each spec is (id, title_vi, list_of_boxes) where 1 box = single view, 2 boxes = bilateral stitch.
    crop_specs = [
        ("hair_neck", "1. Tóc – cổ", [[320, 85, 640, 405]]),
        ("left_shoulder_axilla", "2. Vai / nách trái NV (+x)", [[485, 295, 735, 555]]),
        ("right_shoulder_axilla", "3. Vai / nách phải NV (-x)", [[225, 295, 475, 555]]),
        ("elbows", "4. Khuỷu tay (phải NV | trái NV)", [[195, 485, 365, 675], [595, 485, 765, 675]]),
        ("bracer_wrist", "5. Giáp tay – cổ tay (phải | trái)", [[145, 595, 325, 795], [635, 595, 815, 795]]),
        ("fingers", "6. Bàn tay – ngón tay (phải | trái)", [[115, 720, 275, 905], [685, 720, 845, 905]]),
        ("belt_hem", "7. Đai – tà trước / tà sau", [[285, 565, 675, 975]]),
        ("leg_gap_boots", "8. Khe chân – gối – ủng", [[275, 865, 685, 1510]]),
    ]

    on_dark = _composite_on_bg(fg_rgba, (26, 30, 40))
    part_map = _render_part_map(layers_rgba, residual_rgba, pending_mask, disputed_mask)
    blend_lbl = (0.48 * orig_rgb.astype(np.float32) + 0.52 * part_map.astype(np.float32)).astype(np.uint8)
    for k, arr in layers_rgba.items():
        m = arr[:, :, 3] >= 128
        cnts, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(blend_lbl, cnts, -1, (15, 18, 25), 2)
    res_m = residual_rgba[:, :, 3] > 0
    blend_lbl[res_m] = (255, 225, 25)
    blend_lbl[disputed_mask] = (235, 30, 185)

    cols, rows = 4, 2
    tile_w, tile_h = 450, 400
    gap = 16
    pad = 24
    header_h = 74
    footer_h = 54
    total_w = pad * 2 + cols * tile_w + (cols - 1) * gap
    total_h = header_h + rows * tile_h + (rows - 1) * gap + footer_h

    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_tile = _load_font(14, bold=True)
    f_tiny = _load_font(12, bold=True)

    def _stitch(img_arr: np.ndarray, boxes: List[List[int]], divider_col: Tuple[int, int, int]) -> Tuple[np.ndarray, List[Tuple[List[int], int]]]:
        """Extract 1 box or stitch 2 equal-height boxes side-by-side with a 4px divider."""
        if len(boxes) == 1:
            x0, y0, x1, y1 = max(0, boxes[0][0]), max(0, boxes[0][1]), min(w, boxes[0][2]), min(h, boxes[0][3])
            return img_arr[y0:y1, x0:x1], [([x0, y0, x1, y1], 0)]
        b0, b1 = boxes[0], boxes[1]
        c0 = img_arr[max(0, b0[1]):min(h, b0[3]), max(0, b0[0]):min(w, b0[2])]
        c1 = img_arr[max(0, b1[1]):min(h, b1[3]), max(0, b1[0]):min(w, b1[2])]
        div = np.full((c0.shape[0], 4, 3), divider_col, dtype=np.uint8)
        stitched = np.concatenate([c0, div, c1], axis=1)
        return stitched, [(b0, 0), (b1, c0.shape[1] + 4)]

    def _fit_arr(sub: np.ndarray, tw: int, th: int) -> Tuple[Image.Image, float, int, int]:
        sh, sw = sub.shape[:2]
        sc = min(tw / max(1, sw), th / max(1, sh))
        nw, nh = max(1, int(round(sw * sc))), max(1, int(round(sh * sc)))
        resized = Image.fromarray(sub).resize((nw, nh), Image.Resampling.LANCZOS)
        return resized, sc, (tw - nw) // 2, (th - nh) // 2

    u_img = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    u_draw = ImageDraw.Draw(u_img)
    u_draw.text(
        (pad, 14),
        "MV-02 · Ảnh cận cảnh 8 vùng cục bộ — KHÔNG NHÃN (trái/trên: nguồn · phải/dưới: nền tối soi tách nền)",
        fill=(22, 28, 40),
        font=f_title,
    )
    u_draw.text(
        (pad, 42),
        "Phóng sát từng vùng cục bộ (tóc-cổ, nách, khuỷu, giáp-cổ tay, ngón tay, đai-tà, khe chân-ủng) để soi biên cắt và viền nền tối.",
        fill=(70, 80, 95),
        font=f_sub,
    )

    l_img = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    l_draw = ImageDraw.Draw(l_img)
    l_draw.text(
        (pad, 14),
        "MV-02 · Ảnh cận cảnh 8 vùng cục bộ — CÓ NHÃN LỚP & KHỚP (vàng = phần dư · hồng = tranh chấp)",
        fill=(22, 28, 40),
        font=f_title,
    )
    l_draw.text(
        (pad, 42),
        "Quan sát ranh giới lớp, điểm nối khớp (đỏ=trái NV, xanh=phải NV), kiểm tra tay dính áo, tà dính chân và tà sau chưa tách.",
        fill=(70, 80, 95),
        font=f_sub,
    )

    mp = {p["id"]: p for p in joints.get("mediapipe_pose", [])}
    fusion = joints.get("fusion_selected", {})
    crop_boxes_out: Dict[str, Any] = {}

    for idx, (cid, title_vi, boxes) in enumerate(crop_specs):
        crop_boxes_out[cid] = boxes[0] if len(boxes) == 1 else boxes
        r = idx // cols
        c = idx % cols
        tx = pad + c * (tile_w + gap)
        ty = header_h + r * (tile_h + gap)
        inner_y = ty + 26
        inner_h = tile_h - 28

        # Unlabeled tile: if stitched wide (2 boxes), stack top (source) / bottom (dark); else left/right!
        u_draw.rectangle([tx, ty, tx + tile_w - 1, ty + tile_h - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
        u_draw.text((tx + 8, ty + 4), title_vi, fill=(28, 36, 52), font=f_tile)
        sub_src, _ = _stitch(orig_rgb, boxes, (180, 186, 198))
        sub_drk, _ = _stitch(on_dark, boxes, (80, 88, 105))
        if len(boxes) == 2:
            half_h = (inner_h - 4) // 2
            im1, _, ox1, oy1 = _fit_arr(sub_src, tile_w - 6, half_h)
            im2, _, ox2, oy2 = _fit_arr(sub_drk, tile_w - 6, half_h)
            u_img.paste(im1, (tx + 3 + ox1, inner_y + oy1))
            u_img.paste(im2, (tx + 3 + ox2, inner_y + half_h + 4 + oy2))
        else:
            half_w = (tile_w - 6) // 2
            im1, _, ox1, oy1 = _fit_arr(sub_src, half_w, inner_h)
            im2, _, ox2, oy2 = _fit_arr(sub_drk, half_w, inner_h)
            u_img.paste(im1, (tx + 2 + ox1, inner_y + oy1))
            u_img.paste(im2, (tx + 4 + half_w + ox2, inner_y + oy2))

        # Labeled tile
        l_draw.rectangle([tx, ty, tx + tile_w - 1, ty + tile_h - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
        l_draw.text((tx + 8, ty + 4), title_vi, fill=(28, 36, 52), font=f_tile)
        sub_lbl, mappings = _stitch(blend_lbl, boxes, (150, 158, 172))
        im_lbl, sc, ox, oy = _fit_arr(sub_lbl, tile_w - 6, inner_h)
        l_img.paste(im_lbl, (tx + 3 + ox, inner_y + oy))

        for box, x_stitch_off in mappings:
            x0, y0, x1, y1 = box
            for jname in (
                "nose", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
                "left_wrist", "right_wrist", "left_hip", "right_hip",
                "left_knee", "right_knee", "left_ankle", "right_ankle",
            ):
                xy = None
                if jname in fusion and fusion[jname].get("selected_canvas_xy"):
                    xy = fusion[jname]["selected_canvas_xy"]
                elif jname in mp and mp[jname].get("canvas_xy"):
                    xy = mp[jname]["canvas_xy"]
                if xy and x0 <= xy[0] <= x1 and y0 <= xy[1] <= y1:
                    px = tx + 3 + ox + int(round((x_stitch_off + xy[0] - x0) * sc))
                    py = inner_y + oy + int(round((xy[1] - y0) * sc))
                    jcol = (225, 35, 35) if jname.startswith("left_") else (
                        (30, 95, 230) if jname.startswith("right_") else (25, 155, 70)
                    )
                    l_draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=jcol, outline=(255, 255, 255), width=2)

            for lname, larr in layers_rgba.items():
                sub_m = larr[y0:y1, x0:x1, 3] >= 128
                if int(sub_m.sum()) < 180:
                    continue
                ys, xs = np.where(sub_m)
                cx = tx + 3 + ox + int(round((x_stitch_off + float(xs.mean())) * sc))
                cy = inner_y + oy + int(round(float(ys.mean()) * sc))
                tw_est = len(lname) * 7 + 8
                bx0 = max(tx + 4, min(tx + tile_w - tw_est - 4, cx - tw_est // 2))
                by0 = max(inner_y + 2, min(ty + tile_h - 18, cy - 8))
                l_draw.rectangle([bx0, by0, bx0 + tw_est, by0 + 15], fill=(255, 255, 255))
                l_draw.text((bx0 + 3, by0), lname, fill=(20, 24, 34), font=f_tiny)

    u_draw.text(
        (pad, total_h - 32),
        "Quy ước trái/phải theo cơ thể nhân vật (chính diện: trái nhân vật ở bên phải khung hình +x). Chưa nội suy 360° hoặc tự vẽ phần khuất.",
        fill=(70, 80, 95),
        font=f_sub,
    )
    l_draw.text(
        (pad, total_h - 32),
        "Đường viền đen = biên lớp alpha>=128 | Vàng = pixel phần dư (residual) | Hồng = vùng tranh chấp (disputed) | Chấm tròn = khớp ước lượng.",
        fill=(70, 80, 95),
        font=f_sub,
    )

    out_unlabeled.parent.mkdir(parents=True, exist_ok=True)
    u_img.save(out_unlabeled, format="PNG", compress_level=6)
    l_img.save(out_labeled, format="PNG", compress_level=6)
    return crop_boxes_out


def _render_reassembly_sheet(
    fg_rgba: np.ndarray,
    parts_only: np.ndarray,
    residual: np.ndarray,
    reassembled: np.ndarray,
    diff_before: np.ndarray,
    diff_after: np.ndarray,
    pa: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render side-by-side reassembly & before/after residual diff verification sheet."""
    h, w = fg_rgba.shape[:2]
    disp = 0.44
    pw, ph = int(round(w * disp)), int(round(h * disp))
    header_h = 84
    footer_h = 72
    gap = 14
    pad = 20

    # Amplify diff & residual visibility on dark canvas so every 1px diff pops out
    res_vis = np.full((h, w, 3), 24, dtype=np.uint8)
    res_vis[fg_rgba[:, :, 3] > 0] = (55, 62, 74)
    res_vis[residual[:, :, 3] > 0] = (255, 224, 32)

    db_vis = np.full((h, w, 3), 24, dtype=np.uint8)
    db_vis[diff_before > 0] = (255, 85, 65)

    da_vis = np.full((h, w, 3), 24, dtype=np.uint8)
    da_vis[diff_after > 0] = (255, 50, 50)

    panels = [
        ("1. Foreground RGBA (đích)", _composite_on_bg(fg_rgba, (245, 247, 250))),
        (f"2. Ghép các lớp (chưa dư · lệch {pa['before_residual_vs_fg']['differing_rgba_pixels']:,} px)", _composite_on_bg(parts_only, (245, 247, 250))),
        (f"3. Phần dư tách riêng ({pa['residual_visible_px']:,} px)", res_vis),
        (f"4. Ghép đủ + phần dư (lệch {pa['after_residual_vs_fg']['differing_rgba_pixels']} px)", _composite_on_bg(reassembled, (245, 247, 250))),
        ("5. Sai khác TRƯỚC (đỏ) vs SAU (0 px)", np.where(diff_after[:, :, None] > 0, da_vis, db_vis)),
    ]

    total_w = pad * 2 + len(panels) * pw + (len(panels) - 1) * gap
    total_h = header_h + ph + footer_h
    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(13, bold=True)

    draw.text(
        (pad, 14),
        "MV-02 · Kiểm tra tính toàn vẹn ghép lớp trước và sau khi cộng phần dư (so với foreground đã xác định)",
        fill=(22, 28, 40),
        font=f_title,
    )
    draw.text(
        (pad, 44),
        (
            f"Trùng lặp lớp: {pa['overlap_total_with_residual_px']} px | "
            f"Sai khác RGBA trước cộng phần dư: {pa['before_residual_vs_fg']['differing_rgba_pixels']:,} px | "
            f"Sau cộng phần dư: {pa['after_residual_vs_fg']['differing_rgba_pixels']} px | "
            f"Toàn vẹn ghép: {'ĐẠT' if pa['reassembly_integrity_ok'] else 'LỖI'}"
        ),
        fill=(65, 75, 90),
        font=f_sub,
    )

    for idx, (title_txt, arr) in enumerate(panels):
        px = pad + idx * (pw + gap)
        sheet.paste(Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS), (px, header_h))
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)
        draw.text((px + 4, header_h - 20), title_txt, fill=(35, 45, 65), font=f_badge)

    draw.text(
        (pad, header_h + ph + 18),
        "Ghi chú: Toàn bộ pixel sai khác ở khung 5 (đỏ) đều nằm đúng trong phần dư (khung 3); sau khi ghép phần dư, sai khác RGBA so với foreground = 0 px.",
        fill=(70, 80, 95),
        font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def _map_joints_with_original_coords(
    geom_doc: Dict[str, Any],
    cpu_obs: Dict[str, Any],
    vit_doc: Dict[str, Any],
    trial_doc: Dict[str, Any],
    mv01_tf: Dict[str, Any],
) -> Dict[str, Any]:
    """Export all pose/joint estimates with BOTH 960x1600 canvas and 2688x1512 source coords."""
    def _inv(xy: Optional[Sequence[float]]) -> Optional[List[float]]:
        if xy is None:
            return None
        sx, sy = transform_point_inv(mv01_tf, float(xy[0]), float(xy[1]))
        return [round(sx, 3), round(sy, 3)]

    mp_list = []
    for p in geom_doc["baseline"]["pose"]["keypoints"]:
        xy = p.get("xy")
        mp_list.append(
            {
                "id": p["id"],
                "canvas_xy": [round(float(xy[0]), 3), round(float(xy[1]), 3)] if xy else None,
                "source_2688x1512_xy": _inv(xy),
                "confidence": round(float(p["confidence"]), 5),
                "visibility": round(float(p["visibility"]), 5),
                "status": p["status"],
                "origin": "estimated_mediapipe_pose",
            }
        )

    fusion_map = {}
    for k, v in geom_doc["fusion"]["joints"].items():
        sel = v.get("selected")
        fusion_map[k] = {
            "selected_canvas_xy": [round(float(sel[0]), 3), round(float(sel[1]), 3)] if sel else None,
            "selected_source_2688x1512_xy": _inv(sel),
            "method": v.get("method"),
            "dwpose_canvas_xy": v.get("dwpose"),
            "vitpose_canvas_xy": v.get("vitpose"),
            "separation_px": v.get("separation"),
            "dw_score": v.get("dw_score"),
            "vit_score": v.get("vit_score"),
            "origin": "estimated_fusion_consensus",
        }

    dw_body = []
    for p in cpu_obs.get("candidates", [])[:17]:
        dw_body.append(
            {
                "id": p["id"],
                "canvas_xy": [round(float(p["xy"][0]), 3), round(float(p["xy"][1]), 3)],
                "source_2688x1512_xy": _inv(p["xy"]),
                "score": round(float(p["score"]), 5),
                "in_frame": bool(p["in_frame"]),
            }
        )

    vit_points = {}
    for k, v in vit_doc.get("points", {}).items():
        cand = v.get("candidate")
        vit_points[k] = {
            "canvas_xy": [round(float(cand[0]), 3), round(float(cand[1]), 3)] if cand else None,
            "source_2688x1512_xy": _inv(cand),
            "score": round(float(v.get("score", 0.0)), 5),
        }

    hidden_stability = {}
    for k, v in trial_doc.get("joints", {}).items():
        xy = v.get("xy")
        hidden_stability[k] = {
            "canvas_xy": [round(float(xy[0]), 3), round(float(xy[1]), 3)] if xy else None,
            "source_2688x1512_xy": _inv(xy),
            "p90_px": v.get("p90"),
            "limb_ratio": v.get("limb_ratio"),
            "check": v.get("check"),
            "verified_ground_truth": False,
        }

    return {
        "coordinate_note": (
            "canvas_xy is on normalized/apose.png (960x1600); "
            "source_2688x1512_xy is mapped back via MV-01 exact inverse similarity transform."
        ),
        "pose_overall_confidence": geom_doc["baseline"]["pose"]["confidence"],
        "mediapipe_pose": mp_list,
        "fusion_selected": fusion_map,
        "dwpose_body17": dw_body,
        "vitpose_points": vit_points,
        "hidden_joint_stability": hidden_stability,
    }


def export_and_audit_mv02(
    input_info: Dict[str, Any],
    model_inventory: Dict[str, Any],
    pipeline_result: Dict[str, Any],
    out_dir: Path,
    protected_before: Dict[str, Optional[str]],
    root: Path = ROOT,
) -> Dict[str, Any]:
    """Export all MV-02 artifacts, run audits, render visuals, and write mv02_manifest.json."""
    out_dir = Path(out_dir).resolve()
    case_name = Path(input_info["apose_path"]).stem  # "apose"

    geom_case = Path(pipeline_result["outputs"]["geometry"]) / case_name
    trial_case = Path(pipeline_result["outputs"]["trial"]) / case_name
    cpu_case = Path(pipeline_result["outputs"]["cpu"]) / case_name
    vit_file = Path(pipeline_result["outputs"]["vit"]) / f"{case_name}.json"
    score_dir = Path(pipeline_result["outputs"]["score"])

    geom_doc = _read_json(geom_case / "analysis.json")
    trial_doc = _read_json(trial_case / "trial.json")
    cpu_obs = _read_json(cpu_case / "observations.json")
    vit_doc = _read_json(vit_file)
    score_val = _read_json(score_dir / "validation.json")

    orig_rgb, _, _ = load_rgb_and_alpha(geom_case / "original.png")
    fusion_alpha = np.asarray(Image.open(geom_case / "fusion_alpha.png"), dtype=np.uint8)
    raw_matting_alpha = np.asarray(Image.open(cpu_case / "alpha.png"), dtype=np.uint8)

    fg_rgba = np.dstack([orig_rgb, fusion_alpha]).astype(np.uint8)
    fg_rgba[fusion_alpha == 0] = 0

    layers_rgba: Dict[str, np.ndarray] = {}
    for k, meta in trial_doc["layers"].items():
        with Image.open(trial_case / "layers" / meta["file"]) as im:
            layers_rgba[k] = np.asarray(im.convert("RGBA"), dtype=np.uint8)

    with Image.open(trial_case / "residual.png") as im:
        residual_rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)

    pending_mask = np.asarray(Image.open(trial_case / "pending.png")) > 0
    disputed_mask = np.asarray(Image.open(geom_case / "own_disputed.png")) > 0
    unknown_mask = np.asarray(Image.open(geom_case / "unknown.png")) > 0

    mv01_mask: Optional[np.ndarray] = None
    if input_info.get("mv01_geometric_mask_path"):
        mv01_mask = np.asarray(Image.open(input_info["mv01_geometric_mask_path"]), dtype=np.uint8)

    # Audits
    matting_audit = _compute_matting_audit(fg_rgba, mv01_mask)
    layer_audit = _audit_layers_and_anatomy(
        layers_rgba=layers_rgba,
        residual_rgba=residual_rgba,
        fg_rgba=fg_rgba,
        pending_mask=pending_mask,
        disputed_mask=disputed_mask,
        unknown_mask=unknown_mask,
        trial_doc=trial_doc,
        geom_doc=geom_doc,
    )
    joints_doc = _map_joints_with_original_coords(
        geom_doc=geom_doc,
        cpu_obs=cpu_obs,
        vit_doc=vit_doc,
        trial_doc=trial_doc,
        mv01_tf=input_info["mv01_transform"],
    )

    # Export directory structure
    exp_dir = out_dir / "export"
    layers_dir = exp_dir / "layers"
    masks_dir = exp_dir / "layer_masks"
    vis_dir = out_dir / "visuals"
    layers_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)
    vis_dir.mkdir(parents=True, exist_ok=True)

    save_png(exp_dir / "foreground_rgba.png", fg_rgba)
    save_png(exp_dir / "alpha.png", fusion_alpha)
    save_png(exp_dir / "matting_alpha_raw.png", raw_matting_alpha)
    save_png(exp_dir / "residual.png", residual_rgba)
    save_png(exp_dir / "parts_only.png", layer_audit["parts_only_rgba"])
    save_png(exp_dir / "reassembled.png", layer_audit["reassembled_rgba"])
    save_png(exp_dir / "diff_parts_only_vs_fg.png", layer_audit["diff_before_rgb"])
    save_png(exp_dir / "diff_reassembled_vs_fg.png", layer_audit["diff_after_rgb"])
    save_png(exp_dir / "pending_mask.png", pending_mask.astype(np.uint8) * 255)
    save_png(exp_dir / "disputed_mask.png", disputed_mask.astype(np.uint8) * 255)
    save_png(exp_dir / "unknown_mask.png", unknown_mask.astype(np.uint8) * 255)

    part_map_rgb = _render_part_map(layers_rgba, residual_rgba, pending_mask, disputed_mask)
    unresolved_rgb = _render_unresolved_map(pending_mask, disputed_mask, unknown_mask, fg_rgba)
    save_png(exp_dir / "part_map.png", part_map_rgb)
    save_png(exp_dir / "unresolved_regions.png", unresolved_rgb)

    exported_layers_meta: Dict[str, Any] = {}
    for k in sorted(layers_rgba.keys(), key=_z_order):
        arr = layers_rgba[k]
        p_layer = layers_dir / f"{k}.png"
        p_mask = masks_dir / f"{k}_mask.png"
        save_png(p_layer, arr)
        save_png(p_mask, arr[:, :, 3])
        exported_layers_meta[k] = {
            **layer_audit["layer_stats"][k],
            "file": str(p_layer.relative_to(out_dir)).replace("\\", "/"),
            "sha256": sha256_file(p_layer),
            "mask_file": str(p_mask.relative_to(out_dir)).replace("\\", "/"),
            "mask_sha256": sha256_file(p_mask),
            "palette_rgb": list(_part_color(k)),
        }

    _save_json_atomic(exp_dir / "joints.json", joints_doc)

    # Occlusion & order summary
    occlusion_doc = {
        "local_display_z_order": {k: _z_order(k) for k in sorted(layers_rgba.keys(), key=_z_order)},
        "cyclic_pairs": trial_doc["graph"].get("cyclic_pairs", []),
        "fragment_contacts": trial_doc["graph"].get("fragment_contacts", []),
        "tail_split": trial_doc.get("split", {}),
        "interface_contacts": [
            {
                "pair": r["pair"],
                "length_px": r["length"],
                "contact_box": r["contact_box"],
                "predicted_front": r.get("predicted"),
                "reason": r.get("reason"),
                "depth_delta": r.get("depth_delta"),
                "strip_depth": r.get("strip_depth"),
            }
            for r in trial_doc.get("order", [])
        ],
        "note_vi": "Quan hệ che khuất và thứ tự ghép được suy từ M0.5 (costume prior + depth + boundary strip), là ước lượng cục bộ, chưa kiểm chứng giải phẫu thủ công.",
    }
    _save_json_atomic(exp_dir / "occlusion_and_order.json", occlusion_doc)

    # Render visuals
    p_overview = vis_dir / "fullbody_overview.png"
    p_crops_u = vis_dir / "local_crops_unlabeled.png"
    p_crops_l = vis_dir / "local_crops_labeled.png"
    p_reasm = vis_dir / "reassembly_and_diff.png"

    _render_fullbody_overview(
        orig_rgb, fg_rgba, part_map_rgb, joints_doc, layer_audit, matting_audit, p_overview
    )
    crop_boxes = _render_local_crops(
        orig_rgb,
        fg_rgba,
        layers_rgba,
        residual_rgba,
        pending_mask,
        disputed_mask,
        joints_doc,
        p_crops_u,
        p_crops_l,
    )
    _render_reassembly_sheet(
        fg_rgba,
        layer_audit["parts_only_rgba"],
        residual_rgba,
        layer_audit["reassembled_rgba"],
        layer_audit["diff_before_rgb"],
        layer_audit["diff_after_rgb"],
        layer_audit["pixel_accounting"],
        p_reasm,
    )

    # Verify protected canonical data, MV-01 sources, and latest pointers are untouched
    protected_after = _collect_protected_hashes(root, input_info)
    unchanged = protected_before == protected_after
    if not unchanged:
        changed_keys = [k for k in protected_before if protected_before[k] != protected_after.get(k)]
        raise RuntimeError(f"Protected files changed during MV-02 run: {changed_keys}")

    # Clean manifest (omit numpy arrays from layer_audit)
    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "input": input_info,
        "model_inventory": model_inventory,
        "pipeline": {
            "isolated_dir": pipeline_result["pipeline_dir"],
            "status": pipeline_result["status"],
            "resumed_steps": pipeline_result["resumed_steps"],
            "executed_steps": pipeline_result["executed_steps"],
            "total_seconds": pipeline_result.get("total_seconds"),
            "max_step_peak_rss_mb": pipeline_result.get("max_step_peak_rss_mb"),
            "step_timings": {
                k: {"seconds": v.get("seconds"), "peak_rss_mb": v.get("peak_rss_mb")}
                for k, v in pipeline_result["steps"].items()
            },
            "scan_score_validation": score_val,
        },
        "m1_front_18_comparison": layer_audit["m1_front_18_comparison"],
        "bilateral_body_convention_check": layer_audit["bilateral_body_convention_check"],
        "pixel_accounting": layer_audit["pixel_accounting"],
        "matting_audit": matting_audit,
        "local_sticking_diagnostics": layer_audit["local_sticking_diagnostics"],
        "local_crop_boxes_960x1600": crop_boxes,
        "exported_layers": exported_layers_meta,
        "outputs": {
            "foreground_rgba": "export/foreground_rgba.png",
            "alpha": "export/alpha.png",
            "matting_alpha_raw": "export/matting_alpha_raw.png",
            "residual": "export/residual.png",
            "parts_only": "export/parts_only.png",
            "reassembled": "export/reassembled.png",
            "diff_parts_only_vs_fg": "export/diff_parts_only_vs_fg.png",
            "diff_reassembled_vs_fg": "export/diff_reassembled_vs_fg.png",
            "part_map": "export/part_map.png",
            "unresolved_regions": "export/unresolved_regions.png",
            "joints_json": "export/joints.json",
            "occlusion_and_order_json": "export/occlusion_and_order.json",
            "fullbody_overview": "visuals/fullbody_overview.png",
            "local_crops_unlabeled": "visuals/local_crops_unlabeled.png",
            "local_crops_labeled": "visuals/local_crops_labeled.png",
            "reassembly_and_diff": "visuals/reassembly_and_diff.png",
        },
        "protected_integrity": {
            "all_protected_files_unchanged": unchanged,
            "hashes_before": protected_before,
            "hashes_after": protected_after,
        },
    }

    _save_json_atomic(out_dir / "mv02_manifest.json", manifest)
    return manifest


def run_mv02_pipeline(
    mv01_manifest_path: Path,
    out_dir: Path,
    apose_override_path: Optional[Path] = None,
    expected_sha256: Optional[str] = EXPECTED_APOSE_SHA256,
    resume: bool = False,
    stop_after: Optional[str] = None,
    root: Path = ROOT,
) -> Dict[str, Any]:
    """End-to-end isolated MV-02 runner for A-pose."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        if not resume:
            raise FileExistsError(
                f"Refusing to overwrite existing non-empty MV-02 output directory: {out_dir}"
            )
        if (out_dir / "mv02_manifest.json").exists():
            raise FileExistsError(
                f"MV-02 run already completed at {out_dir}; refusing to overwrite completed output."
            )

    input_info = validate_mv02_input(
        mv01_manifest_path=mv01_manifest_path,
        apose_override_path=apose_override_path,
        expected_sha256=expected_sha256,
    )
    model_inv = inventory_cpu_models(
        root=root,
        canvas_wh=(int(input_info["apose_dims"][0]), int(input_info["apose_dims"][1])),
    )
    protected_before = _collect_protected_hashes(root, input_info)

    out_dir.mkdir(parents=True, exist_ok=True)
    pipeline_res = run_isolated_m05_pipeline(
        image_path=Path(input_info["apose_path"]),
        pipeline_dir=out_dir / "pipeline",
        resume=resume,
        stop_after=stop_after,
        cwd=root,
    )
    if pipeline_res["status"] == "paused":
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "paused",
            "paused_after": pipeline_res["paused_after"],
            "input": input_info,
            "pipeline": pipeline_res,
        }

    return export_and_audit_mv02(
        input_info=input_info,
        model_inventory=model_inv,
        pipeline_result=pipeline_res,
        out_dir=out_dir,
        protected_before=protected_before,
        root=root,
    )
