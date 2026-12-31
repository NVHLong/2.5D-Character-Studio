"""M2-01 · Experimental 2D Skeleton2D/Bone2D rig for canonical `front` in Godot 4.7.2.

Offline CPU pipeline that:
  1. Verifies immutable `front M1` (18 source layers + residual) and MV-05 `front_m1`
     lossless `rear_hem` split & target-only recovery patches (zero Flow RGB read).
  2. Builds versioned `rig_spec.json` (`m2_01_rig_v1`) with 22 real `Bone2D` nodes,
     explicit pixel->Godot coordinate & angle transforms, evidence sources, and
     occluded-joint uncertainty.
  3. Generates triangulated `Polygon2D` meshes + normalized multi-bone skinning weights
     for deformable regions and rigid bone-attachment meshes for rigid accessories across
     all 19 named layers + residual + owner-bound recovery patches (0 unbound vertices,
     0 rest flipped/degenerate triangles, 0 double-transform, acyclic local order
     `hem_front > thigh > rear_hem`).
  4. Exports a self-contained isolated bundle for `godot/m2_rig_front.tscn` with three
     fixed configurations: `A_split`, `B_full`, and `B_axilla_C_rear_hem` (no per-angle
     patch switching).
  5. Evaluates real Godot GPU `SubViewport` renders and bone/mesh traces across 24 poses
     (including single-side 0/±10/±25 deg shoulders, elbows, wrists, knees, thigh abduct/shift,
     isolated front/rear hem sway, dual-arm combo, and return-to-rest 0 deg cycle), separates
     OpenGL alpha-premultiplication rasterization from geometric errors, compares matching poses
     with MV-05, renders light/dark closeup & overlay sheets, and auto-generates Markdown tables.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_FRONT_M1_META = ROOT / "runs/m1/20261229-175700-78967/front/metadata.json"
DEFAULT_MV05_MANIFEST = ROOT / "runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json"
DEFAULT_MV05_FRONT_DIR = ROOT / "runs/mv-05/20261230-mv05-final/run_1/front_m1"

EXPECTED_MV05_MANIFEST_SHA256 = "1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68"
RIG_SCHEMA_VERSION = "m2_01_rig_v1"

NAMED_19_LAYERS = [
    "hair",
    "face",
    "neck",
    "torso",
    "belt",
    "hem_front",
    "rear_hem",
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
]

# Scaled x10 from canonical M1 z-order, inserting rear_hem below thighs and patches strictly below occluders
Z_ORDER_MAP: Dict[str, int] = {
    "patch_rear_hem": 0,
    "rear_hem": 10,
    "residual": 15,
    "neck": 20,
    "left_shin": 25,
    "right_shin": 25,
    "left_thigh": 30,
    "right_thigh": 30,
    "left_boot": 40,
    "right_boot": 40,
    "patch_left_upper_arm": 45,
    "patch_right_upper_arm": 45,
    "patch_torso": 48,
    "torso": 50,
    "hem_front": 60,
    "belt": 70,
    "face": 80,
    "left_upper_arm": 90,
    "right_upper_arm": 90,
    "left_forearm": 100,
    "right_forearm": 100,
    "left_hand": 110,
    "right_hand": 110,
    "hair": 120,
}

RIGID_ACCESSORY_BONE: Dict[str, str] = {
    "hair": "head",
    "face": "head",
    "belt": "belt_anchor",
    "left_hand": "left_hand",
    "right_hand": "right_hand",
    "left_boot": "left_boot",
    "right_boot": "right_boot",
    "residual": "root",
}

DEFORMABLE_LAYERS = [
    "torso",
    "neck",
    "hem_front",
    "rear_hem",
    "left_upper_arm",
    "left_forearm",
    "right_upper_arm",
    "right_forearm",
    "left_thigh",
    "left_shin",
    "right_thigh",
    "right_shin",
]

VARIANTS = ("A_split", "B_full", "B_axilla_C_rear_hem")

# ---------------------------------------------------------------------------
# Basic I/O helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _load_rgba(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8)


def _save_png(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if arr.ndim == 2:
        Image.fromarray(arr.astype(np.uint8), mode="L").save(path, format="PNG", compress_level=6)
    elif arr.shape[2] == 3:
        Image.fromarray(arr.astype(np.uint8), mode="RGB").save(path, format="PNG", compress_level=6)
    else:
        Image.fromarray(arr.astype(np.uint8), mode="RGBA").save(path, format="PNG", compress_level=6)


def _alpha_over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    sa = src[:, :, 3:4].astype(np.float32) / 255.0
    da = dst[:, :, 3:4].astype(np.float32) / 255.0
    oa = sa + da * (1.0 - sa)
    safe = np.where(oa > 1e-6, oa, 1.0)
    out_rgb = (src[:, :, :3].astype(np.float32) * sa + dst[:, :, :3].astype(np.float32) * da * (1.0 - sa)) / safe
    out = np.zeros_like(dst, dtype=np.uint8)
    vis = oa[:, :, 0] > 1e-6
    out[vis, :3] = np.clip(np.rint(out_rgb[vis]), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.rint(oa[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    return out


def _composite_on_bg(rgba: np.ndarray, bg_rgb: Tuple[int, int, int]) -> np.ndarray:
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    bg = np.array(bg_rgb, dtype=np.float32).reshape(1, 1, 3)
    out = rgba[:, :, :3].astype(np.float32) * a + bg * (1.0 - a)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 1. Input verification & protected hash snapshot
# ---------------------------------------------------------------------------


def verify_m2_01_inputs(
    front_meta_path: Path = DEFAULT_FRONT_M1_META,
    mv05_manifest_path: Path = DEFAULT_MV05_MANIFEST,
    *,
    expected_mv05_sha256: Optional[str] = EXPECTED_MV05_MANIFEST_SHA256,
) -> Dict[str, Any]:
    """Verify immutable `front M1` + MV-05 `front_m1` sources, rejecting ctrl_front or tampered hashes."""
    front_meta_path = Path(front_meta_path)
    mv05_manifest_path = Path(mv05_manifest_path)

    if "ctrl_front" in str(front_meta_path).lower():
        raise ValueError("Forbidden input: ctrl_front (handedness swapped) must never be used.")
    if not front_meta_path.is_file():
        raise FileNotFoundError(f"Missing front M1 metadata: {front_meta_path}")
    if not mv05_manifest_path.is_file():
        raise FileNotFoundError(f"Missing MV-05 manifest: {mv05_manifest_path}")

    mv05_sha = sha256_file(mv05_manifest_path)
    if expected_mv05_sha256 and mv05_sha != expected_mv05_sha256:
        raise ValueError(
            f"MV-05 manifest SHA-256 mismatch: expected {expected_mv05_sha256}, got {mv05_sha}"
        )

    fmeta = _read_json(front_meta_path)
    if fmeta.get("name") != "front":
        raise ValueError(f"Expected front metadata, got name={fmeta.get('name')!r}")
    canvas = fmeta.get("canvas")
    if canvas != [349, 887]:
        raise ValueError(f"Unexpected front canvas {canvas}; expected [349, 887]")

    fdir = front_meta_path.parent
    reas_path = fdir / "reassembled.png"
    if not reas_path.is_file():
        raise FileNotFoundError(f"Missing front reassembled.png: {reas_path}")

    layer_hashes: Dict[str, str] = {}
    for lname, linfo in fmeta["source_layers"].items():
        lp = fdir / "layers" / linfo["file"]
        if not lp.is_file():
            raise FileNotFoundError(f"Missing front source layer: {lp}")
        got_sha = sha256_file(lp)
        if linfo.get("sha256") and got_sha != linfo["sha256"]:
            raise ValueError(f"Source layer SHA-256 mismatch for {lname}: {got_sha} != {linfo['sha256']}")
        layer_hashes[lname] = got_sha

    mv05_front_dir = mv05_manifest_path.parent / "front_m1"
    required_mv05_files = {
        "hem_front": mv05_front_dir / "split_layers/hem_front.png",
        "rear_hem_orig": mv05_front_dir / "split_layers/rear_hem_orig.png",
        "torso_left_B": mv05_front_dir / "patches/torso_left_B_patch.png",
        "torso_right_B": mv05_front_dir / "patches/torso_right_B_patch.png",
        "arm_left_B": mv05_front_dir / "patches/arm_left_B_patch.png",
        "arm_right_B": mv05_front_dir / "patches/arm_right_B_patch.png",
        "rear_hem_B": mv05_front_dir / "patches/rear_hem_B_patch.png",
        "rear_hem_C": mv05_front_dir / "patches/rear_hem_C_patch.png",
    }
    mv05_file_hashes: Dict[str, str] = {}
    for k, p in required_mv05_files.items():
        if not p.is_file():
            raise FileNotFoundError(f"Missing MV-05 front_m1 artifact {k}: {p}")
        im = _load_rgba(p)
        if list(im.shape[:2]) != [canvas[1], canvas[0]]:
            raise ValueError(f"MV-05 artifact {k} dims {im.shape[:2]} != {(canvas[1], canvas[0])}")
        mv05_file_hashes[k] = sha256_file(p)

    return {
        "front_m1_meta_path": str(front_meta_path.resolve()),
        "front_m1_meta_sha256": sha256_file(front_meta_path),
        "front_m1_reassembled_sha256": sha256_file(reas_path),
        "front_m1_canvas": canvas,
        "front_m1_layer_hashes": layer_hashes,
        "mv05_manifest_path": str(mv05_manifest_path.resolve()),
        "mv05_manifest_sha256": mv05_sha,
        "mv05_front_dir": str(mv05_front_dir.resolve()),
        "mv05_artifact_hashes": mv05_file_hashes,
    }


def _snapshot_protected_hashes(root: Path, src_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
    targets: List[Path] = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "godot/m1.tscn",
        root / "godot/m1.gd",
        root / "godot/m1_mesh.tscn",
        root / "godot/m1_mesh.gd",
        root / "godot/studio/studio.tscn",
        root / "godot/studio/studio.gd",
        Path(src_info["front_m1_meta_path"]),
        Path(src_info["mv05_manifest_path"]),
    ]
    fdir = Path(src_info["front_m1_meta_path"]).parent
    fmeta = _read_json(Path(src_info["front_m1_meta_path"]))
    for linfo in fmeta["source_layers"].values():
        targets.append(fdir / "layers" / linfo["file"])
    mv05_front = Path(src_info["mv05_front_dir"])
    for rel in [
        "split_layers/hem_front.png",
        "split_layers/rear_hem_orig.png",
        "patches/torso_left_B_patch.png",
        "patches/torso_right_B_patch.png",
        "patches/arm_left_B_patch.png",
        "patches/arm_right_B_patch.png",
        "patches/rear_hem_B_patch.png",
        "patches/rear_hem_C_patch.png",
    ]:
        targets.append(mv05_front / rel)
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def load_front_19_layers_and_patches(src_info: Dict[str, Any]) -> Dict[str, Any]:
    """Load immutable 19 named layers (hem split into hem_front + rear_hem) + residual + MV-05 patches."""
    fdir = Path(src_info["front_m1_meta_path"]).parent
    fmeta = _read_json(Path(src_info["front_m1_meta_path"]))
    mv05_front = Path(src_info["mv05_front_dir"])
    reassembled = _load_rgba(fdir / "reassembled.png")
    h, w = reassembled.shape[:2]

    raw_layers: Dict[str, np.ndarray] = {}
    for lname, linfo in fmeta["source_layers"].items():
        raw_layers[lname] = _load_rgba(fdir / "layers" / linfo["file"])

    hem_front = _load_rgba(mv05_front / "split_layers/hem_front.png")
    rear_hem = _load_rgba(mv05_front / "split_layers/rear_hem_orig.png")

    # Verify lossless split against canonical hem.png
    hem_orig = raw_layers["hem"]
    hf_m = hem_front[:, :, 3] > 0
    rh_m = rear_hem[:, :, 3] > 0
    if int((hf_m & rh_m).sum()) != 0:
        raise ValueError("MV-05 hem_front and rear_hem overlap!")
    recomb_hem = hem_front.copy()
    recomb_hem[rh_m] = rear_hem[rh_m]
    if np.any(recomb_hem != hem_orig):
        raise ValueError("MV-05 hem_front + rear_hem != canonical front hem.png!")

    layers_19: Dict[str, np.ndarray] = {}
    cov = np.zeros((h, w), dtype=np.uint16)
    merged = np.zeros_like(reassembled)
    for lname in NAMED_19_LAYERS:
        if lname == "hem_front":
            arr = hem_front
        elif lname == "rear_hem":
            arr = rear_hem
        else:
            arr = raw_layers[lname]
        layers_19[lname] = arr
        act = arr[:, :, 3] > 0
        cov += act.astype(np.uint16)
        merged[act] = arr[act]

    if int((cov > 1).sum()) != 0:
        raise ValueError("19 named layers have overlapping pixels!")

    res_mask = (reassembled[:, :, 3] > 0) & (cov == 0)
    residual = np.zeros_like(reassembled)
    residual[res_mask] = reassembled[res_mask]
    merged[res_mask] = residual[res_mask]
    if np.any(merged != reassembled):
        raise ValueError("19 named layers + residual != canonical reassembled.png!")

    # Load MV-05 B & C patches (combine torso_left_B + torso_right_B into single torso patch)
    tl_b = _load_rgba(mv05_front / "patches/torso_left_B_patch.png")
    tr_b = _load_rgba(mv05_front / "patches/torso_right_B_patch.png")
    if int(((tl_b[:, :, 3] > 0) & (tr_b[:, :, 3] > 0)).sum()) != 0:
        raise ValueError("torso_left_B and torso_right_B overlap!")
    torso_b = _alpha_over(tl_b, tr_b)

    patches = {
        "torso_B": torso_b,
        "left_upper_arm_B": _load_rgba(mv05_front / "patches/arm_left_B_patch.png"),
        "right_upper_arm_B": _load_rgba(mv05_front / "patches/arm_right_B_patch.png"),
        "rear_hem_B": _load_rgba(mv05_front / "patches/rear_hem_B_patch.png"),
        "rear_hem_C": _load_rgba(mv05_front / "patches/rear_hem_C_patch.png"),
    }

    # Verify zero logical RGBA diff at rest 0 deg for all 3 variants
    rest_logical_diff: Dict[str, int] = {}
    for vid in VARIANTS:
        stack_items: List[Tuple[int, str, np.ndarray]] = []
        for lname in NAMED_19_LAYERS:
            stack_items.append((Z_ORDER_MAP[lname], lname, layers_19[lname]))
        stack_items.append((Z_ORDER_MAP["residual"], "residual", residual))
        if vid in ("B_full", "B_axilla_C_rear_hem"):
            stack_items.append((Z_ORDER_MAP["patch_torso"], "patch_torso", patches["torso_B"]))
            stack_items.append((Z_ORDER_MAP["patch_left_upper_arm"], "patch_left_upper_arm", patches["left_upper_arm_B"]))
            stack_items.append((Z_ORDER_MAP["patch_right_upper_arm"], "patch_right_upper_arm", patches["right_upper_arm_B"]))
            rh_p = patches["rear_hem_C"] if vid == "B_axilla_C_rear_hem" else patches["rear_hem_B"]
            stack_items.append((Z_ORDER_MAP["patch_rear_hem"], "patch_rear_hem", rh_p))
        stack_items.sort(key=lambda x: x[0])
        comp = np.zeros_like(reassembled)
        for _, _, arr in stack_items:
            comp = _alpha_over(comp, arr)
        diff_px = int(np.any(comp != reassembled, axis=2).sum())
        if diff_px != 0:
            raise RuntimeError(f"Logical rest 0 deg RGBA diff != 0 for {vid}: {diff_px} px")
        rest_logical_diff[vid] = diff_px

    fg_ys = np.where(reassembled[:, :, 3] >= 128)[0]
    span_y = float(fg_ys.max() - fg_ys.min() + 1)

    return {
        "dims": [w, h],
        "char_span_y": span_y,
        "metadata": fmeta,
        "layers_19": layers_19,
        "residual": residual,
        "reassembled": reassembled,
        "patches": patches,
        "rest_logical_diff": rest_logical_diff,
    }


# ---------------------------------------------------------------------------
# 2. Versioned Skeleton2D / Bone2D Rig Spec Builder + Strict Validator
# ---------------------------------------------------------------------------


def build_front_rig_spec(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Build versioned 22-bone Skeleton2D specification grounded in front M1 pivots & seams."""
    w, h = bundle["dims"]
    fmeta = bundle["metadata"]
    piv = {k: [float(v["pivot"][0]), float(v["pivot"][1])] for k, v in fmeta["parts"].items()}

    # Grounded anatomical body-left (= viewer right, x > 181) / body-right (= viewer left, x < 181)
    # Note M1-04 documented elbow seam-centering:
    #   raw left_forearm [256, 306] -> seam midpoint [271, 303] (+15, -3 px)
    #   raw right_forearm [107, 315] -> seam midpoint [88, 308] (-19, -7 px)
    bones_raw: List[Dict[str, Any]] = [
        {
            "id": "root",
            "parent": None,
            "body_side": "center",
            "head_px": [181.0, 844.0],
            "tail_px": [181.0, 780.0],
            "evidence_source": "ground_midpoint_between_boots",
            "visibility_status": "observed_ground_anchor",
            "uncertainty_px": 2.0,
            "uncertainty_note_vi": "Điểm gốc sàn đặt giữa hai đế ủng tại y=844.",
        },
        {
            "id": "pelvis",
            "parent": "root",
            "body_side": "center",
            "head_px": [181.0, 365.0],
            "tail_px": [181.0, 324.0],
            "evidence_source": "estimated_between_hips_and_belt",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 14.0,
            "uncertainty_note_vi": "Khớp chậu bị che hoàn toàn dưới đai và tà trước; ước lượng giữa trung điểm hai hông và đai.",
        },
        {
            "id": "torso",
            "parent": "pelvis",
            "body_side": "center",
            "head_px": [181.5, 324.0],
            "tail_px": [181.5, 169.0],
            "evidence_source": "waist_seam_to_m1_neck_pivot",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Chạy từ đường tiếp giáp đai–thân đến tâm cổ M1 [181, 169].",
        },
        {
            "id": "neck",
            "parent": "torso",
            "body_side": "center",
            "head_px": [181.5, 169.0],
            "tail_px": [181.5, 151.0],
            "evidence_source": "front_m1_pivot_exact:neck",
            "visibility_status": "observed",
            "uncertainty_px": 3.0,
            "uncertainty_note_vi": "Tâm cổ khớp M1 [181, 169] lên đường nối cổ–mặt y=151.",
        },
        {
            "id": "head",
            "parent": "neck",
            "body_side": "center",
            "head_px": [181.5, 151.0],
            "tail_px": [181.5, 65.0],
            "evidence_source": "neck_face_seam_midpoint",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Giữa tâm M1 tóc [179, 149] và mặt [185, 151] ngay đường nối cổ–cằm.",
        },
        # Left arm chain (body LEFT = viewer RIGHT, x > 181)
        {
            "id": "left_shoulder",
            "parent": "torso",
            "body_side": "left",
            "head_px": [212.0, 200.0],
            "tail_px": list(piv["left_upper_arm"]),  # [245.0, 203.0]
            "evidence_source": "upper_chest_to_m1_left_shoulder_pivot",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 10.0,
            "uncertainty_note_vi": "Đầu trong xương đòn bị che bởi áo ngực; đầu ngoài neo đúng pivot vai trái M1 [245, 203].",
        },
        {
            "id": "left_upper_arm",
            "parent": "left_shoulder",
            "body_side": "left",
            "head_px": list(piv["left_upper_arm"]),  # [245.0, 203.0]
            "tail_px": [271.0, 303.0],
            "evidence_source": "front_m1_pivot_exact:left_upper_arm",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Giữ đúng pivot vai trái M1 [245, 203] để đối chiếu 1:1 với MV-05.",
        },
        {
            "id": "left_forearm",
            "parent": "left_upper_arm",
            "body_side": "left",
            "head_px": [271.0, 303.0],
            "tail_px": list(piv["left_hand"]),  # [316.0, 412.0]
            "evidence_source": "m1_04_seam_centered_elbow (raw [256,306] +15,-3 px)",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Kế thừa hiệu chỉnh M1-04 về trung điểm đường nối bắp tay–cẳng tay trái [271, 303].",
        },
        {
            "id": "left_hand",
            "parent": "left_forearm",
            "body_side": "left",
            "head_px": list(piv["left_hand"]),  # [316.0, 412.0]
            "tail_px": [332.0, 480.0],
            "evidence_source": "front_m1_pivot_exact:left_hand",
            "visibility_status": "observed",
            "uncertainty_px": 3.0,
            "uncertainty_note_vi": "Khớp cổ tay trái M1 [316, 412], trùng trung điểm đường nối giáp–bàn tay.",
        },
        # Right arm chain (body RIGHT = viewer LEFT, x < 181)
        {
            "id": "right_shoulder",
            "parent": "torso",
            "body_side": "right",
            "head_px": [152.0, 203.0],
            "tail_px": list(piv["right_upper_arm"]),  # [122.0, 208.0]
            "evidence_source": "upper_chest_to_m1_right_shoulder_pivot",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 10.0,
            "uncertainty_note_vi": "Đầu trong xương đòn bị che bởi áo ngực; đầu ngoài neo đúng pivot vai phải M1 [122, 208].",
        },
        {
            "id": "right_upper_arm",
            "parent": "right_shoulder",
            "body_side": "right",
            "head_px": list(piv["right_upper_arm"]),  # [122.0, 208.0]
            "tail_px": [88.0, 308.0],
            "evidence_source": "front_m1_pivot_exact:right_upper_arm",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Giữ đúng pivot vai phải M1 [122, 208] để đối chiếu 1:1 với MV-05.",
        },
        {
            "id": "right_forearm",
            "parent": "right_upper_arm",
            "body_side": "right",
            "head_px": [88.0, 308.0],
            "tail_px": list(piv["right_hand"]),  # [44.0, 411.0]
            "evidence_source": "m1_04_seam_centered_elbow (raw [107,315] -19,-7 px)",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Kế thừa hiệu chỉnh M1-04 về trung điểm đường nối bắp tay–cẳng tay phải [88, 308].",
        },
        {
            "id": "right_hand",
            "parent": "right_forearm",
            "body_side": "right",
            "head_px": list(piv["right_hand"]),  # [44.0, 411.0]
            "tail_px": [28.0, 480.0],
            "evidence_source": "front_m1_pivot_exact:right_hand",
            "visibility_status": "observed",
            "uncertainty_px": 3.0,
            "uncertainty_note_vi": "Khớp cổ tay phải M1 [44, 411], trùng trung điểm đường nối giáp–bàn tay.",
        },
        # Belt anchor + separate front & rear hem bones
        {
            "id": "belt_anchor",
            "parent": "pelvis",
            "body_side": "center",
            "head_px": [181.0, 330.0],
            "tail_px": [181.0, 355.0],
            "evidence_source": "front_m1_belt_centroid_matches_mv05",
            "visibility_status": "observed",
            "uncertainty_px": 3.0,
            "uncertainty_note_vi": "Tâm neo đai [181, 330], đồng nhất với tâm xoay tà của MV-05.",
        },
        {
            "id": "hem_front",
            "parent": "belt_anchor",
            "body_side": "center",
            "head_px": [181.0, 338.0],
            "tail_px": [181.0, 476.0],
            "evidence_source": "belt_hem_front_seam_to_v_tip",
            "visibility_status": "observed",
            "uncertainty_px": 4.0,
            "uncertainty_note_vi": "Xương tà trước riêng, treo dưới neo đai dọc trục đối xứng tới chóp V.",
        },
        {
            "id": "rear_hem",
            "parent": "belt_anchor",
            "body_side": "center",
            "head_px": [181.0, 330.0],
            "tail_px": [181.0, 512.0],
            "evidence_source": "mv05_rear_hem_waist_pivot_to_tips",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 10.0,
            "uncertainty_note_vi": "Đầu treo tà sau bị che sau lưng/đai; đặt trùng tâm neo đai [181, 330] để khớp phép đo MV-05.",
        },
        # Left leg chain (body LEFT = viewer RIGHT, x > 181)
        {
            "id": "left_thigh",
            "parent": "pelvis",
            "body_side": "left",
            "head_px": list(piv["left_thigh"]),  # [223.0, 399.0]
            "tail_px": list(piv["left_shin"]),  # [260.0, 579.0]
            "evidence_source": "front_m1_pivot_exact:left_thigh",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 12.0,
            "uncertainty_note_vi": "Khớp háng trái bị che dưới tà trước; giữ nguyên pivot M1 [223, 399] để khớp MV-05.",
        },
        {
            "id": "left_shin",
            "parent": "left_thigh",
            "body_side": "left",
            "head_px": list(piv["left_shin"]),  # [260.0, 579.0]
            "tail_px": list(piv["left_boot"]),  # [292.0, 746.0]
            "evidence_source": "front_m1_pivot_exact:left_shin",
            "visibility_status": "observed",
            "uncertainty_px": 5.0,
            "uncertainty_note_vi": "Khớp gối trái M1 [260, 579] gần đường nối đùi–cẳng chân (254, 582).",
        },
        {
            "id": "left_boot",
            "parent": "left_shin",
            "body_side": "left",
            "head_px": list(piv["left_boot"]),  # [292.0, 746.0]
            "tail_px": [308.0, 840.0],
            "evidence_source": "front_m1_pivot_exact:left_boot",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 8.0,
            "uncertainty_note_vi": "Khớp cổ chân trái ẩn trong ống ủng; giữ nguyên pivot M1 [292, 746].",
        },
        # Right leg chain (body RIGHT = viewer LEFT, x < 181)
        {
            "id": "right_thigh",
            "parent": "pelvis",
            "body_side": "right",
            "head_px": list(piv["right_thigh"]),  # [146.0, 400.0]
            "tail_px": list(piv["right_shin"]),  # [113.0, 573.0]
            "evidence_source": "front_m1_pivot_exact:right_thigh",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 12.0,
            "uncertainty_note_vi": "Khớp háng phải bị che dưới tà trước; giữ nguyên pivot M1 [146, 400] để khớp MV-05.",
        },
        {
            "id": "right_shin",
            "parent": "right_thigh",
            "body_side": "right",
            "head_px": list(piv["right_shin"]),  # [113.0, 573.0]
            "tail_px": list(piv["right_boot"]),  # [78.0, 742.0]
            "evidence_source": "front_m1_pivot_exact:right_shin",
            "visibility_status": "observed",
            "uncertainty_px": 5.0,
            "uncertainty_note_vi": "Khớp gối phải M1 [113, 573] gần đường nối đùi–cẳng chân (109, 574).",
        },
        {
            "id": "right_boot",
            "parent": "right_shin",
            "body_side": "right",
            "head_px": list(piv["right_boot"]),  # [78.0, 742.0]
            "tail_px": [62.0, 840.0],
            "evidence_source": "front_m1_pivot_exact:right_boot",
            "visibility_status": "occluded_estimated",
            "uncertainty_px": 8.0,
            "uncertainty_note_vi": "Khớp cổ chân phải ẩn trong ống ủng; giữ nguyên pivot M1 [78, 742].",
        },
    ]

    # Compute local rest position (all bones use 0 rest rotation so local axes stay aligned with Godot canvas axes,
    # keeping bone rest transforms clean & human-verifiable; bone_angle_rad stores visual bone direction!)
    by_id: Dict[str, Dict[str, Any]] = {b["id"]: b for b in bones_raw}
    children_map: Dict[str, List[str]] = {b["id"]: [] for b in bones_raw}
    for b in bones_raw:
        if b["parent"] is not None:
            children_map[b["parent"]].append(b["id"])

    def _skel_path(bid: str) -> str:
        chain = [bid]
        cur = by_id[bid]["parent"]
        while cur is not None:
            chain.append(cur)
            cur = by_id[cur]["parent"]
        return "/".join(reversed(chain))

    bones_out: List[Dict[str, Any]] = []
    for b in bones_raw:
        hx, hy = float(b["head_px"][0]), float(b["head_px"][1])
        tx, ty = float(b["tail_px"][0]), float(b["tail_px"][1])
        dx, dy = tx - hx, ty - hy
        length = math.hypot(dx, dy)
        bone_dir_rad = math.atan2(dy, dx)
        if b["parent"] is None:
            loc_x, loc_y = hx, hy
        else:
            phx, phy = by_id[b["parent"]]["head_px"]
            loc_x, loc_y = hx - float(phx), hy - float(phy)

        bones_out.append({
            **b,
            "children": children_map[b["id"]],
            "skeleton_node_path": _skel_path(b["id"]),
            "rest_local_position": [round(loc_x, 3), round(loc_y, 3)],
            "rest_local_rotation_rad": 0.0,
            "rest_global_position": [round(hx, 3), round(hy, 3)],
            "bone_length_px": round(length, 3),
            "bone_angle_rad": round(bone_dir_rad, 6),
        })

    return {
        "schema_version": RIG_SCHEMA_VERSION,
        "character": "front",
        "canvas_px": [w, h],
        "body_midline_x": 181.0,
        "coordinate_conversion": {
            "pixel_to_godot_xy": "1:1 (x_godot = x_pixel, y_godot = y_pixel), origin top-left (0, 0), +x = body-left (viewer-right), +y = down",
            "mv05_opencv_to_godot_rotation_deg": "godot_rotation_deg = -opencv_ccw_deg (Godot 2D +deg is clockwise in y-down space)",
            "scale": [1.0, 1.0],
            "offset": [0.0, 0.0],
        },
        "local_order": {
            "order_near_to_far": ["hem_front (z=60)", "left_thigh / right_thigh (z=30)", "rear_hem (z=10)", "patch_rear_hem (z=0)"],
            "local_order_acyclic": True,
        },
        "bone_count": len(bones_out),
        "bones": bones_out,
    }


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-6, (edge1 - edge0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _project_t_along_segment(pts: np.ndarray, a: Tuple[float, float], b: Tuple[float, float]) -> np.ndarray:
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    denom = max(1e-6, vx * vx + vy * vy)
    return ((pts[:, 0] - ax) * vx + (pts[:, 1] - ay) * vy) / denom


def _build_triangulated_mask_mesh(mask_gt0: np.ndarray, cell_px: int = 10) -> Dict[str, Any]:
    """Build positive-area triangulated 2D grid covering 100% of `mask_gt0` pixels."""
    h, w = mask_gt0.shape
    ys, xs = np.where(mask_gt0)
    if len(xs) == 0:
        return {"vertices": [], "triangles": [], "covered_all_pixels": True}

    # Dilate mask by 2px so every border pixel lies strictly inside at least one triangle
    dil = cv2.dilate(mask_gt0.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    x0 = max(0, int(xs.min()) - 2)
    y0 = max(0, int(ys.min()) - 2)
    x1 = min(w, int(xs.max()) + 3)
    y1 = min(h, int(ys.max()) + 3)

    gx = list(range(x0, x1, cell_px))
    if gx[-1] < x1:
        gx.append(x1)
    gy = list(range(y0, y1, cell_px))
    if gy[-1] < y1:
        gy.append(y1)

    vert_map: Dict[Tuple[int, int], int] = {}
    verts: List[List[float]] = []
    tris: List[List[int]] = []

    def _vid(ix: int, iy: int) -> int:
        key = (ix, iy)
        if key not in vert_map:
            vert_map[key] = len(verts)
            verts.append([float(gx[ix]), float(gy[iy])])
        return vert_map[key]

    for iy in range(len(gy) - 1):
        ry0, ry1 = gy[iy], gy[iy + 1]
        for ix in range(len(gx) - 1):
            rx0, rx1 = gx[ix], gx[ix + 1]
            if not dil[ry0:ry1, rx0:rx1].any():
                continue
            v00 = _vid(ix, iy)
            v10 = _vid(ix + 1, iy)
            v11 = _vid(ix + 1, iy + 1)
            v01 = _vid(ix, iy + 1)
            # Positive signed area in y-down: (b.x-a.x)*(c.y-a.y) - (b.y-a.y)*(c.x-a.x) > 0
            tris.append([v00, v10, v11])
            tris.append([v00, v11, v01])

    # Verify 100% pixel coverage of mask_gt0 by union of triangles
    cov = np.zeros((h, w), dtype=np.uint8)
    v_arr = np.array(verts, dtype=np.float32)
    for t in tris:
        pts = np.round(v_arr[t]).astype(np.int32)
        cv2.fillConvexPoly(cov, pts, 255)
    uncovered = int((mask_gt0 & (cov == 0)).sum())

    return {
        "vertices": verts,
        "triangles": tris,
        "uncovered_pixels": uncovered,
        "covered_all_pixels": uncovered == 0,
    }


def _compute_deformable_weights(
    layer_id: str,
    verts: np.ndarray,
    bones_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, List[float]]:
    """Compute exact normalized multi-bone skinning weights (sum == 1.0 per vertex) for deformable layers."""
    n = len(verts)
    if n == 0:
        return {}
    weights: Dict[str, np.ndarray] = {}

    def _head(bid: str) -> Tuple[float, float]:
        p = bones_by_id[bid]["rest_global_position"]
        return float(p[0]), float(p[1])

    if layer_id in ("torso", "patch_torso"):
        # Smooth waist blend between pelvis (below y=312) and torso (above y=292)
        w_pelvis = _smoothstep(292.0, 326.0, verts[:, 1]) * 0.55
        w_torso = 1.0 - w_pelvis
        weights["torso"] = w_torso
        weights["pelvis"] = w_pelvis
    elif layer_id == "neck":
        # Smooth vertical blend torso -> neck -> head
        w_head = _smoothstep(160.0, 148.0, verts[:, 1]) * 0.5
        w_torso = _smoothstep(162.0, 173.0, verts[:, 1]) * 0.5
        w_neck = np.clip(1.0 - w_head - w_torso, 0.0, 1.0)
        weights["torso"] = w_torso
        weights["neck"] = w_neck
        weights["head"] = w_head
    elif layer_id == "hem_front":
        # Smooth cloth gradient from belt_anchor (waist y=338) to hem_front (bottom y>=418)
        w_hem = _smoothstep(338.0, 418.0, verts[:, 1])
        weights["belt_anchor"] = 1.0 - w_hem
        weights["hem_front"] = w_hem
    elif layer_id in ("rear_hem", "patch_rear_hem", "patch_rear_hem_B", "patch_rear_hem_C"):
        # Identical cloth gradient for BOTH rear_hem & patch_rear_hem so they move as one seamless cloth!
        w_rh = _smoothstep(340.0, 445.0, verts[:, 1])
        weights["belt_anchor"] = 1.0 - w_rh
        weights["rear_hem"] = w_rh
    elif layer_id in ("left_upper_arm", "patch_left_upper_arm"):
        p_sh, p_el = _head("left_upper_arm"), _head("left_forearm")
        t = _project_t_along_segment(verts, p_sh, p_el)
        # Keep shoulder strictly bound to left_upper_arm (1:1 pivot with MV-05), smooth blend near elbow (t > 0.85)
        w_fa = _smoothstep(0.84, 1.08, t) * 0.45
        weights["left_upper_arm"] = 1.0 - w_fa
        weights["left_forearm"] = w_fa
    elif layer_id == "left_forearm":
        p_sh, p_el, p_wr = _head("left_upper_arm"), _head("left_forearm"), _head("left_hand")
        t_el = _project_t_along_segment(verts, p_el, p_wr)
        w_ua = (1.0 - _smoothstep(-0.08, 0.16, t_el)) * 0.45
        w_ha = _smoothstep(0.86, 1.06, t_el) * 0.40
        w_fa = np.clip(1.0 - w_ua - w_ha, 0.0, 1.0)
        weights["left_upper_arm"] = w_ua
        weights["left_forearm"] = w_fa
        weights["left_hand"] = w_ha
    elif layer_id in ("right_upper_arm", "patch_right_upper_arm"):
        p_sh, p_el = _head("right_upper_arm"), _head("right_forearm")
        t = _project_t_along_segment(verts, p_sh, p_el)
        w_fa = _smoothstep(0.84, 1.08, t) * 0.45
        weights["right_upper_arm"] = 1.0 - w_fa
        weights["right_forearm"] = w_fa
    elif layer_id == "right_forearm":
        p_el, p_wr = _head("right_forearm"), _head("right_hand")
        t_el = _project_t_along_segment(verts, p_el, p_wr)
        w_ua = (1.0 - _smoothstep(-0.08, 0.16, t_el)) * 0.45
        w_ha = _smoothstep(0.86, 1.06, t_el) * 0.40
        w_fa = np.clip(1.0 - w_ua - w_ha, 0.0, 1.0)
        weights["right_upper_arm"] = w_ua
        weights["right_forearm"] = w_fa
        weights["right_hand"] = w_ha
    elif layer_id == "left_thigh":
        p_hp, p_kn = _head("left_thigh"), _head("left_shin")
        t = _project_t_along_segment(verts, p_hp, p_kn)
        w_sh = _smoothstep(0.88, 1.06, t) * 0.45
        weights["left_thigh"] = 1.0 - w_sh
        weights["left_shin"] = w_sh
    elif layer_id == "left_shin":
        p_kn, p_an = _head("left_shin"), _head("left_boot")
        t = _project_t_along_segment(verts, p_kn, p_an)
        w_th = (1.0 - _smoothstep(-0.06, 0.14, t)) * 0.45
        w_bt = _smoothstep(0.90, 1.08, t) * 0.35
        w_sh = np.clip(1.0 - w_th - w_bt, 0.0, 1.0)
        weights["left_thigh"] = w_th
        weights["left_shin"] = w_sh
        weights["left_boot"] = w_bt
    elif layer_id == "right_thigh":
        p_hp, p_kn = _head("right_thigh"), _head("right_shin")
        t = _project_t_along_segment(verts, p_hp, p_kn)
        w_sh = _smoothstep(0.88, 1.06, t) * 0.45
        weights["right_thigh"] = 1.0 - w_sh
        weights["right_shin"] = w_sh
    elif layer_id == "right_shin":
        p_kn, p_an = _head("right_shin"), _head("right_boot")
        t = _project_t_along_segment(verts, p_kn, p_an)
        w_th = (1.0 - _smoothstep(-0.06, 0.14, t)) * 0.45
        w_bt = _smoothstep(0.90, 1.08, t) * 0.35
        w_sh = np.clip(1.0 - w_th - w_bt, 0.0, 1.0)
        weights["right_thigh"] = w_th
        weights["right_shin"] = w_sh
        weights["right_boot"] = w_bt
    else:
        raise ValueError(f"Unknown deformable layer_id: {layer_id}")

    # Strict normalization so every vertex sums to 1.000000
    total = np.zeros(n, dtype=np.float64)
    for arr in weights.values():
        total += arr
    if np.any(total <= 1e-6):
        raise ValueError(f"Zero total weight vertex in {layer_id}")
    out: Dict[str, List[float]] = {}
    for bid, arr in weights.items():
        out[bid] = [round(float(v), 6) for v in (arr / total)]
    # Fix any rounding residual <= 1e-5 onto the dominant bone per vertex
    keys = list(out.keys())
    for i in range(n):
        s = sum(out[k][i] for k in keys)
        best_k = max(keys, key=lambda k: out[k][i])
        out[best_k][i] = round(out[best_k][i] + (1.0 - s), 6)
    return out


def build_rig_meshes_and_weights(
    rig_spec: Dict[str, Any],
    bundle: Dict[str, Any],
) -> Dict[str, Any]:
    """Build triangulated Polygon2D meshes & weights for all 19 named layers + residual + 4 recovery patches."""
    bones_by_id = {b["id"]: b for b in rig_spec["bones"]}
    meshes: Dict[str, Dict[str, Any]] = {}

    def _build_entry(
        mid: str,
        rgba: np.ndarray,
        texture_rel: str,
        z_index: int,
        is_patch: bool,
        owner_layer: str,
        variant_tags: List[str],
    ) -> Dict[str, Any]:
        mask = rgba[:, :, 3] > 0
        is_rigid = mid in RIGID_ACCESSORY_BONE
        cell_px = 16 if is_rigid else 10
        m = _build_triangulated_mask_mesh(mask, cell_px=cell_px)
        v_arr = np.array(m["vertices"], dtype=np.float64) if m["vertices"] else np.zeros((0, 2))
        if is_rigid:
            owner_bone = RIGID_ACCESSORY_BONE[mid]
            bx, by = bones_by_id[owner_bone]["rest_global_position"]
            local_verts = [[round(float(v[0] - bx), 3), round(float(v[1] - by), 3)] for v in v_arr]
            entry = {
                "id": mid,
                "owner_layer": owner_layer,
                "is_patch": is_patch,
                "variants": variant_tags,
                "texture": texture_rel,
                "z_index": z_index,
                "binding_mode": "rigid_bone_attachment",
                "attach_bone": owner_bone,
                "skeleton_bound": False,
                "uv_px": m["vertices"],
                "vertices_local": local_verts,
                "triangles": m["triangles"],
                "bone_weights": {owner_bone: [1.0] * len(local_verts)},
                "vertex_count": len(local_verts),
                "triangle_count": len(m["triangles"]),
                "uncovered_pixels": m["uncovered_pixels"],
            }
        else:
            bw = _compute_deformable_weights(mid, v_arr, bones_by_id)
            entry = {
                "id": mid,
                "owner_layer": owner_layer,
                "is_patch": is_patch,
                "variants": variant_tags,
                "texture": texture_rel,
                "z_index": z_index,
                "binding_mode": "skeleton_weighted_polygon",
                "attach_bone": None,
                "skeleton_bound": True,
                "uv_px": m["vertices"],
                "vertices_local": m["vertices"],
                "triangles": m["triangles"],
                "bone_weights": bw,
                "vertex_count": len(m["vertices"]),
                "triangle_count": len(m["triangles"]),
                "uncovered_pixels": m["uncovered_pixels"],
            }
        return entry

    all_v = list(VARIANTS)
    for lname in NAMED_19_LAYERS:
        meshes[lname] = _build_entry(
            lname, bundle["layers_19"][lname], f"layers/{lname}.png", Z_ORDER_MAP[lname], False, lname, all_v
        )
    meshes["residual"] = _build_entry(
        "residual", bundle["residual"], "layers/residual.png", Z_ORDER_MAP["residual"], False, "residual", all_v
    )

    # Recovery patches — strictly bound to owner layer's bone weights, NEVER switched per angle!
    meshes["patch_torso"] = _build_entry(
        "patch_torso", bundle["patches"]["torso_B"], "patches/torso_B.png",
        Z_ORDER_MAP["patch_torso"], True, "torso", ["B_full", "B_axilla_C_rear_hem"],
    )
    meshes["patch_left_upper_arm"] = _build_entry(
        "patch_left_upper_arm", bundle["patches"]["left_upper_arm_B"], "patches/left_upper_arm_B.png",
        Z_ORDER_MAP["patch_left_upper_arm"], True, "left_upper_arm", ["B_full", "B_axilla_C_rear_hem"],
    )
    meshes["patch_right_upper_arm"] = _build_entry(
        "patch_right_upper_arm", bundle["patches"]["right_upper_arm_B"], "patches/right_upper_arm_B.png",
        Z_ORDER_MAP["patch_right_upper_arm"], True, "right_upper_arm", ["B_full", "B_axilla_C_rear_hem"],
    )
    meshes["patch_rear_hem_B"] = _build_entry(
        "patch_rear_hem_B", bundle["patches"]["rear_hem_B"], "patches/rear_hem_B.png",
        Z_ORDER_MAP["patch_rear_hem"], True, "rear_hem", ["B_full"],
    )
    meshes["patch_rear_hem_C"] = _build_entry(
        "patch_rear_hem_C", bundle["patches"]["rear_hem_C"], "patches/rear_hem_C.png",
        Z_ORDER_MAP["patch_rear_hem"], True, "rear_hem", ["B_axilla_C_rear_hem"],
    )

    return meshes


def validate_rig_spec_and_meshes(
    rig_spec: Dict[str, Any],
    meshes: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Strict structural validator catching bone cycles/orphans, side swaps, bad weights, bad pivots, and double transforms."""
    errors: List[str] = []
    w, h = rig_spec["canvas_px"]
    mid_x = float(rig_spec.get("body_midline_x", w * 0.5))
    bones = rig_spec.get("bones", [])
    by_id: Dict[str, Dict[str, Any]] = {}

    # 1. Duplicate IDs & root count
    roots: List[str] = []
    for b in bones:
        bid = b["id"]
        if bid in by_id:
            errors.append(f"duplicate_bone_id:{bid}")
        by_id[bid] = b
        if b.get("parent") is None:
            roots.append(bid)
    if len(roots) != 1 or roots[0] != "root":
        errors.append(f"invalid_root_set:{roots}")

    # 2. Missing parent, cycle detection, and pivot / handedness checks
    for b in bones:
        bid = b["id"]
        p = b.get("parent")
        if p is not None and p not in by_id:
            errors.append(f"missing_parent:{bid}->{p}")
            continue
        # Cycle walk
        seen = {bid}
        cur = p
        while cur is not None:
            if cur in seen:
                errors.append(f"bone_cycle:{bid}")
                break
            seen.add(cur)
            cur = by_id.get(cur, {}).get("parent")

        # Pivot bounds check
        hx, hy = float(b["head_px"][0]), float(b["head_px"][1])
        tx, ty = float(b["tail_px"][0]), float(b["tail_px"][1])
        if not (0.0 <= hx <= w and 0.0 <= hy <= h):
            errors.append(f"pivot_out_of_bounds:{bid}:({hx},{hy})")
        if not (0.0 <= tx <= w and 0.0 <= ty <= h):
            errors.append(f"tail_out_of_bounds:{bid}:({tx},{ty})")
        if float(b.get("bone_length_px", 0.0)) <= 1.0:
            errors.append(f"zero_length_bone:{bid}")

        # Handedness check: body LEFT MUST be viewer RIGHT (x > mid_x), body RIGHT MUST be viewer LEFT (x < mid_x)
        side = b.get("body_side")
        if side == "left" and hx <= mid_x:
            errors.append(f"side_swap_left_on_wrong_half:{bid}:x={hx}")
        if side == "right" and hx >= mid_x:
            errors.append(f"side_swap_right_on_wrong_half:{bid}:x={hx}")

    # 3. Mesh coverage, weights, triangles, and double-transform checks
    mesh_summary: Dict[str, Any] = {}
    for mid, m in meshes.items():
        if m.get("skeleton_bound") and m.get("attach_bone") is not None:
            errors.append(f"double_transform_risk:{mid}")
        if not m.get("skeleton_bound") and m.get("attach_bone") not in by_id:
            errors.append(f"invalid_attach_bone:{mid}:{m.get('attach_bone')}")
        if int(m.get("uncovered_pixels", 0)) > 0:
            errors.append(f"mesh_missing_layer_pixels:{mid}:{m['uncovered_pixels']}")

        verts = m.get("uv_px", [])
        n_v = len(verts)
        bw = m.get("bone_weights", {})
        if n_v > 0:
            if not bw:
                errors.append(f"unbound_mesh:{mid}")
            else:
                sums = np.zeros(n_v, dtype=np.float64)
                for b_ref, wlist in bw.items():
                    if b_ref not in by_id:
                        errors.append(f"unknown_weight_bone:{mid}:{b_ref}")
                    if len(wlist) != n_v:
                        errors.append(f"weight_len_mismatch:{mid}:{b_ref}")
                        continue
                    arr = np.array(wlist, dtype=np.float64)
                    if np.any(arr < -1e-6):
                        errors.append(f"negative_weight:{mid}:{b_ref}")
                    sums += arr
                unbound = int((sums <= 1e-4).sum())
                bad_sum = int((np.abs(sums - 1.0) > 1e-3).sum())
                if unbound > 0:
                    errors.append(f"unbound_vertices:{mid}:{unbound}")
                if bad_sum > 0:
                    errors.append(f"weight_sum_not_one:{mid}:{bad_sum}")

        # Rest triangle orientation & degeneracy check
        tris = m.get("triangles", [])
        flipped = 0
        degen = 0
        for t in tris:
            a, b_p, c = verts[t[0]], verts[t[1]], verts[t[2]]
            area = 0.5 * ((b_p[0] - a[0]) * (c[1] - a[1]) - (b_p[1] - a[1]) * (c[0] - a[0]))
            if area < -1e-6:
                flipped += 1
            elif abs(area) <= 1e-6:
                degen += 1
        if flipped > 0:
            errors.append(f"rest_flipped_triangles:{mid}:{flipped}")
        if degen > 0:
            errors.append(f"rest_degenerate_triangles:{mid}:{degen}")

        mesh_summary[mid] = {
            "binding_mode": m["binding_mode"],
            "vertex_count": n_v,
            "triangle_count": len(tris),
            "z_index": m["z_index"],
            "rest_flipped": flipped,
            "rest_degenerate": degen,
            "uncovered_pixels": int(m.get("uncovered_pixels", 0)),
        }

    # 4. Verify all 19 named layers + residual are mapped and local order is acyclic
    for req in NAMED_19_LAYERS + ["residual"]:
        if req not in meshes:
            errors.append(f"missing_mapped_layer:{req}")
    if not (
        meshes.get("hem_front", {}).get("z_index", -1)
        > meshes.get("left_thigh", {}).get("z_index", -1)
        > meshes.get("rear_hem", {}).get("z_index", -1)
    ):
        errors.append("broken_local_hem_thigh_rear_hem_order")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "bone_count": len(bones),
        "mesh_count": len(meshes),
        "mesh_summary": mesh_summary,
    }


# ---------------------------------------------------------------------------
# 3. Pose suite definition (24 poses, exact MV-05 sign conversion!)
# ---------------------------------------------------------------------------


def build_m2_01_pose_suite() -> List[Dict[str, Any]]:
    """Build 24 live-bone test poses covering single-side joints, hem sway, dual-arm combo, and rest cycle.

    Godot 2D sign convention: `godot_rotation_deg = -opencv_ccw_deg` (CW positive in y-down space).
    """
    return [
        {
            "id": "rest_0",
            "group": "rest",
            "label_vi": "Nghỉ 0° (trước chu kỳ)",
            "bone_rot_deg": {},
            "bone_offset_px": {},
            "active_side": "none",
            "expect_still_bones": ["left_upper_arm", "right_upper_arm", "left_thigh", "right_thigh"],
            "mv05_ref": {"kind": "rest"},
        },
        # Left shoulder (body LEFT = viewer RIGHT; abduct outward = Godot -deg = MV-05 +deg)
        {
            "id": "left_shoulder_+10",
            "group": "left_shoulder",
            "label_vi": "Vai trái nâng +10°",
            "bone_rot_deg": {"left_upper_arm": -10.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_upper_arm",
            "expect_follow_children": ["left_forearm", "left_hand"],
            "expect_still_bones": ["right_upper_arm", "right_forearm", "right_hand", "left_thigh", "right_thigh"],
            "mv05_ref": {"kind": "axilla", "side": "left", "angle_key": "+10"},
        },
        {
            "id": "left_shoulder_-10",
            "group": "left_shoulder",
            "label_vi": "Vai trái khép -10°",
            "bone_rot_deg": {"left_upper_arm": 10.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_upper_arm",
            "expect_follow_children": ["left_forearm", "left_hand"],
            "expect_still_bones": ["right_upper_arm", "right_forearm", "right_hand"],
            "mv05_ref": {"kind": "axilla", "side": "left", "angle_key": "-10"},
        },
        {
            "id": "left_shoulder_+25",
            "group": "left_shoulder",
            "label_vi": "Vai trái nâng +25°",
            "bone_rot_deg": {"left_upper_arm": -25.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_upper_arm",
            "expect_follow_children": ["left_forearm", "left_hand"],
            "expect_still_bones": ["right_upper_arm", "right_forearm", "right_hand"],
            "mv05_ref": {"kind": "axilla", "side": "left", "angle_key": "+25"},
        },
        {
            "id": "left_shoulder_-25",
            "group": "left_shoulder",
            "label_vi": "Vai trái khép -25°",
            "bone_rot_deg": {"left_upper_arm": 25.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_upper_arm",
            "expect_follow_children": ["left_forearm", "left_hand"],
            "expect_still_bones": ["right_upper_arm", "right_forearm", "right_hand"],
            "mv05_ref": {"kind": "axilla", "side": "left", "angle_key": "-25"},
        },
        # Right shoulder (body RIGHT = viewer LEFT; abduct outward = Godot +deg = MV-05 -deg)
        {
            "id": "right_shoulder_-10",
            "group": "right_shoulder",
            "label_vi": "Vai phải nâng -10°",
            "bone_rot_deg": {"right_upper_arm": 10.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_upper_arm",
            "expect_follow_children": ["right_forearm", "right_hand"],
            "expect_still_bones": ["left_upper_arm", "left_forearm", "left_hand"],
            "mv05_ref": {"kind": "axilla", "side": "right", "angle_key": "-10"},
        },
        {
            "id": "right_shoulder_+10",
            "group": "right_shoulder",
            "label_vi": "Vai phải khép +10°",
            "bone_rot_deg": {"right_upper_arm": -10.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_upper_arm",
            "expect_follow_children": ["right_forearm", "right_hand"],
            "expect_still_bones": ["left_upper_arm", "left_forearm", "left_hand"],
            "mv05_ref": {"kind": "axilla", "side": "right", "angle_key": "+10"},
        },
        {
            "id": "right_shoulder_-25",
            "group": "right_shoulder",
            "label_vi": "Vai phải nâng -25°",
            "bone_rot_deg": {"right_upper_arm": 25.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_upper_arm",
            "expect_follow_children": ["right_forearm", "right_hand"],
            "expect_still_bones": ["left_upper_arm", "left_forearm", "left_hand"],
            "mv05_ref": {"kind": "axilla", "side": "right", "angle_key": "-25"},
        },
        {
            "id": "right_shoulder_+25",
            "group": "right_shoulder",
            "label_vi": "Vai phải khép +25°",
            "bone_rot_deg": {"right_upper_arm": -25.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_upper_arm",
            "expect_follow_children": ["right_forearm", "right_hand"],
            "expect_still_bones": ["left_upper_arm", "left_forearm", "left_hand"],
            "mv05_ref": {"kind": "axilla", "side": "right", "angle_key": "+25"},
        },
        # Elbows
        {
            "id": "left_elbow_+25",
            "group": "elbow",
            "label_vi": "Khuỷu trái gập +25°",
            "bone_rot_deg": {"left_forearm": -25.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_forearm",
            "expect_follow_children": ["left_hand"],
            "expect_still_bones": ["left_upper_arm", "right_upper_arm", "right_forearm", "right_hand"],
            "mv05_ref": None,
        },
        {
            "id": "right_elbow_-25",
            "group": "elbow",
            "label_vi": "Khuỷu phải gập -25°",
            "bone_rot_deg": {"right_forearm": 25.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_forearm",
            "expect_follow_children": ["right_hand"],
            "expect_still_bones": ["right_upper_arm", "left_upper_arm", "left_forearm", "left_hand"],
            "mv05_ref": None,
        },
        # Wrists
        {
            "id": "left_wrist_+20",
            "group": "wrist",
            "label_vi": "Cổ tay trái gập +20°",
            "bone_rot_deg": {"left_hand": -20.0},
            "bone_offset_px": {},
            "active_side": "left_arm",
            "moved_parent": "left_hand",
            "expect_follow_children": [],
            "expect_still_bones": ["left_upper_arm", "left_forearm", "right_upper_arm", "right_hand"],
            "mv05_ref": None,
        },
        {
            "id": "right_wrist_-20",
            "group": "wrist",
            "label_vi": "Cổ tay phải gập -20°",
            "bone_rot_deg": {"right_hand": 20.0},
            "bone_offset_px": {},
            "active_side": "right_arm",
            "moved_parent": "right_hand",
            "expect_follow_children": [],
            "expect_still_bones": ["right_upper_arm", "right_forearm", "left_upper_arm", "left_hand"],
            "mv05_ref": None,
        },
        # Knees
        {
            "id": "left_knee_+18",
            "group": "knee",
            "label_vi": "Gối trái gập +18°",
            "bone_rot_deg": {"left_shin": -18.0},
            "bone_offset_px": {},
            "active_side": "left_leg",
            "moved_parent": "left_shin",
            "expect_follow_children": ["left_boot"],
            "expect_still_bones": ["left_thigh", "right_thigh", "right_shin", "right_boot"],
            "mv05_ref": None,
        },
        {
            "id": "right_knee_-18",
            "group": "knee",
            "label_vi": "Gối phải gập -18°",
            "bone_rot_deg": {"right_shin": 18.0},
            "bone_offset_px": {},
            "active_side": "right_leg",
            "moved_parent": "right_shin",
            "expect_follow_children": ["right_boot"],
            "expect_still_bones": ["right_thigh", "left_thigh", "left_shin", "left_boot"],
            "mv05_ref": None,
        },
        # Thigh abduct & shift (exact MV-05 comparison!)
        {
            "id": "left_thigh_abduct_+20",
            "group": "thigh",
            "label_vi": "Đùi trái dang +20°",
            "bone_rot_deg": {"left_thigh": -20.0},
            "bone_offset_px": {},
            "active_side": "left_leg",
            "moved_parent": "left_thigh",
            "expect_follow_children": ["left_shin", "left_boot"],
            "expect_still_bones": ["right_thigh", "right_shin", "right_boot", "hem_front", "rear_hem"],
            "mv05_ref": {"kind": "thigh_abduct", "side": "left", "pose_key": "abduct_20"},
        },
        {
            "id": "right_thigh_abduct_-20",
            "group": "thigh",
            "label_vi": "Đùi phải dang -20°",
            "bone_rot_deg": {"right_thigh": 20.0},
            "bone_offset_px": {},
            "active_side": "right_leg",
            "moved_parent": "right_thigh",
            "expect_follow_children": ["right_shin", "right_boot"],
            "expect_still_bones": ["left_thigh", "left_shin", "left_boot", "hem_front", "rear_hem"],
            "mv05_ref": {"kind": "thigh_abduct", "side": "right", "pose_key": "abduct_20"},
        },
        {
            "id": "left_thigh_shift_+9",
            "group": "thigh",
            "label_vi": "Đùi trái dịch +9 px",
            "bone_rot_deg": {},
            "bone_offset_px": {"left_thigh": [9.0, 0.0]},
            "active_side": "left_leg",
            "moved_parent": "left_thigh",
            "expect_follow_children": ["left_shin", "left_boot"],
            "expect_still_bones": ["right_thigh", "right_shin", "right_boot"],
            "mv05_ref": {"kind": "thigh_abduct", "side": "left", "pose_key": "shift_out_9"},
        },
        {
            "id": "right_thigh_shift_-9",
            "group": "thigh",
            "label_vi": "Đùi phải dịch -9 px",
            "bone_rot_deg": {},
            "bone_offset_px": {"right_thigh": [-9.0, 0.0]},
            "active_side": "right_leg",
            "moved_parent": "right_thigh",
            "expect_follow_children": ["right_shin", "right_boot"],
            "expect_still_bones": ["left_thigh", "left_shin", "left_boot"],
            "mv05_ref": {"kind": "thigh_abduct", "side": "right", "pose_key": "shift_out_9"},
        },
        # Front & Rear hem sway measured SEPARATELY!
        {
            "id": "hem_front_sway_+10",
            "group": "hem",
            "label_vi": "Tà trước lắc +10°",
            "bone_rot_deg": {"hem_front": -10.0},
            "bone_offset_px": {},
            "active_side": "center",
            "moved_parent": "hem_front",
            "expect_follow_children": [],
            "expect_still_bones": ["rear_hem", "left_thigh", "right_thigh", "belt_anchor"],
            "mv05_ref": None,
        },
        {
            "id": "rear_hem_sway_+12",
            "group": "rear_hem",
            "label_vi": "Tà sau xoay riêng +12°",
            "bone_rot_deg": {"rear_hem": -12.0},
            "bone_offset_px": {},
            "active_side": "center",
            "moved_parent": "rear_hem",
            "expect_follow_children": [],
            "expect_still_bones": ["hem_front", "left_thigh", "right_thigh", "belt_anchor"],
            "mv05_ref": {"kind": "rear_hem_sway", "pose_key": "rot_+12"},
        },
        {
            "id": "rear_hem_sway_-12",
            "group": "rear_hem",
            "label_vi": "Tà sau xoay riêng -12°",
            "bone_rot_deg": {"rear_hem": 12.0},
            "bone_offset_px": {},
            "active_side": "center",
            "moved_parent": "rear_hem",
            "expect_follow_children": [],
            "expect_still_bones": ["hem_front", "left_thigh", "right_thigh", "belt_anchor"],
            "mv05_ref": {"kind": "rear_hem_sway", "pose_key": "rot_-12"},
        },
        {
            "id": "rear_hem_shift_+9",
            "group": "rear_hem",
            "label_vi": "Tà sau dịch riêng +9 px",
            "bone_rot_deg": {},
            "bone_offset_px": {"rear_hem": [9.0, 0.0]},
            "active_side": "center",
            "moved_parent": "rear_hem",
            "expect_follow_children": [],
            "expect_still_bones": ["hem_front", "left_thigh", "right_thigh", "belt_anchor"],
            "mv05_ref": {"kind": "rear_hem_sway", "pose_key": "dx_+9"},
        },
        # Dual-arm coordinated chain combo!
        {
            "id": "dual_arm_combo",
            "group": "combo",
            "label_vi": "Phối hợp hai tay (vai±20° · khuỷu±18° · cổ tay±12°)",
            "bone_rot_deg": {
                "left_upper_arm": -20.0,
                "left_forearm": -18.0,
                "left_hand": -12.0,
                "right_upper_arm": 20.0,
                "right_forearm": 18.0,
                "right_hand": 12.0,
            },
            "bone_offset_px": {},
            "active_side": "both_arms",
            "moved_parent": "left_upper_arm",
            "expect_follow_children": ["left_forearm", "left_hand", "right_forearm", "right_hand"],
            "expect_still_bones": ["pelvis", "torso", "head", "left_thigh", "right_thigh", "rear_hem"],
            "mv05_ref": None,
        },
        # Return to rest 0 deg after full pose cycle!
        {
            "id": "rest_0_after_cycle",
            "group": "rest",
            "label_vi": "Nghỉ 0° (sau chu kỳ)",
            "bone_rot_deg": {},
            "bone_offset_px": {},
            "active_side": "none",
            "expect_still_bones": ["left_upper_arm", "right_upper_arm", "left_thigh", "right_thigh", "rear_hem"],
            "mv05_ref": {"kind": "rest"},
        },
    ]


# ---------------------------------------------------------------------------
# 4. Bundle Exporter (copies immutable assets + rig_spec + meshes + poses)
# ---------------------------------------------------------------------------


def export_m2_01_bundle(
    out_dir: Path,
    src_info: Dict[str, Any],
    bundle: Dict[str, Any],
    rig_spec: Dict[str, Any],
    meshes: Dict[str, Dict[str, Any]],
    poses: List[Dict[str, Any]],
) -> Path:
    bdir = out_dir / "bundle"
    (bdir / "layers").mkdir(parents=True, exist_ok=True)
    (bdir / "patches").mkdir(parents=True, exist_ok=True)

    for lname in NAMED_19_LAYERS:
        _save_png(bdir / "layers" / f"{lname}.png", bundle["layers_19"][lname])
    _save_png(bdir / "layers" / "residual.png", bundle["residual"])
    _save_png(bdir / "reassembled.png", bundle["reassembled"])

    for pk, arr in bundle["patches"].items():
        _save_png(bdir / "patches" / f"{pk}.png", arr)

    _write_json(bdir / "rig_spec.json", rig_spec)
    _write_json(bdir / "meshes.json", {"schema_version": RIG_SCHEMA_VERSION, "variants": list(VARIANTS), "meshes": meshes})
    _write_json(bdir / "poses.json", {"schema_version": RIG_SCHEMA_VERSION, "poses": poses})
    _write_json(bdir / "bundle_inputs.json", src_info)
    return bdir


# ---------------------------------------------------------------------------
# 5. Post-Godot Quantitative Evaluator & MV-05 Comparison
# ---------------------------------------------------------------------------


def _count_stray_components(alpha_ge128: np.ndarray, min_main_ratio: float = 0.05) -> Tuple[int, int]:
    n_cc, lbl, stats, _ = cv2.connectedComponentsWithStats(alpha_ge128.astype(np.uint8), connectivity=8)
    if n_cc <= 2:
        return 0, 0
    areas = [int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n_cc)]
    max_a = max(areas)
    stray_cc = 0
    stray_px = 0
    for a in areas:
        if a < max(12, int(min_main_ratio * max_a)):
            stray_cc += 1
            stray_px += a
    return stray_cc, stray_px


def _premul_rgb_u8(rgba: np.ndarray) -> np.ndarray:
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    return np.clip(np.rint(rgba[:, :, :3].astype(np.float32) * a), 0, 255).astype(np.uint8)


def evaluate_godot_rig_renders(
    out_dir: Path,
    bundle: Dict[str, Any],
    rig_spec: Dict[str, Any],
    poses: List[Dict[str, Any]],
    mv05_manifest: Dict[str, Any],
) -> Dict[str, Any]:
    """Evaluate all 72 real Godot GPU SubViewport renders + live Skeleton2D/Bone2D traces."""
    rdir = out_dir / "godot_renders"
    reas = bundle["reassembled"]
    layers = bundle["layers_19"]
    h, w = reas.shape[:2]
    span_y = float(bundle["char_span_y"])
    r_joint = max(4, int(round(0.025 * span_y)))  # 20 px on front_m1 (exact MV-03/MV-05!)
    ell_j = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_joint + 1, 2 * r_joint + 1))

    # Build exact MV-03/MV-05 evaluation masks for direct apples-to-apples comparison
    torso_op = layers["torso"][:, :, 3] >= 128
    arm_masks: Dict[str, Dict[str, np.ndarray]] = {}
    for side in ("left", "right"):
        chain = [f"{side}_upper_arm", f"{side}_forearm", f"{side}_hand"]
        a0 = np.zeros((h, w), dtype=bool)
        for c in chain:
            a0 |= layers[c][:, :, 3] >= 128
        a0_up = layers[f"{side}_upper_arm"][:, :, 3] >= 128
        j_band = (cv2.dilate(torso_op.astype(np.uint8), ell_j) > 0) & a0_up
        arm_masks[side] = {"A_0": a0, "J_band": j_band, "arm_area": int(a0.sum()), "j_band_area": int(j_band.sum())}

    # Exact MV-05 rear-hem & thigh evaluation bands
    rh_vis = layers["rear_hem"][:, :, 3] >= 128
    above_rear_op = np.zeros((h, w), dtype=bool)
    for k in NAMED_19_LAYERS:
        if k != "rear_hem":
            above_rear_op |= layers[k][:, :, 3] >= 128
    r_near = max(6, int(round(0.015 * span_y)))
    rh_near_band = rh_vis & (cv2.distanceTransform((~above_rear_op).astype(np.uint8), cv2.DIST_L2, 5) <= float(r_near))

    # Back envelope from MV-05 `rear_hem_C_allowed.png` + `rear_hem` for exact thigh reveal zone
    mv05_front_dir = Path(mv05_manifest["targets"]["front_m1"]["rear_hem"]["visual_sheet"]).parent.parent
    rh_c_allow = _load_rgba(mv05_front_dir / "allowed_masks/rear_hem_C_allowed.png")[:, :, 0] > 127
    thigh_zones: Dict[str, np.ndarray] = {}
    for side in ("left", "right"):
        t_op = layers[f"{side}_thigh"][:, :, 3] >= 128
        thigh_zones[side] = t_op & rh_c_allow

    # Local joint seam bands for elbow, wrist, knee, hem_front
    def _seam_band(a_name: str, b_name: str, rad: int = 12) -> np.ndarray:
        ma = layers[a_name][:, :, 3] >= 128
        mb = layers[b_name][:, :, 3] >= 128
        se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1))
        return ((cv2.dilate(ma.astype(np.uint8), se) > 0) & mb) | ((cv2.dilate(mb.astype(np.uint8), se) > 0) & ma)

    joint_bands = {
        "left_elbow": _seam_band("left_upper_arm", "left_forearm", 12),
        "right_elbow": _seam_band("right_upper_arm", "right_forearm", 12),
        "left_wrist": _seam_band("left_forearm", "left_hand", 10),
        "right_wrist": _seam_band("right_forearm", "right_hand", 10),
        "left_knee": _seam_band("left_thigh", "left_shin", 14),
        "right_knee": _seam_band("right_thigh", "right_shin", 14),
        "hem_front": _seam_band("belt", "hem_front", 10),
    }

    # Static protected masks (hair, face, belt when moving limbs below them)
    hair_face_255 = (layers["hair"][:, :, 3] == 255) | (layers["face"][:, :, 3] == 255)

    # Load single-polygon SubViewport reference render of reassembled.png
    ref_reas_path = rdir / "rest_ref_reassembled.png"
    if not ref_reas_path.is_file():
        raise FileNotFoundError(f"Missing Godot reference render: {ref_reas_path}")
    godot_ref_reas = _load_rgba(ref_reas_path)

    variants_eval: Dict[str, Any] = {}
    rest_imgs_by_var: Dict[str, np.ndarray] = {}
    mv05_front = mv05_manifest["targets"]["front_m1"]

    for vid in VARIANTS:
        trace_path = rdir / f"godot_rig_trace_{vid}.json"
        if not trace_path.is_file():
            raise FileNotFoundError(f"Missing Godot rig trace for {vid}: {trace_path}")
        trace = _read_json(trace_path)
        if not trace.get("all_ok"):
            raise RuntimeError(f"Godot rig trace reported failure for {vid}: {trace.get('errors')}")

        im_rest0 = _load_rgba(rdir / vid / "rest_0.png")
        im_rest_after = _load_rgba(rdir / vid / "rest_0_after_cycle.png")
        rest_imgs_by_var[vid] = im_rest0

        # Separate rasterization diff from geometric error at rest 0 deg!
        opaque_m = reas[:, :, 3] == 255
        semi_m = (reas[:, :, 3] > 0) & (reas[:, :, 3] < 255)
        opaque_diff_vs_raw = int(np.any(im_rest0[opaque_m] != reas[opaque_m], axis=1).sum())
        diff_vs_godot_ref = int(np.any(im_rest0 != godot_ref_reas, axis=2).sum())
        drift_after_cycle_px = int(np.any(im_rest0 != im_rest_after, axis=2).sum())

        # Check premultiplied RGB residual on semi-transparent edge pixels (pure OpenGL rasterization effect)
        reas_premul = _premul_rgb_u8(reas)
        semi_alpha_diff = int((im_rest0[semi_m, 3] != reas[semi_m, 3]).sum())
        semi_premul_rgb_max_err = int(
            np.abs(im_rest0[semi_m, :3].astype(np.int16) - reas_premul[semi_m].astype(np.int16)).max()
        ) if semi_m.any() else 0

        # Bone & mesh trace aggregation
        max_bone_drift = float(trace.get("max_return_to_rest_bone_drift_px", 0.0))
        total_flipped = 0
        total_degen = 0
        total_unbound = 0
        total_double_xform = 0
        all_child_follow = True
        all_opposite_still = True

        poses_eval: Dict[str, Any] = {}
        trace_poses = trace["poses"]
        for p in poses:
            pid = p["id"]
            tp = trace_poses[pid]
            im = _load_rgba(rdir / vid / f"{pid}.png")
            comp_op = im[:, :, 3] >= 128

            p_flip = int(tp["mesh_totals"]["flipped_triangles"])
            p_deg = int(tp["mesh_totals"]["degenerate_triangles"])
            p_unb = int(tp["mesh_totals"]["unbound_vertices"])
            p_dbl = int(tp["mesh_totals"]["double_transform_meshes"])
            total_flipped += p_flip
            total_degen += p_deg
            total_unbound += p_unb
            total_double_xform += p_dbl
            if not tp.get("child_follows_parent_ok", True):
                all_child_follow = False
            if not tp.get("opposite_side_still_ok", True):
                all_opposite_still = False

            # Protected region check (hair+face must remain unchanged when moving limbs/hem)
            prot_leak = 0
            if p["group"] not in ("rest",):
                prot_leak = int(np.any(im[hair_face_255] != im_rest0[hair_face_255], axis=1).sum())

            # Edge clipping check (foreground pixels touching 1px canvas boundary compared to rest)
            border_m = np.zeros((h, w), dtype=bool)
            border_m[0, :] = True
            border_m[-1, :] = True
            border_m[:, 0] = True
            border_m[:, -1] = True
            new_border_clip = int((comp_op & border_m & ~(im_rest0[:, :, 3] >= 128)).sum())

            stray_cc, stray_px = _count_stray_components(comp_op)

            entry: Dict[str, Any] = {
                "label_vi": p["label_vi"],
                "group": p["group"],
                "flipped_triangles": p_flip,
                "degenerate_triangles": p_deg,
                "unbound_vertices": p_unb,
                "double_transform_meshes": p_dbl,
                "child_follows_parent_ok": bool(tp.get("child_follows_parent_ok", True)),
                "opposite_side_still_ok": bool(tp.get("opposite_side_still_ok", True)),
                "protected_hair_face_leak_px": prot_leak,
                "new_canvas_border_clip_px": new_border_clip,
                "stray_components": stray_cc,
                "stray_pixels": stray_px,
            }

            # Region-specific quantitative metrics + direct MV-05 reference
            grp = p["group"]
            if grp in ("left_shoulder", "right_shoulder"):
                side = "left" if grp == "left_shoulder" else "right"
                am = arm_masks[side]
                vac = am["A_0"] & (~comp_op)
                jgap = vac & am["J_band"]
                vbg = vac & (~am["J_band"])
                entry["denominator_j_band_px"] = am["j_band_area"]
                entry["denominator_arm_px"] = am["arm_area"]
                entry["joint_gap_px"] = int(jgap.sum())
                entry["joint_gap_pct_of_jband"] = round(int(jgap.sum()) / max(1, am["j_band_area"]) * 100.0, 2)
                entry["vacated_background_px"] = int(vbg.sum())
                # Attach exact MV-05 counterpart number for side-by-side table
                ak = p["mv05_ref"]["angle_key"]
                mv_var = "motion_A" if vid == "A_split" else "motion_B"
                entry["mv05_counterpart_gap_px"] = int(mv05_front["axilla"][mv_var]["arms"][side]["angles"][ak]["joint_gap_px"])
                entry["delta_vs_mv05_px"] = entry["joint_gap_px"] - entry["mv05_counterpart_gap_px"]

            elif grp == "thigh":
                side = "left" if pid.startswith("left_") else "right"
                tz = thigh_zones[side]
                rev = tz & (~comp_op)
                entry["denominator_rear_zone_px"] = int(tz.sum())
                entry["revealed_bg_behind_thigh_px"] = int(rev.sum())
                entry["revealed_bg_pct"] = round(int(rev.sum()) / max(1, int(tz.sum())) * 100.0, 2)
                pk = p["mv05_ref"]["pose_key"]
                mv_key = {"A_split": "motion_A_split", "B_full": "motion_B", "B_axilla_C_rear_hem": "motion_C"}[vid]
                entry["mv05_counterpart_revealed_px"] = int(
                    mv05_front["rear_hem"][mv_key]["thigh_motion_reveals"][side][pk]["revealed_bg_with_patch_px"]
                )
                entry["delta_vs_mv05_px"] = entry["revealed_bg_behind_thigh_px"] - entry["mv05_counterpart_revealed_px"]

            elif grp == "rear_hem":
                gap_rh = rh_near_band & (~comp_op)
                entry["denominator_near_band_px"] = int(rh_near_band.sum())
                entry["near_gap_px"] = int(gap_rh.sum())
                entry["near_gap_pct"] = round(int(gap_rh.sum()) / max(1, int(rh_near_band.sum())) * 100.0, 2)
                pk = p["mv05_ref"]["pose_key"]
                mv_key = {"A_split": "motion_A_split", "B_full": "motion_B", "B_axilla_C_rear_hem": "motion_C"}[vid]
                entry["mv05_counterpart_near_gap_px"] = int(
                    mv05_front["rear_hem"][mv_key]["rear_hem_sway"][pk]["near_gap_recovered_px"]
                )
                entry["delta_vs_mv05_px"] = entry["near_gap_px"] - entry["mv05_counterpart_near_gap_px"]

            elif grp in ("elbow", "wrist", "knee", "hem"):
                jkey = pid.rsplit("_", 1)[0] if grp != "hem" else "hem_front"
                jb = joint_bands[jkey]
                jgap = jb & (~comp_op)
                entry["denominator_seam_band_px"] = int(jb.sum())
                entry["joint_gap_px"] = int(jgap.sum())
                entry["joint_gap_pct"] = round(int(jgap.sum()) / max(1, int(jb.sum())) * 100.0, 2)

            elif grp == "combo":
                # Measure both shoulders + both elbows at their LIVE moved elbow positions (warped by parent shoulder!)
                lg = int((arm_masks["left"]["A_0"] & (~comp_op) & arm_masks["left"]["J_band"]).sum())
                rg = int((arm_masks["right"]["A_0"] & (~comp_op) & arm_masks["right"]["J_band"]).sum())
                bones_map = {b["id"]: b["rest_global_position"] for b in rig_spec["bones"]}
                lp_sh = tuple(bones_map["left_upper_arm"])
                rp_sh = tuple(bones_map["right_upper_arm"])
                # OpenCV CCW deg = -Godot deg (+20 for left, -20 for right)
                M_l = cv2.getRotationMatrix2D(lp_sh, 20.0, 1.0)
                M_r = cv2.getRotationMatrix2D(rp_sh, -20.0, 1.0)
                le_live = cv2.warpAffine(joint_bands["left_elbow"].astype(np.uint8) * 255, M_l, (w, h), flags=cv2.INTER_NEAREST) > 127
                re_live = cv2.warpAffine(joint_bands["right_elbow"].astype(np.uint8) * 255, M_r, (w, h), flags=cv2.INTER_NEAREST) > 127
                le = int((le_live & (~comp_op)).sum())
                re = int((re_live & (~comp_op)).sum())
                entry["left_shoulder_gap_px"] = lg
                entry["right_shoulder_gap_px"] = rg
                entry["left_elbow_gap_px"] = le
                entry["right_elbow_gap_px"] = re
                entry["total_combo_gap_px"] = lg + rg + le + re

            poses_eval[pid] = entry

        variants_eval[vid] = {
            "variant_id": vid,
            "godot_renderer": trace.get("renderer", "unknown"),
            "godot_display": trace.get("display", "unknown"),
            "rest_integrity": {
                "logical_rgba_diff_px": bundle["rest_logical_diff"][vid],
                "godot_opaque_diff_vs_raw_px": opaque_diff_vs_raw,
                "godot_diff_vs_subviewport_ref_px": diff_vs_godot_ref,
                "opengl_premul_semi_alpha_diff_px": semi_alpha_diff,
                "opengl_premul_semi_rgb_max_err": semi_premul_rgb_max_err,
                "drift_after_cycle_rgba_px": drift_after_cycle_px,
                "max_return_to_rest_bone_drift_px": max_bone_drift,
            },
            "rig_health": {
                "total_flipped_triangles": total_flipped,
                "total_degenerate_triangles": total_degen,
                "total_unbound_vertices": total_unbound,
                "total_double_transform_meshes": total_double_xform,
                "all_child_follows_parent_ok": all_child_follow,
                "all_opposite_side_still_ok": all_opposite_still,
            },
            "poses": poses_eval,
        }

    # Cross-variant rest 0 deg invariance (A_split == B_full == B_axilla_C_rear_hem in Godot SubViewport!)
    rest_diff_A_B = int(np.any(rest_imgs_by_var["A_split"] != rest_imgs_by_var["B_full"], axis=2).sum())
    rest_diff_A_BC = int(np.any(rest_imgs_by_var["A_split"] != rest_imgs_by_var["B_axilla_C_rear_hem"], axis=2).sum())

    return {
        "cross_variant_rest_0deg_diff": {
            "A_split_vs_B_full_px": rest_diff_A_B,
            "A_split_vs_B_axilla_C_rear_hem_px": rest_diff_A_BC,
            "zero_patch_leak_at_rest_verified": (rest_diff_A_B == 0 and rest_diff_A_BC == 0),
        },
        "variants": variants_eval,
    }


# ---------------------------------------------------------------------------
# 6. Visual Sheet Generators (Light/Dark Closeups + Skeleton/Mesh Overlay)
# ---------------------------------------------------------------------------


def _crop_fit(rgb: np.ndarray, box: Tuple[int, int, int, int], tw: int, th: int, bg: Tuple[int, int, int]) -> Image.Image:
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    crop = Image.fromarray(rgb[y0:y1, x0:x1], mode="RGB")
    cw, ch = crop.size
    sc = min((tw - 8) / max(1, cw), (th - 8) / max(1, ch))
    nw, nh = max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))
    res = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    tile = Image.new("RGB", (tw, th), bg)
    tile.paste(res, ((tw - nw) // 2, (th - nh) // 2))
    return tile


def _unpremul_for_display(rgba: np.ndarray) -> np.ndarray:
    """Convert Godot SubViewport premultiplied RGBA8 back to straight RGBA8 for clean light/dark compositing."""
    out = rgba.copy()
    a = rgba[:, :, 3].astype(np.float32)
    semi = (a > 0) & (a < 255)
    if semi.any():
        scale = 255.0 / a[semi, None]
        out[semi, :3] = np.clip(np.rint(rgba[semi, :3].astype(np.float32) * scale), 0, 255).astype(np.uint8)
    return out


def render_m2_01_visual_sheets(
    out_dir: Path,
    rig_spec: Dict[str, Any],
    meshes: Dict[str, Dict[str, Any]],
    eval_doc: Dict[str, Any],
) -> Dict[str, str]:
    rdir = out_dir / "godot_renders"
    vdir = out_dir / "visuals"
    vdir.mkdir(parents=True, exist_ok=True)

    f_title = _load_font(19, bold=True)
    f_sub = _load_font(13, bold=False)
    f_hdr = _load_font(13, bold=True)
    f_row = _load_font(13, bold=True)
    light_bg = (245, 247, 250)
    dark_bg = (26, 30, 40)

    def _load_disp(vid: str, pid: str) -> np.ndarray:
        return _unpremul_for_display(_load_rgba(rdir / vid / f"{pid}.png"))

    # Sheet 1: Full-body Skeleton2D + Bone2D + Polygon2D Mesh overview + Key Poses (B_full)
    s1_path = vdir / "m2_01_skeleton_and_poses_overview.png"
    tw, th = 220, 460
    cols = [
        "1. Cây xương 22 Bone2D",
        "2. Lưới Polygon2D (19 lớp)",
        "3. Vai trái +25° (B)",
        "4. Khuỷu +25° / Gối +18°",
        "5. Phối hợp 2 tay (B)",
        "6. Về nghỉ 0° (0 trôi)",
    ]
    margin_l, margin_r, gap, header_h, footer_h = 20, 20, 10, 78, 44
    total_w = margin_l + len(cols) * tw + (len(cols) - 1) * gap + margin_r
    total_h = header_h + 2 * th + gap + footer_h
    sheet1 = Image.new("RGB", (total_w, total_h), light_bg)
    draw1 = ImageDraw.Draw(sheet1)
    draw1.text((18, 12), "M2-01 · Gắn xương thật Skeleton2D / Bone2D / Polygon2D trong Godot 4.7.2 (front M1)", fill=(20, 26, 38), font=f_title)
    draw1.text((18, 38), "Ảnh chụp trực tiếp từ SubViewport Godot GPU (hàng trên: nền sáng #F5F7FA · hàng dưới: nền tối #1A1E28).", fill=(68, 78, 94), font=f_sub)
    for ci, cl in enumerate(cols):
        draw1.text((margin_l + ci * (tw + gap) + 4, header_h - 20), cl, fill=(28, 38, 56), font=f_hdr)

    rest_b = _load_disp("B_full", "rest_0")
    sh25_b = _load_disp("B_full", "left_shoulder_+25")
    el_b = _load_disp("B_full", "left_elbow_+25")
    combo_b = _load_disp("B_full", "dual_arm_combo")
    after_b = _load_disp("B_full", "rest_0_after_cycle")
    full_box = (0, 0, 349, 887)

    for ri, bg in enumerate([light_bg, dark_bg]):
        py = header_h + ri * (th + gap)
        # Col 1: Skeleton overlay
        sk_img = Image.fromarray(_composite_on_bg(rest_b, bg), mode="RGB")
        sd = ImageDraw.Draw(sk_img)
        for b in rig_spec["bones"]:
            hx, hy = b["head_px"]
            tx, ty = b["tail_px"]
            col = (240, 85, 75) if b["body_side"] == "left" else ((75, 165, 245) if b["body_side"] == "right" else (245, 195, 65))
            sd.line([(hx, hy), (tx, ty)], fill=col, width=3)
            r = 4
            fill_p = (255, 230, 80) if b["visibility_status"] == "occluded_estimated" else (70, 235, 175)
            sd.ellipse([hx - r, hy - r, hx + r, hy + r], fill=fill_p, outline=(15, 18, 25), width=1)
        # Col 2: Mesh wireframe overlay
        ms_img = Image.fromarray(_composite_on_bg(rest_b, bg), mode="RGB")
        md = ImageDraw.Draw(ms_img)
        for mid, m in meshes.items():
            if m["is_patch"]:
                continue
            verts = m["uv_px"]
            wcol = (60, 215, 165) if m["skeleton_bound"] else (245, 175, 70)
            for t in m["triangles"]:
                p0, p1, p2 = tuple(verts[t[0]]), tuple(verts[t[1]]), tuple(verts[t[2]])
                md.line([p0, p1, p2, p0], fill=wcol, width=1)

        row_tiles = [
            np.array(sk_img),
            np.array(ms_img),
            _composite_on_bg(sh25_b, bg),
            _composite_on_bg(el_b, bg),
            _composite_on_bg(combo_b, bg),
            _composite_on_bg(after_b, bg),
        ]
        for ci, rgb in enumerate(row_tiles):
            px = margin_l + ci * (tw + gap)
            sheet1.paste(_crop_fit(rgb, full_box, tw, th, bg), (px, py))
            draw1.rectangle([px, py, px + tw - 1, py + th - 1], outline=(170, 180, 195), width=2)
    draw1.text((18, total_h - 30), "Cột 1: Xanh ngọc = khớp quan sát | Vàng = khớp bị che ước lượng | Đỏ = bên trái cơ thể | Xanh dương = bên phải. Cột 2: Xanh = Polygon2D có trọng số | Cam = phụ kiện cứng.", fill=(55, 65, 82), font=f_sub)
    sheet1.save(s1_path, format="PNG", compress_level=6)

    # Sheet 2: Axilla & Dual-Arm Combo Closeup (A_split vs B_full vs B_axilla_C_rear_hem on light & dark bg)
    s2_path = vdir / "m2_01_axilla_and_arm_closeups.png"
    tw2, th2 = 225, 235
    margin_l2 = 165
    cols2 = ["A_split (nền sáng)", "B_full (nền sáng)", "B_vai+C_ta (nền sáng)", "B_full (nền tối)", "B_vai+C_ta (nền tối)"]
    rows2 = [
        ("Vai trái +25°\n(nâng ngoài)", "left_shoulder_+25", (150, 155, 345, 365)),
        ("Vai phải -25°\n(nâng ngoài)", "right_shoulder_-25", (5, 155, 200, 365)),
        ("Khuỷu trái +25°\n(biến dạng mềm)", "left_elbow_+25", (200, 230, 349, 465)),
        ("Phối hợp 2 tay\n(vai±20·khuỷu±18)", "dual_arm_combo", (5, 155, 345, 455)),
    ]
    w2 = margin_l2 + len(cols2) * tw2 + (len(cols2) - 1) * gap + margin_r
    h2 = header_h + len(rows2) * th2 + (len(rows2) - 1) * gap + footer_h
    sheet2 = Image.new("RGB", (w2, h2), light_bg)
    draw2 = ImageDraw.Draw(sheet2)
    draw2.text((18, 12), "M2-01 · Cận cảnh Vai / Nách, Khuỷu và Chuỗi phối hợp 2 tay (Godot Skeleton2D thật)", fill=(20, 26, 38), font=f_title)
    draw2.text((18, 38), "Đối chứng A_split (chưa bù) vs B_full (B toàn thân) vs B_axilla_C_rear_hem (cùng bản vá B ở vai).", fill=(68, 78, 94), font=f_sub)
    for ci, cl in enumerate(cols2):
        draw2.text((margin_l2 + ci * (tw2 + gap) + 4, header_h - 20), cl, fill=(28, 38, 56), font=f_hdr)
    for ri, (rlbl, pid, box) in enumerate(rows2):
        py = header_h + ri * (th2 + gap)
        draw2.text((12, py + th2 // 2 - 20), rlbl, fill=(24, 34, 52), font=f_row)
        ia = _load_disp("A_split", pid)
        ib = _load_disp("B_full", pid)
        ic = _load_disp("B_axilla_C_rear_hem", pid)
        tiles = [
            (_composite_on_bg(ia, light_bg), light_bg),
            (_composite_on_bg(ib, light_bg), light_bg),
            (_composite_on_bg(ic, light_bg), light_bg),
            (_composite_on_bg(ib, dark_bg), dark_bg),
            (_composite_on_bg(ic, dark_bg), dark_bg),
        ]
        for ci, (rgb, bg) in enumerate(tiles):
            px = margin_l2 + ci * (tw2 + gap)
            sheet2.paste(_crop_fit(rgb, box, tw2, th2, bg), (px, py))
            draw2.rectangle([px, py, px + tw2 - 1, py + th2 - 1], outline=(170, 180, 195), width=2)
    draw2.text((18, total_h - 30 if h2 == total_h else h2 - 30), "B_full và B_axilla_C_rear_hem dùng chung bản vá B cố định ở vai; không đổi bản vá theo góc.", fill=(55, 65, 82), font=f_sub)
    sheet2.save(s2_path, format="PNG", compress_level=6)

    # Sheet 3: Thigh Abduction, Rear Hem Isolated Sway & Knee Closeups (A_split vs B_full vs B_axilla_C_rear_hem)
    s3_path = vdir / "m2_01_thigh_hem_and_knee_closeups.png"
    rows3 = [
        ("Đùi trái +20°\n(lộ nền sau đùi)", "left_thigh_abduct_+20", (65, 325, 315, 575)),
        ("Đùi phải -20°\n(lộ nền sau đùi)", "right_thigh_abduct_-20", (35, 325, 285, 575)),
        ("Tà sau xoay +12°\n(đo riêng B vs C)", "rear_hem_sway_+12", (85, 330, 275, 545)),
        ("Gối trái +18°\n(biến dạng gối)", "left_knee_+18", (185, 505, 345, 765)),
    ]
    h3 = header_h + len(rows3) * th2 + (len(rows3) - 1) * gap + footer_h
    sheet3 = Image.new("RGB", (w2, h3), light_bg)
    draw3 = ImageDraw.Draw(sheet3)
    draw3.text((18, 12), "M2-01 · Cận cảnh Đùi, Tà sau xoay riêng và Gối (Godot Skeleton2D thật)", fill=(20, 26, 38), font=f_title)
    draw3.text((18, 38), "Giữ thứ tự cục bộ tà trước (z=60) → đùi (z=30) → tà sau (z=10). Đo riêng xoay tà sau giữa B_full và B_axilla_C_rear_hem.", fill=(68, 78, 94), font=f_sub)
    for ci, cl in enumerate(cols2):
        draw3.text((margin_l2 + ci * (tw2 + gap) + 4, header_h - 20), cl, fill=(28, 38, 56), font=f_hdr)
    for ri, (rlbl, pid, box) in enumerate(rows3):
        py = header_h + ri * (th2 + gap)
        draw3.text((12, py + th2 // 2 - 20), rlbl, fill=(24, 34, 52), font=f_row)
        ia = _load_disp("A_split", pid)
        ib = _load_disp("B_full", pid)
        ic = _load_disp("B_axilla_C_rear_hem", pid)
        tiles = [
            (_composite_on_bg(ia, light_bg), light_bg),
            (_composite_on_bg(ib, light_bg), light_bg),
            (_composite_on_bg(ic, light_bg), light_bg),
            (_composite_on_bg(ib, dark_bg), dark_bg),
            (_composite_on_bg(ic, dark_bg), dark_bg),
        ]
        for ci, (rgb, bg) in enumerate(tiles):
            px = margin_l2 + ci * (tw2 + gap)
            sheet3.paste(_crop_fit(rgb, box, tw2, th2, bg), (px, py))
            draw3.rectangle([px, py, px + tw2 - 1, py + th2 - 1], outline=(170, 180, 195), width=2)
    draw3.text((18, h3 - 30), "Hàng 1–2: khi đùi dang ±20°, B_vai+C_ta phủ kín khoảng trống sau đùi bằng màu mặt lót tối. Hàng 3: đối chiếu riêng khi xoay tà sau +12°.", fill=(55, 65, 82), font=f_sub)
    sheet3.save(s3_path, format="PNG", compress_level=6)

    return {
        "skeleton_and_poses_overview": str(s1_path),
        "axilla_and_arm_closeups": str(s2_path),
        "thigh_hem_and_knee_closeups": str(s3_path),
    }


# ---------------------------------------------------------------------------
# 7. Auto-generated Markdown Tables directly from m2_01_manifest.json
# ---------------------------------------------------------------------------


def generate_m2_01_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate verified Vietnamese Markdown tables directly from m2_01_manifest.json."""
    lines: List[str] = []
    ev = manifest["evaluation"]
    vA = ev["variants"]["A_split"]
    vB = ev["variants"]["B_full"]
    vBC = ev["variants"]["B_axilla_C_rear_hem"]

    # Table 1: Rest 0 deg integrity & Rasterization vs Geometric Error separation
    lines.append("### Bảng 1. Toàn vẹn tư thế nghỉ `0°`, tách sai khác raster hóa và sức khỏe lưới xương (Godot 4.7.2 thật)\n")
    lines.append("| Cấu hình | Sai RGBA logic 0° | Sai pixel đục (`α=255`) vs gốc | Sai vs `SubViewport(reassembled)` | Sai số premul bán trong suốt (max/255) | Trôi sau chu kỳ (px / xương) | Tam giác lật / suy biến / mất trọng số / biến đổi kép | Con theo cha / Bên kia yên |")
    lines.append("|---|---:|---:|---:|---:|---|---:|---|")
    for vid, vd in [("A_split", vA), ("B_full", vB), ("B_axilla_C_rear_hem", vBC)]:
        ri = vd["rest_integrity"]
        rh = vd["rig_health"]
        lines.append(
            f"| `{vid}` | {ri['logical_rgba_diff_px']} | {ri['godot_opaque_diff_vs_raw_px']} | "
            f"{ri['godot_diff_vs_subviewport_ref_px']} | {ri['opengl_premul_semi_rgb_max_err']} (α diff={ri['opengl_premul_semi_alpha_diff_px']}) | "
            f"{ri['drift_after_cycle_rgba_px']} px / {ri['max_return_to_rest_bone_drift_px']} px | "
            f"{rh['total_flipped_triangles']} / {rh['total_degenerate_triangles']} / {rh['total_unbound_vertices']} / {rh['total_double_transform_meshes']} | "
            f"{'Đạt' if rh['all_child_follows_parent_ok'] else 'Lỗi'} / {'Đạt' if rh['all_opposite_side_still_ok'] else 'Lỗi'} |"
        )

    # Table 2: Direct comparison with MV-05 on matching shoulder, thigh, and rear-hem poses
    lines.append("\n### Bảng 2. Đối chiếu trực tiếp Godot `Skeleton2D` (M2-01) với MV-05 trên cùng pose (`front M1`)\n")
    lines.append("| Nhóm & pose | Mẫu số (px) | `A_split` M2-01 (MV-05) | `B_full` M2-01 (MV-05) | `B_vai+C_ta` M2-01 (MV-05) | Bảo vệ đầu/mặt rò | Cắt biên mới |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    cmp_poses = [
        ("left_shoulder_+10", "joint_gap_px", "denominator_j_band_px", "mv05_counterpart_gap_px"),
        ("left_shoulder_+25", "joint_gap_px", "denominator_j_band_px", "mv05_counterpart_gap_px"),
        ("right_shoulder_-10", "joint_gap_px", "denominator_j_band_px", "mv05_counterpart_gap_px"),
        ("right_shoulder_-25", "joint_gap_px", "denominator_j_band_px", "mv05_counterpart_gap_px"),
        ("left_thigh_abduct_+20", "revealed_bg_behind_thigh_px", "denominator_rear_zone_px", "mv05_counterpart_revealed_px"),
        ("right_thigh_abduct_-20", "revealed_bg_behind_thigh_px", "denominator_rear_zone_px", "mv05_counterpart_revealed_px"),
        ("left_thigh_shift_+9", "revealed_bg_behind_thigh_px", "denominator_rear_zone_px", "mv05_counterpart_revealed_px"),
        ("right_thigh_shift_-9", "revealed_bg_behind_thigh_px", "denominator_rear_zone_px", "mv05_counterpart_revealed_px"),
        ("rear_hem_sway_+12", "near_gap_px", "denominator_near_band_px", "mv05_counterpart_near_gap_px"),
        ("rear_hem_sway_-12", "near_gap_px", "denominator_near_band_px", "mv05_counterpart_near_gap_px"),
        ("rear_hem_shift_+9", "near_gap_px", "denominator_near_band_px", "mv05_counterpart_near_gap_px"),
    ]
    for pid, mk, dk, mvk in cmp_poses:
        pa, pb, pbc = vA["poses"][pid], vB["poses"][pid], vBC["poses"][pid]
        lines.append(
            f"| `{pid}` ({pa['label_vi']}) | {pa[dk]} | "
            f"{pa[mk]} ({pa[mvk]}) | {pb[mk]} ({pb[mvk]}) | {pbc[mk]} ({pbc[mvk]}) | "
            f"{max(pa['protected_hair_face_leak_px'], pb['protected_hair_face_leak_px'], pbc['protected_hair_face_leak_px'])} | "
            f"{max(pa['new_canvas_border_clip_px'], pb['new_canvas_border_clip_px'], pbc['new_canvas_border_clip_px'])} |"
        )

    # Table 3: Additional joint poses (adduction shoulders, elbows, wrists, knees, hem_front, dual-arm combo)
    lines.append("\n### Bảng 3. Chuyển động các khớp mở rộng & chuỗi phối hợp hai tay (`Skeleton2D` thật trong Godot)\n")
    lines.append("| Pose | Mẫu số (px) | Hở `A_split` (px) | Hở `B_full` (px) | Hở `B_vai+C_ta` (px) | Tam giác lật/suy biến | Con theo cha / Bên kia yên |")
    lines.append("|---|---:|---:|---:|---:|---:|---|")
    extra_poses = [
        ("left_shoulder_-10", "joint_gap_px", "denominator_j_band_px"),
        ("left_shoulder_-25", "joint_gap_px", "denominator_j_band_px"),
        ("right_shoulder_+10", "joint_gap_px", "denominator_j_band_px"),
        ("right_shoulder_+25", "joint_gap_px", "denominator_j_band_px"),
        ("left_elbow_+25", "joint_gap_px", "denominator_seam_band_px"),
        ("right_elbow_-25", "joint_gap_px", "denominator_seam_band_px"),
        ("left_wrist_+20", "joint_gap_px", "denominator_seam_band_px"),
        ("right_wrist_-20", "joint_gap_px", "denominator_seam_band_px"),
        ("left_knee_+18", "joint_gap_px", "denominator_seam_band_px"),
        ("right_knee_-18", "joint_gap_px", "denominator_seam_band_px"),
        ("hem_front_sway_+10", "joint_gap_px", "denominator_seam_band_px"),
    ]
    for pid, mk, dk in extra_poses:
        pa, pb, pbc = vA["poses"][pid], vB["poses"][pid], vBC["poses"][pid]
        fl = max(pa["flipped_triangles"], pb["flipped_triangles"], pbc["flipped_triangles"])
        dg = max(pa["degenerate_triangles"], pb["degenerate_triangles"], pbc["degenerate_triangles"])
        ok_f = pa["child_follows_parent_ok"] and pb["child_follows_parent_ok"] and pbc["child_follows_parent_ok"]
        ok_s = pa["opposite_side_still_ok"] and pb["opposite_side_still_ok"] and pbc["opposite_side_still_ok"]
        lines.append(
            f"| `{pid}` ({pa['label_vi']}) | {pa[dk]} | {pa[mk]} | {pb[mk]} | {pbc[mk]} | {fl} / {dg} | "
            f"{'Đạt' if ok_f else 'Lỗi'} / {'Đạt' if ok_s else 'Lỗi'} |"
        )
    # Combo row
    ca, cb, cbc = vA["poses"]["dual_arm_combo"], vB["poses"]["dual_arm_combo"], vBC["poses"]["dual_arm_combo"]
    lines.append(
        f"| `dual_arm_combo` (Phối hợp 2 tay: vai±20° · khuỷu±18° · cổ tay±12°) | 2 vai + 2 khuỷu | "
        f"{ca['total_combo_gap_px']} (vai {ca['left_shoulder_gap_px']}+{ca['right_shoulder_gap_px']}, khuỷu {ca['left_elbow_gap_px']}+{ca['right_elbow_gap_px']}) | "
        f"{cb['total_combo_gap_px']} (vai {cb['left_shoulder_gap_px']}+{cb['right_shoulder_gap_px']}, khuỷu {cb['left_elbow_gap_px']}+{cb['right_elbow_gap_px']}) | "
        f"{cbc['total_combo_gap_px']} (vai {cbc['left_shoulder_gap_px']}+{cbc['right_shoulder_gap_px']}, khuỷu {cbc['left_elbow_gap_px']}+{cbc['right_elbow_gap_px']}) | "
        f"{max(ca['flipped_triangles'], cb['flipped_triangles'], cbc['flipped_triangles'])} / {max(ca['degenerate_triangles'], cb['degenerate_triangles'], cbc['degenerate_triangles'])} | "
        f"{'Đạt' if cb['child_follows_parent_ok'] else 'Lỗi'} / {'Đạt' if cb['opposite_side_still_ok'] else 'Lỗi'} |"
    )

    # Table 4: Bone tree & uncertainty inventory
    lines.append("\n### Bảng 4. Danh mục cây xương `Skeleton2D` (22 `Bone2D`, tư thế nghỉ, căn cứ & độ bất định)\n")
    lines.append("| Xương (`id`) | Cha (`parent`) | Bên | Gốc `(x, y)` px | Đuôi `(x, y)` px | Dài (px) | Quan sát / Bất định (`±px`) |")
    lines.append("|---|---|---|---:|---:|---:|---|")
    for b in manifest["rig_spec"]["bones"]:
        lines.append(
            f"| `{b['id']}` | `{b['parent'] or '—'}` | `{b['body_side']}` | "
            f"`({b['head_px'][0]:.1f}, {b['head_px'][1]:.1f})` | `({b['tail_px'][0]:.1f}, {b['tail_px'][1]:.1f})` | "
            f"{b['bone_length_px']:.1f} | `{b['visibility_status']}` (`±{b['uncertainty_px']:.0f}` px) |"
        )

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 8. Main orchestrator (prepare bundle + post-Godot verification)
# ---------------------------------------------------------------------------


def prepare_m2_01_run(
    out_dir: Path,
    *,
    front_meta_path: Path = DEFAULT_FRONT_M1_META,
    mv05_manifest_path: Path = DEFAULT_MV05_MANIFEST,
) -> Dict[str, Any]:
    """Step 1 (sandboxed CPU): Verify inputs, build rig spec & meshes, export isolated Godot bundle."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty M2-01 directory: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    src_info = verify_m2_01_inputs(front_meta_path, mv05_manifest_path)
    before_hashes = _snapshot_protected_hashes(ROOT, src_info)

    bundle = load_front_19_layers_and_patches(src_info)
    rig_spec = build_front_rig_spec(bundle)
    meshes = build_rig_meshes_and_weights(rig_spec, bundle)
    validation = validate_rig_spec_and_meshes(rig_spec, meshes)
    if not validation["valid"]:
        raise RuntimeError(f"Rig validation failed: {validation['errors']}")

    poses = build_m2_01_pose_suite()
    bdir = export_m2_01_bundle(out_dir, src_info, bundle, rig_spec, meshes, poses)

    after_hashes = _snapshot_protected_hashes(ROOT, src_info)
    protected_ok = before_hashes == after_hashes

    manifest = {
        "schema_version": RIG_SCHEMA_VERSION,
        "status": "prepared_awaiting_godot",
        "elapsed_prepare_sec": round(time.perf_counter() - t0, 2),
        "out_dir": str(out_dir),
        "bundle_dir": str(bdir),
        "inputs": src_info,
        "rig_spec": rig_spec,
        "validation": validation,
        "pose_count": len(poses),
        "variants": list(VARIANTS),
        "protected_integrity": {
            "before_count": len(before_hashes),
            "all_protected_files_unchanged": protected_ok,
            "before_hashes": before_hashes,
        },
        "evaluation": None,
        "visuals": None,
    }
    _write_json(out_dir / "m2_01_manifest.json", manifest)
    return manifest


def finalize_m2_01_after_godot(
    out_dir: Path,
    *,
    front_meta_path: Path = DEFAULT_FRONT_M1_META,
    mv05_manifest_path: Path = DEFAULT_MV05_MANIFEST,
) -> Dict[str, Any]:
    """Step 3 (sandboxed CPU): Verify Godot GPU renders & traces, build visuals, manifest & auto tables."""
    out_dir = Path(out_dir).resolve()
    m_path = out_dir / "m2_01_manifest.json"
    if not m_path.is_file():
        raise FileNotFoundError(f"Missing prepared manifest: {m_path}")
    manifest = _read_json(m_path)
    src_info = verify_m2_01_inputs(front_meta_path, mv05_manifest_path)
    mv05_manifest = _read_json(mv05_manifest_path)

    bundle = load_front_19_layers_and_patches(src_info)
    rig_spec = _read_json(out_dir / "bundle/rig_spec.json")
    meshes = _read_json(out_dir / "bundle/meshes.json")["meshes"]
    poses = _read_json(out_dir / "bundle/poses.json")["poses"]

    eval_doc = evaluate_godot_rig_renders(out_dir, bundle, rig_spec, poses, mv05_manifest)
    visuals = render_m2_01_visual_sheets(out_dir, rig_spec, meshes, eval_doc)

    after_hashes = _snapshot_protected_hashes(ROOT, src_info)
    before_hashes = manifest["protected_integrity"]["before_hashes"]
    protected_ok = before_hashes == after_hashes

    manifest["status"] = "completed_godot_verified"
    manifest["evaluation"] = eval_doc
    manifest["visuals"] = visuals
    manifest["protected_integrity"]["all_protected_files_unchanged"] = protected_ok
    manifest["protected_integrity"]["after_count"] = len(after_hashes)

    _write_json(m_path, manifest)
    tables_md = generate_m2_01_markdown_tables(manifest)
    (out_dir / "m2_01_tables.md").write_text(tables_md, encoding="utf-8")
    return manifest
