"""M1-04 · 2D deformable mesh pilot for front arms and crossed rear hem.

Builds CPU-offline 2D triangle meshes and local skinning / cloth-sway weights
from the read-only M1-03 seam-guarded bundle (and baseline M1 pilot reference),
generates independent white/black sentinel bundles for every new motion pose,
runs Godot headless verification using the exact same renderer as the viewer,
and computes per-frame / per-region quantitative acceptance metrics comparing
rigid vs soft deformation on identical layers, colors, masks, anchors, target
motion, and draw order.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import time
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_PILOT_DIR = REPO_ROOT / "runs" / "m1" / "20261229-175700-78967"
DEFAULT_BRANCH_DIR = REPO_ROOT / "runs" / "m1-03" / "20261229-225200" / "branches" / "seam_guarded"
DEFAULT_GODOT_EXE = pathlib.Path(r"D:\Godot_v4.7.2-stable_win64_console.exe")
RUNS_M1_04_ROOT = REPO_ROOT / "runs" / "m1-04"

# Documented pivot adjustments relative to front/metadata.json.
# Raw elbow pivots in metadata.json sit at the inner seam edge (left_forearm [256, 306]
# on mask x in [255..295]) or 2 px outside the forearm mask (right_forearm [107, 315]
# on mask x in [63..105]). Centering both elbow pivots onto the upper_arm<->forearm
# seam midpoint keeps rigid and soft comparisons symmetric and anatomically valid.
ARM_SPECS: dict[str, dict[str, Any]] = {
    "front_left_arm": {
        "character": "front",
        "side": "left",
        "title": "Front · Tay trái",
        "parts": ["left_upper_arm", "left_forearm", "left_hand"],
        "adjusted_elbow": [271.0, 303.0],
        "elbow_reason": "Tâm khuỷu gốc [256, 306] nằm sát mép trong lớp cẳng tay (x trong [255..295]); dịch vào trung điểm đường nối bắp tay-cẳng tay [271, 303] (+15, -3 px) và dùng chung cho cả cứng và mềm.",
        "hand_tip": [332.0, 480.0],
        "shoulder_radius_px": 34.0,
        "elbow_radius_px": 22.0,
        "wrist_radius_px": 14.0,
        "cell_px": 10,
    },
    "front_right_arm": {
        "character": "front",
        "side": "right",
        "title": "Front · Tay phải",
        "parts": ["right_upper_arm", "right_forearm", "right_hand"],
        "adjusted_elbow": [88.0, 308.0],
        "elbow_reason": "Tâm khuỷu gốc [107, 315] nằm ngoài mask cẳng tay 2 px (x trong [63..105]); dịch vào trung điểm đường nối bắp tay-cẳng tay [88, 308] (-19, -7 px) và dùng chung cho cả cứng và mềm.",
        "hand_tip": [28.0, 480.0],
        "shoulder_radius_px": 34.0,
        "elbow_radius_px": 22.0,
        "wrist_radius_px": 14.0,
        "cell_px": 10,
    },
}

REAR_HEM_SPEC: dict[str, Any] = {
    "character": "crossed",
    "part": "rear_hem",
    "title": "Crossed · Tà sau",
    "anchor_line": [[70.0, 468.0], [113.0, 470.0], [148.0, 492.0]],
    "tip_point": [76.0, 732.0],
    "cell_px": 10,
}

ARM_PRESETS: list[dict[str, Any]] = [
    {
        "id": "shoulder_only",
        "label": "Chỉ khớp vai",
        "kind": "arm_chain",
        "amp_shoulder": 10.0,
        "amp_elbow": 0.0,
        "amp_wrist": 0.0,
        "phase_elbow": 0.0,
        "phase_wrist": 0.0,
        "windowed_child": False,
        "check_frames": 5,
    },
    {
        "id": "elbow_only",
        "label": "Chỉ khớp khuỷu",
        "kind": "arm_chain",
        "amp_shoulder": 0.0,
        "amp_elbow": 18.0,
        "amp_wrist": 0.0,
        "phase_elbow": 0.0,
        "phase_wrist": 0.0,
        "windowed_child": False,
        "check_frames": 5,
    },
    {
        "id": "wrist_only",
        "label": "Chỉ khớp cổ tay",
        "kind": "arm_chain",
        "amp_shoulder": 0.0,
        "amp_elbow": 0.0,
        "amp_wrist": 16.0,
        "phase_elbow": 0.0,
        "phase_wrist": 0.0,
        "windowed_child": False,
        "check_frames": 5,
    },
    {
        "id": "full_chain",
        "label": "Phối hợp cả chuỗi",
        "kind": "arm_chain",
        "amp_shoulder": 10.0,
        "amp_elbow": 14.0,
        "amp_wrist": 12.0,
        "phase_elbow": 0.35,
        "phase_wrist": 0.65,
        "windowed_child": True,
        "check_frames": 13,
    },
]

CLOTH_PRESETS: list[dict[str, Any]] = [
    {
        "id": "damped_sway",
        "label": "Đung đưa trễ & giảm chấn",
        "kind": "cloth_sway",
        "theta_max_deg": 9.5,
        "phi_lag_rad": 0.80,
        "damping": 0.55,
        "env_exp": 0.55,
        "u_exp": 1.45,
        "check_frames": 13,
    },
    {
        "id": "steady_wave",
        "label": "Chu kỳ đều 2 hướng",
        "kind": "cloth_sway",
        "theta_max_deg": 8.0,
        "phi_lag_rad": 0.70,
        "damping": 0.0,
        "env_exp": 0.50,
        "u_exp": 1.45,
        "check_frames": 5,
    },
]

BASELINE_RELEVANT_PARTS: dict[str, list[str]] = {
    "front": [
        "left_upper_arm",
        "left_forearm",
        "left_hand",
        "right_upper_arm",
        "right_forearm",
        "right_hand",
    ],
    "crossed": ["rear_hem"],
}


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rgba(path: pathlib.Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8)


def save_rgba(path: pathlib.Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8), mode="RGBA").save(path)


def save_json(path: pathlib.Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def get_peak_rss_mib() -> float:
    if sys.platform != "win32":
        return 0.0

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong),
            ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    ok = psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    if not ok:
        return 0.0
    return round(counters.PeakWorkingSetSize / (1024.0 * 1024.0), 3)


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def eval_arm_angles(preset: dict[str, Any], tau: float) -> list[float]:
    """Deterministic joint angle formula shared with godot/m1_mesh.gd."""
    if tau <= 1e-9 or abs(tau - 1.0) <= 1e-9:
        return [0.0, 0.0, 0.0]
    two_pi_t = 2.0 * math.pi * tau
    a0 = float(preset["amp_shoulder"]) * math.sin(two_pi_t)
    win = math.sin(math.pi * tau) if preset.get("windowed_child", False) else 1.0
    a1 = float(preset["amp_elbow"]) * math.sin(two_pi_t - float(preset["phase_elbow"])) * win
    a2 = float(preset["amp_wrist"]) * math.sin(two_pi_t - float(preset["phase_wrist"])) * win
    return [a0, a1, a2]


def eval_cloth_angle(preset: dict[str, Any], u: np.ndarray | float, tau: float) -> np.ndarray | float:
    """Deterministic delayed + damped cloth angle formula shared with godot/m1_mesh.gd."""
    if tau <= 1e-9 or abs(tau - 1.0) <= 1e-9:
        return np.zeros_like(u, dtype=np.float64) if isinstance(u, np.ndarray) else 0.0
    env = math.pow(max(0.0, math.sin(math.pi * tau)), float(preset["env_exp"]))
    decay = math.exp(-float(preset["damping"]) * tau)
    u_arr = np.asarray(u, dtype=np.float64)
    ang = (
        float(preset["theta_max_deg"])
        * np.power(np.clip(u_arr, 0.0, 1.0), float(preset["u_exp"]))
        * env
        * decay
        * np.sin(2.0 * math.pi * tau - float(preset["phi_lag_rad"]) * u_arr)
    )
    if isinstance(u, np.ndarray):
        return ang
    return float(ang)


def rotate_points(pts: np.ndarray, pivot: np.ndarray, deg: float) -> np.ndarray:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    dx = pts[:, 0] - pivot[0]
    dy = pts[:, 1] - pivot[1]
    return np.stack([pivot[0] + c * dx - s * dy, pivot[1] + s * dx + c * dy], axis=1)


def fk_joint_positions(
    p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, angles_deg: list[float]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    a0, a1, a2 = angles_deg
    q0 = p0.copy()
    q1 = rotate_points(p1[None, :], p0, a0)[0]
    q2 = rotate_points(rotate_points(p2[None, :], p0, a0), q1, a1)[0]
    q3 = rotate_points(rotate_points(rotate_points(p3[None, :], p0, a0), q1, a1), q2, a2)[0]
    return q0, q1, q2, q3


def deform_arm_vertices(
    verts: np.ndarray,
    weights: np.ndarray,
    p0: np.ndarray,
    p1: np.ndarray,
    p2: np.ndarray,
    angles_deg: list[float],
) -> np.ndarray:
    a0, a1, a2 = angles_deg
    if abs(a0) <= 1e-12 and abs(a1) <= 1e-12 and abs(a2) <= 1e-12:
        return verts.copy()
    v_root = verts
    v0 = rotate_points(verts, p0, a0)
    q1 = rotate_points(p1[None, :], p0, a0)[0]
    v1 = rotate_points(v0, q1, a1)
    q2 = rotate_points(rotate_points(p2[None, :], p0, a0), q1, a1)[0]
    v2 = rotate_points(v1, q2, a2)
    return (
        weights[:, 0:1] * v_root
        + weights[:, 1:2] * v0
        + weights[:, 2:3] * v1
        + weights[:, 3:4] * v2
    )


def deform_cloth_vertices(
    verts: np.ndarray,
    u_cloth: np.ndarray,
    pivot: np.ndarray,
    preset: dict[str, Any],
    tau: float,
) -> np.ndarray:
    if tau <= 1e-9 or abs(tau - 1.0) <= 1e-9:
        return verts.copy()
    ang_deg = eval_cloth_angle(preset, u_cloth, tau)
    rad = np.radians(ang_deg)
    c, s = np.cos(rad), np.sin(rad)
    dx = verts[:, 0] - pivot[0]
    dy = verts[:, 1] - pivot[1]
    return np.stack([pivot[0] + c * dx - s * dy, pivot[1] + s * dx + c * dy], axis=1)


def build_grid_mesh(mask: np.ndarray, cell: int = 10) -> tuple[np.ndarray, np.ndarray]:
    """Builds a regular CCW 2D triangle grid strictly covering all opaque mask pixels."""
    h, w = mask.shape
    dil = cv2.dilate(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ys, xs = np.where(dil)
    if len(xs) == 0:
        raise ValueError("Empty mask cannot build mesh")
    x0 = max(0, (int(xs.min()) // cell) * cell - cell)
    y0 = max(0, (int(ys.min()) // cell) * cell - cell)
    x1 = min(w - 1, ((int(xs.max()) // cell) + 2) * cell)
    y1 = min(h - 1, ((int(ys.max()) // cell) + 2) * cell)
    gx = list(range(x0, x1, cell)) + [x1]
    gy = list(range(y0, y1, cell)) + [y1]
    vmap: dict[tuple[int, int], int] = {}
    verts: list[list[float]] = []
    tris: list[list[int]] = []

    def vid(ix: int, iy: int) -> int:
        key = (ix, iy)
        if key not in vmap:
            vmap[key] = len(verts)
            verts.append([float(gx[ix]), float(gy[iy])])
        return vmap[key]

    for iy in range(len(gy) - 1):
        for ix in range(len(gx) - 1):
            ya, yb = gy[iy], gy[iy + 1]
            xa, xb = gx[ix], gx[ix + 1]
            if dil[ya : yb + 1, xa : xb + 1].any():
                i00 = vid(ix, iy)
                i10 = vid(ix + 1, iy)
                i01 = vid(ix, iy + 1)
                i11 = vid(ix + 1, iy + 1)
                # Positive signed area in image space (x right, y down): (B-A)x(C-A) > 0
                tris.append([i00, i10, i11])
                tris.append([i00, i11, i01])
    v_arr = np.array(verts, dtype=np.float64)
    t_arr = np.array(tris, dtype=np.int32)
    areas = triangle_signed_areas(v_arr, t_arr)
    if np.any(areas <= 1e-6):
        raise ValueError("Rest mesh contains degenerate or inverted triangle")
    # Verify 100% mask coverage inside mesh triangles
    covered = np.zeros((h, w), dtype=np.uint8)
    for tri in t_arr:
        poly = np.round(v_arr[tri]).astype(np.int32)
        cv2.fillConvexPoly(covered, poly, 1)
    uncovered = int((mask & (covered == 0)).sum())
    if uncovered > 0:
        raise ValueError(f"Rest mesh left {uncovered} opaque mask pixels uncovered")
    return v_arr, t_arr


def triangle_signed_areas(verts: np.ndarray, tris: np.ndarray) -> np.ndarray:
    a = verts[tris[:, 0]]
    b = verts[tris[:, 1]]
    c = verts[tris[:, 2]]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def evaluate_mesh_geometry(rest_verts: np.ndarray, def_verts: np.ndarray, tris: np.ndarray) -> dict[str, Any]:
    rest_area = triangle_signed_areas(rest_verts, tris)
    def_area = triangle_signed_areas(def_verts, tris)
    ratios = def_area / np.maximum(rest_area, 1e-9)
    flipped = int((def_area < -1e-6).sum())
    degenerate = int((np.abs(def_area) <= 1e-6).sum())
    abs_dev = np.abs(ratios - 1.0)
    return {
        "triangle_count": int(len(tris)),
        "flipped_triangles": flipped,
        "degenerate_triangles": degenerate,
        "min_area_ratio": round(float(ratios.min()), 6),
        "max_area_ratio": round(float(ratios.max()), 6),
        "mean_abs_area_distortion": round(float(abs_dev.mean()), 6),
        "max_abs_area_distortion": round(float(abs_dev.max()), 6),
    }


def locate_point_barycentric(
    point: np.ndarray, rest_verts: np.ndarray, tris: np.ndarray
) -> tuple[int, np.ndarray]:
    """Finds the containing rest triangle and barycentric weights for a 2D point."""
    px, py = float(point[0]), float(point[1])
    best_idx = -1
    best_min_l = -1e9
    best_l = np.array([1.0, 0.0, 0.0], dtype=np.float64)
    for idx, (i0, i1, i2) in enumerate(tris):
        a = rest_verts[i0]
        b = rest_verts[i1]
        c = rest_verts[i2]
        denom = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(denom) <= 1e-9:
            continue
        l1 = ((px - a[0]) * (c[1] - a[1]) - (py - a[1]) * (c[0] - a[0])) / denom
        l2 = ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / denom
        l0 = 1.0 - l1 - l2
        ml = min(l0, l1, l2)
        if ml >= -1e-6:
            return idx, np.array([l0, l1, l2], dtype=np.float64)
        if ml > best_min_l:
            best_min_l = ml
            best_idx = idx
            best_l = np.array([l0, l1, l2], dtype=np.float64)
    return best_idx, best_l


def eval_barycentric_point(
    tri_idx: int, bary: np.ndarray, def_verts: np.ndarray, tris: np.ndarray
) -> np.ndarray:
    i0, i1, i2 = tris[tri_idx]
    return bary[0] * def_verts[i0] + bary[1] * def_verts[i1] + bary[2] * def_verts[i2]


def compute_arm_weights(
    verts: np.ndarray,
    torso_mask: np.ndarray,
    p0: np.ndarray,
    p1: np.ndarray,
    p2: np.ndarray,
    p3: np.ndarray,
    shoulder_r: float,
    elbow_r: float,
    wrist_r: float,
) -> np.ndarray:
    dist_torso = cv2.distanceTransform((~torso_mask).astype(np.uint8), cv2.DIST_L2, 5)
    h, w = torso_mask.shape
    vx = np.clip(np.round(verts[:, 0]).astype(int), 0, w - 1)
    vy = np.clip(np.round(verts[:, 1]).astype(int), 0, h - 1)
    dt = dist_torso[vy, vx]
    # Root shoulder weight pinned at torso seam (dt=0), decays smoothly along deltoid
    # and vanishes well above the elbow so elbow/forearm/hand kinematics stay pure.
    y_cut0 = float(p1[1]) - 48.0
    y_cut1 = float(p1[1]) - 22.0
    w_root_raw = (1.0 - smoothstep(0.0, shoulder_r, dt)) * (1.0 - smoothstep(y_cut0, y_cut1, verts[:, 1]))
    u0 = (p1 - p0) / np.linalg.norm(p1 - p0)
    u1 = (p2 - p1) / np.linalg.norm(p2 - p1)
    u2 = (p3 - p2) / np.linalg.norm(p3 - p2)
    ax_e = (u0 + u1) / np.linalg.norm(u0 + u1)
    ax_w = (u1 + u2) / np.linalg.norm(u1 + u2)
    t_e = smoothstep(-elbow_r, elbow_r, (verts - p1) @ ax_e)
    t_w = smoothstep(-wrist_r, wrist_r, (verts - p2) @ ax_w)
    w2 = t_w
    w1 = t_e * (1.0 - t_w)
    w0 = (1.0 - t_e) * (1.0 - w_root_raw)
    wr = (1.0 - t_e) * w_root_raw
    weights = np.stack([wr, w0, w1, w2], axis=1)
    weights /= np.maximum(weights.sum(axis=1, keepdims=True), 1e-9)
    return weights


def compute_cloth_u(verts: np.ndarray, anchor_line: list[list[float]], tip_y: float) -> np.ndarray:
    p_a, p_b, p_c = anchor_line
    xs = verts[:, 0]
    y_left = p_a[1] + (xs - p_a[0]) * ((p_b[1] - p_a[1]) / (p_b[0] - p_a[0]))
    y_right = p_b[1] + (xs - p_b[0]) * ((p_c[1] - p_b[1]) / (p_c[0] - p_b[0]))
    y_anc = np.where(xs <= p_b[0], y_left, y_right)
    denom = np.maximum(tip_y - y_anc, 1.0)
    return np.clip((verts[:, 1] - y_anc) / denom, 0.0, 1.0)


def make_sentinel_image(src: np.ndarray, rgb_value: int) -> np.ndarray:
    out = src.copy()
    m = out[..., 3] > 0
    out[m, 0] = rgb_value
    out[m, 1] = rgb_value
    out[m, 2] = rgb_value
    return out


def collect_baseline_single_layer(
    pilot_dir: pathlib.Path, branch_dir: pathlib.Path
) -> dict[str, Any]:
    """Reproduces M1 / M1-03 single-layer ±9 px / ±6 deg baseline for relevant layers only.

    Kept strictly separate from new M1-04 chain and cloth metrics.
    """
    out: dict[str, Any] = {
        "definition": "Đối chứng chuyển động đơn lớp ±9 px / ±6° tách riêng khỏi chuyển động chuỗi tay và vải mới của M1-04.",
        "pilot_dir": str(pilot_dir),
        "branch_dir": str(branch_dir),
        "samples": {},
    }
    for char_name, parts in BASELINE_RELEVANT_PARTS.items():
        b_char = branch_dir / char_name
        p_char = pilot_dir / char_name
        reas_b = load_rgba(b_char / "reassembled.png")
        reas_p = load_rgba(p_char / "reassembled.png")
        neutral_exact = bool(np.array_equal(reas_b, reas_p))
        part_rows: dict[str, Any] = {}
        totals = {"before": 0, "after": 0, "near_before": 0, "near_after": 0, "exposed_recovery": 0}
        for k in parts:
            moving = load_rgba(b_char / "layers" / f"{k}.png")[..., 3] >= 128
            static = (reas_b[..., 3] >= 128) & (~moving)
            near = moving & (cv2.distanceTransform((~static).astype(np.uint8), cv2.DIST_L2, 5) <= 10.0)
            above = load_rgba(b_char / "motion" / k / "above.png")[..., 3] == 255
            pose_rows: dict[str, Any] = {}
            for dx, ang in [(-9, 0), (9, 0), (0, -6), (0, 6)]:
                f0 = load_rgba(b_char / "checks" / f"{k}_{dx}_{ang}_0.png")
                f1 = load_rgba(b_char / "checks" / f"{k}_{dx}_{ang}_1.png")
                above_ok = bool(np.array_equal(f0[above], reas_b[above]) and np.array_equal(f1[above], reas_b[above]))
                h0 = moving & (f0[..., 3] < 128)
                h1 = moving & (f1[..., 3] < 128)
                row = {
                    "before": int(h0.sum()),
                    "after": int(h1.sum()),
                    "near_before": int((near & h0).sum()),
                    "near_after": int((near & h1).sum()),
                    "exposed_recovery": int(np.any(f0 != f1, axis=2).sum()),
                    "above_preserved": above_ok,
                }
                pose_rows[f"{dx}_{ang}"] = row
                for tk in totals:
                    totals[tk] += row[tk]
            part_rows[k] = pose_rows
        out["samples"][char_name] = {
            "neutral_matches_pilot_byte_for_byte": neutral_exact,
            "parts": part_rows,
            "relevant_layers_total": totals,
        }
    return out


def collect_source_hashes(pilot_dir: pathlib.Path, branch_dir: pathlib.Path) -> dict[str, str]:
    files = [
        pilot_dir / "front" / "reassembled.png",
        pilot_dir / "front" / "metadata.json",
        pilot_dir / "crossed" / "reassembled.png",
        pilot_dir / "crossed" / "metadata.json",
        branch_dir / "front" / "reassembled.png",
        branch_dir / "front" / "recovered.png",
        branch_dir / "crossed" / "reassembled.png",
        branch_dir / "crossed" / "recovered.png",
        REPO_ROOT / "godot" / "m1.gd",
        REPO_ROOT / "godot" / "m1.tscn",
        REPO_ROOT / "scripts" / "m1.py",
        REPO_ROOT / "scripts" / "m1_seams.py",
    ]
    latest_candidates = [REPO_ROOT / "runs" / "m1" / "latest.json", REPO_ROOT / "runs" / "latest.json"]
    for p in latest_candidates:
        if p.exists():
            files.append(p)
    return {p.relative_to(REPO_ROOT).as_posix(): sha256_file(p) for p in files if p.exists()}


def _display_path(path: pathlib.Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _refuse_existing_nonempty(target: pathlib.Path, label: str) -> None:
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"Refusing to overwrite existing non-empty {label}: {target}")


def prepare_bundle(
    pilot_dir: pathlib.Path,
    branch_dir: pathlib.Path,
    out_dir: pathlib.Path,
) -> dict[str, Any]:
    """Prepares main bundle + independent white/black sentinel bundles without overwriting existing runs."""
    pilot_dir = pilot_dir.resolve()
    branch_dir = branch_dir.resolve()
    out_dir = out_dir.resolve()
    _refuse_existing_nonempty(out_dir, "output directory")

    bundle_dir = out_dir / "bundle"
    white_dir = out_dir / "sentinels" / "white"
    black_dir = out_dir / "sentinels" / "black"
    for d in [bundle_dir, white_dir, black_dir]:
        if d.exists():
            raise FileExistsError(f"Refusing to overwrite existing directory: {d}")
        d.mkdir(parents=True, exist_ok=False)

    front_meta = read_json(branch_dir / "front" / "metadata.json")
    crossed_meta = read_json(branch_dir / "crossed" / "metadata.json")
    front_reas = load_rgba(branch_dir / "front" / "reassembled.png")
    crossed_reas = load_rgba(branch_dir / "crossed" / "reassembled.png")
    front_torso = load_rgba(branch_dir / "front" / "layers" / "torso.png")
    front_rec_torso = load_rgba(branch_dir / "front" / "recovered" / "torso.png")
    torso_mask = front_torso[..., 3] > 0

    subjects: dict[str, Any] = {}

    # 1. Prepare front left_arm and right_arm
    for subj_id, spec in ARM_SPECS.items():
        side = spec["side"]
        ua_name, fa_name, ha_name = spec["parts"]
        ua = load_rgba(branch_dir / "front" / "layers" / f"{ua_name}.png")
        fa = load_rgba(branch_dir / "front" / "layers" / f"{fa_name}.png")
        ha = load_rgba(branch_dir / "front" / "layers" / f"{ha_name}.png")
        below = load_rgba(branch_dir / "front" / "motion" / ua_name / "below.png")
        above_raw = load_rgba(branch_dir / "front" / "motion" / ua_name / "above.png")
        above = above_raw.copy()
        above[(fa[..., 3] > 0) | (ha[..., 3] > 0)] = 0

        # Static torso recovery strictly behind upper_arm (never includes moving forearm ext)
        fixed = np.zeros_like(front_reas)
        fixed_mask = (front_rec_torso[..., 3] > 0) & (ua[..., 3] > 0)
        fixed[fixed_mask] = front_rec_torso[fixed_mask]

        ext_ua = load_rgba(branch_dir / "front" / "motion" / ua_name / "extension.png")
        ext_fa = load_rgba(branch_dir / "front" / "motion" / fa_name / "extension.png")
        ext_ha = load_rgba(branch_dir / "front" / "motion" / ha_name / "extension.png")

        # Tucked shoulder extension of upper_arm behind below/torso
        ext_shoulder = np.zeros_like(front_reas)
        ext_s_mask = (ext_ua[..., 3] > 0) & (below[..., 3] > 0)
        ext_shoulder[ext_s_mask] = ext_ua[ext_s_mask]

        # Unified arm surface (disjoint union in exact original z-order: ua < fa < ha)
        arm_surface = np.zeros_like(front_reas)
        for lay in [ua, fa, ha]:
            m = lay[..., 3] > 0
            arm_surface[m] = lay[m]

        # Verify exact rest reassembly
        rest_check = np.zeros_like(front_reas)
        for lay in [below, arm_surface, above]:
            m = lay[..., 3] > 0
            rest_check[m] = lay[m]
        if not np.array_equal(rest_check, front_reas):
            raise ValueError(f"Rest reassembly mismatch for {subj_id}")

        raw_p0 = [float(v) for v in front_meta["parts"][ua_name]["pivot"]]
        raw_p1 = [float(v) for v in front_meta["parts"][fa_name]["pivot"]]
        raw_p2 = [float(v) for v in front_meta["parts"][ha_name]["pivot"]]
        p0 = np.array(raw_p0, dtype=np.float64)
        p1 = np.array(spec["adjusted_elbow"], dtype=np.float64)
        p2 = np.array(raw_p2, dtype=np.float64)
        p3 = np.array(spec["hand_tip"], dtype=np.float64)

        active_mask = (arm_surface[..., 3] > 0) | (ext_shoulder[..., 3] > 0)
        verts, tris = build_grid_mesh(active_mask, cell=int(spec["cell_px"]))
        weights = compute_arm_weights(
            verts,
            torso_mask,
            p0,
            p1,
            p2,
            p3,
            float(spec["shoulder_radius_px"]),
            float(spec["elbow_radius_px"]),
            float(spec["wrist_radius_px"]),
        )

        # Write main & sentinel assets
        static_assets = {
            "reassembled.png": front_reas,
            "below.png": below,
            "above.png": above,
        }
        moving_assets = {
            "fixed.png": fixed,
            "upper_arm.png": ua,
            "forearm.png": fa,
            "hand.png": ha,
            "ext_upper_arm.png": ext_ua,
            "ext_forearm.png": ext_fa,
            "ext_hand.png": ext_ha,
            "ext_shoulder.png": ext_shoulder,
            "arm_surface.png": arm_surface,
        }
        for name, arr in static_assets.items():
            save_rgba(bundle_dir / subj_id / name, arr)
            save_rgba(white_dir / subj_id / name, arr)
            save_rgba(black_dir / subj_id / name, arr)
        for name, arr in moving_assets.items():
            save_rgba(bundle_dir / subj_id / name, arr)
            save_rgba(white_dir / subj_id / name, make_sentinel_image(arr, 255))
            save_rgba(black_dir / subj_id / name, make_sentinel_image(arr, 0))

        # Sentinel rest reassembly must reflect sentinel moving colors so Godot neutral check passes
        for s_dir, rgb_val in [(white_dir, 255), (black_dir, 0)]:
            s_reas = np.zeros_like(front_reas)
            s_arm = make_sentinel_image(arm_surface, rgb_val)
            for lay in [below, s_arm, above]:
                m = lay[..., 3] > 0
                s_reas[m] = lay[m]
            save_rgba(s_dir / subj_id / "reassembled.png", s_reas)

        subjects[subj_id] = {
            "id": subj_id,
            "kind": "arm_chain",
            "character": "front",
            "side": side,
            "title": spec["title"],
            "canvas": [int(front_reas.shape[1]), int(front_reas.shape[0])],
            "parts": spec["parts"],
            "pivots": {
                "shoulder": p0.tolist(),
                "elbow": p1.tolist(),
                "wrist": p2.tolist(),
                "tip": p3.tolist(),
            },
            "raw_metadata_pivots": {
                "shoulder": raw_p0,
                "elbow": raw_p1,
                "wrist": raw_p2,
            },
            "pivot_adjustments": {
                "elbow_delta": [round(p1[0] - raw_p1[0], 2), round(p1[1] - raw_p1[1], 2)],
                "reason": spec["elbow_reason"],
            },
            "bone_lengths_rest": {
                "upper_arm": round(float(np.linalg.norm(p1 - p0)), 4),
                "forearm": round(float(np.linalg.norm(p2 - p1)), 4),
                "hand": round(float(np.linalg.norm(p3 - p2)), 4),
            },
            "mesh": {
                "cell_px": int(spec["cell_px"]),
                "vertices": [[round(float(x), 4), round(float(y), 4)] for x, y in verts],
                "triangles": [[int(a), int(b), int(c)] for a, b, c in tris],
                "weights": [[round(float(v), 6) for v in row] for row in weights],
            },
            "presets": ARM_PRESETS,
        }

    # 2. Prepare crossed rear_hem
    subj_id = "crossed_rear_hem"
    rh = load_rgba(branch_dir / "crossed" / "layers" / "rear_hem.png")
    rh_ext = load_rgba(branch_dir / "crossed" / "motion" / "rear_hem" / "extension.png")
    rh_above = load_rgba(branch_dir / "crossed" / "motion" / "rear_hem" / "above.png")
    rh_below = np.zeros_like(crossed_reas)
    rh_fixed = np.zeros_like(crossed_reas)
    rh_full = rh_ext.copy()
    m_rh = rh[..., 3] > 0
    rh_full[m_rh] = rh[m_rh]

    # Verify exact rest reassembly
    rest_check_c = np.zeros_like(crossed_reas)
    for lay in [rh_full, rh_above]:
        m = lay[..., 3] > 0
        rest_check_c[m] = lay[m]
    if not np.array_equal(rest_check_c, crossed_reas):
        raise ValueError("Rest reassembly mismatch for crossed_rear_hem")

    raw_rh_piv = [float(v) for v in crossed_meta["parts"]["rear_hem"]["pivot"]]
    p_anc = np.array(raw_rh_piv, dtype=np.float64)
    p_tip = np.array(REAR_HEM_SPEC["tip_point"], dtype=np.float64)
    rh_mask = rh_full[..., 3] > 0
    rh_verts, rh_tris = build_grid_mesh(rh_mask, cell=int(REAR_HEM_SPEC["cell_px"]))
    u_cloth = compute_cloth_u(rh_verts, REAR_HEM_SPEC["anchor_line"], float(p_tip[1]))

    static_c = {
        "reassembled.png": crossed_reas,
        "below.png": rh_below,
        "above.png": rh_above,
    }
    moving_c = {
        "fixed.png": rh_fixed,
        "rear_hem.png": rh,
        "extension.png": rh_ext,
        "rear_hem_full.png": rh_full,
    }
    for name, arr in static_c.items():
        save_rgba(bundle_dir / subj_id / name, arr)
        save_rgba(white_dir / subj_id / name, arr)
        save_rgba(black_dir / subj_id / name, arr)
    for name, arr in moving_c.items():
        save_rgba(bundle_dir / subj_id / name, arr)
        save_rgba(white_dir / subj_id / name, make_sentinel_image(arr, 255))
        save_rgba(black_dir / subj_id / name, make_sentinel_image(arr, 0))
    for s_dir, rgb_val in [(white_dir, 255), (black_dir, 0)]:
        s_reas = np.zeros_like(crossed_reas)
        s_full = make_sentinel_image(rh_full, rgb_val)
        for lay in [s_full, rh_above]:
            m = lay[..., 3] > 0
            s_reas[m] = lay[m]
        save_rgba(s_dir / subj_id / "reassembled.png", s_reas)

    subjects[subj_id] = {
        "id": subj_id,
        "kind": "cloth_sway",
        "character": "crossed",
        "title": REAR_HEM_SPEC["title"],
        "canvas": [int(crossed_reas.shape[1]), int(crossed_reas.shape[0])],
        "parts": ["rear_hem"],
        "pivots": {
            "anchor": p_anc.tolist(),
            "tip": p_tip.tolist(),
        },
        "raw_metadata_pivots": {
            "anchor": raw_rh_piv,
        },
        "pivot_adjustments": {
            "anchor_delta": [0.0, 0.0],
            "reason": "Giữ nguyên tâm xoay [113, 470] từ metadata.json; neo mép treo theo đường tiếp giáp túi và tà trước (70,468)-(113,470)-(148,492).",
        },
        "anchor_line": REAR_HEM_SPEC["anchor_line"],
        "cloth_length_rest": round(float(np.linalg.norm(p_tip - p_anc)), 4),
        "mesh": {
            "cell_px": int(REAR_HEM_SPEC["cell_px"]),
            "vertices": [[round(float(x), 4), round(float(y), 4)] for x, y in rh_verts],
            "triangles": [[int(a), int(b), int(c)] for a, b, c in rh_tris],
            "u_cloth": [round(float(v), 6) for v in u_cloth],
        },
        "presets": CLOTH_PRESETS,
    }

    manifest = {
        "version": "m1-04",
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "source_pilot_dir": str(pilot_dir),
        "source_branch_dir": str(branch_dir),
        "subject_order": ["front_left_arm", "front_right_arm", "crossed_rear_hem"],
        "subjects": subjects,
    }
    save_json(bundle_dir / "manifest.json", manifest)
    save_json(white_dir / "manifest.json", manifest)
    save_json(black_dir / "manifest.json", manifest)

    baseline = collect_baseline_single_layer(pilot_dir, branch_dir)
    hashes_before = collect_source_hashes(pilot_dir, branch_dir)
    prep_meta = {
        "out_dir": str(out_dir),
        "hashes_before": hashes_before,
        "baseline_single_layer": baseline,
    }
    save_json(out_dir / "prep_metadata.json", prep_meta)
    return manifest


def find_godot_exe() -> str:
    env_exe = os.getenv("GODOT_EXE")
    if env_exe and pathlib.Path(env_exe).exists():
        return env_exe
    which_exe = shutil.which("godot")
    if which_exe:
        return which_exe
    if DEFAULT_GODOT_EXE.exists():
        return str(DEFAULT_GODOT_EXE)
    raise FileNotFoundError("Godot executable not found; set GODOT_EXE")


def _get_process_peak_rss_mib(proc_handle: int) -> float:
    if sys.platform != "win32" or not proc_handle:
        return 0.0

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong),
            ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    ok = psapi.GetProcessMemoryInfo(ctypes.c_void_p(proc_handle), ctypes.byref(counters), counters.cb)
    if not ok:
        return 0.0
    return round(counters.PeakWorkingSetSize / (1024.0 * 1024.0), 3)


def run_godot_checks(out_dir: pathlib.Path) -> dict[str, Any]:
    """Runs Godot headless --check on main, white sentinel, black sentinel, and --check-ui."""
    import concurrent.futures

    out_dir = out_dir.resolve()
    exe = find_godot_exe()
    logs_dir = out_dir / "logs"
    renders_dir = out_dir / "renders"
    if (renders_dir / "main" / "render_params.json").exists():
        raise FileExistsError(f"Refusing to overwrite existing renders directory: {renders_dir}")
    logs_dir.mkdir(parents=True, exist_ok=True)
    renders_dir.mkdir(parents=True, exist_ok=True)

    runs = [
        ("main", out_dir / "bundle", renders_dir / "main", ["--check"], "M1_MESH_CHECK_OK"),
        ("white", out_dir / "sentinels" / "white", renders_dir / "white", ["--check"], "M1_MESH_CHECK_OK"),
        ("black", out_dir / "sentinels" / "black", renders_dir / "black", ["--check"], "M1_MESH_CHECK_OK"),
        ("ui", out_dir / "bundle", renders_dir / "ui_tmp", ["--check-ui"], "M1_MESH_UI_OK"),
    ]

    def _exec_one(spec: tuple[str, pathlib.Path, pathlib.Path, list[str], str]) -> tuple[str, dict[str, Any]]:
        tag, b_dir, r_dir, extra_args, expected = spec
        t0 = time.perf_counter()
        log_file = logs_dir / f"godot_{tag}_engine.log"
        cmd = [
            exe,
            "--path",
            str((REPO_ROOT / "godot").resolve()),
            "--log-file",
            str(log_file.resolve()),
            "--headless",
            "res://m1_mesh.tscn",
            "--",
            b_dir.resolve().as_posix(),
            r_dir.resolve().as_posix(),
            *extra_args,
        ]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
        )
        try:
            stdout, stderr = proc.communicate(timeout=360)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise
        peak_mib = _get_process_peak_rss_mib(int(getattr(proc, "_handle", 0)))
        elapsed = round(time.perf_counter() - t0, 3)
        out_txt = stdout + ("\n--- STDERR ---\n" + stderr if stderr else "")
        (logs_dir / f"godot_check_{tag}.log").write_text(out_txt, encoding="utf-8")
        if proc.returncode != 0 or expected not in stdout or "SCRIPT ERROR:" in out_txt:
            raise RuntimeError(f"Godot check failed for {tag} (rc={proc.returncode}):\n{out_txt[-1200:]}")
        print(f"  [godot:{tag}] OK in {elapsed:.2f}s (peak {peak_mib:.1f} MiB)", flush=True)
        return tag, {
            "elapsed_s": elapsed,
            "peak_rss_mib": peak_mib,
            "expected_marker": expected,
            "ok": True,
        }

    timings: dict[str, Any] = {}
    t_wall0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(_exec_one, spec) for spec in runs]
        for fut in futs:
            tag, info = fut.result()
            timings[tag] = info
    timings["wall_total_s"] = round(time.perf_counter() - t_wall0, 3)
    save_json(out_dir / "godot_timings.json", timings)
    return timings


def _disk_kernel(radius: int) -> np.ndarray:
    y, x = np.ogrid[-radius : radius + 1, -radius : radius + 1]
    return ((x * x + y * y) <= radius * radius).astype(np.uint8)


def measure_near_joint_gaps_arm(
    frame: np.ndarray,
    white_pose: np.ndarray,
    black_pose: np.ndarray,
    below_opaque: np.ndarray,
    above_opaque: np.ndarray,
    torso_mask: np.ndarray,
    rest_ua_mask: np.ndarray,
    q1: np.ndarray,
    q2: np.ndarray,
) -> dict[str, int]:
    """Symmetric near-joint gap measurement excluding naturally exposed background.

    - Shoulder: pixels in original upper_arm within 10 px of static torso that become
      transparent (alpha < 128) under motion (0 at neutral and 0 when shoulder is still).
    - Elbow / Wrist: cleft pixels inside identical posed joint disks (R=22 / R=16) on
      the isolated posed arm mask (from independent white/black sentinel), excluding
      static below/above layers so empty air between arm and skirt is never miscounted.
    """
    h, w = frame.shape[:2]
    opaque = frame[..., 3] >= 128
    dist_torso = cv2.distanceTransform((~torso_mask).astype(np.uint8), cv2.DIST_L2, 5)
    shoulder_band = rest_ua_mask & (dist_torso <= 10.0)
    shoulder_gap = int((shoulder_band & (~opaque)).sum())

    arm_only = (np.any(white_pose != black_pose, axis=2) & opaque).astype(np.uint8)
    arm_close = cv2.morphologyEx(arm_only, cv2.MORPH_CLOSE, _disk_kernel(10)) > 0
    arm_cleft = arm_close & (arm_only == 0) & (~below_opaque) & (~above_opaque)

    yy, xx = np.ogrid[:h, :w]
    elbow_disk = ((xx - q1[0]) ** 2 + (yy - q1[1]) ** 2) <= 22.0 ** 2
    wrist_disk = ((xx - q2[0]) ** 2 + (yy - q2[1]) ** 2) <= 16.0 ** 2
    elbow_gap = int((arm_cleft & elbow_disk).sum())
    wrist_gap = int((arm_cleft & wrist_disk).sum())

    return {
        "shoulder_gap_px": shoulder_gap,
        "elbow_gap_px": elbow_gap,
        "wrist_gap_px": wrist_gap,
        "total_near_joint_gap_px": shoulder_gap + elbow_gap + wrist_gap,
    }


def measure_near_root_gap_cloth(
    frame: np.ndarray,
    bag_hem_mask: np.ndarray,
    rest_rh_mask: np.ndarray,
) -> dict[str, int]:
    """Symmetric near-root seam detachment under bag & front hem (y <= 495, within 8 px),
    excluding naturally swaying lower cloth background."""
    opaque = frame[..., 3] >= 128
    dist_bh = cv2.distanceTransform((~bag_hem_mask).astype(np.uint8), cv2.DIST_L2, 5)
    h, _ = frame.shape[:2]
    yy, _ = np.ogrid[:h, :1]
    root_band = rest_rh_mask & (dist_bh <= 8.0) & (yy <= 495)
    root_gap = int((root_band & (~opaque)).sum())
    return {
        "root_near_static_gap_px": root_gap,
        "root_band_px": int(root_band.sum()),
        "total_near_joint_gap_px": root_gap,
    }


def verify_rendered_frame(
    frame: np.ndarray,
    rest_frame: np.ndarray,
    above_opaque: np.ndarray,
    white_rest: np.ndarray,
    black_rest: np.ndarray,
    white_pose: np.ndarray,
    black_pose: np.ndarray,
    is_neutral: bool,
) -> dict[str, Any]:
    """Verifies a single rendered frame against independent white/black sentinels & protected above."""
    violations: list[str] = []
    if frame.shape != rest_frame.shape:
        violations.append(f"shape_mismatch:{frame.shape}!={rest_frame.shape}")
        return {"passed": False, "violations": violations}

    neutral_diff_px = int(np.any(frame != rest_frame, axis=2).sum()) if is_neutral else 0
    if is_neutral and neutral_diff_px != 0:
        violations.append(f"neutral_mismatch:{neutral_diff_px}")

    above_diff_px = int(np.any(frame[above_opaque] != rest_frame[above_opaque], axis=1).sum())
    if above_diff_px != 0:
        violations.append(f"protected_above_changed:{above_diff_px}")

    # Independent sentinel influence mask for THIS exact motion pose:
    # pixels that could legally change relative to rest_frame are strictly those
    # where the moving/recovery layers were visible at rest OR are visible at this pose.
    rest_influence = np.any(white_rest != black_rest, axis=2)
    pose_influence = np.any(white_pose != black_pose, axis=2)
    allowed_mask = (rest_influence | pose_influence) & (~above_opaque)

    changed_from_rest = np.any(frame != rest_frame, axis=2)
    outside_diff_px = int((changed_from_rest & (~allowed_mask)).sum())
    if outside_diff_px != 0:
        violations.append(f"outside_influence_changed:{outside_diff_px}")

    return {
        "passed": len(violations) == 0,
        "violations": violations,
        "neutral_diff_px": neutral_diff_px,
        "protected_above_diff_px": above_diff_px,
        "outside_influence_diff_px": outside_diff_px,
        "allowed_mask_px": int(allowed_mask.sum()),
    }


def evaluate_run(
    out_dir: pathlib.Path,
    pilot_dir: pathlib.Path = DEFAULT_PILOT_DIR,
    branch_dir: pathlib.Path = DEFAULT_BRANCH_DIR,
    eval_out_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Full quantitative evaluation + independent sentinel verification + visual comparison sheets.

    When eval_out_dir is provided, reads out_dir strictly read-only and writes summary/sheets
    to eval_out_dir. Refuses to overwrite an existing m1_04_summary.json.
    """
    t0 = time.perf_counter()
    out_dir = out_dir.resolve()
    pilot_dir = pilot_dir.resolve()
    branch_dir = branch_dir.resolve()
    write_dir = eval_out_dir.resolve() if eval_out_dir is not None else out_dir
    if eval_out_dir is not None:
        _refuse_existing_nonempty(write_dir, "evaluation output directory")
        write_dir.mkdir(parents=True, exist_ok=True)
    elif (write_dir / "m1_04_summary.json").exists():
        raise FileExistsError(
            f"Refusing to overwrite existing summary: {write_dir / 'm1_04_summary.json'}; "
            "pass --eval-out-dir <new_dir> to re-evaluate into a separate folder."
        )

    bundle_dir = out_dir / "bundle"
    renders_main = out_dir / "renders" / "main"
    renders_white = out_dir / "renders" / "white"
    renders_black = out_dir / "renders" / "black"

    manifest = read_json(bundle_dir / "manifest.json")
    prep_meta = read_json(out_dir / "prep_metadata.json") if (out_dir / "prep_metadata.json").exists() else {}
    godot_params = read_json(renders_main / "render_params.json")
    godot_timings = read_json(out_dir / "godot_timings.json") if (out_dir / "godot_timings.json").exists() else {}

    front_torso = load_rgba(branch_dir / "front" / "layers" / "torso.png")[..., 3] >= 128
    crossed_bag = load_rgba(branch_dir / "crossed" / "layers" / "bag.png")[..., 3] >= 128
    crossed_hem = load_rgba(branch_dir / "crossed" / "layers" / "hem.png")[..., 3] >= 128
    crossed_bag_hem = crossed_bag | crossed_hem

    all_passed = True
    total_violations = 0
    total_flipped = 0
    total_degenerate = 0
    total_neutral_mismatches = 0
    total_above_violations = 0
    total_outside_violations = 0
    total_frames_checked = 0

    subjects_report: dict[str, Any] = {}
    soft_worse_notes: list[dict[str, Any]] = []

    for subj_id in manifest["subject_order"]:
        subj = manifest["subjects"][subj_id]
        kind = subj["kind"]
        rest_frame = load_rgba(bundle_dir / subj_id / "reassembled.png")
        below_opaque = load_rgba(bundle_dir / subj_id / "below.png")[..., 3] >= 128
        above_opaque = load_rgba(bundle_dir / subj_id / "above.png")[..., 3] == 255
        verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
        tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)

        if kind == "arm_chain":
            weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
            p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
            p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
            p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
            p3 = np.array(subj["pivots"]["tip"], dtype=np.float64)
            rest_lens = np.array(
                [np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1), np.linalg.norm(p3 - p2)], dtype=np.float64
            )
            bary_pts = [locate_point_barycentric(p, verts, tris) for p in [p0, p1, p2, p3]]
            rest_ua_mask = load_rgba(bundle_dir / subj_id / "upper_arm.png")[..., 3] >= 128
        else:
            u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
            p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
            p_tip = np.array(subj["pivots"]["tip"], dtype=np.float64)
            rest_cloth_len = float(np.linalg.norm(p_tip - p_anc))
            bary_anc = locate_point_barycentric(p_anc, verts, tris)
            bary_tip = locate_point_barycentric(p_tip, verts, tris)
            rest_rh_mask = load_rgba(bundle_dir / subj_id / "rear_hem.png")[..., 3] >= 128

        presets_report: dict[str, Any] = {}
        for preset in subj["presets"]:
            pid = preset["id"]
            n_frames = int(preset["check_frames"])
            mode_frames: dict[str, list[np.ndarray]] = {"rigid": [], "soft": []}
            per_frame_rows: list[dict[str, Any]] = []

            # Neutral sentinel frames for this preset (frame 0)
            w_rest_r = load_rgba(renders_white / subj_id / pid / "rigid_00.png")
            b_rest_r = load_rgba(renders_black / subj_id / pid / "rigid_00.png")
            w_rest_s = load_rgba(renders_white / subj_id / pid / "soft_00.png")
            b_rest_s = load_rgba(renders_black / subj_id / pid / "soft_00.png")

            for idx in range(n_frames):
                tau = float(idx) / float(n_frames - 1) if n_frames > 1 else 0.0
                is_neutral = (idx == 0) or (idx == n_frames - 1)

                f_rigid = load_rgba(renders_main / subj_id / pid / f"rigid_{idx:02d}.png")
                f_soft = load_rgba(renders_main / subj_id / pid / f"soft_{idx:02d}.png")
                w_r = load_rgba(renders_white / subj_id / pid / f"rigid_{idx:02d}.png")
                b_r = load_rgba(renders_black / subj_id / pid / f"rigid_{idx:02d}.png")
                w_s = load_rgba(renders_white / subj_id / pid / f"soft_{idx:02d}.png")
                b_s = load_rgba(renders_black / subj_id / pid / f"soft_{idx:02d}.png")

                mode_frames["rigid"].append(f_rigid)
                mode_frames["soft"].append(f_soft)

                v_r = verify_rendered_frame(f_rigid, rest_frame, above_opaque, w_rest_r, b_rest_r, w_r, b_r, is_neutral)
                v_s = verify_rendered_frame(f_soft, rest_frame, above_opaque, w_rest_s, b_rest_s, w_s, b_s, is_neutral)
                total_frames_checked += 2
                for vr in (v_r, v_s):
                    if not vr["passed"]:
                        all_passed = False
                        total_violations += len(vr["violations"])
                    total_neutral_mismatches += int(vr.get("neutral_diff_px", 0))
                    total_above_violations += int(vr.get("protected_above_diff_px", 0))
                    total_outside_violations += int(vr.get("outside_influence_diff_px", 0))

                if kind == "arm_chain":
                    angles = eval_arm_angles(preset, tau)
                    q0, q1, q2, q3 = fk_joint_positions(p0, p1, p2, p3, angles)
                    def_v = deform_arm_vertices(verts, weights, p0, p1, p2, angles)
                    geom_soft = evaluate_mesh_geometry(verts, def_v, tris)
                    # Measure real barycentric surface positions of shoulder, elbow, wrist, tip on soft mesh
                    s_pts = [eval_barycentric_point(ti, ba, def_v, tris) for ti, ba in bary_pts]
                    fk_pts = [q0, q1, q2, q3]
                    anchor_slips = [float(np.linalg.norm(s_pts[i] - fk_pts[i])) for i in range(3)]
                    soft_lens = np.array(
                        [
                            np.linalg.norm(s_pts[1] - s_pts[0]),
                            np.linalg.norm(s_pts[2] - s_pts[1]),
                            np.linalg.norm(s_pts[3] - s_pts[2]),
                        ],
                        dtype=np.float64,
                    )
                    len_err_px = np.abs(soft_lens - rest_lens)
                    len_err_pct = 100.0 * len_err_px / np.maximum(rest_lens, 1e-6)
                    gap_r = measure_near_joint_gaps_arm(
                        f_rigid, w_r, b_r, below_opaque, above_opaque, front_torso, rest_ua_mask, q1, q2
                    )
                    gap_s = measure_near_joint_gaps_arm(
                        f_soft, w_s, b_s, below_opaque, above_opaque, front_torso, rest_ua_mask, q1, q2
                    )
                    pose_info = {
                        "angles_deg": [round(a, 4) for a in angles],
                        "rigid": {
                            "gaps": gap_r,
                            "anchor_slip_max_px": 0.0,
                            "limb_length_err_max_px": 0.0,
                            "limb_length_err_max_pct": 0.0,
                            "area_distortion_max": 0.0,
                            "verification": v_r,
                        },
                        "soft": {
                            "gaps": gap_s,
                            "anchor_slip_px": {
                                "shoulder": round(anchor_slips[0], 4),
                                "elbow": round(anchor_slips[1], 4),
                                "wrist": round(anchor_slips[2], 4),
                            },
                            "anchor_slip_max_px": round(max(anchor_slips), 4),
                            "limb_length_err_px": {
                                "upper_arm": round(float(len_err_px[0]), 4),
                                "forearm": round(float(len_err_px[1]), 4),
                                "hand": round(float(len_err_px[2]), 4),
                            },
                            "limb_length_err_max_px": round(float(len_err_px.max()), 4),
                            "limb_length_err_max_pct": round(float(len_err_pct.max()), 4),
                            "geometry": geom_soft,
                            "verification": v_s,
                        },
                    }
                else:
                    tip_angle_deg = float(eval_cloth_angle(preset, 1.0, tau))
                    def_v = deform_cloth_vertices(verts, u_cloth, p_anc, preset, tau)
                    geom_soft = evaluate_mesh_geometry(verts, def_v, tris)
                    s_anc = eval_barycentric_point(bary_anc[0], bary_anc[1], def_v, tris)
                    s_tip = eval_barycentric_point(bary_tip[0], bary_tip[1], def_v, tris)
                    anc_slip = float(np.linalg.norm(s_anc - p_anc))
                    soft_len = float(np.linalg.norm(s_tip - s_anc))
                    len_err_px_c = abs(soft_len - rest_cloth_len)
                    len_err_pct_c = 100.0 * len_err_px_c / max(rest_cloth_len, 1e-6)
                    # Tip amplitude parity check (rigid vs soft)
                    r_tip = rotate_points(p_tip[None, :], p_anc, tip_angle_deg)[0]
                    tip_amp_r = float(np.linalg.norm(r_tip - p_tip))
                    tip_amp_s = float(np.linalg.norm(s_tip - p_tip))
                    gap_r = measure_near_root_gap_cloth(f_rigid, crossed_bag_hem, rest_rh_mask)
                    gap_s = measure_near_root_gap_cloth(f_soft, crossed_bag_hem, rest_rh_mask)
                    pose_info = {
                        "tip_angle_deg": round(tip_angle_deg, 4),
                        "tip_amplitude_rigid_px": round(tip_amp_r, 4),
                        "tip_amplitude_soft_px": round(tip_amp_s, 4),
                        "rigid": {
                            "gaps": gap_r,
                            "anchor_slip_max_px": 0.0,
                            "limb_length_err_max_px": 0.0,
                            "limb_length_err_max_pct": 0.0,
                            "area_distortion_max": 0.0,
                            "verification": v_r,
                        },
                        "soft": {
                            "gaps": gap_s,
                            "anchor_slip_max_px": round(anc_slip, 4),
                            "limb_length_err_max_px": round(len_err_px_c, 4),
                            "limb_length_err_max_pct": round(len_err_pct_c, 4),
                            "geometry": geom_soft,
                            "verification": v_s,
                        },
                    }

                total_flipped += int(geom_soft["flipped_triangles"])
                total_degenerate += int(geom_soft["degenerate_triangles"])
                if geom_soft["flipped_triangles"] > 0 or geom_soft["degenerate_triangles"] > 0:
                    all_passed = False
                    total_violations += geom_soft["flipped_triangles"] + geom_soft["degenerate_triangles"]

                # Cross-check Godot's logged flipped count for this frame
                gp = godot_params.get("frames", {}).get(f"{subj_id}/{pid}/{idx:02d}")
                if gp is not None:
                    if int(gp.get("flipped_triangles", 0)) > 0 or int(gp.get("degenerate_triangles", 0)) > 0:
                        all_passed = False
                        total_violations += 1

                per_frame_rows.append({"frame": idx, "tau": round(tau, 4), **pose_info})

            # Temporal jump & cycle closure metrics (on same canvas for rigid & soft)
            temporal: dict[str, Any] = {}
            for mode in ("rigid", "soft"):
                frames_m = mode_frames[mode]
                step_l1 = []
                step_changed = []
                for i in range(1, len(frames_m)):
                    diff = np.abs(frames_m[i].astype(np.int16) - frames_m[i - 1].astype(np.int16))
                    step_l1.append(float(diff.mean()))
                    step_changed.append(int(np.any(diff > 0, axis=2).sum()))
                # Cycle closure: last frame (tau=1.0) vs first frame (tau=0.0)
                close_diff = np.abs(frames_m[-1].astype(np.int16) - frames_m[0].astype(np.int16))
                temporal[mode] = {
                    "mean_step_l1_rgba": round(float(np.mean(step_l1)), 4) if step_l1 else 0.0,
                    "max_step_l1_rgba": round(float(np.max(step_l1)), 4) if step_l1 else 0.0,
                    "mean_step_changed_px": round(float(np.mean(step_changed)), 2) if step_changed else 0.0,
                    "max_step_changed_px": int(np.max(step_changed)) if step_changed else 0,
                    "cycle_closure_changed_px": int(np.any(close_diff > 0, axis=2).sum()),
                    "cycle_closure_l1_rgba": round(float(close_diff.mean()), 6),
                }

            # Aggregate preset summary (excluding rest frames 0 and -1 for dynamic averages)
            dyn_rows = [r for r in per_frame_rows if 0 < r["frame"] < n_frames - 1]
            r_gap_sum = sum(r["rigid"]["gaps"]["total_near_joint_gap_px"] for r in dyn_rows)
            s_gap_sum = sum(r["soft"]["gaps"]["total_near_joint_gap_px"] for r in dyn_rows)
            s_max_area_dist = max((r["soft"]["geometry"]["max_abs_area_distortion"] for r in dyn_rows), default=0.0)
            s_min_ratio = min((r["soft"]["geometry"]["min_area_ratio"] for r in dyn_rows), default=1.0)
            s_max_ratio = max((r["soft"]["geometry"]["max_area_ratio"] for r in dyn_rows), default=1.0)
            s_max_slip = max((r["soft"]["anchor_slip_max_px"] for r in dyn_rows), default=0.0)
            s_max_len_err = max((r["soft"]["limb_length_err_max_px"] for r in dyn_rows), default=0.0)
            s_max_len_pct = max((r["soft"]["limb_length_err_max_pct"] for r in dyn_rows), default=0.0)

            preset_summary = {
                "preset_id": pid,
                "label": preset["label"],
                "frame_count": n_frames,
                "dynamic_frame_count": len(dyn_rows),
                "rigid_total_near_joint_gap_px": r_gap_sum,
                "soft_total_near_joint_gap_px": s_gap_sum,
                "gap_delta_soft_minus_rigid_px": s_gap_sum - r_gap_sum,
                "soft_min_area_ratio": round(s_min_ratio, 4),
                "soft_max_area_ratio": round(s_max_ratio, 4),
                "soft_max_abs_area_distortion": round(s_max_area_dist, 4),
                "soft_max_anchor_slip_px": round(s_max_slip, 4),
                "soft_max_limb_length_err_px": round(s_max_len_err, 4),
                "soft_max_limb_length_err_pct": round(s_max_len_pct, 4),
                "temporal": temporal,
                "frames": per_frame_rows,
            }
            if kind == "arm_chain":
                preset_summary["rigid_gap_by_joint_px"] = {
                    j: sum(r["rigid"]["gaps"][f"{j}_gap_px"] for r in dyn_rows)
                    for j in ("shoulder", "elbow", "wrist")
                }
                preset_summary["soft_gap_by_joint_px"] = {
                    j: sum(r["soft"]["gaps"][f"{j}_gap_px"] for r in dyn_rows)
                    for j in ("shoulder", "elbow", "wrist")
                }

            # Explicitly log any dimension where soft is worse than rigid
            if s_gap_sum > r_gap_sum:
                soft_worse_notes.append(
                    {
                        "subject": subj_id,
                        "preset": pid,
                        "metric": "near_joint_gap_px",
                        "rigid": r_gap_sum,
                        "soft": s_gap_sum,
                        "note": "Khe hở đo được của mềm cao hơn cứng.",
                    }
                )
            if s_max_area_dist > 0.0:
                soft_worse_notes.append(
                    {
                        "subject": subj_id,
                        "preset": pid,
                        "metric": "area_distortion",
                        "rigid": 0.0,
                        "soft": round(s_max_area_dist, 4),
                        "area_ratio_range": [round(s_min_ratio, 4), round(s_max_ratio, 4)],
                        "note": "Cứng bảo toàn diện tích 1.000; mềm có nén/giãn cục bộ tại vùng chuyển tiếp khớp hoặc sóng vải.",
                    }
                )
            if temporal["soft"]["max_step_l1_rgba"] > temporal["rigid"]["max_step_l1_rgba"]:
                soft_worse_notes.append(
                    {
                        "subject": subj_id,
                        "preset": pid,
                        "metric": "max_step_l1_rgba",
                        "rigid": temporal["rigid"]["max_step_l1_rgba"],
                        "soft": temporal["soft"]["max_step_l1_rgba"],
                        "note": "Biên độ thay đổi pixel cực đại giữa 2 khung liên tiếp của mềm lớn hơn cứng.",
                    }
                )

            presets_report[pid] = preset_summary

        subjects_report[subj_id] = {
            "title": subj["title"],
            "kind": kind,
            "mesh_vertices": len(verts),
            "mesh_triangles": len(tris),
            "pivots": subj["pivots"],
            "raw_metadata_pivots": subj["raw_metadata_pivots"],
            "pivot_adjustments": subj["pivot_adjustments"],
            "presets": presets_report,
        }

    # Verify source files stayed 100% untouched
    hashes_before = prep_meta.get("hashes_before", {})
    hashes_after = collect_source_hashes(pilot_dir, branch_dir)
    source_integrity_ok = (hashes_before == hashes_after) if hashes_before else True
    if not source_integrity_ok:
        all_passed = False
        total_violations += 1

    # Generate light & dark comparison/close-up PNG sheets
    sheets = build_comparison_sheets(out_dir, manifest, write_dir=write_dir)

    eval_elapsed = round(time.perf_counter() - t0, 3)
    summary = {
        "run_id": write_dir.name,
        "evaluated_input_dir": _display_path(out_dir),
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "passed": all_passed,
        "acceptance_checks": {
            "total_frames_checked": total_frames_checked,
            "total_violations": total_violations,
            "neutral_rgba_mismatches": total_neutral_mismatches,
            "flipped_triangles": total_flipped,
            "degenerate_triangles": total_degenerate,
            "protected_above_violations": total_above_violations,
            "outside_influence_violations": total_outside_violations,
            "source_integrity_ok": source_integrity_ok,
        },
        "baseline_single_layer": prep_meta.get("baseline_single_layer", {}),
        "subjects": subjects_report,
        "soft_worse_than_rigid": soft_worse_notes,
        "comparison_sheets": sheets,
        "godot_timings": godot_timings,
        "godot_render_ms": godot_params.get("timing_ms", {}),
        "eval_elapsed_s": eval_elapsed,
        "eval_peak_rss_mib": get_peak_rss_mib(),
    }
    save_json(write_dir / "m1_04_summary.json", summary)
    if not all_passed:
        raise RuntimeError(f"M1-04 acceptance failed with {total_violations} violation(s)")
    return summary


def _composite_bg(rgba: np.ndarray, bg_rgb: tuple[int, int, int]) -> Image.Image:
    alpha = rgba[..., 3:4].astype(np.float32) / 255.0
    bg = np.array(bg_rgb, dtype=np.float32)[None, None, :]
    rgb = rgba[..., :3].astype(np.float32) * alpha + bg * (1.0 - alpha)
    return Image.fromarray(np.clip(np.round(rgb), 0, 255).astype(np.uint8), mode="RGB")


def _draw_mesh_overlay(
    img: Image.Image,
    verts: np.ndarray,
    tris: np.ndarray,
    crop_box: tuple[int, int, int, int],
    scale: float,
    pivots: list[np.ndarray],
) -> Image.Image:
    out = img.copy()
    draw = ImageDraw.Draw(out)
    x0, y0, _, _ = crop_box
    for i0, i1, i2 in tris:
        pts = [
            ((verts[i][0] - x0) * scale, (verts[i][1] - y0) * scale)
            for i in (i0, i1, i2)
        ]
        draw.line([pts[0], pts[1], pts[2], pts[0]], fill=(80, 230, 195), width=1)
    for p in pivots:
        px, py = (p[0] - x0) * scale, (p[1] - y0) * scale
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 200, 90), outline=(20, 20, 20), width=1)
    return out


def build_comparison_sheets(
    out_dir: pathlib.Path,
    manifest: dict[str, Any],
    write_dir: pathlib.Path | None = None,
) -> dict[str, str]:
    """Generates crisp light & dark comparison/close-up PNG sheets for Rigid vs Soft."""
    out_dir = out_dir.resolve()
    dest_dir = write_dir.resolve() if write_dir is not None else out_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    renders_main = out_dir / "renders" / "main"
    bundle_dir = out_dir / "bundle"
    try:
        font_title = ImageFont.truetype("segoeui.ttf", 20)
        font_sub = ImageFont.truetype("segoeui.ttf", 15)
    except OSError:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    # Representative close-up rows covering both directions, single joints, full chain, and rear hem
    rows_spec = [
        ("front_left_arm", "elbow_only", 1, (220, 250, 348, 440), "Tay trái · Khuỷu +18°"),
        ("front_left_arm", "full_chain", 3, (215, 175, 349, 500), "Tay trái · Chuỗi phối hợp\n(τ = 0.25)"),
        ("front_right_arm", "elbow_only", 3, (0, 250, 138, 440), "Tay phải · Khuỷu -18°"),
        ("front_right_arm", "full_chain", 9, (0, 175, 140, 500), "Tay phải · Chuỗi phối hợp\n(τ = 0.75)"),
        ("crossed_rear_hem", "damped_sway", 3, (15, 445, 185, 745), "Tà sau · Đung đưa +\n(τ = 0.25)"),
        ("crossed_rear_hem", "damped_sway", 8, (15, 445, 185, 745), "Tà sau · Đung đưa - giảm chấn\n(τ = 0.67)"),
    ]

    cell_w, cell_h = 220, 240
    pad_x, pad_y = 18, 16
    left_label_w = 250
    header_h = 56
    cols = ["Tư thế gốc", "Cứng (Rigid)", "Mềm (Soft)", "Mềm + Lưới & Neo", "|Mềm - Cứng| x4"]
    sheet_w = left_label_w + len(cols) * (cell_w + pad_x) + pad_x
    sheet_h = header_h + len(rows_spec) * (cell_h + pad_y) + pad_y

    outputs: dict[str, str] = {}
    for theme_name, bg_rgb, panel_rgb, fg_rgb, accent_rgb in [
        ("light", (238, 242, 247), (255, 255, 255), (25, 35, 50), (15, 118, 110)),
        ("dark", (18, 25, 35), (28, 38, 54), (235, 242, 250), (96, 229, 193)),
    ]:
        sheet = Image.new("RGB", (sheet_w, sheet_h), bg_rgb)
        draw = ImageDraw.Draw(sheet)
        for ci, col_title in enumerate(cols):
            cx = left_label_w + ci * (cell_w + pad_x) + cell_w // 2
            draw.text((cx, 20), col_title, fill=accent_rgb, font=font_title, anchor="mt")

        for ri, (subj_id, pid, fidx, crop_box, caption) in enumerate(rows_spec):
            subj = manifest["subjects"][subj_id]
            preset = next(p for p in subj["presets"] if p["id"] == pid)
            n_frames = int(preset["check_frames"])
            tau = float(fidx) / float(n_frames - 1)

            rest = load_rgba(bundle_dir / subj_id / "reassembled.png")
            f_r = load_rgba(renders_main / subj_id / pid / f"rigid_{fidx:02d}.png")
            f_s = load_rgba(renders_main / subj_id / pid / f"soft_{fidx:02d}.png")

            # Compute deformed vertices for mesh wireframe overlay
            verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
            tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)
            if subj["kind"] == "arm_chain":
                weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
                p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
                p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
                p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
                p3 = np.array(subj["pivots"]["tip"], dtype=np.float64)
                ang = eval_arm_angles(preset, tau)
                def_v = deform_arm_vertices(verts, weights, p0, p1, p2, ang)
                q0, q1, q2, q3 = fk_joint_positions(p0, p1, p2, p3, ang)
                piv_list = [q0, q1, q2]
            else:
                u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
                p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
                def_v = deform_cloth_vertices(verts, u_cloth, p_anc, preset, tau)
                piv_list = [p_anc]

            x0, y0, x1, y1 = crop_box
            cw, ch = x1 - x0, y1 - y0
            scale = min((cell_w - 8) / cw, (cell_h - 8) / ch)
            tw, th = int(round(cw * scale)), int(round(ch * scale))

            def crop_render(arr: np.ndarray) -> Image.Image:
                sub = arr[y0:y1, x0:x1]
                return _composite_bg(sub, bg_rgb).resize((tw, th), Image.Resampling.NEAREST)

            diff_amp = np.clip(np.abs(f_s.astype(np.int16) - f_r.astype(np.int16)) * 4, 0, 255).astype(np.uint8)
            diff_rgb = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.uint8)
            diff_rgb[..., 0] = diff_amp[y0:y1, x0:x1, :3].max(axis=2)
            diff_rgb[..., 1] = diff_amp[y0:y1, x0:x1, 3]
            diff_rgb[..., 2] = (diff_amp[y0:y1, x0:x1, :3].mean(axis=2)).astype(np.uint8)
            diff_img = Image.fromarray(diff_rgb, mode="RGB").resize((tw, th), Image.Resampling.NEAREST)

            img_rest = crop_render(rest)
            img_r = crop_render(f_r)
            img_s = crop_render(f_s)
            img_mesh = _draw_mesh_overlay(img_s, def_v, tris, crop_box, scale, piv_list)

            ry = header_h + ri * (cell_h + pad_y)
            draw.text((16, ry + cell_h // 2), caption, fill=fg_rgb, font=font_sub, anchor="lm")
            for ci, tile in enumerate([img_rest, img_r, img_s, img_mesh, diff_img]):
                px = left_label_w + ci * (cell_w + pad_x)
                draw.rectangle([px, ry, px + cell_w, ry + cell_h], fill=panel_rgb, outline=(120, 140, 165), width=1)
                ox = px + (cell_w - tw) // 2
                oy = ry + (cell_h - th) // 2
                sheet.paste(tile, (ox, oy))

        out_path = dest_dir / f"comparison_{theme_name}.png"
        sheet.save(out_path)
        outputs[theme_name] = _display_path(out_path)
    return outputs


def launch_viewer(target_dir: pathlib.Path | None) -> None:
    if target_dir is None:
        candidates = sorted(
            [p for p in RUNS_M1_04_ROOT.iterdir() if p.is_dir() and (p / "bundle" / "manifest.json").exists()]
        ) if RUNS_M1_04_ROOT.exists() else []
        if not candidates:
            raise FileNotFoundError("Không tìm thấy lượt runs/m1-04 nào có bundle/manifest.json.")
        target_dir = candidates[-1]
    bundle_dir = target_dir / "bundle" if (target_dir / "bundle" / "manifest.json").exists() else target_dir
    exe = find_godot_exe()
    cmd = [
        exe,
        "--path",
        str((REPO_ROOT / "godot").resolve()),
        "res://m1_mesh.tscn",
        "--",
        bundle_dir.resolve().as_posix(),
    ]
    subprocess.run(cmd, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M1-04 deformable mesh builder, verifier, and viewer launcher")
    parser.add_argument("--source-pilot", type=pathlib.Path, default=DEFAULT_PILOT_DIR)
    parser.add_argument("--source-branch", type=pathlib.Path, default=DEFAULT_BRANCH_DIR)
    parser.add_argument("--out-dir", type=pathlib.Path, default=None)
    parser.add_argument("--eval-out-dir", type=pathlib.Path, default=None)
    parser.add_argument("--run-id", type=str, default=None)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--run-godot", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--view", nargs="?", const="", default=None, help="Open Godot mesh viewer")
    args = parser.parse_args(argv)

    if args.view is not None:
        target = pathlib.Path(args.view).resolve() if args.view else None
        launch_viewer(target)
        return 0

    source_pilot = args.source_pilot.resolve()
    source_branch = args.source_branch.resolve()
    if args.out_dir is not None:
        out_dir = args.out_dir.resolve()
    else:
        run_id = args.run_id or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir = (RUNS_M1_04_ROOT / run_id).resolve()
    eval_out_dir = args.eval_out_dir.resolve() if args.eval_out_dir is not None else None

    do_prepare = args.prepare or args.all
    do_godot = args.run_godot or args.all
    do_eval = args.evaluate or args.all
    if not (do_prepare or do_godot or do_eval):
        parser.print_help()
        return 0

    try:
        if do_prepare:
            prepare_bundle(source_pilot, source_branch, out_dir)
            print(f"M1_MESH_PREPARED {out_dir}")
        if do_godot:
            timings = run_godot_checks(out_dir)
            print("M1_MESH_GODOT_OK", json.dumps(timings, ensure_ascii=False))
        if do_eval:
            summary = evaluate_run(out_dir, source_pilot, source_branch, eval_out_dir=eval_out_dir)
            print(
                "M1_MESH_EVAL_OK",
                json.dumps(summary["acceptance_checks"], ensure_ascii=False),
            )
    except (FileExistsError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
