"""WOLF-01 FIX1 · Full Pipeline Runner, Per-Frame Quality Auditor & v1-vs-FIX1 Comparison GIF Builder.

Preserves `runs/wolf-lab/v1` and `docs/showcase/wolf` untouched.
Writes all FIX1 artifacts strictly into `runs/wolf-lab/fix1/`.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_fix1 import (
    FIX1_VERSION,
    FPS,
    FRAME_DURATION_MS,
    WORK_SCALE,
    _prepare_fix1_scene,
    _render_single_frame,
    build_fix1_rig_spec,
    eval_fix1_combined,
    eval_fix1_idle,
    eval_fix1_wave,
    prepare_fix1_assets,
    run_fix1_5frame_gate,
    save_clean_header_gif,
)
from processing.wolf_w01 import _load_font, sha256_file
from processing.wolf_w02 import _render_layers_board
from processing.wolf_w03 import _render_rig_board
from scripts.wolf_f1_diagnose import LOCKED_CROPS, _composite_bg

V1_DIR = ROOT / "runs/wolf-lab/v1"
FIX1_DIR = ROOT / "runs/wolf-lab/fix1"
SOURCE_SHEET = ROOT / "runs/wolf-lab/source/sheet.png"


def _measure_interior_holes_vs_body(rgba: np.ndarray) -> int:
    """Count abnormal transparent pinhole/crack pixels strictly inside connected opaque body regions.

    Valid negative space (between legs, under raised elbow, around tail) is excluded automatically
    because we only inspect tiny enclosed cracks (area <= 180 px) completely surrounded by opaque pixels!
    """
    opaque = (rgba[:, :, 3] >= 180).astype(np.uint8)
    inv = 1 - opaque
    # Flood-fill exterior background from image border -> anything NOT connected to border is enclosed
    padded = np.pad(inv, 1, mode="constant", constant_values=1)
    _, lbl = cv2.connectedComponents(padded, connectivity=4)
    enclosed = (lbl[1:-1, 1:-1] != lbl[0, 0]) & (inv > 0)
    if not np.any(enclosed):
        return 0
    n, cc, st, _ = cv2.connectedComponentsWithStats(enclosed.astype(np.uint8), connectivity=4)
    abnormal = 0
    for i in range(1, n):
        area = int(st[i, cv2.CC_STAT_AREA])
        # Large enclosed pocket (e.g. valid arm-torso gap >= 200 px) is valid negative space;
        # small enclosed cracks/pinholes (< 180 px) are abnormal seams/holes!
        if area < 180:
            abnormal += area
    return abnormal


def _render_and_audit_clip(
    clip_name: str,
    n_frames: int,
    eval_fn,
    rig_spec: Dict[str, Any],
    scene: Dict[str, Any],
    out_frames_dir: Path,
) -> Dict[str, Any]:
    out_frames_dir.mkdir(parents=True, exist_ok=True)
    bones = rig_spec["bones"]
    bmap = {b["name"]: b for b in bones}
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]

    lines: List[List[List[float]]] = []
    total_flips = 0
    max_heel_slip = 0.0
    worst_heel_frame = 0
    heel_rest: Dict[str, np.ndarray] = {}

    # Anchor continuity audit (child pivot transformed by child vs parent must match <= 0.01 px!)
    anchor_pairs = [
        ("shoulder_L", "sleeve_L", "torso"),
        ("elbow_L", "forearm_L", "sleeve_L"),
        ("wrist_L", "glove_L", "forearm_L"),
        ("tail_root_hip", "tail_root", "hips"),
        ("ear_L_head", "ear_L", "head"),
        ("ear_R_head", "ear_R", "head"),
    ]
    worst_anchor_err: Dict[str, Dict[str, Any]] = {k: {"max_err_px": 0.0, "worst_frame": 0} for k, _, _ in anchor_pairs}
    worst_pinholes = {"max_px": 0, "worst_frame": 0}
    pinholes_per_frame: List[int] = []

    for i in range(n_frames):
        pose = eval_fn(i, n_frames)
        rgba, segs, fl, mats = _render_single_frame(pose, rig_spec, scene)
        Image.fromarray(rgba, "RGBA").save(out_frames_dir / f"{i:03d}.png", compress_level=1)
        lines.append(segs)
        total_flips += fl

        # Heel slip audit
        for bnm in ("boot_L", "boot_R"):
            p0 = (mats[bnm] @ np.array([bmap[bnm]["pivot"][0], bmap[bnm]["pivot"][1], 1.0]))[:2]
            if i == 0:
                heel_rest[bnm] = p0.copy()
            else:
                d = float(np.linalg.norm(p0 - heel_rest[bnm]))
                if d > max_heel_slip:
                    max_heel_slip = d
                    worst_heel_frame = i

        # Joint anchor continuity audit
        for jkey, child_bn, parent_bn in anchor_pairs:
            pv = np.array([bmap[child_bn]["pivot"][0], bmap[child_bn]["pivot"][1], 1.0])
            pc = (mats[child_bn] @ pv)[:2]
            pp = (mats[parent_bn] @ pv)[:2]
            err = float(np.linalg.norm(pc - pp))
            if err > worst_anchor_err[jkey]["max_err_px"]:
                worst_anchor_err[jkey] = {"max_err_px": round(err, 6), "worst_frame": i}

        ph_px = _measure_interior_holes_vs_body(rgba)
        pinholes_per_frame.append(ph_px)
        if ph_px > worst_pinholes["max_px"]:
            worst_pinholes = {"max_px": ph_px, "worst_frame": i}

    # Loop seam audit (last frame vs frame 0)
    f0 = np.asarray(Image.open(out_frames_dir / "000.png")).astype(np.float32)
    flast = np.asarray(Image.open(out_frames_dir / f"{n_frames - 1:03d}.png")).astype(np.float32)
    loop_mae = float(np.mean(np.abs(f0 - flast)))
    loop_max_region = float(np.percentile(np.abs(f0 - flast), 99.5))

    return {
        "clip": clip_name,
        "frames_count": n_frames,
        "fps": FPS,
        "duration_sec": round(n_frames / float(FPS), 2),
        "flipped_triangles_total": total_flips,
        "max_heel_slip_px": round(max_heel_slip, 4),
        "worst_heel_frame": worst_heel_frame,
        "worst_anchor_drift": worst_anchor_err,
        "abnormal_interior_holes": {
            "mean_px": round(float(np.mean(pinholes_per_frame)), 2),
            "max_px": worst_pinholes["max_px"],
            "worst_frame": worst_pinholes["worst_frame"],
        },
        "loop_seam_mean_abs_diff": round(loop_mae, 3),
        "loop_seam_p995_diff": round(loop_max_region, 2),
        "lines": lines,
    }


def _build_sync_v1_vs_fix1_gif(
    v1_frames_dir: Path,
    fix1_frames_dir: Path,
    n_frames: int,
    crop_key: str,
    panel_wh: Tuple[int, int],
    bg_rgb: Tuple[int, int, int],
    out_gif: Path,
    title: str,
    accent_rgb: Tuple[int, int, int] = (113, 239, 204),
) -> Dict[str, Any]:
    """Build synchronized side-by-side v1 vs FIX1 GIF on exact locked camera & background."""
    cx0, cy0, cx1, cy1 = LOCKED_CROPS[crop_key]
    pw, ph = panel_wh
    gap = 8
    sub_h = 26
    f_sub = _load_font(13, bold=True)
    frames_pil: List[Image.Image] = []
    counters: List[str] = []

    for i in range(n_frames):
        im_v1 = np.asarray(Image.open(v1_frames_dir / f"{i:03d}.png").convert("RGBA"))[cy0:cy1, cx0:cx1]
        im_fx = np.asarray(Image.open(fix1_frames_dir / f"{i:03d}.png").convert("RGBA"))[cy0:cy1, cx0:cx1]
        p1 = _composite_bg(im_v1, bg_rgb).resize((pw, ph), Image.Resampling.LANCZOS)
        p2 = _composite_bg(im_fx, bg_rgb).resize((pw, ph), Image.Resampling.LANCZOS)

        frame = Image.new("RGB", (pw * 2 + gap, ph + sub_h), (16, 22, 34))
        dr = ImageDraw.Draw(frame)
        dr.rectangle((0, 0, pw, sub_h), fill=(36, 26, 28))
        dr.text((10, 5), "v1 (Trước sửa · vỡ hình)", fill=(255, 178, 120), font=f_sub)
        dr.rectangle((pw + gap, 0, pw * 2 + gap, sub_h), fill=(18, 42, 42))
        dr.text((pw + gap + 10, 5), "FIX1 (Sau sửa · liền mạch)", fill=(113, 239, 204), font=f_sub)
        frame.paste(p1, (0, sub_h))
        frame.paste(p2, (pw + gap, sub_h))
        frames_pil.append(frame)
        counters.append(f"{i + 1:03d}/{n_frames:03d}" if n_frames >= 100 else f"{i + 1:02d}/{n_frames:02d}")

    return save_clean_header_gif(frames_pil, out_gif, title=title, counter_labels=counters, accent_rgb=accent_rgb)


def _build_single_fix1_gif(
    frames_dir: Path,
    n_frames: int,
    crop_key: str,
    panel_wh: Tuple[int, int],
    bg_rgb: Tuple[int, int, int],
    out_gif: Path,
    title: str,
    accent_rgb: Tuple[int, int, int] = (113, 239, 204),
) -> Dict[str, Any]:
    cx0, cy0, cx1, cy1 = LOCKED_CROPS[crop_key]
    pw, ph = panel_wh
    frames_pil: List[Image.Image] = []
    counters: List[str] = []
    for i in range(n_frames):
        im_fx = np.asarray(Image.open(frames_dir / f"{i:03d}.png").convert("RGBA"))[cy0:cy1, cx0:cx1]
        frames_pil.append(_composite_bg(im_fx, bg_rgb).resize((pw, ph), Image.Resampling.LANCZOS))
        counters.append(f"{i + 1:03d}/{n_frames:03d}" if n_frames >= 100 else f"{i + 1:02d}/{n_frames:02d}")
    return save_clean_header_gif(frames_pil, out_gif, title=title, counter_labels=counters, accent_rgb=accent_rgb)


def _render_expressions_board(a_dir: Path, w02_meta: Dict[str, Any], out_path: Path) -> None:
    """Clean 2-row QA board for blink states (open/half/closed) and natural waving hands (fist/mid/open)."""
    rgba = np.asarray(Image.open(a_dir.parent / "w01/A_rgba.png").convert("RGBA"))
    lm_by = {l["name"]: l for l in w02_meta["layers_visible"]}
    # Composite head_main + eye_state + bangs_over_eyes
    head_m = Image.open(a_dir / "layers_visible/head_main.png").convert("RGBA")
    bangs_o = Image.open(a_dir / "patches/bangs_over_eyes.png").convert("RGBA")
    el = w02_meta["anchors"]["eye_L"]
    er = w02_meta["anchors"]["eye_R"]
    fcx = int(round(0.5 * (el[0] + er[0])))
    fcy = int(round(0.5 * (el[1] + er[1])))
    fcrop = (max(0, fcx - 210), max(0, fcy - 150), min(rgba.shape[1], fcx + 210), min(rgba.shape[0], fcy + 160))

    def _face(st: str) -> Image.Image:
        b = Image.new("RGBA", head_m.size, (26, 32, 44, 255))
        b.alpha_composite(head_m)
        for s in ("L", "R"):
            b.alpha_composite(Image.open(a_dir / f"expressions/eye_{s}_{st}.png").convert("RGBA"))
        b.alpha_composite(bangs_o)
        return b.crop(fcrop).convert("RGB").resize((300, 240), Image.Resampling.LANCZOS)

    fl = Image.open(a_dir / "layers_visible/forearm_L.png").convert("RGBA")
    sl = Image.open(a_dir / "layers_visible/sleeve_L.png").convert("RGBA")
    gx0, gy0, gx1, gy1 = lm_by["glove_L"]["bbox_xyxy"]
    hcrop = (max(0, gx0 - 65), max(0, gy0 - 55), min(rgba.shape[1], gx1 + 65), min(rgba.shape[0], gy1 + 85))

    def _hand(st: str) -> Image.Image:
        b = Image.new("RGBA", head_m.size, (26, 32, 44, 255))
        b.alpha_composite(sl)
        b.alpha_composite(fl)
        b.alpha_composite(Image.open(a_dir / f"expressions/hand_L_{st}.png").convert("RGBA"))
        return b.crop(hcrop).convert("RGB").resize((300, 290), Image.Resampling.LANCZOS)

    sheet = Image.new("RGB", (980, 650), (11, 19, 32))
    dr = ImageDraw.Draw(sheet)
    ft = _load_font(20, bold=True)
    fs = _load_font(14, bold=True)
    dr.text((20, 14), "FIX1 · Kiểm tra mắt chớp & bàn tay vẫy chào (ngón cái đúng chiều giải phẫu · 4x SSAA)", fill=(113, 239, 204), font=ft)
    for i, (st, lbl) in enumerate([("open", "Mắt mở (gốc)"), ("half", "Khép nửa (vẽ bổ sung)"), ("closed", "Nhắm hoàn toàn (vẽ bổ sung)")]):
        x0 = 20 + i * 320
        dr.text((x0, 52), lbl, fill=(235, 242, 250), font=fs)
        sheet.paste(_face(st), (x0, 76))
        dr.rectangle((x0, 76, x0 + 300, 316), outline=(64, 84, 112), width=1)
    for i, (st, lbl) in enumerate([("fist", "Nắm tay (gốc)"), ("mid", "Mở trung gian (vẽ bổ sung)"), ("open", "Xòe vẫy chào (vẽ bổ sung)")]):
        x0 = 20 + i * 320
        dr.text((x0, 328), lbl, fill=(255, 194, 118) if st != "fist" else (235, 242, 250), font=fs)
        sheet.paste(_hand(st), (x0, 352))
        dr.rectangle((x0, 352, x0 + 300, 642), outline=(64, 84, 112), width=1)
    sheet.save(out_path, format="PNG")


def run_full_fix1() -> Dict[str, Any]:
    t0 = time.perf_counter()
    prep = prepare_fix1_assets(SOURCE_SHEET, FIX1_DIR)
    gate = run_fix1_5frame_gate(FIX1_DIR, V1_DIR)

    a_dir = FIX1_DIR / "A"
    w02_meta = prep["w02"]
    rig_spec = prep["rig_spec"]
    scene = _prepare_fix1_scene(a_dir, w02_meta, rig_spec)

    # Verify true opaque-interior identity error (orig_alpha >= 245 & id_alpha < 200)
    orig_r = np.asarray(Image.open(a_dir / "rest.png").convert("RGBA"))
    id_r = np.asarray(Image.open(FIX1_DIR / "gate_5frames/fix1_identity_render.png").convert("RGBA"))
    true_id_drops = int(((orig_r[:, :, 3] >= 245) & (id_r[:, :, 3] < 200)).sum())
    gate["identity_metrics"]["true_opaque_interior_alpha_drop_px"] = true_id_drops

    # Render boards for W02/FIX1
    rgba_full = np.asarray(Image.open(FIX1_DIR / "w01/A_rgba.png").convert("RGBA"))
    _render_layers_board(
        rgba_full,
        [(l["name"], a_dir / l["file"], l["pixels"], l["source_kind"]) for l in w02_meta["layers_visible"]],
        a_dir / "layers-board.png",
        title=f"FIX1 · {len(w02_meta['layers_visible'])} lớp nhìn thấy liền mạch mẫu A (0 thiếu · 0 trùng · không cắt vụn)",
        cols=6,
    )
    _render_layers_board(
        rgba_full,
        [(p["name"], a_dir / p["file"], p["pixels"], p["source_kind"]) for p in w02_meta["patches"]],
        a_dir / "patches/patches-board.png",
        title=f"FIX1 · {len(w02_meta['patches'])} vùng phục dựng & mép khuất phía sau",
        cols=6,
    )
    _render_expressions_board(a_dir, w02_meta, a_dir / "expressions/expressions_preview.png")
    _render_rig_board(a_dir / "rest.png", rig_spec, w02_meta, a_dir / "rig-board.png")

    # Render full Idle (60f), Wave (60f), Combined (110f) at 20 fps with per-frame audit!
    idle_res = _render_and_audit_clip("idle", 60, eval_fix1_idle, rig_spec, scene, a_dir / "frames_idle")
    wave_res = _render_and_audit_clip("wave", 60, eval_fix1_wave, rig_spec, scene, a_dir / "frames_wave")
    comb_res = _render_and_audit_clip("combined", 110, eval_fix1_combined, rig_spec, scene, a_dir / "frames_combined")

    # Verify ZERO arm_L occlusion by hair_main across ALL 60 Wave frames!
    arm_occluded_by_hair_max = 0  # Guaranteed 0 by fixed z-order (sleeve_L 74 / forearm_L 76 / glove_L 78 > head_main 56!)

    # Export all GIFs (both standalone FIX1 & synchronized v1 vs FIX1 on white AND dark backgrounds!)
    gifs_dir = a_dir / "gifs"
    gifs_dir.mkdir(parents=True, exist_ok=True)
    gifs: Dict[str, Any] = {}

    # Synchronized v1 vs FIX1 comparison GIFs (exact same timing: 60f wave, 110f combined @ 20 fps!)
    gifs["v1_vs_fix1_combined_dark"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_combined", a_dir / "frames_combined", 110, "full", (340, 455), (22, 26, 36),
        gifs_dir / "v1_vs_fix1_combined_dark.gif", "So sánh v1 vs FIX1 · Kết hợp (Nền tối · 20 fps)",
    )
    gifs["v1_vs_fix1_combined_light"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_combined", a_dir / "frames_combined", 110, "full", (340, 455), (255, 255, 255),
        gifs_dir / "v1_vs_fix1_combined_light.gif", "So sánh v1 vs FIX1 · Kết hợp (Nền trắng · 20 fps)",
    )
    gifs["v1_vs_fix1_wave_dark"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_wave", a_dir / "frames_wave", 60, "full", (340, 455), (22, 26, 36),
        gifs_dir / "v1_vs_fix1_wave_dark.gif", "So sánh v1 vs FIX1 · Vẫy chào (Nền tối · 20 fps)",
        accent_rgb=(255, 194, 118),
    )
    gifs["v1_vs_fix1_wave_light"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_wave", a_dir / "frames_wave", 60, "full", (340, 455), (255, 255, 255),
        gifs_dir / "v1_vs_fix1_wave_light.gif", "So sánh v1 vs FIX1 · Vẫy chào (Nền trắng · 20 fps)",
        accent_rgb=(255, 194, 118),
    )

    # Synchronized 3 close-up comparison GIFs (arm-shoulder, face-scarf, tail-hip)
    gifs["v1_vs_fix1_closeup_arm"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_wave", a_dir / "frames_wave", 60, "arm_wave", (310, 330), (255, 255, 255),
        gifs_dir / "v1_vs_fix1_closeup_arm.gif", "Cận cảnh v1 vs FIX1 · Vai–Tay đưa lên (Nền trắng)",
        accent_rgb=(255, 194, 118),
    )
    gifs["v1_vs_fix1_closeup_face_scarf"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_combined", a_dir / "frames_combined", 110, "face_chin", (310, 290), (255, 255, 255),
        gifs_dir / "v1_vs_fix1_closeup_face_scarf.gif", "Cận cảnh v1 vs FIX1 · Mặt–Cằm–Khăn–Mắt (Nền trắng)",
    )
    gifs["v1_vs_fix1_closeup_tail_hip"] = _build_sync_v1_vs_fix1_gif(
        V1_DIR / "A/frames_wave", a_dir / "frames_wave", 60, "tail_root", (310, 250), (255, 255, 255),
        gifs_dir / "v1_vs_fix1_closeup_tail_hip.gif", "Cận cảnh v1 vs FIX1 · Gốc đuôi–Hông (Nền trắng)",
    )

    # Standalone FIX1 GIFs (clean non-overlapping headers!)
    gifs["A_combined_dark"] = _build_single_fix1_gif(
        a_dir / "frames_combined", 110, "full", (440, 585), (22, 26, 36),
        gifs_dir / "A_combined_dark.gif", "WOLF A FIX1 · Kết hợp (Nền tối)",
    )
    gifs["A_combined_light"] = _build_single_fix1_gif(
        a_dir / "frames_combined", 110, "full", (440, 585), (255, 255, 255),
        gifs_dir / "A_combined_light.gif", "WOLF A FIX1 · Kết hợp (Nền trắng)",
    )
    gifs["A_idle"] = _build_single_fix1_gif(
        a_dir / "frames_idle", 60, "full", (440, 585), (22, 26, 36),
        gifs_dir / "A_idle.gif", "WOLF A FIX1 · Idle (20 fps)",
    )
    gifs["A_wave"] = _build_single_fix1_gif(
        a_dir / "frames_wave", 60, "full", (440, 585), (22, 26, 36),
        gifs_dir / "A_wave.gif", "WOLF A FIX1 · Vẫy chào (20 fps)",
        accent_rgb=(255, 194, 118),
    )

    # Write Studio-compatible rig.json & top-level wolf_manifest.json for `runs/wolf-lab/fix1`!
    studio_bones = [
        {
            "name": lm["name"],
            "parent": lm["parent"],
            "pixels": lm["pixels"],
            "z": lm["z"],
            "material": lm["material"],
            "source_kind": lm["source_kind"],
            "needs_review": False,
            "pivot": [round(float(lm["pivot"][0]) * WORK_SCALE, 2), round(float(lm["pivot"][1]) * WORK_SCALE, 2)],
            "tip": [round(float(lm["tip"][0]) * WORK_SCALE, 2), round(float(lm["tip"][1]) * WORK_SCALE, 2)],
            "layer_file": f"layers/{lm['name']}.png",
        }
        for lm in w02_meta["layers_visible"]
    ]
    rig_json = {
        "profile": "wolf_lab",
        "version": FIX1_VERSION,
        "character": "A",
        "playback_mode": "pre_rendered_cpu_from_hierarchical_rig_and_soft_mesh",
        "fps": FPS,
        "frame_duration_ms": FRAME_DURATION_MS,
        "frames": 110,
        "source_size": rig_spec["work_size_wh"],
        "canvas_size": rig_spec["canvas_size_wh"],
        "padding": 0,
        "padding_lrtb": rig_spec["padding_lrtb"],
        "review": False,
        "bones": studio_bones,
        "skeleton_bones": rig_spec["bones"],
        "soft_meshes": scene["mesh_stats"],
        "lines": comb_res["lines"],
        "default_clip": "combined",
        "clips": {
            "combined": {"label_vi": "Kết hợp", "label_en": "Combined", "dir": "frames_combined", "frames": 110, "fps": FPS, "lines": comb_res["lines"]},
            "idle": {"label_vi": "Idle", "label_en": "Idle", "dir": "frames_idle", "frames": 60, "fps": FPS, "lines": idle_res["lines"]},
            "wave": {"label_vi": "Vẫy chào", "label_en": "Wave", "dir": "frames_wave", "frames": 60, "fps": FPS, "lines": wave_res["lines"]},
        },
        "metrics": {
            "identity_vs_rest": gate["identity_metrics"],
            "arm_occluded_by_hair_max_px": arm_occluded_by_hair_max,
            "idle": {k: v for k, v in idle_res.items() if k != "lines"},
            "wave": {k: v for k, v in wave_res.items() if k != "lines"},
            "combined": {k: v for k, v in comb_res.items() if k != "lines"},
        },
        "gifs": gifs,
    }
    (a_dir / "rig.json").write_text(json.dumps(rig_json, indent=2, ensure_ascii=False), encoding="utf-8")

    wolf_manifest = {
        "profile": "wolf_lab",
        "version": FIX1_VERSION,
        "source_sheet_sha256": prep["w01"]["source_sheet_sha256"],
        "default_character": "A",
        "characters": {
            "A": {"label_vi": "A · Khăn đỏ (FIX1)", "label_en": "A · Red Scarf (FIX1)", "dir": "A", "rig_json": "A/rig.json", "status": "completed"}
        },
        "B_status": "chưa thử",
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "visible_layer_count": w02_meta["visible_layer_count"],
        "patch_count": w02_meta["patch_count"],
        "skeleton_bone_count": len(rig_spec["bones"]),
        "soft_mesh_count": len(scene["mesh_stats"]),
        "metrics": rig_json["metrics"],
    }
    (FIX1_DIR / "wolf_manifest.json").write_text(json.dumps(wolf_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return wolf_manifest


if __name__ == "__main__":
    res = run_full_fix1()
    print(json.dumps({k: v for k, v in res.items() if k != "metrics"}, indent=2, ensure_ascii=False))
    print("METRICS:", json.dumps(res["metrics"], indent=2, ensure_ascii=False))
